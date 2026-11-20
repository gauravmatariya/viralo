"""Restore the pinned editor runtime to workspaces created before it was bundled."""
import fcntl
import hashlib
import importlib
from pathlib import Path
import tarfile
import urllib.request

ROOT = Path(__file__).parent
model = ROOT / "models/editor.gguf"
revision = "91cad51170dc346986eccefdc2dd33a9da36ead9"
url = f"https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/{revision}/qwen2.5-1.5b-instruct-q4_k_m.gguf"
checksum = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
with (ROOT / ".editor-setup.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not (ROOT / ".editor-v1-ready").exists():
        with tarfile.open(ROOT / "editor-runtime.tgz") as archive:
            archive.extractall(ROOT, filter="data")
        model.parent.mkdir(exist_ok=True)
        if not model.exists():
            partial = model.with_suffix(".partial")
            digest = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=45) as source, partial.open("wb") as out:
                while block := source.read(1024*1024):
                    out.write(block)
                    digest.update(block)
            if digest.hexdigest() != checksum:
                raise ValueError("Incomplete editor model")
            partial.replace(model)
        license_path = model.with_suffix(".LICENSE")
        if not license_path.exists():
            with urllib.request.urlopen(url.rsplit("/",1)[0]+"/LICENSE", timeout=15) as response:
                license_path.write_bytes(response.read(65536))
        importlib.invalidate_caches()
        import pysqlite3
        (ROOT / ".editor-v1-ready").touch()
