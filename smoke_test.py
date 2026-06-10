"""
End-to-end pipeline validation (NOT a real strategy).

Proves: parquet -> Nautilus bars -> BacktestEngine -> realistic fills/fees -> report.
A trivial "flip every N bars" strategy generates round-trip trades so you can confirm
the whole harness runs on your data before plugging in a real signal.

Run:  python smoke_test.py
"""
from __future__ import annotations

from decimal import Decimal

from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.backtest.models import OneTickSlippageFillModel, PerContractFeeModel
from nautilus_trader.config import LoggingConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.data import BarType
from nautilus_trader.model.objects import Money
from nautilus_trader.trading.strategy import Strategy, StrategyConfig

from instruments import build_mnq, SYMBOL_TABLE, GLBX
from data import load_bars


class FlipConfig(StrategyConfig, frozen=True):
    instrument_id: str
    bar_type: str
    every: int = 30
    size: int = 1


class FlipStrategy(Strategy):
    """Every `every` bars: if flat -> go long 1; else flatten. Pure plumbing test."""

    def __init__(self, config: FlipConfig):
        super().__init__(config)
        self.i = 0

    def on_start(self):
        self.instrument = self.cache.instrument(InstrumentId.from_str(self.config.instrument_id))
        self.subscribe_bars(BarType.from_str(self.config.bar_type))

    def on_bar(self, bar):
        self.i += 1
        if self.i % self.config.every != 0:
            return
        if self.portfolio.is_flat(self.instrument.id):
            self.submit_order(self.order_factory.market(
                instrument_id=self.instrument.id,
                order_side=OrderSide.BUY,
                quantity=self.instrument.make_qty(self.config.size),
            ))
        else:
            self.close_all_positions(self.instrument.id)


def main():
    engine = BacktestEngine(
        config=BacktestEngineConfig(
            trader_id="SMOKE-001",
            logging=LoggingConfig(log_level="ERROR"),
        )
    )
    engine.add_venue(
        venue=GLBX,
        oms_type=OmsType.NETTING,
        account_type=AccountType.MARGIN,
        base_currency=USD,
        starting_balances=[Money(100_000, USD)],
        default_leverage=Decimal(50),
        fill_model=OneTickSlippageFillModel(),
        fee_model=PerContractFeeModel(Money(Decimal("0.37"), USD)),
    )

    mnq = build_mnq()
    engine.add_instrument(mnq)
    bars, bar_type = load_bars(mnq, table=SYMBOL_TABLE["MNQ"], start="2024-01-01", end="2024-01-31")
    engine.add_data(bars)
    engine.add_strategy(FlipStrategy(FlipConfig(instrument_id=str(mnq.id), bar_type=str(bar_type))))

    engine.run()

    pos = engine.trader.generate_positions_report()
    fills = engine.trader.generate_order_fills_report()
    print(f"\ntotal fills: {len(fills)}   positions: {len(pos)}")
    print("pipeline OK" if len(fills) else "no fills - check your data")
    engine.dispose()


if __name__ == "__main__":
    main()
