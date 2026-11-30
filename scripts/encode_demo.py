"""Encode actual HyperFrames snapshot frames using an accessible FFmpeg.

Used when the CLI render preflight cannot access FFprobe. Does not replace
or imitate FFprobe, alter the installed CLI, or render HTML with another engine.
Requires the exact frame plan and official snapshot export from that plan.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from video_artifacts import source_manifest

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((ROOT / ".cache/video-frame-plan.json").read_text())
    source = json.loads((ROOT / ".cache/video-source-manifest.json").read_text())
    if source["composition_sha256"] != source_manifest(ROOT)["composition_sha256"]:
        raise ValueError("Composition changed after snapshot planning")
    images = {}
    for path in (ROOT / source["frames_dir"]).glob("at-*s.png"):
        images[round(float(path.stem[3:-1]) * 1000)] = path
    sequence = []
    for index, item in enumerate(plan):
        image = images.get(round(item["time"] * 1000))
        if image is None:
            raise ValueError(f"Missing official snapshot at {item['time']}")
        end = plan[index + 1]["frame"] if index + 1 < len(plan) else 5400
        sequence.append(dict(frame=item["frame"], end_frame=end, image=image,
                             sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
    concat = ROOT / ".cache/video-concat.txt"
    def quote(path):
        return str(path.resolve()).replace('\\', '/').replace("'", "'\\''")
    lines = ["ffconcat version 1.0"]
    for item in sequence:
        lines.extend([f"file '{quote(item['image'])}'", "option framerate 30", f"duration {(item['end_frame']-item['frame'])/30:.9f}"])
    lines.extend([f"file '{quote(sequence[-1]['image'])}'", "option framerate 30"])
    concat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    output = ROOT / "submission/demo.mp4"
    subprocess.run([str(args.ffmpeg), "-hide_banner", "-loglevel", "warning", "-y", "-threads", "1", "-safe", "0", "-f", "concat", "-i", str(concat),
                    "-an", "-vf", "fps=30,tpad=stop_mode=clone:stop_duration=1", "-filter_threads", "1", "-r", "30", "-fps_mode", "cfr", "-frames:v", "5400", "-t", "180", "-c:v", "libx264",
                    "-preset", "fast", "-crf", "12", "-x264-params", "no-deblock=1:no-fast-pskip=1:psy=0:aq-mode=0",
                    "-threads", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)], check=True)
    (ROOT / "outputs/video_encoding.json").write_text(json.dumps(dict(
        method="Official HyperFrames snapshot export, static holds, native FFmpeg encoding fallback",
        composition_sha256=source["composition_sha256"], source_files=source["files"],
        scope="Only the authored piecewise-still timeline; all fade frames explicitly captured",
        nominal_fps=30, nominal_frames=5400, nominal_duration_seconds=180, audio="silent",
        encoder="libx264", preset="fast", crf=12, encoder_threads=2, decoder_threads=1, filter_threads=1,
        x264_params="no-deblock=1:no-fast-pskip=1:psy=0:aq-mode=0",
        snapshots=[{**item, "image": item["image"].relative_to(ROOT).as_posix()} for item in sequence],
        output_sha256=hashlib.sha256(output.read_bytes()).hexdigest()), indent=2), encoding="utf-8")
    print(f"Encoded {output.stat().st_size} bytes from {len(sequence)} actual HyperFrames frames")


if __name__ == "__main__":
    main()
