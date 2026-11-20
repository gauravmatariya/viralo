"""Resolve YouTube releases that NASA SVS pairs with a downloadable movie."""
import http.client
from html.parser import HTMLParser
import json
import re
import time
import urllib.parse
import urllib.request


SVS = "https://svs.gsfc.nasa.gov"
STOP_WORDS = set("a an and as at by for from in is nasa of on s the to video with".split())
MAX_MOVIE_BYTES = 512 * 1024 * 1024
FORMATS = ("webm", "mp4", "m4v", "mov")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_transport = urllib.request.build_opener(_NoRedirect())


def _open(url, deadline, method="GET"):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    return _transport.open(urllib.request.Request(url, method=method,
                           headers={"User-Agent": "Viralo Studio/1.0"}), timeout=min(3, remaining))


def _json(url, deadline):
    with _open(url, deadline) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        return {}
    doc = json.loads(data)
    return doc if isinstance(doc, dict) else {}


class _VideoLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "iframe"):
            return
        raw = dict(attrs).get("href" if tag == "a" else "src") or ""
        url = urllib.parse.urlsplit(raw)
        if url.scheme not in ("http", "https"):
            return
        if url.netloc in ("www.youtube.com", "youtube.com", "www.youtube-nocookie.com"):
            if url.path == "/watch":
                video = urllib.parse.parse_qs(url.query).get("v", [""])[0]
            elif url.path.startswith(("/embed/", "/shorts/")):
                video = url.path.split("/")[-1]
            else:
                return
        elif url.netloc == "youtu.be":
            video = url.path.strip("/")
        else:
            return
        if re.fullmatch(r"[\w-]{11}", video, re.ASCII):
            self.ids.add(video)


def _tokens(title):
    return [word for word in re.findall(r"[a-z0-9]+", title.lower()) if word not in STOP_WORDS]


def _catalogue_ids(title, deadline):
    tokens = _tokens(title)
    if not tokens:
        return []
    query = urllib.parse.urlencode({"search": " ".join(tokens[:14]), "limit": 80})
    rows = _json(SVS + "/api/search/?" + query, deadline).get("results") or []
    terms = set(tokens)
    candidates = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("title"), str) or type(row.get("id")) is not int:
            continue
        other = set(_tokens(row["title"]))
        similarity = len(terms & other) / len(terms | other)
        if similarity >= .4:
            candidates.append((similarity, row["id"]))
    return [ident for _, ident in sorted(candidates, reverse=True)[:3]]


def _movie_urls(group, cap):
    movies = []
    for item in group.get("items") or []:
        instance = item.get("instance") if isinstance(item, dict) else None
        if not isinstance(instance, dict) or instance.get("media_type") != "Movie":
            continue
        url = urllib.parse.urlsplit(instance.get("url") or "")
        size = (instance.get("width"), instance.get("height"))
        if any(type(n) is not int or n <= 0 for n in size):
            continue
        ext = url.path.lower().rsplit(".", 1)[-1]
        if (url.scheme not in ("http", "https") or url.netloc != "svs.gsfc.nasa.gov"
                or not url.path.startswith("/vis/") or url.query or url.fragment or ext not in FORMATS
                or re.search(r"prores|lossless|uncompressed", url.path, re.I)):
            continue
        height = min(size)
        movies.append((height > cap, -height if height <= cap else height,
                       FORMATS.index(ext), SVS + url.path))
    return [url for _, _, _, url in sorted(movies)]


def _source_on_page(page, video_id, quality, deadline):
    for group in page.get("media_groups") or []:
        if not isinstance(group, dict) or group.get("widget") != "Video player":
            continue
        links = _VideoLinks()
        for field in ("description", "caption"):
            links.feed(group.get(field) or "")
        if links.ids != {video_id}:
            continue
        for url in _movie_urls(group, quality)[:3]:
            try:
                with _open(url, deadline, "HEAD") as response:
                    length = int(response.headers.get("Content-Length") or 0)
                    if 0 < length <= MAX_MOVIE_BYTES:
                        return url, page.get("title")
            except (OSError, ValueError, http.client.HTTPException):
                continue
    return None


def source_for(video_id, description, quality, author=None, title=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id or ""):
        return None
    deadline = time.monotonic() + 9
    # Query only NASA's own catalog and YouTube's fixed public metadata endpoint.
    ids = list(dict.fromkeys(re.findall(r"https?://svs\.gsfc\.nasa\.gov/(?:goto/)?(\d{1,8})(?=[/?#\s.,)]|$)",
                                        description or "", re.I)))[:3]
    try:
        if not ids:
            if not author:
                params = urllib.parse.urlencode({"format": "json", "url": "https://www.youtube.com/watch?v=" + video_id})
                meta = _json("https://www.youtube.com/oembed?" + params, deadline)
                author, title = meta.get("author_name"), meta.get("title")
            if not author or not re.match(r"^NASA\b", author, re.I) or not title:
                return None
            ids = _catalogue_ids(title, deadline)
        cap = int(quality)
        for ident in ids:
            try:
                page = _json(SVS + "/api/" + str(ident) + "/", deadline)
                match = _source_on_page(page, video_id, cap, deadline)
                if match:
                    return match
            except (OSError, ValueError, http.client.HTTPException):
                continue
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        pass
    return None
