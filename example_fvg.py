"""
Toy example signal: 3-candle Fair Value Gap (FVG) continuation.

This exists ONLY to give the backtester and optimizer something that actually trades
out of the box. It is a deliberately naive, public-textbook pattern — NOT a researched
or profitable edge. Replace `detect_signal` with your own logic.

Pattern (bullish FVG): across the last 3 closed bars c1, c2, c3 (oldest->newest), a gap
exists when c1.high < c3.low (price displaced up leaving an untouched gap). We treat that
as upward momentum and go LONG. Mirror for bearish (c1.low > c3.high) -> SHORT.
"""
from __future__ import annotations

from strategy import BracketConfig, BracketStrategy


class FVGConfig(BracketConfig, frozen=True):
    min_gap_ticks: int = 4       # ignore gaps smaller than this (noise filter)


class FVGStrategy(BracketStrategy):
    def detect_signal(self, bar) -> str | None:
        if len(self.history) < 3:
            return None
        c1, c2, c3 = self.history[-3], self.history[-2], self.history[-1]
        tick = float(self.instrument.price_increment)
        min_gap = self.config.min_gap_ticks * tick

        c1_high, c1_low = float(c1.high), float(c1.low)
        c3_high, c3_low = float(c3.high), float(c3.low)

        if c3_low - c1_high >= min_gap:      # bullish FVG (gap up)
            return "LONG"
        if c1_low - c3_high >= min_gap:      # bearish FVG (gap down)
            return "SHORT"
        return None
