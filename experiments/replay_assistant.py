"""Exact recorded replay of assistant-selected actions; not fresh LLM inference.

Run evaluate.py with the seed in assistant_live/result.json. Unexpected incoming
buyer messages or IDs fail loudly. No fallback negotiation strategy exists.
"""
import copy
import json
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent/'results/assistant_live'


class Seller:
    def __init__(self, store, policy):
        self.recorded = {}
        for line in (DIRECTORY/'completed.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            pairs=[]
            previous=None
            for message in row['transcript']:
                if message['from']=='buyer':
                    previous={k:v for k,v in message.items() if k!='from'}
                else:
                    action={k:v for k,v in message.items() if k not in ('from','round','violations')}
                    pairs.append((previous,action))
            self.recorded[row['id']]=pairs

    def start(self, negotiation_id):
        self.pairs=self.recorded[negotiation_id]
        self.index=0

    def respond(self, message):
        expected,action=self.pairs[self.index]
        if message!=expected:
            raise RuntimeError('Incoming message differs from the original assistant session')
        self.index+=1
        return copy.deepcopy(action)
