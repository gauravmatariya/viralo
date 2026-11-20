"""Prepare a private Windows runtime for the downloadable studio."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / ".runtime"
NODE_VERSION = "24.19.0"
NODE_HASH = "57f71ab3652e797d84acddc79c81cc9ff1c6ddb2a1974cdb83f00fee9bff4c73"


def prepare():
    os.chdir(ROOT)
    RUNTIME.mkdir(exist_ok=True)
    node = RUNTIME / "node.exe"
    if not node.exists():
        print("Downloading the verified JavaScript runtime for video imports...", flush=True)
        archive = RUNTIME / "node.zip"
        name = f"node-v{NODE_VERSION}-win-x64"
        urllib.request.urlretrieve(f"https://nodejs.org/dist/v{NODE_VERSION}/{name}.zip", archive)
        with archive.open("rb") as content:
            if hashlib.file_digest(content, "sha256").hexdigest() != NODE_HASH:
                raise RuntimeError("Node download verification failed. Run setup again.")
        temp = node.with_suffix(".tmp")
        with zipfile.ZipFile(archive) as package, package.open(name + "/node.exe") as src, temp.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        temp.replace(node)
        archive.unlink()
    os.environ["PATH"] = str(RUNTIME) + os.pathsep + os.environ.get("PATH", "")
    requirements = ROOT / "requirements.txt"
    marker = RUNTIME / "installed.txt"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not marker.exists() or marker.read_text() != digest:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(requirements)], check=True)
        marker.write_text(digest)
    model = ROOT / "models" / "whisper-tiny"
    files = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]
    if not all((model / file).is_file() for file in files):
        from huggingface_hub import snapshot_download
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        print("Downloading the multilingual caption model...", flush=True)
        snapshot_download("Systran/faster-whisper-tiny", revision="d90ca5fe260221311c53c58e660288d3deb8d356",
                          local_dir=model, allow_patterns=files)


if __name__ == "__main__":
    prepare()
    if "--setup-only" not in sys.argv:
        subprocess.run([sys.executable, str(ROOT / "launch.py")], check=True)
