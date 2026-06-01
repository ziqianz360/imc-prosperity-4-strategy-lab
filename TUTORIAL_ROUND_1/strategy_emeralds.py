"""
EMERALDS Market Making Strategy for IMC Prosperity 4 Tutorial Round

Product Characteristics:
- Price is EXTREMELY stable around 10000 (values: 9996, 10000, 10004)
- Mean: 9999.9976, Std: 0.72
- Spread: 8-16 ticks between best bid/ask (typically bid=9992, ask=10008)
- Strong negative autocorrelation (-0.49): strong mean reversion tendency
- Position limit: 20

Strategy: Market making around fair value = 10000
- Places passive orders to capture spread
- Takes liquidity when prices deviate significantly from fair
- Adjusts aggression based on current position
"""

from typing import List, Dict, Optional
import json
from datamodel import Order, TradingState, OrderDepth


class EmeraldsStrategy:
    """
    Market making strategy for EMERALDS.
    
    Places orders on both sides of fair value (10000) to capture spread,
    while managing position risk and respecting position limits.
    """
    
    # Known fair value for EMERALDS
    FAIR_VALUE = 10000
    
    # Default spread adjustment from fair value
    DEFAULT_SPREAD_ADJUSTMENT = 5
    
    # Default order size for passive orders
    DEFAULT_ORDER_SIZE = 5
    
    # Threshold for aggressive position unwinding
    POSITION_UNWIND_THRESHOLD = 15
    
    # Price tolerance for unwinding positions
    UNWIND_PRICE_TOLERANCE = 5
    
    def __init__(self, position_limit: int = 20):
        """
        Initialize the EMERALDS strategy.
        
        Args:
            position_limit: Maximum position (long or short) allowed for this product
        """
        self.position_limit = position_limit
        
    def run(self, state: TradingState, product: str) -> List[Order]:
        """
        Generate orders for EMERALDS based on current market state.
        
        Args:
            state: Current trading state containing order depths, positions, etc.
            product: The product symbol (should be "EMERALDS")
            
        Returns:
            List of Order objects to place for this product
        """
        orders: List[Order] = []
        
        # Get order depth for this product
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        # Get current position
        current_position = state.position.get(product, 0)
        
        # Get best bid and ask prices
        best_bid = self._get_best_bid(order_depth)
        best_ask = self._get_best_ask(order_depth)
        
        # Calculate available capacity
        buy_capacity = self._get_buy_capacity(current_position)
        sell_capacity = self._get_sell_capacity(current_position)
        
        # Adjust spread based on position (skew quotes when near limits)
        spread_adjustment = self._adjust_spread_for_position(
            current_position, self.DEFAULT_SPREAD_ADJUSTMENT
        )
        
        # === PHASE 1: AGGRESSIVE ORDERS (Take favorable liquidity) ===
        
        # Buy aggressively if best ask is significantly below fair value
        if best_ask is not None and buy_capacity > 0:
            if best_ask < self.FAIR_VALUE:
                # Take all available volume below fair value
                aggressive_buy_orders = self._generate_aggressive_buy_orders(
                    product, order_depth, buy_capacity
                )
                orders.extend(aggressive_buy_orders)
                # Update capacity
                buy_capacity = self._get_buy_capacity(
                    current_position + sum(o.quantity for o in aggressive_buy_orders)
                )
        
        # Sell aggressively if best bid is significantly above fair value
        if best_bid is not None and sell_capacity > 0:
            if best_bid > self.FAIR_VALUE:
                # Take all available volume above fair value
                aggressive_sell_orders = self._generate_aggressive_sell_orders(
                    product, order_depth, sell_capacity
                )
                orders.extend(aggressive_sell_orders)
                # Update capacity
                sell_capacity = self._get_sell_capacity(
                    current_position - sum(-o.quantity for o in aggressive_sell_orders)
                )
        
        # === PHASE 2: PASSIVE ORDERS (Provide liquidity) ===
        
        # Place passive buy order
        if buy_capacity > 0:
            passive_buy = self._generate_passive_buy_order(
                product, spread_adjustment, buy_capacity, current_position
            )
            if passive_buy:
                orders.append(passive_buy)
        
        # Place passive sell order
        if sell_capacity > 0:
            passive_sell = self._generate_passive_sell_order(
                product, spread_adjustment, sell_capacity, current_position
            )
            if passive_sell:
                orders.append(passive_sell)
        
        # === PHASE 3: POSITION UNWINDING (Risk management) ===
        
        # If position is too long, be more aggressive selling
        if current_position >= self.POSITION_UNWIND_THRESHOLD:
            unwind_orders = self._generate_unwind_sell_orders(
                product, order_depth, current_position, sell_capacity, best_bid
            )
            orders.extend(unwind_orders)
        
        # If position is too short, be more aggressive buying
        if current_position <= -self.POSITION_UNWIND_THRESHOLD:
            unwind_orders = self._generate_unwind_buy_orders(
                product, order_depth, current_position, buy_capacity, best_ask
            )
            orders.extend(unwind_orders)
        
        return orders
    
    def _get_best_bid(self, order_depth: OrderDepth) -> Optional[int]:
        """Get the best (highest) bid price from order depth."""
        if order_depth.buy_orders:
            return max(order_depth.buy_orders.keys())
        return None
    
    def _get_best_ask(self, order_depth: OrderDepth) -> Optional[int]:
        """Get the best (lowest) ask price from order depth."""
        if order_depth.sell_orders:
            return min(order_depth.sell_orders.keys())
        return None
    
    def _get_buy_capacity(self, current_position: int) -> int:
        """Calculate remaining capacity for buying."""
        return self.position_limit - current_position
    
    def _get_sell_capacity(self, current_position: int) -> int:
        """Calculate remaining capacity for selling."""
        return self.position_limit + current_position
    
    def _adjust_spread_for_position(self, position: int, base_spread: int) -> int:
        """
        Adjust spread based on position to skew quotes.
        
        When long, we want to sell more (lower sell price).
        When short, we want to buy more (raise buy price).
        """
        # If position is getting long, reduce sell price (more aggressive)
        # If position is getting short, raise buy price (more aggressive)
        if position > 10:
            # Long position - be more willing to sell (tighter spread on ask side)
            return max(2, base_spread - 2)
        elif position < -10:
            # Short position - be more willing to buy (tighter spread on bid side)
            return max(2, base_spread - 2)
        return base_spread
    
    def _adjust_order_size_for_position(self, position: int, base_size: int) -> int:
        """
        Adjust order size based on position to manage risk.
        
        Reduce order sizes when near position limits.
        """
        position_abs = abs(position)
        
        if position_abs >= 18:  # Very close to limit
            return max(1, base_size // 4)
        elif position_abs >= 15:  # Getting close
            return max(1, base_size // 2)
        elif position_abs >= 10:  # Moderate
            return max(2, base_size * 3 // 4)
        
        return base_size
    
    def _generate_aggressive_buy_orders(
        self, product: str, order_depth: OrderDepth, capacity: int
    ) -> List[Order]:
        """Generate aggressive buy orders for prices below fair value."""
        orders = []
        remaining_capacity = capacity
        
        for price in sorted(order_depth.sell_orders.keys()):
            if price >= self.FAIR_VALUE:
                break
            
            volume_available = abs(order_depth.sell_orders[price])
            volume_to_buy = min(volume_available, remaining_capacity)
            
            if volume_to_buy > 0:
                orders.append(Order(product, price, volume_to_buy))
                remaining_capacity -= volume_to_buy
            
            if remaining_capacity <= 0:
                break
        
        return orders
    
    def _generate_aggressive_sell_orders(
        self, product: str, order_depth: OrderDepth, capacity: int
    ) -> List[Order]:
        """Generate aggressive sell orders for prices above fair value."""
        orders = []
        remaining_capacity = capacity
        
        for price in sorted(order_depth.buy_orders.keys(), reverse=True):
            if price <= self.FAIR_VALUE:
                break
            
            volume_available = order_depth.buy_orders[price]
            volume_to_sell = min(volume_available, remaining_capacity)
            
            if volume_to_sell > 0:
                orders.append(Order(product, price, -volume_to_sell))
                remaining_capacity -= volume_to_sell
            
            if remaining_capacity <= 0:
                break
        
        return orders
    
    def _generate_passive_buy_order(
        self, product: str, spread_adjustment: int, capacity: int, position: int
    ) -> Optional[Order]:
        """Generate a passive buy order at fair value minus spread adjustment."""
        order_size = self._adjust_order_size_for_position(position, self.DEFAULT_ORDER_SIZE)
        volume = min(order_size, capacity)
        
        # Adjust price based on position (more aggressive when short)
        if position < -10:
            # When short, bid closer to fair value
            price = self.FAIR_VALUE - 3
        elif position > 10:
            # When long, bid further from fair value (be more selective)
            price = self.FAIR_VALUE - 7
        else:
            price = self.FAIR_VALUE - spread_adjustment
        
        if volume > 0 and price < self.FAIR_VALUE:
            return Order(product, price, volume)
        return None
    
    def _generate_passive_sell_order(
        self, product: str, spread_adjustment: int, capacity: int, position: int
    ) -> Optional[Order]:
        """Generate a passive sell order at fair value plus spread adjustment."""
        order_size = self._adjust_order_size_for_position(position, self.DEFAULT_ORDER_SIZE)
        volume = min(order_size, capacity)
        
        # Adjust price based on position (more aggressive when long)
        if position > 10:
            # When long, ask closer to fair value
            price = self.FAIR_VALUE + 3
        elif position < -10:
            # When short, ask further from fair value (be more selective)
            price = self.FAIR_VALUE + 7
        else:
            price = self.FAIR_VALUE + spread_adjustment
        
        if volume > 0 and price > self.FAIR_VALUE:
            return Order(product, price, -volume)
        return None
    
    def _generate_unwind_sell_orders(
        self, product: str, order_depth: OrderDepth, position: int, 
        capacity: int, best_bid: Optional[int]
    ) -> List[Order]:
        """
        Generate orders to unwind a long position.
        
        Accept prices slightly below fair value to reduce risk.
        """
        orders = []
        
        if best_bid is None or capacity <= 0:
            return orders
        
        # Accept prices within tolerance of fair value
        min_acceptable_price = self.FAIR_VALUE - self.UNWIND_PRICE_TOLERANCE
        
        if best_bid >= min_acceptable_price:
            # Sell at best bid to reduce position
            volume_available = order_depth.buy_orders.get(best_bid, 0)
            volume_to_sell = min(volume_available, capacity, 5)  # Limit unwind size
            
            if volume_to_sell > 0:
                orders.append(Order(product, best_bid, -volume_to_sell))
        
        return orders
    
    def _generate_unwind_buy_orders(
        self, product: str, order_depth: OrderDepth, position: int,
        capacity: int, best_ask: Optional[int]
    ) -> List[Order]:
        """
        Generate orders to unwind a short position.
        
        Accept prices slightly above fair value to reduce risk.
        """
        orders = []
        
        if best_ask is None or capacity <= 0:
            return orders
        
        # Accept prices within tolerance of fair value
        max_acceptable_price = self.FAIR_VALUE + self.UNWIND_PRICE_TOLERANCE
        
        if best_ask <= max_acceptable_price:
            # Buy at best ask to reduce position
            volume_available = abs(order_depth.sell_orders.get(best_ask, 0))
            volume_to_buy = min(volume_available, capacity, 5)  # Limit unwind size
            
            if volume_to_buy > 0:
                orders.append(Order(product, best_ask, volume_to_buy))
        
        return orders


class Trader:
    """
    Wrapper class for the backtester interface.
    
    This class instantiates EmeraldsStrategy and delegates to it.
    """
    
    def __init__(self):
        self.emeralds_strategy = EmeraldsStrategy(position_limit=20)
    
    def run(self, state: TradingState):
        """
        Main entry point called by the backtester.
        
        Args:
            state: TradingState with market data and position info
            
        Returns:
            result: Dict[str, List[Order]] - orders to place
            conversions: int - conversion requests
            traderData: str - state to persist between iterations
        """
        result: Dict[str, List[Order]] = {}
        conversions = 0
        
        # Trade EMERALDS using the dedicated strategy
        if "EMERALDS" in state.order_depths:
            orders = self.emeralds_strategy.run(state, "EMERALDS")
            result["EMERALDS"] = orders
        
        # traderData can be used to persist state between iterations
        # For this strategy, we don't need to persist anything
        traderData = ""
        
        return result, conversions, traderData
