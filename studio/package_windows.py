"""Build the public Windows download using distributable files only."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
public = root / "public"
download = public / "downloads" / "viralo-windows.zip"
download.parent.mkdir(exist_ok=True)
with ZipFile(download.with_suffix(".tmp"), "w", ZIP_DEFLATED) as bundle:
    for name in ["local_engine.py", "cloud_import.py", "publisher_nasa.py", "project_retention.py",
                 "reel_editor.py", "portrait_edit.py", "facecam.py", "pacing.py", "groq_client.py", "long_video.py",
                 "soundtracks.py", "free_catalogue.py", "launch.py", "requirements.txt",
                 "windows_setup.py", "windows_bootstrap.ps1", ".vercel-origin"]:
        bundle.write(root / name, name)
    launcher = (root / "windows-start.cmd").read_text().replace("\n", "\r\n")
    bundle.writestr("Start Viralo.cmd", launcher)
    for path in sorted((root / "engine-assets" / "music").iterdir()):
        bundle.write(path, path.relative_to(root))
    for path in sorted((root / "fonts").iterdir()):
        if path.is_file():
            bundle.write(path, path.relative_to(root))
    for path in sorted([*public.glob("*"), *(public / "media").glob("*")]):
        if path.is_file() and path.name != "windows.html":
            bundle.write(path, path.relative_to(root))
download.with_suffix(".tmp").replace(download)
