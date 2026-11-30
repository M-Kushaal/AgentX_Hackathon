"""Research candidate: adaptive concession forecasts plus expected-value decisions.

Candidate frozen before reserved validation. Inherits the production catalogue,
stock, exact-bid and outgoing-offer guards. No private buyer fields, identifiers,
paid model calls or original buyer-type labels enter its strategy.

Gaussian ensemble probabilities are modeling assumptions, not calibrated safety
or acceptance guarantees. The official ten-turn limit is respected; a final
profit-seeking offer can be rejected and deadlock. Do not confuse this candidate
with the older packaged strict Seller or its recorded36.1score.
"""
import math
import statistics
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentx.official import Seller as PolicyGuardSeller

class CurveSeller(PolicyGuardSeller):
    early=6; late=10; acceleration=1.35; uncertainty=1.0; opening_cut=.70; close_early=False
    def forecasts(self,listed):
        points=self.observations[-8:]
        unit=sum(self.basket.values())
        noise=max(4.0*unit/listed,.0005)*self.uncertainty
        if len(points)<2:return [(1.,points[-1][1]/listed if points else 1.,.03,1.)]
        ts=[t for t,b in points];ys=[b/listed for t,b in points]
        fits=[]; cap_times=[]
        for e in (.3,.5,.7,1.,1.3,1.6,2.,2.5,3.,4.):
            xs=[t**e for t in ts];xm=statistics.mean(xs);ym=statistics.mean(ys)
            denom=sum((x-xm)**2 for x in xs)
            if not denom:continue
            slope=sum((x-xm)*(y-ym) for x,y in zip(xs,ys))/denom
            if slope<0:continue
            a=ym-slope*xm
            if not -.1<=a<=1.1:continue
            error=sum((y-a-slope*x)**2 for x,y in zip(xs,ys))
            predicted=min(1.,max(ys[-1],a+slope*self.turn**e))
            weight=math.exp(-min(700,error/(2*noise**2)))
            fits.append((weight,predicted,noise,e))
            cap_times.append(((max(0,(1-a)/slope))**(1/e) if slope>0 else 1000.,weight))
        total=sum(x[0] for x in fits)
        self.cap_times=[(t,w/total) for t,w in cap_times] if total else []
        return [(w/total,m,s,e) for w,m,s,e in fits] if total else [(1.,ys[-1],.02,1.)]

    def horizon_for(self,forecasts,opening):
        exponent=sum(w*e for w,m,s,e in forecasts)
        return (self.late if exponent>=self.acceleration else self.early) if len(self.observations)>=3 else (self.early if opening>=self.opening_cut else self.late)

    def take_current_bid(self,listed):return False

    def respond(self,msg):
        if self.closed:return self._walk('closed')
        self.turn+=1
        if self.turn>self.max_rounds or not isinstance(msg,dict):return self._walk('expired')
        if msg.get('type') not in ('request','counter'):return self._walk('unsupported')
        if self.basket is None or msg['type']=='request':
            wanted=self._wanted(msg.get('items'))
            if not wanted:return self._walk('no_stock')
            if wanted!=self.basket:self.last_offer=None;self.observations=[]
            self.basket=wanted
        bid=self._bid(msg.get('items'));legal=self._legal(bid)
        floor=sum(q*self.floors[s] for s,q in self.basket.items())
        listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
        cost=sum(q*self.store[s]['cost'] for s,q in self.basket.items());potential=listed-cost
        signal=self._signal(msg.get('items'))
        if signal is not None:self.observations.append((self.turn-1,signal))
        if legal and sum(self.basket[s]*price for s,price in bid.items())>=listed:
            return self._accept()
        forecasts=self.forecasts(listed)
        exponent=sum(w*e for w,m,s,e in forecasts)
        opening=self.observations[0][1]/listed if self.observations else 0
        horizon=self.horizon_for(forecasts,opening)
        if legal and self.take_current_bid(listed):return self._accept()
        if self.turn<min(self.max_rounds,horizon):
            held=min(listed,sum(i['qty']*i['unit_price'] for i in self.last_offer)) if self.last_offer else listed
            return self._offer(held,'learn_before_settlement')
        # A binding current legal bid is a guaranteed option. Compare offers
        # with it, including the actual official final-rejection penalty.
        best_value=(sum(self.basket[s]*p for s,p in bid.items())-cost)/potential if legal and potential else 0
        choice=('accept',None) if legal else ('walk',None)
        mean=sum(w*m for w,m,s,e in forecasts)
        candidates={floor}
        for w,m,s,e in forecasts:
            for z in (0,1,2,3):candidates.add(max(floor,min(listed,math.floor((m-z*s)*listed))))
        penalty=.25 if self.turn==self.max_rounds else 0
        for target in sorted(candidates):
            if self.last_offer:target=min(target,sum(i['qty']*i['unit_price'] for i in self.last_offer))
            items=self._quote(target);actual=sum(i['qty']*i['unit_price'] for i in items)
            prob=sum(w*.5*(1+math.erf((m-actual/listed)/(s*math.sqrt(2)))) for w,m,s,e in forecasts)
            profit=(actual-cost)/potential if potential else 0
            value=prob*profit-(1-prob)*penalty
            if value>best_value:best_value=value;choice=('offer',target)
        if choice[0]=='accept':return self._accept()
        if choice[0]=='offer':return self._offer(choice[1],'concession_ensemble_expected_value')
        if self.turn==self.max_rounds:return self._walk('negative_final_expected_value')
        return self._offer(floor,'early_horizon_recovery')

class Seller(CurveSeller):
    acceleration=1.6; deadline_margin=0; uncertainty=.75; plateau=True; cap_adapt=True
    def horizon_for(self,forecasts,opening):
        h=super().horizon_for(forecasts,opening)
        if self.cap_adapt and len(self.observations)>=3 and getattr(self,'cap_times',None):
            total=0
            for t,w in sorted(self.cap_times):
                total+=w
                if total>=.25:
                    h=min(h,max(2,math.floor(t)-self.deadline_margin));break
        return h
    def take_current_bid(self,listed):
        if not self.plateau or len(self.observations)<2:return False
        recent=self.observations[-4:]
        diffs=[b1-b0 for (t0,b0),(t1,b1) in zip(recent,recent[1:])]
        tolerance=max(10*sum(self.basket.values()),.001*listed)
        return diffs[-1]<-tolerance or abs(diffs[-1])<=tolerance
