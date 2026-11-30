"""Regression coverage for observational prices and uncertain closing decisions."""
import copy
import pytest
from agentx.settlement import Seller,CompetitiveSeller
from agentx.official_benchmark import load_kit


def setup(cls=CompetitiveSeller):
    store={'X':dict(sku='X',name='Shirt',brand='Test',category='apparel',price=1000,cost=500,stock=3)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'apparel':.3})
    return cls(store,policy)


def bid(price,qty=1,kind='counter'):
    return dict(type=kind,items=[dict(sku='X',qty=qty,unit_price=price)],text='')


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_overstock_price_is_observational_and_never_a_binding_acceptance(cls):
    seller=setup(cls);seller.respond(bid(500,kind='request'))
    msg=bid(820,qty=8);original=copy.deepcopy(msg)
    action=seller.respond(msg)
    assert action['type']!='accept'
    assert seller.observations[-1]==(1,820)
    assert seller.basket=={'X':1} and msg==original
    assert all(i['qty']==1 and 750<=i['unit_price']<=1000 for i in action.get('items',[]))


@pytest.mark.parametrize('change',['duplicate','missing','nan','bool_qty','zero_qty','above_list'])
def test_malformed_quantity_observations_are_not_forecast_inputs(change):
    seller=setup();seller.respond(bid(500,kind='request'));seller.turn=2
    msg=bid(820,qty=8)
    if change=='duplicate':msg['items']*=2
    if change=='missing':msg['items']=[]
    if change=='nan':msg['items'][0]['unit_price']=float('nan')
    if change=='bool_qty':msg['items'][0]['qty']=True
    if change=='zero_qty':msg['items'][0]['qty']=0
    if change=='above_list':msg['items'][0]['unit_price']=1001
    assert seller._signal(msg['items']) is None


@pytest.mark.parametrize('cls',[Seller,CompetitiveSeller])
def test_true_stationary_legal_buyer_closes_on_second_seller_turn(cls):
    seller=setup(cls);seller.respond(bid(820,kind='request'))
    assert seller.respond(bid(820))['type']=='accept'
    assert seller.turn==2


def test_single_repeat_after_growth_is_not_immediately_treated_as_saturation():
    seller=setup();seller.basket={'X':1};seller.turn=3
    seller.observations=[(0,800),(1,820),(2,820)]
    assert not seller.take_current_bid(1000)
    seller.observations.append((3,820));seller.turn=4
    assert seller.take_current_bid(1000)


def test_missing_opening_does_not_authorize_repeat_patience():
    seller=setup();seller.basket={'X':1};seller.turn=4
    seller.observations=[(1,800),(2,820),(3,820)]
    assert seller.take_current_bid(1000)


def test_additional_early_settlement_needs_fast_growth_and_feasible_lower_estimate():
    seller=setup();seller.basket={'X':1};seller.turn=3
    seller.observations=[(0,500),(1,650),(2,780)]
    assert seller.horizon_for([(1.,.89,.01,.8)],.5)==3
    assert seller.horizon_for([(1.,.76,.02,.8)],.5)>3


def test_normal_headroom_expires_before_last_offer_and_final_turn_is_terminal():
    seller=setup(Seller);seller.basket={'X':1};seller.turn=7
    seller.observations=[(0,500),(6,700)]
    seller.last_offer=[dict(sku='X',qty=1,unit_price=900)]
    assert seller._offer(750,'test')['items'][0]['unit_price']==895
    seller.turn=9
    assert seller._offer(750,'test')['items'][0]['unit_price']==750
    assert seller.respond(bid(700))['type']=='walk_away'


def test_altered_quantity_gap_no_longer_causes_known_final_quote_deadlock():
    h,b,e,_=load_kit();store,policy=h.load_store(),h.load_policy()
    case=b.make_scenarios(store,policy,210,3350099127)[56]
    rows,_,_=e.run(CompetitiveSeller,[case],b.BUYERS,store,policy,1)
    assert rows[0]['deal'] and not rows[0]['violations'] and not rows[0]['deadlock']
