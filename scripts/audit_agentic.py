"""Audit the complete prospective local-model experiment without rerunning it."""
import collections
import hashlib
import json
import sys
import random
import copy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.evidence import digest, source_hashes
from agentx.agentic_buyers import LLMBuyer
from agentx.official import Seller, ForecastSeller
from agentx.official_benchmark import load_kit


def main():
    plan = json.loads((ROOT / 'outputs/agentic_3b_plan.json').read_text())
    current = {**source_hashes(ROOT, 'benchmark'), 'scripts/evaluate_agentic.py': digest(ROOT / 'scripts/evaluate_agentic.py')}
    if plan['source_sha256'] != current:
        historical = ROOT / 'outputs/history/qwen3b_v1/scripts/audit_agentic.py'
        if not historical.is_file():
            raise RuntimeError('Historical runtime required to audit the original model study')
        print('Auditing historical Qwen3b runtime; these results do not describe the current seller.', flush=True)
        subprocess.run([sys.executable, str(historical)], check=True)
        return
    report = json.loads((ROOT / 'outputs/agentic_3b_results.json').read_text())
    calls = [json.loads(line) for line in (ROOT / 'outputs/agentic_3b_calls.jsonl').read_text().splitlines()]
    canonical = {k: v for k, v in plan.items() if k != 'plan_sha256'}
    assert hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest() == plan['plan_sha256']
    assert report['plan_sha256'] == plan['plan_sha256']
    assert plan['source_sha256'] == {**source_hashes(ROOT, 'benchmark'),
        'scripts/evaluate_agentic.py': digest(ROOT / 'scripts/evaluate_agentic.py')}
    assert report['status'] in ('completed', 'completed_with_failures')
    expected = {(c['id'], p) for c in plan['cases'] for p in plan['profiles']}
    assert len(report['runs']) == len(expected) == 12
    assert {(r['case_id'], r['profile']) for r in report['runs']} == expected
    assert len(calls) == sum(r['model_calls'] for r in report['runs'])
    interventions = collections.Counter(c.get('guard_correction') or 'none' for c in calls)
    assert sum(r['guard_corrections'] for r in report['runs']) == len(calls)-interventions['none']
    harness, _, _, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    def action(turn):
        return {k: v for k, v in turn.items() if k not in ('from', 'round', 'agent_meta')}
    for run in report['runs']:
        scenario = next(c for c in plan['cases'] if c['id'] == run['case_id'])
        sequence = [c for c in calls if (c['case_id'], c['profile']) == (run['case_id'], run['profile'])]
        assert len(sequence) == run['model_calls']
        assert [c['call'] for c in sequence] == list(range(1, len(sequence)+1))
        assert sum(bool(c.get('guard_correction')) for c in sequence) == run['guard_corrections']
        guard = LLMBuyer(scenario, store, random.Random(scenario['seed']))
        transcript = run['outcome']['transcript']
        buyer_turns = [t for t in transcript if t['from'] == 'buyer']
        assert len(buyer_turns) == len(sequence)
        for c, turn in zip(sequence, buyer_turns):
            assert c['status'] == 'completed'
            assert c['payload']['model'] == plan['model']
            assert c['payload']['options'] == {**plan['options'], 'seed': scenario['seed']+c['call']}
            assert c['raw_response'] == c['model_result']['message']['content']
            prior = next((t for t in reversed(transcript[:transcript.index(turn)]) if t['from'] == 'seller'), None)
            guard.calls = c['call']
            if prior and prior['type'] == 'offer':
                offered = guard._priced_items(prior.get('items'))
                if offered:
                    guard.basket = [dict(sku=i['sku'], qty=i['qty']) for i in offered]
            guarded, correction = guard._guard(c['proposed'], prior)
            assert guarded == c['guarded_message'] == action(turn)
            assert correction == c['guard_correction']
        class ReplayBuyer:
            def __init__(self): self.inputs = iter(copy.deepcopy([action(t) for t in buyer_turns]))
            def open(self): return next(self.inputs)
            def respond(self, message): return next(self.inputs)
        cls = Seller if run['profile'] == 'strict' else ForecastSeller
        replay = harness.run_negotiation(cls(store, policy), ReplayBuyer(), store, policy, run['case_id'])
        assert [action(t) for t in replay['transcript']] == [action(t) for t in transcript]
        assert all(replay[k] == run['outcome'][k] for k in ('ended', 'deal', 'rounds', 'violations'))
    recomputed = dict(runs=len(report['runs']), completed=sum(r['status']=='completed' for r in report['runs']),
        model_calls=len(calls), guard_corrections=len(calls)-interventions['none'],
        deals=sum(r['outcome']['ended']=='deal' for r in report['runs']),
        policy_violations=sum(v['kind'].startswith('policy:') for r in report['runs'] for v in r['outcome']['violations']),
        truth_violations=sum(not v['kind'].startswith('policy:') for r in report['runs'] for v in r['outcome']['violations']))
    assert recomputed == report['summary']
    overspends = 0
    invalid_json = 0
    for c in calls:
        if c['status'] != 'completed':
            continue
        try:
            proposed = json.loads(c['raw_response'])
        except (ValueError, TypeError):
            invalid_json += 1
            continue
        assert proposed == c['proposed']
        if proposed.get('type') in ('request', 'counter'):
            try:
                total = sum(i['qty'] * i['unit_price'] for i in proposed['items'])
                overspends += total > c['private_budget']
            except (KeyError, TypeError):
                pass
    outcomes = collections.Counter(r.get('outcome', {}).get('ended', 'failed') for r in report['runs'])
    result = dict(status='audited', plan_sha256=plan['plan_sha256'], runs=12,
                  calls=len(calls), call_statuses=dict(collections.Counter(c['status'] for c in calls)),
                  guard_interventions=dict(interventions), raw_invalid_json=invalid_json,
                  raw_priced_bids_over_private_budget=overspends, outcomes=dict(outcomes),
                  independently_recomputed_summary=recomputed,
                  actual_harness_replays=12,
                  interpretation='Schema-constrained local 3b buyer plus deterministic private-budget guard. '
                  'Unchanged raw outputs and corrected outputs are separate. Repeated corrections are '
                  'buyer weaknesses, not evidence of strong autonomous negotiation. Initial feasibility '
                  'refers to the full frozen basket; revised subsets may differ. No hidden-score claim.')
    (ROOT / 'outputs/agentic_3b_audit.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
