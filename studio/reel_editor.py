"""Plan short-form edits from the spoken clip and render timed subtitle accents."""
import functools
import json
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
    "music":{"enum":["pulse","lofi","cinematic"]}, "style":{"enum":["punch","cinema","clean"]}},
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
                    tags=tags[:5], music=data.get("music"), style=data.get("style"))
    except (TypeError, ValueError, KeyError, IndexError):
        return None


def direct_edit(title, transcript, opts, score):
    style = opts.get("style", "auto")
    result = {"generated":False, "style":("punch" if score > .45 else "cinema") if style == "auto" else style,
              "music":"pulse" if score > .45 else "lofi"}
    relay = groq_client.session_for("edit")
    local = (Path(__file__).parent / "models/editor.gguf").is_file()
    if not local and not relay:
        return result
    context = (title+" "+transcript).casefold()
    trend = next((t for t in india_trends(int(time.time()/1800))
                  if len(t)>3 and re.search(r"(?<!\w)"+re.escape(t.casefold())+r"(?!\w)",context)), None)
    instruction = ("You edit short reels. Write one specific short hook title, a one-sentence caption, and 2-4 topic tags. "
                   "Use the language of the supplied speech. Use only facts in the source. If speech is empty, "
                   "base copy on the source title only. Avoid generic viral claims. Choose a music mood and caption style. "
                   "Return JSON: title, description, tags (array), music (pulse, lofi, cinematic), style (punch, clean, cinema).")
    messages = [
            {"role":"system","content":instruction},
            {"role":"user","content":json.dumps({"source":title[:180], "speech":transcript[:1400],
                "related_current_search_in_India":trend},ensure_ascii=False)}]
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
                response_format={"type":"json_object","schema":EDIT_SCHEMA}, max_tokens=280, temperature=.35)
            data = edited_copy(response)
        except (ImportError, OSError, ValueError, TypeError, KeyError, RuntimeError):
            pass
    if data:
        if data["music"] in ("lofi","pulse","cinematic"):
            result["music"] = data["music"]
        if style == "auto" and data["style"] in ("clean","punch","cinema"):
            result["style"] = data["style"]
        result.update(generated=True, provider=provider, title=data["title"], description=data["description"],
                      tags=data["tags"], trend=trend)
    return result


def styled_captions(path, words, start, end, style, aspect):
    width, height = map(int, aspect.split(":"))
    h = 720
    w = round(h*width/height)
    size = max(19,round(min(w,h)*.068))
    font = "Noto Sans Devanagari" if any(re.search("[\u0900-\u097f]", word) for _,_,word in words) else "Noto Sans"
    if os.name == "nt":
        font = "Nirmala UI"
    accent = "&H006DEFFF" if style=="punch" else "&H00EAD2AA"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Reel,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00202020,&H68000000,-1,0,0,0,100,100,0,0,1,2,1,2,18,18,90,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    def stamp(sec):
        n=max(0,round(sec*100))
        return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"
    selected = [(max(a,start)-start,min(b,end)-start,re.sub(r"[{}\\\r\n]","",word))
                for a,b,word in words if b>start and a<end and min(b,end)>max(a,start)]
    rows = []
    for i in range(0,len(selected),4):
        group = selected[i:i+4]
        for j,(a,b,_) in enumerate(group):
            if j + 1 < len(group):
                b = min(group[j+1][0], b+.2)
            line = " ".join(("{\\1c"+accent+"&}"+word+"{\\rReel}") if k==j else word for k,(_,_,word) in enumerate(group))
            rows.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},Reel,,0,0,0,,{line}")
    if rows:
        path.write_text(head+"\n".join(rows)+"\n",encoding="utf-8")
