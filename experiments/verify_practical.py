"""Audit frozen refinement data and the promoted entry files without model calls.

Replays all refined-profile buyer inputs through the promoted runtime using the
original harness, then verifies separate entrypoint evaluate.py CLI executions.
Recorded replay is verification, not new LLM inference or a new holdout study.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentx.practical import Seller,CompetitiveSeller
from agentx.official_benchmark import load_kit
from agentx.evidence import digest,require_sources


def main():
    study=ROOT/'experiments/results/practical_validation_final'
    plan=json.loads((study/'plan.json').read_text(encoding='utf-8'))
    report=json.loads((study/'results.json').read_text(encoding='utf-8'))
    assert report['status']=='completed'
    for name,expected in plan['source_sha256'].items():
        assert digest(study/'source_snapshot'/name)==expected,name
    for name,expected in report['file_sha256'].items():
        assert digest(study/name)==expected,name
    runtime=('agentx/practical.py','agentx/settlement.py','agentx/opportunity.py','agentx/progressive.py','agentx/refined.py','agentx/learned.py','agentx/adaptive.py','agentx/official.py','agentx/seller.py')
    for name in runtime:assert digest(ROOT/name)==plan['source_sha256'][name],name

    import normal_seller,competitive_seller,official_seller
    assert normal_seller.Seller is Seller and official_seller.Seller is Seller
    assert competitive_seller.Seller is CompetitiveSeller and official_seller.CompetitiveSeller is CompetitiveSeller
    harness,_,evaluator,_=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    class RecordedInputs:
        def __init__(self,transcript):
            self.messages=iter({k:v for k,v in turn.items() if k!='from'}
                               for turn in transcript if turn['from']=='buyer')
        def open(self):return next(self.messages)
        def respond(self,message):return next(self.messages)
    replayed=0
    for group,seeds in plan['groups'].items():
        for profile,cls in [('practical_normal',Seller),('practical_competitive',CompetitiveSeller)]:
            scores=[]
            for seed in seeds:
                path=study/f'{group}_{profile}_{seed}.jsonl'
                for line in path.read_text(encoding='utf-8').splitlines():
                    row=json.loads(line)
                    outcome=harness.run_negotiation(cls(store,policy),RecordedInputs(row['transcript']),store,policy,row['id'])
                    assert outcome['transcript']==row['transcript'],(group,profile,seed,row['id'])
                    assert outcome['ended']==row['ended'] and outcome['deal']==row['deal']
                    assert not outcome['violations']
                    assert all(t['round']<=10 for t in outcome['transcript'] if t['from']=='seller')
                    if profile=='practical_normal':assert outcome['ended']!='deadlock'
                    replayed+=1
                    scores.append({k:v for k,v in row.items() if k!='transcript'})
            assert evaluator.summarise(scores)==report['results'][group][profile]['aggregate']
    print('Exact promoted-runtime harness replays:',replayed,flush=True)

    cli_outputs={}
    for name,reference in [('normal','official_results'),('competitive','official_competitive')]:
        output=ROOT/f'outputs/{name}_entry.jsonl'
        command=[sys.executable,'evaluate.py','--seller',f'../../../{name}_seller.py','--no-baseline','--log',str(output)]
        completed=subprocess.run(command,cwd=ROOT/'vendor/official/ps2-selling-to-machines',
                                 env={**os.environ,'PYTHONIOENCODING':'utf-8'},text=True,encoding='utf-8',capture_output=True,check=True)
        (ROOT/f'outputs/{name}_entry.txt').write_text(completed.stdout,encoding='utf-8')
        actual=[json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
        expected=[json.loads(line) for line in (ROOT/f'outputs/{reference}.jsonl').read_text(encoding='utf-8').splitlines()]
        assert actual==expected,name
        cli_outputs[name]=dict(score=evaluator.summarise(actual)['score'],rows=len(actual),
                               transcript_sha256=digest(output),entry_sha256=digest(ROOT/f'{name}_seller.py'))

    original=json.loads((ROOT/'vendor/official/PROVENANCE.json').read_text())
    for name,expected in original['files'].items():assert digest(ROOT/'vendor/official'/name)==expected
    proof=json.loads((ROOT/'outputs/test_provenance.json').read_text())
    require_sources(ROOT,'tests',proof['source_sha256'])
    assert proof['status']=='passed'
    result=dict(status='verified',scope='Source and recorded-replay verification; no model inference calls',
                original_files_verified=len(original['files']),exact_promoted_harness_replays=replayed,
                tests=proof['tests'],entries=cli_outputs,normal_maximum_seller_turns=10,
                competitive_maximum_seller_turns=10,competitive_final_buyer_response_allowed=True,
                competitive_rejection_risk='Can still deadlock; explicit regression retained',
                fresh_public_cases_per_profile=1470,independent_stress_cases_per_profile=960,
                mixed_deadline_stress_cases_per_profile=960,rapid_stress_cases_per_profile=960,
                runtime_sha256={name:digest(ROOT/name) for name in runtime},
                study_plan_sha256=digest(study/'plan.json'),study_report_sha256=digest(study/'results.json'),
                verifier_sha256=digest(Path(__file__)),
                live_model_status='Fresh native Anthropic Haiku5.5 pilot and independent validation/confirmation are retained; see their audits. Costs are usage-derived estimates, under persistent provider cap USD0.05.',
                release_status='Architecture and method updated; old movie/upload archive remain stale and blocked.')
    (ROOT/'outputs/practical_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','exact_promoted_harness_replays','tests','entries')}))


if __name__=='__main__':main()
