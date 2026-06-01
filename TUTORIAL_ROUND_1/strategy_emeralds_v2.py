"""
Optimized EMERALDS Trading Strategy v2
Target: Improve PnL from 462 to 700+

Key improvements over v1:
1. Aggressive position sizing based on edge (distance from fair value)
2. Maximum position (up to limit) when price at 9996 or 10004
3. Take ALL available liquidity when profitable edge exists
4. Better position unwind logic - reduce exposure faster
5. Dynamic sizing: larger sizes for larger deviations

Price behavior observed:
- Fair value = 10000
- Price stable, deviates to 9996 (-4) and 10004 (+4)
- At 9996: strong buy signal (4 tick edge)
- At 10004: strong sell signal (4 tick edge)
"""

from datamodel import Order, TradingState, OrderDepth
from typing import List, Optional


class EmeraldsStrategyV2:
    """
    Aggressive market making strategy for EMERALDS.
    
    Strategy: Scale into positions aggressively when price deviates from fair value,
    capture full edge by taking all available liquidity, then unwind when price returns.
    """
    
    # Market parameters
    FAIR_VALUE = 10000
    POSITION_LIMIT = 20
    
    # Price levels for maximum aggression
    MAX_BUY_PRICE = 9996      # Buy everything available when at or below this
    MAX_SELL_PRICE = 10004    # Sell everything available when at or above this
    
    # Unwind parameters
    UNWIND_THRESHOLD = 8      # Start unwinding when position exceeds this
    UNWIND_TARGET = 5         # Target position after unwind
    
    def run(self, state: TradingState, product: str) -> List[Order]:
        orders = []
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        current_position = state.position.get(product, 0)
        best_bid = self._get_best_bid(order_depth)
        best_ask = self._get_best_ask(order_depth)
        
        # Available capacity
        buy_capacity = self.POSITION_LIMIT - current_position
        sell_capacity = self.POSITION_LIMIT + current_position
        
        # ===== PHASE 1: MAXIMUM AGGRESSION at extreme deviations =====
        
        # At 9996: Buy with maximum size (full capacity)
        if best_ask is not None and buy_capacity > 0 and best_ask <= self.MAX_BUY_PRICE:
            # Take ALL available liquidity at this price
            available = abs(order_depth.sell_orders.get(best_ask, 0))
            qty = min(buy_capacity, available)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                buy_capacity -= qty
        
        # At 10004: Sell with maximum size (full capacity)
        if best_bid is not None and sell_capacity > 0 and best_bid >= self.MAX_SELL_PRICE:
            # Take ALL available liquidity at this price
            available = order_depth.buy_orders.get(best_bid, 0)
            qty = min(sell_capacity, available)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                sell_capacity -= qty
        
        # ===== PHASE 2: MODERATE AGGRESSION at smaller deviations =====
        
        # Buy when ask is below fair (but above MAX_BUY_PRICE)
        if best_ask is not None and buy_capacity > 0 and best_ask < self.FAIR_VALUE:
            edge = self.FAIR_VALUE - best_ask  # 1, 2, or 3
            # Scale size by edge: bigger edge = bigger position
            target_qty = max(5, edge * 4)  # edge=1 -> 4, edge=2 -> 8, edge=3 -> 12
            available = abs(order_depth.sell_orders.get(best_ask, 0))
            qty = min(target_qty, available, buy_capacity)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                buy_capacity -= qty
        
        # Sell when bid is above fair (but below MAX_SELL_PRICE)
        if best_bid is not None and sell_capacity > 0 and best_bid > self.FAIR_VALUE:
            edge = best_bid - self.FAIR_VALUE  # 1, 2, or 3
            # Scale size by edge: bigger edge = bigger position
            target_qty = max(5, edge * 4)
            available = order_depth.buy_orders.get(best_bid, 0)
            qty = min(target_qty, available, sell_capacity)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                sell_capacity -= qty
        
        # ===== PHASE 3: POSITION UNWIND (reduce exposure quickly) =====
        
        # Long position: sell aggressively to reduce exposure
        if current_position > self.UNWIND_THRESHOLD and sell_capacity > 0:
            # Calculate how much to unwind
            unwind_qty = current_position - self.UNWIND_TARGET
            
            # Sell at any price >= fair - 1 (small penalty acceptable to reduce risk)
            if best_bid is not None and best_bid >= self.FAIR_VALUE - 1:
                available = order_depth.buy_orders.get(best_bid, 0)
                qty = min(unwind_qty, available, sell_capacity)
                if qty > 0:
                    orders.append(Order(product, best_bid, -qty))
                    sell_capacity -= qty
        
        # Short position: buy aggressively to reduce exposure
        if current_position < -self.UNWIND_THRESHOLD and buy_capacity > 0:
            # Calculate how much to unwind
            unwind_qty = abs(current_position) - self.UNWIND_TARGET
            
            # Buy at any price <= fair + 1 (small penalty acceptable to reduce risk)
            if best_ask is not None and best_ask <= self.FAIR_VALUE + 1:
                available = abs(order_depth.sell_orders.get(best_ask, 0))
                qty = min(unwind_qty, available, buy_capacity)
                if qty > 0:
                    orders.append(Order(product, best_ask, qty))
                    buy_capacity -= qty
        
        # ===== PHASE 4: PASSIVE MARKET MAKING (remaining capacity) =====
        
        # Place passive orders to capture spread when no urgent trading needed
        passive_buy_price = self.FAIR_VALUE - 4
        passive_sell_price = self.FAIR_VALUE + 4
        
        # Only place passive buy if we still have capacity and price is reasonable
        if buy_capacity > 0:
            # Don't place passive buy if best ask is already very attractive
            if best_ask is None or passive_buy_price < best_ask:
                orders.append(Order(product, passive_buy_price, buy_capacity))
        
        # Only place passive sell if we still have capacity and price is reasonable
        if sell_capacity > 0:
            # Don't place passive sell if best bid is already very attractive
            if best_bid is None or passive_sell_price > best_bid:
                orders.append(Order(product, passive_sell_price, -sell_capacity))
        
        return orders
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.buy_orders:
            return None
        return max(order_depth.buy_orders.keys())
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        if not order_depth.sell_orders:
            return None
        return min(order_depth.sell_orders.keys())


class Trader:
    """Main trader class using the optimized EMERALDS strategy."""
    
    def __init__(self):
        self.emeralds_strategy = EmeraldsStrategyV2()
    
    def run(self, state: TradingState):
        result = {}
        
        for product in state.order_depths:
            if product == "EMERALDS":
                result[product] = self.emeralds_strategy.run(state, product)
            else:
                result[product] = []
        
        conversions = 0
        trader_data = ""
        
        return result, conversions, trader_data
