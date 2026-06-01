"""
IMC Prosperity 4 - FIXED Trading Strategy
Based on original working version (submission 18498)
Only minor improvements to order sizing
"""

from datamodel import Order, TradingState, OrderDepth
from typing import List, Dict, Optional
import json


class EmeraldsStrategy:
    """
    Market making strategy for EMERALDS - stable around 10000.
    Original working version from submission 18498.
    """
    
    FAIR_VALUE = 10000
    POSITION_LIMIT = 20
    
    def run(self, state: TradingState, product: str) -> List[Order]:
        orders = []
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        current_position = state.position.get(product, 0)
        best_bid = self._get_best_bid(order_depth)
        best_ask = self._get_best_ask(order_depth)
        
        buy_capacity = self.POSITION_LIMIT - current_position
        sell_capacity = self.POSITION_LIMIT + current_position
        
        # === STRATEGY: Capture spread around fair value ===
        
        # Buy at ask if it's at or below fair value (profitable)
        if best_ask is not None and buy_capacity > 0 and best_ask <= self.FAIR_VALUE:
            available = abs(order_depth.sell_orders.get(best_ask, 0))
            qty = min(buy_capacity, available)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                buy_capacity -= qty
        
        # Sell at bid if it's at or above fair value (profitable)
        if best_bid is not None and sell_capacity > 0 and best_bid >= self.FAIR_VALUE:
            available = order_depth.buy_orders.get(best_bid, 0)
            qty = min(sell_capacity, available)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                sell_capacity -= qty
        
        # === PASSIVE ORDERS: Place orders inside spread ===
        
        # Place buy order slightly below fair
        if buy_capacity > 0:
            buy_price = self.FAIR_VALUE - 4  # 9996
            if best_ask is None or buy_price < best_ask:
                orders.append(Order(product, buy_price, buy_capacity))
        
        # Place sell order slightly above fair
        if sell_capacity > 0:
            sell_price = self.FAIR_VALUE + 4  # 10004
            if best_bid is None or sell_price > best_bid:
                orders.append(Order(product, sell_price, -sell_capacity))
        
        return orders
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        return max(order_depth.buy_orders.keys()) if order_depth.buy_orders else None
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        return min(order_depth.sell_orders.keys()) if order_depth.sell_orders else None


class TomatoesStrategy:
    """
    Simple market making for TOMATOES.
    Original working version from submission 18498.
    """
    
    POSITION_LIMIT = 20
    
    def run(self, state: TradingState, product: str) -> List[Order]:
        orders = []
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        current_position = state.position.get(product, 0)
        best_bid = self._get_best_bid(order_depth)
        best_ask = self._get_best_ask(order_depth)
        
        if best_bid is None or best_ask is None:
            return orders
        
        mid_price = (best_bid + best_ask) / 2
        spread = best_ask - best_bid
        
        buy_capacity = self.POSITION_LIMIT - current_position
        sell_capacity = self.POSITION_LIMIT + current_position
        
        # === STRATEGY: Trade inside the spread ===
        
        # Only trade if spread is wide enough
        if spread >= 3:
            # Place buy slightly above best bid
            buy_price = best_bid + 1
            if buy_capacity > 0:
                qty = min(buy_capacity, 5)  # Conservative size
                orders.append(Order(product, buy_price, qty))
            
            # Place sell slightly below best ask
            sell_price = best_ask - 1
            if sell_capacity > 0:
                qty = min(sell_capacity, 5)  # Conservative size
                orders.append(Order(product, sell_price, -qty))
        
        return orders
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        return max(order_depth.buy_orders.keys()) if order_depth.buy_orders else None
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        return min(order_depth.sell_orders.keys()) if order_depth.sell_orders else None


class Trader:
    """Main trader class - FIXED version based on working submission 18498"""
    
    def __init__(self):
        self.emeralds_strategy = EmeraldsStrategy()
        self.tomatoes_strategy = TomatoesStrategy()
    
    def run(self, state: TradingState):
        result = {}
        
        for product in state.order_depths:
            if product == "EMERALDS":
                result[product] = self.emeralds_strategy.run(state, product)
            elif product == "TOMATOES":
                result[product] = self.tomatoes_strategy.run(state, product)
            else:
                result[product] = []
        
        conversions = 0
        trader_data = ""
        
        return result, conversions, trader_data
