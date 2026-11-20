import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cloud_import
import local_engine as studio


class SavedSourceTests(unittest.TestCase):
    video = "https://www.youtube.com/watch?v=v5jVX0QYwQo"
    short_url = "https://youtu.be/v5jVX0QYwQo"
    original = "https://media.example/creator.mp4"

    def setUp(self):
        self.library = Path(self.enterContext(tempfile.TemporaryDirectory(dir=studio.ROOT)))
        self.options = studio.settings({"quality":"480", "maxClips":1})
        self.prior, _ = studio.new_job(self.original, "Race", self.options, self.library)
        self.current, _ = studio.new_job(self.video, "Importing", self.options, self.library)
        studio.update(self.prior, status="completed", originalUrl=self.short_url)

    def challenge(self, text="Sign in to confirm you're not a bot"):
        yt = self.enterContext(patch.object(studio.yt_dlp, "YoutubeDL"))
        yt.return_value.__enter__.return_value.extract_info.side_effect = studio.yt_dlp.utils.DownloadError(text)

    def test_saved_original_used_only_for_same_video_after_confirmed_denial(self):
        self.challenge()
        with patch.object(cloud_import, "download", return_value={"file":"source.mp4"}) as download, \
             patch.object(cloud_import, "publisher_source") as publisher, patch.object(studio, "inspect_media"):
            media = studio.download_source(self.video, self.current, self.options)
        self.assertEqual(media["title"], "Race")
        self.assertEqual(media["sourceFileLink"], self.original)
        self.assertEqual(download.call_args.args[:2], (self.original, self.current))
        publisher.assert_not_called()

    def test_expired_saved_link_falls_through_to_publisher(self):
        self.challenge()
        published = "https://publisher.example/official.mp4"
        with patch.object(cloud_import, "download", side_effect=[ValueError("Expired URL"), {"file":"source.mp4"}]) as download, \
             patch.object(cloud_import, "publisher_source", return_value=(published, "Published by creator")) as publisher:
            media = studio.download_source(self.video, self.current, self.options)
        self.assertEqual([call.args[0] for call in download.call_args_list], [self.original,published])
        publisher.assert_called_once_with(self.video, studio.EXTENSIONS, quality="480")
        self.assertEqual(media["sourceFileLink"], published)

    def test_omits_wrong_id_expired_projects_and_other_workspaces(self):
        self.assertEqual(studio.completed_youtube_projects(self.library,"https://www.youtube.com/watch?v=aaaaaaaaaaa"), [])
        self.assertEqual(studio.completed_youtube_projects(self.current,self.video), [])
        with patch.dict(os.environ, {"VIRALO_SITE_ORIGIN":"https://studio.example"}), \
             patch.dict("sys.modules", {"project_retention": SimpleNamespace(expired=lambda state: True)}):
            self.assertEqual(studio.completed_youtube_projects(self.library,self.video), [])

    def test_generic_error_does_not_trigger_recovery(self):
        self.challenge("The recording is private")
        with patch.object(cloud_import, "download") as download, patch.object(cloud_import, "publisher_source") as publisher:
            with self.assertRaisesRegex(ValueError, "platform could not"):
                studio.download_source(self.video, self.current, self.options)
        download.assert_not_called()
        publisher.assert_not_called()

    def test_reuse_returns_original_completed_project_and_checks_artifacts(self):
        output = self.prior / "clip-1.mp4"
        studio.ffmpeg(["-f","lavfi","-i","color=red:s=64x64:d=2","-c:v","libx264",output], self.prior)
        prefix = "/output/" + self.prior.name + "/"
        clip = {"id":"clip-1", "url":prefix+"clip-1.mp4", "duration":2, "fileSize":output.stat().st_size}
        studio.update(self.prior, clips=[clip])
        with patch.object(studio, "DATA", self.library), patch.object(studio.WORKERS, "submit") as submit:
            with studio.ThreadingHTTPServer(("127.0.0.1",0),studio.StudioHandler) as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                conn = http.client.HTTPConnection(*server.server_address)
                try:
                    body = dict(self.options, url=self.short_url)
                    conn.request("POST", "/api/projects", json.dumps(body), {"Content-Type":"application/json"})
                    response = conn.getresponse()
                    project = json.loads(response.read())
                    self.assertEqual(response.status, 200)
                    self.assertTrue(project["reused"])
                    self.assertEqual(project["id"], self.prior.name)
                    submit.assert_not_called()
                finally:
                    conn.close()
                    server.shutdown()
                    thread.join()
        self.assertIsNone(studio.reusable_edit(self.library, self.video, dict(self.options,quality="1080")))
        output.write_bytes(b"truncated")
        self.assertIsNone(studio.reusable_edit(self.library, self.video, self.options))
        output.unlink()
        self.assertIsNone(studio.reusable_edit(self.library, self.video, self.options))
