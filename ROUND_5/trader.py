from __future__ import annotations

import json
from statistics import mean
from typing import Dict, List

from datamodel import Order, OrderDepth, TradingState


POSITION_LIMIT = 10
STRATEGIES = {
    "ROBOT_DISHES": {"window": 100, "edge": 15.0, "start_frac": 0.7, "mode": "take"},
    "OXYGEN_SHAKE_CHOCOLATE": {"window": 500, "edge": 25.0, "start_frac": 0.0, "mode": "take", "max_order": 10},
    "GALAXY_SOUNDS_SOLAR_WINDS": {"window": 500, "edge": 10.0, "start_frac": 0.3, "mode": "passive"},
    "SLEEP_POD_COTTON": {"window": 100, "edge": 15.0, "start_frac": 0.3, "mode": "passive"},
    "SLEEP_POD_SUEDE": {"window": 100, "edge": 25.0, "start_frac": 0.0, "mode": "passive"},
    "SLEEP_POD_POLYESTER": {"window": 500, "edge": 25.0, "start_frac": 0.3, "mode": "passive"},
    "PEBBLES_S": {"window": 200, "edge": 5.0, "start_frac": 0.0, "mode": "passive"},
    "PEBBLES_M": {"window": 500, "edge": 15.0, "start_frac": 0.5, "mode": "take"},
    "PEBBLES_XL": {"window": 100, "edge": 15.0, "start_frac": 0.3, "mode": "passive", "max_order": 5},
    "MICROCHIP_SQUARE": {"window": 500, "edge": 15.0, "start_frac": 0.3, "mode": "passive"},
    "OXYGEN_SHAKE_EVENING_BREATH": {"window": 500, "edge": 25.0, "start_frac": 0.0, "mode": "take", "max_order": 10},
    "SNACKPACK_RASPBERRY": {"window": 500, "edge": 25.0, "start_frac": 0.3, "mode": "take"},
}
ACTIVE_PRODUCTS = set(STRATEGIES)
MAX_HISTORY = max(config["window"] for config in STRATEGIES.values())


class Trader:
    def bid(self) -> int:
        return 15

    def run(self, state: TradingState):
        cache = self._load_cache(state.traderData)
        result: Dict[str, List[Order]] = {}

        for product, order_depth in state.order_depths.items():
            orders: List[Order] = []
            mid = self._mid_price(order_depth)
            if product in ACTIVE_PRODUCTS and mid is not None:
                history = cache.setdefault(product, [])
                history.append(mid)
                if len(history) > MAX_HISTORY:
                    del history[:-MAX_HISTORY]

            if product in STRATEGIES and mid is not None:
                orders = self._trade_mean_reversion(
                    product,
                    order_depth,
                    state.position.get(product, 0),
                    cache[product],
                    state.timestamp,
                    STRATEGIES[product],
                )

            result[product] = orders

        trader_data = json.dumps(cache, separators=(",", ":"))
        return result, 0, trader_data

    def _trade_mean_reversion(
        self,
        product: str,
        order_depth: OrderDepth,
        position: int,
        history: List[float],
        timestamp: int,
        config: Dict[str, float],
    ) -> List[Order]:
        window = int(config["window"])
        if len(history) < window or not self._is_after_start(timestamp, config):
            return []

        fair = mean(history[-window:])
        edge = float(config["edge"])
        mode = str(config["mode"])
        max_order = int(config.get("max_order", POSITION_LIMIT * 2))
        orders: List[Order] = []
        buy_capacity = POSITION_LIMIT - position
        sell_capacity = POSITION_LIMIT + position

        if mode in {"take", "hybrid"}:
            for price, volume in sorted(order_depth.sell_orders.items()):
                if buy_capacity <= 0 or price > fair - edge:
                    break
                quantity = min(buy_capacity, -volume, max_order)
                if quantity > 0:
                    orders.append(Order(product, price, quantity))
                    buy_capacity -= quantity

            for price, volume in sorted(order_depth.buy_orders.items(), reverse=True):
                if sell_capacity <= 0 or price < fair + edge:
                    break
                quantity = min(sell_capacity, volume, max_order)
                if quantity > 0:
                    orders.append(Order(product, price, -quantity))
                    sell_capacity -= quantity

        if mode in {"passive", "hybrid"} and order_depth.buy_orders and order_depth.sell_orders:
            best_bid = max(order_depth.buy_orders)
            best_ask = min(order_depth.sell_orders)
            if buy_capacity > 0:
                price = min(int(fair - edge), best_ask - 1)
                if price > best_bid - 50:
                    orders.append(Order(product, price, min(buy_capacity, max_order)))
            if sell_capacity > 0:
                price = max(int(fair + edge), best_bid + 1)
                if price < best_ask + 50:
                    orders.append(Order(product, price, -min(sell_capacity, max_order)))

        return orders

    def _mid_price(self, order_depth: OrderDepth) -> float | None:
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
        best_bid = max(order_depth.buy_orders)
        best_ask = min(order_depth.sell_orders)
        return (best_bid + best_ask) / 2

    def _is_after_start(self, timestamp: int, config: Dict[str, float]) -> bool:
        start_frac = float(config["start_frac"])
        short_session_start = int(start_frac * 100_000)
        long_session_start = int(start_frac * 1_000_000)
        if timestamp < 100_000:
            return timestamp >= short_session_start
        return timestamp >= long_session_start

    def _load_cache(self, trader_data: str) -> Dict[str, List[float]]:
        if not trader_data:
            return {}
        try:
            raw = json.loads(trader_data)
        except Exception:
            return {}
        if not isinstance(raw, dict):
            return {}
        out: Dict[str, List[float]] = {}
        for product, values in raw.items():
            if isinstance(product, str) and isinstance(values, list):
                out[product] = [float(v) for v in values[-MAX_HISTORY:] if isinstance(v, (int, float))]
        return out
