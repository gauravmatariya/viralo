"""One-hour retention for cloud imports, including workspaces that are asleep."""
import datetime
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parent
UTC = datetime.timezone.utc
JOB_ID = re.compile(r"[0-9a-f]{32}")


def expired(state, now=None):
    deadline = state.get("expiresAt")
    if deadline is None:
        return False
    return (now or datetime.datetime.now(UTC)) >= datetime.datetime.fromisoformat(deadline)


def register(state):
    created = datetime.datetime.fromisoformat(state["createdAt"])
    state["expiresAt"] = (created + datetime.timedelta(hours=1)).isoformat()
    try:
        config = json.loads((ROOT / ".retention-session.json").read_text("utf-8"))
        if config["endpoint"] != os.environ["VIRALO_SITE_ORIGIN"] + "/api/schedule-expiry":
            raise ValueError("Invalid project scheduler")
        body = json.dumps({"project": state["id"], "expiresAt": state["expiresAt"]}).encode()
        request = urllib.request.Request(config["endpoint"], body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + config["token"]})
        # A redirect must never forward the workspace's private credential.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *_args):
                return None
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=8) as response:
            if response.status not in (200, 202):
                raise ValueError("Expiry scheduler unavailable")
    except (KeyError, ValueError, OSError, http.client.HTTPException) as ex:
        raise ValueError("Cloud cleanup could not be scheduled. Please retry the import shortly.") from ex


def purge(library, ident, now=None):
    """Remove only the requested, expired project. Retry interrupted cleanup."""
    if not JOB_ID.fullmatch(ident):
        raise ValueError("Invalid project identifier")
    root = library.resolve()
    folder, trash = root / ident, root / (".expiring-" + ident)
    if folder.is_symlink() or trash.is_symlink():
        raise ValueError("Invalid project directory")
    try:
        state = json.loads((folder / "project.json").read_text("utf-8"))
    except FileNotFoundError:
        state = None
    if state:
        if state.get("id") != ident or not expired(state, now):
            return False
        try:
            folder.rename(trash)
        except FileNotFoundError:
            pass
    if trash.exists():
        try:
            shutil.rmtree(trash)
        except FileNotFoundError:
            # Another sweeper may have removed this project concurrently.
            if trash.exists():
                raise
    return True


def sweep(library):
    for folder in library.iterdir():
        ident = folder.name.removeprefix(".expiring-")
        if JOB_ID.fullmatch(ident):
            try:
                purge(library, ident)
            except (ValueError, OSError):
                continue


def housekeeping(library):
    while True:
        sweep(library)
        time.sleep(10)


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--purge":
    sys.exit(0 if purge(Path(os.getenv("VIRALO_DATA_DIR", ROOT / ".viralo")), sys.argv[2]) else 1)
