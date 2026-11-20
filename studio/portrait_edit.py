"""Choose a stable horizontal crop for a vertical reel from a short shot sample."""
import ctypes
import functools
import math
import os
import subprocess

import numpy as np


@functools.lru_cache(maxsize=1)
def face_cascade():
    try:
        import cv2
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if not cascade.empty():
            return cascade
    except (ImportError, AttributeError, OSError):
        pass
    return None


def faces(frame):
    cascade = face_cascade()
    if cascade is None:
        return []
    return cascade.detectMultiScale(frame, scaleFactor=1.17, minNeighbors=5, minSize=(19, 19))


def has_corner_graphics(frames):
    """Look for sharply outlined, persistent graphics at both edges of the frame."""
    if len(frames) < 4:
        return False
    samples = np.asarray(frames[::max(1, len(frames) // 8)], dtype=np.int16)
    _, height, width = samples.shape
    band, side = max(2, height//5), max(3, width//5)
    def graphic(region):
        edges = np.abs(np.diff(region, axis=2)) > 45
        return (edges.mean(axis=0) >= .875).mean() > .05
    return all(any(graphic(side_frames[:, rows]) for rows in (slice(0, band), slice(-band, None)))
               for side_frames in (samples[:, :, :side], samples[:, :, -side:]))


def crop_track(frames, fraction, fps, detect=faces):
    """Return (time, normalized center, hard cut) points or keep the full composition."""
    if not len(frames) or has_corner_graphics(frames):
        return []
    height, width = frames[0].shape
    span = max(2, round(width * fraction))
    points, previous, last_center = [], None, None
    supported = 0
    for i, frame in enumerate(frames):
        change = None if previous is None else np.abs(frame.astype(np.int16) - previous)
        cut = change is not None and np.mean(change > 35) > .62
        center = None
        boxes = list(detect(frame))
        if boxes:
            largest = max(w for x, y, w, h in boxes)
            subjects = [(x, w) for x, y, w, h in boxes if w >= .55 * largest]
            left = min(x for x, w in subjects)
            right = max(x + w for x, w in subjects)
            if right - left > span * .88:
                return []
            center = (left + right) / (2 * width)
        elif change is not None and not cut:
            # Ignore tiny codec fluctuations and lower thirds when finding activity.
            energy = np.maximum(change[height//12:height*4//5] - 9, 0).mean(axis=0)
            mass = energy.sum()
            if mass > 5:
                window = np.convolve(energy, np.ones(span), mode="valid")
                lo = int(window.argmax())
                if window[lo] >= .68 * mass:
                    weights = energy[lo:lo + span]
                    center = (lo + np.average(np.arange(span), weights=weights)) / width
        previous = frame.astype(np.int16)
        if center is None:
            # A cut with no safe crop should preserve the context of the new shot.
            if cut:
                return []
            continue
        supported += 1
        center = min(1 - fraction / 2, max(fraction / 2, center))
        if last_center is not None and not cut:
            if abs(center - last_center) < fraction * .075:
                center = last_center
            else:
                center = last_center + .75 * (center - last_center)
        if not points:
            points.append((0., center, False))
        if i and (center != last_center or cut):
            # Anchor the previous center so a stationary section does not slowly drift.
            before = max(0., (i - 1) / fps)
            if last_center is not None and before > points[-1][0]:
                points.append((before, last_center, False))
            points.append((i / fps, center, bool(cut)))
        last_center = center
    return points if supported >= max(1, math.ceil(len(frames) * .4)) else []


def center_expression(track):
    if not track:
        return None
    # Sum piecewise ramps. Hard cuts jump directly to the new center.
    parts = [f"{track[0][1]:.5f}"]
    for (a, first, _), (b, last, cut) in zip(track, track[1:]):
        delta = last - first
        if abs(delta) < .001 or b <= a:
            continue
        phase = f"gte(t,{b:.3f})" if cut else f"clip((t-{a:.3f})/{b-a:.3f},0,1)"
        parts.append(f"{delta:+.5f}*{phase}")
    return "".join(parts)


def kept_frames(segments):
    """Round cumulative output time so many edits do not accumulate A/V drift."""
    taken, elapsed = 0, 0.
    ranges = []
    for start, end in segments:
        elapsed += end - start
        total = round(elapsed * 30)
        frames = total - taken
        first = round(start * 30)
        if frames > 0:
            ranges.append(f"between(n,{first},{first + frames - 1})")
        taken = total
    return "select='" + "+".join(ranges) + "',setpts=N/(30*TB)"


def edited_audio(segments, source_span):
    """Splice at sample precision and soften waveform discontinuities at jump cuts."""
    labels = [f"part{i}" for i in range(len(segments))]
    setup = f"[0:a:0]aresample=async=1:first_pts=0,apad=whole_dur={source_span:.6f}"
    if len(labels) > 1:
        setup += f",asplit={len(labels)}"
    graph = [setup + "".join(f"[{name}]" for name in labels)]
    for i, (start, end) in enumerate(segments):
        graph.append(f"[part{i}]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.006,afade=t=out:st={max(0,end-start-.006):.6f}:d=0.006[a{i}]")
    sources = "".join(f"[a{i}]" for i in range(len(labels)))
    graph.append(sources + f"concat=n={len(labels)}:v=0:a=1[editedvoice]")
    return graph


def accent_curve(times, clock):
    # Move quickly onto emphasis, hold for a beat, then release gently.
    return "+".join(f"max(0,min(1,min(({clock}-{max(0,t-.14):.4f})/.14,({t+1.15:.4f}-{clock})/.30)))"
                    for t in times)


def accent_zoom(times, width, height, style="auto"):
    if style in ("cinematic_trailer", "minimal_luxury"):
        # Majestic slow continuous cinematic push-in across the clip
        return (f",zoompan=z='min(1.08, 1+0.0025*on/30)':x='(iw-iw/zoom)/2':"
                f"y='(ih-ih/zoom)*.44':d=1:s={width}x{height}:fps=30,setsar=1")
    elif style in ("hyper_viral", "meme_pop"):
        # Snappy, punchy 18% pop zoom with rapid 0.08s rise
        curve = "+".join(f"max(0,min(1,min(((on/30)-{max(0,t-.08):.4f})/.08,({t+1.0:.4f}-(on/30))/.22)))" for t in times)
        return (f",zoompan=z='1+.18*min(1,{curve})':x='(iw-iw/zoom)/2':"
                f"y='(ih-ih/zoom)*.44':d=1:s={width}x{height}:fps=30,setsar=1")
    elif style == "gaming_montage":
        # Action clutch zoom (15% zoom, 0.10s rise)
        curve = "+".join(f"max(0,min(1,min(((on/30)-{max(0,t-.10):.4f})/.10,({t+1.1:.4f}-(on/30))/.25)))" for t in times)
        return (f",zoompan=z='1+.15*min(1,{curve})':x='(iw-iw/zoom)/2':"
                f"y='(ih-ih/zoom)*.44':d=1:s={width}x{height}:fps=30,setsar=1")
    elif style == "tech_futuristic":
        # Cyber step zoom (12% zoom)
        curve = "+".join(f"max(0,min(1,min(((on/30)-{max(0,t-.06):.4f})/.06,({t+.95:.4f}-(on/30))/.20)))" for t in times)
        return (f",zoompan=z='1+.12*min(1,{curve})':x='(iw-iw/zoom)/2':"
                f"y='(ih-ih/zoom)*.44':d=1:s={width}x{height}:fps=30,setsar=1")
    else:
        curve = accent_curve(times, "(on/30)")
        return (f",zoompan=z='1+.10*min(1,{curve})':x='(iw-iw/zoom)/2':"
                f"y='(ih-ih/zoom)*.44':d=1:s={width}x{height}:fps=30,setsar=1")


def follow_subject(ffmpeg, source_args, folder, duration, source_ratio, target_ratio):
    # Bound tracking time and expression size even for user-defined long excerpts.
    fps = min(2., 60 / max(duration, 1))
    width, height = 320, max(18, round(320 / source_ratio))
    output = ffmpeg(["-threads", "2", *source_args, "-t", str(duration), "-map", "0:v:0", "-an",
                     "-vf", f"fps={fps:.5f},scale={width}:{height}:flags=fast_bilinear",
                     "-pix_fmt", "gray", "-f", "rawvideo", "-"], folder, check=False)
    if output.returncode:
        return None
    count = len(output.stdout) // (width * height)
    frames = np.frombuffer(output.stdout, np.uint8, count=count*width*height).reshape(count, height, width)
    return center_expression(crop_track(frames, target_ratio / source_ratio, fps))


@functools.lru_cache(maxsize=1)
def hardware_encoder(ffmpeg):
    if os.name != "nt":
        return ()
    encoders = [
        ("nvEncodeAPI64.dll", ("-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "20", "-b:v", "0")),
        ("libvpl.dll", ("-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "20")),
        ("amfrt64.dll", ("-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "19", "-qp_p", "21")),
    ]
    for library, args in encoders:
        try:
            # Check only drivers installed in the OS search directories.
            ctypes.WinDLL(library, winmode=0x800)
            command = [ffmpeg, "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                       "color=s=320x240:r=30", "-frames:v", "3", *args, "-f", "null", "-"]
            if subprocess.run(command, capture_output=True, timeout=4).returncode == 0:
                return args
        except (OSError, subprocess.TimeoutExpired):
            continue
    return ()
