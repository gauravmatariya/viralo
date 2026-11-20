"""Build a chronological reel timeline from measured activity and word boundaries."""
import math
import re

import numpy as np


def _quiet_intervals(activity, offset):
    mask = activity < .15
    changes = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return [(offset + a, offset + b) for a, b in zip(changes[::2], changes[1::2])]


def edit_timeline(start, end, words, audio, motion, pace, style="auto"):
    """Return relative source in/out pairs, output words, and output accent cues."""
    length = end - start
    speech = [(max(a, start) - start, min(b, end) - start, word)
              for a, b, word in words if min(b, end) > max(a, start)]
    if pace == "original" or length < 4:
        return [(0., length)], speech, []

    # Preset-specific pacing adjustments
    if style in ("hyper_viral", "gaming_montage", "meme_pop"):
        pause_threshold = 0.95
        min_removal = 0.60
        budget_ratio = 0.45
    elif style in ("cinematic_trailer", "minimal_luxury"):
        pause_threshold = 1.80
        min_removal = 1.00
        budget_ratio = 0.18
    elif style in ("documentary_story", "podcast_pro"):
        pause_threshold = 1.40
        min_removal = 0.80
        budget_ratio = 0.28
    else:
        pause_threshold = 1.35
        min_removal = 0.80
        budget_ratio = 0.35

    lo, hi = math.floor(start), math.ceil(end)
    # Signals are normalized once per source. Slice only the selected highlight.
    activity = np.maximum(audio[lo:hi], motion[lo:hi])
    pauses = []
    previous_end = 0.
    for a, b, _ in speech:
        if a - previous_end >= pause_threshold:
            pauses.append((previous_end, a))
        previous_end = max(previous_end, b)
    if length - previous_end >= pause_threshold:
        pauses.append((previous_end, length))

    # A word-free interval can contain a visual payoff. Preserve its active seconds.
    quiet = _quiet_intervals(activity, lo - start)
    removals = []
    for a, b in pauses:
        for c, d in quiet:
            left, right = max(a + .22, c), min(b - .24, d)
            if left < 1.1:
                left = 1.1
            if right > length - 1.1:
                right = length - 1.1
            if right - left >= min_removal:
                removals.append((left, right))
    if not speech and (len(activity) < 3 or float(np.max(activity)) < .30):
        removals = []  # No evidence to cut a quiet or static recording.

    # Leave breathing room and cap the number of edits on short reels.
    budget = length * budget_ratio
    cuts = []
    for left, right in sorted(removals, key=lambda gap: gap[0] - gap[1]):
        duration = min(right - left, budget)
        if duration < .8 or len(cuts) >= min(6, max(1, int(length / 4))):
            break
        left += (right - left - duration) / 2
        # Cut on the 30 fps render grid so captions and audio stay aligned.
        cut = (math.ceil(left * 30) / 30, math.floor((left + duration) * 30) / 30)
        cuts.append(cut)
        budget -= cut[1] - cut[0]
    segments, cursor = [], 0.
    for left, right in sorted(cuts):
        segments.append((cursor, left))
        cursor = right
    segments.append((cursor, length))

    def output_time(t):
        return sum(max(0., min(b, t) - a) for a, b in segments)

    retimed = [(output_time(a), output_time(b), word) for a, b, word in speech]
    # Favor an expressive word or a measured rise in activity for the next camera move.
    peaks = [(2., a) for a, _, w in speech if re.search(
        r"[!?]|\b(?:wow|watch|wait|finally|clutch|win|won|look)\b|वाह|अरे|देखो|अचानक|जीत", w, re.I)]
    for idx in range(1, len(activity)):
        rise = float(activity[idx] - activity[idx - 1])
        if rise > .16:
            peaks.append((rise, lo - start + idx))
    for a, _ in segments[1:]:
        peaks.append((.45, a))
    accents = []
    for _, at in sorted(peaks, key=lambda item: -item[0]):
        cue = output_time(at)
        if 1 <= cue <= output_time(length) - 1 and all(abs(cue - other) >= 3 for other in accents):
            accents.append(round(cue, 3))
            if len(accents) == 3:
                break
    return segments, retimed, sorted(accents)
