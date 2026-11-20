"""Music that the desktop editor can mix into an export."""
import functools
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unicodedata
import urllib.request

import av


APPLE_CHART = "https://rss.marketingtools.apple.com/api/v2/in/music/most-played/25/songs.json"
MAX_UPLOAD = 32 * 1024 * 1024
FORMATS = {".mp3": "mp3", ".wav": "wav", ".m4a": "mov", ".aac": "aac", ".ogg": "ogg", ".flac": "flac"}
MOODS = {"pulse": "Original · Upbeat", "lofi": "Original · Lo-fi", "cinematic": "Original · Cinematic"}
TRACK_ID = re.compile(r"[0-9a-f]{64}")


def valid_choice(choice):
    return isinstance(choice, str) and (choice in ("auto", "chart", "popular", *MOODS) or bool(TRACK_ID.fullmatch(choice)))


@functools.lru_cache(maxsize=2)
def _chart(bucket):
    try:
        with urllib.request.urlopen(APPLE_CHART, timeout=3) as response:
            rows = json.loads(response.read(256000))["feed"]["results"]
        return [{"id": row["id"], "title": row["name"], "artist": row["artistName"], "rank": rank}
                for rank, row in enumerate(rows[:25], 1)
                if all(isinstance(row.get(key), str) and row[key] for key in ("id", "name", "artistName"))]
    except (ValueError, OSError, TypeError, KeyError, AttributeError, http.client.HTTPException):
        return []


def chart():
    return _chart(int(time.time() // 900))


def tracks(library):
    items = []
    for info in (library / "soundtracks").glob("*/info.json"):
        if not TRACK_ID.fullmatch(info.parent.name) or not (info.parent / "audio.m4a").is_file():
            continue
        try:
            item = json.loads(info.read_text("utf-8"))
            if item["id"] == info.parent.name and isinstance(item["title"], str):
                items.append(item)
        except (ValueError, KeyError, OSError, TypeError):
            continue
    return sorted(items, key=lambda item: item["title"].casefold())


def import_audio(library, ffmpeg, filename, data, chart_id=None):
    if not data or len(data) > MAX_UPLOAD:
        raise ValueError("Choose an audio file up to 32 MB.")
    fmt = FORMATS.get(Path(filename).suffix.lower())
    if not fmt:
        raise ValueError("Choose MP3, M4A, AAC, WAV, FLAC or Ogg audio.")
    song = None
    if chart_id:
        song = next((s for s in chart() if s["id"] == chart_id), None)
        if not song:
            raise ValueError("The chart has changed. Refresh the song list and choose again.")
    title, artist = Path(filename).stem[:160], ""
    if " - " in title:
        artist, title = title.split(" - ", 1)
    try:
        with av.open(io.BytesIO(data), format=fmt, options={"protocol_whitelist": "pipe"}) as sound:
            if not sound.streams.audio:
                raise ValueError("This file has no audio track.")
            tags = {k.lower(): v for k, v in sound.metadata.items()}
            title = (tags.get("title") or title)[:160]
            artist = (tags.get("artist") or artist)[:160]
    except (ValueError, OSError):
        raise ValueError("The selected file does not contain readable audio.") from None
    if song:
        title, artist = song["title"], song["artist"]
    ident = hashlib.sha256((chart_id or "").encode() + b"\0" + data).hexdigest()
    directory = library / "soundtracks"
    directory.mkdir(exist_ok=True, parents=True)
    final = directory / ident
    if final.exists():
        return json.loads((final / "info.json").read_text("utf-8"))
    with tempfile.TemporaryDirectory(dir=directory) as pending:
        stage = Path(pending) / ident
        stage.mkdir()
        # Decode only the supplied bytes. Store one bounded audio-only AAC file for quick reuse.
        source = Path(pending) / "input"
        source.write_bytes(data)
        command = [ffmpeg, "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file", "-f", fmt,
                   "-i", str(source), "-map", "0:a:0", "-vn", "-t", "120", "-af", "loudnorm=I=-16:TP=-1.5:LRA=8",
                   "-map_metadata", "-1", "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "160k", str(stage / "audio.m4a")]
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        except subprocess.TimeoutExpired:
            raise ValueError("Could not prepare this audio. Try a shorter file.") from None
        if result.returncode:
            raise ValueError("Could not decode this audio. Try an MP3 or WAV file.")
        with av.open(str(stage / "audio.m4a")) as music:
            if not music.streams.audio or not music.duration:
                raise ValueError("The selected track is empty.")
        item = {"id": ident, "title": title, "artist": artist, "chartId": chart_id}
        (stage / "info.json").write_text(json.dumps(item, ensure_ascii=False), "utf-8")
        try:
            os.rename(stage, final)
        except OSError:
            if not (final / "info.json").is_file():
                raise
            return json.loads((final / "info.json").read_text("utf-8"))
    return item


def _name(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def match_chart(items, song):
    for item in items:
        if item.get("chartId") == song["id"] or (
                _name(item["title"]) == _name(song["title"]) and
                _name(item.get("artist") or "") == _name(song["artist"])):
            return item
    return None


def select_track(library, choice, mood):
    if choice in MOODS:
        mood = choice
    original = {"mood": mood, "label": MOODS.get(mood, "Original"), "file": None}
    if choice == "popular":
        from free_catalogue import popular_track
        return popular_track(library, mood) or original
    if choice == "auto" or choice in MOODS:
        return original
    items = tracks(library)
    item, rank = None, None
    if choice == "chart" and items:
        for song in chart():
            item = match_chart(items, song)
            if item:
                rank = song["rank"]
                break
    elif choice != "chart":
        item = next((track for track in items if track["id"] == choice), None)
        if item is None:
            raise ValueError("The selected music file is unavailable. Choose another soundtrack in Editing presets.")
    if item is None:
        return original
    label = " — ".join(filter(None, (item["title"], item.get("artist"))))
    if rank:
        label += f" · #{rank} on Apple Music India"
    return {"mood": None, "label": label, "file": library / "soundtracks" / item["id"] / "audio.m4a"}
