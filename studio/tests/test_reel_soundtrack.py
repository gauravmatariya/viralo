import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import wave

import av
import numpy as np

import local_engine as studio
import soundtracks


class ReelSoundtrackTests(unittest.TestCase):
    def test_chart_matches_artist_and_song(self):
        chart = [{"id": "42", "title": "After Hours", "artist": "Night Shift", "rank": 1}]
        item = {"id": "ab" * 32, "title": "After Hours", "artist": "Someone Else"}
        with patch.object(soundtracks, "chart", return_value=chart), patch.object(soundtracks, "tracks", return_value=[item]):
            root = Path("music")
            self.assertIsNone(soundtracks.select_track(root, "chart", "lofi")["file"])
            item["artist"] = "night shift"
            selected = soundtracks.select_track(root, "chart", "lofi")
            self.assertEqual(selected["file"], root / "soundtracks" / item["id"] / "audio.m4a")
            self.assertIn("#1 on Apple Music India", selected["label"])

    def test_desktop_audio_upload_to_reel_with_reaction_and_opening_title(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            t = np.arange(22050) / 22050
            wav.writeframes((np.sin(2 * np.pi * 523 * t) * 13000).astype("<i2").tobytes())
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as tmp:
            library = Path(tmp)
            with patch.object(studio, "DATA", library), studio.ThreadingHTTPServer(("127.0.0.1", 0), studio.StudioHandler) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    host, port = server.server_address
                    client = http.client.HTTPConnection(host, port)
                    headers = {"Origin": "https://example.com", "Content-Type": "application/octet-stream"}
                    url = "/api/soundtracks?filename=Test%20tone.wav"
                    client.request("POST", url, buffer.getvalue(), headers)
                    refused = client.getresponse()
                    refused.read()
                    self.assertEqual(refused.status, 403)
                    headers["Origin"] = f"http://{host}:{port}"
                    client.request("POST", url, buffer.getvalue(), headers)
                    received = client.getresponse()
                    track = json.loads(received.read())
                    self.assertEqual(received.status, 201, track)
                    client.request("GET", "/api/soundtracks")
                    self.assertEqual(json.loads(client.getresponse().read())["tracks"], [track])
                    client.close()
                finally:
                    server.shutdown()
                    thread.join()
            opts = studio.settings({"captions": False, "headlines": True, "soundtrack": track["id"], "style": "punch",
                                    "framing": "fit", "musicVolume": .65, "aspectRatio": "1:1", "maxClips": 1})
            project, _ = studio.new_job("test", "Evening walk", opts, library)
            source = library / "black.mp4"
            studio.ffmpeg(["-f", "lavfi", "-i", "color=black:s=240x240:r=12", "-f", "lavfi",
                           "-i", "anullsrc=r=16000:cl=mono", "-t", "4", "-c:v", "libx264", "-c:a", "aac", source], library)
            words = [(.4, .9, "Wow!"), (1.2, 1.8, "Look"), (1.85, 2.3, "up.")]
            directed = {"generated": True, "music": "pulse", "style": "punch", "title": "Look up", "description": "Evening walk.", "tags": ["#walk"]}
            with patch.object(studio, "transcribe", return_value=(words, None)), patch("reel_editor.direct_edit", return_value=directed):
                studio.process(project, opts, source=source)
            state = studio.read_state(project)
            self.assertEqual(state["status"], "completed", state.get("error"))
            clip, = state["clips"]
            self.assertEqual((clip["musicTrack"], clip["hookText"], clip["reactionText"]), ("Test tone", "Look up", "Wow"))
            output = project / "clip-1.mp4"
            with av.open(str(output)) as media:
                frame = next(frame for frame in media.decode(video=0) if frame.time >= .7)
                rgb = frame.to_ndarray(format="rgb24")
                self.assertGreater(rgb[15:70].max(), 150, "Opening title should be burned into the frame")
                self.assertGreater(rgb[70:115].max(), 150, "Reaction sticker should appear with its spoken cue")
            with av.open(str(output)) as media:
                audio = media.streams.audio[0]
                samples = np.concatenate([frame.to_ndarray()[0] for frame in media.decode(audio=0)])
                samples = samples[audio.rate:audio.rate * 2]
                spectrum = np.abs(np.fft.rfft(samples))
                frequency = np.argmax(spectrum) * audio.rate / len(samples)
                self.assertAlmostEqual(frequency, 523, delta=3)
