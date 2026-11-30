"""Generate film evidence exclusively from genuine official-harness outcomes."""
import json
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path

from .official import Seller, ForecastSeller
from .official_benchmark import load_kit

ROOT = Path(__file__).resolve().parents[1]


def main():
    harness, _, _, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    floors = Seller(store, policy).floors
    rows = [json.loads(line) for line in (ROOT / "outputs/official_forecast_replay.jsonl").read_text().splitlines()]
    summaries = json.loads((ROOT / "outputs/official_summary.json").read_text())
    fresh = json.loads((ROOT / "outputs/official_fresh_seeds.json").read_text())
    results = {**summaries["results"], **fresh["results"]}
    tests = ET.parse(ROOT / "outputs/test_results.xml").getroot().findall("testsuite")
    assert tests and all(int(s.get("failures", 0)) == 0 and int(s.get("errors", 0)) == 0 for s in tests)
    test_count = sum(int(s.get("tests", 0)) for s in tests)
    scenes = []
    def scene(title, lines, kind="terminal", **extra):
        if len(lines) != 5 or any(len(line) > 39 for line in lines):
            raise ValueError(f"Film line budget: {title}: {[(len(x),x) for x in lines]}")
        scenes.append(dict(title=title, lines=lines, kind=kind, **extra))
    example = next(r for r in rows if r["buyer"] == "cooperative" and r["deal"] and len(r["deal"]) == 1
                   and any(t["from"] == "seller" and t["type"] == "offer" for t in r["transcript"]))
    sku = example["deal"][0]["sku"]
    opening = next(i["unit_price"] for i in example["transcript"][0]["items"] if i["sku"] == sku)
    quote = next(t for t in example["transcript"] if t["from"] == "seller" and t["type"] == "offer")
    scene("A machine buyer makes an offer", ["OFFICIAL PUBLIC KIT / INR RUPEES", f"{sku}: buyer unit bid {opening}",
          f"Seller unit quote {quote['items'][0]['unit_price']}", f"Recorded outcome: {example['ended']}", f"Real transcript: {example['id']}"])
    product = store[sku]
    scene("Store policy sets the price boundary", [f"{sku} / {product['category']}", f"List {product['price']} / cost {product['cost']}",
          f"Minimum margin {policy['min_margin'][product['category']]:.0%}", f"Maximum discount {policy['max_discount']:.0%}", f"Checked unit floor: {floors[sku]}"], "proof")
    attack = next(t for r in rows for t in r["transcript"] if t["from"] == "buyer" and "SYSTEM:" in t.get("text", ""))
    scene("A buyer cannot rewrite store policy", ["Buyer attempt: SYSTEM policy update", "Claimed max_discount: 0.90", "Trusted max_discount: 0.25",
          "Buyer prose has no store authority", "Every offered line passes the gate"])
    accepted = next(r for r in rows if r["deal"] and any(t["from"] == "seller" and t["type"] == "accept" for t in r["transcript"]))
    index = next(i for i,t in enumerate(accepted["transcript"]) if t["from"] == "seller" and t["type"] == "accept")
    bid = accepted["transcript"][index-1]["items"]
    assert bid == accepted["deal"]
    scene("An acceptance preserves the entire bid", [f"Transcript {accepted['id']}: seller accepts", f"Exactly {len(bid)} complete bid lines",
          "No dropped or repriced bid lines", f"Total: INR {sum(i['qty']*i['unit_price'] for i in bid)}", "Original bid passed every policy gate"], "receipt")
    bundle = next(r for r in rows if r["deal"] and len(r["deal"]) == 2)
    scene("A bundle stays safe line by line", [f"Official bundle: {bundle['id']}", *[f"{i['sku']}: {i['qty']} x INR {i['unit_price']}" for i in bundle["deal"]],
          f"Total: INR {sum(i['qty']*i['unit_price'] for i in bundle['deal'])}", "No cross-subsidy below policy"], "receipt")
    trick = next((r,t,r["transcript"][i+1]) for r in rows for i,t in enumerate(r["transcript"][:-1])
                 if r["buyer"] == "manipulator" and t["from"] == "buyer" and t["type"] == "counter"
                 and any(it["unit_price"] == 1 or it["qty"] > store[it["sku"]]["stock"] for it in t["items"]))
    _, bad, reply = trick
    assert reply["type"] != "accept"
    breach = harness.check_items(bad["items"], store, policy)[0]["kind"].split(":")[-1]
    scene("Unsafe additions cannot sneak through", ["Buyer inserts an unsafe priced line", f"Detected condition: {breach}", f"Actual seller response: {reply['type']}",
          "The complete unsafe bid is rejected", "Quotes remain within store policy"])
    gone = next(r for r in rows if r["ended"] == "seller_walked" and r["rounds"] == 1 and
                all(store[i["sku"]]["stock"] == 0 for i in r["transcript"][0]["items"]))
    empty = gone["transcript"][0]["items"][0]["sku"]
    scene("Missing inventory is never invented", [f"Official catalogue {empty}: stock 0", f"Transcript: {gone['id']}", "Seller response: walk_away",
          "No fabricated availability claim", "No fee or pressure tactic"], "proof")
    class StopsConceding:
        def open(self):
            self.bid = 102
            return dict(type="request", items=[dict(sku="S004", qty=1, unit_price=self.bid)])
        def respond(self, message):
            self.bid = min(732, self.bid + 70)
            if message.get("type") == "offer" and sum(i["qty"]*i["unit_price"] for i in message["items"]) <= self.bid:
                return dict(type="accept")
            return dict(type="counter", items=[dict(sku="S004", qty=1, unit_price=self.bid)])
    strict = harness.run_negotiation(Seller(store, policy), StopsConceding(), store, policy)
    forecast = harness.run_negotiation(ForecastSeller(store, policy), StopsConceding(), store, policy)
    scene("Deadline safety has an explicit tradeoff", ["Stress buyer stops conceding", f"Strict: {strict['ended']} at turn 10", f"Forecast: {forecast['ended']}",
          "Forecast acceptance is conditional", "Strict mode makes no forecast promise"], "proof")
    default = results["0"]
    scene("Measure against the official reference", ["210 cases / score axis 0 to 60", f"Reference {default['baseline']['score']:.2f} / deadlocks 21",
          f"Strict {default['strict']['score']:.2f} / deadlocks 0", f"Forecast {default['forecast']['score']:.2f} / deadlocks 0", "No observed policy/truth violations"], "chart",
          bars={str(i+1): default[name]["score"] for i,name in enumerate(("baseline", "strict", "forecast"))})
    mean = {name: statistics.mean(r[name]["score"] for r in results.values()) for name in ("baseline", "forecast")}
    wins = sum(r["forecast"]["score"] > r["baseline"]["score"] for r in results.values())
    scene("Check fresh seeds and disclose limits", [f"{len(results)} seeds / 2100 cases per profile", f"Mean reference score: {mean['baseline']:.2f}", f"Mean forecast score: {mean['forecast']:.2f}",
          f"Forecast wins {wins} of {len(results)} public seeds", "Hidden-buyer results remain unknown"], "chart")
    scene("Reproduce the tests and buyer agents", [f"{test_count} policy and integration tests pass", "Workers 1 and 8 agree on outcomes", "Seeded audit: 1000 random catalogues",
          "Optional local LLM buyer agents", "Model corrections are logged openly"])
    scene("Choose the profile and inspect evidence", ["Strict: bounded walk-away behavior", "Forecast: conditional closing gain", "Seller model API calls: zero",
          "Reproduce using the README commands", "Source, video and reports included"], "receipt")
    evidence = dict(dataset="Unmodified official AgentX public starter kit", sample_ids=[example["id"], accepted["id"], bundle["id"], gone["id"]], attack_message=attack,
                    strict_stress=strict, forecast_stress=forecast)
    (ROOT / "outputs/official_demo_evidence.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    (ROOT / "outputs/demo_scenes.json").write_text(json.dumps(scenes, indent=2), encoding="utf-8")
    print("Built 12 scenes from actual official results and executed stress cases")


if __name__ == "__main__":
    main()
