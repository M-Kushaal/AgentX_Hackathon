"""Replay recorded official buyer inputs through the actual recommended seller."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentx.official import Seller
from agentx.official_benchmark import load_kit
from agentx.evidence import source_hashes


def replay_case(case_id='neg-001'):
    harness,_,_,_=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    rows=[json.loads(line) for line in (ROOT/'outputs/official_strict_replay.jsonl').read_text(encoding='utf-8').splitlines()]
    original=next(row for row in rows if row['id']==case_id)
    inputs=[{key:value for key,value in turn.items() if key not in ('from','round','agent_meta')}
            for turn in original['transcript'] if turn['from']=='buyer']
    class RecordedInputs:
        def __init__(self): self.messages=iter(inputs)
        def open(self): return next(self.messages)
        def respond(self,message): return next(self.messages)
    actual=harness.run_negotiation(Seller(store,policy),RecordedInputs(),store,policy,case_id)
    def actions(row):
        return [{key:turn[key] for key in ('from','type','items','text') if key in turn} for turn in row['transcript']]
    if actual['violations'] or actions(actual)!=actions(original) or actual['deal']!=original['deal']:
        raise ValueError('Actual seller output differs from the saved official case')
    return dict(method='Recorded buyer inputs replayed through actual strict Seller and original harness',
                source_sha256=source_hashes(ROOT,'benchmark'),outcome=actual)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',default='neg-001')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=replay_case(args.case)
    if args.output:
        args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Recorded buyer inputs; actual strict Seller / original harness / '+args.case)
    for turn in result['outcome']['transcript']:
        prices='; '.join(f"{i['sku']} x{i['qty']} @ INR {i['unit_price']}" for i in turn.get('items',[]))
        print(f"Round {turn['round']} {turn['from']:6} {turn['type']:8} {prices}")
    print('Outcome: '+result['outcome']['ended'])
    print('Total INR '+str(sum(i['qty']*i['unit_price'] for i in result['outcome']['deal'] or [])))


if __name__=='__main__': main()
