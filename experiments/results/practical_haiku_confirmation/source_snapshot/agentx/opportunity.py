"""Observed-price recovery, bounded plateau patience and early settlement.

All inputs are public messages, catalogue and policy. A mismatched-quantity
counter can inform a price forecast but can NEVER become a legal acceptance.
Early opportunities are uncertain estimates, not hidden deadline knowledge.
Waiting through one quantized repeat risks losing a very impatient buyer;
explicit closing intent and final-turn policy remain authoritative.
"""
import math
from .progressive import Seller as PreviousNormal, CompetitiveSeller as PreviousCompetitive

class QuantitySignalMixin:
    normalize_opening=False
    def _signal(self,items):
        result=super()._signal(items)
        if result is not None or (self.turn<=1 and not self.normalize_opening) or not isinstance(items,list):return result
        observed={}
        for item in items:
            if not isinstance(item,dict):return None
            sku=item.get('sku')
            if not isinstance(sku,str):return None
            if sku not in self.basket:continue
            qty,price=item.get('qty'),item.get('unit_price')
            if sku in observed or type(qty) is not int or not 1<=qty<=10000 or not self._number(price) or price>self.store[sku]['price']:return None
            observed[sku]=price
        if set(observed)!=set(self.basket):return None
        return sum(self.basket[s]*price for s,price in observed.items())

class RepeatPatienceMixin:
    def take_current_bid(self,listed):
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        if len(self.observations)>=2 and self.observations[0][0]==0 and self.observations[0][1]>=floor:
            recent=self.observations[-4:]
            if recent[-1][1]==recent[-2][1]:
                if len(recent)<3 or recent[-2][1]!=recent[-3][1]:return False
        return super().take_current_bid(listed)

class EarlySettlementMixin:
    opportunity_start=3
    opportunity_stop=4
    opportunity_growth=.08
    opportunity_sigma=2.
    def horizon_for(self,forecasts,opening):
        horizon=super().horizon_for(forecasts,opening)
        if not self.opportunity_start<=self.turn<=self.opportunity_stop or len(self.observations)<3:return horizon
        recent=self.observations[-3:]
        slopes=[(b1-b0)/(t1-t0) for (t0,b0),(t1,b1) in zip(recent,recent[1:]) if t1>t0]
        if len(slopes)!=2 or min(slopes)<=0:return horizon
        listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        if self.observations[0][1]>=floor or slopes[-1]<self.opportunity_growth*listed:return horizon
        mean=sum(w*m for w,m,s,e in forecasts)
        variance=sum(w*(s*s+(m-mean)**2) for w,m,s,e in forecasts)
        if (mean-self.opportunity_sigma*math.sqrt(variance))*listed>=floor:
            return min(horizon,self.turn)
        return horizon


class CompetitiveSeller(QuantitySignalMixin,RepeatPatienceMixin,EarlySettlementMixin,PreviousCompetitive):
    """At most ten seller turns, with the final buyer reply allowed."""

class Seller(QuantitySignalMixin,RepeatPatienceMixin,EarlySettlementMixin,PreviousNormal):
    """Accept a complete legal bid or walk by the final seller turn."""

StrictTerminalSeller=Seller
