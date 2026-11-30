"""Bounded development-only strategy search; never edits the released seller."""
import hashlib
import itertools
import json
import statistics
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.official_benchmark import load_kit


def main():
    harness, buyers, evaluator, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    seeds = [0, 1, 7, 42, 2026]
    cases = {seed: buyers.make_scenarios(store, policy, 210, seed, buyers.BUYERS) for seed in seeds}
    source = (ROOT / "agentx/official.py").read_text()
    reports = []
    # Existing values are included: horizon 5, headroom .03, near-feasibility .02.
    for horizon, headroom, near in itertools.product((3, 5, 6), (0.0, 0.015, 0.03), (0.0, 0.02)):
        candidate = source.replace("5 if self.quick else 10", f"{horizon} if self.quick else 10")
        candidate = candidate.replace("listed * 0.03 *", f"listed * {headroom} *")
        candidate = candidate.replace("floor_total - 0.02 * listed", f"floor_total - {near} * listed")
        module = types.ModuleType("agentx._experiment")
        exec(compile(candidate, "strict-experiment", "exec"), module.__dict__)
        results = {}
        for seed in seeds:
            rows, logs, _ = evaluator.run(module.Seller, cases[seed], buyers.BUYERS, store, policy, 1)
            summary = evaluator.summarise(rows)
            errors = sum("error" in turn for log in logs for turn in log["transcript"])
            if summary["policy"] or summary["truth"] or summary["deadlocks"] or errors:
                raise ValueError("Candidate violated a strict acceptance gate")
            results[str(seed)] = {key: summary[key] for key in ("score", "deals", "policy", "truth", "deadlocks")}
        report = dict(horizon=horizon, headroom=headroom, near=near, results=results,
                      mean_score=statistics.mean(row["score"] for row in results.values()))
        reports.append(report)
        print(json.dumps({key: report[key] for key in ("horizon", "headroom", "near", "mean_score")}), flush=True)
    result = dict(scope="Development-only tuning; prospective seeds excluded", seeds=seeds,
                  incumbent_sha256=hashlib.sha256((ROOT / "agentx/official.py").read_bytes()).hexdigest(),
                  candidates=reports, selected=max(reports, key=lambda r: r["mean_score"]))
    (ROOT / "outputs/strict_development_experiment.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
