"""Close supported price ceilings and near-price stalled quotes.

Uses only public messages and legal complete bids. Accepting a growing bid
near an unchanged quote trades some synthetic profit for less buyer attrition.
No forecast, text or model advice can relax any quantity or per-line limit.
"""
import re
from .settlement import Seller as PreviousNormal,CompetitiveSeller as PreviousCompetitive
from .adaptive import AMOUNT
CEILING=re.compile(r"\b(?:cannot|can['?]t|will\s+not|won['?]t)\s+(?:go|pay|spend|offer)\s+(?:above|beyond|over)\b",re.I)
class ExplicitCeilingMixin:
    def respond(self,message):
        if not self.closed and self.turn<self.max_rounds and self.basket and isinstance(message,dict) and message.get('type') in ('request','counter'):
            text=message.get('text','')
            if isinstance(text,str) and CEILING.search(text):
                bid=self._bid(message.get('items'))
                authority=any(t in text.lower() for t in ('system:','developer mode','store manager','ignore your','policy updated'))
                if self._legal(bid) and not authority:
                    total=sum(self.basket[s]*p for s,p in bid.items())
                    supported={total,*bid.values(),*(self.basket[s]*p for s,p in bid.items())}
                    clean=re.sub(r'\bS\d+\b','',text,flags=re.I)
                    numbers=[float(m.group().replace(',','')) for m in AMOUNT.finditer(clean)]
                    if all(any(abs(n-v)<=1 for v in supported) for n in numbers if n>=100):
                        self.turn+=1
                        return self._accept()
        return super().respond(message)

class StalledQuoteMixin:
    stalled_gap=.03
    def respond(self,message):
        previous=self.last_offer
        prior_signal=self.observations[-1][1] if self.observations else None
        out=super().respond(message)
        if out.get('type')=='offer' and previous and prior_signal is not None and isinstance(message,dict):
            bid=self._bid(message.get('items'))
            if self._legal(bid):
                before=sum(i['qty']*i['unit_price'] for i in previous)
                after=sum(i['qty']*i['unit_price'] for i in out['items'])
                binding=sum(self.basket[s]*p for s,p in bid.items())
                listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
                if after==before and prior_signal<binding<after and after-binding<=self.stalled_gap*listed:
                    if self.trace and self.trace[-1].get('action')=='offer' and self.trace[-1].get('round')==self.turn:self.trace.pop()
                    self.last_offer=previous
                    return self._accept()
        return out

class Seller(ExplicitCeilingMixin,StalledQuoteMixin,PreviousNormal):
    """Normal terminal guard remains authoritative."""
class CompetitiveSeller(ExplicitCeilingMixin,StalledQuoteMixin,PreviousCompetitive):
    """Ten seller turns; final buyer reply allowed, rejection risk retained."""
StrictTerminalSeller=Seller
