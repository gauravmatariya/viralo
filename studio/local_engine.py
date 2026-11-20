"""Viralo's single-user video studio. Run with python local_engine.py."""
import argparse
import base64
import bisect
import collections
import concurrent.futures
import contextlib
import datetime
import functools
import http.client
import importlib.util
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import wave
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import av
import imageio_ffmpeg
import numpy as np
import yt_dlp
import groq_client
import long_video
import project_retention


ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
DATA = Path(os.environ.get("VIRALO_DATA_DIR", ROOT / ".viralo")).resolve()
MODEL = Path(os.environ.get("VIRALO_WHISPER_MODEL", ROOT / "models" / "whisper-tiny"))
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
WORKERS = concurrent.futures.ThreadPoolExecutor(max_workers=1)
IMPORTS = concurrent.futures.ThreadPoolExecutor(max_workers=2)
EXPORT_SLOT = threading.BoundedSemaphore(1)
LOCK = threading.RLock()
DOWNLOADS = {}
CHUNK_SIZE = 2 * 1024 * 1024
EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".3gp", ".ts", ".mpeg", ".mpg"}
PLATFORMS = ("youtube.com", "youtu.be", "instagram.com", "twitch.tv", "vimeo.com",
             "tiktok.com", "twitter.com", "x.com", "facebook.com", "fb.watch", "dailymotion.com", "loom.com")
RATIOS = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (720, 720), "4:5": (720, 900)}
DURATIONS = {"auto": None, "short": 22, "medium": 45, "long": 75, "extended": 120}
UPLOAD_LIMIT = 8 * 1024 ** 3


def settings(data):
    if not isinstance(data, dict):
        raise ValueError("The editing settings must be a JSON object.")
    opts = {"aspectRatio": data.get("aspectRatio", "9:16"), "duration": data.get("duration", "auto"),
            "quality": str(data.get("quality", "720")), "style": data.get("style", "auto"),
            "framing": data.get("framing", "auto"),
            "editPace": data.get("editPace", "auto"),
            "language": data.get("language", "auto"), "maxClips": data.get("maxClips") or 6,
            "keywords": str(data.get("keywords", ""))[:500], "musicVolume": data.get("musicVolume", 0.18),
            "importMode": "full" if data.get("importMode") == "full" else "fast"}
    VALID_STYLES = (
        "auto", "clean", "punch", "cinema",
        "hyper_viral", "gaming_montage", "podcast_pro",
        "cinematic_trailer", "documentary_story", "tech_futuristic",
        "meme_pop", "minimal_luxury", "travel_sync"
    )
    if (opts["quality"] not in ("480","720","1080","1440","2160") or opts["style"] not in VALID_STYLES
            or opts["framing"] not in ("auto","fit","fill","gameplay") or opts["editPace"] not in ("auto","original")):
        raise ValueError("Choose a supported quality and editing style.")
    if opts["aspectRatio"] not in RATIOS or opts["duration"] not in DURATIONS:
        raise ValueError("Choose a supported aspect ratio and clip duration.")
    if not isinstance(opts["language"], str) or not re.fullmatch(r"auto|[a-z]{2,3}", opts["language"]):
        raise ValueError("Choose a supported spoken language.")
    if type(opts["maxClips"]) is not int or not 1 <= opts["maxClips"] <= 30:
        raise ValueError("Choose between 1 and 30 clips.")
    if not isinstance(opts["musicVolume"], (int, float)) or not 0 <= opts["musicVolume"] <= 1:
        raise ValueError("Choose a music volume from 0 to 1.")
    from soundtracks import valid_choice
    opts["soundtrack"] = data.get("soundtrack", "auto")
    if not valid_choice(opts["soundtrack"]):
        raise ValueError("Choose an available soundtrack.")
    for key, default in (("music", True), ("captions", True), ("headlines", True), ("reactions", True)):
        opts[key] = data.get(key, default)
        if type(opts[key]) is not bool:
            raise ValueError(f"The {key} option should be on or off.")
    return opts


def check_url(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError("Paste a public video link.")
    url = urllib.parse.urlsplit(value.strip())
    host = (url.hostname or "").lower()
    from cloud_import import file_link
    if file_link(url.geturl(), EXTENSIONS):
        return url.geturl()
    if (url.scheme not in {"http", "https"} or url.username or url.password or url.port
            or not any(host == site or host.endswith("." + site) for site in PLATFORMS)
            or not url.path.strip("/")):
        raise ValueError("Paste a public video link from a supported platform, or upload the video file.")
    if host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com"):
        query = urllib.parse.parse_qs(url.query)
        parts = url.path.strip("/").split("/")
        video = query.get("v", [""])[0]
        if host == "youtu.be":
            video = parts[0]
        elif parts[0] in ("shorts", "embed", "live") and len(parts) == 2:
            video = parts[1]
        elif parts[0] == "playlist" and not video:
            mix = re.fullmatch(r"RD([A-Za-z0-9_-]{11})", query.get("list", [""])[0])
            if not mix:
                raise ValueError("This is a playlist. Open the video you want in YouTube and paste its Share link.")
            video = mix[1]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            raise ValueError("Choose a single YouTube video and paste its Share link.")
        return "https://www.youtube.com/watch?v=" + video
    return url.geturl()


def can_replace_source(state):
    return state["status"] == "needs_source" or (
        state["status"] == "failed" and state["stage"] == "Import failed"
        and state["source"].startswith(("http://", "https://")))


def youtube_title(url):
    if not url.startswith("https://www.youtube.com/watch?v="):
        return None
    try:
        query = urllib.parse.urlencode({"format": "json", "url": url})
        with urllib.request.urlopen("https://www.youtube.com/oembed?" + query, timeout=3) as response:
            title = json.loads(response.read(32768)).get("title")
            return title[:200] if isinstance(title, str) else None
    except (OSError, ValueError):
        return None


def read_state(folder):
    with LOCK:
        return json.loads((folder / "project.json").read_text("utf-8"))


def project_view(folder):
    state = read_state(folder)
    if state["status"] == "processing" and state["stage"] == "Importing video":
        with contextlib.suppress(OSError, ValueError):
            state["transfer"] = json.loads((folder / "transfer.json").read_text("utf-8"))
    return state


def save_state(folder, state):
    with LOCK:
        temp = folder / "project.json.tmp"
        temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        # Windows may briefly hold a shared file handle after another process reads progress.
        for attempt in range(6):
            try:
                os.replace(temp, folder / "project.json")
                return
            except PermissionError:
                if os.name != "nt" or attempt == 5:
                    raise
                time.sleep(.02 * (2 ** attempt))


def update(folder, **fields):
    with LOCK:
        state = read_state(folder)
        state.update(fields)
        save_state(folder, state)
        return state


def new_job(source, title, opts, library=None):
    job_id = uuid.uuid4().hex
    folder = (library or DATA) / job_id
    state = {"id": job_id, "title": title, "source": source, "options": opts, "status": "processing",
             "stage": "Queued", "progress": 0, "clips": [], "warnings": [], "pollAfter": 2,
             "sourceRecovery": True, "reelEditor": True, "groqRelay": True, "speechProviders": [],
             "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if os.environ.get("VIRALO_RETENTION") == "1":
        project_retention.register(state)
    elif not os.environ.get("VIRALO_SITE_ORIGIN"):
        state["expiresAt"] = project_retention.deadline(state)
    folder.mkdir(parents=True)
    save_state(folder, state)
    return folder, state


def completed_youtube_projects(library, watch_url):
    """Find completed projects for this exact canonical video in the active workspace."""
    if not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", watch_url):
        return []
    matches = []
    for project in library.glob("*/project.json"):
        folder = project.parent
        if not re.fullmatch(r"[a-f0-9]{32}", folder.name) or folder.resolve().parent != library.resolve():
            continue
        try:
            state = read_state(folder)
            if project_retention.expired(state):
                continue
            if (state["id"] == folder.name and state["status"] == "completed"
                    and check_url(state.get("originalUrl") or state["source"]) == watch_url):
                matches.append(state)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return sorted(matches, key=lambda state: str(state.get("createdAt", "")), reverse=True)


def reusable_edit(library, watch_url, opts):
    for state in completed_youtube_projects(library, watch_url):
        if state.get("options") != opts or not state.get("clips"):
            continue
        folder = library / state["id"]
        try:
            for clip in state["clips"]:
                name = clip["id"]
                if not re.fullmatch(r"clip-\d+", name) or clip["url"] != f"/output/{folder.name}/{name}.mp4":
                    break
                output = folder / (name + ".mp4")
                if clip.get("fileSize") and output.stat().st_size != clip["fileSize"]:
                    break
                duration, _ = inspect_media(output)
                if abs(duration - float(clip["duration"])) > 1:
                    break
                if clip.get("subtitleUrl") and not (folder / (name + ".srt")).is_file():
                    break
            else:
                return state
        except (OSError, ValueError, TypeError, KeyError, av.error.FFmpegError):
            continue
    return None


def replay_windows(meta, opts):
    duration = meta.get("duration") or 0
    count = opts["maxClips"]
    length = (DURATIONS[opts["duration"]] or 38) + 10
    if (meta.get("extractor_key") != "Youtube" or opts.get("importMode") == "full"
            or opts["keywords"].strip() or duration < max(300, 2 * length * count)):
        return []
    peaks = [p for p in meta.get("heatmap") or [] if all(isinstance(p.get(k), (float, int))
             and math.isfinite(p[k]) for k in ("value", "start_time", "end_time")) and p["value"] > 0]
    windows = []
    for p in sorted(peaks, key=lambda p: -p["value"]):
        center = (p["start_time"] + p["end_time"]) / 2
        start = max(0, min(duration-length, round(center-length/2)))
        if all(start >= w["end"] or start+length <= w["start"] for w in windows):
            windows.append({"start":start, "end":start+length})
        if len(windows) == count:
            return windows
    return []


def download_source(url, folder, opts):
    # yt-dlp's section downloader probes the executable by name on PATH.
    binary_dir = ROOT / ".runtime" / "media-bin"
    binary_dir.mkdir(parents=True, exist_ok=True)
    exe = binary_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not exe.exists():
        try:
            os.link(FFMPEG, exe)
        except OSError:
            shutil.copy2(FFMPEG, exe)
    os.environ["PATH"] = str(binary_dir) + os.pathsep + os.environ.get("PATH", "")
    report_lock = threading.Lock()
    def report(**fields):
        with report_lock:
            tmp = folder / "transfer.tmp"
            tmp.write_text(json.dumps(fields), encoding="utf-8")
            # A Windows browser poll can briefly hold the previous snapshot open.
            with contextlib.suppress(PermissionError):
                os.replace(tmp, folder / "transfer.json")
    last = 0
    def progress(event):
        nonlocal last
        now = time.monotonic()
        if now-last < 1 and event["status"] != "finished":
            return
        last = now
        report(label="Downloading media stream", received=event.get("downloaded_bytes") or 0,
               total=event.get("total_bytes") or event.get("total_bytes_estimate"),
               speed=event.get("speed"), eta=event.get("eta"))
    report(label="Connecting to the video platform")
    from cloud_import import file_link, download
    file_url = file_link(url, EXTENSIONS)
    if file_url:
        return download(file_url, folder, UPLOAD_LIMIT, report)
    params = {
        "noplaylist": True, "playlistend": 1, "restrictfilenames": True,
        "outtmpl": str(folder / "source.%(ext)s"),
        "format": "bv*+ba/b", "format_sort": ["res:" + opts.get("quality", "720"), "fps:30", "proto", "vcodec:h264"],
        "ffmpeg_location": str(exe), "merge_output_format": "mp4", "quiet": True, "no_warnings": True,
        "noprogress": True, "concurrent_fragment_downloads": 4, "progress_hooks":[progress],
        "socket_timeout": 30, "retries": 2, "fragment_retries": 2, "cachedir": False,
        "match_filter": yt_dlp.utils.match_filter_func("!is_live"),
    }
    if shutil.which("node"):
        params["js_runtimes"] = {"node": {"path": shutil.which("node")}}
    try:
        with yt_dlp.YoutubeDL(params) as downloader:
            meta = downloader.extract_info(url, download=False)
            if not meta or meta.get("is_live"):
                raise ValueError("Select a recorded video.")
            windows = replay_windows(meta, opts)
            if windows and all(f.get("protocol") in ("https","http") for f in meta.get("requested_formats") or [meta]):
                def fetch_window(window):
                    target = folder / f"source.section-{window['start']}-{window['end']}.mp4"
                    if not target.exists():
                        section_opts = dict(params, outtmpl=str(target), progress_hooks=[],
                            download_ranges=lambda *_: [{"start_time":window["start"], "end_time":window["end"]}],
                            external_downloader_args={"ffmpeg_i":["-rw_timeout","20000000"]})
                        with yt_dlp.YoutubeDL(section_opts) as partial:
                            partial.process_ie_result(dict(meta), download=True)
                    duration, has_audio = inspect_media(target)
                    if not has_audio or duration < window["end"]-window["start"]-2:
                        target.unlink(missing_ok=True)
                        raise ValueError("Incomplete highlight stream.")
                    return dict(window, file=target.name)
                report(label="Downloading replay highlights", sections=0, count=len(windows))
                try:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(windows))) as pool:
                        futures = [pool.submit(fetch_window,w) for w in windows]
                        formats = meta.get("requested_formats") or [meta]
                        sizes = [f.get("filesize") or f.get("filesize_approx") for f in formats]
                        fraction = sum(w["end"]-w["start"] for w in windows) / meta["duration"]
                        estimate = int(sum(sizes)*fraction) if all(sizes) else None
                        previous, previous_time = 0, time.monotonic()
                        pending=set(futures)
                        while pending:
                            done,pending=concurrent.futures.wait(pending,timeout=1)
                            size=0
                            for file in folder.glob("source.section-*.mp4*"):
                                with contextlib.suppress(FileNotFoundError):
                                    size+=file.stat().st_size
                            now=time.monotonic()
                            speed=max(0,size-previous)/max(.1,now-previous_time)
                            eta=(estimate-size)/speed if estimate and estimate>size and speed else None
                            report(label="Downloading replay highlights", sections=len(windows)-len(pending),
                                   count=len(windows),received=size,total=estimate,estimated=True,speed=speed,eta=eta)
                            previous,previous_time=size,now
                        sections=[future.result() for future in futures]
                    return {"title": meta["title"], "sections": sections, "duration":meta["duration"]}
                except (ValueError, OSError, yt_dlp.utils.DownloadError):
                    report(label="Switching to full video import")
            downloader.process_ie_result(meta, download=True)
        files = [p for p in folder.glob("source.*") if p.stem == "source" and p.suffix.lower() in EXTENSIONS]
        if not files or not meta:
            raise ValueError("No downloadable video was found.")
        return {"file":max(files, key=lambda p:p.stat().st_size).name, "title":meta.get("title") or "Imported video"}
    except Exception as exc:
        if (url.startswith("https://www.youtube.com/watch?v=")
                and "confirm" in str(exc).lower() and "bot" in str(exc).lower()):
            from cloud_import import publisher_source
            tried = set()
            for previous in completed_youtube_projects(folder.parent, url):
                # Original upload filenames cannot serve future edits. Only
                # retry file links explicitly paired with this video.
                saved = previous.get("sourceFileLink") or (previous.get("source") if previous.get("originalUrl") else None)
                if not isinstance(saved, str):
                    continue
                try:
                    link = file_link(saved, EXTENSIONS)
                    if not link or link in tried:
                        continue
                    tried.add(link)
                    report(label="Importing your saved original video link")
                    media = download(link, folder, UPLOAD_LIMIT, report)
                    inspect_media(folder / media["file"])
                    return dict(media, title=previous["title"], sourceFileLink=saved)
                except (OSError, ValueError, http.client.HTTPException, av.error.FFmpegError):
                    if len(tried) >= 2:
                        break
            report(label="Checking the creator's original video link")
            original = publisher_source(url, EXTENSIONS, quality=str(opts["quality"]))
            if original:
                link, title = original
                if link not in tried:
                    media = download(link, folder, UPLOAD_LIMIT, report)
                    if title:
                        media["title"] = title
                    return dict(media, sourceFileLink=link)
            if not os.environ.get("VIRALO_SITE_ORIGIN"):
                raise ValueError("YouTube requires sign-in for this video on this connection. Use an original file or a downloadable video link.") from exc
            raise ValueError("YouTube requires sign-in for this cloud download. Add an original video file or a downloadable file link to continue this project.") from exc
        raise ValueError("The platform could not provide this public video. It may require sign-in, be restricted, or be unavailable from this network. Upload the source file to continue.") from exc


def inspect_media(source):
    with av.open(str(source), options={"protocol_whitelist": "file,pipe"}) as media:
        if not media.streams.video:
            raise ValueError("This file has no video track.")
        video = media.streams.video[0]
        duration = (float(video.duration * video.time_base) if video.duration and video.time_base
                    else (media.duration or 0) / av.time_base)
        if not math.isfinite(duration) or duration < 1:
            raise ValueError("Choose a video at least one second long with a readable duration.")
        return duration, bool(media.streams.audio)


def ffmpeg(args, folder, check=True):
    proc = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)],
                          cwd=folder, capture_output=True)
    if check and proc.returncode:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError("Video processing failed. " + (detail[-1][:240] if detail else "Check the source file."))
    return proc


def signals(source, folder, duration, has_audio, quick_scan=False, speech_pcm=None, source_start=None):
    size = math.ceil(duration)
    args = ["-protocol_whitelist", "file,pipe", "-i", source]
    if source_start is not None:
        args = ["-ss", str(source_start), "-t", str(duration), *args]
    decode = ["-skip_frame","nokey"] if quick_scan else []
    scan = [*decode, *args, "-map","0:v:0", "-an", "-vf", "fps=1,scale=32:18", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    sample_rate = groq_client.SAMPLE_RATE if speech_pcm else 2000
    raw = speech_pcm or folder / "energy.pcm"
    if has_audio:
        scan += ["-map","0:a:0", "-vn", "-ac",1, "-ar",sample_rate, "-f","s16le",raw]
    pixels = ffmpeg(scan, folder).stdout
    frames = np.frombuffer(pixels[:len(pixels)//576*576], dtype=np.uint8).reshape(-1, 576)
    motion = np.zeros(size, dtype=np.float32)
    if len(frames) > 1:
        delta = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=1)
        motion[1:min(len(frames), size)] = delta[:size-1]
    audio = np.zeros(size, dtype=np.float32)
    if has_audio:
        # Raw low-rate samples stay on disk; the matrix view does not retain hours of audio in RAM.
        if raw.stat().st_size >= 2*sample_rate:
            pcm = np.memmap(raw, dtype="<i2", mode="r")
            n = min(len(pcm)//sample_rate, size)
            for start in range(0, n, 60):
                end = min(start + 60, n)
                chunk = pcm[start*sample_rate:end*sample_rate].reshape(-1, sample_rate).astype(np.float32)
                audio[start:end] = np.sqrt(np.mean(chunk*chunk, axis=1))
            del pcm
        if speech_pcm is None:
            raw.unlink(missing_ok=True)
    if source_start is not None:
        return audio, motion
    def scale(array):
        lo, hi = np.percentile(array, (10, 95))
        return np.clip((array-lo) / max(hi-lo, 1), 0, 1)
    return scale(audio), scale(motion)


@functools.lru_cache(maxsize=1)
def speech_model():
    from faster_whisper import WhisperModel
    return WhisperModel(str(MODEL), device="cpu", compute_type="int8",
                        cpu_threads=min(8, os.cpu_count() or 2), local_files_only=True)


def transcribe(source, opts, duration, folder, progress_range=(22, 53), source_start=0, speech_providers=None, prepared_pcm=None):
    relay = groq_client.session_for("transcribe")
    local = (MODEL / "model.bin").is_file() and importlib.util.find_spec("faster_whisper") is not None
    if not local and relay is None:
        return [], "Local speech model is unavailable. Highlights use sound and scene changes."
    pcm_path = folder / "speech.pcm"
    words = []
    last = -1
    if speech_providers is None:
        speech_providers = []
    def report(position, detected_language, provider):
        nonlocal last
        step = int(progress_range[0] + (progress_range[1]-progress_range[0]) * min(1, position / duration))
        added = provider not in speech_providers
        if added:
            speech_providers.append(provider)
        if step > last or added:
            update(folder, progress=step, language=detected_language, speechProviders=speech_providers.copy())
            last = step
    try:
        if prepared_pcm is None:
            ffmpeg(["-ss",str(source_start),"-protocol_whitelist", "file,pipe", "-i", source, "-t",str(duration),"-vn", "-ac", 1,
                    "-ar", groq_client.SAMPLE_RATE, "-f", "s16le", pcm_path], folder)
        else:
            pcm_path = prepared_pcm
        if not pcm_path.stat().st_size:
            return [], "No audio samples were available for speech detection."
        language = None if opts["language"] == "auto" else opts["language"]
        with pcm_path.open("rb") as pcm:
            offset = 0
            bytes_per_second = groq_client.SAMPLE_RATE * 2
            chunk_seconds = groq_client.CHUNK_SECONDS if relay else 300
            while block := pcm.read(chunk_seconds * bytes_per_second):
                block_duration = len(block) / bytes_per_second
                if relay:
                    remote = groq_client.transcribe_pcm(relay, block, language)
                    if remote is not None:
                        timed_words, detected = remote
                        words.extend((offset + a, offset + b, word) for a, b, word in timed_words)
                        offset += block_duration
                        report(offset, detected, "Groq")
                        continue
                    relay = None
                    chunk_seconds = 300
                if not local:
                    return words, "Speech transcription stopped before the end. Remaining highlights use sound and scene changes."
                audio = np.frombuffer(block, dtype="<i2").astype(np.float32) / 32768.0
                result, info = speech_model().transcribe(audio, beam_size=2, vad_filter=True,
                        language=language, word_timestamps=True, condition_on_previous_text=False)
                for segment in result:
                    if segment.no_speech_prob > 0.8 and segment.avg_logprob < -1:
                        continue
                    for word in segment.words or []:
                        if word.word.strip() and word.end > word.start:
                            words.append((offset+word.start, offset+word.end, word.word.strip()))
                    report(offset + segment.end, info.language, "Local")
                offset += block_duration
                report(offset, info.language, "Local")
        return words, "" if words else "No clear speech was detected. Highlights use sound and scene changes."
    except Exception:
        return words, "Speech transcription could not finish. Highlights use sound and scene changes."
    finally:
        pcm_path.unlink(missing_ok=True)


def highlights(total, words, audio, motion, opts, target_length=None):
    length = target_length or DURATIONS[opts["duration"]] or min(38, max(5, total / 3))
    length = min(length, total)
    count = min(opts["maxClips"], max(1, int(total / length + 0.01)))
    starts = {0.0, max(0, total-length)}
    starts.update(np.arange(0, total-length, max(1, length/6)).tolist())
    # Prefer full speech units. Game footage without dialogue still uses the
    # evenly spaced candidate windows scored against audio and motion.
    speech_starts, speech_ends = [], []
    for i, word in enumerate(words):
        if i == 0 or word[0]-words[i-1][1] > .5 or re.search(r"[.!?।][\"']?$", words[i-1][2]):
            speech_starts.append(max(0, word[0]-.12))
            if i:
                speech_ends.append(min(total, words[i-1][1]+.12))
    if words:
        speech_ends.append(min(total, words[-1][1]+.12))
    starts.update(s for s in speech_starts if s <= total-max(3,length*.65))
    # Include exact adjacent windows so coverage remains possible on short sources.
    starts.update(i*length for i in range(count))
    cues = re.compile(r"\b(?:wait|what|why|how|finally|never|best|first|won|surprise|look|clutch|wow|secret)\b|देख|सबसे|कमाल|जीत|क्यों|कैसे|अरे|अचानक", re.I)
    terms = {term.casefold() for term in re.findall(r"[^\W_]+", opts["keywords"])}
    ordered = sorted(starts)
    word_starts = [word[0] for word in words]
    word_ends = [word[1] for word in words]
    boundary_starts = set(speech_starts)
    ranked = []
    for start in ordered:
        end = min(total, start+length)
        boundaries = speech_ends[bisect.bisect_left(speech_ends, start+length*.7):
                                 bisect.bisect_right(speech_ends, min(total, start+length*1.15))]
        if boundaries:
            end = min(boundaries, key=lambda t: abs(t-end))
        left = bisect.bisect_right(word_ends, start)
        right = bisect.bisect_left(word_starts, end)
        speech = " ".join(w[2] for w in words[left:right])
        a, b = int(start), max(int(start)+1, math.ceil(end))
        amplitude = float(audio[a:b].mean())
        change = float(motion[a:b].mean())
        verbal = min(1, len(cues.findall(speech)) / 3 + min(1, len(speech)/(10*length))*.35)
        focus = sum(term in speech.casefold() for term in terms) / max(1, len(terms))
        natural = (int(start in boundary_starts) + int(bool(boundaries)))/2
        score = .30*amplitude + .32*change + .28*verbal + .10*natural + .18*focus
        strongest = max([(amplitude*.34, "Audio energy rises in this section."),
                         (change*.35, "Frequent scene changes make this section visually active."),
                         (verbal*.31, "The dialogue contains a hook or sustained speech.")])
        reason = strongest[1] if strongest[0] > .025 else "A continuous excerpt from the source video."
        ranked.append((score, start, end, reason))
    selected = []
    for candidate in sorted(ranked, key=lambda x: (-x[0], x[1])):
        _, start, end, _ = candidate
        if all(end <= row[1]+.02 or start >= row[2]-.02 for row in selected):
            selected.append(candidate)
            if len(selected) >= count:
                break
    # A central top-ranked moment can block both ends of a short source. Keep it
    # and use substantial, shorter excerpts in the remaining timeline.
    if len(selected) < count:
        cursor = 0
        gaps = []
        for _, start, end, _ in sorted(selected, key=lambda x: x[1]):
            gaps.append((cursor, start))
            cursor = end
        gaps.append((cursor, total))
        for start, end in sorted(gaps, key=lambda x: x[1]-x[0], reverse=True):
            if end-start >= max(3, length*.45):
                end = min(start+length, end)
                a, b = math.floor(start), math.ceil(end)
                strength = .30*float(audio[a:b].mean()) + .32*float(motion[a:b].mean())
                selected.append((strength, start, end, "A separate moment from the source timeline."))
                if len(selected) >= count:
                    break
    return selected


def timecode(value):
    millis = max(0, round(value*1000))
    return f"{millis//3600000:02d}:{millis//60000%60:02d}:{millis//1000%60:02d},{millis%1000:03d}"


def write_transcript(path, words):
    lines, group = [], []
    for word in words:
        if group and (word[0]-group[-1][1] > .8 or word[0]-group[0][0] >= 12
                      or re.search(r"[.!?।][\"']?$", group[-1][2])):
            lines.append(f"[{timecode(group[0][0])} – {timecode(group[-1][1])}] " + " ".join(w[2] for w in group))
            group = []
        group.append(word)
    if group:
        lines.append(f"[{timecode(group[0][0])} – {timecode(group[-1][1])}] " + " ".join(w[2] for w in group))
    if lines:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def caption_file(path, words, start, end):
    groups, group = [], []
    for word in words:
        if word[1] <= start or word[0] >= end:
            continue
        if group and (len(group) >= 6 or word[0]-group[0][0] > 2.5 or word[0]-group[-1][1] > .55):
            groups.append(group)
            group = []
        group.append(word)
    if group:
        groups.append(group)
    entries = []
    for i, group in enumerate(groups, 1):
        a = timecode(max(0, group[0][0]-start))
        b = timecode(min(end-start, group[-1][1]-start))
        text = " ".join(item[2] for item in group)
        entries.append(f"{i}\n{a} --> {b}\n{text}\n")
    if entries:
        path.write_text("\n".join(entries), encoding="utf-8")
    return " ".join(item[2] for group in groups for item in group)


def compose_music(path, mood="lofi"):
    """An original four-bar arpeggio rendered locally, with a repeating soft pulse."""
    bpm, roots, attack = {"lofi": (86, (130.81,103.83,155.56,116.54), .025),
                          "pulse": (124, (110,146.83,130.81,164.81), .006),
                          "cinematic": (72, (98,116.54,146.83,130.81), .095)}[mood]
    rate, beat = 24000, 60 / bpm
    melody = np.zeros(round(16*beat*rate), dtype=np.float32)
    for step in range(32):
        root = roots[step//8]
        pitch = (1, 1.5, 2, 1.25, 1.5, 2.5, 2, 1.5)[step%8] * root
        first = round(step*beat*.5*rate)
        time = np.arange(min(round(beat*.85*rate), len(melody)-first))/rate
        envelope = np.minimum(time/attack, 1) * np.exp(-time*(4 if mood == "cinematic" else 7))
        note = (.32*np.sin(2*np.pi*pitch*time) + .08*np.sin(4*np.pi*pitch*time))*envelope
        if step % 2 == 0:
            note += .26*np.sin(2*np.pi*(42*time+1.1*(1-np.exp(-30*time))))*np.exp(-time*19)
        melody[first:first+len(time)] += note
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes((np.clip(melody, -1, 1)*32767).astype("<i2").tobytes())


STOP_WORDS = set("about again also been being could from have into like more some that them then there these they this very want with would your what when where which because actually think know really just video were highlight uploaded source मेरा मेरे हमें रहा रही वाले बहुत और एक ये इस की है का था में clips clip".split())


def post_copy(transcript, title, start, end, index):
    # Derive publishable copy from actual spoken words, preserving names and language.
    first_sentence = re.split(r"(?<=[.!?।])\s+", transcript, maxsplit=1)[0]
    title_words = first_sentence.split()
    clip_title = " ".join(title_words[:11]).rstrip(",:;") if title_words else f"{title} · Highlight {index}"
    if len(title_words) > 11:
        clip_title += "…"
    words = [word.strip(".,!?;:…।()[]\"'#") for word in (title+" "+transcript).split()]
    topics = collections.Counter(w.casefold() for w in words if len(w) > 3 and w.casefold() not in STOP_WORDS
                                 and not any(c in w for c in "/\\:@"))
    tags = [f"#{term}" for term, _ in topics.most_common(5)] or ["#Highlights"]
    excerpt = transcript if len(transcript) <= 280 else transcript[:277].rsplit(" ", 1)[0] + "…"
    stamp = slice(0 if end >= 3600 else 3, 8)
    description = excerpt or f"{title} • {timecode(start)[stamp]}–{timecode(end)[stamp]}"
    return clip_title, description, tags


def output_dimensions(source, opts):
    with av.open(str(source), options={"protocol_whitelist":"file,pipe"}) as media:
        video = media.streams.video[0]
        edge = min(video.width, video.height, int(opts.get("quality", "720")))
    w, h = RATIOS[opts["aspectRatio"]]
    return tuple(max(2, 2*round(edge*n/min(w,h)/2)) for n in (w,h))


def render_clip(source, folder, index, start, end, has_audio, opts, captions, clip_title):
    from portrait_edit import (accent_curve, accent_zoom, edited_audio, follow_subject,
                               hardware_encoder, kept_frames)

    width, height = output_dimensions(source, opts)
    source_span = end - start
    segments = opts.get("editSegments") or [(0., source_span)]
    if any(not 0 <= a < b <= source_span + .002 for a, b in segments) or any(
            b > c for (_, b), (c, _) in zip(segments, segments[1:])):
        raise ValueError("The selected cuts exceed the source highlight.")
    length = sum(b-a for a, b in segments)
    spliced = (len(segments) > 1 or segments[0][0] > .001 or segments[0][1] < source_span-.001)
    accents = list(opts.get("accentTimes") or [])
    emphasis = opts.get("emphasisTime")
    if isinstance(emphasis, (float, int)) and 0 <= emphasis < length:
        accents = [emphasis, *(t for t in accents if abs(t-emphasis) >= 1.6)]
    accents = sorted(t for t in accents[:3] if 0 <= t < length)
    args = ["-ss", f"{start:.6f}", "-t", f"{source_span:.6f}", "-protocol_whitelist", "file,pipe", "-i", source]
    # Preserve game HUDs and faces in wide footage by fitting the full frame
    # over an edge-to-edge blurred background at the requested aspect ratio.
    back_width, back_height = max(2, width//8*2), max(2, height//8*2)
    blur = min(8, (min(back_width, back_height)-1)//4)
    fore_y = "(H-h)/2"
    if accents:
        # Lift the intact widescreen picture on an accent, leaving space for captions.
        fore_y = f"'(H-h)*(.5-.15*min(1,{accent_curve(accents, 't')}))'"
    video_filter = (
        f"[0:v:0]fps=30,split=2[back][front];"
        f"[back]scale={back_width}:{back_height}:force_original_aspect_ratio=increase,"
        f"crop={back_width}:{back_height},boxblur={blur}:1,scale={width}:{height},eq=brightness=-0.08[bg];"
        f"[front]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
        f"[bg][fg]overlay=(W-w)/2:{fore_y},setsar=1"
    )
    with av.open(str(source), options={"protocol_whitelist":"file,pipe"}) as media:
        stream = media.streams.video[0]
        original_ratio = stream.width / stream.height
        first_frame = next(media.decode(stream), None)
        if first_frame is not None and getattr(first_frame, "rotation", 0) % 180 == 90:
            original_ratio = 1 / original_ratio
        fills_frame = abs(original_ratio-width/height) < .002
        if fills_frame:
            video_filter = f"[0:v:0]fps=30,scale={width}:{height},setsar=1"
    framing = opts.get("framing", "auto")
    opts["appliedFraming"] = "original" if fills_frame else "fit"
    center = "0.5" if framing == "fill" else None
    if framing in ("auto", "gameplay") and original_ratio > width / height * 1.4:
        if height > width:
            from facecam import framing_plan
            camera_effect = (lambda w,h: accent_zoom(accents, w,h)) if accents else None
            center, split_filter = framing_plan(ffmpeg, args, folder, source_span, original_ratio, width, height,
                                                framing, camera_effect=camera_effect)
            if split_filter:
                video_filter = split_filter
                opts["appliedFraming"] = "facecam"
        elif framing == "auto":
            center = follow_subject(ffmpeg, args, folder, source_span, original_ratio, width / height)
    if center is not None:
        opts["appliedFraming"] = "fill" if framing == "fill" else "follow"
        video_filter = (f"[0:v:0]fps=30,crop=w='min(iw,ih*{width}/{height})':h='min(ih,iw*{height}/{width})':"
                        f"x='max(0,min(iw-ow,iw*({center})-ow/2))':y=(ih-oh)/2,scale={width}:{height},setsar=1")
    if spliced:
        splice = kept_frames(segments)
        if opts["appliedFraming"] == "follow":
            # The moving crop needs source time. Splice just after the crop and before scaling.
            video_filter = video_filter.replace(",scale=", "," + splice + ",scale=", 1)
        else:
            # Composite only frames retained in the edit. Accents use the output clock.
            video_filter = video_filter.replace("fps=30,", "fps=30," + splice + ",", 1)
    if accents and (center is not None or (fills_frame and framing not in ("fit", "gameplay"))):
        video_filter += accent_zoom(accents, width, height, style=opts.get("style", "auto"))
    clip_style = opts.get("style", "auto")
    if clip_style == "cinematic_trailer":
        video_filter += ",eq=contrast=1.06:saturation=1.08"
    elif clip_style == "tech_futuristic":
        video_filter += ",eq=contrast=1.08:saturation=1.12"
    elif clip_style == "minimal_luxury":
        video_filter += ",eq=contrast=1.02:saturation=0.96:brightness=0.01"
    elif clip_style == "gaming_montage":
        video_filter += ",eq=contrast=1.08:saturation=1.18"
    elif clip_style == "hyper_viral":
        video_filter += ",eq=contrast=1.06:saturation=1.16"
    elif clip_style == "travel_sync":
        video_filter += ",eq=contrast=1.06:saturation=1.18"
    font = "Nirmala UI" if os.name == "nt" else "sans-serif"
    font_source = ""
    if os.name != "nt" and os.environ.get("VIRALO_SITE_ORIGIN"):
        font = "Noto Sans Devanagari" if opts["language"] == "hi" else "Noto Sans"
        font_source = f":fontsdir={ROOT / 'fonts'}"
    animated = folder / f"clip-{index}.ass"
    styled_overlay = opts.get("styledOverlay", False) and animated.is_file()
    if styled_overlay or (opts["captions"] and animated.is_file()):
        video_filter += f",subtitles={animated.name}{font_source}"
    elif opts["captions"] and captions.is_file():
        video_filter += f",subtitles={captions.name}{font_source}:force_style='FontName={font},Fontsize=15,Bold=1,Outline=2,Shadow=0,Alignment=2,MarginV=20'"
    if opts["headlines"] and not styled_overlay:
        hook_file = folder / f"hook-{index}.txt"
        hook_file.write_text(clip_title[:80], encoding="utf-8")
        video_filter += f",drawtext=textfile={hook_file.name}:expansion=none:fontsize=25:fontcolor=white:borderw=2:x=(w-tw)/2:y=h*0.1:enable='lt(t,3)'"
    filters = [video_filter + "[v]"]
    voice = "[0:a:0]"
    if spliced and has_audio:
        filters.extend(edited_audio(segments, source_span))
        voice = "[editedvoice]"
    audio_map = []
    if opts["music"]:
        track = opts.get("musicFile") or folder / ("music-" + opts.get("mood", "lofi") + ".wav")
        args += ["-stream_loop", "-1", "-protocol_whitelist", "file,pipe", "-i", track]
        bed = (f"[1:a:0]volume={opts['musicVolume']:.3f},afade=t=in:d=0.4,"
               f"afade=t=out:st={max(0,length-.5):.3f}:d=0.5")
        if has_audio:
            filters += [bed + "[bed]", voice + "asplit=2[voice][key]",
                        "[bed][key]sidechaincompress=threshold=0.08:ratio=3[ducked]",
                        "[voice][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.97[a]"]
        else:
            filters.append(bed + "[a]")
        audio_map = ["-map", "[a]"]
    elif has_audio:
        audio_map = ["-map", voice if spliced else "0:a:0"]
    path = folder / f"clip-{index}.mp4"
    inputs = [*args, "-filter_complex_threads", 2, "-filter_complex", ";".join(filters),
              "-map", "[v]", *audio_map, "-map_metadata", "0", "-t", f"{length:.3f}", "-threads", 4]
    if opts.get("musicCredit"):
        inputs += ["-metadata", "comment=" + opts["musicCredit"]]
    output = ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", 2, "-movflags", "+faststart", path]
    # At smaller sizes the cost of transferring frames to the GPU can exceed the encode time.
    hardware = hardware_encoder(FFMPEG) if min(width, height) >= 1080 else ()
    if hardware and ffmpeg([*inputs, *hardware, *output], folder, check=False).returncode == 0:
        return path
    ffmpeg([*inputs, "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, *output], folder)
    return path


def import_link(folder):
    """Run the downloader independently so a transfer can release the queue on pause."""
    with LOCK:
        state = read_state(folder)
        if state["status"] != "processing" or folder in DOWNLOADS:
            return
        update(folder, stage="Importing video")
        (folder / "transfer.json").unlink(missing_ok=True)
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--fetch-job", folder.name],
                                 env={**os.environ,"VIRALO_DATA_DIR":str(folder.parent)}, start_new_session=os.name!="nt")
        DOWNLOADS[folder] = child
    result = child.wait()
    source_title = youtube_title(state["source"]) if result else None
    with LOCK:
        if DOWNLOADS.get(folder) is not child:
            return
        del DOWNLOADS[folder]
        receipt = folder / "import.json"
        if result or not receipt.exists():
            reason = folder / "import-error.txt"
            update(folder, status="needs_source", stage="Waiting for source video",
                   originalUrl=state.get("originalUrl") or state["source"],
                   title=source_title or state["title"],
                   error=reason.read_text("utf-8") if reason.is_file() else "The source host could not deliver this video. Choose a file or another download link.")
            for file in folder.glob("source.*"):
                file.unlink(missing_ok=True)
            return
        media = json.loads(receipt.read_text("utf-8"))
        update(folder, title=state["title"] if state.get("originalUrl") else media["title"], stage="Analyzing video",
               sourceFileLink=media.get("sourceFileLink"))
    WORKERS.submit(process, folder, state["options"], media=media)


def transfer_action(folder, action):
    with LOCK:
        state = read_state(folder)
        upload = "uploadSize" in state
        link = state["source"].startswith(("https://", "http://"))
        if state["status"] in ("cancelled", "completed", "failed", "needs_source") or not (upload or link):
            raise ValueError("This transfer has finished.")
        paused = state["status"] == "paused"
        if not paused and state["stage"] not in ("Importing video", "Queued", "Uploading video"):
            raise ValueError("The transfer has finished and clip processing has started.")
        if action == "resume":
            if not paused:
                return state
            state = update(folder, status="uploading" if upload else "processing",
                           stage="Uploading video" if upload else "Queued")
            if not upload:
                IMPORTS.submit(import_link, folder)
            return state
        child = DOWNLOADS.get(folder)
        if child and child.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True)
            else:
                import signal
                os.killpg(child.pid, signal.SIGTERM)
            child.wait(timeout=10)
        DOWNLOADS.pop(folder, None)
        if action == "pause":
            return update(folder, status="paused", stage="Paused")
        for part in folder.glob("source.*"):
            part.unlink(missing_ok=True)
        return update(folder, status="cancelled", stage="Cancelled")


def process(folder, opts, source=None, media=None):
    try:
        media = media or {"file":str(source.resolve())}
        state = read_state(folder)
        title = state["title"]
        speech_providers = state.get("speechProviders", [])
        selective = bool(media.get("sections"))
        sections = media["sections"] if selective else [{"file":media["file"], "start":0}]
        warnings = ["Highlights and transcript cover the most replayed sections of this video."] if selective else []
        if selective:
            update(folder, analysisCoverage={"mode":"replay", "sourceSeconds":media.get("duration"),
                   "seconds":sum(section["end"]-section["start"] for section in sections),
                   "candidates":len(sections), "ranking":"YouTube replays"})
        scanned = None
        render_progress = 12
        if not selective and opts.get("importMode","fast") == "fast":
            source = folder / media["file"]
            span, sound = inspect_media(source)
            window = (DURATIONS[opts["duration"]] or 38)+10
            if span >= 3600:
                def scan_progress(offset):
                    update(folder, stage=f"Scanning timeline · {timecode(offset)[:8]} of {timecode(span)[:8]}",
                           duration=span, progress=12+int(23*offset/span))
                scanned = long_video.scan_timeline(span,
                    lambda start, length: signals(source, folder, length, sound, quick_scan=True, source_start=start),
                    scan_progress)
                rows = long_video.candidates(span, window, opts["maxClips"], *scanned)
                for index, row in enumerate(rows):
                    length = row["end"] - row["start"]
                    progress_range = (35+int(23*index/len(rows)), 35+int(23*(index+1)/len(rows)))
                    update(folder, stage=f"Reviewing candidate {index+1} of {len(rows)}", progress=progress_range[0])
                    if sound:
                        row["words"], row["warning"] = transcribe(source, opts, length, folder,
                            progress_range=progress_range, source_start=row["start"], speech_providers=speech_providers)
                    else:
                        row["words"], row["warning"] = [], "The source has no audio track. Highlights use scene changes."
                update(folder, stage="Comparing candidate highlights", progress=58)
                chosen, used_ai = long_video.rank_candidates(rows, opts["maxClips"], opts["keywords"],
                    groq_client.session_for("rank") if any(row["words"] for row in rows) else None)
                sections = [dict(row, file=media["file"]) for row in chosen]
                media["duration"] = span
                selective = True
                render_progress = 60
                warnings = ["The full timeline was scanned for visual activity and audio changes. "
                            "Speech analysis covers shortlisted sections."]
                update(folder, analysisCoverage={"mode":"timeline", "seconds":span, "candidates":len(rows),
                       "ranking":"Groq" if used_ai else "Local",
                       "speechWindows":sum(bool(row["words"]) for row in rows)})
            elif not opts["keywords"].strip() and span >= max(300, 2*opts["maxClips"]*window):
                update(folder,stage="Scanning audio and keyframes for highlights",duration=span,progress=12)
                scanned = signals(source,folder,span,sound,quick_scan=True)
                ranked = highlights(span,[],*scanned,opts,target_length=window)
                sections = [{"file":media["file"],"start":a,"end":b} for _,a,b,_ in ranked]
                media["duration"] = span
                selective = True
                warnings = ["Captions and transcript cover selected audio and visual highlights."]
        prefix = "/output/" + folder.name + "/"
        clips, transcript_words = [], []
        thumb = folder / "poster.jpg"
        for section_index, section in enumerate(sections):
            source = folder / section["file"]
            total, audio_track = inspect_media(source)
            offset = section["start"]
            def percent(fraction):
                return int(render_progress+(99-render_progress)*(section_index+fraction)/len(sections))
            suffix = f" · section {section_index+1}/{len(sections)}" if selective else ""
            update(folder, stage="Finding scene changes and audio peaks"+suffix, progress=percent(0), duration=media.get("duration",total))
            seek = offset if scanned is not None else 0
            prepared_pcm = None
            if scanned is not None:
                total = section["end"]-offset
                audio,motion = [v[int(offset):int(offset)+math.ceil(total)] for v in scanned]
            else:
                prepared_pcm = folder / "speech.pcm" if audio_track else None
                audio, motion = signals(source, folder, total, audio_track, speech_pcm=prepared_pcm)
            if "words" in section:
                words, warning = section["words"], section["warning"]
            else:
                update(folder, stage="Transcribing speech"+suffix, progress=percent(.12))
                words, warning = transcribe(source, opts, total, folder, progress_range=(percent(.12),percent(.50)),
                    source_start=seek, speech_providers=speech_providers, prepared_pcm=prepared_pcm) if audio_track else (
                    [], "The source has no audio track. Highlights use scene changes.")
            if warning and warning not in warnings:
                warnings.append(warning)
            transcript_words.extend((a+offset,b+offset,w) for a,b,w in words)
            update(folder, stage="Selecting highlights"+suffix, progress=percent(.5), warnings=warnings)
            chosen = highlights(total, words, audio, motion, opts, (DURATIONS[opts["duration"]] or 38) if selective else None)
            if selective:
                chosen = chosen[:1]
            for index,(rank,start,end,reason) in enumerate(chosen):
                i=len(clips)+1
                update(folder, stage=f"Rendering highlight {i} of {len(sections) if selective else len(chosen)}",
                       progress=percent(.51+.48*index/len(chosen)))
                srt = folder / f"clip-{i}.srt"
                from pacing import edit_timeline
                segments, reel_words, accents_at = edit_timeline(start, end, words, audio, motion,
                                                                 opts.get("editPace", "auto"),
                                                                 style=opts.get("style", "auto"))
                reel_length = sum(b - a for a, b in segments)
                transcript = caption_file(srt, reel_words, 0, reel_length)
                clip_title, description, tags = post_copy(transcript, title, start+offset, end+offset, i)
                from reel_editor import direct_edit, styled_captions
                update(folder, stage=f"Editing reel {i}", progress=percent(.51+.48*index/len(chosen)))
                edit = direct_edit(title, transcript, opts, rank, timed_words=reel_words)
                emphasis_time = edit.get("emphasisTime") if opts.get("editPace") != "original" else None
                if emphasis_time is not None and 0 <= emphasis_time < reel_length:
                    accents_at = sorted([emphasis_time] + [t for t in accents_at if abs(t - emphasis_time) >= 3][:2])
                if edit["generated"]:
                    clip_title, description, tags = edit["title"], edit["description"], edit["tags"]
                track = {}
                if opts["music"]:
                    from soundtracks import select_track
                    track = select_track(folder.parent, opts.get("soundtrack", "auto"), edit["music"])
                    if track.get("credit"):
                        description += "\n\n" + track["credit"]
                    if not track["file"]:
                        bed = folder / ("music-" + track["mood"] + ".wav")
                        if not bed.exists():
                            compose_music(bed, track["mood"])
                overlay = srt.with_suffix(".ass")
                accents = styled_captions(overlay, reel_words, 0, reel_length, edit["style"], opts["aspectRatio"],
                                          captions=opts["captions"], headlines=opts.get("headlines", True),
                                          reaction=opts.get("reactions", True), source_title=title,
                                          edit_title=clip_title if edit["generated"] else "", emphasis_time=emphasis_time)
                render_opts = dict(opts, style=edit["style"], mood=track.get("mood") or edit["music"], musicFile=track.get("file"),
                                   musicCredit=track.get("credit", ""), styledOverlay=overlay.is_file(), headlines=False,
                                   editSegments=segments, accentTimes=accents_at)
                path = render_clip(source, folder, i, start+seek, end+seek, audio_track, render_opts, srt, clip_title)
                width, height = output_dimensions(source, opts)
                clips.append({"id":f"clip-{i}", "title":clip_title, "transcript":transcript, "description":description,
                              "width":width, "height":height, "editStyle":edit["style"], "musicMood":track.get("mood"),
                              "musicTrack":track.get("label"), "musicCredit":track.get("credit"), **accents,
                              "copySource":"AI" if edit["generated"] else "Source excerpt", "editProvider":edit.get("provider"), "trend":edit.get("trend"),
                              "tags":tags, "score":min(100, round(rank*100)), "reason":reason,
                              "start":round(start+offset,3), "end":round(end+offset,3), "duration":round(reel_length,3),
                              "editSegments":[[round(start+offset+a,3),round(start+offset+b,3)] for a,b in segments],
                              "appliedFraming":render_opts.get("appliedFraming"),
                              "accentTimes":accents_at, "emphasisText":edit.get("emphasisText") if emphasis_time is not None else None,
                              "url":prefix+path.name,"fileSize":path.stat().st_size,"subtitleUrl":prefix+srt.name if srt.is_file() else None})
                if i==1:
                    ffmpeg(["-ss", f"{min(.35,reel_length/2):.3f}", "-i", path, "-frames:v", 1, "-vf", "scale=640:-2", "-q:v", 4, thumb], folder, check=False)
                update(folder, clips=clips)
        write_transcript(folder / "transcript.txt", sorted(transcript_words))
        thumbnail = prefix+thumb.name if thumb.is_file() else None
        update(folder, status="completed", stage="Ready", progress=100, clips=clips,
               thumbnail=thumbnail, thumbnailUrl=thumbnail)
    except Exception as exc:
        update(folder, status="failed", stage="Processing stopped", error=str(exc)[:850] or "Video processing failed.")
    finally:
        # Preserve finished exports and captions. The imported processing copy
        # is temporary; the uploaded original remains with its owner.
        for pattern in ("source.*", "music*.wav", "energy.pcm", "speech.pcm", "hook-*.txt", "clip-*.ass"):
            for file in folder.glob(pattern):
                with contextlib.suppress(OSError):
                    file.unlink()


def pick_desktop_video():
    # The native chooser supplies the path. Browser requests cannot nominate a server file.
    picker = """
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'Open a video in Viralo'
$dialog.Filter = 'Videos|*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v;*.3gp;*.ts;*.mpeg;*.mpg'
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
try {
    if ($dialog.ShowDialog($owner) -eq 'OK') { [Console]::Write($dialog.FileName) }
} finally { $dialog.Dispose(); $owner.Dispose() }
"""
    command = base64.b64encode(picker.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(["powershell.exe","-NoProfile","-STA","-EncodedCommand",command],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise ValueError("The Windows file picker could not open. Use Upload video.")
    if not result.stdout:
        return None
    source = Path(result.stdout.decode("utf-8")).resolve(strict=True)
    if source.suffix.lower() not in EXTENSIONS or not source.is_file():
        raise ValueError("Select a supported video file.")
    return source


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "Viralo"

    @property
    def library(self):
        return DATA

    def hosted_origin(self):
        origin = self.headers.get("Origin", "")
        trusted = ROOT / ".vercel-origin"
        return origin if origin and trusted.is_file() and origin == trusted.read_text(encoding="utf-8").strip() else None

    def desktop_audio_allowed(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        return (not os.environ.get("VIRALO_SITE_ORIGIN") and self.client_address[0] in {"127.0.0.1", "::1"}
                and (origin == "http://" + host or (self.command == "GET" and not origin)))

    def end_headers(self):
        if self.hosted_origin():
            self.send_header("Access-Control-Allow-Origin", self.hosted_origin())
            self.send_header("Vary", "Origin")
        super().end_headers()

    def do_OPTIONS(self):
        if not self.guarded():
            return
        if not self.hosted_origin():
            return self.send_json({"error": "Unknown studio origin."}, 403)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Clip-Options, Range")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def guarded(self):
        try:
            host = urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname
            if host not in {"127.0.0.1", "localhost", "::1"}:
                self.send_json({"error": "Use the local studio address."}, 403)
                return False
            origin = self.headers.get("Origin")
            if self.command == "POST" and origin and origin != "http://" + self.headers.get("Host", "") and not self.hosted_origin():
                self.send_json({"error": "Open the local studio to import a video."}, 403)
                return False
            job = re.match(r"/(?:output|api/(?:projects|uploads))/([a-f0-9]{32})(?:[/?]|$)", self.path)
            if job:
                try:
                    state = read_state(self.library / job[1])
                except FileNotFoundError:
                    self.send_json({"error":"Project unavailable."},404)
                    return False
                if project_retention.expired(state):
                    self.send_json({"error":"This project's download window has ended."},410)
                    return False
            return True
        except ValueError:
            self.send_json({"error": "Invalid request host."}, 400)
            return False

    def deliver(self, path):
        if not path.is_file():
            return self.send_json({"error": "File not found."}, 404)
        size = path.stat().st_size
        start, end = 0, size-1
        header = self.headers.get("Range")
        if header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
            if match and any(match.groups()):
                first, last = match.groups()
                if first:
                    start, end = int(first), min(end, int(last)) if last else end
                else:
                    start = max(0, size-int(last))
            else:
                start = size
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if header else 200)
        mime = {".js": "text/javascript", ".css": "text/css", ".srt": "application/x-subrip",
                ".mp4": "video/mp4"}.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end-start+1))
        self.send_header("X-Content-Type-Options", "nosniff")
        if header:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command != "HEAD":
            with path.open("rb") as src:
                src.seek(start)
                remaining = end-start+1
                while remaining > 0:
                    block = src.read(min(256*1024, remaining))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)

    def do_HEAD(self):
        self.do_GET()

    def send_bundle(self, folder):
        state = read_state(folder)
        if state["status"] != "completed":
            return self.send_json({"error": "The project must finish rendering before it can be exported."}, 409)
        files = []
        for clip in state["clips"]:
            name = clip["id"]
            if not re.fullmatch(r"clip-\d+", name) or not (folder / (name + ".mp4")).is_file():
                return self.send_json({"error": "A rendered clip is missing from this project."}, 404)
            files.append((name, clip))
        if not files:
            return self.send_json({"error": "This project has no clips to export."}, 404)
        safe_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", state["title"]).strip(" .")[:100] or "Highlights"
        filename = urllib.parse.quote(safe_title + " - Viralo.zip", safe="")
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f"attachment; filename=\"viralo-clips.zip\"; filename*=UTF-8''{filename}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command == "HEAD":
            return
        # zipfile supports non-seekable sinks; MP4s are already compressed.
        # Write directly to this connection instead of building a second library.
        with zipfile.ZipFile(self.wfile, "w", allowZip64=True) as archive:
            archive.writestr("project.json", json.dumps(state, ensure_ascii=False, indent=2), zipfile.ZIP_DEFLATED)
            transcript = folder / "transcript.txt"
            if transcript.is_file():
                archive.write(transcript, "transcript.txt", zipfile.ZIP_DEFLATED)
            for name, clip in files:
                archive.write(folder / (name + ".mp4"), f"{name}/{name}.mp4")
                srt = folder / (name + ".srt")
                if srt.is_file():
                    archive.write(srt, f"{name}/{name}.srt", zipfile.ZIP_DEFLATED)
                post = "\n\n".join((clip["title"], clip["description"], " ".join(clip["tags"]))).strip() + "\n"
                archive.writestr(f"{name}/post.txt", post, zipfile.ZIP_DEFLATED)

    def export_edit(self, folder, clip_id, data):
        state = read_state(folder)
        if not any(clip["id"] == clip_id for clip in state["clips"]):
            return self.send_json({"error":"Clip not available."},404)
        source = folder / (clip_id + ".mp4")
        duration, has_audio = inspect_media(source)
        if not isinstance(data, dict) or any(type(data.get(key)) not in (float, int) for key in ("start", "end")):
            raise ValueError("Enter a start and end time for the clip.")
        start, end = float(data["start"]), float(data["end"])
        aspect, music = data.get("aspectRatio"), data.get("music", False)
        if (not all(map(math.isfinite, (start,end))) or not 0 <= start < end <= duration + .1
                or aspect not in RATIOS or type(music) is not bool):
            raise ValueError("Choose a valid time range and aspect ratio.")
        if not EXPORT_SLOT.acquire(blocking=False):
            return self.send_json({"error":"Another edit is exporting. Try again when it finishes."},409)
        try:
            original_aspect = state["options"]["aspectRatio"]
            if aspect == original_aspect and not music and start == 0 and abs(duration-end) < .06:
                return self.deliver(source)
            # Isolate simultaneous edits from project artifacts and remove the temporary export after delivery.
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                scratch = Path(tmp)
                opts = dict(state["options"], aspectRatio=aspect, captions=False, headlines=False,
                            reactions=False, framing="fit", music=music, mood="lofi")
                if music:
                    compose_music(scratch / "music-lofi.wav","lofi")
                path = render_clip(source,scratch,1,start,min(end,duration),has_audio,opts,scratch/"unused.srt","")
                if project_retention.expired(state):
                    return self.send_json({"error":"The project has expired."},410)
                return self.deliver(path)
        finally:
            EXPORT_SLOT.release()

    def do_GET(self):
        if not self.guarded():
            return
        path = urllib.parse.urlsplit(self.path).path
        try:
            if path == "/api/soundtracks":
                if not self.desktop_audio_allowed():
                    return self.send_json({"error": "Open the desktop studio to manage music."}, 403)
                import soundtracks
                result = {"tracks": soundtracks.tracks(self.library)}
                if urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("chart") == ["1"]:
                    result["chart"] = soundtracks.chart()
                return self.send_json(result)
            if path == "/api/capabilities":
                installed = importlib.util.find_spec("faster_whisper") is not None
                ready = (MODEL / "model.bin").is_file()
                return self.send_json({"configured": True, "provider": "Cloud" if os.environ.get("VIRALO_SITE_ORIGIN") else "Local", "transcription": installed and ready,
                                       "modelReady": ready, "upload": True, "music": True,
                                       "nativeDownload": getattr(self, "native_download", False), "sourceRecovery": True, "reelEditor": True,
                                       "groqRelay": True, "archiveOnly": bool(os.environ.get("VIRALO_ARCHIVE_ONLY")),
                                       "projectExpiry": not os.environ.get("VIRALO_SITE_ORIGIN") or os.environ.get("VIRALO_RETENTION") == "1"})
            if path == "/api/projects":
                projects = []
                for file in self.library.glob("*/project.json"):
                    if not re.fullmatch(r"[a-f0-9]{32}", file.parent.name):
                        continue
                    with contextlib.suppress(FileNotFoundError):
                        item = project_view(file.parent)
                        if not project_retention.expired(item):
                            projects.append(item)
                return self.send_json({"projects": sorted(projects, key=lambda p: p["createdAt"], reverse=True)})
            bundle = re.fullmatch(r"/api/projects/([a-f0-9]{32})/bundle", path)
            if bundle:
                return self.send_bundle(self.library / bundle[1])
            match = re.fullmatch(r"/api/projects/([a-f0-9]{32})", path)
            if match:
                return self.send_json(project_view(self.library / match[1]))
            match = re.fullmatch(r"/output/([a-f0-9]{32})/(clip-\d+\.(?:mp4|srt)|poster\.jpg)", path)
            if match:
                return self.deliver(self.library / match[1] / match[2])
            path = urllib.parse.unquote(path).strip("/")
            target = (PUBLIC / (path or "index.html")).resolve()
            if not target.is_relative_to(PUBLIC.resolve()):
                return self.send_json({"error": "File not found."}, 404)
            return self.deliver(target)
        except (FileNotFoundError, ValueError, OSError) as exc:
            if not isinstance(exc, (BrokenPipeError, ConnectionResetError)):
                self.send_json({"error": "The requested item is unavailable."}, 404)

    def do_POST(self):
        if not self.guarded():
            return
        parsed = urllib.parse.urlsplit(self.path)
        folder = None
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if parsed.path == "/api/soundtracks":
                if not self.desktop_audio_allowed():
                    return self.send_json({"error": "Open the desktop studio to manage music."}, 403)
                import soundtracks
                if self.headers.get_content_type() != "application/octet-stream" or not 0 < length <= soundtracks.MAX_UPLOAD:
                    raise ValueError("Choose an audio file up to 32 MB.")
                params = urllib.parse.parse_qs(parsed.query)
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("The audio upload was interrupted. Try again.")
                track = soundtracks.import_audio(self.library, FFMPEG, params.get("filename", [""])[0],
                                                raw, params.get("chart", [None])[0])
                return self.send_json(track, 201)
            desktop_export = re.fullmatch(r"/api/projects/([a-f0-9]{32})/(clip-\d+)/export", parsed.path)
            if parsed.path == "/api/desktop/open" or desktop_export:
                if (os.environ.get("VIRALO_SITE_ORIGIN") or self.headers.get("Origin") != "http://" + self.headers.get("Host","")):
                    return self.send_json({"error":"Open the studio on this PC."},403)
                if self.headers.get_content_type() != "application/json" or not 0 < length <= 16384:
                    raise ValueError("Invalid editing request.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Invalid editing settings.")
                if desktop_export:
                    return self.export_edit(self.library / desktop_export[1], desktop_export[2], data)
                opts = settings(data)
                if os.name != "nt":
                    raise ValueError("Use Upload video on this device.")
                source = pick_desktop_video()
                if source is None:
                    return self.send_json({"cancelled":True})
                folder, state = new_job(source.name, source.stem, opts, self.library)
                WORKERS.submit(process, folder, opts, source=source)
                return self.send_json(state, 202)
            deletion = re.fullmatch(r"/api/projects/([a-f0-9]{32})/delete", parsed.path)
            if deletion:
                root = self.library.resolve()
                target = root / deletion[1]
                with LOCK:
                    if target.resolve() != target or not (target / "project.json").is_file():
                        return self.send_json({"error":"Project not found."},404)
                    state = read_state(target)
                    if state["status"] not in ("completed","failed","cancelled","needs_source"):
                        return self.send_json({"error":"Finish or cancel this project before deleting it."},409)
                    shutil.rmtree(target)
                return self.send_json({"deleted":deletion[1]})
            control = re.fullmatch(r"/api/projects/([a-f0-9]{32})/(pause|resume|cancel)", parsed.path)
            chunk = re.fullmatch(r"/api/uploads/([a-f0-9]{32})/chunk", parsed.path)
            if control:
                return self.send_json(transfer_action(self.library / control[1], control[2]))
            replacement = re.fullmatch(r"/api/projects/([a-f0-9]{32})/source", parsed.path)
            if replacement or parsed.path == "/api/uploads/start":
                if not 0 < length <= 16384:
                    raise ValueError("Invalid upload request.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Choose a file or a downloadable video link.")
                url = data.get("url") if replacement else None
                if url is not None:
                    from cloud_import import file_link
                    url = check_url(url)
                    if not file_link(url, EXTENSIONS):
                        raise ValueError("Use a public video file, Google Drive or Dropbox download link.")
                else:
                    filename = Path(str(data.get("name", ""))).name
                    size = data.get("size")
                    if Path(filename).suffix.lower() not in EXTENSIONS or type(size) is not int or not 0 < size <= UPLOAD_LIMIT:
                        raise ValueError("Choose a supported video under 8 GB.")
                if replacement:
                    dest = self.library / replacement[1]
                    with LOCK:
                        current = read_state(dest)
                        if not can_replace_source(current):
                            return self.send_json({"error": "This project has already received a source."}, 409)
                        for name in ("import.json", "import-error.txt", "transfer.json"):
                            (dest / name).unlink(missing_ok=True)
                        fields = dict(source=url or filename, sourceRecovery=True, reelEditor=True, groqRelay=True, speechProviders=[], originalUrl=current.get("originalUrl") or current["source"],
                                      error="", progress=0)
                        if url:
                            state = update(dest, **fields, status="processing", stage="Queued")
                            IMPORTS.submit(import_link, dest)
                        else:
                            state = update(dest, **fields, status="uploading", stage="Uploading video",
                                           uploadSize=size, modified=data.get("modified"), received=0)
                        return self.send_json(state, 202)
                folder, state = new_job(filename, Path(filename).stem, settings(data.get("options", {})), self.library)
                state = update(folder, status="uploading", stage="Uploading video", uploadSize=size,
                               modified=data.get("modified"), received=0)
                return self.send_json(state, 201)
            if chunk:
                if not 0 < length <= CHUNK_SIZE:
                    raise ValueError("Invalid chunk size.")
                block = self.rfile.read(length)
                offset = int(urllib.parse.parse_qs(parsed.query).get("offset", ["-1"])[0])
                with LOCK:
                    dest = self.library / chunk[1]
                    state = read_state(dest)
                    if state["status"] != "uploading" or offset != state["received"]:
                        return self.send_json({"error": "Upload state changed. Resume the transfer."}, 409)
                    if len(block) != length or offset+length > state["uploadSize"]:
                        raise ValueError("Incomplete video chunk.")
                    source = dest / ("source"+Path(state["source"]).suffix.lower())
                    with source.open("r+b" if source.exists() else "wb") as out:
                        out.seek(offset)
                        out.write(block)
                        out.truncate()
                    received = offset+length
                    done = received == state["uploadSize"]
                    state = update(dest, received=received, progress=0 if done else round(100*received/state["uploadSize"]),
                                   status="processing" if done else "uploading", stage="Analyzing video" if done else "Uploading video")
                    if done:
                        WORKERS.submit(process, dest, state["options"], source=source)
                return self.send_json(state)
            if parsed.path == "/api/projects":
                if not 0 < length <= 16_384 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Send a video URL and editing preferences as JSON.")
                data = json.loads(self.rfile.read(length))
                opts = settings(data)
                url = check_url(data.get("url"))
                existing = reusable_edit(self.library, url, opts)
                if existing:
                    return self.send_json(dict(existing, reused=True), 200)
                folder, state = new_job(url, "Video from " + urllib.parse.urlsplit(url).hostname, opts, self.library)
                IMPORTS.submit(import_link, folder)
            elif parsed.path == "/api/uploads":
                if self.headers.get_content_type() != "application/octet-stream" and not self.headers.get_content_type().startswith("video/"):
                    raise ValueError("Select a video file to upload.")
                filename = Path(urllib.parse.parse_qs(parsed.query).get("name", [""])[0]).name
                ext = Path(filename).suffix.lower()
                if ext not in EXTENSIONS:
                    raise ValueError("Use an MP4, MOV, MKV, WebM, AVI or MPEG video file.")
                if not 0 < length <= UPLOAD_LIMIT:
                    raise ValueError("Choose a nonempty file under 8 GB.")
                opts = settings(json.loads(urllib.parse.unquote(self.headers.get("X-Clip-Options", "{}"))))
                folder, state = new_job(filename, Path(filename).stem, opts, self.library)
                source = folder / ("source" + ext)
                with source.open("wb") as file:
                    remaining = length
                    while remaining:
                        chunk = self.rfile.read(min(1024*1024, remaining))
                        if not chunk:
                            raise ValueError("Upload interrupted. Please upload the file again.")
                        file.write(chunk)
                        remaining -= len(chunk)
                WORKERS.submit(process, folder, opts, source=source)
            else:
                return self.send_json({"error": "Unknown endpoint."}, 404)
            self.send_json(state, 202)
        except (ValueError, OSError, TypeError) as exc:
            if folder:
                update(folder, status="failed", stage="Import failed", error=str(exc))
            if not isinstance(exc, (BrokenPipeError, ConnectionResetError)):
                self.send_json({"error": str(exc) or "Invalid video."}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8766, type=int)
    parser.add_argument("--fetch-job")
    parser.add_argument("--recover-links", action="store_true")
    parser.add_argument("--preserve-active-jobs", action="store_true",
                        help="Keep jobs running in the previous engine during a live upgrade.")
    args = parser.parse_args()
    if args.fetch_job:
        folder = DATA / uuid.UUID(args.fetch_job).hex
        state = read_state(folder)
        try:
            imported = download_source(check_url(state["source"]), folder, state["options"])
        except ValueError as exc:
            (folder / "import-error.txt").write_text(str(exc)[:500], encoding="utf-8")
            raise SystemExit(1)
        (folder / "import.json").write_text(json.dumps(imported), encoding="utf-8")
        return
    DATA.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), StudioHandler) as server:
        project_retention.sweep(DATA)
        threading.Thread(target=project_retention.housekeeping, args=(DATA,), daemon=True).start()
        for file in (() if args.preserve_active_jobs else DATA.glob("*/project.json")):
            state = read_state(file.parent)
            if state["status"] == "uploading":
                update(file.parent, status="paused", stage="Paused")
            elif args.recover_links and state["status"] == "processing" and state["stage"] in ("Importing video","Queued") and state["source"].startswith(("https://","http://")):
                IMPORTS.submit(import_link, file.parent)
            elif state.get("status") == "processing":
                update(file.parent, status="failed", stage="Interrupted", error="The local studio was restarted. Submit the source again.")
        print(f"Viralo is running at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
