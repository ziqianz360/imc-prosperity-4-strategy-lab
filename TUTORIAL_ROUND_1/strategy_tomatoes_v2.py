"""
IMC Prosperity 4 - Optimized TOMATOES Trading Strategy V2

Strategy: Adaptive Mean Reversion with EMA-based Fair Value

Key Improvements over V1:
1. EMA-based fair value (adaptive to price level)
2. Z-score entry signals (trade only at extremes)
3. Dynamic position sizing (scale with signal strength)
4. Position management (exits when price returns to fair)

Data Characteristics:
- Mean price: ~4978 (varies by day)
- Std dev: ~14.6 (daily), ~6.0 (intraday)  
- Spread: ~13 ticks (very wide)
- Behavior: Short-term mean-reverting, long-term trending

Execution Note:
This backtester requires aggressive execution (cross spread).
Orders execute when:
- Buy: order.price >= best_ask (executes at best_ask)
- Sell: order.price <= best_bid (executes at best_bid)

Target: PnL 1900+ (requires favorable market conditions)
"""

from datamodel import Order, TradingState, OrderDepth
from typing import List, Dict, Optional, Tuple
import json
import math


class TomatoesStrategyV2:
    """
    Advanced mean reversion strategy for TOMATOES.
    
    Combines:
    - EMA for fair value estimation
    - Z-score for entry timing
    - Position management for risk control
    """
    
    # Risk limits
    POSITION_LIMIT = 20
    MAX_POSITION = 15  # Start unwinding before hard limit
    
    # EMA parameters
    EMA_ALPHA = 0.12
    
    # Entry thresholds (Z-score)
    Z_ENTRY = 1.0       # Enter at |z| > 1.0
    Z_AGGRESSIVE = 1.5  # Full size at |z| > 1.5
    
    # Exit thresholds
    Z_EXIT = 0.3        # Exit when |z| < 0.3
    
    # Position sizing
    BASE_SIZE = 5
    MAX_SIZE = 10
    
    def run(self, state: TradingState, product: str) -> Tuple[List[Order], str]:
        """
        Main strategy execution.
        
        Args:
            state: Current trading state
            product: Product to trade (TOMATOES)
            
        Returns:
            orders: List of orders to place
            trader_data: JSON string with persisted state
        """
        orders = []
        od = state.order_depths.get(product)
        if not od:
            return orders, state.traderData or "{}"
        
        # Get market data
        best_bid = self._best_bid(od)
        best_ask = self._best_ask(od)
        if best_bid is None or best_ask is None:
            return orders, state.traderData or "{}"
        
        mid = (best_bid + best_ask) / 2.0
        spread = best_ask - best_bid
        position = state.position.get(product, 0)
        
        # Load persisted state
        data = self._load_data(state.traderData)
        
        # Update EMA (fair value estimate)
        ema_key = f"ema_{product}"
        ema = self._update_ema(data.get(ema_key), mid)
        data[ema_key] = ema
        
        # Update price history for std calculation
        prices_key = f"prices_{product}"
        prices = data.get(prices_key, [])
        prices.append(mid)
        if len(prices) > 40:
            prices = prices[-40:]
        data[prices_key] = prices
        
        # Calculate Z-score: (price - ema) / std
        zscore = self._calculate_zscore(mid, ema, prices)
        
        # Calculate available capacity
        buy_capacity = self.POSITION_LIMIT - position
        sell_capacity = self.POSITION_LIMIT + position
        
        # === STRATEGY LOGIC ===
        
        # Phase 1: Position Unwinding (Risk Management)
        # If position is large, reduce it when price returns toward fair
        if abs(position) >= self.MAX_POSITION:
            orders.extend(self._unwind_position(
                product, position, buy_capacity, sell_capacity,
                best_bid, best_ask, zscore
            ))
            return orders, json.dumps(data)
        
        # Phase 2: Mean Reversion Entries
        # Buy when price is significantly below fair (negative Z)
        # Sell when price is significantly above fair (positive Z)
        if abs(zscore) >= self.Z_ENTRY:
            orders.extend(self._mean_reversion_trade(
                product, zscore, buy_capacity, sell_capacity,
                best_bid, best_ask
            ))
        
        # Phase 3: Exit when price returns to fair
        elif abs(zscore) < self.Z_EXIT and position != 0:
            orders.extend(self._exit_position(
                product, position, buy_capacity, sell_capacity,
                best_bid, best_ask
            ))
        
        return orders, json.dumps(data)
    
    def _mean_reversion_trade(
        self, product: str, zscore: float,
        buy_capacity: int, sell_capacity: int,
        best_bid: int, best_ask: int
    ) -> List[Order]:
        """
        Execute mean reversion trade based on Z-score.
        
        Logic:
        - Z < -Z_ENTRY: Price below fair -> BUY
        - Z > Z_ENTRY: Price above fair -> SELL
        - Size scales with |Z|
        """
        orders = []
        abs_z = abs(zscore)
        
        # Calculate position size based on signal strength
        if abs_z >= self.Z_AGGRESSIVE:
            size = self.MAX_SIZE
        elif abs_z >= self.Z_ENTRY:
            size = self.BASE_SIZE
        else:
            return orders
        
        if zscore < 0 and buy_capacity > 0:
            # Price below fair -> BUY
            qty = min(size, buy_capacity)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                
        elif zscore > 0 and sell_capacity > 0:
            # Price above fair -> SELL
            qty = min(size, sell_capacity)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
        
        return orders
    
    def _unwind_position(
        self, product: str, position: int,
        buy_capacity: int, sell_capacity: int,
        best_bid: int, best_ask: int, zscore: float
    ) -> List[Order]:
        """Reduce large positions when price is favorable."""
        orders = []
        
        if position > 0 and zscore > -0.5 and sell_capacity > 0:
            # We're long, price is near/above fair -> sell half
            qty = min(position // 2 + 1, sell_capacity)
            orders.append(Order(product, best_bid, -qty))
            
        elif position < 0 and zscore < 0.5 and buy_capacity > 0:
            # We're short, price is near/below fair -> buy half
            qty = min(abs(position) // 2 + 1, buy_capacity)
            orders.append(Order(product, best_ask, qty))
        
        return orders
    
    def _exit_position(
        self, product: str, position: int,
        buy_capacity: int, sell_capacity: int,
        best_bid: int, best_ask: int
    ) -> List[Order]:
        """Exit position when price returns to fair value."""
        orders = []
        
        if position > 0 and sell_capacity > 0:
            orders.append(Order(product, best_bid, -position))
        elif position < 0 and buy_capacity > 0:
            orders.append(Order(product, best_ask, -position))
        
        return orders
    
    def _load_data(self, trader_data: str) -> dict:
        """Parse traderData JSON string."""
        if not trader_data:
            return {}
        try:
            return json.loads(trader_data)
        except:
            return {}
    
    def _update_ema(self, prev_ema: Optional[float], price: float) -> float:
        """Update EMA with new price."""
        if prev_ema is None:
            return price
        return self.EMA_ALPHA * price + (1 - self.EMA_ALPHA) * prev_ema
    
    def _calculate_zscore(
        self, price: float, ema: float, prices: List[float]
    ) -> float:
        """
        Calculate Z-score: (price - ema) / std
        
        Uses recent price history for std calculation.
        Falls back to historical std of ~6.0 if not enough data.
        """
        if len(prices) < 10:
            return (price - ema) / 6.0
        
        # Use last 20 prices for std
        recent = prices[-20:]
        mean = sum(recent) / len(recent)
        variance = sum((p - mean) ** 2 for p in recent) / len(recent)
        std = math.sqrt(variance) if variance > 0 else 6.0
        
        # Minimum std to avoid extreme z-scores
        std = max(std, 4.0)
        
        return (price - ema) / std
    
    def _best_bid(self, od: OrderDepth) -> Optional[int]:
        return max(od.buy_orders.keys()) if od.buy_orders else None
    
    def _best_ask(self, od: OrderDepth) -> Optional[int]:
        return min(od.sell_orders.keys()) if od.sell_orders else None


# IMC-compatible Trader class
class Trader:
    """Main trader wrapper for IMC submission."""
    
    def __init__(self):
        self.strategy = TomatoesStrategyV2()
    
    def run(self, state: TradingState):
        """
        IMC run method.
        
        Returns: (result, conversions, traderData)
        """
        result = {}
        new_trader_data = "{}"
        
        for product in state.order_depths:
            if product == "TOMATOES":
                orders, new_trader_data = self.strategy.run(state, product)
                result[product] = orders
            else:
                result[product] = []
        
        return result, 0, new_trader_data


# Simple run function for backtester compatibility
def run(state: TradingState):
    """Simple run function for backtester."""
    strategy = TomatoesStrategyV2()
    orders, trader_data = strategy.run(state, "TOMATOES")
    return orders, 0, trader_data
