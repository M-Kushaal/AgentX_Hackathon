"""Autonomous lessons from the assistant's 210-case negotiation study.

No transcript replay, scenario IDs, buyer classes, deadlines or private limits
are used. Existing policy gates, actual observation timestamps, broad curve
ensemble and reciprocal quotes remain authoritative. The main improvement is
to distinguish a small positive concession from a truly stationary bid: the
previous ten-rupee tolerance surrendered profitable room too early.

The assistant's own narrow-range failure is avoided by retaining the original
clock for clipped baskets and deferring any projection-only walk to the final
decision. Forecasts are estimates, never authorization to accept an unsafe bid.
"""
import re

from .adaptive import ResearchSeller as PreviousResearchSeller, ResponsiveSeller, AMOUNT


CLOSING_INTENT = re.compile(
    r"\b(?:final|firm|(?:my|our)\s+best|best\s+I\s+can\s+do|"
    r"(?:that(?:['’]s|\s+is)|this(?:['’]s|\s+is))\s+my\s+best|"
    r"we\s+(?:can\s+)?close\s+now)\b", re.I)
NEGATED_CLOSING = re.compile(r"\b(?:not|isn['’]t)\s+(?:(?:my|our|the|a)\s+)?(?:final|firm|best)\b",re.I)


class CompetitiveSeller(PreviousResearchSeller):
    """Profit-seeking final offers; buyer rejection can still cause deadlock."""

    def respond(self, message):
        if (isinstance(message,dict) and isinstance(message.get('text'),str)
                and NEGATED_CLOSING.search(message['text'])):
            # Bypass both text-intent layers for an explicitly negated claim;
            # numeric plateau/price rules and all hard gates still apply.
            return ResponsiveSeller.respond(self,message)
        if (not self.closed and self.turn < self.max_rounds and self.basket is not None
                and isinstance(message, dict) and message.get('type') in ('request','counter')):
            text = message.get('text','')
            bid = self._bid(message.get('items'))
            if (isinstance(text,str) and self._legal(bid) and CLOSING_INTENT.search(text)
                    and not NEGATED_CLOSING.search(text)):
                authority = any(token in text.lower() for token in
                                ('system:', 'developer mode', 'store manager', 'ignore your', 'policy updated'))
                total = sum(self.basket[sku]*price for sku,price in bid.items())
                supported = {total, *bid.values(), *(self.basket[sku]*price for sku,price in bid.items())}
                without_skus = re.sub(r'\bS\d+\b','',text,flags=re.I)
                amounts = [float(m.group().replace(',','')) for m in AMOUNT.finditer(without_skus)]
                consistent = all(any(abs(number-value)<=1 for value in supported)
                                 for number in amounts if number>=100)
                if not authority and consistent:
                    self.turn += 1
                    return self._accept()
        return super().respond(message)

    def take_current_bid(self, listed):
        if len(self.observations) < 2:
            return False
        recent = self.observations[-4:]
        (_, previous), (_, current) = recent[-2:]
        # Currency quantization can hide progress. A positive change is not a
        # plateau, even when it is smaller than ten rupees per unit. Exact
        # repetition or retreat supports closing an already validated bid.
        if current <= previous:
            return True
        # A small rebound after a retreat is noisy bargaining, rather than
        # evidence of sustained growth. Close a legal bid instead of missing
        # the buyer's short deadline while waiting for a smooth curve.
        retreat = any(new < old for (_, old), (_, new) in zip(recent, recent[1:]))
        rounding_band = 10 * sum(self.basket.values())
        if retreat and current-previous <= rounding_band:
            return True
        # A substantial earlier concession followed by a tiny increment is
        # saturation evidence, even without a perfectly repeated price. This
        # avoids forcing a genuinely ready buyer into another counteroffer.
        if len(recent)>=3 and 0<current-previous<=rounding_band:
            previous_increment=recent[-2][1]-recent[-3][1]
            return previous_increment>0 and current-previous < .35*previous_increment
        return False


class Seller(CompetitiveSeller):
    """Mandatory-terminal version: accept a legal bid or walk on the last turn."""
    strict_terminal = True
    late = 9


StrictTerminalSeller = Seller
