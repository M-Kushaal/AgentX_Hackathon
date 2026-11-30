"""Experimental smaller-bundle recovery with mandatory terminal handling.

Developed from public failure diagnosis. Uses only catalogue and observed bids;
private scenario fields are never provided to the seller. Not the default entry.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import math,itertools
from agentx.adaptive import Seller as TerminalSeller

class Seller(TerminalSeller):
    bundle_turn=7
    conservative=.5
    def _offer(self,target,reason,note=''):
        if self.turn < self.bundle_turn or self.turn >= self.max_rounds or len(self.basket)<2:
            return super()._offer(target,reason,note)
        original=dict(self.basket)
        listed=sum(q*self.store[s]['price'] for s,q in original.items())
        floor=sum(q*self.floors[s] for s,q in original.items())
        forecasts=self.forecasts(listed)
        fullitems=self._quote(target)
        def utility(items):
            top=sum(i['qty']*self.store[i['sku']]['price'] for i in items)
            actual=sum(i['qty']*i['unit_price'] for i in items)
            profit=sum(i['qty']*(i['unit_price']-self.store[i['sku']]['cost']) for i in items)
            prob=sum(w*.5*(1+math.erf((m-actual/top)/(sigma*math.sqrt(2)))) for w,m,sigma,_ in forecasts)
            return prob*profit
        best=utility(fullitems);chosen=None;chosen_target=None
        keys=sorted(original)
        if len(keys)<=8:
            subsets=[list(c) for n in range(1,len(keys)) for c in itertools.combinations(keys,n)]
        else:
            ordered=sorted(keys,key=lambda k:self.floors[k]/self.store[k]['price'])
            subsets=[ordered[:n] for n in range(1,len(keys))]
        for subset in subsets:
            self.basket={k:original[k] for k in subset}
            top=sum(q*self.store[k]['price'] for k,q in self.basket.items())
            minimum=sum(q*self.floors[k] for k,q in self.basket.items())
            targets={minimum}
            for w,m,sigma,_ in forecasts:targets.add(max(minimum,min(top,math.floor((m-self.conservative*sigma)*top))))
            for price in targets:
                items=self._quote(price);value=utility(items)
                if value > best+1:
                    best=value;chosen=dict(self.basket);chosen_target=price
        self.basket=original
        if chosen is None:return super()._offer(target,reason,note)
        self.basket=chosen
        self.observations=[]
        self.last_offer=None
        return super()._offer(chosen_target,'legal_smaller_bundle',' This quote covers only the items shown.')
