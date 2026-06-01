"""
Example trader implementations for IMC Prosperity tutorial round.

These are example strategies that can be used with the backtester.
"""

from typing import Dict, List
import json

from datamodel import TradingState, OrderDepth, Order


class Trader:
    """
    Example mean-reversion trader from the tutorial notebook.
    
    Strategy:
    - EMERALDS: Market maker around fair value of 10000
    - TOMATOES: Mean reversion using moving average
    """
    
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }

    def run(self, state: TradingState):
        """
        Main trading logic called by the backtester.
        
        Returns:
            result: Dict[str, List[Order]] - orders to place
            conversions: int - conversion requests (not used in tutorial)
            traderData: str - state to persist between iterations
        """
        result: Dict[str, List[Order]] = {}
        conversions = 0

        # Load trader data from previous iteration
        if state.traderData:
            data = json.loads(state.traderData)
        else:
            data = {
                "tomato_mid_history": []
            }

        for product in state.order_depths:
            order_depth: OrderDepth = state.order_depths[product]
            orders: List[Order] = []

            position = state.position.get(product, 0)

            if not order_depth.buy_orders or not order_depth.sell_orders:
                result[product] = orders
                continue

            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            best_bid_volume = order_depth.buy_orders[best_bid]
            best_ask_volume = -order_depth.sell_orders[best_ask]
            mid_price = (best_bid + best_ask) / 2

            if product == "EMERALDS":
                fair_value = 10000

                buy_capacity = self.POSITION_LIMITS[product] - position
                sell_capacity = self.POSITION_LIMITS[product] + position

                # Take favorable asks (buy below fair value)
                if best_ask < fair_value and buy_capacity > 0:
                    qty = min(best_ask_volume, buy_capacity)
                    if qty > 0:
                        orders.append(Order(product, best_ask, qty))

                # Take favorable bids (sell above fair value)
                if best_bid > fair_value and sell_capacity > 0:
                    qty = min(best_bid_volume, sell_capacity)
                    if qty > 0:
                        orders.append(Order(product, best_bid, -qty))

            elif product == "TOMATOES":
                history = data["tomato_mid_history"]
                history.append(mid_price)

                # Keep only recent history
                max_history = 50
                if len(history) > max_history:
                    history = history[-max_history:]
                data["tomato_mid_history"] = history

                if len(history) >= 10:
                    fair_value = sum(history) / len(history)

                    buy_capacity = self.POSITION_LIMITS[product] - position
                    sell_capacity = self.POSITION_LIMITS[product] + position

                    # Require some edge before trading
                    edge_buy = fair_value - best_ask
                    edge_sell = best_bid - fair_value

                    threshold = 2

                    if edge_buy >= threshold and buy_capacity > 0:
                        qty = min(best_ask_volume, buy_capacity)
                        if qty > 0:
                            orders.append(Order(product, best_ask, qty))

                    if edge_sell >= threshold and sell_capacity > 0:
                        qty = min(best_bid_volume, sell_capacity)
                        if qty > 0:
                            orders.append(Order(product, best_bid, -qty))

            result[product] = orders

        traderData = json.dumps(data)
        return result, conversions, traderData


class SimpleMarketMaker:
    """
    Simple market making strategy.
    
    Places orders on both sides of the market to capture spread.
    """
    
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }
    
    def run(self, state: TradingState):
        result: Dict[str, List[Order]] = {}
        conversions = 0
        
        for product in state.order_depths:
            order_depth: OrderDepth = state.order_depths[product]
            orders: List[Order] = []
            
            position = state.position.get(product, 0)
            limit = self.POSITION_LIMITS[product]
            
            if not order_depth.buy_orders or not order_depth.sell_orders:
                result[product] = orders
                continue
            
            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            spread = best_ask - best_bid
            
            # Only trade if spread is wide enough
            if spread > 2:
                mid = (best_bid + best_ask) / 2
                
                # Buy side - place order slightly below mid
                buy_price = int(mid - 1)
                buy_capacity = limit - position
                if buy_capacity > 0:
                    orders.append(Order(product, buy_price, min(5, buy_capacity)))
                
                # Sell side - place order slightly above mid
                sell_price = int(mid + 1)
                sell_capacity = limit + position
                if sell_capacity > 0:
                    orders.append(Order(product, sell_price, -min(5, sell_capacity)))
            
            result[product] = orders
        
        return result, conversions, ""


class BuyAndHold:
    """
    Simple buy and hold strategy.
    
    Buys as much as possible at the start, holds until end.
    """
    
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }
    
    def __init__(self):
        self.has_traded = False
    
    def run(self, state: TradingState):
        result: Dict[str, List[Order]] = {}
        conversions = 0
        
        # Only trade once at the beginning
        if self.has_traded:
            for product in state.order_depths:
                result[product] = []
            return result, conversions, ""
        
        for product in state.order_depths:
            order_depth: OrderDepth = state.order_depths[product]
            orders: List[Order] = []
            
            position = state.position.get(product, 0)
            limit = self.POSITION_LIMITS[product]
            
            if not order_depth.sell_orders:
                result[product] = orders
                continue
            
            # Buy at best ask
            best_ask = min(order_depth.sell_orders.keys())
            buy_capacity = limit - position
            
            if buy_capacity > 0:
                orders.append(Order(product, best_ask, buy_capacity))
            
            result[product] = orders
        
        self.has_traded = True
        return result, conversions, ""


class ArbitrageTrader:
    """
    Simple arbitrage trader for EMERALDS.
    
    EMERALDS have a known fair value of 10000.
    Buy when below, sell when above.
    """
    
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }
    
    FAIR_VALUES = {
        "EMERALDS": 10000,
    }
    
    def run(self, state: TradingState):
        result: Dict[str, List[Order]] = {}
        conversions = 0
        
        for product in state.order_depths:
            order_depth: OrderDepth = state.order_depths[product]
            orders: List[Order] = []
            
            position = state.position.get(product, 0)
            limit = self.POSITION_LIMITS[product]
            
            if product not in self.FAIR_VALUES:
                result[product] = orders
                continue
            
            if not order_depth.buy_orders or not order_depth.sell_orders:
                result[product] = orders
                continue
            
            fair = self.FAIR_VALUES[product]
            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            best_bid_volume = order_depth.buy_orders[best_bid]
            best_ask_volume = -order_depth.sell_orders[best_ask]
            
            # Buy if ask is below fair value
            if best_ask < fair:
                buy_capacity = limit - position
                qty = min(best_ask_volume, buy_capacity)
                if qty > 0:
                    orders.append(Order(product, best_ask, qty))
            
            # Sell if bid is above fair value
            if best_bid > fair:
                sell_capacity = limit + position
                qty = min(best_bid_volume, sell_capacity)
                if qty > 0:
                    orders.append(Order(product, best_bid, -qty))
            
            result[product] = orders
        
        return result, conversions, ""
