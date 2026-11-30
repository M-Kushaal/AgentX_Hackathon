"""Fresh paired real-LLM-buyer validation of the current progressive strategies.

All API calls share the existing persistent project cap. No automatic retries.
Each study freezes source and scenarios before the first model call.
"""
import argparse
import hashlib
import json
import secrets
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from official_seller import CompetitiveSeller, Seller
from agentx.progressive import CompetitiveSeller as PreviousCompetitive
from agentx.openrouter import OpenRouter, ResearchError
from agentx.official_benchmark import load_kit
from experiments.run_openrouter import ModelBuyer, scenarios, save


def sources():
    paths=[Path(__file__),ROOT/'official_seller.py',ROOT/'normal_seller.py',ROOT/'competitive_seller.py',ROOT/'experiments/run_openrouter.py',ROOT/'experiments/openrouter_client.py',ROOT/'experiments/adaptive_seller.py']
    paths+=sorted((ROOT/'agentx').glob('*.py'))
    paths+=sorted(p for p in (ROOT/'vendor/official').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--budget-usd',default='1')
    args=parser.parse_args()
    output=args.output.resolve()
    if (output/'plan.json').exists():raise ResearchError('Existing study preserved; no overwrite or automatic retry')
    client=OpenRouter(budget=args.budget_usd,model=args.model,directory=output)
    client.preflight()
    credits=client.transport('/credits')['data']
    save(output/'account_credit_totals.json',{k:credits.get(k) for k in ('total_credits','total_usage')})
    if float(credits.get('total_credits') or 0)<=float(credits.get('total_usage') or 0):
        raise ResearchError('OpenRouter account has no available credits; no paid request sent')
    if client.ledger.totals()['pending']:
        raise ResearchError('Prior billing reservation needs review; no paid request sent')
    harness,_,evaluator,reference=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    profiles=dict(reference=reference.Seller,previous_competitive=PreviousCompetitive,current_competitive=CompetitiveSeller,current_normal=Seller)
    seed=args.seed if args.seed is not None else secrets.randbits(32)
    cases=scenarios(store,policy,seed)
    frozen=sources()
    plan=dict(model=client.model,seed=seed,cases=cases,profiles=list(profiles),source_sha256=frozen,
              scope='Prospective paired actual LLM-buyer study; six cases, not a hidden benchmark',
              buyer_guard='Actual model output plus explicit private-budget/action guard; corrections retained',
              budget_cap_usd=str(client.limit))
    plan['sha256']=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()
    save(output/'plan.json',plan)
    for name in frozen:
        target=output/'source_snapshot'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/name).read_bytes())
    report=dict(status='running',plan_sha256=plan['sha256'],runs=[])
    save(output/'results.json',report)
    for case in cases:
        for name,cls in profiles.items():
            print('Running '+case['id']+'/'+name,flush=True)
            seller=cls(store,policy)
            buyer=ModelBuyer(case,store,client,name,output/'buyer_decisions.jsonl')
            row=dict(case_id=case['id'],profile=name,feasible=case['feasible'])
            try:
                outcome=harness.run_negotiation(seller,buyer,store,policy,case['id'])
                score=evaluator.score_one(outcome,case,store,policy)
                row.update(status='completed',outcome=outcome,evaluation=score,model_calls=buyer.calls,
                           guard_corrections=buyer.guard_corrections,seller_advice=getattr(seller,'advice_records',[]))
                if name!='reference' and (outcome['violations'] or any('error' in t for t in outcome['transcript'] if t['from']=='seller')):
                    raise ResearchError('Seller policy/truth failure or exception')
            except BaseException as error:
                row.update(status='failed',error_type=type(error).__name__)
                report['runs'].append(row)
                report.update(status='stopped',spending=client.summary())
                save(output/'results.json',report)
                raise
            report['runs'].append(row)
            report['spending']=client.summary()
            save(output/'results.json',report)
            print(json.dumps(dict(profile=name,ended=outcome['ended'],score=score['score']*100,
                                  corrections=buyer.guard_corrections)),flush=True)
    if sources()!=frozen:raise ResearchError('Sources changed during frozen study')
    report['summary']={name:evaluator.summarise([r['evaluation'] for r in report['runs'] if r['profile']==name]) for name in profiles}
    report.update(status='completed',spending=client.summary())
    save(output/'results.json',report)
    print(json.dumps({name:{k:v[k] for k in ('score','deals','policy','truth','deadlocks')} for name,v in report['summary'].items()}),flush=True)


if __name__=='__main__':main()
