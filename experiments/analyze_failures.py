"""Reproduce original evaluator runs and attribute failures without changing kit.

Private scenario fields are used ONLY by this offline diagnostic. No seller is
given them. Every profile runs through the original evaluate.py subprocess.
"""
import collections
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.adaptive import Seller
from agentx.official_benchmark import load_kit


def main():
    destination = ROOT / 'experiments/results/failure_review'
    destination.mkdir(parents=True, exist_ok=True)
    harness, buyers, evaluator, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    scenarios = {c['id']: c for c in buyers.make_scenarios(store, policy, 210, 0, buyers.BUYERS)}
    guard = Seller(store, policy)
    profiles = {
        'current_terminal': '../../../official_seller.py',
        'research_final_offer': '../../../official_seller.py:ResearchSeller',
        'bundle_terminal': '../../../experiments/bundle_seller.py',
        'reference': 'example_seller.py',
    }
    report = dict(status='running', seed=0, n=210, summaries={}, failures={},
                  interpretation='Public rule-based buyers; not hidden competition score. '
                  'Private fields are offline diagnostic inputs only. '
                  'Full-basket infeasibility does not prove all subsets infeasible.',
                  commands={}, files={})
    for profile, spec in profiles.items():
        transcript_path = destination / (profile + '.jsonl')
        command = [sys.executable, 'evaluate.py', '--seller', spec, '--no-baseline',
                   '--seed', '0', '--n', '210', '--log', str(transcript_path)]
        # Separate relative-path reference run avoids the supplied loader's
        # Windows drive-letter/colon bug in its automatic baseline path.
        completed = subprocess.run(command, cwd=ROOT/'vendor/official/ps2-selling-to-machines',
                                   env={**os.environ, 'PYTHONIOENCODING':'utf-8'},
                                   text=True, encoding='utf-8', capture_output=True, check=True)
        (destination/(profile+'.txt')).write_text(completed.stdout, encoding='utf-8')
        rows = [json.loads(line) for line in transcript_path.read_text(encoding='utf-8').splitlines()]
        summary = evaluator.summarise(rows)
        summary['by_buyer'] = {kind:evaluator.summarise([r for r in rows if r['buyer']==kind]) for kind in buyers.BUYERS}
        report['summaries'][profile] = summary
        report['commands'][profile] = ['python', *command[1:]]
        causes = collections.Counter()
        details = []
        for row in rows:
            if row['deal']: continue
            case = scenarios[row['id']]
            basket = {i['sku']:min(i['qty'],store[i['sku']]['stock']) for i in case['items'] if store[i['sku']]['stock']>0}
            listed = sum(q*store[sku]['price'] for sku,q in basket.items())
            minimum = sum(q*guard.floors[sku] for sku,q in basket.items())
            ratio9 = case['anchor']+(case['reservation']-case['anchor'])*min(1,9/case['deadline'])**case['exponent']
            if not basket: cause = 'no_sellable_stock'
            elif not row['feasible']: cause = 'private_limit_below_full_basket_floor'
            elif ratio9*listed+1 < minimum: cause = 'full_basket_willingness_reaches_floor_only_at_buyer_round10'
            else: cause = 'seller_missed_earlier_full_basket_opportunity'
            causes[cause] += 1
            details.append(dict(id=row['id'], buyer=row['buyer'], cause=cause,
                                full_basket_products=len(basket), legal_total_minimum=minimum,
                                offline_buyer_round9_willingness=ratio9*listed,
                                offline_final_private_limit=case['reservation']*listed,
                                ended=row['ended'], last_exchange=row['transcript'][-3:]))
        report['failures'][profile] = dict(counts=dict(causes), cases=details)
        print(profile, json.dumps({k:summary[k] for k in ('score','deals','policy','truth','deadlocks')}), flush=True)
    paths = [ROOT/'official_seller.py', Path(__file__), ROOT/'experiments/bundle_seller.py']
    paths += sorted((ROOT/'agentx').glob('*.py'))
    paths += sorted(p for p in (ROOT/'vendor/official').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    report['source_sha256'] = {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    report['files'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.iterdir() if p.suffix in ('.txt','.jsonl')}
    report['status'] = 'completed'
    (destination/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
