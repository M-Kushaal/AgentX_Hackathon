"""Create a one-page architecture PDF and an explicitly local evidence archive."""
import hashlib
import json
import zipfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.release_artifacts import release_files
from scripts.verify_release import verify, verify_archive


def architecture_pdf():
    from scripts.design_architecture import build_pdf
    build_pdf(ROOT)


def main():
    # Validate before writing any release artifacts; stale evidence fails closed.
    verify(ROOT)
    architecture_pdf()
    output = ROOT / 'dist'
    output.mkdir(exist_ok=True)
    files = release_files(ROOT)
    manifest = {str(p.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with zipfile.ZipFile(output / 'ledger-local-evidence.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT))
        archive.writestr('MANIFEST.json', json.dumps(dict(status='Official public-kit evidence; hidden evaluation unmeasured', video_verified=True, sha256=manifest), indent=2))
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    verify_archive(ROOT, output / 'ledger-local-evidence.zip')
    print(f'Packaged {len(files)} files. Archive is not a complete official submission.')


if __name__ == '__main__':
    main()
