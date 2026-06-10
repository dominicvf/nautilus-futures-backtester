"""
Bracket strategy base — the harness your signal plugs into.

`BracketStrategy` handles everything around the signal: one-position guard, an optional
session-time filter, and SL/TP bracket submission. You only implement `detect_signal()`.

Plug-in contract:
    detect_signal(self, bar) -> "LONG" | "SHORT" | None
        Called once per closed bar. Return a side to enter (a bracket order with
        SL/TP is submitted for you), or None to do nothing.

    self.history : deque[Bar]  -- recent bars (most recent last)
    bar.open/high/low/close    -- Nautilus Price objects; float(bar.close) for math
    self.ny_time(bar)          -- bar timestamp in America/New_York (for session logic)

See example_fvg.py for a worked (toy) signal, or subclass and override detect_signal.
"""
from __future__ import annotations

from collections import deque
from datetime import time

import pandas as pd

from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import OrderSide, OrderType, TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy, StrategyConfig


class BracketConfig(StrategyConfig, frozen=True):
    instrument_id: str
    bar_type: str
    trade_size: int = 1
    sl_ticks: int = 40           # stop distance in ticks
    tp_ticks: int = 80           # target distance in ticks (2R default)
    # Session filter in New York time. Set both to None to trade 24h.
    session_start: str | None = "07:00"
    session_end: str | None = "11:00"
    max_history: int = 500       # bars kept in memory for pattern lookback


class BracketStrategy(Strategy):
    def __init__(self, config: BracketConfig):
        super().__init__(config)
        self.instrument = None
        self.history: deque = deque(maxlen=config.max_history)
        self._sess_start = _parse_time(config.session_start)
        self._sess_end = _parse_time(config.session_end)

    # ---- lifecycle -------------------------------------------------------
    def on_start(self):
        self.instrument = self.cache.instrument(InstrumentId.from_str(self.config.instrument_id))
        self.subscribe_bars(BarType.from_str(self.config.bar_type))

    def on_bar(self, bar):
        self.history.append(bar)

        if not self._in_session(bar):
            return
        if not self.portfolio.is_flat(self.instrument.id):   # one position at a time
            return

        side = self.detect_signal(bar)
        if side == "LONG":
            self._enter(OrderSide.BUY, bar)
        elif side == "SHORT":
            self._enter(OrderSide.SELL, bar)

    # ---- YOUR SIGNAL GOES HERE ------------------------------------------
    def detect_signal(self, bar) -> str | None:
        """Return 'LONG', 'SHORT', or None. Override in a subclass."""
        return None

    # ---- helpers ---------------------------------------------------------
    def _enter(self, side: OrderSide, bar):
        tick = float(self.instrument.price_increment)
        px = float(bar.close)
        if side == OrderSide.BUY:
            sl = self.instrument.make_price(px - self.config.sl_ticks * tick)
            tp = self.instrument.make_price(px + self.config.tp_ticks * tick)
        else:
            sl = self.instrument.make_price(px + self.config.sl_ticks * tick)
            tp = self.instrument.make_price(px - self.config.tp_ticks * tick)

        bracket = self.order_factory.bracket(
            instrument_id=self.instrument.id,
            order_side=side,
            quantity=self.instrument.make_qty(self.config.trade_size),
            entry_order_type=OrderType.MARKET,
            time_in_force=TimeInForce.GTC,
            sl_trigger_price=sl,
            tp_price=tp,
        )
        self.submit_order_list(bracket)

    def ny_time(self, bar):
        return pd.Timestamp(bar.ts_event, tz="UTC").tz_convert("America/New_York")

    def _in_session(self, bar) -> bool:
        if self._sess_start is None or self._sess_end is None:
            return True
        t = self.ny_time(bar).time()
        return self._sess_start <= t <= self._sess_end


def _parse_time(s: str | None):
    if not s:
        return None
    hh, mm = s.split(":")
    return time(int(hh), int(mm))
