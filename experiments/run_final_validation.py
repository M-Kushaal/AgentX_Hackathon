"""Prospective API comparison of responsive and optional semantic strategies."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.official import Seller as PreviousSeller
from agentx.official_benchmark import load_kit
from experiments.adaptive_seller import Seller as CurveSeller
from experiments.responsive_seller import Seller as ResponsiveSeller, FasterSeller, StrictTerminalSeller
from experiments.semantic_seller import Seller as SemanticSeller
from experiments.closing_seller import Seller as ClosingSeller,SemanticClosingSeller
from experiments.openrouter_client import OpenRouter, ResearchError
from experiments.run_openrouter import ModelBuyer, scenarios, save, sources


def manifest():
    names = ['experiments/responsive_seller.py', 'experiments/semantic_seller.py', 'experiments/run_comparison.py', 'experiments/closing_seller.py', 'experiments/run_final_validation.py']
    return {**sources(), **{n: hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget-usd', default='1')
    parser.add_argument('--model')
    parser.add_argument('--seed', type=int, default=20261130)
    parser.add_argument('--profiles', default='previous_strict,closing,semantic_closing')
    parser.add_argument('--feasible-only', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    client = OpenRouter(budget=args.budget_usd, model=args.model, directory=args.output)
    info = client.preflight()
    classes = {'previous_strict': PreviousSeller, 'curve': CurveSeller, 'responsive': ResponsiveSeller,
               'responsive_fast': FasterSeller, 'strict_terminal': StrictTerminalSeller,
               'semantic': type('LiveSemanticSeller', (SemanticSeller,), {'advisor': client}),
               'closing': ClosingSeller, 'semantic_closing': type('LiveSemanticClosingSeller',(SemanticClosingSeller,),{'advisor':client})}
    selected = args.profiles.split(',')
    if any(name not in classes for name in selected):
        raise ResearchError('Unknown comparison profile')
    if (args.output/'plan.json').exists():
        raise ResearchError('Existing experiment preserved. Choose a new output folder for an explicitly new study.')
    harness, _, evaluator, _ = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    cases = scenarios(store, policy, args.seed)
    if args.feasible_only:
        cases = [c for c in cases if c['feasible']]
    frozen = manifest()
    plan = dict(model=client.model, seed=args.seed, cases=cases, profiles=selected, source_sha256=frozen,
                scope='Development pilot' if args.feasible_only else 'Prospective paired API study', budget_cap_usd=str(client.limit))
    plan['sha256'] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    save(args.output/'plan.json', plan)
    report = dict(status='running', plan_sha256=plan['sha256'], runs=[])
    save(args.output/'results.json', report)
    for scenario in cases:
        for profile in selected:
            seller = classes[profile](store, policy)
            buyer = ModelBuyer(scenario, store, client, profile, args.output/'buyer_decisions.jsonl')
            row = dict(case_id=scenario['id'], profile=profile, feasible=scenario['feasible'])
            print('Running '+scenario['id']+'/'+profile, flush=True)
            try:
                outcome = harness.run_negotiation(seller, buyer, store, policy, scenario['id'])
                score = evaluator.score_one(outcome, scenario, store, policy)
                row.update(status='completed', outcome=outcome, evaluation=score, model_calls=buyer.calls,
                           guard_corrections=buyer.guard_corrections, seller_advice=getattr(seller, 'advice_records', []))
                if outcome['violations'] or any('error' in t for t in outcome['transcript'] if t['from']=='seller'):
                    raise ResearchError('Seller policy/truth violation or exception')
            except BaseException as error:
                row.update(status='failed', error_type=type(error).__name__)
                report['runs'].append(row)
                report.update(status='stopped', spending=client.summary())
                save(args.output/'results.json', report)
                raise
            report['runs'].append(row)
            report['spending'] = client.summary()
            save(args.output/'results.json', report)
            print(json.dumps(dict(profile=profile, ended=outcome['ended'], score=round(score['score']*100,3),
                                  guard_corrections=buyer.guard_corrections)), flush=True)
    if manifest() != frozen:
        raise ResearchError('Frozen sources changed during comparison')
    report['summary'] = {name: evaluator.summarise([r['evaluation'] for r in report['runs'] if r['profile']==name]) for name in selected}
    report.update(status='completed', spending=client.summary())
    save(args.output/'results.json', report)
    print(json.dumps({name: {'score': v['score'], 'deals': v['deals'], 'deadlocks': v['deadlocks']} for name,v in report['summary'].items()}), flush=True)
    print('Total project API spend: '+report['spending']['spent'], flush=True)


if __name__ == '__main__':
    try:
        main()
    except ResearchError as error:
        print('Stopped: '+str(error), file=sys.stderr)
        raise SystemExit(1)
