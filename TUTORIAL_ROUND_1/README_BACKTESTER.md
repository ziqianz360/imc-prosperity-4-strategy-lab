# IMC Prosperity 4 Backtester

A backtesting framework for testing trading strategies on historical data from IMC Prosperity 4 tutorial round.

## Files

| File | Description |
|------|-------------|
| `backtester.py` | Core backtesting engine |
| `datamodel.py` | Data models (TradingState, Order, OrderDepth, etc.) |
| `trader_example.py` | Example trading strategies |
| `run_backtest.py` | Command-line tool for running backtests |
| `simple_example.py` | Minimal example for getting started |

## Quick Start

### 1. Run a Simple Backtest

```bash
python run_backtest.py
```

This runs the tutorial strategy on `prices_round_0_day_-1.csv`.

### 2. Try Different Strategies

```bash
# Tutorial mean-reversion strategy (default)
python run_backtest.py --strategy tutorial

# Simple market maker
python run_backtest.py --strategy market_maker

# Buy and hold
python run_backtest.py --strategy buy_and_hold

# Arbitrage on fair value
python run_backtest.py --strategy arbitrage
```

### 3. Use Different Data Files

```bash
python run_backtest.py --file prices_round_0_day_-2.csv
```

### 4. Compare All Strategies

```bash
python run_backtest.py --compare
```

### 5. See Detailed Trade Log

```bash
python run_backtest.py -v  # or --verbose
```

### 6. Save Trade History

```bash
python run_backtest.py -o my_trades.csv
```

## Writing Your Own Strategy

Create a class with a `run` method:

```python
from datamodel import TradingState, OrderDepth, Order
from typing import Dict, List

class MyTrader:
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }
    
    def run(self, state: TradingState):
        """
        Called every timestamp with the current market state.
        
        Returns:
            result: Dict[str, List[Order]] - orders to place
            conversions: int - conversion requests
            traderData: str - data to persist between iterations
        """
        result = {}
        
        for product in state.order_depths:
            order_depth = state.order_depths[product]
            orders = []
            
            position = state.position.get(product, 0)
            limit = self.POSITION_LIMITS[product]
            
            # Get order book data
            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            
            # Your trading logic here...
            # Example: Buy if we have capacity
            if position < limit:
                orders.append(Order(product, best_ask, 1))
            
            result[product] = orders
        
        return result, 0, ""
```

Then test it:

```python
from backtester import Backtester

backtester = Backtester("prices_round_0_day_-1.csv")
trader = MyTrader()
result = backtester.run_backtest(trader)

print(f"PnL: {result.total_pnl}")
print(f"Trades: {result.num_trades}")
```

## Data Format

The CSV files use semicolon separators with these columns:

- `day` - Trading day
- `timestamp` - Time in milliseconds
- `product` - Product name (EMERALDS, TOMATOES)
- `bid_price_1/2/3` - Bid prices
- `bid_volume_1/2/3` - Bid volumes
- `ask_price_1/2/3` - Ask prices
- `ask_volume_1/2/3` - Ask volumes
- `mid_price` - Mid price
- `profit_and_loss` - Reference PnL

## Backtest Output

The backtester returns a `BacktestResult` with:

| Metric | Description |
|--------|-------------|
| `total_pnl` | Total profit/loss (realized + unrealized) |
| `realized_pnl` | PnL from closed trades |
| `unrealized_pnl` | PnL from open positions (mark to market) |
| `num_trades` | Number of executed trades |
| `max_position` | Maximum position reached per product |
| `final_position` | Final position per product |
| `sharpe_ratio` | Sharpe ratio (annualized) |

## How Order Execution Works

1. Your `run()` method receives a `TradingState` with current market data
2. You return a list of `Order` objects you want to place
3. The backtester matches your orders against the order book:
   - **Buy orders**: Execute if there's an ask ≤ your price
   - **Sell orders**: Execute if there's a bid ≥ your price
4. Position limits are enforced (±20 for tutorial)
5. Unfilled orders are ignored (no pending order queue)

## Tips for Strategy Development

1. **Start with the tutorial strategy** - It's a proven baseline
2. **Check position limits** - The backtester enforces them automatically
3. **Use `traderData`** to persist state between iterations (e.g., price history)
4. **Test on both days** - Day -1 and Day -2 have different characteristics
5. **Verbose mode** is helpful for debugging execution

## Example Strategies Included

| Strategy | Description | Typical PnL |
|----------|-------------|-------------|
| `tutorial` | Mean reversion with moving average | ~200-900 |
| `market_maker` | Captures bid-ask spread | Varies |
| `buy_and_hold` | Buy max at start, hold | Usually negative |
| `arbitrage` | Trade around fair value | Varies |

## Troubleshooting

### No trades executed?
- Check your price conditions (are they realistic given the data?)
- Verify you're not hitting position limits immediately
- Use verbose mode to see what's happening

### Unexpected PnL?
- Remember final PnL includes mark-to-market of open positions
- Check the trade history for unexpected trades

### Import errors?
- Make sure all files are in the same directory
- Run from the `TUTORIAL_ROUND_1` directory
