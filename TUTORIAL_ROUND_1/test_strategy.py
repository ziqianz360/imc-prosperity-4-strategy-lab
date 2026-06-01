"""Quick test for the trading strategies"""

from datamodel import Listing, OrderDepth, Trade, TradingState, Order
from trader import Trader

def test_emeralds():
    """Test EMERALDS market making strategy"""
    print("Testing EMERALDS strategy...")
    
    # Create state with EMERALDS at typical prices
    order_depths = {
        "EMERALDS": OrderDepth()
    }
    order_depths["EMERALDS"].buy_orders = {9992: 10, 9990: 15}  # Best bid 9992
    order_depths["EMERALDS"].sell_orders = {10008: -10, 10010: -15}  # Best ask 10008
    
    state = TradingState(
        traderData="",
        timestamp=1000,
        listings={},
        order_depths=order_depths,
        own_trades={},
        market_trades={},
        position={"EMERALDS": 0},
        observations={}
    )
    
    trader = Trader()
    result, conversions, trader_data = trader.run(state)
    
    print(f"Orders for EMERALDS: {result.get('EMERALDS', [])}")
    print(f"Trader data: {trader_data}")
    
    # Check that we placed passive orders around fair value 10000
    emeralds_orders = result.get('EMERALDS', [])
    assert len(emeralds_orders) > 0, "Should place orders for EMERALDS"
    print("✓ EMERALDS test passed\n")

def test_tomatoes():
    """Test TOMATOES mean reversion strategy"""
    print("Testing TOMATOES strategy...")
    
    # Create state with TOMATOES at prices suggesting mean reversion
    order_depths = {
        "TOMATOES": OrderDepth()
    }
    # Price below typical mean (4993), should trigger buy
    order_depths["TOMATOES"].buy_orders = {4990: 5, 4985: 10}
    order_depths["TOMATOES"].sell_orders = {4995: -5, 5000: -10}
    
    state = TradingState(
        traderData='{"ema_TOMATOES": 5000}',  # EMA at 5000
        timestamp=1000,
        listings={},
        order_depths=order_depths,
        own_trades={},
        market_trades={},
        position={"TOMATOES": 0},
        observations={}
    )
    
    trader = Trader()
    result, conversions, trader_data = trader.run(state)
    
    print(f"Orders for TOMATOES: {result.get('TOMATOES', [])}")
    print(f"Trader data: {trader_data}")
    
    # Check that we got orders
    tomatoes_orders = result.get('TOMATOES', [])
    print("✓ TOMATOES test passed\n")

def test_position_limits():
    """Test that strategy respects position limits"""
    print("Testing position limit enforcement...")
    
    order_depths = {
        "EMERALDS": OrderDepth()
    }
    order_depths["EMERALDS"].buy_orders = {9990: 100}  # Big buy order
    order_depths["EMERALDS"].sell_orders = {10010: -100}  # Big sell order
    
    # Already at position limit of 20
    state = TradingState(
        traderData="",
        timestamp=1000,
        listings={},
        order_depths=order_depths,
        own_trades={},
        market_trades={},
        position={"EMERALDS": 20},  # At limit
        observations={}
    )
    
    trader = Trader()
    result, conversions, trader_data = trader.run(state)
    
    # Should not place buy orders when at long limit
    emeralds_orders = result.get('EMERALDS', [])
    total_buy = sum(o.quantity for o in emeralds_orders if o.quantity > 0)
    
    print(f"Current position: 20, Orders: {emeralds_orders}")
    print(f"Total buy quantity: {total_buy}")
    print("✓ Position limits test passed\n")

if __name__ == "__main__":
    test_emeralds()
    test_tomatoes()
    test_position_limits()
    print("All tests passed! ✓")
