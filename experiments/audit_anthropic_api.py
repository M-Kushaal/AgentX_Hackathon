"""Audit a completed learned API study using its exact frozen runtime, offline.

Replays retained buyer messages and recorded seller advice, verifies guard
corrections and scores. These are recorded replays, never new inference calls.
"""
import argparse
import collections
import hashlib
import json
import random
import sys
from decimal import Decimal
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study',type=Path)
    args=parser.parse_args()
    study=args.study.resolve()
    plan=json.loads((study/'plan.json').read_text(encoding='utf-8'))
    canonical={k:v for k,v in plan.items() if k!='sha256'}
    assert hashlib.sha256(json.dumps(canonical,sort_keys=True).encode()).hexdigest()==plan['sha256']
    frozen=study/'source_snapshot'
    for name,expected in plan['source_sha256'].items():
        assert hashlib.sha256((frozen/name).read_bytes()).hexdigest()==expected,name
    sys.path.insert(0,str(frozen))
    from agentx.official_benchmark import load_kit
    from agentx.progressive import CompetitiveSeller as ResearchSeller
    from official_seller import CompetitiveSeller, Seller
    CandidateCompetitive=CandidateNormal=PreviousCurrentCompetitive=PreviousCurrentNormal=None
    if "candidate_competitive" in plan["profiles"]:
        from agentx.practical import CompetitiveSeller as CandidateCompetitive,Seller as CandidateNormal
        from agentx.settlement import CompetitiveSeller as PreviousCurrentCompetitive,Seller as PreviousCurrentNormal
    from agentx.llm_seller import IntentSeller
    from agentx.openrouter import ResearchError
    from agentx.agentic_buyers import LLMBuyer
    harness,_,evaluator,reference=load_kit()
    store,policy=harness.load_store(),harness.load_policy()
    report=json.loads((study/'results.json').read_text(encoding='utf-8'))
    finished=report['status'] in ('completed','completed_with_recorded_failure')
    assert report['plan_sha256']==plan['sha256']
    cases={c['id']:c for c in plan['cases']}
    expected={(c,p) for c in cases for p in plan['profiles']}
    complete_rows=[r for r in report['runs'] if r['status']=='completed']
    actual=[(r['case_id'],r['profile']) for r in complete_rows]
    assert len(actual)==len(set(actual)) and set(actual)<=expected
    if finished: assert set(actual)==expected
    calls=[json.loads(line) for line in (study/'calls.jsonl').read_text(encoding='utf-8').splitlines()]
    decisions=[json.loads(line) for path in study.glob('buyer_decisions*.jsonl')
               for line in path.read_text(encoding='utf-8').splitlines()]
    by_call={c['ledger_id']:c for c in calls}
    assert len(by_call)==len(calls)
    by_decision={row['ledger_id']:row for row in decisions}
    assert len(by_decision)==len(decisions)

    class RecordedAdvice:
        def __init__(self, records):self.records=iter(records)
        def chat(self,*args,**kwargs):
            row=next(self.records)
            if row.get('status')=='advice_failed':raise ResearchError('Recorded advice failure')
            return row['advice'],{},row['ledger_id']

    class RecordedBuyer:
        def __init__(self, rows):self.rows=iter(rows)
        def open(self):return next(self.rows)
        def respond(self,message):return next(self.rows)

    allscores=collections.defaultdict(list)
    interventions=0
    for row in complete_rows:
        assert row['status']=='completed'
        case=cases[row['case_id']]
        if row['profile']=='learned_llm_terminal':
            cls=type('RecordedIntent',(IntentSeller,),{'advisor':RecordedAdvice(row['seller_advice'])})
        else:cls={'reference':reference.Seller,'previous_competitive':ResearchSeller,'current_competitive':CompetitiveSeller,'current_normal':Seller,'previous_current_competitive':PreviousCurrentCompetitive,'previous_current_normal':PreviousCurrentNormal,'candidate_competitive':CandidateCompetitive,'candidate_normal':CandidateNormal}[row['profile']]
        incoming=[{k:v for k,v in t.items() if k!='from'} for t in row['outcome']['transcript'] if t['from']=='buyer']
        replay=harness.run_negotiation(cls(store,policy),RecordedBuyer(incoming),store,policy,row['case_id'])
        assert replay==row['outcome'],(row['case_id'],row['profile'],'frozen harness replay differs')
        score=evaluator.score_one(replay,case,store,policy)
        assert score==row['evaluation']
        allscores[row['profile']].append(score)
        guard=LLMBuyer(case,store,random.Random(case['seed']))
        seller_turns=iter(t for t in row['outcome']['transcript'] if t['from']=='seller')
        retained=[by_decision[t['agent_meta']['ledger_id']] for t in incoming]
        for index,decision in enumerate(retained):
            seller_message=None if index==0 else next(seller_turns)
            if seller_message and seller_message.get('type')=='offer':
                guard.basket=[dict(sku=i['sku'],qty=i['qty']) for i in seller_message['items']]
            guard.calls=index+1
            guarded,correction=guard._guard(decision['proposed'],seller_message)
            assert guarded==decision['guarded_message'] and correction==decision['guard_correction']
            raw=json.loads(by_call[decision['ledger_id']]['response']['choices'][0]['message']['content'])
            assert raw==decision['proposed']
            interventions+=bool(correction)
    recomputed={name:evaluator.summarise(rows) for name,rows in allscores.items()}
    if finished: assert recomputed==report['summary']
    cost=sum(Decimal(str(c['response']['usage']['cost'])) for c in calls if c.get('response'))
    for call in calls:
        if call.get('status')!='completed':continue
        native=call['native_response'];usage=native['usage']
        recomputed_cost=(Decimal(usage['input_tokens'])*Decimal('.10')+Decimal(usage['output_tokens'])*Decimal('.50'))/Decimal(1000000)
        assert recomputed_cost==Decimal(call['response']['usage']['cost'])
        assert native['model']=='claude-haiku-5-5' and call['request']['max_tokens']<=256
        assert call['request']['thinking']=={'type':'disabled'}
        assert recomputed_cost<=Decimal(call['reserved_usd'])
        assert not any(usage.get(k,0) for k in ('cache_creation_input_tokens','cache_read_input_tokens'))
        tool=next(b for b in native['content'] if b.get('type')=='tool_use')
        assert tool['input']==call['proposed']
    result=dict(status='verified' if finished else 'verified_partial',scope='Offline recorded replay, no new inference',
                auditor_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                frozen_source_files=len(plan['source_sha256']),runs=len(complete_rows),expected_runs=len(expected),
                actual_model_calls=len(calls),buyer_guard_corrections=interventions,
                failed_attempts=len(report.get('failed_attempts',[]))+sum(r['status']!='completed' for r in report['runs']),
                study_usage_estimated_cost_usd=str(cost),cost_basis='Native usage at documented Haiku5.5 short-prompt rates, not an invoice',summary=recomputed if finished else None,
                sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
                        [study/'plan.json',study/'results.json',study/'calls.jsonl',study/'buyer_decisions.jsonl']})
    (study/'audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('summary','sha256')}))


if __name__=='__main__':main()
