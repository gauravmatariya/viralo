"""Frame a persistent corner camera above the complete game on portrait exports."""
import math
import numpy as np

from portrait_edit import center_expression, crop_track, face_cascade


def camera_box(detections, width, height):
    """Require the same small, off-center face through most of the shot."""
    corners = {}
    for boxes in detections:
        seen = set()
        for x, y, w, h in sorted(boxes, key=lambda b: -b[2]):
            cx, cy = (x + w / 2) / width, (y + h / 2) / height
            if .25 < cx < .75 or .40 < cy < .60 or w > width * .18:
                continue
            key = (cx > .5, cy > .5)
            if key not in seen:
                corners.setdefault(key, []).append((cx, cy, w / width, h / height))
                seen.add(key)
    cluster = max(corners.values(), key=len, default=[])
    if len(cluster) < max(3, math.ceil(.7 * len(detections))):
        return None
    box = np.median(cluster, axis=0)
    spread = np.percentile(np.abs(np.asarray(cluster) - box), 85, axis=0)
    return box if spread[0] < .035 and spread[1] < .055 else None


def inset_border(frames, box):
    """Automatic mode also needs a persistent inset edge between the camera and game."""
    cx, cy, w, h = box
    height, width = frames[0].shape
    area = np.stack(frames).astype(np.int16)
    ys = slice(max(0, int((cy-h*.7)*height)), min(height, math.ceil((cy+h*.7)*height)))
    xs = slice(max(0, int((cx-w*.7)*width)), min(width, math.ceil((cx+w*.7)*width)))
    for axis, band, center, size, extent in ((2, area[:,ys,:], cx, w, width), (1, area[:,:,xs], cy, h, height)):
        direction = 1 if center < .5 else -1
        bounds = sorted([int((center + direction*k*size)*extent) for k in (.85, 3.3)])
        edge = np.abs(np.diff(band, axis=axis)).mean(axis=3-axis)
        strip = edge[:, max(0,bounds[0]):min(extent-1,bounds[1]+1)]
        if strip.size and np.any((strip > 20).mean(axis=0) >= .8):
            return True
    return False


def split_filter(box, source_ratio, width, height, camera_effect=None):
    cx, cy, _, face_height = box
    upper = 2 * round(height * .42 / 2)
    lower = height - upper
    crop_h = min(.95, face_height * 2.25)
    crop_w = crop_h * (width / upper) / source_ratio
    left = max(0., min(1 - crop_w, cx - crop_w / 2))
    top = max(0., min(1 - crop_h, cy - crop_h * .43))
    accent = camera_effect(width, upper) if camera_effect else ""
    return (
        f"[0:v:0]fps=30,split=3[cam][game][amb];"
        f"[cam]crop=iw*{crop_w:.6f}:ih*{crop_h:.6f}:iw*{left:.6f}:ih*{top:.6f},"
        f"scale={width}:{upper},setsar=1{accent}[face];"
        f"[amb]scale={max(8,width//8)}:{max(8,lower//8)},gblur=sigma=5,"
        f"scale={width}:{lower},eq=brightness=-0.18[bed];"
        f"[game]scale={width}:{lower}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[play];"
        f"[bed][play]overlay=(W-w)/2:(H-h)/2[panel];[face][panel]vstack=inputs=2,setsar=1"
    )


def framing_plan(ffmpeg, args, folder, duration, ratio, width, height, mode, camera_effect=None):
    fps = min(2., 60 / max(duration, 1))
    sw, sh = 384, max(20, round(384 / ratio))
    result = ffmpeg(["-threads", "2", *args, "-t", str(duration), "-map", "0:v:0", "-an",
                     "-vf", f"fps={fps:.5f},scale={sw}:{sh}:flags=fast_bilinear",
                     "-pix_fmt","gray","-f","rawvideo","-"], folder, check=False)
    n = len(result.stdout) // (sw*sh)
    if result.returncode or not n:
        return None, None
    frames = np.frombuffer(result.stdout, np.uint8, count=n*sw*sh).reshape(n, sh, sw)
    cache = {}
    cascade = face_cascade()
    def detect(frame):
        address = frame.ctypes.data
        if address not in cache:
            cache[address] = (cascade.detectMultiScale(frame, scaleFactor=1.1, minNeighbors=4, minSize=(14,14))
                              if cascade is not None else [])
        return cache[address]
    if height > width:
        samples = [frames[i] for i in np.linspace(0,n-1,min(9,n),dtype=int)]
        box = camera_box([detect(f) for f in samples], sw, sh)
        if box is not None and (mode == "gameplay" or inset_border(samples, box)):
            return None, split_filter(box, ratio, width, height, camera_effect)
    if mode == "gameplay":
        return None, None
    return center_expression(crop_track(frames, (width / height) / ratio, fps, detect)), None
