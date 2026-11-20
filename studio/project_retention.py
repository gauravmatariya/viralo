"""Project retention — cleans up expired local projects."""
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time


ROOT = Path(__file__).resolve().parent
UTC = datetime.timezone.utc
JOB_ID = re.compile(r"[0-9a-f]{32}")


def expired(state, now=None):
    dl = state.get("expiresAt")
    if dl is None:
        return False
    return (now or datetime.datetime.now(UTC)) >= datetime.datetime.fromisoformat(dl)


def deadline(state):
    created = datetime.datetime.fromisoformat(state["createdAt"])
    return (created + datetime.timedelta(hours=1)).isoformat()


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
