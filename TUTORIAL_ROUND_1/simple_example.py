#!/usr/bin/env python3
"""
Simple example of how to use the backtester with a custom strategy.

This is a minimal example to get you started quickly.
"""

from typing import Dict, List
from datamodel import TradingState, OrderDepth, Order
from backtester import Backtester


class MyTrader:
    """
    Simple trend-following strategy for TOMATOES.
    
    Tracks price history and buys when price drops significantly,
    sells when price rises significantly.
    """
    
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }
    
    def __init__(self):
        self.price_history = {}
    
    def run(self, state: TradingState):
        result = {}
        
        for product in state.order_depths:
            order_depth = state.order_depths[product]
            orders = []
            
            position = state.position.get(product, 0)
            limit = self.POSITION_LIMITS[product]
            
            if not order_depth.buy_orders or not order_depth.sell_orders:
                result[product] = orders
                continue
            
            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            mid_price = (best_bid + best_ask) / 2
            
            # Track price history
            if product not in self.price_history:
                self.price_history[product] = []
            self.price_history[product].append(mid_price)
            
            # Strategy for TOMATOES
            if product == "TOMATOES" and len(self.price_history[product]) >= 10:
                prices = self.price_history[product]
                
                # Calculate average of recent prices
                recent_avg = sum(prices[-10:]) / 10
                
                # Buy if current price is below recent average (mean reversion)
                if mid_price < recent_avg - 1.0:  # Price is $1+ below average
                    buy_capacity = limit - position
                    if buy_capacity > 0:
                        # Buy at ask price
                        qty = min(5, buy_capacity)
                        orders.append(Order(product, best_ask, qty))
                
                # Sell if current price is above recent average
                elif mid_price > recent_avg + 1.0:  # Price is $1+ above average
                    sell_capacity = limit + position
                    if sell_capacity > 0:
                        # Sell at bid price
                        qty = min(5, sell_capacity)
                        orders.append(Order(product, best_bid, -qty))
            
            result[product] = orders
        
        return result, 0, ""


def main():
    """Run the backtest."""
    
    # Create backtester
    backtester = Backtester("prices_round_0_day_-1.csv", verbose=False)
    
    # Create trader
    trader = MyTrader()
    
    # Run backtest
    result = backtester.run_backtest(trader)
    
    # Print results
    print("=" * 60)
    print("Backtest Results")
    print("=" * 60)
    print(f"Total PnL:        {result.total_pnl:,.2f}")
    print(f"Realized PnL:     {result.realized_pnl:,.2f}")
    print(f"Unrealized PnL:   {result.unrealized_pnl:,.2f}")
    print(f"Number of Trades: {result.num_trades}")
    print(f"Max Position:     {result.max_position}")
    print(f"Final Position:   {result.final_position}")
    print(f"Sharpe Ratio:     {result.sharpe_ratio:.4f}")
    print("=" * 60)
    
    # Show trade history
    if result.num_trades > 0:
        print("\nFirst 10 trades:")
        trades_df = backtester.get_trade_history().head(10)
        print(trades_df.to_string(index=False))


if __name__ == "__main__":
    main()
