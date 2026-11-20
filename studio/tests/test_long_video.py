import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import av
import numpy as np

import groq_client
import local_engine as engine
import long_video


class LongTimelineTests(unittest.TestCase):
    def test_full_timeline_and_last_hour_event(self):
        offsets = []

        def read(start, length):
            sound, motion = np.zeros((2, int(length)), dtype=np.float32)
            if start == 35100:
                motion[600:660] = 80
            return sound, motion

        tracks = long_video.scan_timeline(36000, read, offsets.append)
        rows = long_video.candidates(36000, 32, 2, *tracks)
        self.assertEqual(offsets, list(range(0, 36000, 900)))
        self.assertEqual({r["start"] // 3600 for r in rows}, set(range(10)))
        chosen, used_ai = long_video.rank_candidates(rows, 2, "", None)
        self.assertFalse(used_ai)
        self.assertLess(chosen[0]["start"], 35760)
        self.assertGreater(chosen[0]["end"], 35700)

    def test_ranker_only_selects_ids_with_real_speech(self):
        rows = [{"start": 4, "activity": .9, "words": [(1, 2, "welcome")]},
                {"start": 8000, "activity": .3, "words": [(1, 2, "match point")] }]
        with patch.object(groq_client, "rank_completion") as chat:
            chat.return_value = {"choices":[{"message":{"content":'{"ids":[1]}'}}]}
            chosen, used_ai = long_video.rank_candidates(rows, 1, "match", object())
            self.assertTrue(used_ai)
            self.assertEqual(chosen, rows[1:])
            payload = json.loads(chat.call_args.args[1][1]["content"])
            self.assertEqual(payload["excerpts"][1]["speech"], "match point")
            chat.return_value = {"choices":[{"message":{"content":'{"ids":[67]}'}}]}
            chosen, used_ai = long_video.rank_candidates(rows, 1, "match", object())
            self.assertFalse(used_ai)
            self.assertEqual(chosen, rows[1:])

    @unittest.skipUnless(os.environ.get("VIRALO_TEST_TEN_HOUR") == "1", "Opt-in real 10-hour media render")
    def test_ten_hour_file_to_edited_mp4(self):
        workspace = Path(__file__).parent / "work"
        workspace.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=workspace, prefix="long-video-") as work:
            base = Path(work)
            source = base / "test-recording.mp4"
            subprocess.run([engine.FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i",
                "color=c=black:s=96x64:r=1/4:d=36000", "-vf",
                "drawbox=w=iw:h=ih:color=white:t=fill:enable='between(t,35700,35760)*lt(mod(t,8),4)'",
                "-threads", "1", "-c:v", "libx264", "-preset", "ultrafast", "-g", "1", "-pix_fmt", "yuv420p",
                str(source)], check=True)
            self.assertEqual(engine.inspect_media(source), (36000, False))
            opts = engine.settings({"maxClips":1, "quality":"480", "duration":"short", "framing":"fit"})
            folder, _ = engine.new_job("upload", "Late visual activity test", opts, base)
            started = time.monotonic()
            with patch.object(groq_client, "session_for", return_value=None):
                engine.process(folder, opts, source=source)
            elapsed = time.monotonic() - started
            job = engine.read_state(folder)
            self.assertEqual(job["status"], "completed", job.get("error"))
            self.assertEqual(job["analysisCoverage"]["seconds"], 36000)
            clip, = job["clips"]
            self.assertLess(clip["start"], 35760)
            self.assertGreater(clip["end"], 35700)
            target = folder / Path(clip["url"]).name
            with av.open(str(target)) as media:
                video = media.streams.video[0]
                self.assertAlmostEqual(video.width/video.height, 9/16, places=2)
                self.assertEqual(video.codec_context.name, "h264")
                self.assertTrue(media.streams.audio)
                brightness = [float(frame.to_ndarray(format="gray").mean()) for frame in media.decode(video=0)]
                self.assertGreater(max(brightness)-min(brightness), 20)
            print(f"10-hour test: {elapsed:.2f}s from local file to edited H.264 MP4, "
                  f"{clip['start']:.2f}–{clip['end']:.2f}s, {video.width}x{video.height}, {target.stat().st_size} bytes.")


if __name__ == "__main__":
    unittest.main()
