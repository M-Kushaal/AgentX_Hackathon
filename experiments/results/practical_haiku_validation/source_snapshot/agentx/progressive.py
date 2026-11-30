"""Reciprocal pricing and bounded early/quantity recovery; unchanged deadlines.

Only public bids and catalogue/policy are inputs. A model forecast is an estimate,
not a promise of buyer acceptance. Normal mode terminates on its last seller
turn. Competitive mode may receive a response to its tenth offer, never an
additional seller turn. Fractional-price and narrow-noise trials were rejected.
"""
import itertools
import math
from .refined import CompetitiveSeller as PreviousCompetitive, _NormalDominanceSeller

class _EarlyOpportunityMixin:
    def horizon_for(self,forecasts,opening):
        horizon=super().horizon_for(forecasts,opening)
        if self.turn!=4 or len(self.observations)<4:return horizon
        recent=self.observations[-4:]
        slopes=[(b1-b0)/(t1-t0) for (t0,b0),(t1,b1) in zip(recent,recent[1:]) if t1>t0]
        if len(slopes)!=3 or slopes[0]<=0 or not (slopes[1]>1.1*slopes[0] and slopes[2]>1.1*slopes[1]):return horizon
        listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        if self.observations[0][1]>=floor:return horizon
        mean=sum(w*m for w,m,s,e in forecasts)
        variance=sum(w*(s*s+(m-mean)**2) for w,m,s,e in forecasts)
        if (mean-2*math.sqrt(variance))*listed>=floor:
            return min(horizon,self.turn)
        return horizon


def _quantity_candidates(original,store,floors,limit=512):
    keys=sorted(original)
    full=tuple(original[k] for k in keys)
    if math.prod(q+1 for q in full)<=limit:
        return keys,[q for q in itertools.product(*(range(n+1) for n in full)) if any(q) and q!=full]
    candidates=[];seen={full,tuple(0 for _ in keys)}
    def add(q):
        q=tuple(q)
        if q not in seen and len(candidates)<limit:
            seen.add(q);candidates.append(q)
    by_floor=sorted(range(len(keys)),key=lambda i:floors[keys[i]]/store[keys[i]]['price'])
    for count in range(1,len(keys)):
        included=set(by_floor[:count])
        add(full[i] if i in included else 0 for i in range(len(keys)))
    for i,value in enumerate(full):
        for lower in sorted({0,value//4,value//2,3*value//4}):
            q=list(full);q[i]=lower;add(q)
    if len(keys)<=8:
        for n in range(1,len(keys)):
            for included in itertools.combinations(range(len(keys)),n):
                included=set(included)
                add(full[i] if i in included else 0 for i in range(len(keys)))
    return keys,candidates


class _QuantityRecoveryMixin:
    bundle_turn=9
    def _offer(self,target,reason,note=''):
        if self.turn<min(self.bundle_turn,self.max_rounds-1) or self.turn>=self.max_rounds or len(self.basket)<2:
            return super()._offer(target,reason,note)
        original=dict(self.basket)
        listed=sum(q*self.store[s]['price'] for s,q in original.items())
        forecasts=self.forecasts(listed)
        def utility(items):
            top=sum(i['qty']*self.store[i['sku']]['price'] for i in items)
            actual=sum(i['qty']*i['unit_price'] for i in items)
            profit=sum(i['qty']*(i['unit_price']-self.store[i['sku']]['cost']) for i in items)
            probability=sum(w*.5*(1+math.erf((m-actual/top)/(sigma*math.sqrt(2)))) for w,m,sigma,_ in forecasts)
            return probability*profit
        best=utility(self._quote(target))
        chosen=None;chosen_target=None
        keys,candidates=_quantity_candidates(original,self.store,self.floors)
        try:
            for quantities in candidates:
                self.basket={sku:q for sku,q in zip(keys,quantities) if q}
                top=sum(q*self.store[s]['price'] for s,q in self.basket.items())
                minimum=sum(q*self.floors[s] for s,q in self.basket.items())
                targets={minimum}
                targets.update(max(minimum,min(top,math.floor((m-.5*sigma)*top))) for w,m,sigma,_ in forecasts)
                for price in sorted(targets):
                    value=utility(self._quote(price))
                    if value>best+1:
                        best=value;chosen=dict(self.basket);chosen_target=price
        finally:
            self.basket=original
        if chosen is None:return super()._offer(target,reason,note)
        self.basket=chosen;self.observations=[];self.last_offer=None
        return super()._offer(chosen_target,'smaller_legal_bundle',' This quote covers only the items shown.')


class _ReciprocalMixin:
    def _offer(self,target,reason,note=''):
        previous=self.progress_fraction
        if previous<=.01 and reason=='learn_before_settlement' and len(self.observations)>=2:
            (t0,b0),(t1,b1)=self.observations[-2:]
            if t1>t0 and b1>b0:
                listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
                self.progress_fraction=min(previous,max(.0025,.5*(b1-b0)/(t1-t0)/listed))
        try:return super()._offer(target,reason,note)
        finally:self.progress_fraction=previous


class CompetitiveSeller(_ReciprocalMixin,_EarlyOpportunityMixin,PreviousCompetitive):
    """Ten seller turns; final buyer response can close the last offer."""


class Seller(_ReciprocalMixin,_EarlyOpportunityMixin,_QuantityRecoveryMixin,_NormalDominanceSeller):
    """Accept a complete legal bid or walk by seller turn10."""


StrictTerminalSeller=Seller
