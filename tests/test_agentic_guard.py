import random

import pytest

from agentx.agentic_buyers import LLMBuyer
from agentx.official_benchmark import load_kit


@pytest.fixture
def buyer():
    harness, _, _, _ = load_kit()
    scenario = dict(id="guard", items=[dict(sku="S004", qty=1)], reservation=.8,
                    deadline=10, anchor=.5, exponent=1, stubborn=True, seed=5)
    agent = LLMBuyer(scenario, harness.load_store(), random.Random(5))
    agent.calls = 1
    return agent


def priced(price=800):
    return dict(sku="S004", qty=1, unit_price=price)


@pytest.mark.parametrize("price", [True, float("nan"), float("inf"), 10**1000])
def test_model_bad_money_is_corrected_without_crash(buyer, price):
    out, correction = buyer._guard(dict(type="request", items=[priced(price)]), None)
    assert correction
    assert buyer.total(out["items"]) <= buyer.s["reservation"] * buyer.listed(out["items"])


def test_private_budget_cannot_be_waived_by_model(buyer):
    out, correction = buyer._guard(dict(type="accept"), dict(type="offer", items=[priced(1000)]))
    assert correction and out["type"] != "accept"


def test_valid_accept_is_model_decision_without_correction(buyer):
    out, correction = buyer._guard(dict(type="accept", text="Deal"), dict(type="offer", items=[priced(800)]))
    assert out == dict(type="accept", text="Deal") and correction is None


def test_duplicate_quote_does_not_expand_private_budget(buyer):
    out, correction = buyer._guard(dict(type="accept"), dict(type="offer", items=[priced(800), priced(800)]))
    assert correction and out["type"] != "accept"


@pytest.mark.parametrize("sku", [[], {}, ["S004"], None, True, 4])
def test_untrusted_sku_types_are_corrected_without_crash(buyer, sku):
    for proposed in (dict(type="request", items=[dict(sku=sku, qty=1, unit_price=500)]),
                     dict(type="accept")):
        seller = dict(type="offer", items=[dict(sku=sku, qty=1, unit_price=500)])
        out, correction = buyer._guard(proposed, seller)
        assert correction and out["type"] == "request"
        assert buyer.total(out["items"]) <= buyer.s["reservation"] * buyer.listed(out["items"])
