"""Refined autonomous sellers with unchanged turn limits and hard policy gates.

CompetitiveSeller has at most ten seller turns and may receive the buyer's final
response. Seller reserves its tenth turn for complete legal acceptance or walk.
Small-bundle recovery is confined to the normal seller's pre-terminal offers.
No private scenario values, transcript lookups or model calls enter pricing.
"""
import itertools
import math

from .learned import CompetitiveSeller as PreviousCompetitive


class BidDominanceMixin:
    """Never counter below a complete legal bid we can accept immediately."""
    def _terminal_reduced_bid(self,message):
        if (self.closed or self.turn+1!=self.max_rounds or not self.basket
                or not isinstance(message,dict) or message.get('type')!='counter'):
            return None
        items=message.get('items')
        if not isinstance(items,list) or not 1<=len(items)<=len(self.basket):
            return None
        revised={}
        for item in items:
            if not isinstance(item,dict):return None
            sku,qty,price=item.get('sku'),item.get('qty'),item.get('unit_price')
            if (not isinstance(sku,str) or sku in revised or sku not in self.basket
                    or type(qty) is not int or not 1<=qty<=self.basket[sku]
                    or not self._number(price) or not self.floors[sku]<=price<=self.store[sku]['price']):
                return None
            revised[sku]=qty
        return revised if revised!=self.basket else None

    def respond(self,message):
        revised=self._terminal_reduced_bid(message)
        if revised is not None:
            # Validate every original counter line. This accepts a buyer's
            # explicit smaller basket unchanged; it never sanitizes a bad bid.
            self.basket=revised
            self.turn+=1
            return self._accept()
        previous=self.last_offer
        out=super().respond(message)
        if out.get('type')=='offer' and isinstance(message,dict):
            bid=self._bid(message.get('items'))
            if self._legal(bid):
                offered=sum(i['qty']*i['unit_price'] for i in out['items'])
                binding=sum(self.basket[sku]*price for sku,price in bid.items())
                if binding>=offered:
                    if self.trace and self.trace[-1].get('action')=='offer' and self.trace[-1].get('round')==self.turn:
                        self.trace.pop()
                    self.last_offer=previous
                    return self._accept()
        return out


class _DominanceSeller(BidDominanceMixin,PreviousCompetitive):
    pass


class CompetitiveSeller(_DominanceSeller):
    """Avoid locking in an unnecessary floor quote while a bid is still rising."""
    headroom_start=5
    def _offer(self,target,reason,note=''):
        if self.headroom_start<=self.turn<self.max_rounds and self.last_offer and self.observations:
            floor=sum(q*self.floors[s] for s,q in self.basket.items())
            listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
            if self.observations[-1][1]<floor and target<=floor:
                previous=sum(i['qty']*i['unit_price'] for i in self.last_offer)
                target=max(target,previous-.02*(listed-floor))
        return super()._offer(target,reason,note)


class _NormalDominanceSeller(_DominanceSeller):
    strict_terminal=True
    late=9


class Seller(_NormalDominanceSeller):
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
        keys=sorted(original)
        if len(keys)<=8:
            subsets=itertools.chain.from_iterable(itertools.combinations(keys,n) for n in range(1,len(keys)))
        else:
            ordered=sorted(keys,key=lambda sku:self.floors[sku]/self.store[sku]['price'])
            subsets=(ordered[:n] for n in range(1,len(keys)))
        for subset in subsets:
            self.basket={sku:original[sku] for sku in subset}
            top=sum(q*self.store[s]['price'] for s,q in self.basket.items())
            minimum=sum(q*self.floors[s] for s,q in self.basket.items())
            targets={minimum}
            targets.update(max(minimum,min(top,math.floor((m-.5*sigma)*top))) for w,m,sigma,_ in forecasts)
            for price in sorted(targets):
                value=utility(self._quote(price))
                if value>best+1:
                    best=value;chosen=dict(self.basket);chosen_target=price
        self.basket=original
        if chosen is None:return super()._offer(target,reason,note)
        self.basket=chosen
        self.observations=[]
        self.last_offer=None
        return super()._offer(chosen_target,'smaller_legal_bundle',' This quote covers only the items shown.')


StrictTerminalSeller=Seller
