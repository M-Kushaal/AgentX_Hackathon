"""Bind genuine HyperFrames reference pixels to a transparently labelled movie."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image
from video_artifacts import source_manifest

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-version", required=True)
    parser.add_argument("--encoding-method", choices=("native-cli", "snapshot-ffmpeg"), default="native-cli")
    args = parser.parse_args()
    source = json.loads((ROOT / ".cache/video-source-manifest.json").read_text())
    if source["composition_sha256"] != source_manifest(ROOT)["composition_sha256"]:
        raise ValueError("Composition changed after the snapshot plan")
    plan = json.loads((ROOT / ".cache/video-frame-plan.json").read_text())
    images = {round(float(p.stem[3:-1])*1000): p for p in (ROOT / source["frames_dir"]).glob("at-*s.png")}
    references = ROOT / "outputs/video_reference_frames" / source["composition_sha256"][:16]
    references.mkdir(parents=True, exist_ok=True)
    sequence = []
    for index, item in enumerate(plan):
        path = images[round(item["time"]*1000)]
        with Image.open(path) as img:
            if img.size != (1920,1080):
                raise ValueError("Invalid snapshot dimensions")
            img.verify()
        destination = references / path.name
        shutil.copyfile(path, destination)
        sequence.append(dict(frame=item["frame"], end_frame=plan[index+1]["frame"] if index+1<len(plan) else 5400,
                             image=destination.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    movie = ROOT / "submission/demo.mp4"
    method = ("Native official HyperFrames render; separate official snapshot pixel references"
              if args.encoding_method == "native-cli" else
              "Official HyperFrames snapshot export; every authored moving frame and exact static holds; FFmpeg encoding fallback (native CLI preflight unavailable)")
    record = dict(method=method,
                  renderer_version=args.renderer_version, composition_sha256=source["composition_sha256"],
                  source_files=source["files"], nominal_fps=30, nominal_frames=5400, nominal_duration_seconds=180,
                  snapshots=sequence, output_sha256=hashlib.sha256(movie.read_bytes()).hexdigest())
    (ROOT / "outputs/video_encoding.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    print(f"Registered {len(sequence)} real snapshots and the {args.encoding_method} movie")


if __name__ == "__main__":
    main()
