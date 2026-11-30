"""Refresh measured evidence, run tests, build and verify the local submission.

Requires Python >=3.11 and pytest (python -m pip install -e ".[dev]").
Does not render a changed video, install models, upload or submit externally.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    commands = [
        ["-m", "agentx.official_benchmark", "--workers", "8"],
        ["-m", "agentx.official_benchmark", "--workers", "8", "--seeds", "11,29,101,8117,99173",
         "--output", "outputs/official_fresh_seeds.json"],
        ["scripts/run_official_cli.py"],
        ["scripts/run_tests.py"],
        ["scripts/prepare_submission.py"],
        ["scripts/verify_release.py", "--archive", "dist/ledger-local-evidence.zip",
         "--upload-folder", "dist/AgentX-Round1-ready", "--upload-zip", "dist/AgentX-Round1-ready.zip"],
    ]
    for command in commands:
        print("Running: python " + " ".join(command), flush=True)
        subprocess.run([sys.executable, *command], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
