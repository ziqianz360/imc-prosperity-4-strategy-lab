"""
Mean Reversion Trading Strategy for TOMATOES.

This strategy exploits the mean-reverting nature of TOMATOES prices
by using an Exponential Moving Average (EMA) as a fair value estimate.
When price deviates significantly from the EMA, we trade expecting
reversion back to the mean.
"""

from typing import List, Dict
import json
import math

from datamodel import TradingState, OrderDepth, Order


class TomatoesStrategy:
    """
    Mean reversion strategy for TOMATOES using EMA.
    
    Strategy Logic:
    - Calculate EMA as dynamic fair value estimate
    - Buy when price is significantly below EMA (expect bounce up)
    - Sell when price is significantly above EMA (expect pullback)
    - Scale order sizes based on current position to manage risk
    """
    
    def __init__(self, position_limit: int = 20, ema_alpha: float = 0.2, threshold: float = 2.0):
        """
        Initialize the TomatoesStrategy.
        
        Args:
            position_limit: Maximum absolute position allowed (default: 20)
            ema_alpha: EMA smoothing factor (0-1). Higher = more responsive to recent prices (default: 0.2)
            threshold: Minimum deviation from EMA required to trade (default: 2.0)
        """
        self.position_limit = position_limit
        self.ema_alpha = ema_alpha
        self.threshold = threshold
        self.product = "TOMATOES"
    
    def _load_state(self, traderData: str) -> Dict:
        """
        Load persisted state from previous iteration.
        
        Args:
            traderData: JSON string containing state from previous run
            
        Returns:
            Dictionary containing EMA value and price history
        """
        if traderData:
            try:
                data = json.loads(traderData)
                # Ensure required keys exist
                if "ema" not in data:
                    data["ema"] = None
                if "price_history" not in data:
                    data["price_history"] = []
                return data
            except json.JSONDecodeError:
                pass
        
        # Default state for first iteration
        return {
            "ema": None,           # Current EMA value
            "price_history": []    # Recent price history for diagnostics
        }
    
    def _save_state(self, data: Dict) -> str:
        """
        Serialize state to string for persistence.
        
        Args:
            data: Dictionary containing state to persist
            
        Returns:
            JSON string representation of state
        """
        return json.dumps(data)
    
    def _calculate_mid_price(self, order_depth: OrderDepth) -> float:
        """
        Calculate mid price from order book.
        
        Args:
            order_depth: Current order book state
            
            Returns:
                Mid price as average of best bid and best ask
        """
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
        
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        
        return (best_bid + best_ask) / 2
    
    def _update_ema(self, current_ema: float, new_price: float) -> float:
        """
        Update EMA with new price observation.
        
        EMA formula: EMA_t = alpha * price_t + (1 - alpha) * EMA_{t-1}
        
        Args:
            current_ema: Previous EMA value (None if first observation)
            new_price: New price to incorporate
            
        Returns:
            Updated EMA value
        """
        if current_ema is None:
            # First observation: initialize EMA to current price
            return new_price
        
        # Standard EMA update
        return self.ema_alpha * new_price + (1 - self.ema_alpha) * current_ema
    
    def _calculate_order_quantity(self, 
                                   position: int, 
                                   available_volume: int,
                                   is_buy: bool) -> int:
        """
        Calculate order quantity based on position limits and available volume.
        
        Scales order size based on current position:
        - When buying: larger orders when short, smaller when near limit
        - When selling: larger orders when long, smaller when near limit
        
        Args:
            position: Current position
            available_volume: Available volume at the target price
            is_buy: True for buy order, False for sell order
            
        Returns:
            Quantity to trade (positive for buy, negative for sell)
        """
        if is_buy:
            # Buying: capacity is remaining long position
            capacity = self.position_limit - position
            # Scale up when short, scale down when near limit
            if position < 0:
                # We're short, be more aggressive buying
                base_qty = min(10, capacity)
            else:
                # We're neutral or long, be conservative
                base_qty = min(5, capacity)
        else:
            # Selling: capacity is remaining short position
            capacity = self.position_limit + position
            # Scale up when long, scale down when near limit
            if position > 0:
                # We're long, be more aggressive selling
                base_qty = min(10, capacity)
            else:
                # We're neutral or short, be conservative
                base_qty = min(5, capacity)
        
        # Don't exceed available volume
        qty = min(base_qty, available_volume)
        
        # Return signed quantity
        return qty if is_buy else -qty
    
    def run(self, state: TradingState, product: str = "TOMATOES") -> List[Order]:
        """
        Execute mean reversion strategy for TOMATOES.
        
        Args:
            state: Current trading state containing order depths, positions, etc.
            product: Product symbol to trade (default: "TOMATOES")
            
        Returns:
            List of orders to place
        """
        orders: List[Order] = []
        
        # Get order depth for this product
        if product not in state.order_depths:
            return orders
        
        order_depth: OrderDepth = state.order_depths[product]
        
        # Need both sides of the book to calculate mid price
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return orders
        
        # Get current position
        position = state.position.get(product, 0)
        
        # Load persisted state
        data = self._load_state(state.traderData)
        
        # Calculate current mid price
        mid_price = self._calculate_mid_price(order_depth)
        if mid_price is None:
            return orders
        
        # Update EMA with new price
        ema = self._update_ema(data["ema"], mid_price)
        data["ema"] = ema
        
        # Update price history (keep last 100 for diagnostics)
        data["price_history"].append(mid_price)
        if len(data["price_history"]) > 100:
            data["price_history"] = data["price_history"][-100:]
        
        # Need enough EMA history to trade (EMA is initialized to first price)
        # On first iteration, we can't determine deviation yet
        if len(data["price_history"]) < 1:
            # Persist state even if not trading
            state.traderData = self._save_state(data)
            return orders
        
        # Get best bid/ask
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = -order_depth.sell_orders[best_ask]  # Convert to positive
        
        # Calculate deviation from EMA
        # For buying: we want ask price to be below EMA (cheap to buy)
        buy_deviation = ema - best_ask
        # For selling: we want bid price to be above EMA (expensive to sell)
        sell_deviation = best_bid - ema
        
        # Trading logic: Mean reversion
        # Buy when price is significantly below EMA (expect bounce up)
        # Sell when price is significantly above EMA (expect pullback)
        
        # BUY signal: Ask price is below EMA - threshold
        if buy_deviation >= self.threshold:
            # Only buy if we have capacity
            if position < self.position_limit:
                qty = self._calculate_order_quantity(position, best_ask_volume, is_buy=True)
                if qty > 0:
                    orders.append(Order(product, best_ask, qty))
        
        # SELL signal: Bid price is above EMA + threshold
        if sell_deviation >= self.threshold:
            # Only sell if we have capacity
            if position > -self.position_limit:
                qty = self._calculate_order_quantity(position, best_bid_volume, is_buy=False)
                if qty < 0:
                    orders.append(Order(product, best_bid, qty))
        
        # Update traderData for next iteration
        # Note: The caller is responsible for returning this to the backtester
        state.traderData = self._save_state(data)
        
        return orders
    
    def get_state_info(self, state: TradingState) -> Dict:
        """
        Get diagnostic information about current strategy state.
        
        Useful for debugging and performance analysis.
        
        Args:
            state: Current trading state
            
        Returns:
            Dictionary with EMA, price history, etc.
        """
        data = self._load_state(state.traderData)
        return {
            "ema": data.get("ema"),
            "price_history_length": len(data.get("price_history", [])),
            "current_position": state.position.get(self.product, 0)
        }


# ============================================================================
# Integration with main Trader class
# ============================================================================

class Trader:
    """
    Main trader class that uses TomatoesStrategy for TOMATOES trading.
    
    This class provides the interface expected by the IMC Prosperity backtester.
    """
    
    def __init__(self):
        """Initialize the trader with TOMATOES strategy."""
        self.tomatoes_strategy = TomatoesStrategy(
            position_limit=20,
            ema_alpha=0.2,
            threshold=2.0
        )
    
    def run(self, state: TradingState):
        """
        Main trading logic called by the backtester.
        
        Args:
            state: TradingState with market data
            
        Returns:
            result: Dict[str, List[Order]] - orders to place
            conversions: int - conversion requests (not used in tutorial)
            traderData: str - state to persist between iterations
        """
        result: Dict[str, List[Order]] = {}
        conversions = 0
        
        # Run TOMATOES strategy
        tomato_orders = self.tomatoes_strategy.run(state, "TOMATOES")
        if tomato_orders:
            result["TOMATOES"] = tomato_orders
        
        # Return updated traderData
        return result, conversions, state.traderData
