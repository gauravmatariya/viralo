import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import urllib.error
import wave

import groq_client
import local_engine
import reel_editor


def completion(title):
    plan = dict(title=title, description="A finish decided on the last lap.", tags=["final lap","racing"],
                music="cinematic", style="punch")
    return {"choices":[{"message":{"content":json.dumps(plan)}}]}


class GroqWorkerTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory(dir=local_engine.ROOT))
        self.folder = Path(temp)
        self.config = self.folder / "session.json"
        self.endpoint = "https://studio.example/api/groq"
        self.settings = {"endpoint":self.endpoint, "token":"test-session"}
        self.config.write_text(json.dumps(self.settings), encoding="utf-8")
        self.enterContext(patch.object(groq_client, "SESSION_FILE", self.config))
        self.enterContext(patch.dict(os.environ, {"VIRALO_SITE_ORIGIN":"https://studio.example"}))
        self.enterContext(patch.dict(groq_client._cooldowns, clear=True))

    def test_edit_uses_session_and_respects_manual_style(self):
        with patch.object(groq_client._transport, "open", return_value=io.BytesIO(json.dumps(completion("Final lap")).encode())) as send, \
             patch.object(reel_editor, "india_trends", return_value=[]), patch.object(reel_editor, "model") as local:
            edit = reel_editor.direct_edit("Race", "The final lap", {"style":"clean"}, .8)
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, self.endpoint)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-session")
        body = json.loads(request.data)
        self.assertEqual(body["task"], "edit")
        self.assertEqual(json.loads(body["messages"][1]["content"])["speech"], "The final lap")
        self.assertEqual((edit["provider"], edit["music"], edit["style"]), ("Groq","cinematic","clean"))
        self.assertEqual(edit["tags"], ["#finallap","#racing"])
        local.assert_not_called()

    def test_invalid_response_falls_back_to_bundled_editor(self):
        with patch.object(groq_client._transport, "open", return_value=io.BytesIO(b'{"choices":[]}')) as send, \
             patch.object(reel_editor, "india_trends", return_value=[]), patch.object(Path,"is_file",return_value=True), \
             patch.object(reel_editor, "model") as local:
            local.return_value.create_chat_completion.return_value = completion("Race recap")
            for _ in range(2):
                edit = reel_editor.direct_edit("Race", "The final lap", {}, .8)
                self.assertEqual((edit["provider"], edit["title"]), ("Local","Race recap"))
            send.assert_called_once()
        self.assertIsNotNone(groq_client.session_for("transcribe"))

    def test_edits_one_real_delivery_beat_in_same_request(self):
        words = [(.2,.7,"First."), (2.6,3.0,"Quiet."), (4.1,4.8,"Finish!")]
        response = completion("Photo finish")
        message = response["choices"][0]["message"]
        data = json.loads(message["content"])
        with patch.object(reel_editor, "india_trends", return_value=[]), \
             patch.object(groq_client, "edit_completion", return_value=response) as send:
            for beat, expected in [(1, (2.6,"Quiet.","Groq")), (99, (4.1,"Finish!","Local timing"))]:
                message["content"] = json.dumps(dict(data, emphasis_id=beat))
                edit = reel_editor.direct_edit("Race", "First. Quiet. Finish!", {}, .8, timed_words=words)
                self.assertEqual((edit["emphasisTime"],edit["emphasisText"],edit["emphasisSource"]), expected)
            self.assertEqual(send.call_count, 2)
            context = json.loads(send.call_args.args[1][1]["content"])
            self.assertEqual(context["beats"][1], {"id":1, "quote":"Quiet."})
        path = self.folder / "edit.ass"
        reel_editor.styled_captions(path, words, 0, 5, "clean", "9:16", emphasis_time=2.6)
        self.assertIn("&}Quiet.{", path.read_text("utf-8"))

    def test_rejects_untrusted_endpoint_and_missing_config(self):
        self.config.write_text(json.dumps(dict(self.settings, endpoint="https://elsewhere.example/groq")))
        self.assertIsNone(groq_client.session_for("edit"))
        self.config.unlink()
        self.assertIsNone(groq_client.session_for("edit"))

    def test_timed_audio_replays_failed_chunk_on_cpu_and_preserves_offsets(self):
        sample_count = groq_client.SAMPLE_RATE
        def ffmpeg(args, folder):
            Path(args[-1]).write_bytes(b"\0\0" * (sample_count * 3))
        quota = urllib.error.HTTPError(self.endpoint, 429, "Quota", {}, None)
        data = {"text":"one", "words":[{"word":"one","start":.1,"end":.8}], "language":"hindi"}
        local_word = SimpleNamespace(start=.1, end=.8, word="two")
        segment = SimpleNamespace(no_speech_prob=0, avg_logprob=0, words=[local_word], end=.8)
        with patch.object(groq_client, "CHUNK_SECONDS", 1), \
             patch.object(groq_client._transport, "open", side_effect=[io.BytesIO(json.dumps(data).encode()), quota]) as send, \
             patch.object(local_engine, "ffmpeg", side_effect=ffmpeg), patch.object(local_engine, "update") as update, \
             patch.object(local_engine, "speech_model") as local, patch.object(Path, "is_file", return_value=True), \
             patch.object(local_engine.importlib.util, "find_spec", return_value=True):
            local.return_value.transcribe.return_value = ([segment], SimpleNamespace(language="hi"))
            words, warning = local_engine.transcribe("race.mp4", {"language":"hi"}, 3, self.folder)
        self.assertEqual(words, [(.1,.8,"one"),(1.1,1.8,"two"),(2.1,2.8,"two")])
        self.assertFalse(warning)
        self.assertEqual(update.call_args_list[0].kwargs["speechProviders"], ["Groq"])
        self.assertEqual(update.call_args.kwargs["speechProviders"], ["Groq","Local"])
        self.assertEqual(send.call_count, 2)
        self.assertEqual(local.return_value.transcribe.call_count, 2)
        req = send.call_args_list[0].args[0]
        self.assertEqual(req.get_header("Content-type"), "audio/wav")
        self.assertEqual(req.get_header("X-viralo-language"), "hi")
        self.assertEqual(req.get_header("X-viralo-task"), "transcribe")
        with wave.open(io.BytesIO(req.data)) as audio:
            self.assertEqual((audio.getnchannels(),audio.getsampwidth(),audio.getframerate(),audio.getnframes()),
                             (1,2,sample_count,sample_count))
        self.assertFalse((self.folder / "speech.pcm").exists())
        self.assertIsNone(groq_client.session_for("transcribe"))

    def test_silence_and_missing_timings_have_distinct_results(self):
        relay = Mock()
        relay.post.return_value = {"words":[], "text":""}
        self.assertEqual(groq_client.transcribe_pcm(relay, b"\0\0"*16000, None), ([], None))
        self.assertNotIn("X-Viralo-Language", relay.post.call_args.args[1])
        relay.post.return_value = {"words":[], "text":"missing"}
        self.assertIsNone(groq_client.transcribe_pcm(relay, b"\0\0"*16000, None))
        relay.defer.assert_called_once()

    def test_filters_low_confidence_words_in_quiet_segments(self):
        relay = Mock()
        relay.post.return_value = {"words":[{"start":0,"end":.2,"word":"hello"},{"start":.5,"end":1,"word":"noise"}],
                                   "segments":[{"start":.4,"end":1,"no_speech_prob":.95,"avg_logprob":-2}],
                                   "language":"en"}
        words, language = groq_client.transcribe_pcm(relay, b"\0\0"*16000, "en")
        self.assertEqual((words, language), ([(0,.2,"hello")], "en"))


if __name__ == "__main__":
    unittest.main()
