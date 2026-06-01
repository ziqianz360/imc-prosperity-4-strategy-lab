from datamodel import OrderDepth, TradingState, Order
from typing import Dict, List, Any
import jsonpickle
import math


class Trader:
    POSITION_LIMITS = {
        "HYDROGEL_PACK": 200,
        "VELVETFRUIT_EXTRACT": 200,
        "VEV_4000": 300,
        "VEV_4500": 300,
        "VEV_5000": 300,
        "VEV_5100": 300,
        "VEV_5200": 300,
        "VEV_5300": 300,
        "VEV_5400": 300,
        "VEV_5500": 300,
        "VEV_6000": 300,
        "VEV_6500": 300,
    }

    STRIKES = {
        "VEV_4000": 4000,
        "VEV_4500": 4500,
        "VEV_5000": 5000,
        "VEV_5100": 5100,
        "VEV_5200": 5200,
        "VEV_5300": 5300,
        "VEV_5400": 5400,
        "VEV_5500": 5500,
        "VEV_6000": 6000,
        "VEV_6500": 6500,
    }

    PARAMS = {
        "HYDROGEL_PACK": {
            "fair": 10000,
            "beta": 0.05,
            "take_threshold": 12,
            "passive_threshold": 18,
            "passive_size": 8,
            "enable_passive": True,
        },

        "VELVETFRUIT_EXTRACT": {
            "fair": 5250,
            "beta": 0.05,
            "take_threshold": 15,
            "passive_threshold": 20,
            "passive_size": 8,
            "enable_passive": True,
        },

        "OPTIONS": {
            "TTE_DAYS": 5,
            "DAYS_PER_YEAR": 365,
            "RISK_FREE_RATE": 0.0,

            "UNDERLYING_FAIR": 5250,

            "FIXED_IV": {
                "VEV_5000": 0.233,
                "VEV_5100": 0.226,
                "VEV_5200": 0.232,
                "VEV_5300": 0.237,
                "VEV_5400": 0.220,
            },

            "OPTION_MR_PRODUCTS": [
                "VEV_5000",
                "VEV_5100",
                "VEV_5200",
                "VEV_5300",
                "VEV_5400",
            ],

            "OPTION_ENTRY_THRESHOLDS": {
                "VEV_5000": 10,
                "VEV_5100": 8,
                "VEV_5200": 5,
                "VEV_5300": 4,
                "VEV_5400": 3,
            },

            # Exit threshold: when edge shrinks near fair, reduce position.
            # These are intentionally smaller than entry thresholds.
            "OPTION_EXIT_THRESHOLDS": {
                "VEV_5000": 3,
                "VEV_5100": 2.5,
                "VEV_5200": 1.5,
                "VEV_5300": 1.25,
                "VEV_5400": 1,
            },

            "OPTION_MAX_ABS_POS": {
                "VEV_5000": 140,
                "VEV_5100": 160,
                "VEV_5200": 100,
                "VEV_5300": 150,
                "VEV_5400": 50,
            },

            "OPTION_BETA": {
                "VEV_5000": 0.04,
                "VEV_5100": 0.04,
                "VEV_5200": 0.03,
                "VEV_5300": 0.03,
                "VEV_5400": 0.04,
            },

            # Per-tick exit size. This avoids instantly dumping the full position
            # and lets the algo reduce exposure gradually when the alpha disappears.
            "OPTION_EXIT_SIZE": {
                "VEV_5000": 30,
                "VEV_5100": 35,
                "VEV_5200": 25,
                "VEV_5300": 30,
                "VEV_5400": 15,
            },
        },
    }

    # ----------------------------
    # DATA HELPERS
    # ----------------------------
    def load_data(self, traderData: str) -> Dict[str, Any]:
        if traderData:
            return jsonpickle.decode(traderData)
        return {}

    def save_data(self, data: Dict[str, Any]) -> str:
        return jsonpickle.encode(data)

    def get_position(self, state: TradingState, product: str) -> int:
        return state.position.get(product, 0)

    def get_best_bid_ask(self, order_depth: OrderDepth):
        best_bid = max(order_depth.buy_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]

        best_ask = min(order_depth.sell_orders.keys())
        best_ask_volume = -order_depth.sell_orders[best_ask]

        return best_bid, best_bid_volume, best_ask, best_ask_volume

    def get_remaining_buy_sell_capacity(self, position: int, limit: int):
        buy_capacity = limit - position
        sell_capacity = limit + position
        return buy_capacity, sell_capacity

    # ----------------------------
    # DELTA-ONE MEAN REVERSION
    # ----------------------------
    def make_orders_delta_one(
        self,
        product: str,
        order_depth: OrderDepth,
        position: int,
    ) -> List[Order]:
        orders: List[Order] = []

        params = self.PARAMS[product]
        fair = params["fair"]
        beta = params["beta"]
        take_threshold = params["take_threshold"]
        passive_threshold = params["passive_threshold"]
        passive_size = params["passive_size"]
        enable_passive = params["enable_passive"]

        limit = self.POSITION_LIMITS[product]

        best_bid, best_bid_volume, best_ask, best_ask_volume = self.get_best_bid_ask(order_depth)
        buy_capacity, sell_capacity = self.get_remaining_buy_sell_capacity(position, limit)

        fair_adj = fair - beta * position

        if best_ask <= fair_adj - take_threshold and buy_capacity > 0:
            qty = min(best_ask_volume, buy_capacity)

            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                position += qty
                buy_capacity -= qty

        fair_adj = fair - beta * position

        if best_bid >= fair_adj + take_threshold and sell_capacity > 0:
            qty = min(best_bid_volume, sell_capacity)

            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                position -= qty
                sell_capacity -= qty

        fair_adj = fair - beta * position

        if enable_passive:
            passive_buy_price = best_bid + 1
            passive_sell_price = best_ask - 1

            if passive_buy_price < best_ask and buy_capacity > 0:
                if passive_buy_price <= fair_adj - passive_threshold:
                    qty = min(passive_size, buy_capacity)

                    if qty > 0:
                        orders.append(Order(product, passive_buy_price, qty))

            if passive_sell_price > best_bid and sell_capacity > 0:
                if passive_sell_price >= fair_adj + passive_threshold:
                    qty = min(passive_size, sell_capacity)

                    if qty > 0:
                        orders.append(Order(product, passive_sell_price, -qty))

        return orders

    # ----------------------------
    # BLACK-SCHOLES HELPERS
    # ----------------------------
    def norm_cdf(self, x: float) -> float:
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    def bs_call_price(
        self,
        S: float,
        K: float,
        T: float,
        sigma: float,
        r: float = 0.0,
    ) -> float:
        if T <= 0:
            return max(S - K, 0.0)

        if sigma <= 0:
            return max(S - K * math.exp(-r * T), 0.0)

        d1 = (
            math.log(S / K)
            + (r + 0.5 * sigma * sigma) * T
        ) / (sigma * math.sqrt(T))

        d2 = d1 - sigma * math.sqrt(T)

        call_price = (
            S * self.norm_cdf(d1)
            - K * math.exp(-r * T) * self.norm_cdf(d2)
        )

        return call_price

    # ----------------------------
    # OPTION FAIR VALUE
    # ----------------------------
    def get_option_anchor_fair(self, product: str) -> float:
        option_params = self.PARAMS["OPTIONS"]

        S_fair = option_params["UNDERLYING_FAIR"]
        K = self.STRIKES[product]
        T = option_params["TTE_DAYS"] / option_params["DAYS_PER_YEAR"]
        sigma = option_params["FIXED_IV"][product]
        r = option_params["RISK_FREE_RATE"]

        fair = self.bs_call_price(
            S=S_fair,
            K=K,
            T=T,
            sigma=sigma,
            r=r,
        )

        return fair

    # ----------------------------
    # OPTION MEAN REVERSION WITH ALPHA-BASED EXITS
    # ----------------------------
    def make_orders_option_mean_reversion(
        self,
        state: TradingState,
        product: str,
    ) -> List[Order]:
        orders: List[Order] = []

        option_params = self.PARAMS["OPTIONS"]
        order_depth = state.order_depths[product]

        best_bid, best_bid_volume, best_ask, best_ask_volume = self.get_best_bid_ask(order_depth)

        position = self.get_position(state, product)
        max_abs_pos = option_params["OPTION_MAX_ABS_POS"][product]

        buy_capacity = max_abs_pos - position
        sell_capacity = max_abs_pos + position

        raw_fair = self.get_option_anchor_fair(product)

        beta = option_params["OPTION_BETA"][product]
        entry_threshold = option_params["OPTION_ENTRY_THRESHOLDS"][product]
        exit_threshold = option_params["OPTION_EXIT_THRESHOLDS"][product]
        exit_size = option_params["OPTION_EXIT_SIZE"][product]

        fair_adj = raw_fair - beta * position

        buy_edge = fair_adj - best_ask
        sell_edge = best_bid - fair_adj

        # ----------------------------------------------------
        # 1) Entry: buy if option is strongly cheap
        # ----------------------------------------------------
        if buy_edge >= entry_threshold and buy_capacity > 0:
            qty = min(best_ask_volume, buy_capacity)

            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                position += qty
                buy_capacity -= qty
                sell_capacity += qty

        # ----------------------------------------------------
        # 2) Entry: sell if option is strongly rich
        # ----------------------------------------------------
        elif sell_edge >= entry_threshold and sell_capacity > 0:
            qty = min(best_bid_volume, sell_capacity)

            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                position -= qty
                sell_capacity -= qty
                buy_capacity += qty

        # ----------------------------------------------------
        # 3) Exit: if long and cheapness disappeared, reduce
        # Sell some when bid is close enough to anchored fair.
        # ----------------------------------------------------
        elif position > 0:
            exit_edge = best_bid - (raw_fair - exit_threshold)

            if exit_edge >= 0:
                qty = min(position, best_bid_volume, exit_size)

                if qty > 0:
                    orders.append(Order(product, best_bid, -qty))
                    position -= qty

        # ----------------------------------------------------
        # 4) Exit: if short and richness disappeared, reduce
        # Buy back some when ask is close enough to anchored fair.
        # ----------------------------------------------------
        elif position < 0:
            exit_edge = (raw_fair + exit_threshold) - best_ask

            if exit_edge >= 0:
                qty = min(-position, best_ask_volume, exit_size)

                if qty > 0:
                    orders.append(Order(product, best_ask, qty))
                    position += qty

        return orders

    # ----------------------------
    # MAIN RUN
    # ----------------------------
    def run(self, state: TradingState):
        data = self.load_data(state.traderData)

        result: Dict[str, List[Order]] = {}

        for product in state.order_depths.keys():
            result[product] = []

        product = "HYDROGEL_PACK"
        position = self.get_position(state, product)

        result[product] = self.make_orders_delta_one(
            product=product,
            order_depth=state.order_depths[product],
            position=position,
        )

        product = "VELVETFRUIT_EXTRACT"
        position = self.get_position(state, product)

        result[product] = self.make_orders_delta_one(
            product=product,
            order_depth=state.order_depths[product],
            position=position,
        )

        for product in self.PARAMS["OPTIONS"]["OPTION_MR_PRODUCTS"]:
            result[product].extend(
                self.make_orders_option_mean_reversion(
                    state=state,
                    product=product,
                )
            )

        return result, 0, self.save_data(data)