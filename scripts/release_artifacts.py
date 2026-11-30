"""The complete, shared source-archive and upload-folder inventories."""
from pathlib import Path
import json


UPLOAD_SOURCES = {
    "abstract.txt": "submission/abstract.txt",
    "architecture.pdf": "submission/architecture.pdf",
    "agent_card.txt": "submission/agent_card.txt",
    "demo.mp4": "submission/demo.mp4",
    "repository_link.txt": "submission/repository_link.txt",
    "official_results.txt": "outputs/official_results.txt",
    "official_results.jsonl": "outputs/official_results.jsonl",
    "official_competitive.txt": "outputs/official_competitive.txt",
    "official_competitive.jsonl": "outputs/official_competitive.jsonl",
    "official_forecast.txt": "outputs/official_forecast.txt",
    "official_forecast.jsonl": "outputs/official_forecast.jsonl",
    "official_baseline.txt": "outputs/official_baseline.txt",
    "official_cli_provenance.json": "outputs/official_cli_provenance.json",
    "official_summary.json": "outputs/official_summary.json",
    "official_fresh_seeds.json": "outputs/official_fresh_seeds.json",
    "video_verification.json": "outputs/video_verification.json",
    "source_and_evidence.zip": "dist/ledger-local-evidence.zip",
}

UPLOAD_README = (
    "AgentX Challenge 2 - prepared deliverables, not a portal submission.\n\n"
    "Default Seller uses adaptive bidding and policy-checked closing.\n"
    "The default accepts a valid complete bid or walks on its final turn.\n"
    "normal_seller.py terminates by seller turn10.\n"
    "competitive_seller.py allows a reply to the tenth offer, but a counter can deadlock.\n"
    "Choose the evaluation entry explicitly; there is no eleventh seller turn.\n"
    "Public and LLM buyer results are separate. Hidden results are unknown.\n\n"
    "Repository is a private draft. Owner must grant judges access or publish it.\n"
    "Team Leader must verify registration/Team ID, upload this folder to Drive,\n"
    "check sharing, and submit its link through the official portal.\n"
    "The source archive contains tests, original kit, video source and evidence.\n"
)


def release_files(root):
    root = Path(root)
    encoding = root / 'outputs/video_encoding.json'
    current_references = {entry['image'] for entry in json.loads(encoding.read_text(encoding='utf-8'))['snapshots']} if encoding.exists() else set()
    files = [root / p for p in ("README.md", "pyproject.toml", ".gitignore",
             ".gitattributes", "official_seller.py", "official_buyers.py")]
    files.extend(root/name for name in ('normal_seller.py','competitive_seller.py') if (root/name).is_file())
    for directory in ("agentx", "tests", "data", "docs", "submission", "outputs", "scripts", "video", "vendor", "experiments"):
        files.extend(p for p in (root / directory).rglob("*") if p.is_file()
                     and not {"__pycache__", ".hyperframes"}.intersection(p.parts)
                     and not p.name.startswith('.env') and p.suffix not in ('.sqlite', '.sqlite-journal'))
    # Older render captures remain on disk. Ship the complete current proof
    # without repeatedly adding every superseded movie's pixel references.
    return sorted(p for p in files if not p.relative_to(root).as_posix().startswith('outputs/video_reference_frames/')
                  or p.relative_to(root).as_posix() in current_references)
