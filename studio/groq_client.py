"""Worker-side client for the studio's optional Groq relay."""
import http.client
import io
import json
import math
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import wave


SESSION_FILE = Path("/vercel/sandbox/.groq-session.json")
SAMPLE_RATE = 16000
CHUNK_SECONDS = 90
_cooldowns = {}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_transport = urllib.request.build_opener(_NoRedirect())


class DesktopGroq:
    def __init__(self, key, task):
        self.key, self.task = key, task

    def defer(self):
        _cooldowns[self.task] = (self.key, time.monotonic() + 300)

    def post(self, body, headers):
        import requests
        api = "https://api.groq.com/openai/v1/"
        try:
            if self.task == "transcribe":
                fields = [("model", "whisper-large-v3-turbo"), ("response_format", "verbose_json"),
                          ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
                if "X-Viralo-Language" in headers:
                    fields.append(("language", headers["X-Viralo-Language"]))
                url = api + "audio/transcriptions"
                options = {"data": fields, "files": {"file": ("speech.wav", body, "audio/wav")}}
            else:
                url = api + "chat/completions"
                response_format = {"type": "json_object"}
                if self.task == "rank":
                    response_format = {"type": "json_schema", "json_schema": {
                        "name": "highlight_ranking", "strict": True, "schema": {
                            "type": "object", "additionalProperties": False, "required": ["ids"],
                            "properties": {"ids": {"type": "array", "items": {"type": "integer"}}}}}}
                options = {"json": {"model": "openai/gpt-oss-20b", "messages": json.loads(body)["messages"],
                                    "reasoning_effort": "low", "max_completion_tokens": 850,
                                    "response_format": response_format}}
            with requests.post(url, headers={"Authorization": "Bearer " + self.key}, timeout=(4, 10),
                               allow_redirects=False, **options) as response:
                if response.status_code == 200:
                    return response.json()
        except (requests.RequestException, ValueError):
            pass
        self.defer()
        return None


def desktop_key():
    key = os.environ.get("GROQ_API_KEY")
    if not key and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as registry:
                key = winreg.QueryValueEx(registry, "GROQ_API_KEY")[0]
        except OSError:
            pass
    return key


class Relay:
    def __init__(self, endpoint, token, task):
        self.endpoint = endpoint
        self.token = token
        self.task = task

    def defer(self):
        _cooldowns[self.task] = (self.token, time.monotonic() + 300)

    def post(self, body, headers):
        try:
            request = urllib.request.Request(self.endpoint, body, headers, method="POST")
            request.add_unredirected_header("Authorization", "Bearer " + self.token)
            with _transport.open(request, timeout=10) as response:
                payload = response.read(512001)
            if len(payload) > 512000:
                raise ValueError("Response too large")
            return json.loads(payload)
        except urllib.error.HTTPError as exc:
            exc.close()
            self.defer()
            return None
        except (OSError, ValueError, http.client.HTTPException):
            self.defer()
            return None


def session_for(task):
    origin = os.environ.get("VIRALO_SITE_ORIGIN")
    if not origin:
        key = desktop_key()
        previous, until = _cooldowns.get(task, (None, 0))
        return DesktopGroq(key, task) if key and not (key == previous and time.monotonic() < until) else None
    try:
        config = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        endpoint, token = config["endpoint"], config["token"]
        url = urllib.parse.urlsplit(endpoint)
        if (url.scheme != "https" or url.username is not None or url.password is not None
                or url.scheme + "://" + url.netloc != origin or url.query or url.fragment
                or not isinstance(token, str) or not token or not token.isascii()
                or any(ord(c) <= 32 or ord(c) >= 127 for c in token)):
            return None
        failed_token, until = _cooldowns.get(task, (None, 0))
        if failed_token == token and time.monotonic() < until:
            return None
        return Relay(endpoint, token, task)
    except (KeyError, TypeError, ValueError, OSError, AttributeError):
        return None


def edit_completion(relay, messages):
    body = json.dumps({"task":"edit", "messages":messages}, ensure_ascii=False).encode("utf-8")
    return relay.post(body, {"Content-Type":"application/json"})


def rank_completion(relay, messages):
    body = json.dumps({"task":"rank", "messages":messages}, ensure_ascii=False).encode("utf-8")
    return relay.post(body, {"Content-Type":"application/json", "X-Viralo-Task":"rank"})


def transcribe_pcm(relay, pcm, language):
    """Send mono PCM16 and return chunk-relative word timings, including empty silence."""
    wav = io.BytesIO()
    with wave.open(wav, "wb") as audio:
        audio.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        audio.writeframes(pcm)
    headers = {"Content-Type": "audio/wav", "X-Viralo-Task": "transcribe"}
    if language:
        headers["X-Viralo-Language"] = language
    data = relay.post(wav.getvalue(), headers)
    if data is None:
        return None
    try:
        duration = len(pcm) / (2 * SAMPLE_RATE)
        rows = data["words"]
        if not isinstance(rows, list):
            raise ValueError("Missing word timestamps")
        words = []
        for row in rows:
            start, end = float(row["start"]), float(row["end"])
            word = row["word"].strip()
            if not math.isfinite(start) or not math.isfinite(end):
                raise ValueError("Invalid word timestamps")
            start, end = max(0, start), min(duration, end)
            if end > start and word:
                words.append((start, end, word))
        if not words and (rows or data["text"].strip()):
            raise ValueError("Transcript has no usable word timings")
        # Match faster-whisper's filter on segments where a silent passage was
        # decoded as low-confidence speech. Use each word's midpoint at borders.
        silence = [(segment["start"], segment["end"]) for segment in data.get("segments", [])
                   if segment.get("no_speech_prob", 0) > .8 and segment.get("avg_logprob", 0) < -1]
        if silence:
            words = [(a,b,w) for a,b,w in words if not any(lo <= (a+b)/2 < hi for lo,hi in silence)]
        detected = data.get("language")
        return sorted(words), detected if isinstance(detected, str) else language
    except (ValueError, OverflowError, TypeError, KeyError, AttributeError):
        relay.defer()
        return None
