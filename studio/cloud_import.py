"""Download a public HTTPS video directly into the workspace."""
import contextlib
import http.client
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path


def _labelled_sources(description):
    # Only the creator's explicit original-video download label qualifies.
    # Descriptions often also advertise sponsors, music and editing software.
    pattern = (r"^[ \t]*(?:download (?:this|the|my|original|full) video|"
               r"(?:original|full) video download(?: link)?|original video file)"
               r"[ \t]*(?:[:=–—-][ \t]*)?(?:\r?\n[ \t]*)?"
               r"(https://[^\s<>]+)[ \t]*$")
    return [match[1] for match in re.finditer(pattern, description, re.I | re.M)]


def publisher_video_link(description, extensions):
    urls = {candidate for raw in _labelled_sources(description) if (candidate := file_link(raw, extensions))}
    return urls.pop() if len(urls) == 1 else None


class _StructuredVideo(HTMLParser):
    def __init__(self, video_id, extensions):
        super().__init__()
        self.video_id = video_id
        self.extensions = extensions
        self.script = None
        self.files = set()

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type", "").lower() == "application/ld+json":
            self.script = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        if tag != "script" or self.script is None:
            return
        raw = "".join(self.script)
        self.script = None
        try:
            nodes = [json.loads(raw)]
        except (ValueError, RecursionError):
            return
        while nodes:
            item = nodes.pop()
            if isinstance(item, list):
                nodes.extend(item)
            elif isinstance(item, dict):
                nodes.extend(val for val in item.values() if isinstance(val, (list, dict)))
                kinds = item.get("@type", [])
                if "VideoObject" not in (kinds if isinstance(kinds, list) else [kinds]):
                    continue
                embed = item.get("embedUrl")
                source = item.get("contentUrl")
                if (isinstance(embed, str) and isinstance(source, str)
                        and re.fullmatch(r"https://(?:www\.)?youtube(?:-nocookie)?\.com/embed/" + re.escape(self.video_id) + r"/?(?:\?[^#]*)?", embed)):
                    candidate = file_link(source, self.extensions)
                    if candidate:
                        self.files.add(candidate)


def _publisher_page(video_id, description, extensions):
    pages = set(_labelled_sources(description))
    if len(pages) != 1:
        return None
    parts = urllib.parse.urlsplit(pages.pop())
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
        return None
    with contextlib.closing(PublicConnection(parts.hostname, timeout=3)) as conn:
        resource = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
        conn.request("GET", resource, headers={"User-Agent": "Viralo Studio/1.0", "Accept-Encoding": "identity"})
        response = conn.getresponse()
        if response.status == 200 and response.getheader("Content-Type", "").lower().startswith("text/html"):
            parser = _StructuredVideo(video_id, extensions)
            parser.feed(response.read(512 * 1024).decode("utf-8", "replace"))
            if len(parser.files) == 1:
                return parser.files.pop()
    return None


def publisher_source(watch_url, extensions, quality="720"):
    match = re.fullmatch(r"https://www\.youtube\.com/watch\?v=([\w-]{11})", watch_url)
    if not match:
        return None
    details = {}
    try:
        with urllib.request.urlopen(watch_url, timeout=4) as response:
            page = response.read(4 * 1024 * 1024).decode("utf-8", "replace")
        marker = re.search(r"\bytInitialPlayerResponse\s*=\s*", page)
        if marker:
            player, _ = json.JSONDecoder().raw_decode(page, marker.end())
            details = player.get("videoDetails") or {}
            if details.get("videoId") == match[1]:
                url = publisher_video_link(details.get("shortDescription", ""), extensions)
                if not url:
                    url = _publisher_page(match[1], details.get("shortDescription", ""), extensions)
                if url:
                    return url, details.get("title")
            else:
                details = {}
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        pass
    from publisher_nasa import source_for
    return source_for(match[1], details.get("shortDescription", ""), quality, details.get("author"), details.get("title"))


def file_link(value, extensions):
    url = urllib.parse.urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.port not in (None, 443):
        return None
    query = urllib.parse.parse_qs(url.query)
    if url.hostname == "drive.google.com":
        match = re.fullmatch(r"/file/d/([\w-]+)(?:/(?:view|preview))?/?", url.path)
        ident = match[1] if match else query.get("id", [""])[0] if url.path in ("/open", "/uc") else ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", ident):
            return None
        params = {"id": ident, "export": "download"}
        if query.get("resourcekey"):
            params["resourcekey"] = query["resourcekey"][0]
        return "https://drive.usercontent.google.com/download?" + urllib.parse.urlencode(params)
    if url.hostname in ("dropbox.com", "www.dropbox.com") and url.path.startswith(("/s/", "/scl/fi/")):
        query["dl"] = ["1"]
        return urllib.parse.urlunsplit(("https", "www.dropbox.com", url.path, urllib.parse.urlencode(query, doseq=True), ""))
    return url.geturl() if Path(url.path).suffix.lower() in extensions else None


class PublicConnection(http.client.HTTPSConnection):
    def connect(self):
        for family, _, _, _, address in socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM):
            ip = ipaddress.ip_address(address[0])
            if not ip.is_global or ip.is_multicast or (ip.version == 6 and
                    (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip in ipaddress.ip_network("64:ff9b::/96"))):
                continue
            raw = socket.socket(family, socket.SOCK_STREAM)
            raw.settimeout(self.timeout)
            try:
                raw.connect(address)
                self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
                return
            except OSError:
                raw.close()
        raise ValueError("The file link must point to a reachable public HTTPS video host.")


def download(url, folder, limit, report):
    original = urllib.parse.urlsplit(url)
    extension = Path(original.path).suffix.lower() or ".mp4"
    dest = folder / ("source" + extension)
    for _ in range(6):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
            raise ValueError("Use a public HTTPS video file link.")
        with contextlib.closing(PublicConnection(parts.hostname, timeout=25, context=ssl.create_default_context())) as conn:
            resource = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
            conn.request("GET", resource, headers={"User-Agent": "Viralo Studio/1.0", "Accept-Encoding": "identity"})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urllib.parse.urljoin(url, response.getheader("Location"))
                continue
            if response.status != 200 or response.getheader("Content-Type", "").lower().startswith(("text/", "application/json")):
                raise ValueError("The file host returned a sign-in page or declined the download. Use a link that allows file downloads, or choose the video from your device.")
            total = int(response.getheader("Content-Length") or 0)
            if total > limit:
                raise ValueError("The video exceeds the upload size limit.")
            received, last = 0, 0
            with dest.open("wb") as file:
                while block := response.read(256 * 1024):
                    received += len(block)
                    if received > limit:
                        raise ValueError("The video exceeds the upload size limit.")
                    file.write(block)
                    now = time.monotonic()
                    if now - last >= 1:
                        report(label="Downloading video file", received=received, total=total or None)
                        last = now
            if not received or (total and total != received):
                raise ValueError("The video download was incomplete. Try the link again.")
            return {"file": dest.name, "title": Path(urllib.parse.unquote(original.path)).stem[:200]}
    raise ValueError("The file host redirected too many times.")
