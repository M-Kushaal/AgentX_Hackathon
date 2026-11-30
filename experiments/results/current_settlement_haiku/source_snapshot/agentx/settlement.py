"""Preserve quote headroom while retaining normal mode's last-turn closure."""
from .opportunity import Seller as PreviousNormal, CompetitiveSeller as PreviousCompetitive
from .learned import CompetitiveSeller as PlateauPolicy

class NormalHeadroomMixin:
    def _offer(self,target,reason,note=''):
        if 5<=self.turn<self.max_rounds-1 and self.last_offer and self.observations:
            floor=sum(q*self.floors[s] for s,q in self.basket.items())
            listed=sum(q*self.store[s]['price'] for s,q in self.basket.items())
            if self.observations[-1][1]<floor and target<=floor:
                previous=sum(i['qty']*i['unit_price'] for i in self.last_offer)
                target=max(target,previous-.02*(listed-floor))
        return super()._offer(target,reason,note)

class _ObservedProgressMixin:
    def take_current_bid(self,listed):
        # A genuinely stationary legal buyer gets the original immediate
        # close. One repeated price merits patience only after actual growth.
        if not any(b1>b0 for (_,b0),(_,b1) in zip(self.observations,self.observations[1:])):
            return PlateauPolicy.take_current_bid(self,listed)
        return super().take_current_bid(listed)

class CompetitiveSeller(_ObservedProgressMixin,PreviousCompetitive):
    """Preserve immediate plateau closing when no earlier growth was seen."""

class Seller(_ObservedProgressMixin,NormalHeadroomMixin,PreviousNormal):
    """Headroom expires before the final offer; turn10 remains accept/walk."""

StrictTerminalSeller=Seller
