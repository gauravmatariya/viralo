import io
import json
import unittest
from unittest.mock import patch
import urllib.parse

import publisher_nasa as nasa


VIDEO = "CvjoIVZdAT4"
OTHER = "aD1OQ9UBwuU"


def medium(name, width, height, domain="svs.gsfc.nasa.gov"):
    return {"instance": {"url": "http://" + domain + "/vis/" + name, "media_type": "Movie",
                         "width": width, "height": height}}


def group(video, *movies):
    return {"widget": "Video player", "description": '<a href="https://www.youtube.com/watch?v=' + video + '">Video</a>',
            "items": list(movies)}


class Response(io.BytesIO):
    def __init__(self, doc=None, size=1024):
        super().__init__(json.dumps(doc).encode())
        self.headers = {"Content-Length": str(size)}


class NasaPublisherTests(unittest.TestCase):
    def test_oembed_title_selects_matching_media_group_and_best_rendition_under_cap(self):
        calls = []
        def fetch(url, deadline, method="GET"):
            calls.append((url, method))
            parts = urllib.parse.urlsplit(url)
            if parts.path == "/oembed":
                self.assertEqual(urllib.parse.parse_qs(parts.query)["url"], ["https://www.youtube.com/watch?v=" + VIDEO])
                return Response({"author_name": "NASA Scientific Visualization Studio", "title": "A Narrated Tour of the Moon"})
            if parts.path == "/api/search/":
                self.assertEqual(urllib.parse.parse_qs(parts.query)["search"], ["narrated tour moon"])
                return Response({"results": [{"id": 999, "title": "Moon maps"},
                                             {"id": 123, "title": "A Narrated Tour of the Moon"}]})
            if parts.path == "/api/123/":
                return Response({"title": "A Narrated Tour of the Moon", "media_groups": [
                    group(OTHER, medium("wrong_video.mp4", 1280, 720)),
                    group(VIDEO, medium("large.mp4", 1920, 1080), medium("compact.webm", 1280, 720),
                          medium("original_prores.mov", 1280, 720), medium("small.m4v", 640, 360))]})
            self.assertEqual((url, method), (nasa.SVS + "/vis/compact.webm", "HEAD"))
            return Response()

        with patch.object(nasa, "_open", side_effect=fetch):
            self.assertEqual(nasa.source_for(VIDEO, "", "720"),
                             (nasa.SVS + "/vis/compact.webm", "A Narrated Tour of the Moon"))
        self.assertEqual(len(calls), 4)

    def test_known_other_publisher_needs_no_request(self):
        with patch.object(nasa, "_open") as fetch:
            self.assertIsNone(nasa.source_for(VIDEO, "", "720", "Unrelated channel", "Moon footage"))
        fetch.assert_not_called()

    def test_explicit_svs_page_rejects_wrong_video_ambiguous_group_and_non_nasa_file(self):
        ambiguous = group(VIDEO, medium("ambiguous.mp4", 1280, 720))
        ambiguous["caption"] = '<a href="https://youtu.be/' + OTHER + '">Another version</a>'
        page = {"media_groups": [group(OTHER, medium("wrong.mp4", 1280, 720)), ambiguous,
                                 group(VIDEO, medium("unauthorized.mp4", 1280, 720, "outside.example"))]}
        with patch.object(nasa, "_open", return_value=Response(page)) as fetch:
            self.assertIsNone(nasa.source_for(VIDEO, "More at https://svs.gsfc.nasa.gov/123/.", "1080"))
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args.args[0], nasa.SVS + "/api/123/")

    def test_selects_smaller_rendition_when_file_exceeds_limit(self):
        page = {"title": "Moon", "media_groups": [group(VIDEO, medium("full.mp4", 1920, 1080),
                                                         medium("smaller.mp4", 1280, 720))]}
        with patch.object(nasa, "_open", side_effect=[Response(page), Response(size=nasa.MAX_MOVIE_BYTES + 1),
                                                      Response()]):
            self.assertEqual(nasa.source_for(VIDEO, "https://svs.gsfc.nasa.gov/123", "2160"),
                             (nasa.SVS + "/vis/smaller.mp4", "Moon"))

    def test_declined_request_falls_back_to_normal_import_flow(self):
        with patch.object(nasa, "_open", side_effect=TimeoutError()):
            self.assertIsNone(nasa.source_for(VIDEO, "", "1080"))


if __name__ == "__main__":
    unittest.main()
