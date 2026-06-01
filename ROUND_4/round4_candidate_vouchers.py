from datamodel import Order, OrderDepth, TradingState
from typing import Dict, List
import math

from round4_hydrogel import (
    HydrogelTrader,
    PRODUCT as HYDROGEL_PRODUCT,
    VelvetTrader,
    VELVET_PRODUCT,
)


REFERENCE_OPTION_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
    "VEV_5400": 5400,
    "VEV_5500": 5500,
}
TRADE_OPTION_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
}
OPTION_POSITION_LIMIT = 300
OPTION_MAX_TAKE_PER_ITER = 4
OPTION_TTE = 4.0 / 252.0
OPTION_PRICE_EDGE = {
    "VEV_5200": 0.5,
    "VEV_5300": 0.5,
    "VEV_5400": 1.0,
    "VEV_5500": 1.0,
}
MAX_REFERENCE_VOL = 0.245
RICH_VOL_ADJUSTMENT = {
    "VEV_5200": 0.010,
    "VEV_5300": 0.012,
}


def normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def call_price(underlying: float, strike: float, volatility: float) -> float:
    intrinsic = max(underlying - strike, 0.0)
    if volatility <= 0:
        return intrinsic
    vol_time = volatility * math.sqrt(OPTION_TTE)
    if vol_time <= 0:
        return intrinsic
    d1 = (math.log(underlying / strike) + 0.5 * volatility * volatility * OPTION_TTE) / vol_time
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
        for product, strike in REFERENCE_OPTION_PRODUCTS.items():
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
        if vol > MAX_REFERENCE_VOL:
            return {}

        result: Dict[str, List[Order]] = {}
        for product, strike in TRADE_OPTION_PRODUCTS.items():
            depth = state.order_depths.get(product)
            if depth is None:
                continue
            fair = call_price(underlying, strike, max(0.01, vol - RICH_VOL_ADJUSTMENT[product]))
            edge = OPTION_PRICE_EDGE[product]
            position = state.position.get(product, 0)
            working_position = position
            remaining_take = OPTION_MAX_TAKE_PER_ITER
            orders: List[Order] = []

            # Historical IV residuals show 5200/5300 are persistently rich;
            # do not buy them just because one snapshot looks cheap.

            for price, quantity in sorted(depth.buy_orders.items(), reverse=True):
                if remaining_take <= 0 or price <= fair + edge:
                    break
                room_to_sell = OPTION_POSITION_LIMIT + working_position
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
            HYDROGEL_PRODUCT: self.hydrogel.get_orders(state, mark_shift, local_mid),
            VELVET_PRODUCT: self.velvet.get_orders(state),
        }
        result.update(self.vouchers.get_orders(state))

        trader_data = self.hydrogel.dump_state(strategy_state)
        conversions = 0
        return result, conversions, trader_data
