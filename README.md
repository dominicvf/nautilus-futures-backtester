# Nautilus Futures Backtester

A small, self-contained backtesting + optimization harness for intraday futures
strategies, built on [Nautilus Trader](https://nautilustrader.io) (free, open-source).

It handles all the plumbing — engine, realistic fills & fees, SL/TP brackets, an
optional session-time filter, a stats report, and a parameter optimizer — so you only
write a signal. A toy example signal ships so everything runs out of the box.

## What's here
| File | Purpose |
|---|---|
| `instruments.py` | Futures contract defs (tick size, $ multiplier). MNQ + MGC included. |
| `data.py` | Load OHLCV parquet → Nautilus bars; UTC handling; roll-week gap filter. |
| `strategy.py` | `BracketStrategy` base — **implement `detect_signal()` here.** |
| `example_fvg.py` | Toy 3-candle FVG signal so the backtester/optimizer trade out of the box. |
| `backtest.py` | Run a backtest; prints win rate / PF / net PnL. `run()` returns metrics. |
| `optimize.py` | Sweep bracket/session params (Optuna TPE, or grid) to maximize an objective. |
| `smoke_test.py` | Plumbing test (flip strategy) — confirms data → engine → fills work. |

> The example signal is a deliberately naive public-textbook pattern, **not a profitable
> edge** — it's there to demonstrate the harness. Replace it with your own.

## Setup
```bash
pip install -r requirements.txt
```

## Bring your own data
Drop a 1-minute OHLCV parquet in `data/` named after the symbol's table
(`data/nq_1m.parquet` for MNQ, `data/mgc_1m.parquet` for MGC). Required columns:

```
ts, open, high, low, close, volume
```

`ts` may be timezone-aware (any zone — converted to UTC) or naive (assumed UTC).
Parquets are gitignored. Point at a different folder with `BACKTEST_DATA=/path/to/dir`.

No parquet handy? Any source of 1-min futures bars works — export from your data
vendor / broker to parquet with those columns.

## Run
```bash
# 1) prove the pipeline works on your data
python smoke_test.py

# 2) backtest the toy example (or the empty template)
python backtest.py --symbol MNQ --start 2024-01-01 --end 2024-12-31
python backtest.py --strategy template          # empty plug-in: no trades until you code it

# 3) optimize the bracket / signal params
python optimize.py --trials 100 --objective profit_factor --min-trades 30
python optimize.py --grid                         # exhaustive grid, no Optuna needed
```

## Write your own strategy
Subclass `BracketStrategy` and implement `detect_signal(self, bar) -> "LONG" | "SHORT" | None`.
Everything else (entry, SL/TP bracket, one-position guard, session filter, sizing) is
handled. Available context inside the method:

- `self.history` — recent bars (deque, newest last); `float(bar.open/high/low/close)`, `bar.volume`
- `self.ny_time(bar)` — bar timestamp in America/New_York (for session/killzone logic)
- tune via config: `sl_ticks`, `tp_ticks`, `session_start/end`, `trade_size`

See `example_fvg.py` for a minimal worked example, then register your class in
`backtest.py:STRATEGIES`.

## Realism (already wired)
- `OneTickSlippageFillModel` — 1 tick of slippage on every fill
- `PerContractFeeModel` — per-side commission (default $0.37, `--commission` to change)
- Bar-based execution, MARGIN account, NETTING OMS

## Notes
- **Roll gaps:** continuous front-month futures series jump at quarterly contract rolls,
  creating phantom patterns. `exclude_roll_weeks=True` (default) drops those days.
- Nautilus pins `pandas` to the 2.x line.
