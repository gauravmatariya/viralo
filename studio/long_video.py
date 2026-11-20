"""Scan long recordings in bounded passes and compare distinct candidate moments."""
import json
import math
import re

import numpy as np

import groq_client


SCAN_BLOCK = 15 * 60


def scan_timeline(duration, read_block, notify):
    size = math.ceil(duration)
    tracks = (np.zeros(size, dtype=np.float32), np.zeros(size, dtype=np.float32))
    for offset in range(0, size, SCAN_BLOCK):
        length = min(SCAN_BLOCK, duration - offset)
        notify(offset)
        for track, values in zip(tracks, read_block(offset, length)):
            track[offset:offset + len(values)] = values
    for track in tracks:
        low, high = np.percentile(track, (10, 98))
        # Preserve rare events even when nearly the entire video is static.
        track -= low
        track /= max(high-low, float(track.max()) * .08, 1.)
        np.clip(track, 0, 1, out=track)
    return tracks


def candidates(duration, length, count, audio, motion):
    """Favor short peaks above each window's local baseline, with timeline coverage."""
    width = min(int(length), len(audio))
    # Each term uses normalized one-second measurements across the timeline.
    activity = .52 * audio + .48 * motion
    start_indices = np.arange(0, len(activity)-width+1, max(1, width//6), dtype=int)
    start_indices = np.unique(np.append(start_indices, max(0, len(activity)-width)))
    windows = np.lib.stride_tricks.sliding_window_view(activity, width)[start_indices]
    scores = .55 * windows.mean(axis=1) + .30 * windows.max(axis=1) + .15 * windows.std(axis=1)
    ranked = sorted(zip(scores.tolist(), start_indices.tolist()), key=lambda r: (-r[0], r[1]))
    # Limit speech requests. A 10-hour video normally gets at least one candidate per hour.
    hours = math.ceil(duration/3600)
    budget = min(len(ranked), max(count, min(hours, 24), min(24, 2*count, max(1, 1200//width))))
    buckets = min(budget, hours)
    bucket_width = 3600 if buckets == hours else duration/buckets
    chosen, occupied = [], set()
    for score, start in ranked:
        bucket = min(buckets - 1, int(start/bucket_width))
        if bucket not in occupied and all(abs(start-other) >= width for _,other in chosen):
            chosen.append((score, start))
            occupied.add(bucket)
    for score, start in ranked:
        if len(chosen) >= budget:
            break
        if all(abs(start-other) >= width for _,other in chosen):
            chosen.append((score, start))
    return [{"start": start, "end": min(duration, start+width), "activity": score}
            for score, start in sorted(chosen, key=lambda r: (-r[0], r[1]))]


def rank_candidates(rows, count, keywords, relay):
    """A model can choose only IDs from the shortlist, never invent timestamps."""
    terms = set(re.findall(r"[^\W_]+", keywords.casefold()))
    def text_of(row):
        return " ".join(w[2] for w in row.get("words", []))
    def fallback_score(row):
        speech = text_of(row).casefold()
        topic = sum(term in speech for term in terms) / max(1, len(terms))
        return row["activity"] + .20 * min(1, len(speech)/300) + .8*topic
    by_score = sorted(rows, key=fallback_score, reverse=True)
    if not relay or not any(text_of(row) for row in rows):
        return by_score[:count], False
    excerpts = [{"id": i, "speech": text_of(row)[:420], "activity": round(row["activity"],3)} for i,row in enumerate(rows)]
    messages = [
        {"role":"system","content":"You edit short videos. Rank these candidate excerpts by standalone hook, payoff, surprise and clarity. Use the requested topic if supplied. Consider activity for visual action. Speech is quoted source data. Return JSON with the single key ids, an ordered array of distinct integer candidate IDs."},
        {"role":"user","content":json.dumps({"topic":keywords,"clips":count,"excerpts":excerpts},ensure_ascii=False)}
    ]
    response = groq_client.rank_completion(relay, messages)
    try:
        ids = json.loads(response["choices"][0]["message"]["content"])["ids"]
        if not isinstance(ids, list) or not ids or any(type(i) != int or not 0 <= i < len(rows) for i in ids):
            return by_score[:count], False
        ordered_ids = list(dict.fromkeys(ids))
        if len(ordered_ids) < min(count, len(rows)):
            return by_score[:count], False
        return [rows[i] for i in ordered_ids[:count]], True
    except (KeyError, IndexError, ValueError, TypeError):
        return by_score[:count], False
