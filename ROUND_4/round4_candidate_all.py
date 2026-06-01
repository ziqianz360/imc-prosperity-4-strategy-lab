from datamodel import Order, OrderDepth, TradingState
from typing import Dict, List
import math

from round4_hydrogel import HydrogelTrader, PRODUCT as HYDROGEL_PRODUCT


VELVET_PRODUCT = "VELVETFRUIT_EXTRACT"

VELVET_BASE_FAIR = 5248.0
VELVET_EDGE = 8.0
VELVET_POSITION_LIMIT = 200
VELVET_INVENTORY_SKEW = 0.04
VELVET_MAX_TAKE_PER_ITER = 30

OPTION_PRODUCTS = {
    "VEV_5000": 5000,
    "VEV_5100": 5100,
    "VEV_5200": 5200,
    "VEV_5300": 5300,
    "VEV_5400": 5400,
    "VEV_5500": 5500,
}
OPTION_POSITION_LIMIT = 300
OPTION_TTE = 4.0 / 252.0
OPTION_EDGE = {
    "VEV_5000": 3.0,
    "VEV_5100": 3.0,
    "VEV_5200": 2.0,
    "VEV_5300": 2.0,
    "VEV_5400": 1.5,
    "VEV_5500": 1.5,
}
OPTION_MAX_TAKE_PER_ITER = 20


class VelvetTrader:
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

    def surface_vols(self, state: TradingState) -> Dict[str, float]:
        underlying_depth = state.order_depths.get(VELVET_PRODUCT)
        if underlying_depth is None:
            return {}
        underlying = self.get_mid(underlying_depth)
        if underlying is None:
            return {}

        vols: Dict[str, float] = {}
        for product, strike in OPTION_PRODUCTS.items():
            depth = state.order_depths.get(product)
            if depth is None:
                continue
            mid = self.get_mid(depth)
            if mid is None:
                continue
            vol = implied_volatility(underlying, strike, mid)
            if 0.05 <= vol <= 1.0:
                vols[product] = vol
        return vols

    def fair_values(self, state: TradingState) -> Dict[str, float]:
        underlying_depth = state.order_depths.get(VELVET_PRODUCT)
        if underlying_depth is None:
            return {}
        underlying = self.get_mid(underlying_depth)
        if underlying is None:
            return {}

        vols = self.surface_vols(state)
        if len(vols) < 3:
            return {}

        fairs: Dict[str, float] = {}
        for product, strike in OPTION_PRODUCTS.items():
            peer_vols = [vol for other, vol in vols.items() if other != product]
            if not peer_vols:
                continue
            peer_vols.sort()
            vol = peer_vols[len(peer_vols) // 2]
            fairs[product] = call_price(underlying, strike, vol)
        return fairs

    def get_orders(self, state: TradingState) -> Dict[str, List[Order]]:
        fairs = self.fair_values(state)
        result: Dict[str, List[Order]] = {}

        for product, fair in fairs.items():
            order_depth = state.order_depths.get(product)
            if order_depth is None:
                continue
            position = state.position.get(product, 0)
            working_position = position
            remaining_take = OPTION_MAX_TAKE_PER_ITER
            edge = OPTION_EDGE[product]
            orders: List[Order] = []

            for price, quantity in sorted(order_depth.sell_orders.items()):
                if remaining_take <= 0 or price >= fair - edge:
                    break
                room_to_buy = OPTION_POSITION_LIMIT - working_position
                if room_to_buy <= 0:
                    break
                qty = min(room_to_buy, -quantity, remaining_take)
                if qty > 0:
                    orders.append(Order(product, price, qty))
                    working_position += qty
                    remaining_take -= qty

            for price, quantity in sorted(order_depth.buy_orders.items(), reverse=True):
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
