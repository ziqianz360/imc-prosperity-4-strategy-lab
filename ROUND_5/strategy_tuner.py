from __future__ import annotations

import argparse
import ast
import math
import os
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Dict, Iterable, List

from prosperity4bt.data import BacktestData, create_backtest_data, read_day_data
from prosperity4bt.datamodel import Order, OrderDepth, TradingState
from prosperity4bt.file_reader import FileSystemReader, PackageResourcesReader
from prosperity4bt.models import BacktestResult, SandboxLogRow, TradeMatchingMode
from prosperity4bt.runner import enforce_limits, match_orders, prepare_state, type_check_orders
from prosperity4bt.datamodel import Observation, Trade


POSITION_LIMIT = 10


@dataclass(frozen=True)
class StrategyConfig:
    product: str
    window: int
    edge: float
    start_frac: float
    mode: str = "take"
    qty: int = 10


class ConfigTrader:
    def __init__(self, configs: Iterable[StrategyConfig]):
        self.configs = {c.product: c for c in configs}
        self.active = set(self.configs)
        self.max_history = max((c.window for c in configs), default=1)

    def run(self, state: TradingState):
        cache = self._load_cache(state.traderData)
        result: Dict[str, List[Order]] = {}
        for product, order_depth in state.order_depths.items():
            orders: List[Order] = []
            mid = self._mid_price(order_depth)
            if product in self.active and mid is not None:
                history = cache.setdefault(product, [])
                history.append(mid)
                if len(history) > self.max_history:
                    del history[:-self.max_history]
                orders = self._orders(product, order_depth, state.position.get(product, 0), history, state.timestamp)
            result[product] = orders
        return result, 0, repr(cache)

    def _orders(
        self,
        product: str,
        order_depth: OrderDepth,
        position: int,
        history: List[float],
        timestamp: int,
    ) -> List[Order]:
        config = self.configs[product]
        if len(history) < config.window or not self._after_start(timestamp, config):
            return []
        fair = mean(history[-config.window:])
        orders: List[Order] = []
        buy_capacity = POSITION_LIMIT - position
        sell_capacity = POSITION_LIMIT + position
        if config.mode in {"take", "hybrid"}:
            for price, volume in sorted(order_depth.sell_orders.items()):
                if buy_capacity <= 0 or price > fair - config.edge:
                    break
                quantity = min(buy_capacity, -volume, config.qty)
                if quantity > 0:
                    orders.append(Order(product, price, quantity))
                    buy_capacity -= quantity
            for price, volume in sorted(order_depth.buy_orders.items(), reverse=True):
                if sell_capacity <= 0 or price < fair + config.edge:
                    break
                quantity = min(sell_capacity, volume, config.qty)
                if quantity > 0:
                    orders.append(Order(product, price, -quantity))
                    sell_capacity -= quantity
        if config.mode in {"passive", "hybrid"} and order_depth.buy_orders and order_depth.sell_orders:
            best_bid = max(order_depth.buy_orders)
            best_ask = min(order_depth.sell_orders)
            if buy_capacity > 0:
                price = min(int(fair - config.edge), best_ask - 1)
                if price > best_bid - 50:
                    orders.append(Order(product, price, min(buy_capacity, config.qty)))
            if sell_capacity > 0:
                price = max(int(fair + config.edge), best_bid + 1)
                if price < best_ask + 50:
                    orders.append(Order(product, price, -min(sell_capacity, config.qty)))
        return orders

    def _after_start(self, timestamp: int, config: StrategyConfig) -> bool:
        short_start = int(config.start_frac * 100_000)
        long_start = int(config.start_frac * 1_000_000)
        if timestamp < 100_000:
            return timestamp >= short_start
        return timestamp >= long_start

    def _mid_price(self, order_depth: OrderDepth) -> float | None:
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
        return (max(order_depth.buy_orders) + min(order_depth.sell_orders)) / 2

    def _load_cache(self, trader_data: str) -> Dict[str, List[float]]:
        if not trader_data:
            return {}
        try:
            raw = ast.literal_eval(trader_data)
        except Exception:
            return {}
        return raw if isinstance(raw, dict) else {}


def final_pnl(result) -> float:
    last_timestamp = result.activity_logs[-1].timestamp
    return sum(row.columns[-1] for row in result.activity_logs if row.timestamp == last_timestamp)


def max_drawdown(levels: list[float]) -> float:
    high = None
    drawdown = 0.0
    for value in levels:
        high = value if high is None else max(high, value)
        drawdown = max(drawdown, high - value)
    return drawdown


def fresh_data(base: BacktestData) -> BacktestData:
    trades = [
        Trade(t.symbol, t.price, t.quantity, t.buyer, t.seller, t.timestamp)
        for by_product in base.trades.values()
        for trades in by_product.values()
        for t in trades
    ]
    prices = [row for by_product in base.prices.values() for row in by_product.values()]
    observations = list(base.observations.values())
    return create_backtest_data(base.round_num, base.day_num, prices, trades, observations)


def narrow_data(base: BacktestData, products: set[str]) -> BacktestData:
    prices = [
        row
        for by_product in base.prices.values()
        for row in by_product.values()
        if row.product in products
    ]
    trades = [
        Trade(t.symbol, t.price, t.quantity, t.buyer, t.seller, t.timestamp)
        for by_product in base.trades.values()
        for product, trades in by_product.items()
        if product in products
        for t in trades
    ]
    return create_backtest_data(base.round_num, base.day_num, prices, trades, list(base.observations.values()))


def run_backtest_on_data(trader, base_data: BacktestData) -> tuple[float, float]:
    data = fresh_data(base_data)
    os.environ["PROSPERITY4BT_ROUND"] = str(data.round_num)
    os.environ["PROSPERITY4BT_DAY"] = str(data.day_num)
    trader_data = ""
    state = TradingState("", 0, {}, {}, {}, {}, {}, Observation({}, {}))
    result = BacktestResult(data.round_num, data.day_num, [], [], [])
    levels: list[float] = []
    for timestamp in sorted(data.prices.keys()):
        state.timestamp = timestamp
        state.traderData = trader_data
        prepare_state(state, data)
        orders, conversions, trader_data = trader.run(state)
        sandbox_row = SandboxLogRow(timestamp=timestamp, sandbox_log="", lambda_log="")
        result.sandbox_logs.append(sandbox_row)
        type_check_orders(orders)
        enforce_limits(state, data, orders, sandbox_row)
        match_orders(state, data, orders, result, TradeMatchingMode.all)
        total = 0.0
        for product in data.products:
            product_pnl = data.profit_loss[product]
            position = state.position.get(product, 0)
            if position:
                product_pnl += position * data.prices[timestamp][product].mid_price
            total += product_pnl
        levels.append(total)
    return (levels[-1] if levels else 0.0), max_drawdown(levels)


def load_validation_data(platform_root: str | None) -> tuple[list[BacktestData], BacktestData | None]:
    sample_reader = PackageResourcesReader()
    samples = [read_day_data(sample_reader, 5, day, False) for day in (2, 3, 4)]
    platform = None
    if platform_root is not None:
        platform = read_day_data(FileSystemReader(Path(platform_root)), 5, 99, False)
    return samples, platform


def run_config(
    configs: list[StrategyConfig],
    platform_root: str | None,
    loaded: tuple[list[BacktestData], BacktestData | None] | None = None,
) -> tuple[list[float], float, float]:
    sample_data, platform_data = loaded if loaded is not None else load_validation_data(platform_root)
    sample_runs = [run_backtest_on_data(ConfigTrader(configs), data) for data in sample_data]
    sample_pnls = [pnl for pnl, _ in sample_runs]
    platform_pnl = float("nan")
    if platform_data is not None:
        platform_pnl, platform_dd = run_backtest_on_data(ConfigTrader(configs), platform_data)
    max_dd = max([dd for _, dd in sample_runs] + ([platform_dd] if platform_data is not None else []))
    return sample_pnls, platform_pnl, max_dd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform-root", default="platform_data")
    args = parser.parse_args()

    base_products = [
        "ROBOT_DISHES",
        "OXYGEN_SHAKE_CHOCOLATE",
        "PANEL_2X2",
        "MICROCHIP_RECTANGLE",
        "PEBBLES_XL",
        "PEBBLES_L",
        "PEBBLES_S",
        "UV_VISOR_YELLOW",
        "SNACKPACK_RASPBERRY",
    ]
    candidates = []
    for product in base_products:
        for mode in ("take", "passive", "hybrid"):
            for window in (20, 50, 100, 200, 500):
                for edge in (2.0, 5.0, 10.0, 15.0, 25.0):
                    for start_frac in (0.0, 0.3, 0.5, 0.7):
                        candidates.append(StrategyConfig(product, window, edge, start_frac, mode))

    print("single_config,sample_total,sample_min,platform,max_dd,sample_days")
    loaded = load_validation_data(args.platform_root)
    for config in candidates:
        sample_pnls, platform_pnl, max_dd = run_config([config], args.platform_root, loaded)
        if platform_pnl < 1000 and sum(sample_pnls) < 5000:
            continue
        print(
            f"{config},{sum(sample_pnls):.0f},{min(sample_pnls):.0f},"
            f"{platform_pnl if math.isfinite(platform_pnl) else float('nan'):.0f},{max_dd:.0f},{sample_pnls}",
            flush=True,
        )


if __name__ == "__main__":
    main()
