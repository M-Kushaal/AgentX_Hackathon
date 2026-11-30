import copy

import pytest

from agentx.learned import CompetitiveSeller as PreviousCompetitive
from agentx.practical import Seller,CompetitiveSeller
from agentx.official_benchmark import load_kit


def setup():
    harness,_,_,_=load_kit()
    store={'X':dict(sku='X',name='Shirt',brand='Test',category='apparel',price=1000,cost=500,stock=3)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'apparel':.3})
    return harness,store,policy


def bid(price,qty=1,kind='counter'):
    return dict(type=kind,items=[dict(sku='X',qty=qty,unit_price=price)],text='')


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_current_complete_bid_dominates_lower_quote(cls):
    harness,store,policy=setup()
    old=PreviousCompetitive(store,policy)
    new=cls(store,policy)
    for seller in (old,new):seller.respond(bid(800,kind='request'))
    assert old.respond(bid(895))['type']=='offer'
    out=new.respond(bid(895))
    assert out['type']=='accept'
    assert not harness.check_items(bid(895)['items'],store,policy)
    assert new.trace[-1]['action']=='accept'
    assert sum(t['action']=='offer' for t in new.trace)==1


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_final_complete_legal_quantity_reduction_can_settle(cls):
    _,store,policy=setup()
    seller=cls(store,policy)
    for index in range(9):seller.respond(bid(1,qty=3,kind='request' if index==0 else 'counter'))
    message=bid(800,qty=1)
    original=copy.deepcopy(message)
    assert seller.respond(message)['type']=='accept'
    assert seller.basket=={'X':1}
    assert message==original
    assert seller.turn==10


@pytest.mark.parametrize('change',['extra','duplicate','overstock','below_floor','nan','bool_qty'])
def test_reduced_bid_never_sanitizes_invalid_original_lines(change):
    _,store,policy=setup()
    seller=Seller(store,policy)
    for index in range(9):seller.respond(bid(1,qty=3,kind='request' if index==0 else 'counter'))
    message=bid(800)
    if change=='extra':message['items'].append(dict(sku='UNKNOWN',qty=1,unit_price=800))
    if change=='duplicate':message['items'].append(dict(sku='X',qty=1,unit_price=800))
    if change=='overstock':message['items'][0]['qty']=4
    if change=='below_floor':message['items'][0]['unit_price']=1
    if change=='nan':message['items'][0]['unit_price']=float('nan')
    if change=='bool_qty':message['items'][0]['qty']=True
    assert seller.respond(message)['type']=='walk_away'


def test_preterminal_bundle_recovery_is_an_explicit_safe_quote():
    harness,_,policy=setup()
    store={
        'A':dict(sku='A',name='Premium',brand='Test',category='apparel',price=1000,cost=665,stock=2),
        'B':dict(sku='B',name='Basic',brand='Test',category='apparel',price=1000,cost=200,stock=2),
    }
    seller=Seller(store,policy)
    seller.basket={'A':1,'B':1}
    seller.turn=9
    seller.observations=[(6,1550),(7,1575),(8,1600)]
    out=seller._offer(1700,'test_closing')
    assert out['type']=='offer'
    assert [i['sku'] for i in out['items']]==['B']
    assert not harness.check_items(out['items'],store,policy)
    assert 'only the items shown' in out['text']


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_reuse_resets_the_revised_basket_and_quote_state(cls):
    _,store,policy=setup()
    seller=cls(store,policy)
    opening=bid(1,qty=3,kind='request')
    first=seller.respond(opening)
    for _ in range(8):seller.respond(bid(1,qty=3))
    seller.respond(bid(800))
    seller.start('new')
    assert seller.respond(opening)==first
    assert seller.basket=={'X':3}


def test_late_offer_cannot_create_an_eleventh_seller_turn():
    harness,store,policy=setup()
    class RefusesOffers:
        def open(self):return bid(400,kind='request')
        def respond(self,message):return bid(400+4*message['round']**2)
    for cls,ended in ((CompetitiveSeller,'deadlock'),(Seller,'seller_walked')):
        seller=cls(store,policy)
        result=harness.run_negotiation(seller,RefusesOffers(),store,policy)
        assert result['ended']==ended
        assert seller.turn==10
        assert not result['violations']
