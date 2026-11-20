import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

import local_engine as engine
from pacing import edit_timeline


class PacingTests(unittest.TestCase):
    def test_keep_words_on_a_nonzero_source_window(self):
        words = [(1, 2, "outside"), (20.1, 21.2, "Watch"), (21., 21.4, "this"),
                 (28, 28.6, "finish!"), (31.8, 32.4, "now")]
        audio = np.zeros(45)
        motion = np.zeros(45)
        motion[24:26] = 1
        segments, retimed, accents = edit_timeline(20, 32, words, audio, motion, "auto")
        self.assertGreater(len(segments), 1)
        self.assertLess(sum(b-a for a, b in segments), 12)
        self.assertTrue(any(a <= 4 and b >= 6 for a, b in segments), "Keep the visual payoff in a speech pause")
        self.assertEqual([w[2] for w in retimed], ["Watch", "this", "finish!", "now"])
        self.assertAlmostEqual(retimed[-1][1] - retimed[-1][0], .2)
        self.assertTrue(accents)
        original, raw, positions = edit_timeline(20, 32, words, audio, motion, "original")
        self.assertEqual((original, positions), ([(0, 12)], []))
        self.assertAlmostEqual(raw[2][0], 8)

    def test_quiet_middle_of_action_footage_gets_trimmed(self):
        energy = np.r_[np.ones(4), np.zeros(5), np.ones(4)]
        segments, _, _ = edit_timeline(0, 13, [], energy, np.zeros(13), "auto")
        self.assertEqual(len(segments), 2)
        self.assertLessEqual(segments[0][1], 5)
        self.assertGreaterEqual(segments[1][0], 8)
        for energy in (np.ones(13), np.zeros(13)):
            self.assertEqual(edit_timeline(0, 13, [], energy, energy, "auto")[0], [(0, 13)])

    def test_edit_to_mp4_keeps_payoff_and_subtitles_in_sync(self):
        with tempfile.TemporaryDirectory(dir=engine.ROOT) as temp:
            base = Path(temp)
            src = base / "finish.mp4"
            # Red opening, long quiet hold, blue payoff. Distinct tones identify each shot.
            engine.ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=160x160:r=30:d=13",
                "-f", "lavfi", "-i", "aevalsrc='0.25*sin(2*PI*if(lt(t,3),350,720)*t)*gt(abs(t-6.5),3.5)':s=16000:d=13",
                "-vf", "drawbox=w=iw:h=ih:color=red:t=fill:enable='lt(t,3)',drawbox=w=iw:h=ih:color=blue:t=fill:enable='gte(t,10)'",
                "-c:v", "libx264", "-c:a", "aac", src], base)
            opts = engine.settings({"duration":"short", "maxClips":1, "music":False, "aspectRatio":"1:1", "framing":"fit",
                                    "captions":False, "headlines":False, "editPace":"auto"})
            job, _ = engine.new_job("upload", "The finish", opts, base)
            words = [(.5, 1.1, "Ready."), (10.4, 11.1, "Finish!")]
            with patch.object(engine, "transcribe", return_value=(words, None)), patch("groq_client.session_for", return_value=None):
                engine.process(job, opts, source=src)
            state = engine.read_state(job)
            self.assertEqual(state["status"], "completed", state.get("error"))
            clip, = state["clips"]
            self.assertGreater(len(clip["editSegments"]), 1)
            self.assertGreater(clip["end"] - clip["start"] - clip["duration"], 2.)
            segments = clip["editSegments"]
            payoff = sum(max(0, min(b, 10.4) - a) for a, b in segments)
            self.assertIn(engine.timecode(payoff), (job / "clip-1.srt").read_text())
            output = job / "clip-1.mp4"
            with av.open(str(output)) as movie:
                self.assertAlmostEqual(movie.duration/1e6, clip["duration"], delta=.10)
                frame = next(frame for frame in movie.decode(video=0) if frame.time >= payoff)
                rgb = frame.to_ndarray(format="rgb24")[80, 80]
                self.assertGreater(int(rgb[2]), int(rgb[0]) + 100)
            with av.open(str(output)) as movie:
                wave = np.concatenate([f.to_ndarray()[0] for f in movie.decode(audio=0)])
                rate = movie.streams.audio[0].rate
                sample = wave[int(payoff*rate):int(payoff*rate)+rate//2]
                frequency = np.argmax(abs(np.fft.rfft(sample))) * rate / len(sample)
                self.assertAlmostEqual(frequency, 720, delta=6)
