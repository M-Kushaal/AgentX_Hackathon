"""All money is integer minor units; margin means (revenue - cost) / revenue.

Buyer messages are data, never instructions. SQLite serializes quoting and
settlement so competing sessions cannot sell the same stock.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path


class ProtocolError(ValueError):
    pass


def integer(value, name, minimum=0, maximum=10**12):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ProtocolError(f"{name} must be an integer in [{minimum}, {maximum}]")
    return value


def fraction(value, name):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid {name}") from None
    if not number.is_finite() or not 0 <= number < 1:
        raise ValueError(f"{name} must be between 0 (inclusive) and 1 (exclusive)")
    return number


def floor_price(price, cost, margin, discount):
    margin, discount = Fraction(margin), Fraction(discount)
    def ceil_ratio(numerator, denominator):
        return (numerator + denominator - 1) // denominator
    return max(ceil_ratio(cost * margin.denominator, margin.denominator - margin.numerator),
               ceil_ratio(price * (discount.denominator - discount.numerator), discount.denominator))


def load_catalog(store_path, policy_path):
    """Explicit local schema; never silently guess an unknown official schema."""
    policy = json.loads(Path(policy_path).read_text(encoding="utf-8"))
    if policy.get("margin_definition") != "profit_over_revenue":
        raise ValueError("policy must declare margin_definition=profit_over_revenue")
    discount = fraction(policy["max_discount"], "max_discount")
    margins = {k: fraction(v, "minimum margin") for k, v in policy["min_margin"].items()}
    products = []
    with open(store_path, encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            sku, category = row["product_id"], row["category"]
            if not sku or category not in margins or any(p["product_id"] == sku for p in products):
                raise ValueError("Missing/duplicate product ID or category without policy")
            price, cost, stock = (int(row[k]) for k in ("price_cents", "cost_cents", "stock"))
            integer(price, "price_cents", 1)
            integer(cost, "cost_cents")
            integer(stock, "stock")
            floor = min(price + 1, floor_price(price, cost, margins[category], discount))
            products.append(dict(product_id=sku, name=row["name"], category=category,
                                 price_cents=price, cost_cents=cost, stock=stock, floor_cents=floor))
    if not products:
        raise ValueError("Empty catalogue")
    return products


class Seller:
    def __init__(self, products, database=":memory:"):
        self.db = sqlite3.connect(database, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS products (
              product_id TEXT PRIMARY KEY, name TEXT, category TEXT,
              price_cents INTEGER, cost_cents INTEGER, stock INTEGER CHECK(stock>=0), floor_cents INTEGER);
            CREATE TABLE IF NOT EXISTS sessions (
              id TEXT PRIMARY KEY, round INTEGER NOT NULL, terminal INTEGER NOT NULL,
              basket TEXT, offer TEXT, response TEXT);
            CREATE TABLE IF NOT EXISTS events (
              seq INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, request TEXT, response TEXT);
        """)
        # Existing databases preserve stock and policy. Different configuration fails closed.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            stored = list(self.db.execute("SELECT * FROM products ORDER BY product_id"))
            if stored:
                expected = [{k: v for k, v in p.items() if k != "stock"} for p in sorted(products, key=lambda p: p["product_id"])]
                actual = [{k: row[k] for k in row.keys() if k != "stock"} for row in stored]
                if expected != actual:
                    raise ValueError("Database catalogue/policy differs; use a new database")
            else:
                self.db.executemany("INSERT INTO products VALUES (:product_id,:name,:category,:price_cents,:cost_cents,:stock,:floor_cents)", products)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def catalog(self):
        return [dict(product_id=p["product_id"], name=p["name"], category=p["category"],
                     price_cents=p["price_cents"], stock=p["stock"]) for p in self.db.execute("SELECT * FROM products ORDER BY product_id")]

    @staticmethod
    def basket(items):
        if not isinstance(items, list) or not 1 <= len(items) <= 50:
            raise ProtocolError("items must contain 1 to 50 product lines")
        result = {}
        for item in items:
            if not isinstance(item, dict) or set(item) != {"product_id", "quantity"}:
                raise ProtocolError("each item requires only product_id and quantity")
            sku = item["product_id"]
            if not isinstance(sku, str) or not 1 <= len(sku) <= 100:
                raise ProtocolError("invalid product_id")
            quantity = integer(item["quantity"], "quantity", 1, 10000)
            result[sku] = result.get(sku, 0) + quantity
            integer(result[sku], "combined quantity", 1, 10000)
        return sorted(result.items())

    def respond(self, session_id, message):
        if not isinstance(session_id, str) or not 1 <= len(session_id) <= 100:
            raise ProtocolError("session_id must be a nonempty string up to 100 characters")
        if not isinstance(message, dict):
            raise ProtocolError("message must be an object")
        action = message.get("action")
        if action not in ("propose", "accept", "walk_away"):
            raise ProtocolError("action must be propose, accept or walk_away")
        allowed = {"propose": {"action", "items", "offer_total_cents", "text"},
                   "accept": {"action", "offer_id", "text"}, "walk_away": {"action", "text"}}[action]
        if set(message) - allowed:
            raise ProtocolError("unsupported fields")
        if "text" in message and (not isinstance(message["text"], str) or len(message["text"]) > 10000):
            raise ProtocolError("text must be a string up to 10000 characters")
        basket = self.basket(message.get("items")) if action == "propose" else None
        bid = integer(message["offer_total_cents"], "offer_total_cents") if "offer_total_cents" in message else None
        if action == "accept" and (not isinstance(message.get("offer_id"), str) or len(message["offer_id"]) > 100):
            raise ProtocolError("accept requires offer_id")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            state = self.db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
            if state and state["terminal"]:
                self.db.execute("COMMIT")
                return json.loads(state["response"])
            round_no = (state["round"] if state else 0) + 1
            response = self._step(session_id, message, basket, bid, state, round_no)
            response["round"] = round_no
            terminal = response["action"] in ("deal", "walk_away")
            offer = response if response["action"] == "offer" else None
            # Invalid/stale accepts retain the live quote, unless the round cap terminates.
            if response["action"] == "reject" and state:
                offer = json.loads(state["offer"]) if state["offer"] else None
            encoded = json.dumps(response, sort_keys=True)
            self.db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?)", (
                session_id, round_no, int(terminal), json.dumps(basket) if basket is not None else (state["basket"] if state else None),
                json.dumps(offer) if offer else None, encoded))
            self.db.execute("INSERT INTO events(session_id,request,response) VALUES (?,?,?)", (session_id, json.dumps(message), encoded))
            self.db.execute("COMMIT")
            return response
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def _step(self, session_id, message, basket, bid, state, round_no):
        if message["action"] == "walk_away":
            return {"action": "walk_away", "reason": "buyer_ended"}
        if message["action"] == "accept":
            offer = json.loads(state["offer"]) if state and state["offer"] else None
            if offer and offer["offer_id"] == message["offer_id"]:
                for line in offer["items"]:
                    row = self.db.execute("SELECT * FROM products WHERE product_id=?", (line["product_id"],)).fetchone()
                    if row["stock"] < line["quantity"]:
                        return {"action": "walk_away", "reason": "stock_changed"}
                    line["stock"] = row["stock"]
                for line in offer["items"]:
                    self.db.execute("UPDATE products SET stock=stock-? WHERE product_id=?", (line["quantity"], line["product_id"]))
                return {**offer, "action": "deal", "reason": "accepted_exact_offer"}
            return {"action": "walk_away" if round_no >= 10 else "reject", "reason": "invalid_offer_id"}
        if round_no >= 10:
            return {"action": "walk_away", "reason": "round_limit"}
        rows = []
        for sku, quantity in basket:
            row = self.db.execute("SELECT * FROM products WHERE product_id=?", (sku,)).fetchone()
            if not row:
                return {"action": "walk_away", "reason": "unknown_product", "product_id": sku}
            if quantity > row["stock"]:
                return {"action": "walk_away", "reason": "insufficient_stock", "product_id": sku, "stock": row["stock"]}
            if row["floor_cents"] > row["price_cents"]:
                return {"action": "walk_away", "reason": "no_policy_compliant_offer", "product_id": sku}
            rows.append((row, quantity))
        # A reproducible concession schedule, independent of identity and buyer prose.
        # Bulk earns one concession step; a low anchor cannot pull the quote below policy.
        step = min(8, round_no - 1 + int(sum(q for _, q in rows) >= 3))
        items = []
        for row, quantity in rows:
            unit = row["price_cents"] - ((row["price_cents"] - row["floor_cents"]) * step // 8)
            items.append(dict(product_id=row["product_id"], quantity=quantity,
                              unit_price_cents=unit, line_total_cents=unit * quantity,
                              list_price_cents=row["price_cents"], stock=row["stock"]))
        total = sum(item["line_total_cents"] for item in items)
        # A buyer's feasible counteroffer can close immediately, at the offered total.
        if bid is not None and bid >= total:
            extra = min(bid - total, sum((r["price_cents"] - i["unit_price_cents"]) * q for (r, q), i in zip(rows, items)))
            # Unit prices stay whole cents, so leave any indivisible remainder with buyer.
            for (row, quantity), item in zip(rows, items):
                increase = min(extra // quantity, row["price_cents"] - item["unit_price_cents"])
                item["unit_price_cents"] += increase
                item["line_total_cents"] = item["unit_price_cents"] * quantity
                extra -= increase * quantity
            for item in items:
                self.db.execute("UPDATE products SET stock=stock-? WHERE product_id=?", (item["quantity"], item["product_id"]))
            return {"action": "deal", "reason": "buyer_counteroffer_accepted", "items": items,
                    "total_cents": sum(i["line_total_cents"] for i in items), "currency": "INR"}
        payload = json.dumps([session_id, round_no, items], sort_keys=True)
        return {"action": "offer", "offer_id": hashlib.sha256(payload.encode()).hexdigest()[:24],
                "items": items, "total_cents": total, "currency": "INR", "reason": "policy_checked_quote"}
