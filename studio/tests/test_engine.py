"""Run with the studio interpreter: python -m unittest discover -s tests."""
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch

import numpy as np

import local_engine as studio


class StudioTests(unittest.TestCase):
    def test_requested_quality_is_a_ceiling(self):
        from unittest.mock import MagicMock
        with patch.object(studio.av, "open") as opened:
            stream = MagicMock(width=1920, height=1080)
            opened.return_value.__enter__.return_value.streams.video = [stream]
            for selected, expected in [("2160", (1080,1920)), ("720",(720,1280))]:
                self.assertEqual(studio.output_dimensions("movie",studio.settings({"quality":selected})),expected)
            stream.width,stream.height=2160,3840
            self.assertEqual(studio.output_dimensions("movie",studio.settings({"quality":"2160"})),(2160,3840))
    def test_publisher_original_file_is_unambiguous(self):
        from cloud_import import publisher_video_link
        url = "https://example.com/creator.mp4"
        def resolve(text):
            return publisher_video_link(text, studio.EXTENSIONS)
        self.assertEqual(resolve("Download this video:\n" + url), url)
        self.assertIsNone(resolve("Download the app now: " + url))
        self.assertIsNone(resolve("Sponsored trailer: " + url))
        self.assertIsNone(resolve("Download this video: " + url + "\nOriginal video file: https://example.org/b.mp4"))

    def test_creator_download_page_matches_same_video_object(self):
        from cloud_import import _StructuredVideo
        vid = "abcdefghijk"
        objects = [
            {"@type": "VideoObject", "embedUrl": "https://www.youtube.com/embed/zzzzzzzzzzz", "contentUrl": "https://example.com/other.mp4"},
            {"@type": "VideoObject", "embedUrl": "https://www.youtube.com/embed/" + vid, "contentUrl": "https://example.com/original.mp4"},
            {"@type": "ImageObject", "embedUrl": "https://www.youtube.com/embed/" + vid, "contentUrl": "https://example.com/other.mp4"}
        ]
        parser = _StructuredVideo(vid, studio.EXTENSIONS)
        parser.feed('<script type="application/ld+json">' + json.dumps({"@graph": objects}) + '</script>')
        self.assertEqual(parser.files, {"https://example.com/original.mp4"})

    def test_replay_windows_preserve_requested_scope(self):
        opts = studio.settings({"maxClips": 3})
        meta = {"extractor_key": "Youtube", "duration": 900,
                "heatmap": [{"value":value,"start_time":start,"end_time":start+10}
                            for start,value in [(5,.8),(10,.7),(400,1),(820,.9)]]}
        windows = studio.replay_windows(meta, opts)
        self.assertEqual(len(windows), 3)
        ordered = sorted(windows, key=lambda w:w["start"])
        self.assertTrue(all(a["end"] <= b["start"] for a,b in zip(ordered,ordered[1:])))
        self.assertTrue(all(0 <= w["start"] < w["end"] <= 900 for w in windows))
        for override in ({"keywords":"final lap"},{"importMode":"full"},{"maxClips":8}):
            self.assertEqual(studio.replay_windows(meta, dict(opts, **override)), [])
        self.assertEqual(studio.replay_windows(dict(meta, heatmap=[]), opts), [])

    def test_resumable_upload_controls(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as temp, patch.object(studio, "DATA", Path(temp)), patch.object(studio.WORKERS, "submit") as submit:
            with studio.ThreadingHTTPServer(("127.0.0.1",0),studio.StudioHandler) as server:
                thread=threading.Thread(target=server.serve_forever)
                thread.start()
                client=http.client.HTTPConnection(*server.server_address)
                def post(path,body=b""):
                    client.request("POST",path,body)
                    response=client.getresponse()
                    return response.status,json.loads(response.read())
                try:
                    for finish in (True,False):
                        _,job=post("/api/uploads/start",json.dumps({"name":"test.mp4","size":6}))
                        action="/api/projects/"+job["id"]+"/"
                        chunk="/api/uploads/"+job["id"]+"/chunk?offset="
                        self.assertEqual(post(chunk+"0",b"abc")[1]["received"],3)
                        self.assertEqual(post(action+"pause")[1]["status"],"paused")
                        self.assertEqual(post(chunk+"3",b"def")[0],409)
                        if finish:
                            self.assertEqual(post(action+"resume")[1]["received"],3)
                            self.assertEqual(post(chunk+"3",b"def")[1]["status"],"processing")
                            self.assertEqual((Path(temp)/job["id"]/"source.mp4").read_bytes(),b"abcdef")
                        else:
                            self.assertEqual(post(action+"cancel")[1]["status"],"cancelled")
                            self.assertFalse((Path(temp)/job["id"]/"source.mp4").exists())
                    self.assertEqual(submit.call_count,1)
                finally:
                    client.close()
                    server.shutdown()
                    thread.join()

    def test_ranks_multiple_distinct_moments(self):
        energy = np.array([0.1]*9 + [1]*10 + [0.2]*20 + [0.9]*13 + [0.3]*8)
        options = studio.settings({"maxClips": 3})
        results = studio.highlights(60, [], energy, energy[::-1], options)
        self.assertGreaterEqual(len(results), 2)
        for left, right in zip(sorted(results, key=lambda r: r[1]), sorted(results, key=lambda r: r[1])[1:]):
            self.assertLessEqual(left[2], right[1] + .02)

    def test_media_host_and_settings_validation(self):
        watch = "https://www.youtube.com/watch?v=v5jVX0QYwQo"
        for link in ("https://youtu.be/v5jVX0QYwQo?si=share", "https://youtube.com/playlist?list=RDv5jVX0QYwQo&playnext=1",
                     "https://youtube.com/shorts/v5jVX0QYwQo", watch + "&list=RDdifferentID"):
            self.assertEqual(studio.check_url(link), watch)
        with self.assertRaisesRegex(ValueError, "playlist"):
            studio.check_url("https://www.youtube.com/playlist?list=PLexample")
        self.assertIn("instagram.com", studio.check_url("https://www.instagram.com/reel/example/"))
        for bad in ("https://youtube.com.invalid/video", "http://127.0.0.1/v", "file:///video.mp4"):
            with self.assertRaises(ValueError):
                studio.check_url(bad)
        with self.assertRaises(ValueError):
            studio.settings({"musicVolume": 2})

    def test_recover_existing_import(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as tmp, patch.object(studio, "DATA", Path(tmp)), patch.object(studio.WORKERS, "submit") as scheduled:
            folder, _ = studio.new_job("https://www.youtube.com/watch?v=v5jVX0QYwQo", "My video", studio.settings({"maxClips": 2}))
            studio.update(folder, status="failed", stage="Import failed", error="Sign-in required")
            with studio.ThreadingHTTPServer(("127.0.0.1", 0), studio.StudioHandler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                conn = http.client.HTTPConnection(*server.server_address)
                def send(path, data):
                    conn.request("POST", path, data, {"Content-Type": "application/json"})
                    reply = conn.getresponse()
                    return reply.status, json.loads(reply.read())
                try:
                    route = "/api/projects/" + folder.name + "/source"
                    code, _ = send(route, json.dumps({"url": "https://example.com/not-a-video"}))
                    self.assertEqual(code, 400)
                    self.assertEqual(studio.read_state(folder)["status"], "failed")
                    body = json.dumps({"name":"original.mp4","size":3,"options":{"maxClips":20}})
                    code, job = send(route, body)
                    self.assertEqual((code, job["id"], job["options"]["maxClips"]), (202, folder.name, 2))
                    self.assertIn("youtube.com", job["originalUrl"])
                    self.assertEqual(send(route, body)[0], 409)
                    code, job = send("/api/uploads/"+folder.name+"/chunk?offset=0", b"abc")
                    self.assertEqual((code, job["status"], scheduled.call_count), (200, "processing", 1))
                finally:
                    conn.close()
                    server.shutdown()

    def test_srt_times_are_relative_to_clip(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as directory:
            path = Path(directory) / "clip-1.srt"
            text = studio.caption_file(path, [(10, 10.5, "यह"), (10.6, 11.2, "जीत")], 9.9, 12)
            self.assertEqual(text, "यह जीत")
            self.assertIn("00:00:00,100 --> 00:00:01,300", path.read_text("utf-8"))

    def test_range_serving_and_cross_origin_protection(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as directory, patch.object(studio, "DATA", Path(directory)):
            job, state = studio.new_job("file", "Media test", studio.settings({}))
            (job / "clip-1.mp4").write_bytes(b"123456789")
            with studio.ThreadingHTTPServer(("127.0.0.1", 0), studio.StudioHandler) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                addr = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    addr.request("GET", "/api/projects")
                    self.assertEqual(json.load(addr.getresponse())["projects"][0]["id"], state["id"])
                    addr.request("GET", f"/output/{job.name}/clip-1.mp4", headers={"Range": "bytes=2-4"})
                    response = addr.getresponse()
                    self.assertEqual((response.status, response.read()), (206, b"345"))
                    bundle = f"/api/projects/{job.name}/bundle"
                    addr.request("GET", bundle)
                    response = addr.getresponse()
                    self.assertEqual(response.status, 409)
                    response.read()
                    studio.write_transcript(job / "transcript.txt", [(1.5, 2, "जीत")])
                    (job / "clip-1.srt").write_text("subtitles", encoding="utf-8")
                    (job / "clip-2.mp4").write_bytes(b"second")
                    clips = [{"id": f"clip-{i}", "title": f"Highlight {i}", "description": "A close finish.", "tags": ["#जीत"]} for i in (1, 2)]
                    studio.update(job, status="completed", clips=clips)
                    addr.request("GET", bundle)
                    response = addr.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn("attachment;", response.getheader("Content-Disposition"))
                    with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertEqual(archive.read("clip-2/clip-2.mp4"), b"second")
                        self.assertEqual(archive.read("clip-1/clip-1.srt"), b"subtitles")
                        self.assertIn("#जीत", archive.read("clip-2/post.txt").decode())
                        self.assertIn("00:00:01,500", archive.read("transcript.txt").decode())
                        self.assertEqual(len(json.loads(archive.read("project.json"))["clips"]), 2)
                    self.assertEqual(list(job.glob("*.zip")), [])
                    addr.request("POST", "/api/projects", headers={"Origin": "https://other.example"})
                    self.assertEqual(addr.getresponse().status, 403)
                finally:
                    addr.close()
                    server.shutdown()
                    thread.join()


if __name__ == "__main__":
    unittest.main()
