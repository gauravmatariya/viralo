"""HTTPS traffic reaches this private workspace through a Vercel Sandbox port."""
import hmac
import os
import re
import threading
import urllib.parse
from http.server import ThreadingHTTPServer

import local_engine as engine
import project_retention


class CloudHandler(engine.StudioHandler):
    native_download = True

    def hosted_origin(self):
        origin = self.headers.get("Origin")
        return origin if origin == os.environ["VIRALO_SITE_ORIGIN"] else None

    def guarded(self):
        match = re.fullmatch(r"/w/([0-9a-f]{64})(/(?:api|output)/[^#]*)", self.path)
        if not match or not hmac.compare_digest(match[1], os.environ["VIRALO_WORKSPACE_SECRET"]):
            self.send_json({"error": "Workspace unavailable."}, 403)
            return False
        if self.headers.get("Origin") and not self.hosted_origin():
            self.send_json({"error": "Open this project from your studio."}, 403)
            return False
        self.path = match[2]
        job = re.match(r"/(?:output|api/(?:projects|uploads))/([a-f0-9]{32})(?:[/?]|$)", self.path)
        if job:
            try:
                state = engine.read_state(self.library / job[1])
                if project_retention.expired(state):
                    self.send_json({"error": "This project's one-hour download window has ended."}, 410)
                    return False
            except FileNotFoundError:
                self.send_json({"error": "Project unavailable or expired."}, 404)
                return False
        return True

    def end_headers(self):
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "private, no-store")
        if getattr(self, "attachment", None):
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" +
                             urllib.parse.quote(self.attachment, safe=""))
        super().end_headers()

    def deliver(self, path):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        suggested = query.get("download", [""])[0]
        if suggested and path.suffix in {".mp4", ".srt"} and path.is_file():
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", suggested).strip(" .")[:100]
            self.attachment = (name or path.stem) + path.suffix
        return super().deliver(path)

    def log_message(self, *_):
        # Asset paths contain a private browser credential.
        pass


if __name__ == "__main__":
    engine.DATA.mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get("VIRALO_PORT", "8766"))
    with ThreadingHTTPServer(("0.0.0.0", port), CloudHandler) as server:
        project_retention.sweep(engine.DATA)
        threading.Thread(target=project_retention.housekeeping, args=(engine.DATA,), daemon=True).start()
        for file in (engine.DATA.glob("*/project.json") if port == 8766 else ()):
            state = engine.read_state(file.parent)
            if state["status"] == "uploading":
                engine.update(file.parent, status="paused", stage="Paused")
            elif state["status"] == "processing":
                if state["stage"] in {"Importing video", "Queued"} and state["source"].startswith(("http://", "https://")):
                    engine.update(file.parent, status="paused", stage="Paused")
                else:
                    engine.update(file.parent, status="failed", stage="Interrupted",
                                  error="The cloud session ended during processing. Submit the video again.")
        server.serve_forever()
