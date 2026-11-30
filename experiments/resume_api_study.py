"""Explicit continuation of a technically interrupted frozen API study.

Uses the exact original source snapshot while production code evolves. Failed
attempts and their maximum billing reservations remain visible; no auto retry.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, required=True)
    args = parser.parse_args()
    study = args.study.resolve()
    frozen_root = study/'source_snapshot'
    plan = json.loads((study/'plan.json').read_text())
    for name, expected in plan['source_sha256'].items():
        if hashlib.sha256((frozen_root/name).read_bytes()).hexdigest() != expected:
            raise RuntimeError('Frozen source differs: '+name)
    sys.path.insert(0, str(frozen_root))
    from agentx.official import Seller as PreviousSeller
    from agentx.official_benchmark import load_kit
    from experiments.openrouter_client import OpenRouter, ResearchError
    from experiments.run_openrouter import ModelBuyer, save
    from experiments.closing_seller import Seller as ClosingSeller, SemanticClosingSeller

    class LoggedClient(OpenRouter):
        def chat(self, *args, **kwargs):
            try:
                return super().chat(*args, **kwargs)
            except ResearchError as error:
                with (study/'resumption_errors.jsonl').open('a',encoding='utf-8') as stream:
                    stream.write(json.dumps(self.scrub(dict(error=str(error),tag=kwargs.get('tag'))))+'\n')
                raise

    client = LoggedClient(budget='1',model=plan['model'],directory=study,env_path=PROJECT/'.env',
                          ledger_path=PROJECT/'.cache/openrouter_research/spend.sqlite')
    client.preflight()
    classes = {'previous_strict':PreviousSeller,'closing':ClosingSeller,
               'semantic_closing':type('RecordedStudySemantic',(SemanticClosingSeller,),{'advisor':client})}
    report = json.loads((study/'results.json').read_text())
    report.setdefault('failed_attempts',[])
    report['failed_attempts'] += [r for r in report['runs'] if r['status']!='completed']
    report['runs'] = [r for r in report['runs'] if r['status']=='completed']
    report['resumption'] = dict(method='Explicit continuation against original frozen runtime',
                                runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    done = {(r['case_id'],r['profile']) for r in report['runs']}
    harness,_,evaluator,_=load_kit();store,policy=harness.load_store(),harness.load_policy()
    for case in plan['cases']:
        for profile in plan['profiles']:
            if (case['id'],profile) in done:continue
            seller=classes[profile](store,policy)
            buyer=ModelBuyer(case,store,client,profile,study/'buyer_decisions.jsonl')
            row=dict(case_id=case['id'],profile=profile,feasible=case['feasible'],attempt='explicit_resumption')
            print('Resuming '+case['id']+'/'+profile,flush=True)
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
            print(json.dumps(dict(profile=profile,ended=outcome['ended'],score=score['score']*100)),flush=True)
    report['summary']={name:evaluator.summarise([r['evaluation'] for r in report['runs'] if r['profile']==name]) for name in plan['profiles']}
    report.update(status='completed_with_recorded_failure',spending=client.summary())
    save(study/'results.json',report)
    print(json.dumps({name:v['score'] for name,v in report['summary'].items()}),flush=True)


if __name__=='__main__':main()
