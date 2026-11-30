"""Run the actual unmodified evaluator CLI with portable Windows-safe paths."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "vendor/official/ps2-selling-to-machines"
sys.path.insert(0, str(ROOT))
from agentx.evidence import source_hashes, require_sources, digest


def main():
    sources = source_hashes(ROOT, "benchmark")
    runs = []
    for name, spec, output in (("baseline", "example_seller.py", "official_baseline"),
                               ("strict", "../../../official_seller.py:LegacyStrictSeller", "official_strict"),
                               ("adaptive", "../../../official_seller.py", "official_results"),
                               ("competitive", "../../../official_seller.py:CompetitiveSeller", "official_competitive"),
                               ("forecast", "../../../official_seller.py:ForecastSeller", "official_forecast")):
        command = [sys.executable, "evaluate.py", "--seller", spec, "--no-baseline", "--log", f"../../../outputs/{output}.jsonl"]
        run = subprocess.run(command, cwd=KIT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                             text=True, encoding="utf-8", capture_output=True, check=True)
        (ROOT / f"outputs/{output}.txt").write_text(run.stdout, encoding="utf-8")
        rows = [json.loads(line) for line in (ROOT / f"outputs/{output}.jsonl").read_text().splitlines()]
        if any("error" in turn for row in rows for turn in row["transcript"]):
            raise ValueError(f"Seller exception in {name}")
        if name != "baseline" and any(r["policy_violations"] or r["truth_violations"] or r["deadlock"] for r in rows):
            raise ValueError(f"Default safety/deadlock failure in {name}")
        result = dict(profile=name, command=["python", *command[1:]], working_directory="vendor/official/ps2-selling-to-machines",
                      negotiations=len(rows), score_line=next(line for line in run.stdout.splitlines() if line.startswith("SCORE")))
        runs.append(result)
        print(json.dumps(result))
    require_sources(ROOT, "benchmark", sources)
    outputs = {f"outputs/{name}.{ext}": digest(ROOT / f"outputs/{name}.{ext}")
               for name in ("official_baseline", "official_results", "official_forecast", "official_strict", "official_competitive")
               for ext in ("txt", "jsonl")}
    report = dict(default_profile="adaptive", profiles=[run['profile'] for run in runs], source_sha256=sources, output_sha256=outputs, runs=runs, seller_sha256=hashlib.sha256((ROOT / "agentx/official.py").read_bytes()).hexdigest(),
                  evaluator_sha256=hashlib.sha256((KIT / "evaluate.py").read_bytes()).hexdigest())
    (ROOT / "outputs/official_cli_provenance.json").write_text(json.dumps(report,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
