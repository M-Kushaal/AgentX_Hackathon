"""Test a closing offer on turn9, reserving turn10 for accept/walk.

On the penultimate turn, every offered line is priced at its legal minimum.
This maximizes the chance of accepting the same full basket one turn earlier;
it cannot make a buyer whose current limit is below that floor pay more.
"""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agentx.learned import Seller as TerminalSeller


class Seller(TerminalSeller):
    def _offer(self,target,reason,note=''):
        if self.turn == self.max_rounds-1:
            target=sum(qty*self.floors[sku] for sku,qty in self.basket.items())
            reason='penultimate_best_legal_quote'
        return super()._offer(target,reason,note)
