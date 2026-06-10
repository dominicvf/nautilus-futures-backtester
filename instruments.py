"""
Instrument definitions for the backtester.

Each builder returns a Nautilus `FuturesContract` with the correct tick size and
dollar multiplier so PnL comes out in real dollars. `SYMBOL_TABLE` maps a symbol to
the parquet basename it loads from (see data.py).

Add your own instrument by copying one of the builders and registering it in
`BUILDERS` / `SYMBOL_TABLE` below.

Specs (CME):
  MNQ  tick 0.25 idx pts, $0.50/tick  -> multiplier $2 per 1.00 point
  MGC  tick 0.10 ($1.00/tick),  10 oz -> multiplier $10 per 1.00 move
"""
from __future__ import annotations

import pandas as pd

from nautilus_trader.model.instruments import FuturesContract
from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.enums import AssetClass

# Continuous synthetic contract: an always-active window wide enough to span any
# dataset, padded so every bar is tradable.
_ACTIVATION_NS = pd.Timestamp("2010-01-01", tz="UTC").value
_EXPIRATION_NS = pd.Timestamp("2035-01-01", tz="UTC").value

GLBX = Venue("GLBX")


def build_mnq() -> FuturesContract:
    """Micro E-mini Nasdaq-100 (feed it an NQ price series)."""
    sym = Symbol("MNQ")
    return FuturesContract(
        instrument_id=InstrumentId(symbol=sym, venue=GLBX),
        raw_symbol=sym,
        asset_class=AssetClass.INDEX,
        exchange="XCME",
        currency=USD,
        price_precision=2,
        price_increment=Price.from_str("0.25"),
        multiplier=Quantity.from_int(2),      # $2 per index point
        lot_size=Quantity.from_int(1),
        underlying="NQ",
        activation_ns=_ACTIVATION_NS,
        expiration_ns=_EXPIRATION_NS,
        ts_event=_ACTIVATION_NS,
        ts_init=_ACTIVATION_NS,
    )


def build_mgc() -> FuturesContract:
    """Micro Gold."""
    sym = Symbol("MGC")
    return FuturesContract(
        instrument_id=InstrumentId(symbol=sym, venue=GLBX),
        raw_symbol=sym,
        asset_class=AssetClass.COMMODITY,
        exchange="XCME",
        currency=USD,
        price_precision=1,
        price_increment=Price.from_str("0.1"),
        multiplier=Quantity.from_int(10),     # $10 per 1.00 move (10 troy oz)
        lot_size=Quantity.from_int(1),
        underlying="GC",
        activation_ns=_ACTIVATION_NS,
        expiration_ns=_EXPIRATION_NS,
        ts_event=_ACTIVATION_NS,
        ts_init=_ACTIVATION_NS,
    )


# symbol -> builder
BUILDERS = {
    "MNQ": build_mnq,
    "MGC": build_mgc,
}

# symbol -> parquet basename under the data dir (see data.py)
SYMBOL_TABLE = {
    "MNQ": "nq_1m",
    "MGC": "mgc_1m",
}
