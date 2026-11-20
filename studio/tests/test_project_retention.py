import datetime
import json
from pathlib import Path
import tempfile
import unittest

import project_retention as retention


class RetentionTests(unittest.TestCase):
    def test_deadline_is_inclusive_and_does_not_touch_siblings(self):
        now = datetime.datetime.now(retention.UTC)
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            for ident, extra in [("a"*32, {"expiresAt": now.isoformat()}),
                                 ("b"*32, {"expiresAt": (now + datetime.timedelta(seconds=30)).isoformat()}),
                                 ("c"*32, {})]:
                folder = library / ident
                folder.mkdir()
                (folder / "project.json").write_text(json.dumps(dict(id=ident, **extra)))
                (folder / "clip-1.mp4").write_bytes(b"clip")
            target = "a"*32
            self.assertFalse(retention.purge(library, target, now - datetime.timedelta(microseconds=1)))
            self.assertTrue(retention.purge(library, target, now))
            self.assertTrue(retention.purge(library, target, now))
            retention.sweep(library)
            self.assertEqual({p.name for p in library.iterdir()}, {"b"*32, "c"*32})
            with self.assertRaises(ValueError):
                retention.purge(library, "../")

    def test_retry_after_interrupted_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            trash = library / (".expiring-" + "d"*32)
            trash.mkdir()
            (trash / "clip-1.mp4").write_bytes(b"clip")
            retention.sweep(library)
            self.assertFalse(trash.exists())
