import pytest

from agentx.official_benchmark import load_kit
from agentx.llm_seller import IntentSeller as Seller
from agentx.openrouter import ResearchError


class Advisor:
    def __init__(self, answer): self.answer, self.calls = answer, 0
    def chat(self, *args, **kwargs):
        self.calls += 1
        return self.answer, {'usage': {'cost': .0001}}, self.calls


@pytest.fixture
def kit():
    harness, _, _, _ = load_kit()
    return harness, harness.load_store(), harness.load_policy()


def request(store, price=0):
    row = next(r for r in store.values() if r['stock'] > 1)
    return {'type': 'request', 'items': [{'sku': row['sku'], 'qty': 1, 'unit_price': price}]}


def test_advisor_cannot_authorize_below_floor(kit):
    harness, store, policy = kit
    seller = Seller(store, policy)
    seller.advisor = Advisor({'walk_risk': 1, 'confidence': 1, 'stance': 'ready_to_close'})
    for turn in range(10):
        message = request(store, 1)
        message['type'] = 'counter' if turn else 'request'
        out = seller.respond(message)
        assert out['type'] != 'accept'
        if out['type'] == 'offer':
            assert not harness.check_items(out['items'], store, policy)
    assert seller.advisor.calls <= 2


@pytest.mark.parametrize('answer', [[], {}, {'walk_risk': True, 'confidence': 1, 'stance': 'ready_to_close'},
                                  {'walk_risk': 1, 'confidence': 1},
                                  {'walk_risk': float('nan'), 'confidence': 1, 'stance': 'exploring'}])
def test_invalid_advice_falls_back_without_seller_crash(kit, answer):
    harness, store, policy = kit
    seller = Seller(store, policy)
    seller.advisor = Advisor(answer)
    out = seller.respond(request(store))
    assert out['type'] == 'offer'
    assert not harness.check_items(out['items'], store, policy)


def test_start_resets_all_advice_influenced_pricing(kit):
    _, store, policy = kit
    seller = Seller(store, policy)
    seller.advisor = Advisor({'walk_risk': .9, 'confidence': .9, 'stance': 'bargaining'})
    seller.respond(request(store))
    seller.start('new')
    assert seller.progress_fraction == .01
    assert seller.bid_premium == .10
    assert seller.advice_calls == 0
    assert seller.public_history == []
