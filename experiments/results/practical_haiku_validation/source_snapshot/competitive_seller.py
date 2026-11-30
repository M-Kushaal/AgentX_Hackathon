"""Competitive entry: ten seller turns, with a response to the tenth offer.

The original harness can accept that final buyer response; a counter can still
deadlock. No eleventh seller turn is requested or implemented.
"""
from agentx.settlement import CompetitiveSeller as Seller
