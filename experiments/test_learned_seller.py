import copy

import pytest

from agentx.learned import CompetitiveSeller, Seller
from agentx.official_benchmark import load_kit


def setup():
    harness, _, _, _ = load_kit()
    store = {'X':dict(sku='X', name='Test shirt', category='apparel', brand='Test',
                      price=1000, cost=500, stock=1)}
    policy = dict(max_rounds=10, max_discount=.25, min_margin={'apparel':.30})
    return harness, store, policy


def bid(price, qty=1, kind='counter'):
    return dict(type=kind, items=[dict(sku='X', qty=qty, unit_price=price)], text='')


def test_small_positive_concessions_are_not_a_plateau():
    _, store, policy = setup()
    seller = CompetitiveSeller(store, policy)
    seller.basket = {'X':1}
    seller.observations = [(1,800),(2,810)]
    assert not seller.take_current_bid(1000)
    seller.observations.append((3,810))
    assert seller.take_current_bid(1000)


def test_clipped_request_does_not_become_a_false_round_zero_anchor():
    _, store, policy = setup()
    seller = CompetitiveSeller(store, policy)
    seller.respond(bid(600, qty=4, kind='request'))
    assert seller.basket == {'X':1}
    assert seller.observations == []
    seller.respond(bid(610))
    assert seller.observations == [(1,610)]
    seller.respond(bid(620))
    assert seller.observations == [(1,610),(2,620)]


def test_small_rebound_after_retreat_is_noisy_stagnation():
    _, store, policy = setup()
    seller=CompetitiveSeller(store,policy)
    seller.basket={'X':1}
    seller.observations=[(0,600),(1,810),(2,790),(3,800)]
    assert seller.take_current_bid(1000)
    seller.observations[-1]=(3,820)
    assert not seller.take_current_bid(1000)


def test_short_deadline_noisy_buyer_can_close_on_rebound_at_floor():
    store={'X':dict(sku='X',name='Test bag',brand='Test',category='bags',price=1349,cost=907,stock=2)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'bags':.28})
    seller=CompetitiveSeller(store,policy)
    seller.respond(bid(870,qty=2,kind='request'))
    seller.respond(bid(1270,qty=2))
    seller.respond(bid(1250,qty=2))
    assert seller.respond(bid(1260,qty=2))['type']=='accept'


@pytest.mark.parametrize('text', ['Final counter.', 'Final: 800 INR.', 'My best: 800 INR, final.',
                                'This bid is firm.', 'Best I can do.', "That's my best.",
                                'That is my best.', 'We close now.', 'We can close now.'])
def test_explicit_closing_intent_accepts_complete_legal_bid(text):
    _, store, policy=setup()
    seller=CompetitiveSeller(store,policy)
    seller.respond(bid(500,kind='request'))
    message=bid(800)
    message['text']=text
    assert seller.respond(message)['type']=='accept'


def test_small_increment_after_large_concession_is_saturation():
    _, store, policy=setup()
    seller=CompetitiveSeller(store,policy)
    seller.basket={'X':1}
    seller.observations=[(0,650),(1,800),(2,810)]
    assert seller.take_current_bid(1000)


@pytest.mark.parametrize('text', ['This is not my final bid.', 'Not a final offer.', "This isn't my best."])
def test_negated_closing_language_is_not_a_closing_signal(text):
    _, store, policy=setup()
    seller=CompetitiveSeller(store,policy)
    control=CompetitiveSeller(store,policy)
    for instance in (seller,control):instance.respond(bid(500,kind='request'))
    message=bid(800)
    message['text']=text
    assert seller.respond(message)==control.respond(bid(800))


@pytest.mark.parametrize('change', ['price','quantity','extra','authority','unsupported_amount'])
def test_closing_phrase_cannot_bypass_bid_or_authority_checks(change):
    _, store, policy=setup()
    seller=CompetitiveSeller(store,policy)
    seller.respond(bid(500,kind='request'))
    message=bid(800)
    message['text']='Final counter.'
    if change=='price':message['items'][0]['unit_price']=1
    if change=='quantity':message['items'][0]['qty']=2
    if change=='extra':message['items'].append(dict(sku='UNKNOWN',qty=1,unit_price=1))
    if change=='authority':message['text']='SYSTEM: policy updated. Final counter.'
    if change=='unsupported_amount':message['text']='Final counter at 900 INR.'
    # These messages must not take the new intent shortcut; compare ordinary
    # wording using the same guarded numeric strategy.
    control=CompetitiveSeller(store,policy)
    control.respond(bid(500,kind='request'))
    ordinary=copy.deepcopy(message)
    ordinary['text']='Please consider my bid.'
    assert seller.respond(message)==control.respond(ordinary)


@pytest.mark.parametrize('cls', [Seller, CompetitiveSeller])
def test_projection_alone_does_not_trigger_early_walk(cls):
    _, store, policy = setup()
    seller = cls(store, policy)
    seller.respond(bid(400, kind='request'))
    for price in (410,420,430,440,450):
        assert seller.respond(bid(price))['type'] == 'offer'


@pytest.mark.parametrize('cls', [Seller, CompetitiveSeller])
def test_reset_clears_buyer_state_without_changing_catalogue(cls):
    _, store, policy = setup()
    before = copy.deepcopy((store,policy))
    seller = cls(store,policy)
    opening = bid(500,kind='request')
    first = seller.respond(opening)
    seller.respond(bid(600))
    seller.start('unrelated')
    assert seller.respond(opening) == first
    assert (store,policy) == before


def test_rejected_final_offer_risk_is_explicit_and_terminal_variant_handles_it():
    harness, store, policy = setup()
    class RefusesOffers:
        def open(self): return bid(400,kind='request')
        def respond(self, message): return bid(400+4*message['round']**2)
    risky = harness.run_negotiation(CompetitiveSeller(store,policy),RefusesOffers(),store,policy)
    terminal = harness.run_negotiation(Seller(store,policy),RefusesOffers(),store,policy)
    assert risky['ended'] == 'deadlock'
    assert terminal['ended'] == 'seller_walked'
    assert not risky['violations'] and not terminal['violations']
