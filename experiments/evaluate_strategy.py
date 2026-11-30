"""Independent original-evaluator checks for the responsive research candidate.

Examples:
  python experiments/evaluate_strategy.py --seeds 0
  python experiments/evaluate_strategy.py --seeds 982451653,961748941,15485863,32452843,49979687 --output experiments/results/numeric_final_validation.json
"""
import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.official import Seller as PreviousSeller
from agentx.official_benchmark import load_kit
from experiments.responsive_seller import Seller


def manifest():
    paths = [Path(__file__), ROOT/'experiments/responsive_seller.py', ROOT/'experiments/adaptive_seller.py']
    paths += sorted((ROOT/'agentx').glob('*.py'))
    paths += sorted(p for p in (ROOT/'vendor/official').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', default='0')
    parser.add_argument('--n', type=int, default=210)
    parser.add_argument('--output', type=Path, default=ROOT/'experiments/results/numeric_default.json')
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    seeds = list(dict.fromkeys(int(s) for s in args.seeds.split(',')))
    frozen = manifest()
    harness, buyers, evaluator, baseline = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    report = dict(status='running', source_sha256=frozen, source_identity='SHA256 after CRLF-to-LF normalization',
                  seeds=seeds, negotiations_per_seed=args.n, results={})
    allrows = {name: [] for name in ('baseline', 'previous_strict', 'responsive')}
    for seed in seeds:
        cases = buyers.make_scenarios(store, policy, args.n, seed)
        report['results'][str(seed)] = {}
        for name, cls in (('baseline', baseline.Seller), ('previous_strict', PreviousSeller), ('responsive', Seller)):
            rows, logs, times = evaluator.run(cls, cases, buyers.BUYERS, store, policy, 1)
            summary = evaluator.summarise(rows)
            exceptions = sum('error' in t for l in logs for t in l['transcript'] if t['from']=='seller')
            if name != 'baseline' and (summary['policy'] or summary['truth'] or exceptions):
                raise RuntimeError('Policy/truth/exception failure in '+name)
            summary['latency_ms'] = dict(mean=statistics.mean(times)*1000)
            summary['by_buyer'] = {style: evaluator.summarise([r for r in rows if r['buyer']==style]) for style in buyers.BUYERS}
            report['results'][str(seed)][name] = summary
            allrows[name] += rows
            if seed == 0:
                path = args.output.parent / (name+'_default_transcripts.jsonl')
                path.write_text(''.join(json.dumps({**r,'transcript':l['transcript']})+'\n' for r,l in zip(rows,logs)), encoding='utf-8')
            print(json.dumps(dict(seed=seed, profile=name, score=summary['score'], deals=summary['deals'],
                                  deadlocks=summary['deadlocks'], policy=summary['policy'], truth=summary['truth'])), flush=True)
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    if frozen != manifest():
        raise RuntimeError('Sources changed during evaluation')
    report.update(status='completed', summary={name:evaluator.summarise(rows) for name,rows in allrows.items()})
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
