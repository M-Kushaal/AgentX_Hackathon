"""One JSON request per line; machine-readable replies only on stdout."""
import argparse
import json
import sys
from pathlib import Path

from .seller import Seller, load_catalog


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Ledger seller JSONL protocol")
    parser.add_argument("--store", default=str(root / "data/sample_store.csv"))
    parser.add_argument("--policy", default=str(root / "data/sample_policy.json"))
    parser.add_argument("--database", default=":memory:", help="Use a file to persist inventory and sessions")
    args = parser.parse_args()
    seller = Seller(load_catalog(args.store, args.policy), args.database)
    try:
        for raw in sys.stdin:
            try:
                if len(raw) > 65536:
                    raise ValueError("request exceeds 64 KiB")
                request = json.loads(raw, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"invalid number: {value}")))
                if not isinstance(request, dict) or set(request) != {"session_id", "message"}:
                    raise ValueError("request requires only session_id and message")
                result = seller.respond(request["session_id"], request["message"])
            except (ValueError, TypeError, KeyError, RecursionError) as error:
                result = {"action": "error", "reason": str(error)}
            print(json.dumps(result, ensure_ascii=True), flush=True)
    finally:
        seller.close()


if __name__ == "__main__":
    main()
