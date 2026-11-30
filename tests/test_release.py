"""Exercise the actual release gate with small, independently assembled artifacts."""
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from agentx.evidence import digest, source_hashes
from scripts import package_local, prepare_submission
from scripts.release_artifacts import UPLOAD_SOURCES
from scripts.verify_release import verify, verify_archive, verify_upload
from scripts.video_artifacts import source_manifest


@pytest.fixture
def release(tmp_path, monkeypatch):
    def put(name, data):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
    def record(name, obj):
        put(name, json.dumps(obj))
    for name in ("README.md", "pyproject.toml", ".gitignore", ".gitattributes", "official_seller.py",
                 "official_buyers.py", "agentx/__init__.py", "agentx/official.py", "agentx/seller.py",
                 "agentx/evidence.py", "agentx/official_benchmark.py", "scripts/run_official_cli.py",
                 "scripts/run_tests.py", "tests/test_example.py", "data/sample_store.csv",
                 "data/sample_policy.json", "video/index.html"):
        put(name, "fixture\n")
    put("vendor/official/kit.py", "unchanged kit")
    record("vendor/official/PROVENANCE.json", {"files": {"kit.py": digest(tmp_path / "vendor/official/kit.py")}})
    put("submission/abstract.txt", "A bounded abstract.")
    put("submission/architecture.txt", "Architecture")
    put("submission/architecture.pdf", "fixture PDF")
    put("submission/agent_card.txt", "Card")
    put("submission/repository_link.txt", "Repository")
    put("submission/demo.mp4", b"fixture movie")
    put("outputs/reference.png", b"fixture pixels")
    for source in UPLOAD_SOURCES.values():
        if source.startswith("outputs/"):
            put(source, "fixture output")
    sources = source_hashes(tmp_path, "benchmark")
    for name in ("official_summary.json", "official_fresh_seeds.json"):
        record("outputs/" + name, dict(source_sha256=sources, seller_sha256=digest(tmp_path / "agentx/official.py")))
    cli_outputs = {f"outputs/{name}.{ext}": digest(tmp_path / f"outputs/{name}.{ext}")
                   for name in ("official_baseline", "official_results", "official_forecast")
                   for ext in ("txt", "jsonl") if (tmp_path / f"outputs/{name}.{ext}").exists()}
    # Baseline JSONL is in the source archive although not copied individually to upload.
    put("outputs/official_baseline.jsonl", "fixture baseline")
    cli_outputs["outputs/official_baseline.jsonl"] = digest(tmp_path / "outputs/official_baseline.jsonl")
    record("outputs/official_cli_provenance.json", dict(source_sha256=sources, output_sha256=cli_outputs))
    # A deliberately simple held composition: independent expected states are
    # first frame0, fixed spot-check449, and final frame5399.
    record("outputs/video_design.json",dict(fps=30,duration=180,scenes=[
           dict(id="held",start=0,duration=180,host_duration=180,motion=[])]))
    source = source_manifest(tmp_path)
    composition = source["composition_sha256"]
    record("outputs/video_verification.json", dict(status="passed", sha256=digest(tmp_path / "submission/demo.mp4"),
           composition_sha256=composition,width=1920,height=1080,fps=30,frames=5400,
           duration_seconds=180,codec="h264",full_file_decode_frames=5400,audio_streams=0,
           comparison_thresholds=dict(luma_pixel_delta=25,max_tile_mismatch_fraction=.05,
                 minimum_tile_edge_pixels=200,mean_rgb_error=4,max_tile_rgb_error=6),
           pixel_checks=[dict(frame=frame,source_frame=0 if frame<5399 else 5399,passed=True,
                 max_tile_mismatch_fraction=0,mean_rgb_error=0,max_tile_rgb_error=0) for frame in (0,449,5399)]))
    record("outputs/video_encoding.json", dict(composition_sha256=composition,source_files=source["files"],
           output_sha256=digest(tmp_path / "submission/demo.mp4"),nominal_fps=30,nominal_frames=5400,
           nominal_duration_seconds=180,snapshots=[dict(frame=frame,end_frame=end,
           image="outputs/reference.png",sha256=digest(tmp_path / "outputs/reference.png"))
           for frame,end in ((0,5399),(5399,5400))]))
    put("outputs/test_results.xml", '<testsuites><testsuite tests="65" failures="0" errors="0" skipped="0"/></testsuites>')
    record("outputs/test_provenance.json", dict(status="passed", tests=65,
           source_sha256=source_hashes(tmp_path, "tests"), junit_sha256=digest(tmp_path / "outputs/test_results.xml")))
    monkeypatch.setattr(package_local, "ROOT", tmp_path)
    monkeypatch.setattr(prepare_submission, "ROOT", tmp_path)
    return tmp_path


def test_complete_release_and_portable_extraction(release, tmp_path):
    prepare_submission.main()
    archive = release / "dist/ledger-local-evidence.zip"
    assert verify_archive(release, archive) > 20
    assert verify_upload(release, release / "dist/AgentX-Round1-ready",
                         release / "dist/AgentX-Round1-ready.zip") == 18
    extracted = tmp_path / "portable"
    with zipfile.ZipFile(archive) as z:
        z.extractall(extracted)
    # MANIFEST is the archive envelope, not part of the checkout inventory.
    assert verify(extracted)["tests"] == 65


@pytest.mark.parametrize("name", ["agentx/seller.py", "agentx/__init__.py", "official_seller.py",
                                  "scripts/run_official_cli.py", "vendor/official/kit.py"])
def test_changed_runtime_dependency_rejects_evidence(release, name):
    (release / name).write_text("changed")
    with pytest.raises(ValueError, match="Stale benchmark|Official kit changed"):
        verify(release)


@pytest.mark.parametrize("name", ["tests/test_example.py", "scripts/run_tests.py", "data/sample_store.csv",
                                  "data/sample_policy.json", "pyproject.toml"])
def test_changed_test_dependency_rejects_evidence(release, name):
    (release / name).write_text("changed")
    with pytest.raises(ValueError, match="Stale tests"):
        verify(release)


def test_changed_test_xml_rejected(release):
    path = release / "outputs/test_results.xml"
    path.write_text(path.read_text().replace('tests="65"', 'tests="66"'))
    with pytest.raises(ValueError, match="Test evidence is unbound"):
        verify(release)


def test_packaging_rejects_stale_evidence_before_writing(release):
    (release / "agentx/seller.py").write_text("changed")
    with pytest.raises(ValueError, match="Stale benchmark"):
        prepare_submission.main()
    assert not (release / "dist").exists()


def test_self_consistent_unrelated_archive_is_rejected(release):
    archive = release / "unrelated.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("unrelated.txt", b"unrelated")
        z.writestr("MANIFEST.json", json.dumps(dict(video_verified=True,
                   sha256={"unrelated.txt": hashlib.sha256(b"unrelated").hexdigest()})))
    with pytest.raises(ValueError, match="Archive inventory"):
        verify_archive(release, archive)


def test_internally_consistent_stale_archive_is_rejected(release):
    package_local.main()
    (release / "README.md").write_text("changed after packaging")
    with pytest.raises(ValueError, match="Archive is stale"):
        verify_archive(release, release / "dist/ledger-local-evidence.zip")


def test_unlisted_new_source_file_is_rejected(release):
    package_local.main()
    (release / "agentx/new.py").write_text("new")
    with pytest.raises(ValueError, match="Archive inventory"):
        verify_archive(release, release / "dist/ledger-local-evidence.zip")


def test_upload_zip_folder_and_source_parity(release):
    prepare_submission.main()
    folder = release / "dist/AgentX-Round1-ready"
    (folder / "abstract.txt").write_text("changed")
    with pytest.raises(ValueError, match="Upload ZIP differs"):
        verify_upload(release, folder, release / "dist/AgentX-Round1-ready.zip")


def test_upload_rejects_unexpected_contents(release):
    prepare_submission.main()
    folder = release / "dist/AgentX-Round1-ready"
    (folder / "unrelated.txt").write_text("unexpected")
    with pytest.raises(ValueError, match="Unexpected upload-folder"):
        prepare_submission.main()


def test_source_hashes_portable_across_line_endings(release):
    before = source_hashes(release, "tests")
    path = release / "agentx/seller.py"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert source_hashes(release, "tests") == before


@pytest.mark.parametrize("mutation", ["empty_references","missing_last_reference","duplicate_reference",
    "reference_gap","empty_checks","missing_check","wrong_source_frame","zero_decode",
    "wrong_output_hash","wrong_source_files","nan_metric","out_of_bounds_metric","changed_threshold"])
def test_incomplete_or_inconsistent_video_proof_rejected(release,mutation):
    ep=release/"outputs/video_encoding.json"
    vp=release/"outputs/video_verification.json"
    encoding=json.loads(ep.read_text()); video=json.loads(vp.read_text())
    if mutation=="empty_references": encoding["snapshots"]=[]
    elif mutation=="missing_last_reference": encoding["snapshots"].pop()
    elif mutation=="duplicate_reference": encoding["snapshots"].append(encoding["snapshots"][-1])
    elif mutation=="reference_gap": encoding["snapshots"][0]["end_frame"]=20
    elif mutation=="empty_checks": video["pixel_checks"]=[]
    elif mutation=="missing_check": video["pixel_checks"].pop(1)
    elif mutation=="wrong_source_frame": video["pixel_checks"][1]["source_frame"]=1
    elif mutation=="zero_decode": video["full_file_decode_frames"]=0
    elif mutation=="wrong_output_hash": encoding["output_sha256"]="0"*64
    elif mutation=="wrong_source_files": encoding["source_files"]={}
    elif mutation=="nan_metric": video["pixel_checks"][0]["mean_rgb_error"]=float("nan")
    elif mutation=="out_of_bounds_metric": video["pixel_checks"][0]["max_tile_rgb_error"]=7
    elif mutation=="changed_threshold": video["comparison_thresholds"]["max_tile_rgb_error"]=60
    ep.write_text(json.dumps(encoding)); vp.write_text(json.dumps(video))
    with pytest.raises(ValueError,match="Video"):
        verify(release)
