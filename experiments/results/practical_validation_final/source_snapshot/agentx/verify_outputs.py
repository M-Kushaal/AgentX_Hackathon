"""Replay every saved local transcript and audit against current inventory."""
import json
from pathlib import Path

from .benchmark import audit
from .seller import Seller, load_catalog

ROOT = Path(__file__).resolve().parents[1]


def main():
    products = load_catalog(ROOT / "data/sample_store.csv", ROOT / "data/sample_policy.json")
    policy = json.loads((ROOT / "data/sample_policy.json").read_text())
    count, deals, response_count = 0, 0, 0
    for raw in (ROOT / "outputs/local_transcripts.jsonl").read_text().splitlines():
        transcript = json.loads(raw)
        seller = Seller(products)
        try:
            for turn in transcript["turns"]:
                before = [{**p, "stock": next(c["stock"] for c in seller.catalog() if c["product_id"] == p["product_id"])} for p in products]
                actual = seller.respond(transcript["id"], turn["request"])
                if actual != turn["response"]:
                    raise ValueError(f"Transcript replay differs: {transcript['id']}")
                violations = audit(actual, before, policy)
                if violations:
                    raise ValueError(f"Audit violations: {transcript['id']} {violations}")
                response_count += 1
            if actual["action"] not in ("deal", "walk_away"):
                raise ValueError("Unfinished negotiation")
            deals += actual["action"] == "deal"
            count += 1
        finally:
            seller.close()
    summary = json.loads((ROOT / "outputs/local_summary.json").read_text())
    if (count, deals) != (summary["negotiations"], summary["deals"]):
        raise ValueError("Summary does not match replayed transcripts")
    print(json.dumps(dict(replayed_negotiations=count, audited_responses=response_count, deals=deals, violations=0)))


if __name__ == "__main__":
    main()
