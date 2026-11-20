"""Start the personal studio and open its local address."""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8766"

def ready():
    try:
        with urllib.request.urlopen(URL + "/api/capabilities", timeout=1) as response:
            info = json.load(response)
        return info.get("provider", "").lower() == "local"
    except (OSError, ValueError):
        return False

if __name__ == "__main__":
    if ready():
        webbrowser.open(URL)
    else:
        process = subprocess.Popen([sys.executable, str(ROOT / "local_engine.py"), "--port", "8766"], cwd=ROOT)
        try:
            while process.poll() is None:
                if ready():
                    webbrowser.open(URL)
                    break
                time.sleep(0.35)
            raise SystemExit(process.wait())
        except KeyboardInterrupt:
            process.terminate()
            process.wait()


