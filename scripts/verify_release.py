"""Verify portable release provenance without network access or the author's cache."""
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
import sys
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.evidence import require_sources
from scripts.video_artifacts import source_manifest, reference_frames
from scripts.release_artifacts import release_files, UPLOAD_SOURCES, UPLOAD_README


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_video(root, video, encoding):
    """Reject green status flags without complete, source-bound movie evidence."""
    manifest = source_manifest(root)
    movie_hash = digest(root / "submission/demo.mp4")
    if (video.get("status") != "passed" or video.get("sha256") != movie_hash
            or encoding.get("output_sha256") != movie_hash):
        raise ValueError("Video output hash or verification status differs")
    if (video.get("composition_sha256") != manifest["composition_sha256"]
            or encoding.get("composition_sha256") != manifest["composition_sha256"]
            or encoding.get("source_files") != manifest["files"]):
        raise ValueError("Video source changed or is incompletely bound")
    expected_metadata = dict(width=1920,height=1080,fps=30,frames=5400,duration_seconds=180,
                             full_file_decode_frames=5400,audio_streams=0)
    if any(video.get(key) != value for key,value in expected_metadata.items()) or video.get("codec") not in ("h264","avc1"):
        raise ValueError("Video metadata or full-file decode evidence is incomplete")
    if any(encoding.get(key) != value for key,value in dict(nominal_fps=30,nominal_frames=5400,
               nominal_duration_seconds=180).items()):
        raise ValueError("Video encoding timeline is incomplete")
    design = json.loads((root / "outputs/video_design.json").read_text(encoding="utf-8"))
    frames = reference_frames(design)
    snapshots = encoding.get("snapshots", [])
    if (not isinstance(snapshots,list) or not all(isinstance(p,dict) and type(p.get("frame")) is int for p in snapshots)
            or [p.get("frame") for p in snapshots] != frames):
        raise ValueError("Video references omit, duplicate or reorder required source states")
    for index,snapshot in enumerate(snapshots):
        end = frames[index+1] if index+1 < len(frames) else 5400
        name = snapshot.get("image", "")
        if (type(snapshot.get("end_frame")) is not int or snapshot.get("end_frame") != end or not isinstance(name,str)
                or not name.startswith("outputs/") or "\\" in name or ":" in name
                or ".." in Path(name).parts):
            raise ValueError("Video reference intervals or portable paths are invalid")
        if digest(root / name) != snapshot.get("sha256"):
            raise ValueError("Missing or changed portable video reference")
    checked = sorted(set(frames) | {0,449,5399})
    comparisons = video.get("pixel_checks", [])
    if (not isinstance(comparisons,list) or not all(isinstance(p,dict) and type(p.get("frame")) is int for p in comparisons)
            or [p.get("frame") for p in comparisons] != checked):
        raise ValueError("Video pixel comparisons omit, duplicate or reorder required states")
    limits = dict(max_tile_mismatch_fraction=.05,mean_rgb_error=4,max_tile_rgb_error=6)
    declared = video.get("comparison_thresholds", {})
    if any(declared.get(key) != value for key,value in {**limits,"luma_pixel_delta":25,
                "minimum_tile_edge_pixels":200}.items()):
        raise ValueError("Video comparison thresholds differ from the reviewed contract")
    cursor = 0
    for result in comparisons:
        while cursor+1 < len(frames) and frames[cursor+1] <= result["frame"]:
            cursor += 1
        if result.get("passed") is not True or result.get("source_frame") != frames[cursor]:
            raise ValueError("Video comparison is failed or bound to the wrong source state")
        for key,limit in limits.items():
            value = result.get(key)
            if type(value) not in (int,float) or not math.isfinite(value) or not 0 <= value <= limit:
                raise ValueError("Video comparison metrics are missing, nonfinite or outside limits")
    return manifest["composition_sha256"],len(snapshots)


def verify(root):
    root = Path(root)
    provenance = json.loads((root / "vendor/official/PROVENANCE.json").read_text())
    for name, expected in provenance["files"].items():
        if digest(root / "vendor/official" / name) != expected:
            raise ValueError(f"Official kit changed: {name}")
    seller = digest(root / "agentx/official.py")
    for name in ("official_summary.json", "official_fresh_seeds.json"):
        report = json.loads((root / "outputs" / name).read_text())
        require_sources(root, "benchmark", report.get("source_sha256"))
        if report["seller_sha256"] != seller:
            raise ValueError(f"Stale seller benchmark: {name}")
        if report.get("default_profile") == "adaptive":
            default_source=report.get('default_seller_source','agentx/adaptive.py')
            if default_source not in ('agentx/adaptive.py','agentx/learned.py','agentx/refined.py','agentx/progressive.py','agentx/settlement.py','agentx/practical.py') or report.get("default_seller_sha256") != digest(root / default_source):
                raise ValueError(f"Stale adaptive seller benchmark: {name}")
    cli = json.loads((root / "outputs/official_cli_provenance.json").read_text())
    require_sources(root, "benchmark", cli.get("source_sha256"))
    profiles = ("official_baseline", "official_results", "official_forecast")
    if cli.get("default_profile") == "adaptive":
        profiles += ("official_strict",)
    if 'competitive' in cli.get('profiles',[]):
        profiles += ('official_competitive',)
    expected_outputs = {f"outputs/{name}.{ext}" for name in profiles
                        for ext in ("txt", "jsonl")}
    if set(cli.get("output_sha256", {})) != expected_outputs:
        raise ValueError("Incomplete official CLI output evidence")
    for name, expected in cli["output_sha256"].items():
        if digest(root / name) != expected:
            raise ValueError(f"Changed official CLI output: {name}")
    if cli.get("default_profile") == "adaptive":
        design = json.loads((root / "outputs/video_design.json").read_text(encoding="utf-8"))
        if design.get("seller_profile") != "adaptive_terminal":
            raise ValueError("Release media refresh required: existing demo describes the previous seller")
    video = json.loads((root / "outputs/video_verification.json").read_text())
    encoding = json.loads((root / "outputs/video_encoding.json").read_text())
    composition,reference_count = verify_video(root,video,encoding)
    suites = ET.parse(root / "outputs/test_results.xml").getroot().findall("testsuite")
    tests = sum(int(s.attrib["tests"]) for s in suites)
    if tests < 65 or any(int(s.attrib.get(k, 0)) for s in suites for k in ("failures", "errors", "skipped")):
        raise ValueError("Test evidence is incomplete")
    test_proof = json.loads((root / "outputs/test_provenance.json").read_text())
    require_sources(root, "tests", test_proof.get("source_sha256"))
    if (test_proof.get("status") != "passed" or test_proof.get("tests") != tests
            or test_proof.get("junit_sha256") != digest(root / "outputs/test_results.xml")):
        raise ValueError("Test evidence is unbound or changed")
    words = len((root / "submission/abstract.txt").read_text().split())
    if words > 500:
        raise ValueError("Abstract exceeds 500 words")
    return dict(status="passed", official_files=len(provenance["files"]), tests=tests,
                abstract_words=words, portable_pixel_references=reference_count,
                movie_sha256=video["sha256"], composition_sha256=composition)


def verify_archive(root, path):
    """Reject incomplete, stale, extra-member and internally damaged archives."""
    root = Path(root)
    current = {p.relative_to(root).as_posix(): digest(p) for p in release_files(root)}
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("MANIFEST.json"))
        members = archive.namelist()
        if len(set(members)) != len(members) or set(members) != set(current) | {"MANIFEST.json"}:
            raise ValueError("Archive inventory differs from current release")
        if manifest.get("video_verified") is not True or manifest.get("sha256") != current:
            raise ValueError("Archive is stale or differs from current release")
        for name, expected in current.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Archive hash mismatch: {name}")
    return len(current)


def verify_upload(root, folder, archive_path):
    """Bind the outer ZIP, upload folder, source archive and live deliverables."""
    root, folder = Path(root), Path(folder)
    expected = {*UPLOAD_SOURCES, "READ_ME_FIRST.txt", "MANIFEST.json"}
    if {p.name for p in folder.iterdir()} != expected:
        raise ValueError("Upload folder inventory differs from required deliverables")
    manifest = json.loads((folder / "MANIFEST.json").read_text())
    if set(manifest) != expected - {"MANIFEST.json"}:
        raise ValueError("Upload manifest inventory differs from required deliverables")
    with zipfile.ZipFile(archive_path) as archive:
        prefix = folder.name + "/"
        members = archive.namelist()
        if len(set(members)) != len(members) or set(members) != {prefix + n for n in expected}:
            raise ValueError("Upload ZIP inventory differs from required deliverables")
        for name in expected:
            path = folder / name
            data = path.read_bytes()
            if archive.read(prefix + name) != data:
                raise ValueError(f"Upload ZIP differs from folder: {name}")
            if name != "MANIFEST.json" and manifest[name] != {"bytes": len(data), "sha256": digest(path)}:
                raise ValueError(f"Upload manifest mismatch: {name}")
            if name in UPLOAD_SOURCES and data != (root / UPLOAD_SOURCES[name]).read_bytes():
                raise ValueError(f"Upload differs from current release: {name}")
            if name == "READ_ME_FIRST.txt" and data != UPLOAD_README.encode("utf-8"):
                raise ValueError("Upload instructions differ from current release")
    verify_archive(root, folder / "source_and_evidence.zip")
    return len(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--upload-folder", type=Path)
    parser.add_argument("--upload-zip", type=Path)
    args = parser.parse_args()
    result = verify(args.root)
    if args.archive:
        result["archive_files_verified"] = verify_archive(args.root, args.archive)
    if bool(args.upload_folder) != bool(args.upload_zip):
        parser.error("--upload-folder and --upload-zip must be supplied together")
    if args.upload_folder:
        result["upload_files_verified"] = verify_upload(args.root, args.upload_folder, args.upload_zip)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
