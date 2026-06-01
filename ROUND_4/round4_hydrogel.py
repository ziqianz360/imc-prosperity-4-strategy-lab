from datamodel import OrderDepth, Order, TradingState
from typing import Dict, List
import json
import math


PRODUCT = "HYDROGEL_PACK"
VELVET_PRODUCT = "VELVETFRUIT_EXTRACT"

BASE_FAIR = 10006.0
EDGE = 12.0
POSITION_LIMIT = 200
EARLY_POSITION_LIMIT = 80
MID_POSITION_LIMIT = 140
MID_RISK_TIMESTAMP = 100_000
FULL_RISK_TIMESTAMP = 200_000
INVENTORY_SKEW = 0.03
MAX_TAKE_PER_ITER = 50
EARLY_MAX_TAKE_PER_ITER = 5
LOCAL_EMA_ALPHA = 0.08
LOCAL_ENTRY_EDGE = 1.0
LOCAL_FILTER_TIMESTAMP = 100_000
EARLY_EMA_FAIR_WEIGHT = 0.20

MARK_SIGNAL_DECAY = 0.92
MARK_SIGNAL_CAP = 20.0
MARK_SIGNAL_TO_TICKS = 0.08
MARK_SHIFT_CAP = 10.0

VELVET_BASE_FAIR = 5252.0
VELVET_EDGE = 14.0
VELVET_POSITION_LIMIT = 200
VELVET_INVENTORY_SKEW = 0.04
VELVET_MAX_TAKE_PER_ITER = 30

VOUCHER_REFERENCE_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
    "VEV_5400": 5400,
    "VEV_5500": 5500,
}
VOUCHER_TRADE_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
}
VOUCHER_POSITION_LIMIT = 300
VOUCHER_MAX_TAKE_PER_ITER = 4
VOUCHER_TTE = 4.0 / 252.0
VOUCHER_EDGE = 0.5
VOUCHER_MAX_REFERENCE_VOL = 0.245
RICH_VOL_ADJUSTMENT = {
    "VEV_5200": 0.010,
    "VEV_5300": 0.012,
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class HydrogelTrader:
    """Hydrogel-only market-taking strategy with a small counterparty overlay."""

    def load_state(self, trader_data: str) -> Dict[str, float]:
        if not trader_data:
            return {"hydrogel_signal": 0.0}
        try:
            decoded = json.loads(trader_data)
        except Exception:
            return {"hydrogel_signal": 0.0}
        if not isinstance(decoded, dict):
            return {"hydrogel_signal": 0.0}
        strategy_state = {"hydrogel_signal": float(decoded.get("hydrogel_signal", 0.0))}
        if "hydrogel_mid_ema" in decoded:
            strategy_state["hydrogel_mid_ema"] = float(decoded["hydrogel_mid_ema"])
        return strategy_state

    def dump_state(self, strategy_state: Dict[str, float]) -> str:
        signal = clamp(strategy_state.get("hydrogel_signal", 0.0), -MARK_SIGNAL_CAP, MARK_SIGNAL_CAP)
        encoded = {"hydrogel_signal": round(signal, 4)}
        if "hydrogel_mid_ema" in strategy_state:
            encoded["hydrogel_mid_ema"] = round(strategy_state["hydrogel_mid_ema"], 4)
        return json.dumps(encoded, separators=(",", ":"))

    def get_mid(self, order_depth: OrderDepth):
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
        best_bid = max(order_depth.buy_orders)
        best_ask = min(order_depth.sell_orders)
        return (best_bid + best_ask) / 2.0

    def update_local_mid(self, state: TradingState, strategy_state: Dict[str, float]):
        if PRODUCT not in state.order_depths:
            return strategy_state.get("hydrogel_mid_ema")
        mid = self.get_mid(state.order_depths[PRODUCT])
        if mid is None:
            return strategy_state.get("hydrogel_mid_ema")

        previous = strategy_state.get("hydrogel_mid_ema")
        if previous is None:
            ema = mid
        else:
            ema = previous * (1.0 - LOCAL_EMA_ALPHA) + mid * LOCAL_EMA_ALPHA
        strategy_state["hydrogel_mid_ema"] = ema
        return ema

    def update_mark_signal(self, state: TradingState, strategy_state: Dict[str, float]) -> float:
        signal = strategy_state.get("hydrogel_signal", 0.0) * MARK_SIGNAL_DECAY

        for trade in state.market_trades.get(PRODUCT, []):
            buyer = trade.buyer or ""
            seller = trade.seller or ""
            qty = abs(int(trade.quantity))

            if buyer == "Mark 14" and seller == "Mark 38":
                signal += 0.5 * qty
            elif buyer == "Mark 38" and seller == "Mark 14":
                signal -= 0.5 * qty
            elif buyer == "Mark 22":
                signal -= 1.0 * qty
            elif seller == "Mark 22":
                signal += 1.0 * qty

        signal = clamp(signal, -MARK_SIGNAL_CAP, MARK_SIGNAL_CAP)
        strategy_state["hydrogel_signal"] = signal
        return clamp(signal * MARK_SIGNAL_TO_TICKS, -MARK_SHIFT_CAP, MARK_SHIFT_CAP)

    def effective_fair(self, position: int, mark_shift: float) -> float:
        return BASE_FAIR + mark_shift - INVENTORY_SKEW * position

    def position_limit(self, timestamp: int) -> int:
        if timestamp < MID_RISK_TIMESTAMP:
            return EARLY_POSITION_LIMIT
        if timestamp < FULL_RISK_TIMESTAMP:
            return MID_POSITION_LIMIT
        return POSITION_LIMIT

    def max_take_per_iter(self, timestamp: int) -> int:
        if timestamp < LOCAL_FILTER_TIMESTAMP:
            return EARLY_MAX_TAKE_PER_ITER
        return MAX_TAKE_PER_ITER

    def passes_local_entry_filter(self, timestamp: int, side: str, price: int, local_mid) -> bool:
        if local_mid is None or timestamp >= LOCAL_FILTER_TIMESTAMP:
            return True
        if side == "BUY":
            return price < local_mid - LOCAL_ENTRY_EDGE
        return price > local_mid + LOCAL_ENTRY_EDGE

    def get_orders(self, state: TradingState, mark_shift: float, local_mid=None) -> List[Order]:
        if PRODUCT not in state.order_depths:
            return []

        order_depth: OrderDepth = state.order_depths[PRODUCT]
        position = state.position.get(PRODUCT, 0)
        active_limit = self.position_limit(state.timestamp)
        working_position = position
        fair = self.effective_fair(position, mark_shift)
        if local_mid is not None and state.timestamp < LOCAL_FILTER_TIMESTAMP:
            fair = fair * (1.0 - EARLY_EMA_FAIR_WEIGHT) + local_mid * EARLY_EMA_FAIR_WEIGHT
        remaining_take = self.max_take_per_iter(state.timestamp)
        orders: List[Order] = []

        for price, quantity in sorted(order_depth.sell_orders.items()):
            if remaining_take <= 0 or price >= fair - EDGE:
                break
            if not self.passes_local_entry_filter(state.timestamp, "BUY", price, local_mid):
                continue
            room_to_buy = active_limit - working_position
            if room_to_buy <= 0:
                break
            qty = min(room_to_buy, -quantity, remaining_take)
            if qty > 0:
                orders.append(Order(PRODUCT, price, qty))
                working_position += qty
                remaining_take -= qty

        for price, quantity in sorted(order_depth.buy_orders.items(), reverse=True):
            if remaining_take <= 0 or price <= fair + EDGE:
                break
            if not self.passes_local_entry_filter(state.timestamp, "SELL", price, local_mid):
                continue
            room_to_sell = active_limit + working_position
            if room_to_sell <= 0:
                break
            qty = min(room_to_sell, quantity, remaining_take)
            if qty > 0:
                orders.append(Order(PRODUCT, price, -qty))
                working_position -= qty
                remaining_take -= qty

        return orders


class VelvetTrader:
    """Velvetfruit mean-reversion taker; deliberately independent from vouchers."""

    def effective_fair(self, position: int) -> float:
        return VELVET_BASE_FAIR - VELVET_INVENTORY_SKEW * position

    def get_orders(self, state: TradingState) -> List[Order]:
        if VELVET_PRODUCT not in state.order_depths:
            return []

        order_depth: OrderDepth = state.order_depths[VELVET_PRODUCT]
        position = state.position.get(VELVET_PRODUCT, 0)
        working_position = position
        fair = self.effective_fair(position)
        remaining_take = VELVET_MAX_TAKE_PER_ITER
        orders: List[Order] = []

        for price, quantity in sorted(order_depth.sell_orders.items()):
            if remaining_take <= 0 or price >= fair - VELVET_EDGE:
                break
            room_to_buy = VELVET_POSITION_LIMIT - working_position
            if room_to_buy <= 0:
                break
            qty = min(room_to_buy, -quantity, remaining_take)
            if qty > 0:
                orders.append(Order(VELVET_PRODUCT, price, qty))
                working_position += qty
                remaining_take -= qty

        for price, quantity in sorted(order_depth.buy_orders.items(), reverse=True):
            if remaining_take <= 0 or price <= fair + VELVET_EDGE:
                break
            room_to_sell = VELVET_POSITION_LIMIT + working_position
            if room_to_sell <= 0:
                break
            qty = min(room_to_sell, quantity, remaining_take)
            if qty > 0:
                orders.append(Order(VELVET_PRODUCT, price, -qty))
                working_position -= qty
                remaining_take -= qty

        return orders


def normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def call_price(underlying: float, strike: float, volatility: float) -> float:
    intrinsic = max(underlying - strike, 0.0)
    if volatility <= 0:
        return intrinsic
    vol_time = volatility * math.sqrt(VOUCHER_TTE)
    if vol_time <= 0:
        return intrinsic
    d1 = (math.log(underlying / strike) + 0.5 * volatility * volatility * VOUCHER_TTE) / vol_time
    d2 = d1 - vol_time
    return underlying * normal_cdf(d1) - strike * normal_cdf(d2)


def implied_volatility(underlying: float, strike: float, price: float) -> float:
    intrinsic = max(underlying - strike, 0.0)
    if price <= intrinsic + 0.01:
        return 0.0
    low = 0.001
    high = 3.0
    for _ in range(35):
        mid = (low + high) / 2.0
        if call_price(underlying, strike, mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


class VoucherTrader:
    """Small short-vol overlay for persistently rich 5200/5300 vouchers."""

    def get_mid(self, order_depth: OrderDepth):
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
        return (max(order_depth.buy_orders) + min(order_depth.sell_orders)) / 2.0

    def reference_vol(self, state: TradingState):
        underlying_depth = state.order_depths.get(VELVET_PRODUCT)
        if underlying_depth is None:
            return None, None
        underlying = self.get_mid(underlying_depth)
        if underlying is None:
            return None, None

        vols = []
        for product, strike in VOUCHER_REFERENCE_PRODUCTS.items():
            depth = state.order_depths.get(product)
            if depth is None:
                continue
            mid = self.get_mid(depth)
            if mid is None:
                continue
            vol = implied_volatility(underlying, strike, mid)
            if 0.10 <= vol <= 0.60:
                vols.append(vol)
        if len(vols) < 3:
            return underlying, None
        vols.sort()
        return underlying, vols[len(vols) // 2]

    def get_orders(self, state: TradingState) -> Dict[str, List[Order]]:
        underlying, vol = self.reference_vol(state)
        if underlying is None or vol is None:
            return {}
        if vol > VOUCHER_MAX_REFERENCE_VOL:
            return {}

        result: Dict[str, List[Order]] = {}
        for product, strike in VOUCHER_TRADE_PRODUCTS.items():
            depth = state.order_depths.get(product)
            if depth is None:
                continue
            fair = call_price(underlying, strike, max(0.01, vol - RICH_VOL_ADJUSTMENT[product]))
            position = state.position.get(product, 0)
            working_position = position
            remaining_take = VOUCHER_MAX_TAKE_PER_ITER
            orders: List[Order] = []

            for price, quantity in sorted(depth.buy_orders.items(), reverse=True):
                if remaining_take <= 0 or price <= fair + VOUCHER_EDGE:
                    break
                room_to_sell = VOUCHER_POSITION_LIMIT + working_position
                if room_to_sell <= 0:
                    break
                qty = min(room_to_sell, quantity, remaining_take)
                if qty > 0:
                    orders.append(Order(product, price, -qty))
                    working_position -= qty
                    remaining_take -= qty

            if orders:
                result[product] = orders
        return result


class Trader:
    def __init__(self) -> None:
        self.hydrogel = HydrogelTrader()
        self.velvet = VelvetTrader()
        self.vouchers = VoucherTrader()

    def bid(self) -> int:
        return 15

    def run(self, state: TradingState):
        strategy_state = self.hydrogel.load_state(state.traderData)
        local_mid = self.hydrogel.update_local_mid(state, strategy_state)
        mark_shift = self.hydrogel.update_mark_signal(state, strategy_state)

        result: Dict[str, List[Order]] = {
            PRODUCT: self.hydrogel.get_orders(state, mark_shift, local_mid),
            VELVET_PRODUCT: self.velvet.get_orders(state),
        }
        result.update(self.vouchers.get_orders(state))

        trader_data = self.hydrogel.dump_state(strategy_state)
        conversions = 0
        return result, conversions, trader_data
