"""Verify the encoded deliverable against real exported HyperFrames pixels.

Video authoring verification needs OpenCV and NumPy; seller runtime does not.
FFmpeg decodes the entire file with errors fatal. OpenCV checks metadata and
motion/hold spot checks against the source snapshots, including frame5399.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from video_artifacts import source_manifest

ROOT = Path(__file__).resolve().parents[1]


def compare_pixels(expected, actual):
    """Check structure locally and colour globally, allowing YUV420 fringes.

    Chroma subsampling changes RGB at coloured glyph/page edges even when their
    luminance structure is exact. A 4x4 spatial grid prevents a large heading
    from diluting an omitted evidence row's mismatch elsewhere on the page.
    """
    if expected is None or actual is None or expected.shape != actual.shape:
        raise ValueError("Pixel dimensions differ")
    reference_luma = cv2.cvtColor(expected, cv2.COLOR_BGR2GRAY)
    actual_luma = cv2.cvtColor(actual, cv2.COLOR_BGR2GRAY)
    changed = cv2.absdiff(reference_luma,actual_luma) > 25
    # Exact fast path: if no luma pixel changed past the threshold, every
    # edge-mismatch numerator is zero. Colour guards still run on every tile.
    ink = None
    if np.any(changed):
        edges = cv2.Canny(reference_luma,65,150) | cv2.Canny(actual_luma,65,150)
        ink = cv2.dilate(edges,np.ones((3,3),np.uint8)) > 0
    colour = cv2.absdiff(expected,actual)
    mismatch = float(np.mean(changed[ink])) if ink is not None and np.any(ink) else 0.0
    worst = worst_colour = 0.0
    height,width = changed.shape
    for row in range(4):
        for column in range(4):
            ys = slice(row*height//4,(row+1)*height//4)
            xs = slice(column*width//4,(column+1)*width//4)
            if ink is not None:
                mask = ink[ys,xs]
                if np.count_nonzero(mask) >= 200:
                    worst = max(worst,float(np.mean(changed[ys,xs][mask])))
            worst_colour = max(worst_colour,float(np.mean(colour[ys,xs])))
    mean_colour = float(np.mean(colour))
    return dict(mismatched_text_fraction=mismatch,max_tile_mismatch_fraction=worst,
                mean_rgb_error=mean_colour,max_tile_rgb_error=worst_colour,
                passed=worst<=.05 and mean_colour<=4 and worst_colour<=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    args = parser.parse_args()
    movie = ROOT / "submission/demo.mp4"
    capture = cv2.VideoCapture(str(movie))
    if not capture.isOpened():
        raise ValueError("MP4 could not be opened")
    width, height, fps, count = (capture.get(k) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_COUNT))
    codec = int(capture.get(cv2.CAP_PROP_FOURCC))
    codec = "".join(chr((codec >> (8 * i)) & 255) for i in range(4))
    if (width, height, fps, count) != (1920, 1080, 30, 5400) or codec not in ("avc1", "h264"):
        raise ValueError(f"Unexpected media metadata: {(width,height,fps,count,codec)}")
    encoding = json.loads((ROOT / "outputs/video_encoding.json").read_text())
    composition_hash = source_manifest(ROOT)["composition_sha256"]
    if encoding.get("composition_sha256") != composition_hash:
        raise ValueError("Movie references do not match the current composition")
    if encoding["output_sha256"] != hashlib.sha256(movie.read_bytes()).hexdigest():
        raise ValueError("Movie changed after references were registered")
    plan = encoding["snapshots"]
    design = json.loads((ROOT / "outputs/video_design.json").read_text())
    samples = {0,449,5399} | {p["frame"] for p in plan} | {
        round((scene["start"]+scene["duration"])*30)-1 for scene in design["scenes"]}
    comparisons = []
    destination = ROOT / "outputs/video_frames"
    destination.mkdir(exist_ok=True)
    for frame in range(5400):
        ok, actual = capture.read()
        if not ok:
            raise ValueError(f"Could not decode frame{frame}")
        if frame not in samples:
            continue
        expected = next(p for p in plan if p["frame"] <= frame < p["end_frame"])
        source = cv2.imread(str(ROOT / expected["image"]))
        if hashlib.sha256((ROOT / expected["image"]).read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError("A pixel-reference image changed")
        metrics = compare_pixels(source, actual)
        if not metrics["passed"]:
            raise ValueError(f"Frame{frame} differs from its expected snapshot: {metrics}")
        comparisons.append(dict(frame=frame, source_frame=expected["frame"], **metrics))
        if frame in (0, 449, 5399):
            cv2.imwrite(str(destination / f"frame-{frame}.png"), actual)
    capture.release()
    metadata = subprocess.run([str(args.ffmpeg), "-hide_banner", "-i", str(movie)], capture_output=True, text=True)
    if "Video: h264" not in metadata.stderr or "Audio:" in metadata.stderr:
        raise ValueError("FFmpeg did not confirm H.264 video without audio streams")
    decoded = subprocess.run([str(args.ffmpeg), "-hide_banner", "-v", "error", "-xerror", "-i", str(movie),
                              "-map", "0:v:0", "-progress", "pipe:1", "-f", "null", "-"], capture_output=True, text=True, check=True)
    decoded_frames = [int(line.split("=", 1)[1]) for line in decoded.stdout.splitlines() if line.startswith("frame=")]
    if not decoded_frames or decoded_frames[-1] != 5400 or decoded.stderr.strip():
        raise ValueError("Full-file decode did not verify5400 frames without errors")
    report = dict(status="passed", width=int(width), height=int(height), fps=fps, frames=int(count),
                  duration_seconds=count/fps, codec=codec, audio="silent by design; no music source available",
                  audio_streams=0,
                  full_file_decode_frames=decoded_frames[-1], pixel_checks=comparisons,
                  composition_sha256=composition_hash, render_method=encoding["method"],
                  evidence_mask="4x4 spatial luminance-edge union plus global/local RGB drift; full frame",
                  comparison_thresholds=dict(luma_pixel_delta=25,max_tile_mismatch_fraction=.05,
                                             minimum_tile_edge_pixels=200,mean_rgb_error=4,max_tile_rgb_error=6),
                  sha256=hashlib.sha256(movie.read_bytes()).hexdigest())
    (ROOT / "outputs/video_verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "pixel_checks"}, indent=2))


if __name__ == "__main__":
    main()
