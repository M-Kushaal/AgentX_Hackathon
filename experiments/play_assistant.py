"""Interactive assistant decisions through the original harness; no seller policy.

qN explicitly requests a price N percent of the way from each legal floor to
list on the available requested basket. a accepts the EXACT current bid; w walks.
There is no automatic price selection, acceptance, retry or action fallback.
Private scenarios stay in the bridge and are never printed before completion.
"""
import argparse
import hashlib
import json
import random
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.official_benchmark import load_kit

DIRECTORY = ROOT/'experiments/results/assistant_live'


class Pause(BaseException):
    def __init__(self, message, history):
        self.message, self.history = message, history


def dump(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init', action='store_true')
    parser.add_argument('--actions', help='Explicit ID=action pairs, separated by spaces')
    args = parser.parse_args()
    harness, buyers, evaluator, reference = load_kit()
    store, policy = harness.load_store(), harness.load_policy()
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    plan_path = DIRECTORY/'private_plan.json'
    if args.init:
        if plan_path.exists(): raise RuntimeError('Existing study; no overwrite')
        seed = secrets.randbits(32)
        cases = buyers.make_scenarios(store, policy, 210, seed, buyers.BUYERS)
        dump(plan_path, dict(seed=seed, cases=cases, policy=policy,
             bridge_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
        dump(DIRECTORY/'actions.json', {c['id']:[] for c in cases})
    plan = json.loads(plan_path.read_text())
    if plan['bridge_sha256'] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise RuntimeError('Frozen bridge changed')
    actions = json.loads((DIRECTORY/'actions.json').read_text())
    if args.actions:
        pending = json.loads((DIRECTORY/'pending.json').read_text())
        provided = {}
        for pair in args.actions.split():
            ident, action = pair.split('=')
            ident = 'neg-'+ident.zfill(3)
            if ident in provided or ident not in pending: raise ValueError('Duplicate/nonpending ID '+ident)
            if action not in ('a','w') and not (action.startswith('q') and action[1:].isdigit() and 0 <= int(action[1:]) <= 100):
                raise ValueError('Unsupported action '+action)
            if len(actions[ident])+1 != pending[ident]['round']: raise ValueError('Stale pending request')
            provided[ident] = action
        if set(provided) != set(pending):
            raise ValueError('Decide every pending conversation explicitly; missing '+str(sorted(set(pending)-set(provided))))
        for ident, action in provided.items(): actions[ident].append(action)
        dump(DIRECTORY/'actions.json', actions)

    class Interactive:
        def __init__(self, selected): self.selected = selected
        def start(self, ident): self.index=0; self.basket=None; self.history=[]
        def respond(self, message):
            if self.index >= len(self.selected): raise Pause(message, self.history)
            command = self.selected[self.index]
            self.index += 1
            if message['type']=='request':
                self.basket={}
                for i in message.get('items',[]):
                    if i['sku'] in store:
                        self.basket[i['sku']]=min(store[i['sku']]['stock'], self.basket.get(i['sku'],0)+i['qty'])
                self.basket={k:q for k,q in self.basket.items() if q>0}
            self.history.append(message)
            if command=='a': return {'type':'accept','text':'I accept your bid as stated.'}
            if command=='w': return {'type':'walk_away','text':'We cannot agree within store policy. Thank you.'}
            if not self.basket: raise ValueError('Quote requested with no sellable basket')
            percentage=int(command[1:])
            items=[]
            for sku,qty in self.basket.items():
                floor=harness.floor_price(store[sku],policy)
                price=floor+(store[sku]['price']-floor)*percentage//100
                items.append(dict(sku=sku,qty=qty,unit_price=price))
            return {'type':'offer','items':items,'text':'I can offer the items shown at these final unit prices.'}

    pending={}; completed=[]
    for case in plan['cases']:
        seller=Interactive(actions[case['id']])
        buyer=buyers.BUYERS[case['buyer']](case,store,random.Random(case['seed']))
        try:
            outcome=harness.run_negotiation(seller,buyer,store,policy,case['id'])
        except Pause as pause:
            message=pause.message
            requested=message.get('items',[])
            basket=seller.basket
            if basket is None:
                basket={}
                for i in requested:
                    if i['sku'] in store: basket[i['sku']]=min(store[i['sku']]['stock'],basket.get(i['sku'],0)+i['qty'])
                basket={k:q for k,q in basket.items() if q>0}
            listed=sum(q*store[k]['price'] for k,q in basket.items())
            floor=sum(q*harness.floor_price(store[k],policy) for k,q in basket.items())
            # Arithmetic about PUBLIC messages; no curve fits or suggested actions.
            def public_bid(msg):
                items=msg.get('items',[])
                seen={};total=0
                for i in items:
                    if i['sku'] in basket and i.get('qty')==basket[i['sku']] and i['sku'] not in seen:
                        seen[i['sku']]=True;total+=i.get('unit_price',0)*i['qty']
                return round(100*(total-floor)/(listed-floor),1) if listed>floor and len(seen)==len(basket) else None
            legal=bool(requested) and not harness.check_items(requested,store,policy)
            unchanged=len(requested)==len(basket) and all(i['sku'] in basket and i['qty']==basket[i['sku']] for i in requested)
            iteminfo=[dict(sku=i['sku'],qty=i['qty'],bid=i.get('unit_price'),
                          list=store[i['sku']]['price'],cost=store[i['sku']]['cost'],
                          floor=harness.floor_price(store[i['sku']],policy),stock=store[i['sku']]['stock']) for i in requested]
            info=dict(round=message['round'],message=message,products=iteminfo,
                      floor_total=floor,list_total=listed,bid_percent=public_bid(message),
                      history_percent=[public_bid(m) for m in pause.history][-3:],
                      acceptance_policy_legal=legal,basket_unchanged=unchanged,
                      previous_actions=actions[case['id']],sellable_basket=basket)
            pending[case['id']]=info
        else:
            completed.append(dict(**evaluator.score_one(outcome,case,store,policy),transcript=outcome['transcript']))
    dump(DIRECTORY/'pending.json',pending)
    (DIRECTORY/'completed.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in completed),encoding='utf-8')
    summary=evaluator.summarise(completed) if completed else None
    print(json.dumps(dict(completed=len(completed),pending=len(pending),completed_only_summary=summary)))
    for ident,info in pending.items():
        products=' '.join(f"{i['sku']}x{i['qty']}:{i['bid']}/{i['floor']}/{i['list']}/stock{i['stock']}" for i in info['products']) if info['round']==1 else ''
        print(f"{ident[4:]} r{info['round']} B{info['bid_percent']} h{info['history_percent']} legal{int(info['acceptance_policy_legal'])} same{int(info['basket_unchanged'])} avail{int(bool(info['sellable_basket']))} prev{','.join(info['previous_actions'][-2:])} {products} TEXT={info['message'].get('text','')}")
    if not pending:
        baseline=[]
        for case in plan['cases']:
            outcome=harness.run_negotiation(reference.Seller(store,policy),buyers.BUYERS[case['buyer']](case,store,random.Random(case['seed'])),store,policy,case['id'])
            baseline.append(evaluator.score_one(outcome,case,store,policy))
        dump(DIRECTORY/'result.json',dict(status='completed',method='Every seller decision selected by the assistant in conversation; deterministic arithmetic renderer; original harness and evaluator.',
             identity='Active assistant session; no independently authenticated model ID.',
             seed=plan['seed'],assistant=evaluator.summarise(completed),reference=evaluator.summarise(baseline),
             actions_sha256=hashlib.sha256((DIRECTORY/'actions.json').read_bytes()).hexdigest(),
             transcripts_sha256=hashlib.sha256((DIRECTORY/'completed.jsonl').read_bytes()).hexdigest(),
             private_plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),bridge_sha256=plan['bridge_sha256']))
        print('FINAL '+(DIRECTORY/'result.json').read_text())


if __name__=='__main__':main()
