"""
Backtest runner.

Builds a Nautilus BacktestEngine with realistic costs (1-tick slippage + per-contract
commission), runs a strategy over real 1-min bars, and returns/print metrics.

    python backtest.py                                  # toy FVG example, MNQ, full data
    python backtest.py --symbol MGC --start 2024-01-01 --end 2024-12-31
    python backtest.py --strategy template              # the empty plug-in (no trades)
    python backtest.py --sl-ticks 60 --tp-ticks 120 --commission 0.62

`run()` is importable and returns a metrics dict — that's what optimize.py drives.
"""
from __future__ import annotations

import argparse
from decimal import Decimal

from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.backtest.models import OneTickSlippageFillModel, PerContractFeeModel
from nautilus_trader.config import LoggingConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.enums import AccountType, OmsType
from nautilus_trader.model.objects import Money

from instruments import BUILDERS, SYMBOL_TABLE, GLBX
from data import load_bars
from strategy import BracketStrategy, BracketConfig
from example_fvg import FVGStrategy, FVGConfig

# name -> (Strategy class, Config class)
STRATEGIES = {
    "example": (FVGStrategy, FVGConfig),
    "template": (BracketStrategy, BracketConfig),
}


class Backtester:
    """Reusable engine: loads data once, evaluates many strategy configs.

    Nautilus initializes its (process-global) logger when the first engine is built and
    only loads bars once — so for parameter studies you build ONE Backtester and call
    `evaluate()` per config, resetting state between runs rather than rebuilding.
    """

    def __init__(self, symbol="MNQ", start=None, end=None, roll_filter=True,
                 commission=0.37, balance=100_000, leverage=50, quiet=True):
        self.instrument = BUILDERS[symbol]()
        table = SYMBOL_TABLE[symbol]

        engine = BacktestEngine(
            config=BacktestEngineConfig(
                trader_id="BT-001",
                # Quiet by default: bar-based fills legitimately log benign
                # "no fills from book" at data edges. Set bypass_logging=False to debug.
                logging=LoggingConfig(bypass_logging=True),
            )
        )
        engine.add_venue(
            venue=GLBX,
            oms_type=OmsType.NETTING,
            account_type=AccountType.MARGIN,
            base_currency=USD,
            starting_balances=[Money(balance, USD)],
            default_leverage=Decimal(leverage),
            fill_model=OneTickSlippageFillModel(),
            fee_model=PerContractFeeModel(Money(Decimal(str(commission)), USD)),
        )
        engine.add_instrument(self.instrument)
        bars, self.bar_type = load_bars(
            self.instrument, table=table, start=start, end=end,
            exclude_roll_weeks=roll_filter, quiet=quiet,
        )
        engine.add_data(bars)
        self.engine = engine

    def evaluate(self, strategy="example", config_overrides=None) -> dict:
        strat_cls, cfg_cls = STRATEGIES[strategy]
        cfg = cfg_cls(
            instrument_id=str(self.instrument.id),
            bar_type=str(self.bar_type),
            **(config_overrides or {}),
        )
        self.engine.add_strategy(strat_cls(cfg))
        self.engine.run()
        metrics = _metrics(self.engine)
        self.engine.reset()              # reset account + data cursor for the next run
        self.engine.clear_strategies()   # drop this config so the next add is clean
        return metrics

    def dispose(self):
        self.engine.dispose()


def run(symbol="MNQ", start=None, end=None, roll_filter=True,
        commission=0.37, balance=100_000, leverage=50,
        strategy="example", config_overrides=None, quiet=True) -> dict:
    """Single backtest -> metrics dict (builds a Backtester, evaluates once, disposes)."""
    bt = Backtester(symbol, start, end, roll_filter, commission, balance, leverage, quiet)
    metrics = bt.evaluate(strategy, config_overrides)
    bt.dispose()
    return metrics


def _metrics(engine) -> dict:
    positions = engine.trader.generate_positions_report()
    closed = positions[positions["side"] == "FLAT"] if len(positions) else positions
    n = len(closed)
    out = {"n_trades": n, "net_pnl": 0.0, "win_rate": 0.0,
           "profit_factor": 0.0, "avg_win": 0.0, "avg_loss": 0.0}
    if n:
        pnl = closed["realized_pnl"].str.replace(" USD", "", regex=False).astype(float)
        wins, losses = pnl[pnl > 0], pnl[pnl < 0]
        gross_win, gross_loss = wins.sum(), abs(losses.sum())
        out["net_pnl"] = float(pnl.sum())
        out["win_rate"] = len(wins) / n
        out["avg_win"] = float(wins.mean()) if len(wins) else 0.0
        out["avg_loss"] = float(losses.mean()) if len(losses) else 0.0
        out["profit_factor"] = float(gross_win / gross_loss) if gross_loss else float("inf")
    return out


def _print_report(symbol, strategy, m):
    print(f"\n{'='*60}\n  backtest report - {strategy} on {symbol}\n{'='*60}")
    print(f"  closed trades: {m['n_trades']}")
    if m["n_trades"]:
        print(f"  net PnL      : {m['net_pnl']:.2f} USD")
        print(f"  win rate     : {m['win_rate']*100:.1f}%")
        print(f"  avg win/loss : {m['avg_win']:.2f} / {m['avg_loss']:.2f}")
        print(f"  profit factor: {m['profit_factor']:.2f}")
    else:
        print("  (no trades - the 'template' strategy is an empty plug-in; "
              "implement detect_signal())")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", default="MNQ", choices=list(BUILDERS))
    p.add_argument("--strategy", default="example", choices=list(STRATEGIES))
    p.add_argument("--start", default=None)
    p.add_argument("--end", default=None)
    p.add_argument("--no-roll-filter", action="store_true")
    p.add_argument("--commission", type=float, default=0.37)
    p.add_argument("--balance", type=int, default=100_000)
    p.add_argument("--leverage", type=int, default=50)
    p.add_argument("--sl-ticks", type=int, default=None)
    p.add_argument("--tp-ticks", type=int, default=None)
    a = p.parse_args()

    overrides = {}
    if a.sl_ticks is not None:
        overrides["sl_ticks"] = a.sl_ticks
    if a.tp_ticks is not None:
        overrides["tp_ticks"] = a.tp_ticks

    m = run(symbol=a.symbol, start=a.start, end=a.end, roll_filter=not a.no_roll_filter,
            commission=a.commission, balance=a.balance, leverage=a.leverage,
            strategy=a.strategy, config_overrides=overrides, quiet=False)
    _print_report(a.symbol, a.strategy, m)
