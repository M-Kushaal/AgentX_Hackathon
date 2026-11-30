"""Independent behavioral stress buyers, separate from official public styles."""
import math

from agentx.official_benchmark import load_kit

_, public, _, _ = load_kit()


class EarlyConvex(public.Buyer):
    deadline, exponent, anchor, feasible, zone = 4, 2., (.5,.65), .9, (.2,.8)


class LinearSeven(public.Buyer):
    deadline, exponent, anchor, feasible, zone = 7, 1., (.5,.65), .9, (.2,.8)


class LateConcave(public.Buyer):
    deadline, exponent, anchor, feasible, zone = 10, .7, (.4,.6), .9, (.2,.8)


class FlatThree(public.Buyer):
    deadline, anchor, feasible, zone = 3, (.5,.65), .9, (.2,.8)
    def ratio(self, r): return self.s['reservation']


class PlateauFive(public.Buyer):
    deadline, anchor, feasible, zone = 5, (.5,.65), .9, (.2,.8)
    def ratio(self, r):
        return self.s['anchor']+(self.s['reservation']-self.s['anchor'])*min(1,r/2)


class StubbornLinear(public.Buyer):
    deadline, exponent, anchor, feasible, zone, stubborn = 10, 1., (.5,.65), .6, (.1,.7), 1.


class NoisyStationary(public.Buyer):
    deadline, anchor, feasible, zone = 4, (.5,.65), .9, (.2,.8)
    def ratio(self, r):
        return min(self.s['reservation'], self.s['reservation']-.015+.01*math.sin(2*r))


class BudgetRetreat(public.Buyer):
    deadline, anchor, feasible, zone = 6, (.5,.65), .9, (.2,.8)
    def ratio(self, r):
        progress = min(1,r/2)
        return self.s['anchor']+(self.s['reservation']-self.s['anchor'])*progress-(.04 if r>=3 else 0)


BUYERS = dict(early_convex4=EarlyConvex, linear7=LinearSeven, late_concave10=LateConcave,
              flat3=FlatThree, plateau5=PlateauFive, stubborn_linear=StubbornLinear,
              noisy_stationary4=NoisyStationary, budget_retreat6=BudgetRetreat)
