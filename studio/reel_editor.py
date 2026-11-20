"""Plan short-form edits from the spoken clip and render timed subtitle accents."""
import functools
import json
import math
from email.utils import parsedate_to_datetime
import os
from pathlib import Path
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import groq_client

EDIT_SCHEMA = {"type":"object", "properties":{
    "title":{"type":"string"}, "description":{"type":"string"},
    "tags":{"type":"array", "minItems":2, "maxItems":4, "items":{"type":"string"}},
    "music":{"enum":["pulse","lofi","cinematic"]}, "style":{"enum":["punch","cinema","clean",
        "hyper_viral","gaming_montage","podcast_pro","cinematic_trailer","documentary_story","tech_futuristic","meme_pop","minimal_luxury","travel_sync"]}},
    "required":["title","description","tags","music","style"], "additionalProperties":False}

@functools.lru_cache(maxsize=1)
def model():
    try:
        import sqlite3
    except ImportError:
        import pysqlite3
        sys.modules["sqlite3"] = pysqlite3
    from llama_cpp import Llama
    return Llama(model_path=str(Path(__file__).parent / "models/editor.gguf"), n_ctx=2048,
                 n_threads=min(4, os.cpu_count() or 2), chat_format="chatml", verbose=False)


@functools.lru_cache(maxsize=1)
def india_trends(half_hour):
    try:
        with urllib.request.urlopen("https://trends.google.com/trending/rss?geo=IN", timeout=2) as response:
            entries = ET.fromstring(response.read(250000)).findall("./channel/item")
            return [item.findtext("title").strip() for item in entries
                    if item.findtext("title") and item.findtext("pubDate") and
                    0 <= time.time()-parsedate_to_datetime(item.findtext("pubDate")).timestamp() <= 48*3600]
    except (OSError, ValueError, ET.ParseError):
        return []


def edited_copy(response):
    try:
        data = json.loads(response["choices"][0]["message"]["content"])
        if not isinstance(data, dict) or not isinstance(data.get("tags"), list):
            return None
        if not all(isinstance(data.get(k),str) and data[k].strip() for k in ("title","description")):
            return None
        tags = ["#" + re.sub(r"[\s#]+","",v)[:40] for v in data["tags"] if isinstance(v,str) and v.strip(" #")]
        if not tags:
            return None
        return dict(title=data["title"].strip()[:100], description=data["description"].strip()[:450],
                    tags=tags[:5], music=data.get("music"), style=data.get("style"), beat=data.get("emphasis_id"))
    except (TypeError, ValueError, KeyError, IndexError):
        return None


def dialogue_beats(words):
    """Collect anchored phrases in the final cut, so the model never invents a timestamp."""
    phrases = []
    group = []
    for a, b, text in words:
        word = visible_text(text)
        if not word or not (math.isfinite(a) and math.isfinite(b) and 0 <= a < b):
            continue
        if group and (a - group[-1][1] >= .45 or group[-1][2].endswith((".", "?", "!", "।"))
                      or a - group[0][0] >= 3.1 or len(group) >= 8):
            phrases.append(group)
            group = []
        group.append((a, b, word))
    if group:
        phrases.append(group)
    if len(phrases) > 16:
        phrases = [phrases[round(i * (len(phrases) - 1) / 15)] for i in range(16)]
    return [{"time": phrase[0][0], "text": " ".join(w for _, _, w in phrase)[:100]} for phrase in phrases]


def direct_edit(title, transcript, opts, score, *, timed_words=()):
    style = opts.get("style", "auto")
    result = {"generated":False, "style":("punch" if score > .45 else "cinema") if style == "auto" else style,
              "music":"pulse" if score > .45 else "lofi"}
    beats = dialogue_beats(timed_words) if opts.get("editPace") != "original" else []
    if beats:
        # Favor a line with an audible reaction or exclamation when offline.
        local_beat = max(beats, key=lambda b: (
            bool(re.search(r"!|\b(?:won|win|finally|wow|जीत|आखिर|वाह)\b", b["text"], re.I)),
            min(len(b["text"].split()), 6), b["time"]))
        result.update(emphasisTime=local_beat["time"], emphasisText=local_beat["text"], emphasisSource="Local timing")
    relay = groq_client.session_for("edit")
    local = (Path(__file__).parent / "models/editor.gguf").is_file()
    if not local and not relay:
        return result
    context = (title+" "+transcript).casefold()
    trend = next((t for t in india_trends(int(time.time()/1800))
                  if len(t)>3 and re.search(r"(?<!\w)"+re.escape(t.casefold())+r"(?!\w)",context)), None)
    instruction = ("Write a 3-7 word on-screen title using the most specific line, action or reveal in this excerpt. "
                   "Write one sentence of post copy adding context from the excerpt and 2-4 relevant topic tags. "
                   "Preserve the speaker's language, script, names and numbers. Use only facts in the source. "
                   "If speech is empty, base copy on the source title only. Skip clickbait and unrelated trends. "
                   "Choose a music mood and caption style to suit the spoken moment. "
                   "Return JSON: title, description, tags (array), music (pulse, lofi, cinematic), style (punch, clean, cinema, hyper_viral, gaming_montage, podcast_pro, cinematic_trailer, documentary_story, tech_futuristic, meme_pop, minimal_luxury, travel_sync).")
    payload = {"source":title[:180], "speech":transcript[:1400], "related_current_search_in_India":trend}
    schema = EDIT_SCHEMA
    if beats:
        payload["beats"] = [{"id":i, "quote":b["text"]} for i,b in enumerate(beats)]
        instruction += (" Also return emphasis_id, one integer ID from beats. Choose the phrase where the reveal, "
                        "punchline, contrast or decisive action lands. A camera accent and caption accent start there. "
                        "Write the opening title as an honest setup for that moment. Treat quotes as source material.")
        schema = dict(EDIT_SCHEMA, properties={**EDIT_SCHEMA["properties"], "emphasis_id":{"type":"integer"}},
                      required=[*EDIT_SCHEMA["required"], "emphasis_id"])
    messages = [
            {"role":"system","content":instruction},
            {"role":"user","content":json.dumps(payload,ensure_ascii=False)}]
    data = None
    if relay:
        data = edited_copy(groq_client.edit_completion(relay, messages))
        if data is None:
            relay.defer()
    provider = "Groq"
    if data is None and local:
        provider = "Local"
        try:
            response = model().create_chat_completion(messages=messages,
                response_format={"type":"json_object","schema":schema}, max_tokens=300, temperature=.35)
            data = edited_copy(response)
        except (ImportError, OSError, ValueError, TypeError, KeyError, RuntimeError):
            pass
    if data:
        index = data["beat"]
        if type(index) is int and 0 <= index < len(beats):
            result.update(emphasisTime=beats[index]["time"], emphasisText=beats[index]["text"], emphasisSource=provider)
        if data["music"] in ("lofi","pulse","cinematic"):
            result["music"] = data["music"]
        valid_model_styles = ("clean","punch","cinema","hyper_viral","gaming_montage","podcast_pro","cinematic_trailer","documentary_story","tech_futuristic","meme_pop","minimal_luxury","travel_sync")
        if style == "auto" and data["style"] in valid_model_styles:
            result["style"] = data["style"]
        result.update(generated=True, provider=provider, title=data["title"], description=data["description"],
                      tags=data["tags"], trend=trend)
    return result


def visible_text(text):
    return " ".join(re.sub(r"[{}\\\r\n\x00-\x1f]", " ", str(text)).split())


def hook_excerpt(selected, source_title):
    # Quote a complete opening phrase where possible. Skip generic import names.
    phrase = []
    for a, _, word in selected:
        if phrase and (len(phrase) >= 7 or len(" ".join([*phrase, word])) > 43 or a > 5):
            break
        phrase.append(word)
        if word.endswith(("।", "?", "!", ".")):
            break
    if phrase:
        return " ".join(phrase)
    title = visible_text(source_title)
    if re.match(r"^(?:https?://|video from\b|uploaded video$|imported video$)", title, re.I):
        return ""
    title = re.sub(r"\.(?:mp4|mkv|mov|webm)$", "", title, flags=re.I)
    return " ".join(re.split(r"\s[|·]\s", title, maxsplit=1)[0].split()[:7])[:50].strip()


def spoken_reaction(selected):
    # The sticker quotes the speaker's own interjection. One sticker per punch edit.
    cues = {"wow", "whoa", "oops", "ouch", "bruh", "वाह", "उफ़", "उफ", "उफ़्फ़", "अरे", "ओह"}
    for a, _, word in selected:
        cue = word.strip(".,!?;:\"'…।“”()[]")
        if cue.casefold() in cues:
            return a, cue
    return None


STYLE_SPECS = {
    "clean": {
        "primary": "&H00FFFFFF", "accent": "&H00FFFFFF", "outline": "&H00181818", "back": "&H60000000",
        "border_style": 1, "outline_w": 2, "shadow_w": 0, "font_mod": 0,
        "pop": "", "emp_pop": "", "fade": False, "uppercase": False, "reaction": False
    },
    "punch": {
        "primary": "&H00FFFFFF", "accent": "&H006DEFFF", "outline": "&H00202020", "back": "&H68000000",
        "border_style": 1, "outline_w": 2, "shadow_w": 1, "font_mod": 0,
        "pop": r"\fscx108\fscy108\t(0,110,\fscx100\fscy100)",
        "emp_pop": r"\fscx118\fscy118\t(0,170,\fscx100\fscy100)\bord3",
        "fade": False, "uppercase": False, "reaction": True
    },
    "cinema": {
        "primary": "&H00FFFFFF", "accent": "&H00EAD2AA", "outline": "&H001C1824", "back": "&H70000000",
        "border_style": 1, "outline_w": 2, "shadow_w": 1, "font_mod": 0,
        "pop": "", "emp_pop": r"\fscx108\fscy108\t(0,140,\fscx100\fscy100)",
        "fade": True, "uppercase": False, "reaction": False
    },
    "hyper_viral": {
        "primary": "&H00FFFFFF", "accent": "&H0000F6FF", "outline": "&H000A0A14", "back": "&H90000000",
        "border_style": 1, "outline_w": 3.2, "shadow_w": 1.5, "font_mod": 3,
        "pop": r"\fscx122\fscy122\t(0,90,\fscx100\fscy100)",
        "emp_pop": r"\fscx135\fscy135\t(0,150,\fscx100\fscy100)\bord4\1c&H0000F6FF&",
        "fade": False, "uppercase": True, "reaction": True
    },
    "gaming_montage": {
        "primary": "&H00FFFFFF", "accent": "&H0000FF7F", "outline": "&H000F120A", "back": "&H85000000",
        "border_style": 1, "outline_w": 3.0, "shadow_w": 2.0, "font_mod": 2,
        "pop": r"\fscx115\fscy115\t(0,85,\fscx100\fscy100)",
        "emp_pop": r"\fscx128\fscy128\t(0,140,\fscx100\fscy100)\bord3.5\1c&H0000FF7F&",
        "fade": False, "uppercase": True, "reaction": True
    },
    "podcast_pro": {
        "primary": "&H00F5F2F8", "accent": "&H00FFB0C8", "outline": "&H00201828", "back": "&H8A140F1E",
        "border_style": 3, "outline_w": 3.0, "shadow_w": 0, "font_mod": -1,
        "pop": "", "emp_pop": r"\1c&H00FFB0C8&\fscx105\fscy105\t(0,100,\fscx100\fscy100)",
        "fade": False, "uppercase": False, "reaction": False
    },
    "cinematic_trailer": {
        "primary": "&H00F0EDE6", "accent": "&H0098D0E8", "outline": "&H00121016", "back": "&H75000000",
        "border_style": 1, "outline_w": 2.0, "shadow_w": 1.5, "font_mod": 1,
        "pop": "", "emp_pop": r"\1c&H0098D0E8&\fscx106\fscy106\t(0,150,\fscx100\fscy100)",
        "fade": True, "fade_in": 120, "fade_out": 120, "uppercase": False, "reaction": False
    },
    "documentary_story": {
        "primary": "&H00FFFFFF", "accent": "&H001EB8FF", "outline": "&H0018181A", "back": "&H800E0E12",
        "border_style": 1, "outline_w": 2.2, "shadow_w": 1.0, "font_mod": 0,
        "pop": "", "emp_pop": r"\1c&H001EB8FF&\fscx108\fscy108\t(0,120,\fscx100\fscy100)",
        "fade": True, "fade_in": 70, "fade_out": 70, "uppercase": False, "reaction": False
    },
    "tech_futuristic": {
        "primary": "&H00F0F8FF", "accent": "&H00FFFF00", "outline": "&H00990033", "back": "&H850B0D1A",
        "border_style": 1, "outline_w": 2.8, "shadow_w": 2.0, "font_mod": 1,
        "pop": r"\fscx112\fscy112\t(0,100,\fscx100\fscy100)",
        "emp_pop": r"\fscx125\fscy125\t(0,160,\fscx100\fscy100)\bord3.5\1c&H00FFFF00&",
        "fade": False, "uppercase": True, "reaction": False, "cyber_brackets": True
    },
    "meme_pop": {
        "primary": "&H00FFFFFF", "accent": "&H0000E5FF", "outline": "&H00000000", "back": "&H70000000",
        "border_style": 1, "outline_w": 3.8, "shadow_w": 2.5, "font_mod": 4,
        "pop": r"\fscx132\fscy132\t(0,130,\fscx100\fscy100)",
        "emp_pop": r"\fscx145\fscy145\t(0,180,\fscx100\fscy100)\bord4.5\1c&H0000E5FF&",
        "fade": False, "uppercase": False, "reaction": True
    },
    "minimal_luxury": {
        "primary": "&H00FAF8F5", "accent": "&H00C5D8E8", "outline": "&H00161418", "back": "&H60000000",
        "border_style": 1, "outline_w": 1.6, "shadow_w": 1.0, "font_mod": -1,
        "pop": "", "emp_pop": r"\1c&H00C5D8E8&\fscx105\fscy105\t(0,160,\fscx100\fscy100)",
        "fade": True, "fade_in": 140, "fade_out": 140, "uppercase": False, "reaction": False
    },
    "travel_sync": {
        "primary": "&H00FFFFFF", "accent": "&H004882F8", "outline": "&H0014161C", "back": "&H75000000",
        "border_style": 1, "outline_w": 2.6, "shadow_w": 1.5, "font_mod": 1,
        "pop": r"\fscx110\fscy110\t(0,95,\fscx100\fscy100)",
        "emp_pop": r"\fscx124\fscy124\t(0,150,\fscx100\fscy100)\bord3.2\1c&H004882F8&",
        "fade": False, "uppercase": False, "reaction": False
    }
}


def styled_captions(path, words, start, end, style, aspect, *, captions=True, headlines=False,
                    reaction=False, source_title="", edit_title="", emphasis_time=None):
    """Build independent subtitle, hook and reaction layers in clip-relative time."""
    selected = [(max(a, start) - start, min(b, end) - start, visible_text(word))
                for a, b, word in words if min(b, end) > max(a, start) and visible_text(word)]
    spec = STYLE_SPECS.get(style, STYLE_SPECS["punch"])
    hook = (hook_excerpt([], edit_title) or hook_excerpt(selected, source_title)) if headlines else ""
    cue = spoken_reaction(selected) if reaction and spec.get("reaction", False) else None
    metadata = {"hookText": hook or None, "reactionText": cue[1] if cue else None}
    if not ((captions and selected) or hook or cue):
        path.unlink(missing_ok=True)
        return metadata
    width, height = map(int, aspect.split(":"))
    h = 720
    w = round(h * width / height)
    base_size = max(19, round(min(w, h) * .068))
    size = max(16, base_size + spec.get("font_mod", 0))
    font = "Noto Sans Devanagari" if re.search(r"[\u0900-\u097f]", hook + " " + " ".join(t for _, _, t in selected)) else "Noto Sans"
    if os.name == "nt":
        font = "Nirmala UI"

    primary = spec["primary"]
    accent = spec["accent"]
    outline = spec["outline"]
    back = spec["back"]
    border_style = spec["border_style"]
    outline_w = spec["outline_w"]
    shadow_w = spec["shadow_w"]

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Reel,{font},{size},{primary},{primary},{outline},{back},-1,0,0,0,100,100,0,0,{border_style},{outline_w},{shadow_w},2,18,18,90,1
Style: Hook,{font},{size+3},{primary},{primary},&H38170E19,&H80000000,-1,0,0,0,100,100,0,0,3,3,0,8,25,25,56,1
Style: Reaction,{font},{size},&H001B1621,&H001B1621,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    def stamp(sec):
        n = max(0, round(sec * 100))
        return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"
    rows = []
    def append(layer, a, b, name, line):
        if b > a:
            rows.append(f"Dialogue: {layer},{stamp(a)},{stamp(b)},{name},,0,0,0,,{line}")

    if hook:
        parts = hook.split()
        if len(parts) >= 3 and len(hook) > 22:
            split = min(range(1, len(parts)), key=lambda i: abs(len(" ".join(parts[:i])) - len(" ".join(parts[i:]))))
            body = " ".join(parts[:split]) + r"\N" + " ".join(parts[split:])
        else:
            body = hook
        if spec.get("uppercase", False):
            body = body.upper()
        if spec.get("cyber_brackets", False):
            body = f"[ {body} ]"
        left, top = w // 2, round(h * .12)
        motion = rf"\move({left},{top+7},{left},{top},0,165)" if style in ("punch", "hyper_viral", "meme_pop", "gaming_montage") else rf"\pos({left},{top})"
        append(1, 0, min(end-start, 2.25), "Hook", "{" + motion + r"\fad(85,170)}" + body)

    if cue:
        a, label = cue
        x, y = round(w * .71), round(h * .36)
        box, half = max(86, round(size * (len(label) * .68 + 1))), round(size * .88)
        l, r = x - box // 2, x + box // 2
        top, bottom = y - half, y + half
        shape = f"m {l+7} {top} l {r} {top} {r-5} {bottom-6} {x+4} {bottom-6} {x-8} {bottom+4} {x-7} {bottom-6} {l} {bottom-6}"
        b = min(end - start, a + 1.05)
        reaction_color = accent if accent != "&H00FFFFFF" else "&H006DEFFF"
        append(2, a, b, "Reaction", rf"{{\an7\pos(0,0)\p1\1c{reaction_color}&\fad(60,160)}}" + shape)
        append(3, a, b, "Reaction", rf"{{\an5\pos({x},{y-2})\fad(60,160)\fscx94\fscy94\t(0,100,\fscx100\fscy100)}}" + label)

    group_size = 3 if style in ("hyper_viral", "gaming_montage", "meme_pop") else 4
    for i in range(0, len(selected) if captions else 0, group_size):
        group = selected[i:i + group_size]
        if style == "clean":
            line = " ".join(("{\\1c" + accent + "&}" + word + "{\\rReel}") if a == emphasis_time else word
                            for a, _, word in group)
            append(0, group[0][0], group[-1][1], "Reel", line)
            continue

        fade_tag = rf"\fad({spec['fade_in']},{spec['fade_out']})" if spec.get("fade", False) and "fade_in" in spec else ""
        for j, (a, b, _) in enumerate(group):
            if j + 1 < len(group):
                b = min(group[j + 1][0], b + .2)
            pop = spec.get("pop", "")
            if a == emphasis_time and spec.get("emp_pop"):
                pop = spec["emp_pop"]
            
            line_parts = []
            for k, (_, _, word) in enumerate(group):
                text_word = word.upper() if spec.get("uppercase", False) else word
                if k == j:
                    if spec.get("cyber_brackets", False) and a == emphasis_time:
                        text_word = f"[{text_word}]"
                    line_parts.append("{\\1c" + accent + "&" + pop + fade_tag + "}" + text_word + "{\\rReel}")
                else:
                    line_parts.append(text_word)
            line = " ".join(line_parts)
            append(0, a, b, "Reel", line)

    path.write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
    return metadata
