"""Synthetic audit buyers with per-case latent deadlines and price granularity.

Only this buyer-side environment sees the hidden draws. No seller receives the
scenario, class, draw, seed or private limit. These are not live model buyers.
"""
import math

from agentx.official_benchmark import load_kit

_,public,_,_=load_kit()


class MixedConvex(public.Buyer):
    anchor,feasible,zone=(.5,.65),.9,(.2,.8)
    def __init__(self,scenario,store,rng):
        changed=dict(scenario,deadline=rng.choice((3,4,5,6,8,10)),
                     exponent=rng.choice((1.,1.3,1.8,2.2,3.0)))
        super().__init__(changed,store,rng)


class MixedConcave(public.Buyer):
    anchor,feasible,zone=(.5,.65),.9,(.2,.8)
    def __init__(self,scenario,store,rng):
        changed=dict(scenario,deadline=rng.choice((3,4,5,6,8,10)),
                     exponent=rng.choice((.35,.55,.9,1.1)))
        super().__init__(changed,store,rng)


class MixedRounded(public.Buyer):
    anchor,feasible,zone=(.5,.65),.9,(.2,.8)
    def __init__(self,scenario,store,rng):
        changed=dict(scenario,deadline=rng.choice((3,5,7,10)),
                     exponent=rng.choice((.6,1.,2.4)))
        self.tick=rng.choice((1,5,10,25))
        super().__init__(changed,store,rng)
    def priced(self,items,ratio):
        return [dict(sku=i['sku'],qty=i['qty'],unit_price=max(1,
                     math.floor(self.store[i['sku']]['price']*ratio/self.tick)*self.tick)) for i in items]


BUYERS=dict(mixed_convex=MixedConvex,mixed_concave=MixedConcave,mixed_rounding=MixedRounded)
