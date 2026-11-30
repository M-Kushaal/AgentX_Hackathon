"""Generated catalogues exercise rounding independently of the sample fixture."""
import random
from decimal import Decimal

from agentx.benchmark import audit
from agentx.seller import Seller, floor_price


def test_one_thousand_generated_catalogues():
    rng = random.Random(8117)
    for index in range(1000):
        price = rng.randint(1, 10**8)
        cost = rng.randint(0, price)
        margin = Decimal(rng.randrange(90)) / 100
        discount = Decimal(rng.randrange(90)) / 100
        policy = dict(min_margin={"random": str(margin)}, max_discount=str(discount))
        products = [dict(product_id="R", name="Generated", category="random", price_cents=price,
                         cost_cents=cost, stock=20, floor_cents=floor_price(price, cost, margin, discount))]
        seller = Seller(products)
        try:
            for _ in range(10):
                response = seller.respond(str(index), dict(action="propose", items=[dict(product_id="R", quantity=rng.randint(1, 4))], offer_total_cents=0))
                assert not audit(response, products, policy), (products, response, policy)
                if response["action"] == "walk_away":
                    break
        finally:
            seller.close()


def test_fraction_precision_beyond_decimal_context():
    # Exact rational arithmetic must not round a barely-positive margin to zero.
    margin = Decimal("0.000000000000000000000000000001")
    assert floor_price(100, 100, margin, Decimal("0.5")) == 101
