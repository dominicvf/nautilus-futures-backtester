"""
Parameter optimizer for the bracket harness.

Sweeps the strategy's bracket/session parameters and reports the configs that maximise
the objective (default: profit factor, with a minimum-trades guard so degenerate
1-trade configs don't win). Uses Optuna (TPE) if installed, else a deterministic grid.

    python optimize.py                                  # 100 TPE trials, MNQ, full data
    python optimize.py --trials 50 --objective net_pnl --symbol MGC
    python optimize.py --start 2024-01-01 --end 2024-12-31 --min-trades 30

This optimizes the TOY example signal (example_fvg.py). Point it at your own strategy
by editing SEARCH_SPACE and the `strategy=` arg in `_evaluate`.
"""
from __future__ import annotations

import argparse
import itertools

from backtest import Backtester

# param name -> (low, high, step) for the search
SEARCH_SPACE = {
    "sl_ticks": (20, 120, 10),
    "tp_ticks": (20, 240, 20),
    "min_gap_ticks": (2, 12, 2),
}


def _score(metrics, objective, min_trades) -> float:
    if metrics["n_trades"] < min_trades:
        return -1e9                      # penalize too-few-trades configs
    val = metrics[objective]
    return -1e9 if val == float("inf") else val


def _grid(bt, args):
    keys = list(SEARCH_SPACE)
    ranges = [range(lo, hi + 1, step) for lo, hi, step in SEARCH_SPACE.values()]
    best, best_score, best_m = None, -1e18, None
    combos = list(itertools.product(*ranges))
    print(f"  grid: {len(combos)} combinations")
    for i, vals in enumerate(combos, 1):
        params = dict(zip(keys, vals))
        m = bt.evaluate(strategy="example", config_overrides=params)
        s = _score(m, args.objective, args.min_trades)
        if s > best_score:
            best, best_score, best_m = params, s, m
        print(f"  [{i}/{len(combos)}] {params} -> {args.objective}={m[args.objective]:.3f} "
              f"(trades={m['n_trades']})")
    return best, best_m


def _optuna(bt, args):
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)

    def objective(trial):
        params = {}
        for name, (lo, hi, step) in SEARCH_SPACE.items():
            params[name] = trial.suggest_int(name, lo, hi, step=step)
        m = bt.evaluate(strategy="example", config_overrides=params)
        trial.set_user_attr("n_trades", m["n_trades"])
        trial.set_user_attr("net_pnl", m["net_pnl"])
        return _score(m, args.objective, args.min_trades)

    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=args.trials, show_progress_bar=True)
    best = study.best_params
    best_m = bt.evaluate(strategy="example", config_overrides=best)
    return best, best_m


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", default="MNQ")
    p.add_argument("--start", default=None)
    p.add_argument("--end", default=None)
    p.add_argument("--no-roll-filter", action="store_true")
    p.add_argument("--commission", type=float, default=0.37)
    p.add_argument("--objective", default="profit_factor",
                   choices=["profit_factor", "net_pnl", "win_rate"])
    p.add_argument("--min-trades", type=int, default=20)
    p.add_argument("--trials", type=int, default=100)
    p.add_argument("--grid", action="store_true", help="force exhaustive grid (skip Optuna)")
    args = p.parse_args()

    bt = Backtester(
        symbol=args.symbol, start=args.start, end=args.end,
        roll_filter=not args.no_roll_filter, commission=args.commission, quiet=False,
    )
    try:
        try:
            best, best_m = (_grid(bt, args) if args.grid else _optuna(bt, args))
        except ImportError:
            print("  optuna not installed -> falling back to grid search "
                  "(pip install optuna for TPE)")
            best, best_m = _grid(bt, args)
    finally:
        bt.dispose()

    print(f"\n{'='*60}\n  BEST ({args.objective})\n{'='*60}")
    print(f"  params : {best}")
    print(f"  trades : {best_m['n_trades']}")
    print(f"  net PnL: {best_m['net_pnl']:.2f} USD")
    print(f"  PF     : {best_m['profit_factor']:.2f}   win rate: {best_m['win_rate']*100:.1f}%")


if __name__ == "__main__":
    main()
