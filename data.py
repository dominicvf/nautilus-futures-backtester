"""
Load 1-minute OHLCV bars from a parquet file into Nautilus Bar objects.

Bring your own data: drop a parquet at `data/<table>.parquet` (e.g. data/nq_1m.parquet)
with columns:  ts, open, high, low, close, volume
  * `ts` may be tz-aware (any zone) or tz-naive. Tz-aware is converted to UTC;
    tz-naive is ASSUMED UTC. Nautilus works in UTC internally; re-localise inside
    your strategy if you need a specific session zone (see strategy.py `ny_time`).

Override the data directory with the BACKTEST_DATA env var.

`exclude_roll_weeks` drops calendar days containing an abnormal overnight gap — useful
for continuous front-month futures series that jump at quarterly contract rolls (those
gaps otherwise create phantom patterns).
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pandas as pd

from nautilus_trader.model.data import BarType
from nautilus_trader.persistence.wranglers import BarDataWrangler


def _data_dir() -> str:
    return os.environ.get("BACKTEST_DATA") or str(Path(__file__).resolve().parent / "data")


def _parquet_path(table: str) -> str:
    return os.path.join(_data_dir(), f"{table}.parquet")


def _load_df(table: str, start: str | None, end: str | None) -> pd.DataFrame:
    """Return a UTC-indexed OHLCV frame for `table`."""
    path = _parquet_path(table)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"OHLCV parquet not found: {path}\n"
            f"  Drop a `{table}.parquet` (cols: ts,open,high,low,close,volume) in the data dir,\n"
            f"  or set $BACKTEST_DATA to the directory that holds it."
        )

    con = duckdb.connect()
    df = con.execute(
        f"SELECT ts, open, high, low, close, volume FROM read_parquet('{path}') ORDER BY ts"
    ).df()
    con.close()

    ts = pd.to_datetime(df["ts"])
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize("UTC")
    else:
        ts = ts.dt.tz_convert("UTC")
    df = df.drop(columns=["ts"])
    df.index = ts
    df.index.name = "timestamp"

    if start:
        df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if end:
        df = df[df.index <= pd.Timestamp(end, tz="UTC")]
    return df


def _drop_roll_weeks(df: pd.DataFrame, gap_pct: float = 0.75) -> pd.DataFrame:
    """Drop whole UTC days containing an abnormal overnight gap (contract roll).

    A roll gap is a bar whose open jumps from the previous close by more than
    `gap_pct` percent. We remove every bar on that calendar day to be safe.
    """
    prev_close = df["close"].shift(1)
    gap = (df["open"] - prev_close).abs() / prev_close * 100.0
    roll_days = df.index[gap > gap_pct].normalize().unique()
    if len(roll_days) == 0:
        return df
    mask = ~df.index.normalize().isin(roll_days)
    return df[mask]


def load_bars(
    instrument,
    table: str,
    start: str | None = None,
    end: str | None = None,
    exclude_roll_weeks: bool = True,
    bar_spec: str = "1-MINUTE-LAST-EXTERNAL",
    quiet: bool = False,
):
    """Load bars for `instrument` from `table` -> (list[Bar], BarType).

    start/end are ISO strings, e.g. '2024-01-01' / '2024-03-31'.
    """
    df = _load_df(table, start, end)
    if exclude_roll_weeks:
        before = len(df)
        df = _drop_roll_weeks(df)
        dropped = before - len(df)
        if dropped and not quiet:
            print(f"  roll-week filter: dropped {dropped:,} bars ({before:,} -> {len(df):,})")

    bar_type = BarType.from_str(f"{instrument.id}-{bar_spec}")
    wrangler = BarDataWrangler(bar_type, instrument)
    bars = wrangler.process(df)
    if not quiet:
        print(f"  loaded {len(bars):,} bars for {instrument.id} [{df.index[0]} -> {df.index[-1]}]")
    return bars, bar_type
