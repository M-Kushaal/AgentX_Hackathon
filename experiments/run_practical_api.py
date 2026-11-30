"""Fresh paired real-LLM-buyer validation of the current strategies using native Anthropic Haiku5.5.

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
from agentx.practical import CompetitiveSeller, Seller
from agentx.settlement import CompetitiveSeller as PreviousCompetitive, Seller as PreviousNormal
from agentx.openrouter import ResearchError
from experiments.anthropic_client import Anthropic,MODEL
from agentx.official_benchmark import load_kit
from experiments.run_openrouter import ModelBuyer, scenarios, save


def sources():
    paths=[Path(__file__),ROOT/'official_seller.py',ROOT/'normal_seller.py',ROOT/'competitive_seller.py',ROOT/'experiments/run_openrouter.py',ROOT/'experiments/openrouter_client.py',ROOT/'experiments/anthropic_client.py',ROOT/'experiments/adaptive_seller.py']
    paths+=sorted((ROOT/'agentx').glob('*.py'))
    paths+=sorted(p for p in (ROOT/'vendor/official').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',default=MODEL,choices=[MODEL])
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--budget-usd',default='.05')
    args=parser.parse_args()
    output=args.output.resolve()
    if (output/'plan.json').exists():raise ResearchError('Existing study preserved; no overwrite or automatic retry')
    client=Anthropic(provider_budget=args.budget_usd,directory=output)
    client.preflight()
    if client.ledger.totals()['pending']:raise ResearchError('Uncertain prior request blocks paid calls')
    harness,_,evaluator,reference=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    profiles=dict(previous_current_competitive=PreviousCompetitive,previous_current_normal=PreviousNormal,candidate_competitive=CompetitiveSeller,candidate_normal=Seller)
    seed=args.seed if args.seed is not None else secrets.randbits(32)
    cases=[c for c in scenarios(store,policy,seed) if c["feasible"]]
    frozen=sources()
    plan=dict(model=client.model,seed=seed,cases=cases,profiles=list(profiles),source_sha256=frozen,
              scope='Prospective paired actual LLM-buyer study; three feasible cases; twelve negotiations, not a hidden benchmark',
              buyer_guard='Actual model output plus explicit private-budget/action guard; corrections retained',
              budget_cap_usd=str(client.limit),project_budget_cap_usd=str(client.ledger.limit),max_output_tokens=256,cost_basis='Native token usage estimate at documented rates; not provider invoice')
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
