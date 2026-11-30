"""Assemble a verified local upload folder; does not upload or submit it."""
import hashlib
import json
import shutil
import zipfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.package_local import main as package
from scripts.release_artifacts import UPLOAD_SOURCES, UPLOAD_README
from scripts.verify_release import verify_upload


def main():
    package()
    destination = ROOT / "dist/AgentX-Round1-ready"
    destination.mkdir(parents=True, exist_ok=True)
    expected = {*UPLOAD_SOURCES, "READ_ME_FIRST.txt", "MANIFEST.json"}
    if any(p.name not in expected or not p.is_file() for p in destination.iterdir()):
        raise ValueError("Unexpected upload-folder contents; choose a clean destination")
    for name, source in UPLOAD_SOURCES.items():
        shutil.copyfile(ROOT / source, destination / name)
    (destination / "READ_ME_FIRST.txt").write_bytes(UPLOAD_README.encode("utf-8"))
    files = sorted(p for p in destination.iterdir() if p.is_file() and p.name != "MANIFEST.json")
    manifest = {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in files}
    (destination / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    archive = ROOT / "dist/AgentX-Round1-ready.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for path in sorted(destination.iterdir()):
            if path.is_file():
                output.write(path, f"AgentX-Round1-ready/{path.name}")
    verify_upload(ROOT, destination, archive)
    print(f"Upload folder: {destination}\nArchive: {archive}")


if __name__ == "__main__":
    main()
