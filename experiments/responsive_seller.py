"""Responsive negotiation: forecast prices while visibly reciprocating bids.

Research evolution after the curve-only model failed real LLM buyers by
repeating list price. Policy gates and exact-bid acceptance are inherited.
"""
from experiments.adaptive_seller import Seller as CurveSeller


class Seller(CurveSeller):
    progress_fraction = .01
    bid_premium = .10
    strict_terminal = False

    def _offer(self, target, reason, note=""):
        if reason == 'learn_before_settlement':
            listed = sum(q*self.store[s]['price'] for s, q in self.basket.items())
            floor = sum(q*self.floors[s] for s, q in self.basket.items())
            signal = self.observations[-1][1] if self.observations else None
            previous = sum(i['qty']*i['unit_price'] for i in self.last_offer) if self.last_offer else listed
            if signal is not None and signal >= floor:
                target = min(target, signal + self.bid_premium*listed)
                if self.last_offer:
                    target = min(target, previous-self.progress_fraction*listed)
            elif self.last_offer:
                target = min(target, previous-.02*(listed-floor))
            target = max(floor, int(target))
        return super()._offer(target, reason, note)

    def respond(self, message):
        out = super().respond(message)
        if self.strict_terminal and self.turn >= self.max_rounds and out['type'] == 'offer':
            bid = self._bid(message.get('items')) if isinstance(message, dict) else None
            return self._accept() if self._legal(bid) else self._walk('final_accept_or_walk')
        return out


class FasterSeller(Seller):
    progress_fraction = .02


class StrictTerminalSeller(Seller):
    strict_terminal = True
