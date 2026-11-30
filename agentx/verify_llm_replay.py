"""Replay recorded real model outputs through the current budget guard, no API calls."""
import json
import random
from pathlib import Path

from .agentic_buyers import BUYERS
from .official_benchmark import load_kit

ROOT = Path(__file__).resolve().parents[1]


def main():
    harness, public_buyers, _, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    report = {}
    for label, seed in (("smoke", 5), ("schema", 11)):
        scenarios = public_buyers.make_scenarios(store, policy, 3, seed, BUYERS)
        rows = [json.loads(line) for line in (ROOT / f"outputs/official_llm_{label}.jsonl").read_text().splitlines()]
        checked = corrections = 0
        for row, scenario in zip(rows, scenarios):
            assert row["id"] == scenario["id"]
            buyer = BUYERS[scenario["buyer"]](scenario, store, random.Random(scenario["seed"]))
            previous = None
            for turn in row["transcript"]:
                if turn["from"] == "seller":
                    previous = turn
                    continue
                meta = turn.get("agent_meta")
                if not meta:
                    raise ValueError("Buyer message without real-model provenance")
                buyer.calls = meta["llm_call"]
                if previous and previous.get("type") == "offer":
                    offered = buyer._priced_items(previous.get("items"))
                    if offered:
                        buyer.basket = [{"sku": i["sku"], "qty": i["qty"]} for i in offered]
                try:
                    proposed = json.loads(meta["raw_response"])
                except ValueError:
                    proposed = None
                actual, correction = buyer._guard(proposed, previous)
                expected = {k:v for k,v in turn.items() if k not in ("from", "round", "agent_meta")}
                if actual != expected or correction != meta["guard_correction"]:
                    raise ValueError(f"Current guard differs: {label}/{row['id']}/{buyer.calls}")
                checked += 1
                corrections += bool(correction)
        report[label] = dict(real_model_outputs_replayed=checked, guard_corrections=corrections, matched_current_guard=True)
    (ROOT / "outputs/llm_guard_replay.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
