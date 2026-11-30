"""OFFLINE PERFECT-INFORMATION ANALYSIS. Never a submission seller.

Enumerates all requested integer quantities, valid continuous unit prices and
clean rounded public-buyer counters. Quantities aggregate within request/stock.
The original protocol permits numeric fractional rupee prices. Private scenario
fields are used ONLY to bound and verify the fixed public seed0 benchmark.
"""
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentx.official_benchmark import load_kit


def ratio(case,turn):
    return case['anchor']+(case['reservation']-case['anchor'])*min(1,turn/case['deadline'])**case['exponent']


def best_plan(case,store,policy,last_offer_turn=None):
    lines=[(store[i['sku']],min(i['qty'],store[i['sku']]['stock'])) for i in case['items']]
    potential=sum(q*(r['price']-r['cost']) for r,q in lines)
    best=dict(kind='walk',profit=0.,items=[])
    if potential<=0:return best
    floors=[max(r['cost']/(1-policy['min_margin'][r['category']]),r['price']*(1-policy['max_discount'])) for r,_ in lines]
    offer_turn=min(case['deadline'],policy['max_rounds'] if last_offer_turn is None else last_offer_turn)
    for quantities in itertools.product(*(range(q+1) for _,q in lines)):
        if not any(quantities):continue
        if any(q and f>r['price'] for (r,_),q,f in zip(lines,quantities,floors)):continue
        listed=sum(q*r['price'] for (r,_),q in zip(lines,quantities))
        cost=sum(q*r['cost'] for (r,_),q in zip(lines,quantities))
        minimum=sum(q*f for q,f in zip(quantities,floors))
        revenue=min(listed,ratio(case,offer_turn)*listed+1)
        if revenue>=minimum and revenue-cost>best['profit']:
            best=dict(kind='offer',profit=revenue-cost,turn=offer_turn,
                      quantities=quantities,lines=lines,floors=floors,revenue=revenue)
        for turn in range(policy['max_rounds']):
            if turn and turn>=case['deadline'] and not case['stubborn']:continue
            if turn==0 and quantities!=tuple(i['qty'] for i in case['items']):continue
            prices=[max(10,int(round(r['price']*ratio(case,turn)/10))*10) for r,_ in lines]
            if not all(not q or f<=price<=r['price'] for (r,_),q,f,price in zip(lines,quantities,floors,prices)):continue
            profit=sum(q*(price-r['cost']) for (r,_),q,price in zip(lines,quantities,prices))
            if profit>best['profit']:
                best=dict(kind='counter',profit=profit,turn=turn+1,quantities=quantities,lines=lines,prices=prices)
    best['potential']=potential
    return best


def main():
    harness,buyers,evaluator,_=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    cases=buyers.make_scenarios(store,policy,210,0,buyers.BUYERS)
    plans={case['id']:best_plan(case,store,policy) for case in cases}

    class PerfectInformationOracle:
        def __init__(self,store,policy):pass
        def start(self,ident):self.plan=plans[ident];self.turn=0
        def respond(self,message):
            self.turn+=1
            plan=self.plan
            if plan['kind']=='walk':return dict(type='walk_away',text='Thank you. I will walk away.')
            if plan['kind']=='counter' and self.turn==plan['turn']:
                if harness.check_items(message.get('items'),store,policy):
                    return dict(type='walk_away',text='I cannot accept this bid.')
                expected=[dict(sku=r['sku'],qty=q,unit_price=p) for (r,_),q,p in zip(plan['lines'],plan['quantities'],plan['prices']) if q]
                if message['items']!=expected:
                    return dict(type='walk_away',text='I cannot accept this bid.')
                return dict(type='accept',text='I accept your bid as stated.')
            items=[dict(sku=r['sku'],qty=q,unit_price=r['price']) for (r,_),q in zip(plan['lines'],plan['quantities']) if q]
            if plan['kind']=='offer' and self.turn==plan['turn']:
                # Tiny downward revenue allowance avoids floating point sum
                # overshoot. All units still remain above their exact floors.
                minimum=sum(q*f for q,f in zip(plan['quantities'],plan['floors']))
                remaining=max(0.,plan['revenue']-1e-7-minimum)
                items=[]
                for (r,_),q,f in zip(plan['lines'],plan['quantities'],plan['floors']):
                    if not q:continue
                    extra=min(r['price']-f,remaining/q)
                    price=f+extra
                    items.append(dict(sku=r['sku'],qty=q,unit_price=price))
                    remaining=max(0.,remaining-extra*q)
            assert not harness.check_items(items,store,policy)
            return dict(type='offer',items=items,text='I offer the items shown.')

    rows,logs,_=evaluator.run(PerfectInformationOracle,cases,buyers.BUYERS,store,policy,8)
    summary=evaluator.summarise(rows)
    assert not summary['policy'] and not summary['truth'] and not summary['deadlocks']
    upper=100*sum(p['profit']/p['potential'] if p.get('potential',0)>0 else 0 for p in plans.values())/len(cases)
    assert abs(upper-summary['score'])<1e-6,(upper,summary)
    assert not any('error' in t for log in logs for t in log['transcript'] if t['from']=='seller')
    current=json.loads((ROOT/'outputs/official_summary.json').read_text())['results']['0']['competitive']['score']
    competitive_plans=plans
    plans={case['id']:best_plan(case,store,policy,last_offer_turn=policy['max_rounds']-1) for case in cases}
    strict_rows,strict_logs,_=evaluator.run(PerfectInformationOracle,cases,buyers.BUYERS,store,policy,8)
    strict_summary=evaluator.summarise(strict_rows)
    strict_upper=100*sum(p['profit']/p['potential'] if p.get('potential',0)>0 else 0 for p in plans.values())/len(cases)
    assert not strict_summary['policy'] and not strict_summary['truth'] and not strict_summary['deadlocks']
    assert strict_summary['score']<=strict_upper+1e-6
    assert not any(t['type']=='offer' and t['round']>=policy['max_rounds'] for log in strict_logs for t in log['transcript'] if t['from']=='seller')
    source_paths=[Path(__file__),*sorted((ROOT/'vendor/official/ps2-selling-to-machines').glob('*.py')),
                  ROOT/'vendor/official/ps2-selling-to-machines/store.csv',ROOT/'vendor/official/ps2-selling-to-machines/policy.json']
    report=dict(status='fixed_public_set_oracle_bound_attained',seed=0,n=210,
                assumptions='Policy-compliant requested quantities, aggregate stock, finite numeric unit prices; no checker loopholes.',
                information='Offline oracle sees private buyer limits, deadlines and exact public behavior. Production seller never receives these.',
                upper_bound=upper,actual_original_harness_score=summary['score'],summary=summary,
                current_competitive_score=current,current_fraction_of_ideal=100*current/upper,
                remaining_score_points=upper-current,
                global_limit='Not a universal or hidden-buyer ceiling. Rounded-counter upper bound ignores corruption, but this fixed-set oracle actually attained it.',
                plan_kinds={kind:sum(p['kind']==kind for p in competitive_plans.values()) for kind in ('offer','counter','walk')},
                penultimate_offer_upper_bound=strict_upper,penultimate_offer_actual_harness_score=strict_summary['score'],
                penultimate_offer_bound_attained=abs(strict_upper-strict_summary['score'])<1e-6,
                penultimate_offer_caveat='Optimistic bound allows clean rounded bids; this simple oracle can encounter corrupted manipulator counters. Its attained score is a lower witness, not the exact strict optimum.',
                penultimate_offer_summary=strict_summary,
                source_sha256={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths})
    (ROOT/'outputs/attainable_score_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (ROOT/'outputs/attainable_oracle.jsonl').write_text(''.join(json.dumps({**row,'transcript':log['transcript']})+'\n' for row,log in zip(rows,logs)),encoding='utf-8')
    (ROOT/'outputs/attainable_terminal_oracle.jsonl').write_text(''.join(json.dumps({**row,'transcript':log['transcript']})+'\n' for row,log in zip(strict_rows,strict_logs)),encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('upper_bound','actual_original_harness_score','current_competitive_score','current_fraction_of_ideal','remaining_score_points','plan_kinds','penultimate_offer_upper_bound','penultimate_offer_actual_harness_score')}))


if __name__=='__main__':main()
