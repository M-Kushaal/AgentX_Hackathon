"""Prospective source-frozen comparison of autonomous refined strategies.

Uses the unchanged official harness, evaluator and public scenario generator.
Fresh seeds are chosen once, before any result is obtained. These synthetic
stress buyers are not real LLM buyers or the organizers' hidden evaluation.
"""
import hashlib
import argparse
import json
import secrets
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentx.settlement import CompetitiveSeller as PreviousCompetitive, Seller as PreviousTerminal
from agentx.practical import CompetitiveSeller, Seller
from experiments.rapid_buyers import BUYERS as RAPID_BUYERS
from agentx.official_benchmark import load_kit
from experiments.stress_buyers import BUYERS
from experiments.mixed_deadline_buyers import BUYERS as MIXED_BUYERS

DESTINATION = ROOT/'experiments/results/practical_validation'


def sources():
    paths = [Path(__file__), ROOT/'experiments/stress_buyers.py', ROOT/'experiments/mixed_deadline_buyers.py', ROOT/'experiments/rapid_buyers.py', ROOT/'official_seller.py', ROOT/'normal_seller.py', ROOT/'competitive_seller.py']
    paths += sorted((ROOT/'agentx').glob('*.py'))
    paths += sorted(p for p in (ROOT/'vendor/official').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def save(path, value): path.write_text(json.dumps(value,indent=2),encoding='utf-8')


def main():
    global DESTINATION
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=DESTINATION)
    args=parser.parse_args()
    DESTINATION=args.output.resolve()
    DESTINATION.mkdir(parents=True,exist_ok=True)
    if (DESTINATION/'plan.json').exists(): raise RuntimeError('Prospective study already exists; do not overwrite')
    harness, buyers, evaluator, reference = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    plan = dict(status='frozen_before_execution', source_sha256=sources(),
                groups=dict(public_development=[0],assistant_case_set_development=[46197751],
                            fresh_public_validation=[secrets.randbits(32) for _ in range(7)],
                            fresh_eight_style_stress=[secrets.randbits(32) for _ in range(4)],
                            fresh_mixed_deadline_stress=[secrets.randbits(32) for _ in range(4)],
                            fresh_rapid_stress=[secrets.randbits(32) for _ in range(4)]),
                profiles=['reference','previous_terminal','previous_competitive','practical_normal','practical_competitive'],
                selection='Keep public counter prices as observations despite quantity mismatches; allow one quantized repeat only after a valid legal opening; restrict additional early settlement to turns3-4 with at least8% listed growth and a feasible lower ensemble estimate. Broader early cuts, unconditional patience and integer fill rejected. Normal headroom expires before turn9; plateau patience requires earlier observed growth, preserving stationary-buyer closure. Current change: accept a complete legal rising bid within3% of an unchanged quote, and supported explicit cannot-go-above language. Source selected from live pilot failures. This may sacrifice small synthetic margin for closing probability. No tuning on these validation results.',
                limitations='Public synthetic buyers; not fresh paid LLM validation. Competitive final offers may deadlock on rejection.')
    save(DESTINATION/'plan.json',plan)
    for name in plan['source_sha256']:
        target=DESTINATION/'source_snapshot'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/name).read_bytes())
    report = dict(status='running',results={}, source_sha256=plan['source_sha256'])
    profiles = [('reference',reference.Seller),('previous_terminal',PreviousTerminal),
                ('previous_competitive',PreviousCompetitive),('practical_normal',Seller),
                ('practical_competitive',CompetitiveSeller)]
    for group,seeds in plan['groups'].items():
        classes = RAPID_BUYERS if 'rapid' in group else MIXED_BUYERS if 'mixed_deadline' in group else BUYERS if 'stress' in group else buyers.BUYERS
        report['results'][group]={}
        for name,cls in profiles:
            allrows=[]
            for seed in seeds:
                cases=buyers.make_scenarios(store,policy,240 if 'stress' in group else 210,seed,classes)
                rows,logs,_=evaluator.run(cls,cases,classes,store,policy,8)
                summary=evaluator.summarise(rows)
                errors=sum('error' in turn for log in logs for turn in log['transcript'] if turn['from']=='seller')
                if name!='reference' and (summary['policy'] or summary['truth'] or errors):
                    raise RuntimeError(f'Invalid strategy: {group}/{name}/{seed}')
                if (name.endswith('terminal') or name.endswith('normal')) and summary['deadlocks']:
                    raise RuntimeError('Mandatory-terminal seller deadlocked')
                allrows += rows
                path=DESTINATION/f'{group}_{name}_{seed}.jsonl'
                path.write_text(''.join(json.dumps({**r,'transcript':log['transcript']})+'\n' for r,log in zip(rows,logs)),encoding='utf-8')
                report['results'][group].setdefault(name,dict(per_seed={} ))['per_seed'][str(seed)] = summary
            result=report['results'][group][name]
            result['aggregate']=evaluator.summarise(allrows)
            result['by_style']={kind:evaluator.summarise([r for r in allrows if r['buyer']==kind]) for kind in classes}
            save(DESTINATION/'results.json',report)
            print(json.dumps(dict(group=group,profile=name,**{k:result['aggregate'][k] for k in ('score','deals','n','policy','truth','deadlocks')})),flush=True)
    if sources()!=plan['source_sha256']: raise RuntimeError('Sources changed while validating')
    report['status']='completed'
    report['file_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DESTINATION.glob('*.jsonl')}
    save(DESTINATION/'results.json',report)


if __name__=='__main__': main()
