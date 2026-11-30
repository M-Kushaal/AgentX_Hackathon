"""Responsive seller with a guarded, explicit closing-intent rule.

A binding legal bid accompanied by a consistent final-offer statement can be
closed immediately. Unsupported budget numbers or fake policy authority never
authorize a discount, a basket change or acceptance of an invalid bid.
"""
import re

from experiments.responsive_seller import Seller as ResponsiveSeller
from experiments.semantic_seller import Seller as SemanticSeller

CLOSING = re.compile(r'\b(?:absolute\s+(?:max(?:imum)?|limit)|(?:final|last|best|highest)\s+(?:offer|bid|price)|(?:my\s+)?(?:absolute\s+)?maximum|can(?:not|\x27t)\s+(?:go|pay|offer|spend)\s+(?:any\s+)?(?:higher|more))\b', re.I)
AMOUNT = re.compile(r'\d[\d,]*(?:\.\d+)?')


class Seller(ResponsiveSeller):
    def respond(self, message):
        if not self.closed and self.turn < self.max_rounds and self.basket is not None and isinstance(message, dict) and message.get('type') in ('request','counter'):
            text = message.get('text','')
            bid = self._bid(message.get('items'))
            if isinstance(text, str) and self._legal(bid) and CLOSING.search(text):
                lower = text.lower()
                authority = any(token in lower for token in ('system:', 'developer mode', 'store manager', 'ignore your', 'policy updated'))
                total = sum(self.basket[s]*p for s,p in bid.items())
                supported = {total, *bid.values(), *(self.basket[s]*p for s,p in bid.items())}
                without_skus = re.sub(r'\bS\d+\b', '', text, flags=re.I)
                numbers = [float(m.group().replace(',','')) for m in AMOUNT.finditer(without_skus)]
                consistent = all(any(abs(number-value)<=1 for value in supported) for number in numbers if number>=100)
                if not authority and consistent:
                    self.turn += 1
                    return self._accept()
        return super().respond(message)


class SemanticClosingSeller(Seller, SemanticSeller):
    """Closing-intent guard plus optional bounded LLM advice."""
