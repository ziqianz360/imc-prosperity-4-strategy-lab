"""
IMC Prosperity 4 Tutorial Round - Integrated Trading Strategy
Combines EMERALDS (market making) and TOMATOES (mean reversion) strategies
"""

from datamodel import Order, TradingState, OrderDepth
from typing import List, Dict, Optional, Any
import json


class EmeraldsStrategy:
    """Market making strategy for EMERALDS - stable around 10000"""
    
    FAIR_VALUE = 10000
    DEFAULT_SPREAD_ADJUSTMENT = 5
    DEFAULT_ORDER_SIZE = 5
    POSITION_UNWIND_THRESHOLD = 15
    UNWIND_PRICE_TOLERANCE = 5
    
    def __init__(self, position_limit: int = 20):
        self.position_limit = position_limit
        
    def run(self, state: TradingState, product: str) -> List[Order]:
        orders = []
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        current_position = state.position.get(product, 0)
        best_bid = self._get_best_bid(order_depth)
        best_ask = self._get_best_ask(order_depth)
        
        buy_capacity = self._get_buy_capacity(current_position)
        sell_capacity = self._get_sell_capacity(current_position)
        
        spread_adjustment = self._adjust_spread_for_position(current_position)
        
        # Phase 1: Aggressive orders (take favorable liquidity)
        # Buy if ask is at or below fair value (capture any edge)
        if best_ask is not None and buy_capacity > 0 and best_ask <= self.FAIR_VALUE:
            qty = min(buy_capacity, abs(order_depth.sell_orders.get(best_ask, 0)))
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                buy_capacity -= qty
                
        # Sell if bid is at or above fair value
        if best_bid is not None and sell_capacity > 0 and best_bid >= self.FAIR_VALUE:
            qty = min(sell_capacity, order_depth.buy_orders.get(best_bid, 0))
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                sell_capacity -= qty
        
        # Phase 2: Position unwinding (if near limits)
        if current_position > self.POSITION_UNWIND_THRESHOLD and sell_capacity > 0:
            unwind_price = self.FAIR_VALUE - self.UNWIND_PRICE_TOLERANCE
            if best_bid is not None and best_bid >= unwind_price:
                qty = min(sell_capacity, order_depth.buy_orders.get(best_bid, 0), 
                         abs(current_position) // 2 + 1)
                if qty > 0:
                    orders.append(Order(product, best_bid, -qty))
                    sell_capacity -= qty
                    
        if current_position < -self.POSITION_UNWIND_THRESHOLD and buy_capacity > 0:
            unwind_price = self.FAIR_VALUE + self.UNWIND_PRICE_TOLERANCE
            if best_ask is not None and best_ask <= unwind_price:
                qty = min(buy_capacity, abs(order_depth.sell_orders.get(best_ask, 0)),
                         abs(current_position) // 2 + 1)
                if qty > 0:
                    orders.append(Order(product, best_ask, qty))
                    buy_capacity -= qty
        
        # Phase 3: Passive market making (capture spread)
        passive_buy_price = self.FAIR_VALUE - spread_adjustment
        passive_sell_price = self.FAIR_VALUE + spread_adjustment
        
        if buy_capacity > 0 and (best_ask is None or passive_buy_price < best_ask):
            orders.append(Order(product, int(passive_buy_price), buy_capacity))
            
        if sell_capacity > 0 and (best_bid is None or passive_sell_price > best_bid):
            orders.append(Order(product, int(passive_sell_price), -sell_capacity))
        
        return orders
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.buy_orders:
            return None
        return max(order_depth.buy_orders.keys())
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.sell_orders:
            return None
        return min(order_depth.sell_orders.keys())
    
    def _get_buy_capacity(self, current_position: int) -> int:
        return self.position_limit - current_position
    
    def _get_sell_capacity(self, current_position: int) -> int:
        return self.position_limit + current_position
    
    def _adjust_spread_for_position(self, position: int) -> int:
        adjustment = self.DEFAULT_SPREAD_ADJUSTMENT
        if abs(position) > 10:
            adjustment = max(1, adjustment - 2)
        if abs(position) > 15:
            adjustment = max(1, adjustment - 1)
        return adjustment


class TomatoesStrategy:
    """Simple market making strategy for TOMATOES"""
    
    def __init__(self, position_limit: int = 20):
        self.position_limit = position_limit
        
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
        
        # Simple market making: buy at bid, sell at ask
        # But only when we have capacity
        buy_capacity = self.position_limit - current_position
        sell_capacity = self.position_limit + current_position
        
        # Place orders inside the spread
        spread = best_ask - best_bid
        if spread <= 0:
            return orders
        
        # Buy slightly above best bid (but below mid)
        buy_price = best_bid + 1
        # Sell slightly below best ask (but above mid)  
        sell_price = best_ask - 1
        
        # Only trade if spread is wide enough
        if spread >= 3:
            if buy_capacity > 0:
                qty = min(buy_capacity, 5)
                orders.append(Order(product, buy_price, qty))
            
            if sell_capacity > 0:
                qty = min(sell_capacity, 5)
                orders.append(Order(product, sell_price, -qty))
        
        return orders, None
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.buy_orders:
            return None
        return max(order_depth.buy_orders.keys())
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.sell_orders:
            return None
        return min(order_depth.sell_orders.keys())
    
    def _load_ema(self, state: TradingState, product: str, default_price: float) -> float:
        """Load EMA from traderData, or initialize with reasonable default."""
        if not state.traderData:
            # Initialize with typical TOMATOES price
            return 5000.0
        try:
            data = json.loads(state.traderData)
            ema = data.get(f"ema_{product}")
            if ema is None:
                return 5000.0
            return ema
        except:
            return 5000.0


class Trader:
    """Main trader class that combines strategies for both products"""
    
    def __init__(self):
        self.emeralds_strategy = EmeraldsStrategy(position_limit=20)
        self.tomatoes_strategy = TomatoesStrategy(position_limit=20)
    
    def run(self, state: TradingState):
        result = {}
        ema_updates = {}
        
        for product in state.order_depths:
            if product == "EMERALDS":
                result[product] = self.emeralds_strategy.run(state, product)
            elif product == "TOMATOES":
                orders, ema = self.tomatoes_strategy.run(state, product)
                result[product] = orders
                ema_updates[f"ema_{product}"] = ema
            else:
                result[product] = []
        
        # Persist EMA for TOMATOES in traderData
        trader_data = self._update_trader_data(state.traderData, ema_updates)
        conversions = 0
        
        return result, conversions, trader_data
    
    def _update_trader_data(self, existing_data: str, updates: dict) -> str:
        data = {}
        if existing_data:
            try:
                data = json.loads(existing_data)
            except:
                pass
        data.update(updates)
        return json.dumps(data)
