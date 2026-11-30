"""Explicitly resume only unfinished cases using a study's frozen runtime.

Failed attempts remain recorded. A pending billing reservation still blocks
calls until separately reviewed; this runner never clears accounting holds.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',type=Path,required=True)
    args=parser.parse_args()
    study=args.study.resolve()
    frozen=study/'source_snapshot'
    plan=json.loads((study/'plan.json').read_text(encoding='utf-8'))
    for name,expected in plan['source_sha256'].items():
        if hashlib.sha256((frozen/name).read_bytes()).hexdigest()!=expected:
            raise RuntimeError('Frozen runtime differs: '+name)
    sys.path.insert(0,str(frozen))
    from agentx.adaptive import ResearchSeller
    from agentx.learned import CompetitiveSeller,Seller
    from agentx.llm_seller import IntentSeller
    from agentx.openrouter import OpenRouter,ResearchError
    from agentx.official_benchmark import load_kit
    from experiments.run_openrouter import ModelBuyer,save
    client=OpenRouter(budget='1',model=plan['model'],directory=study,env_path=PROJECT/'.env',
                      ledger_path=PROJECT/'.cache/openrouter_research/spend.sqlite')
    if client.ledger.totals()['pending']:
        raise ResearchError('Pending billing requires separate review; no accounting holds were cleared')
    client.preflight()
    report=json.loads((study/'results.json').read_text(encoding='utf-8'))
    report.setdefault('failed_attempts',[])
    report['failed_attempts'] += [r for r in report['runs'] if r['status']!='completed']
    report['runs']=[r for r in report['runs'] if r['status']=='completed']
    attempt=1+len(report.get('resumptions',[]))
    report.setdefault('resumptions',[]).append(dict(attempt=attempt,method='Explicit continuation with original frozen runtime',
               runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    profiles=dict(previous_competitive=ResearchSeller,learned_competitive=CompetitiveSeller,learned_terminal=Seller,
                  learned_llm_terminal=type('RecordedStudyIntent',(IntentSeller,),{'advisor':client}))
    done={(r['case_id'],r['profile']) for r in report['runs']}
    harness,_,evaluator,_=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    for case in plan['cases']:
        for name in plan['profiles']:
            if (case['id'],name) in done:continue
            print('Explicit continuation '+case['id']+'/'+name,flush=True)
            seller=profiles[name](store,policy)
            buyer=ModelBuyer(case,store,client,name,study/f'buyer_decisions_resume_{attempt}.jsonl')
            row=dict(case_id=case['id'],profile=name,feasible=case['feasible'],attempt=attempt)
            try:
                outcome=harness.run_negotiation(seller,buyer,store,policy,case['id'])
                score=evaluator.score_one(outcome,case,store,policy)
                row.update(status='completed',outcome=outcome,evaluation=score,model_calls=buyer.calls,
                           guard_corrections=buyer.guard_corrections,seller_advice=getattr(seller,'advice_records',[]))
                if outcome['violations'] or any('error' in t for t in outcome['transcript'] if t['from']=='seller'):
                    raise ResearchError('Seller violation or exception')
            except BaseException as error:
                row.update(status='failed',error_type=type(error).__name__)
                report['failed_attempts'].append(row)
                report.update(status='stopped',spending=client.summary())
                save(study/'results.json',report)
                raise
            report['runs'].append(row)
            report.update(status='running_after_explicit_resume',spending=client.summary())
            save(study/'results.json',report)
    report['summary']={name:evaluator.summarise([r['evaluation'] for r in report['runs'] if r['profile']==name]) for name in plan['profiles']}
    report.update(status='completed_with_recorded_failure',spending=client.summary())
    save(study/'results.json',report)
    print(json.dumps({k:v['score'] for k,v in report['summary'].items()}))


if __name__=='__main__':main()
