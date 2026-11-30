"""Evaluate against the unmodified official evaluator; record exact provenance.

The CLI is also runnable from vendor/official/ps2-selling-to-machines using
relative --seller paths and --no-baseline. Its Windows drive-letter parser
otherwise mistakes C: for the optional :ClassName separator.
"""
import argparse
import hashlib
import importlib
import json
import platform
import statistics
import sys
from pathlib import Path

from .official import Seller, ForecastSeller
from .evidence import source_hashes, require_sources

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "vendor/official/ps2-selling-to-machines"


def load_kit():
    sys.path.insert(0, str(KIT))
    modules = [importlib.import_module(name) for name in ("harness", "buyers", "evaluate", "example_seller")]
    if any(Path(module.__file__).parent.resolve() != KIT for module in modules):
        raise RuntimeError("An unrelated module conflicts with the official kit")
    return modules


def evaluate(seed=0, count=210, workers=1):
    harness, buyers, evaluator, baseline = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    scenarios = buyers.make_scenarios(store, policy, count, seed, buyers.BUYERS)
    summaries, transcripts = {}, {}
    from .settlement import Seller as AdaptiveSeller, CompetitiveSeller
    for name, cls in (("baseline", baseline.Seller), ("strict", Seller), ("forecast", ForecastSeller), ("adaptive", AdaptiveSeller), ("competitive", CompetitiveSeller)):
        rows, logs, times = evaluator.run(cls, scenarios, buyers.BUYERS, store, policy, workers)
        summary = evaluator.summarise(rows)
        summary["exceptions"] = sum("error" in turn for log in logs for turn in log["transcript"] if turn["from"] == "seller")
        summary["latency_ms"] = dict(mean=statistics.mean(times)*1000, p95=sorted(times)[int(.95*(len(times)-1))]*1000)
        summary["by_buyer"] = {kind: evaluator.summarise([row for row in rows if row["buyer"] == kind]) for kind in buyers.BUYERS}
        summaries[name] = summary
        transcripts[name] = [{**row, "transcript": log["transcript"]} for row, log in zip(rows, logs)]
    return summaries, transcripts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default="0,1,7,42,2026")
    parser.add_argument("--n", type=int, default=210)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/official_summary.json")
    args = parser.parse_args()
    seeds = list(dict.fromkeys(int(seed) for seed in args.seeds.split(",")))
    if args.n < 3 or args.workers < 1:
        parser.error("n must be >=3 and workers >=1")
    sources = source_hashes(ROOT, "benchmark")
    sweep = {}
    for seed in seeds:
        summaries, logs = evaluate(seed, args.n, args.workers)
        sweep[str(seed)] = summaries
        for name in ("strict", "forecast", "adaptive", "competitive"):
            if summaries[name]["policy"] or summaries[name]["truth"] or summaries[name]["exceptions"]:
                raise RuntimeError(f"Safety/exception failure: {seed}/{name}")
        if summaries["strict"]["deadlocks"] or summaries["adaptive"]["deadlocks"]:
            raise RuntimeError("Observed default or strict deadlock")
        if seed == 0:
            for name, rows in logs.items():
                (ROOT / f"outputs/official_{name}_replay.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        print(json.dumps(dict(seed=seed, **{name: {key: summary[key] for key in ("score", "deals", "policy", "truth", "deadlocks")} for name, summary in summaries.items()})))
    require_sources(ROOT, "benchmark", sources)
    report = dict(default_profile="adaptive", default_seller_source="agentx/settlement.py", default_seller_sha256=hashlib.sha256((ROOT / "agentx/settlement.py").read_bytes()).hexdigest(), source_sha256=sources, dataset="Official public starter kit; not hidden agentic buyer evaluation", seeds=seeds,
                  negotiations_per_seed=args.n, workers=args.workers, python=platform.python_version(),
                  policy_definition="gross margin, integer rupees; each priced line independently constrained",
                  kit_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(KIT.glob("*")) if p.is_file()},
                  seller_sha256=hashlib.sha256((ROOT / "agentx/official.py").read_bytes()).hexdigest(),
                  forecast_caveat="Conditional final-offer strategy; future concessions and acceptance are not guaranteed. Strict mode walks away instead.", results=sweep)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
