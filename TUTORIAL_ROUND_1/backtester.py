#!/usr/bin/env python3
"""
IMC Prosperity 4 Tutorial Round Backtester

A simulator to test trading strategies on historical data.
"""

import argparse
import importlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd


# Position limit per product for tutorial round
POSITION_LIMIT = 20


@dataclass
class SimpleOrderDepth:
    """Simple OrderDepth class mimicking the IMC TradingState OrderDepth."""
    buy_orders: Dict[int, int] = field(default_factory=dict)   # price -> quantity
    sell_orders: Dict[int, int] = field(default_factory=dict)  # price -> quantity (negative values like IMC)

    def get_best_bid(self) -> Optional[int]:
        """Returns the highest bid price, or None if no bids."""
        if not self.buy_orders:
            return None
        return max(self.buy_orders.keys())
    
    def get_best_ask(self) -> Optional[int]:
        """Returns the lowest ask price, or None if no asks."""
        if not self.sell_orders:
            return None
        return min(self.sell_orders.keys())


@dataclass
class SimpleTradingState:
    """Simple TradingState class mimicking the IMC TradingState."""
    timestamp: int
    order_depths: Dict[str, SimpleOrderDepth]
    position: Dict[str, int]
    traderData: str = ""  # Persist state between iterations
    own_trades: Dict[str, List[Dict]] = field(default_factory=dict)
    market_trades: Dict[str, List[Dict]] = field(default_factory=dict)


@dataclass
class Trade:
    """Represents a single trade execution."""
    timestamp: int
    product: str
    price: float
    quantity: int  # positive for buy, negative for sell
    
    
def load_price_data(filepath: Path) -> pd.DataFrame:
    """Load price data from semicolon-separated CSV file."""
    df = pd.read_csv(filepath, sep=';')
    return df


def load_trade_data(filepath: Path) -> pd.DataFrame:
    """Load trade data from semicolon-separated CSV file."""
    df = pd.read_csv(filepath, sep=';')
    return df


def create_order_depth_from_row(row: pd.Series) -> SimpleOrderDepth:
    """Create OrderDepth from a price data row."""
    od = SimpleOrderDepth()
    
    # Add buy orders (up to 3 levels)
    for i in range(1, 4):
        price_col = f'bid_price_{i}'
        volume_col = f'bid_volume_{i}'
        if price_col in row and pd.notna(row[price_col]) and volume_col in row and pd.notna(row[volume_col]):
            price = int(row[price_col])
            volume = int(row[volume_col])
            if volume > 0:
                od.buy_orders[price] = od.buy_orders.get(price, 0) + volume
    
    # Add sell orders (up to 3 levels)
    for i in range(1, 4):
        price_col = f'ask_price_{i}'
        volume_col = f'ask_volume_{i}'
        if price_col in row and pd.notna(row[price_col]) and volume_col in row and pd.notna(row[volume_col]):
            price = int(row[price_col])
            volume = int(row[volume_col])
            if volume > 0:
                # Store as positive value (consistent with IMC format)
                od.sell_orders[price] = od.sell_orders.get(price, 0) + volume
    
    return od


def execute_order(
    order_depth: SimpleOrderDepth,
    product: str,
    price: int,
    quantity: int,
    current_position: int,
    position_limit: int = POSITION_LIMIT
) -> Tuple[List[Trade], int, float]:
    """
    Execute a single order against the order book.
    
    Returns:
        - List of Trade objects
        - New position
        - Realized PnL from this execution
    """
    trades = []
    realized_pnl = 0.0
    
    # Check position limit
    new_position = current_position + quantity
    if abs(new_position) > position_limit:
        # Reject order - would exceed position limit
        # Partial fill up to the limit
        max_quantity = position_limit - current_position if quantity > 0 else -position_limit - current_position
        if (quantity > 0 and max_quantity <= 0) or (quantity < 0 and max_quantity >= 0):
            return [], current_position, 0.0  # Cannot fill any
        quantity = max_quantity if quantity > 0 else max_quantity
        new_position = current_position + quantity
    
    if quantity == 0:
        return [], current_position, 0.0
    
    if quantity > 0:
        # Buy order - execute against asks
        # Sort asks by price (lowest first)
        sorted_asks = sorted(order_depth.sell_orders.items(), key=lambda x: x[0])
        remaining = quantity
        
        for ask_price, ask_volume in sorted_asks:
            if remaining <= 0:
                break
            if price >= ask_price:
                # Can execute
                fill_qty = min(remaining, ask_volume)
                
                # Calculate realized PnL
                if current_position < 0:
                    # Closing short position
                    close_qty = min(fill_qty, abs(current_position))
                    realized_pnl += close_qty * (current_position_avg_price(current_position) - ask_price)
                    current_position += close_qty
                    remaining_to_fill = fill_qty - close_qty
                    
                    # Opening long position
                    if remaining_to_fill > 0:
                        current_position += remaining_to_fill
                else:
                    # Opening or adding to long position
                    current_position += fill_qty
                
                trades.append(Trade(0, product, ask_price, fill_qty))
                remaining -= fill_qty
                
                # Update order book
                order_depth.sell_orders[ask_price] += fill_qty  # fill_qty is positive, add to negative
                if order_depth.sell_orders[ask_price] >= 0:  # Sell orders are negative
                    del order_depth.sell_orders[ask_price]
    else:
        # Sell order - execute against bids
        # Sort bids by price (highest first)
        sorted_bids = sorted(order_depth.buy_orders.items(), key=lambda x: -x[0])
        remaining = -quantity  # Make positive for easier math
        
        for bid_price, bid_volume in sorted_bids:
            if remaining <= 0:
                break
            if price <= bid_price:
                # Can execute
                fill_qty = min(remaining, bid_volume)
                
                # Calculate realized PnL
                if current_position > 0:
                    # Closing long position
                    close_qty = min(fill_qty, current_position)
                    realized_pnl += close_qty * (bid_price - current_position_avg_price(current_position))
                    current_position -= close_qty
                    remaining_to_fill = fill_qty - close_qty
                    
                    # Opening short position
                    if remaining_to_fill > 0:
                        current_position -= remaining_to_fill
                else:
                    # Opening or adding to short position
                    current_position -= fill_qty
                
                trades.append(Trade(0, product, bid_price, -fill_qty))
                remaining -= fill_qty
                
                # Update order book
                order_depth.buy_orders[bid_price] -= fill_qty
                if order_depth.buy_orders[bid_price] <= 0:
                    del order_depth.buy_orders[bid_price]
    
    return trades, current_position, realized_pnl


def current_position_avg_price(position: int) -> float:
    """
    Helper to track average entry price.
    For simplicity in backtesting, we assume trades happen at market prices.
    This is a placeholder for more sophisticated cost tracking.
    """
    return 0.0  # Simplified - actual PnL calculation is done differently


class BacktestEngine:
    """Main backtesting engine that simulates the trading environment."""
    
    def __init__(self, prices_df: pd.DataFrame, position_limit: int = POSITION_LIMIT):
        self.prices_df = prices_df
        self.position_limit = position_limit
        
        # State tracking
        self.positions: Dict[str, int] = {}
        self.position_history: Dict[str, List[Tuple[int, int]]] = {}  # timestamp -> position
        self.trades: Dict[str, List[Trade]] = {}
        self.pnl: Dict[str, float] = {}
        self.cash: Dict[str, float] = {}  # Track cash separately for each product
        self.inventory: Dict[str, List[Tuple[int, float]]] = {}  # (quantity, price) for FIFO PnL
        
        # Initialize for all products
        products = prices_df['product'].unique()
        for product in products:
            self.positions[product] = 0
            self.position_history[product] = []
            self.trades[product] = []
            self.pnl[product] = 0.0
            self.cash[product] = 0.0
            self.inventory[product] = []
        
        # Trader data for state persistence
        self.trader_data: Dict[str, str] = {}
    
    def calculate_inventory_value(self, product: str, mid_price: float) -> float:
        """Calculate unrealized PnL based on current position and mid price."""
        position = self.positions[product]
        return position * mid_price
    
    def update_position(self, product: str, quantity: int, price: float):
        """Update position and recalculate PnL using FIFO accounting."""
        current_pos = self.positions[product]
        
        if quantity > 0:
            # Buying
            self.cash[product] -= quantity * price
            
            if current_pos < 0:
                # Closing short position
                close_qty = min(quantity, abs(current_pos))
                remaining_buy = quantity - close_qty
                
                # Realize PnL on closed shorts
                shorts_to_close = close_qty
                while shorts_to_close > 0 and self.inventory[product]:
                    inv_qty, inv_price = self.inventory[product][0]
                    if inv_qty < 0:  # Short position in inventory
                        close_amount = min(shorts_to_close, abs(inv_qty))
                        self.pnl[product] += close_amount * (inv_price - price)
                        
                        if abs(inv_qty) <= close_amount:
                            self.inventory[product].pop(0)
                        else:
                            self.inventory[product][0] = (inv_qty + close_amount, inv_price)
                        shorts_to_close -= close_amount
                    else:
                        break
                
                # Add remaining as long position
                if remaining_buy > 0:
                    self.inventory[product].append((remaining_buy, price))
            else:
                # Adding to long position
                self.inventory[product].append((quantity, price))
        else:
            # Selling
            sell_qty = abs(quantity)
            self.cash[product] += sell_qty * price
            
            if current_pos > 0:
                # Closing long position
                close_qty = min(sell_qty, current_pos)
                remaining_sell = sell_qty - close_qty
                
                # Realize PnL on closed longs
                longs_to_close = close_qty
                while longs_to_close > 0 and self.inventory[product]:
                    inv_qty, inv_price = self.inventory[product][0]
                    if inv_qty > 0:  # Long position in inventory
                        close_amount = min(longs_to_close, inv_qty)
                        self.pnl[product] += close_amount * (price - inv_price)
                        
                        if inv_qty <= close_amount:
                            self.inventory[product].pop(0)
                        else:
                            self.inventory[product][0] = (inv_qty - close_amount, inv_price)
                        longs_to_close -= close_amount
                    else:
                        break
                
                # Add remaining as short position
                if remaining_sell > 0:
                    self.inventory[product].append((-remaining_sell, price))
            else:
                # Adding to short position
                self.inventory[product].append((quantity, price))  # quantity is negative
        
        self.positions[product] += quantity
    
    def run_backtest(self, strategies: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run the backtest with given strategies.
        
        Args:
            strategies: Dict mapping product name to strategy object with a `run` method
        
        Returns:
            Dict with performance metrics
        """
        # Group by timestamp
        timestamps = self.prices_df['timestamp'].unique()
        timestamps = sorted(timestamps)
        
        for timestamp in timestamps:
            # Get all products at this timestamp
            timestamp_data = self.prices_df[self.prices_df['timestamp'] == timestamp]
            
            # Build order depths and trading state
            order_depths = {}
            mid_prices = {}
            
            for _, row in timestamp_data.iterrows():
                product = row['product']
                od = create_order_depth_from_row(row)
                order_depths[product] = od
                mid_prices[product] = row['mid_price']
            
            # Create trading state
            state = SimpleTradingState(
                timestamp=timestamp,
                order_depths=order_depths,
                position=self.positions.copy(),
                traderData=self.trader_data.get('_global', '')
            )
            
            # Run strategies
            for product, strategy in strategies.items():
                if product not in order_depths:
                    continue
                
                try:
                    # Call strategy - IMC format returns (result, conversions, traderData)
                    result_output = strategy.run(state)
                    
                    # Handle different return formats
                    if isinstance(result_output, tuple):
                        if len(result_output) == 3:
                            result_dict, conversions, new_trader_data = result_output
                            orders = result_dict.get(product, [])
                            # Store traderData for next iteration
                            if new_trader_data:
                                self.trader_data['_global'] = new_trader_data
                        elif len(result_output) == 2:
                            result_dict, conversions = result_output
                            orders = result_dict.get(product, [])
                        else:
                            orders = result_output[0] if isinstance(result_output[0], list) else []
                    else:
                        # Simple format: just list of orders
                        orders = result_output if isinstance(result_output, list) else []
                    
                    # Execute orders
                    for order in orders:
                        if order.symbol != product:
                            continue  # Skip orders for wrong product
                        
                        # Check if order would execute
                        od = order_depths[product]
                        best_bid = od.get_best_bid()
                        best_ask = od.get_best_ask()
                        
                        executed = False
                        exec_price = None
                        
                        if order.quantity > 0 and best_ask is not None and order.price >= best_ask:
                            # Buy executes at ask
                            exec_price = best_ask
                            executed = True
                        elif order.quantity < 0 and best_bid is not None and order.price <= best_bid:
                            # Sell executes at bid
                            exec_price = best_bid
                            executed = True
                        
                        if executed and exec_price is not None:
                            # Check position limit
                            new_pos = self.positions[product] + order.quantity
                            if abs(new_pos) > self.position_limit:
                                continue  # Skip - would exceed limit
                            
                            # Execute the trade
                            self.update_position(product, order.quantity, exec_price)
                            self.trades[product].append(Trade(
                                timestamp=timestamp,
                                product=product,
                                price=exec_price,
                                quantity=order.quantity
                            ))
                            
                            # Update order book (reduce available liquidity)
                            if order.quantity > 0:
                                # Buy order - reduce sell volume (which is negative)
                                od.sell_orders[best_ask] = od.sell_orders.get(best_ask, 0) + order.quantity
                                if od.sell_orders[best_ask] >= 0:  # Sell orders are negative
                                    del od.sell_orders[best_ask]
                            else:
                                od.buy_orders[best_bid] = od.buy_orders.get(best_bid, 0) - abs(order.quantity)
                                if od.buy_orders[best_bid] <= 0:
                                    del od.buy_orders[best_bid]
                
                except Exception as e:
                    print(f"Error running strategy for {product} at timestamp {timestamp}: {e}")
                    continue
            
            # Record positions
            for product in self.positions:
                self.position_history[product].append((timestamp, self.positions[product]))
        
        # Calculate final results
        results = {
            'pnl': {},
            'total_pnl': 0.0,
            'positions': self.positions.copy(),
            'position_history': self.position_history,
            'trades': self.trades,
            'trades_count': {},
            'final_inventory': self.inventory
        }
        
        # Calculate total PnL (realized + unrealized)
        for product in self.positions:
            realized_pnl = self.pnl[product]
            
            # Unrealized PnL from remaining inventory
            unrealized_pnl = 0.0
            for qty, price in self.inventory[product]:
                if qty != 0:
                    # Use last known mid price for unrealized PnL
                    last_mid = mid_prices.get(product, price)
                    if qty > 0:
                        unrealized_pnl += qty * (last_mid - price)
                    else:
                        unrealized_pnl += abs(qty) * (price - last_mid)
            
            total_product_pnl = realized_pnl + unrealized_pnl
            results['pnl'][product] = {
                'realized': realized_pnl,
                'unrealized': unrealized_pnl,
                'total': total_product_pnl,
                'cash': self.cash[product],
                'position': self.positions[product]
            }
            results['total_pnl'] += total_product_pnl
            results['trades_count'][product] = len(self.trades[product])
        
        return results


class Order:
    """Simple Order class mimicking IMC Order."""
    def __init__(self, symbol: str, price: int, quantity: int):
        self.symbol = symbol
        self.price = price
        self.quantity = quantity


def run_backtest(
    strategies: Dict[str, Any],
    prices_df: pd.DataFrame,
    position_limit: int = POSITION_LIMIT
) -> Dict[str, Any]:
    """
    Convenience function to run a backtest.
    
    Args:
        strategies: Dict mapping product name to strategy object
        prices_df: DataFrame with price data
        position_limit: Maximum position allowed per product
    
    Returns:
        Dict with performance metrics
    """
    engine = BacktestEngine(prices_df, position_limit)
    return engine.run_backtest(strategies)


def load_strategy(strategy_path: str):
    """Load a strategy from a Python file or module."""
    import importlib.util
    
    # Check if it's a file path
    path = Path(strategy_path)
    if not path.exists() and not path.suffix:
        # Try with .py extension
        path = Path(f"{strategy_path}.py")
    
    if path.exists():
        # Load from file path
        module_name = path.stem
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module
    else:
        # It's a module name
        module = importlib.import_module(strategy_path)
        return module


def print_results(results: Dict[str, Any]):
    """Pretty print backtest results."""
    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)
    
    for product, pnl_data in results['pnl'].items():
        print(f"\n{product}:")
        print(f"  Realized PnL:   {pnl_data['realized']:>10.2f}")
        print(f"  Unrealized PnL: {pnl_data['unrealized']:>10.2f}")
        print(f"  Total PnL:      {pnl_data['total']:>10.2f}")
        print(f"  Final Position: {pnl_data['position']:>10}")
        print(f"  Cash:           {pnl_data['cash']:>10.2f}")
        print(f"  Trades:         {results['trades_count'][product]:>10}")
    
    print(f"\n{'TOTAL PnL':<20} {results['total_pnl']:>10.2f}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='IMC Prosperity 4 Backtester')
    parser.add_argument('--prices', type=str, default='prices_round_0_day_-1.csv',
                        help='Path to price data CSV file')
    parser.add_argument('--strategy-emeralds', type=str,
                        help='Strategy module for EMERALDS (module name or file path)')
    parser.add_argument('--strategy-tomatoes', type=str,
                        help='Strategy module for TOMATOES (module name or file path)')
    parser.add_argument('--strategy', type=str,
                        help='Single strategy for all products')
    parser.add_argument('--position-limit', type=int, default=POSITION_LIMIT,
                        help='Position limit per product')
    parser.add_argument('--output', type=str,
                        help='Output file for results (JSON)')
    
    args = parser.parse_args()
    
    # Load price data
    prices_path = Path(args.prices)
    if not prices_path.exists():
        prices_path = Path(__file__).parent / args.prices
    if not prices_path.exists():
        print(f"Error: Price file not found: {args.prices}")
        return 1
    
    print(f"Loading price data from {prices_path}...")
    prices_df = load_price_data(prices_path)
    print(f"Loaded {len(prices_df)} rows")
    
    # Load strategies
    strategies = {}
    
    if args.strategy:
        # Use single strategy for all products
        print(f"Loading strategy from {args.strategy}...")
        strategy_module = load_strategy(args.strategy)
        
        # Try to find the strategy class/function
        if hasattr(strategy_module, 'Trader'):
            for product in ['EMERALDS', 'TOMATOES']:
                strategies[product] = strategy_module.Trader()
        elif hasattr(strategy_module, 'run'):
            for product in ['EMERALDS', 'TOMATOES']:
                strategies[product] = strategy_module
    else:
        # Load product-specific strategies
        if args.strategy_emeralds:
            print(f"Loading EMERALDS strategy from {args.strategy_emeralds}...")
            em_module = load_strategy(args.strategy_emeralds)
            if hasattr(em_module, 'Trader'):
                strategies['EMERALDS'] = em_module.Trader()
            elif hasattr(em_module, 'run'):
                strategies['EMERALDS'] = em_module
        
        if args.strategy_tomatoes:
            print(f"Loading TOMATOES strategy from {args.strategy_tomatoes}...")
            to_module = load_strategy(args.strategy_tomatoes)
            if hasattr(to_module, 'Trader'):
                strategies['TOMATOES'] = to_module.Trader()
            elif hasattr(to_module, 'run'):
                strategies['TOMATOES'] = to_module
    
    if not strategies:
        print("Warning: No strategies loaded. Running with default (no-op) strategies.")
        print("Use --strategy or --strategy-emeralds/--strategy-tomatoes to specify strategies.")
    
    # Run backtest
    print("\nRunning backtest...")
    results = run_backtest(strategies, prices_df, args.position_limit)
    
    # Print results
    print_results(results)
    
    # Save to file if requested
    if args.output:
        import json
        # Convert to JSON-serializable format
        json_results = {
            'pnl': results['pnl'],
            'total_pnl': results['total_pnl'],
            'positions': results['positions'],
            'trades_count': results['trades_count']
        }
        with open(args.output, 'w') as f:
            json.dump(json_results, f, indent=2)
        print(f"\nResults saved to {args.output}")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
