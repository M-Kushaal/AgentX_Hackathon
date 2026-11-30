"""Development only: uncertainty-gated early settlement and curve robustness trials."""
import math
from agentx.progressive import Seller as PreviousNormal, CompetitiveSeller as PreviousCompetitive

class EarlySettlementMixin:
    opportunity_start=3
    opportunity_stop=10
    opportunity_growth=.02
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

class EarlyCompetitive(EarlySettlementMixin,PreviousCompetitive):pass
class EarlyNormal(EarlySettlementMixin,PreviousNormal):pass

class RepeatPatienceMixin:
    def take_current_bid(self,listed):
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        if len(self.observations)>=2 and self.observations[0][0]==0 and self.observations[0][1]>=floor:
            recent=self.observations[-4:]
            if recent[-1][1]==recent[-2][1]:
                if len(recent)<3 or recent[-2][1]!=recent[-3][1]:return False
        return super().take_current_bid(listed)
class PatientCompetitive(RepeatPatienceMixin,PreviousCompetitive):pass
class PatientNormal(RepeatPatienceMixin,PreviousNormal):pass

class IntegerFillMixin:
    def _quote(self,target):
        items=super()._quote(target)
        target=max(sum(q*self.floors[s] for s,q in self.basket.items()),min(sum(q*self.store[s]['price'] for s,q in self.basket.items()),int(target)))
        remaining=target-sum(i['qty']*i['unit_price'] for i in items)
        for left in items:
            if remaining<=0:break
            for right in items:
                if left is right or remaining<=0:continue
                q1,q2=left['qty'],right['qty']
                max_down=min(left['unit_price']-self.floors[left['sku']],q2//math.gcd(q1,q2)-1,64)
                max_up=self.store[right['sku']]['price']-right['unit_price']
                best=(0,0,0)
                for down in range(max_down+1):
                    up=min(max_up,(remaining+q1*down)//q2)
                    gained=q2*up-q1*down
                    if gained>best[0]:best=(gained,down,up)
                gained,down,up=best
                if gained:
                    left['unit_price']-=down;right['unit_price']+=up;remaining-=gained
        return items
class FilledCompetitive(IntegerFillMixin,PreviousCompetitive):pass
class FilledNormal(IntegerFillMixin,PreviousNormal):pass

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
            if sku in observed or type(qty) is not int or qty<1 or not self._number(price) or price>self.store[sku]['price']:return None
            observed[sku]=price
        if set(observed)!=set(self.basket):return None
        return sum(self.basket[s]*price for s,price in observed.items())
class SignalCompetitive(QuantitySignalMixin,PreviousCompetitive):pass
class SignalNormal(QuantitySignalMixin,PreviousNormal):pass

class NormalHeadroomMixin:
    def _offer(self,target,reason,note=''):
        if 5<=self.turn<self.max_rounds-1 and self.last_offer and self.observations:
            floor=sum(q*self.floors[s] for s,q in self.basket.items())
            listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
            if self.observations[-1][1]<floor and target<=floor:
                previous=sum(i['qty']*i['unit_price'] for i in self.last_offer)
                target=max(target,previous-.02*(listed-floor))
        return super()._offer(target,reason,note)
class LongerPatienceMixin:
    patience_repeats=3
    def take_current_bid(self,listed):
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        if len(self.observations)>=2 and self.observations[0][0]==0 and self.observations[0][1]>=floor:
            recent=self.observations[-self.patience_repeats-1:]
            if recent[-1][1]==recent[-2][1]:
                if len(recent)<self.patience_repeats+1 or any(b!=recent[-1][1] for _,b in recent):return False
        return super().take_current_bid(listed)
