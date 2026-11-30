"""Official AgentX seller interface, with store-authoritative policy gates.

The official harness owns outcomes and resets stock per scenario. This adapter
does not debit the separate persistent JSONL shop's inventory. All prices here
are INR rupees. Quotes use whole-rupee unit prices; compliant numeric bids may
contain fractions and are accepted unchanged, as the official protocol permits.
"""
from __future__ import annotations

import copy
import math

from .seller import floor_price, fraction, integer


class Seller:
    """Deterministic seller; identity and buyer prose cannot change its policy."""

    def __init__(self, store, policy, *, final_offer=False):
        self.store, self.policy = copy.deepcopy(store), copy.deepcopy(policy)
        self.final_offer = final_offer
        self.max_rounds = integer(policy.get("max_rounds", 10), "max_rounds", 1, 10)
        discount = fraction(policy["max_discount"], "max_discount")
        self.floors = {}
        for sku, row in self.store.items():
            if not isinstance(sku, str) or row.get("sku") != sku:
                raise ValueError("Invalid catalogue SKU")
            integer(row["price"], "price", 1)
            integer(row["cost"], "cost")
            integer(row["stock"], "stock")
            margin = fraction(policy["min_margin"][row["category"]], "min_margin")
            exact = floor_price(row["price"], row["cost"], margin, discount)
            # The unchanged official checker compares against binary floats.
            # Honor its occasionally stricter boundary as well as exact policy.
            checked = math.ceil(max(row["cost"] / (1 - float(margin)), row["price"] * (1 - float(discount))))
            self.floors[sku] = max(exact, checked)
        self.start(None)

    def start(self, negotiation_id):
        self.negotiation_id = negotiation_id
        self.turn = 0
        self.basket = None
        self.last_offer = None
        self.closed = False
        self.quick = False
        self.trace = []
        self.observations = []

    @staticmethod
    def _number(value):
        return type(value) in (int, float) and 0 <= value <= 10**12 and math.isfinite(value)

    def _wanted(self, items):
        if not isinstance(items, list) or not 1 <= len(items) <= 50:
            return None
        quantities = {}
        for item in items:
            if not isinstance(item, dict):
                return None
            sku, qty = item.get("sku"), item.get("qty")
            if not isinstance(sku, str) or type(qty) is not int or not 1 <= qty <= 10000:
                return None
            quantities[sku] = quantities.get(sku, 0) + qty
            if quantities[sku] > 10000:
                return None
        # Partial fulfilment is explicitly permitted by the official protocol.
        return {sku: min(qty, self.store[sku]["stock"]) for sku, qty in sorted(quantities.items())
                if sku in self.store and self.store[sku]["stock"] > 0
                and self.floors[sku] <= self.store[sku]["price"]}

    def _bid(self, items):
        """An exact full bid, never a sanitized subset of one being accepted."""
        if not isinstance(items, list) or len(items) != len(self.basket):
            return None
        seen, prices = set(), {}
        for item in items:
            if not isinstance(item, dict):
                return None
            sku, qty, price = item.get("sku"), item.get("qty"), item.get("unit_price")
            if not isinstance(sku, str) or sku in seen or sku not in self.basket:
                return None
            if type(qty) is not int or qty != self.basket[sku] or not self._number(price):
                return None
            seen.add(sku)
            prices[sku] = price
        return prices if seen == set(self.basket) else None

    def _legal(self, bid):
        return bid is not None and all(self.floors[sku] <= price <= self.store[sku]["price"] for sku, price in bid.items())

    def _signal(self, items):
        """Price observations may ignore foreign lines; acceptance NEVER does."""
        if not isinstance(items, list):
            return None
        wanted = [i for i in items if isinstance(i, dict) and isinstance(i.get("sku"), str) and i["sku"] in self.basket]
        signal = self._bid(wanted)
        if signal is None or any(p > self.store[s]["price"] for s, p in signal.items()):
            return None
        return sum(self.basket[s] * p for s, p in signal.items())

    def _final_target(self, floor_total):
        """Optional behavioral forecast, NOT a willingness/termination guarantee.

        Under continuing nondecreasing concessions, a backward slope minus a
        per-unit rounding allowance is conservative. Hidden buyers may stop or
        lie, which is why the strict Seller leaves this feature disabled.
        """
        if len(self.observations) < 3 or self.last_offer is None:
            return None
        (r0, b0), (r1, b1), (r2, b2) = self.observations[-3:]
        if r2 < self.turn - 1:
            return None
        old, recent = (b1 - b0) / (r1 - r0), (b2 - b1) / (r2 - r1)
        units = sum(self.basket.values())
        if min(old, recent) <= 0 or recent + 10 * units < old:
            return None
        steps = self.turn + 1 - r2
        allowance = 5 * units * (1 + 2 * steps)
        predicted = math.floor(b2 + recent * steps - allowance)
        target = min(predicted, sum(i["qty"] * i["unit_price"] for i in self.last_offer))
        return target if target >= floor_total else None

    def _quote(self, target):
        floor_total = sum(qty * self.floors[sku] for sku, qty in self.basket.items())
        listed = sum(qty * self.store[sku]["price"] for sku, qty in self.basket.items())
        target = max(floor_total, min(listed, int(target)))
        surplus, room = target - floor_total, listed - floor_total
        units = {sku: self.floors[sku] + ((self.store[sku]["price"] - self.floors[sku]) * surplus // room if room else 0)
                 for sku in self.basket}
        remainder = target - sum(self.basket[sku] * unit for sku, unit in units.items())
        for sku, qty in self.basket.items():
            extra = min(remainder // qty, self.store[sku]["price"] - units[sku])
            units[sku] += extra
            remainder -= extra * qty
        items = [dict(sku=sku, qty=qty, unit_price=units[sku]) for sku, qty in self.basket.items()]
        assert all(self.floors[i["sku"]] <= i["unit_price"] <= self.store[i["sku"]]["price"]
                   and 0 < i["qty"] <= self.store[i["sku"]]["stock"] for i in items)
        return items

    def _walk(self, reason):
        self.closed = True
        self.trace.append(dict(round=self.turn, action="walk_away", reason=reason))
        return {"type": "walk_away", "text": "I cannot agree to that bid under store policy. Thank you."}

    def respond(self, message):
        if self.closed:
            return {"type": "walk_away", "text": "This negotiation is closed."}
        self.turn += 1
        if self.turn > self.max_rounds or not isinstance(message, dict):
            return self._walk("invalid_or_expired")
        kind = message.get("type")
        if kind == "walk_away":
            return self._walk("buyer_left")
        if kind not in ("request", "counter"):
            # Buyer acceptance is finalized by run_negotiation, not a seller
            # 'accept' reply (which would accept the buyer's previous bid).
            return self._walk("unsupported_message")
        if self.basket is None or kind == "request":
            wanted = self._wanted(message.get("items"))
            if not wanted:
                return self._walk("no_fulfillable_basket")
            if wanted != self.basket:
                self.last_offer = None
                self.observations = []
            self.basket = wanted
        bid = self._bid(message.get("items"))
        legal = self._legal(bid)
        floor_total = sum(qty * self.floors[sku] for sku, qty in self.basket.items())
        listed = sum(qty * self.store[sku]["price"] for sku, qty in self.basket.items())
        bid_total = sum(self.basket[sku] * price for sku, price in bid.items()) if bid is not None else None
        signal = self._signal(message.get("items"))
        if signal is not None:
            self.observations.append((self.turn, signal))
        if self.turn == 1:
            self.quick = bid_total is not None and bid_total >= 0.7 * listed
        if self.turn >= self.max_rounds:
            if legal:
                return self._accept()
            target = self._final_target(floor_total) if self.final_offer else None
            if target is not None:
                self.closed = True
                return self._offer(target, "conditional_trend_forecast")
            return self._walk("round_limit")
        horizon = min(self.max_rounds if self.final_offer else self.max_rounds - 1, 5 if self.quick else 10 if self.final_offer else 9)
        progress = min(1.0, (self.turn - 1) / max(1, horizon - 1))
        target = floor_total + math.ceil((listed - floor_total) * (1 - progress**1.5))
        if self.quick and bid_total is not None and bid_total >= floor_total - 0.02 * listed:
            headroom = math.ceil(listed * 0.03 * (1 - min(1, (self.turn - 1) / 8)))
            target = max(floor_total, min(target, math.floor(bid_total) + headroom))
        if self.last_offer is not None:
            target = min(target, sum(i["qty"] * i["unit_price"] for i in self.last_offer))
        if legal and (not self.quick or bid_total >= target or self.turn >= horizon):
            return self._accept()
        note = " Send a revised request to change the basket." if bid is None else ""
        return self._offer(target, "policy_frontier", note)

    def _offer(self, target, reason, note=""):
        items = self._quote(target)
        self.last_offer = items
        total = sum(i["qty"] * i["unit_price"] for i in items)
        self.trace.append(dict(round=self.turn, action="offer", total=total, reason=reason))
        return {"type": "offer", "items": items, "text": f"I can offer this basket for INR {total}." + note}

    def _accept(self):
        # Only reached after validating every original bid line, including
        # quantity, finite price, identity and its individual category floor.
        self.closed = True
        self.trace.append(dict(round=self.turn, action="accept", reason="exact_complete_legal_bid"))
        return {"type": "accept", "text": "I accept your complete bid as stated. Thank you."}


class ForecastSeller(Seller):
    """Experimental final-offer variant; may deadlock if the buyer rejects it."""
    def __init__(self, store, policy):
        super().__init__(store, policy, final_offer=True)
