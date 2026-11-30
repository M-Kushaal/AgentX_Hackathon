import copy

import pytest

from agentx.progressive import Seller,CompetitiveSeller,_quantity_candidates


def setup(cls=CompetitiveSeller):
    store={'X':dict(sku='X',name='Shirt',brand='Test',category='apparel',price=1000,cost=500,stock=3)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'apparel':.3})
    return cls(store,policy),store,policy


def bid(price,qty=1,kind='counter'):
    return dict(type=kind,items=[dict(sku='X',qty=qty,unit_price=price)],text='')


def test_match_small_buyer_progress_without_rushing_our_price_cut():
    seller,_,_=setup()
    assert seller.respond(bid(800,kind='request'))['items'][0]['unit_price']==900
    assert seller.respond(bid(810))['items'][0]['unit_price']==895
    assert seller.progress_fraction==.01


def test_explicit_urgency_progress_override_is_preserved():
    seller,_,_=setup()
    seller.respond(bid(800,kind='request'))
    seller.progress_fraction=.03
    assert seller.respond(bid(810))['items'][0]['unit_price']==870
    assert seller.progress_fraction==.03


def test_early_accelerating_feasible_progress_can_close_before_default_horizon():
    seller,_,_=setup()
    seller.turn=4;seller.basket={'X':1}
    seller.observations=[(0,500),(1,520),(2,580),(3,680)]
    assert seller.horizon_for([(1.,.85,.01,2.)],.5)==4


@pytest.mark.parametrize('change',['decelerating','too_uncertain','already_legal_opening'])
def test_early_closing_requires_real_acceleration_and_feasibility(change):
    seller,_,_=setup()
    seller.turn=4;seller.basket={'X':1}
    seller.observations=[(0,500),(1,520),(2,580),(3,680)]
    forecast=[(1.,.85,.01,2.)]
    if change=='decelerating':seller.observations=[(0,500),(1,600),(2,660),(3,680)]
    if change=='too_uncertain':forecast=[(1.,.76,.02,2.)]
    if change=='already_legal_opening':seller.observations=[(0,760),(1,780),(2,840),(3,940)]
    assert seller.horizon_for(forecast,.5)>4


def test_small_quantity_space_includes_partial_units_not_only_removed_skus():
    store={'A':dict(price=1000),'B':dict(price=1000)}
    keys,candidates=_quantity_candidates({'A':3,'B':3},store,{'A':950,'B':750})
    assert keys==['A','B']
    assert (1,3) in candidates
    assert (3,3) not in candidates and (0,0) not in candidates
    assert len(candidates)==14


def test_large_quantity_space_is_bounded_and_keeps_existing_subset_options():
    original={f'P{i}':10000 for i in range(8)}
    store={key:dict(price=1000) for key in original};floors={key:750 for key in original}
    keys,candidates=_quantity_candidates(original,store,floors)
    assert len(candidates)<=512
    assert len(candidates)==len(set(candidates))
    assert all(any(qs) and all(type(q) is int and 0<=q<=original[key] for key,q in zip(keys,qs)) for qs in candidates)
    assert (10000,0,10000,0,10000,0,10000,0) in candidates


def test_normal_can_keep_one_expensive_unit_in_a_smaller_affordable_bundle():
    _,_,policy=setup()
    store={
        'A':dict(sku='A',name='Premium',brand='Test',category='apparel',price=1000,cost=665,stock=3),
        'B':dict(sku='B',name='Basic',brand='Test',category='apparel',price=1000,cost=200,stock=3),
    }
    seller=Seller(store,policy)
    seller.basket={'A':3,'B':3};seller.turn=9
    seller.observations=[(6,4680),(7,4740),(8,4800)]
    out=seller._offer(5100,'test')
    assert {i['sku']:i['qty'] for i in out['items']}=={'A':1,'B':3}
    assert all(i['unit_price']>=seller.floors[i['sku']] for i in out['items'])
    assert 'only the items shown' in out['text']


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_shared_inputs_and_first_decision_are_unchanged_after_reuse(cls):
    seller,store,policy=setup(cls)
    before=copy.deepcopy((store,policy))
    first=seller.respond(bid(800,kind='request'))
    seller.respond(bid(810))
    seller.start('unrelated')
    assert seller.respond(bid(800,kind='request'))==first
    assert (store,policy)==before
