"""Independent short-patience controls, including legal stationary openings."""
from agentx.official_benchmark import load_kit
_,public,_,_=load_kit()
class StationaryTwo(public.Buyer):
    deadline,anchor,feasible,zone=2,None,.9,(.2,.8)
    def ratio(self,r):return self.s['anchor']
class NearLimitTwo(public.Buyer):
    deadline,exponent,anchor,feasible,zone=2,.7,None,.9,(.2,.8)
class StationaryThree(StationaryTwo):deadline=3
class RapidConvex(public.Buyer):
    deadline,exponent,anchor,feasible,zone=3,1.8,(.5,.65),.9,(.2,.8)
BUYERS=dict(stationary2=StationaryTwo,near_limit2=NearLimitTwo,stationary3=StationaryThree,rapid_convex3=RapidConvex)
