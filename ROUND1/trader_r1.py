from datamodel import OrderDepth, TradingState, Order
from typing import Dict, List, Any
import jsonpickle


class Trader:
    POSITION_LIMITS = {
        "ASH_COATED_OSMIUM": 80,
        "INTARIAN_PEPPER_ROOT": 80,
    }

    ROUND_2_BID = 18  # easy to tune

    PARAMS = {
        "ASH_COATED_OSMIUM": {
            "beta": 0.10,
            "take_threshold": 1,
            "passive_threshold": 2,
            "quote_edge_min": 3,
            "rolling_window": 20,
            "enable_passive": True,
            "passive_size": 5,
        },
        "INTARIAN_PEPPER_ROOT": {
            "beta": 0.03,
            "take_threshold_buy": 3,
            "take_threshold_sell": 5,
            "passive_threshold": 1,
            "quote_edge_min": 1,
            "enable_passive": True,
            "passive_size": 5,

            # Explicit opening accumulation
            "opening_phase_1_end": 1000,
            "opening_phase_2_end": 4000,
            "opening_target_1": 40,
            "opening_target_2": 80,

            # During opening accumulation, ignore fair and just pay up to this much
            # above the opening mid.
            "opening_buy_buffer_1": 12,
            "opening_buy_buffer_2": 18,

            # After opening build, keep a core long
            "retain_core_after_build": 40,
        },
    }

    def bid(self):
        return self.ROUND_2_BID

    def load_data(self, traderData: str) -> Dict[str, Any]:
        if traderData:
            try:
                return jsonpickle.decode(traderData)
            except Exception:
                pass

        return {
            "mid_history": {
                "ASH_COATED_OSMIUM": [],
            },
            "pepper_open": {},
        }

    def save_data(self, data: Dict[str, Any]) -> str:
        return jsonpickle.encode(data)

    def get_position(self, state: TradingState, product: str) -> int:
        return state.position.get(product, 0)

    def get_best_bid_ask(self, order_depth: OrderDepth):
        best_bid = None
        best_bid_volume = 0
        best_ask = None
        best_ask_volume = 0

        if order_depth.buy_orders:
            best_bid = max(order_depth.buy_orders.keys())
            best_bid_volume = order_depth.buy_orders[best_bid]

        if order_depth.sell_orders:
            best_ask = min(order_depth.sell_orders.keys())
            best_ask_volume = -order_depth.sell_orders[best_ask]

        return best_bid, best_bid_volume, best_ask, best_ask_volume

    def get_mid_price(self, best_bid, best_ask):
        if best_bid is None or best_ask is None:
            return None
        return (best_bid + best_ask) / 2

    def get_remaining_buy_sell_capacity(self, position: int, limit: int):
        return limit - position, limit + position

    # ----------------------------
    # OSMIUM STATE / FAIR VALUE
    # ----------------------------
    def update_osmium_history(self, data: Dict[str, Any], mid_price: float):
        hist = data["mid_history"]["ASH_COATED_OSMIUM"]
        if mid_price is not None:
            hist.append(mid_price)
        if len(hist) > 100:
            data["mid_history"]["ASH_COATED_OSMIUM"] = hist[-100:]

    def get_osmium_fair(self, data: Dict[str, Any]):
        hist = data["mid_history"]["ASH_COATED_OSMIUM"]
        window = self.PARAMS["ASH_COATED_OSMIUM"]["rolling_window"]

        if len(hist) < 10:
            return 10000

        use_hist = hist[-window:]
        return sum(use_hist) / len(use_hist)

    # ----------------------------
    # PEPPER STATE / FAIR VALUE
    # ----------------------------
    def update_pepper_open(self, data: Dict[str, Any], timestamp: int, mid_price: float):
        if "INTARIAN_PEPPER_ROOT" not in data["pepper_open"] and mid_price is not None:
            data["pepper_open"]["INTARIAN_PEPPER_ROOT"] = {
                "open_ts": timestamp,
                "open_mid": mid_price,
            }

    def get_pepper_open_info(self, data: Dict[str, Any]):
        return data["pepper_open"].get("INTARIAN_PEPPER_ROOT")

    def get_pepper_fair(self, data: Dict[str, Any], timestamp: int):
        info = data["pepper_open"].get("INTARIAN_PEPPER_ROOT")
        if info is None:
            return None

        return info["open_mid"] + 1.5 + 0.001 * (timestamp - info["open_ts"])

    def get_pepper_target_position(self, timestamp: int) -> int:
        params = self.PARAMS["INTARIAN_PEPPER_ROOT"]

        if timestamp <= params["opening_phase_1_end"]:
            return params["opening_target_1"]
        elif timestamp <= params["opening_phase_2_end"]:
            return params["opening_target_2"]
        else:
            return params["opening_target_2"]

    # ----------------------------
    # OSMIUM ORDERS
    # ----------------------------
    def make_orders_osmium(
        self,
        order_depth: OrderDepth,
        fair_value: float,
        position: int,
    ) -> List[Order]:
        orders: List[Order] = []
        if fair_value is None:
            return orders

        params = self.PARAMS["ASH_COATED_OSMIUM"]
        beta = params["beta"]
        take_threshold = params["take_threshold"]
        passive_threshold = params["passive_threshold"]
        quote_edge_min = params["quote_edge_min"]
        enable_passive = params["enable_passive"]
        passive_size = params["passive_size"]
        limit = self.POSITION_LIMITS["ASH_COATED_OSMIUM"]

        best_bid, best_bid_volume, best_ask, best_ask_volume = self.get_best_bid_ask(order_depth)
        if best_bid is None or best_ask is None:
            return orders

        buy_capacity, sell_capacity = self.get_remaining_buy_sell_capacity(position, limit)

        fair_adj = fair_value - beta * position
        if best_ask <= fair_adj - take_threshold and buy_capacity > 0:
            qty = min(best_ask_volume, buy_capacity)
            if qty > 0:
                orders.append(Order("ASH_COATED_OSMIUM", best_ask, qty))
                position += qty
                buy_capacity -= qty

        fair_adj = fair_value - beta * position
        if best_bid >= fair_adj + take_threshold and sell_capacity > 0:
            qty = min(best_bid_volume, sell_capacity)
            if qty > 0:
                orders.append(Order("ASH_COATED_OSMIUM", best_bid, -qty))
                position -= qty
                sell_capacity -= qty

        fair_adj = fair_value - beta * position
        if enable_passive:
            passive_buy_price = best_bid + 1
            passive_sell_price = best_ask - 1

            buy_edge = fair_adj - passive_buy_price
            sell_edge = passive_sell_price - fair_adj

            if passive_buy_price < best_ask and buy_capacity > 0:
                if passive_buy_price <= fair_adj - passive_threshold and buy_edge >= quote_edge_min:
                    qty = min(passive_size, buy_capacity)
                    if qty > 0:
                        orders.append(Order("ASH_COATED_OSMIUM", passive_buy_price, qty))

            if passive_sell_price > best_bid and sell_capacity > 0:
                if passive_sell_price >= fair_adj + passive_threshold and sell_edge >= quote_edge_min:
                    qty = min(passive_size, sell_capacity)
                    if qty > 0:
                        orders.append(Order("ASH_COATED_OSMIUM", passive_sell_price, -qty))

        return orders

    # ----------------------------
    # PEPPER ORDERS
    # ----------------------------
    def make_orders_pepper(
        self,
        order_depth: OrderDepth,
        fair_value: float,
        position: int,
        timestamp: int,
        data: Dict[str, Any],
    ) -> List[Order]:
        orders: List[Order] = []
        if fair_value is None:
            return orders

        params = self.PARAMS["INTARIAN_PEPPER_ROOT"]
        beta = params["beta"]
        take_threshold_buy = params["take_threshold_buy"]
        take_threshold_sell = params["take_threshold_sell"]
        passive_threshold = params["passive_threshold"]
        quote_edge_min = params["quote_edge_min"]
        enable_passive = params["enable_passive"]
        passive_size = params["passive_size"]
        retain_core_after_build = params["retain_core_after_build"]
        limit = self.POSITION_LIMITS["INTARIAN_PEPPER_ROOT"]

        best_bid, best_bid_volume, best_ask, best_ask_volume = self.get_best_bid_ask(order_depth)
        if best_bid is None or best_ask is None:
            return orders

        buy_capacity, sell_capacity = self.get_remaining_buy_sell_capacity(position, limit)
        target_pos = self.get_pepper_target_position(timestamp)
        open_info = self.get_pepper_open_info(data)

        # ------------------------------------
        # 1) Explicit opening accumulation
        # ------------------------------------
        if open_info is not None and position < target_pos and buy_capacity > 0:
            open_ts = open_info["open_ts"]
            open_mid = open_info["open_mid"]
            elapsed = timestamp - open_ts

            if elapsed <= params["opening_phase_1_end"]:
                opening_limit_price = open_mid + params["opening_buy_buffer_1"]
            elif elapsed <= params["opening_phase_2_end"]:
                opening_limit_price = open_mid + params["opening_buy_buffer_2"]
            else:
                opening_limit_price = None

            if opening_limit_price is not None and best_ask <= opening_limit_price:
                remaining_to_target = target_pos - position
                qty = min(best_ask_volume, buy_capacity, remaining_to_target)
                if qty > 0:
                    orders.append(Order("INTARIAN_PEPPER_ROOT", best_ask, qty))
                    position += qty
                    buy_capacity -= qty

        # ------------------------------------
        # 2) Trend-aware aggressive buy logic
        # ------------------------------------
        effective_position = position - target_pos
        fair_adj = fair_value - beta * effective_position

        if best_ask <= fair_adj - take_threshold_buy and buy_capacity > 0:
            qty = min(best_ask_volume, buy_capacity)
            if qty > 0:
                orders.append(Order("INTARIAN_PEPPER_ROOT", best_ask, qty))
                position += qty
                buy_capacity -= qty

        # ------------------------------------
        # 3) Conservative sell logic
        # ------------------------------------
        effective_position = position - target_pos
        fair_adj = fair_value - beta * effective_position

        sellable_qty = max(0, position - retain_core_after_build)
        allowed_sell_capacity = min(sell_capacity, sellable_qty)

        if best_bid >= fair_adj + take_threshold_sell and allowed_sell_capacity > 0:
            qty = min(best_bid_volume, allowed_sell_capacity)
            if qty > 0:
                orders.append(Order("INTARIAN_PEPPER_ROOT", best_bid, -qty))
                position -= qty
                sell_capacity -= qty

        # ------------------------------------
        # 4) Passive logic
        # ------------------------------------
        effective_position = position - target_pos
        fair_adj = fair_value - beta * effective_position

        if enable_passive:
            passive_buy_price = best_bid + 1
            passive_sell_price = best_ask - 1

            buy_edge = fair_adj - passive_buy_price
            sell_edge = passive_sell_price - fair_adj

            if passive_buy_price < best_ask and buy_capacity > 0:
                if passive_buy_price <= fair_adj - passive_threshold and buy_edge >= quote_edge_min:
                    qty = min(passive_size, buy_capacity)
                    if qty > 0:
                        orders.append(Order("INTARIAN_PEPPER_ROOT", passive_buy_price, qty))

            sellable_qty = max(0, position - retain_core_after_build)
            allowed_passive_sell = min(sell_capacity, sellable_qty)

            if passive_sell_price > best_bid and allowed_passive_sell > 0:
                if passive_sell_price >= fair_adj + passive_threshold and sell_edge >= quote_edge_min:
                    qty = min(passive_size, allowed_passive_sell)
                    if qty > 0:
                        orders.append(Order("INTARIAN_PEPPER_ROOT", passive_sell_price, -qty))

        return orders

    # ----------------------------
    # MAIN RUN
    # ----------------------------
    def run(self, state: TradingState):
        data = self.load_data(state.traderData)
        result: Dict[str, List[Order]] = {}

        for product, order_depth in state.order_depths.items():
            best_bid, _, best_ask, _ = self.get_best_bid_ask(order_depth)
            mid_price = self.get_mid_price(best_bid, best_ask)

            if product == "ASH_COATED_OSMIUM":
                self.update_osmium_history(data, mid_price)
                fair = self.get_osmium_fair(data)
                position = self.get_position(state, product)
                result[product] = self.make_orders_osmium(
                    order_depth=order_depth,
                    fair_value=fair,
                    position=position,
                )

            elif product == "INTARIAN_PEPPER_ROOT":
                self.update_pepper_open(data, state.timestamp, mid_price)
                fair = self.get_pepper_fair(data, state.timestamp)
                position = self.get_position(state, product)
                result[product] = self.make_orders_pepper(
                    order_depth=order_depth,
                    fair_value=fair,
                    position=position,
                    timestamp=state.timestamp,
                    data=data,
                )

            else:
                result[product] = []

        return result, 0, self.save_data(data)