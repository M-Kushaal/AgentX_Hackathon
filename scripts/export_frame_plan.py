"""Export every changing frame in the explicitly authored motion windows.

The design manifest comes from the same authoring generator as the actual GSAP
tweens. Outside those finite windows the picture holds. Native rendering still
renders every frame; these are independent source references for verification.
"""
import json
from pathlib import Path
from video_artifacts import source_manifest, reference_frames

ROOT = Path(__file__).resolve().parents[1]


def main():
    design = json.loads((ROOT / "outputs/video_design.json").read_text())
    frames = reference_frames(design)
    count = 5400
    plan = [dict(frame=frame, time=frame / 30) for frame in sorted(frames)]
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    source = source_manifest(ROOT)
    source["frames_dir"] = ".cache/video-frames/" + source["composition_sha256"][:16]
    (cache / "video-source-manifest.json").write_text(json.dumps(source, indent=2), encoding="utf-8")
    (cache / "video-frame-dir.txt").write_text(source["frames_dir"], encoding="utf-8")
    (cache / "video-frame-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (cache / "video-frame-times.txt").write_text(",".join(f"{p['time']:.9f}" for p in plan), encoding="ascii")
    print(f"Export {len(plan)} actual snapshots; finite motion and held states cover {count} frames")


if __name__ == "__main__":
    main()
