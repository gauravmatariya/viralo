"""Find reusable, recently ranked instrumental music on ccMixter."""
import functools
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlsplit

import av
import requests

LIMIT = 12 * 1024 * 1024
MOOD_TAGS = {
    "pulse": {"beat", "dance", "hip_hop", "electronic", "funk"},
    "cinematic": {"cinematic", "orchestral", "film", "dramatic", "strings"},
    "lofi": {"chill", "downtempo", "ambient", "acoustic", "jazz"},
}


def _official(url, prefix):
    parts = urlsplit(url)
    return (parts.scheme == "https" and parts.netloc == "ccmixter.org" and
            parts.path.startswith(prefix) and ".." not in parts.path and not parts.query and not parts.fragment)


@functools.lru_cache(maxsize=2)
def _recent(bucket):
    try:
        response = requests.get("https://ccmixter.org/api/query",
            params=dict(f="json", lic="by", sort="rank", ord="DESC", limit=12, tags="instrumental", sinced="6 months ago"),
            timeout=(2, 4), allow_redirects=False)
        if response.status_code != 200:
            return []
        tracks = []
        for row in response.json():
            licence = row.get("license_url", "").replace("http://", "https://", 1)
            if not re.fullmatch(r"https://creativecommons\.org/licenses/by/(?:[1-4]\.0|2\.5)/", licence):
                continue
            source = row["file_page_url"]
            name, artist = row["upload_name"].strip(), row["user_real_name"].strip()
            if not name or not artist or not _official(source, "/files/"):
                continue
            for f in row["files"]:
                url = f.get("download_url", "")
                if _official(url, "/content/") and url.lower().endswith(".mp3") and 0 < int(f["file_rawsize"]) <= LIMIT:
                    tracks.append((str(int(f["file_id"])), name, artist, source, licence, url,
                                   set(re.findall(r"[a-z_]+", str(row.get("upload_tags","")).lower()))))
                    break
        return tracks
    except (ValueError, TypeError, KeyError, AttributeError, requests.RequestException):
        return []


def _download(directory, ident, url):
    path = directory / (ident + ".mp3")
    if not path.is_file():
        try:
            with tempfile.TemporaryDirectory(dir=directory) as tmp, requests.get(
                    url, stream=True, timeout=(3, 4), allow_redirects=False) as response:
                if response.status_code != 200:
                    return None
                partial = Path(tmp) / "music.mp3"
                deadline = time.monotonic() + 12
                with partial.open("wb") as out:
                    for chunk in response.iter_content(65536):
                        if out.tell() + len(chunk) > LIMIT or time.monotonic() > deadline:
                            return None
                        out.write(chunk)
                with av.open(str(partial), format="mp3", options={"protocol_whitelist":"file"}) as audio:
                    if not audio.streams.audio or not audio.duration:
                        return None
                os.replace(partial, path)
        except (OSError, ValueError, av.error.FFmpegError, requests.RequestException):
            return None
    return path


@functools.lru_cache(maxsize=6)
def _select(library, mood, bucket):
    candidates = _recent(bucket)
    directory = library / "catalogue-audio"
    directory.mkdir(exist_ok=True, parents=True)
    path = None
    if candidates:
        ident, name, artist, page, licence, url, _ = max(candidates, key=lambda t: len(t[6] & MOOD_TAGS.get(mood,set())))
        path = _download(directory, ident, url)
    if path is None:
        name, ident = {"cinematic": ("Impact Prelude", "USUAN1100617"),
                       "lofi": ("Carefree", "USUAN1400037")}.get(mood, ("Wallpaper", "USUAN1100843"))
        artist = "Kevin MacLeod (incompetech.com)"
        licence = "https://creativecommons.org/licenses/by/4.0/"
        page = "https://incompetech.com/music/royalty-free/index.html?isrc=" + ident
        path = Path(__file__).resolve().parent / "engine-assets" / "music" / (ident + ".m4a")
    if not path.is_file():
        return None
    label = f"{name} — {artist}"
    credit = f'Music: "{name}" by {artist}. {page} · CC BY {licence.rstrip("/").split("/")[-1]} {licence} · Excerpt mixed with video.'
    # Keep recent downloads for offline reuse without building an unbounded collection.
    for old in directory.glob("*.mp3"):
        if old != path:
            try:
                if time.time() - old.stat().st_mtime > 7 * 86400:
                    old.unlink()
            except OSError:
                pass
    return {"mood": None, "file": path, "label": label, "credit": credit}


def popular_track(library, mood):
    try:
        return _select(library, mood, int(time.time() // 1800))
    except OSError:
        return None
