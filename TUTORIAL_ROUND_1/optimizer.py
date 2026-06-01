#!/usr/bin/env python3
"""
IMC Prosperity 4 - Parameter Optimization Framework

This module provides grid search functionality to optimize trading strategy parameters.
It integrates with the existing backtester to test different parameter combinations
and identify the best configurations.

Usage:
    python optimizer.py --product EMERALDS --param spread_adjustment --range 1,10 --steps 10
    python optimizer.py --product TOMATOES --param ema_alpha --range 0.01,0.5 --steps 20
    python optimizer.py --product TOMATOES --grid-search --output results.json
"""

import argparse
import json
import sys
import itertools
import pandas as pd
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Any, Optional, Callable
from datetime import datetime
import copy

# Import the backtester components
from backtester import (
    BacktestEngine, load_price_data, run_backtest, 
    POSITION_LIMIT, print_results
)


# ============================================================================
# Parameter Configuration
# ============================================================================

@dataclass
class ParamRange:
    """Defines a range of values for a parameter."""
    name: str
    min_val: float
    max_val: float
    steps: int
    
    def get_values(self) -> List[float]:
        """Generate evenly spaced values within the range."""
        if self.steps == 1:
            return [self.min_val]
        step_size = (self.max_val - self.min_val) / (self.steps - 1)
        values = [self.min_val + i * step_size for i in range(self.steps)]
        return [round(v, 6) for v in values]


# Parameter definitions for each product
EMERALDS_PARAMS = {
    'spread_adjustment': ParamRange('spread_adjustment', 1, 10, 10),
    'order_size': ParamRange('order_size', 1, 10, 10),
    'position_unwind_threshold': ParamRange('position_unwind_threshold', 10, 20, 11),
    'unwind_price_tolerance': ParamRange('unwind_price_tolerance', 1, 10, 10),
    'aggressive_threshold': ParamRange('aggressive_threshold', 0, 5, 6),
}

TOMATOES_PARAMS = {
    'ema_alpha': ParamRange('ema_alpha', 0.01, 0.5, 20),
    'threshold': ParamRange('threshold', 0.5, 5.0, 20),
    'entry_threshold': ParamRange('entry_threshold', 0.5, 5.0, 20),
    'exit_threshold': ParamRange('exit_threshold', 0.1, 3.0, 20),
}

ALL_PARAMS = {
    'EMERALDS': EMERALDS_PARAMS,
    'TOMATOES': TOMATOES_PARAMS,
}


# ============================================================================
# Strategy Factory with Configurable Parameters
# ============================================================================

class ConfigurableEmeraldsStrategy:
    """
    EMERALDS strategy with configurable parameters.
    
    This wraps the logic from strategy_emeralds.py but allows
    parameter injection for optimization.
    """
    
    FAIR_VALUE = 10000
    
    def __init__(self, 
                 spread_adjustment: int = 5,
                 order_size: int = 5,
                 position_unwind_threshold: int = 15,
                 unwind_price_tolerance: int = 5,
                 aggressive_threshold: int = 0,  # Buy/sell at fair when threshold is 0
                 position_limit: int = 20):
        self.spread_adjustment = spread_adjustment
        self.order_size = order_size
        self.position_unwind_threshold = position_unwind_threshold
        self.unwind_price_tolerance = unwind_price_tolerance
        self.aggressive_threshold = aggressive_threshold
        self.position_limit = position_limit
        
    def run(self, state, product: str = "EMERALDS"):
        """Generate orders for EMERALDS based on current market state."""
        from datamodel import Order
        orders = []
        
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        current_position = state.position.get(product, 0)
        
        # Get best prices
        best_bid = max(order_depth.buy_orders.keys()) if order_depth.buy_orders else None
        best_ask = min(order_depth.sell_orders.keys()) if order_depth.sell_orders else None
        
        buy_capacity = self.position_limit - current_position
        sell_capacity = self.position_limit + current_position
        
        # Phase 1: AGGRESSIVE orders - take liquidity when profitable
        # Buy if ask is at or below fair value (immediate profit)
        if best_ask is not None and best_ask <= self.FAIR_VALUE - self.aggressive_threshold and buy_capacity > 0:
            volume = min(abs(order_depth.sell_orders.get(best_ask, 0)), buy_capacity)
            if volume > 0:
                orders.append(Order(product, best_ask, volume))
                buy_capacity -= volume
                
        # Sell if bid is at or above fair value (immediate profit)
        if best_bid is not None and best_bid >= self.FAIR_VALUE + self.aggressive_threshold and sell_capacity > 0:
            volume = min(order_depth.buy_orders.get(best_bid, 0), sell_capacity)
            if volume > 0:
                orders.append(Order(product, best_bid, -volume))
                sell_capacity -= volume
        
        # Phase 2: Position unwinding - reduce risk near limits
        if current_position >= self.position_unwind_threshold and sell_capacity > 0:
            min_acceptable = self.FAIR_VALUE - self.unwind_price_tolerance
            if best_bid is not None and best_bid >= min_acceptable:
                volume = min(order_depth.buy_orders.get(best_bid, 0), sell_capacity, 5)
                if volume > 0:
                    orders.append(Order(product, best_bid, -volume))
                    sell_capacity -= volume
                    
        if current_position <= -self.position_unwind_threshold and buy_capacity > 0:
            max_acceptable = self.FAIR_VALUE + self.unwind_price_tolerance
            if best_ask is not None and best_ask <= max_acceptable:
                volume = min(abs(order_depth.sell_orders.get(best_ask, 0)), buy_capacity, 5)
                if volume > 0:
                    orders.append(Order(product, best_ask, volume))
                    buy_capacity -= volume
        
        # Phase 3: PASSIVE orders - market making inside the spread
        spread_adj = self.spread_adjustment
        if abs(current_position) > 10:
            spread_adj = max(1, spread_adj - 2)
        
        order_sz = self.order_size
        if abs(current_position) >= 18:
            order_sz = max(1, order_sz // 4)
        elif abs(current_position) >= 15:
            order_sz = max(1, order_sz // 2)
        elif abs(current_position) >= 10:
            order_sz = max(2, order_sz * 3 // 4)
        
        # Only place passive orders if they don't cross the market
        if buy_capacity > 0:
            buy_price = self.FAIR_VALUE - spread_adj
            # Only place if our bid is below best ask (don't cross)
            if best_ask is None or buy_price < best_ask:
                volume = min(order_sz, buy_capacity)
                if volume > 0:
                    orders.append(Order(product, int(buy_price), volume))
        
        if sell_capacity > 0:
            sell_price = self.FAIR_VALUE + spread_adj
            # Only place if our ask is above best bid (don't cross)
            if best_bid is None or sell_price > best_bid:
                volume = min(order_sz, sell_capacity)
                if volume > 0:
                    orders.append(Order(product, int(sell_price), -volume))
        
        return orders


class ConfigurableTomatoesStrategy:
    """
    TOMATOES strategy with configurable parameters.
    
    This wraps the logic from strategy_tomatoes.py but allows
    parameter injection for optimization.
    """
    
    def __init__(self,
                 ema_alpha: float = 0.2,
                 threshold: float = 2.0,
                 entry_threshold: float = None,
                 exit_threshold: float = None,
                 position_limit: int = 20):
        self.ema_alpha = ema_alpha
        self.threshold = threshold
        # entry/exit thresholds override threshold if provided
        self.entry_threshold = entry_threshold if entry_threshold is not None else threshold
        self.exit_threshold = exit_threshold if exit_threshold is not None else threshold * 0.5
        self.position_limit = position_limit
        self._ema_cache = {}  # For backtesting multiple configs
        
    def run(self, state, product: str = "TOMATOES"):
        """Execute mean reversion strategy for TOMATOES."""
        from datamodel import Order
        import json
        
        orders = []
        order_depth = state.order_depths.get(product)
        if order_depth is None:
            return orders
        
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return orders
        
        position = state.position.get(product, 0)
        
        # Calculate mid price
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid_price = (best_bid + best_ask) / 2
        
        # Load or initialize EMA
        data = {}
        if state.traderData:
            try:
                data = json.loads(state.traderData)
            except:
                pass
        
        ema = data.get('ema')
        if ema is None:
            ema = mid_price
        else:
            ema = self.ema_alpha * mid_price + (1 - self.ema_alpha) * ema
        
        data['ema'] = ema
        state.traderData = json.dumps(data)
        
        # Calculate deviations
        buy_deviation = ema - best_ask   # Positive when ask is below EMA
        sell_deviation = best_bid - ema  # Positive when bid is above EMA
        
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = abs(order_depth.sell_orders[best_ask])
        
        # Buy signal: price below EMA by threshold
        if buy_deviation >= self.entry_threshold and position < self.position_limit:
            capacity = self.position_limit - position
            base_qty = min(10, capacity) if position < 0 else min(5, capacity)
            qty = min(base_qty, best_ask_volume)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
        
        # Sell signal: price above EMA by threshold
        if sell_deviation >= self.entry_threshold and position > -self.position_limit:
            capacity = self.position_limit + position
            base_qty = min(10, capacity) if position > 0 else min(5, capacity)
            qty = min(base_qty, best_bid_volume)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
        
        return orders


# ============================================================================
# Trader Wrappers for Backtester Integration
# ============================================================================

class ConfigurableEmeraldsTrader:
    """Trader wrapper for ConfigurableEmeraldsStrategy that matches backtester interface."""
    
    def __init__(self, **kwargs):
        self.strategy = ConfigurableEmeraldsStrategy(**kwargs)
    
    def run(self, state):
        """Run strategy and return backtester-compatible output."""
        orders = self.strategy.run(state, "EMERALDS")
        result = {"EMERALDS": orders} if orders else {}
        return result, 0, ""


class ConfigurableTomatoesTrader:
    """Trader wrapper for ConfigurableTomatoesStrategy that matches backtester interface."""
    
    def __init__(self, **kwargs):
        self.strategy = ConfigurableTomatoesStrategy(**kwargs)
    
    def run(self, state):
        """Run strategy and return backtester-compatible output."""
        orders = self.strategy.run(state, "TOMATOES")
        result = {"TOMATOES": orders} if orders else {}
        return result, 0, state.traderData


# ============================================================================
# Grid Search Optimizer
# ============================================================================

@dataclass
class OptimizationResult:
    """Stores results from a single parameter combination test."""
    params: Dict[str, Any]
    pnl: float
    realized_pnl: float
    unrealized_pnl: float
    trades_count: int
    final_position: int
    product: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict:
        return {
            'params': self.params,
            'pnl': self.pnl,
            'realized_pnl': self.realized_pnl,
            'unrealized_pnl': self.unrealized_pnl,
            'trades_count': self.trades_count,
            'final_position': self.final_position,
            'product': self.product,
            'timestamp': self.timestamp,
        }


class GridSearchOptimizer:
    """
    Grid search optimizer for trading strategy parameters.
    
    Tests all combinations of specified parameters and ranks them by PnL.
    """
    
    def __init__(self, 
                 prices_df: pd.DataFrame,
                 product: str,
                 param_ranges: Dict[str, ParamRange],
                 position_limit: int = POSITION_LIMIT):
        """
        Initialize the optimizer.
        
        Args:
            prices_df: DataFrame with price data
            product: Product to optimize ('EMERALDS' or 'TOMATOES')
            param_ranges: Dictionary of parameter ranges to test
            position_limit: Maximum position allowed
        """
        self.prices_df = prices_df
        self.product = product
        self.param_ranges = param_ranges
        self.position_limit = position_limit
        self.results: List[OptimizationResult] = []
        
    def generate_param_combinations(self) -> List[Dict[str, Any]]:
        """Generate all combinations of parameters."""
        param_names = list(self.param_ranges.keys())
        param_values = [self.param_ranges[name].get_values() for name in param_names]
        
        combinations = []
        for values in itertools.product(*param_values):
            combo = dict(zip(param_names, values))
            combinations.append(combo)
        
        return combinations
    
    def create_strategy(self, params: Dict[str, Any]):
        """Create a strategy instance with given parameters."""
        if self.product == 'EMERALDS':
            return ConfigurableEmeraldsTrader(
                spread_adjustment=int(params.get('spread_adjustment', 5)),
                order_size=int(params.get('order_size', 5)),
                position_unwind_threshold=int(params.get('position_unwind_threshold', 15)),
                unwind_price_tolerance=int(params.get('unwind_price_tolerance', 5)),
                aggressive_threshold=int(params.get('aggressive_threshold', 0)),
                position_limit=self.position_limit
            )
        elif self.product == 'TOMATOES':
            return ConfigurableTomatoesTrader(
                ema_alpha=params.get('ema_alpha', 0.2),
                threshold=params.get('threshold', 2.0),
                entry_threshold=params.get('entry_threshold'),
                exit_threshold=params.get('exit_threshold'),
                position_limit=self.position_limit
            )
        else:
            raise ValueError(f"Unknown product: {self.product}")
    
    def evaluate(self, params: Dict[str, Any]) -> OptimizationResult:
        """Evaluate a single parameter combination."""
        strategy = self.create_strategy(params)
        strategies = {self.product: strategy}
        
        # Run backtest
        results = run_backtest(strategies, self.prices_df, self.position_limit)
        
        # Extract results for this product
        pnl_data = results['pnl'].get(self.product, {})
        
        return OptimizationResult(
            params=params,
            pnl=pnl_data.get('total', 0.0),
            realized_pnl=pnl_data.get('realized', 0.0),
            unrealized_pnl=pnl_data.get('unrealized', 0.0),
            trades_count=results['trades_count'].get(self.product, 0),
            final_position=pnl_data.get('position', 0),
            product=self.product
        )
    
    def run(self, verbose: bool = True, top_n: int = 10) -> List[OptimizationResult]:
        """
        Run the grid search optimization.
        
        Args:
            verbose: Print progress and results
            top_n: Number of top results to display
            
        Returns:
            List of all results sorted by PnL (descending)
        """
        combinations = self.generate_param_combinations()
        total = len(combinations)
        
        if verbose:
            print(f"\n{'='*60}")
            print(f"GRID SEARCH OPTIMIZATION")
            print(f"{'='*60}")
            print(f"Product: {self.product}")
            print(f"Parameter ranges:")
            for name, prange in self.param_ranges.items():
                values = prange.get_values()
                print(f"  {name}: {values[:5]}{'...' if len(values) > 5 else ''} ({len(values)} values)")
            print(f"\nTotal combinations to test: {total}")
            print(f"{'='*60}\n")
        
        self.results = []
        for i, params in enumerate(combinations):
            if verbose and (i + 1) % max(1, total // 20) == 0:
                print(f"  Progress: {i+1}/{total} ({(i+1)/total*100:.1f}%)")
            
            try:
                result = self.evaluate(params)
                self.results.append(result)
            except Exception as e:
                if verbose:
                    print(f"  Error with params {params}: {e}")
        
        # Sort by PnL descending
        self.results.sort(key=lambda x: x.pnl, reverse=True)
        
        if verbose:
            self.print_results(top_n)
        
        return self.results
    
    def print_results(self, top_n: int = 10):
        """Print optimization results."""
        print(f"\n{'='*60}")
        print(f"OPTIMIZATION RESULTS - {self.product}")
        print(f"{'='*60}")
        print(f"Tested {len(self.results)} parameter combinations\n")
        
        print(f"TOP {top_n} PERFORMERS:")
        print("-" * 60)
        
        for i, result in enumerate(self.results[:top_n], 1):
            print(f"\n#{i} - PnL: {result.pnl:>10.2f}")
            print(f"    Params: {result.params}")
            print(f"    Realized: {result.realized_pnl:>8.2f}, "
                  f"Unrealized: {result.unrealized_pnl:>8.2f}, "
                  f"Trades: {result.trades_count}")
        
        if self.results:
            best = self.results[0]
            print(f"\n{'='*60}")
            print(f"BEST PARAMETERS FOR {self.product}:")
            print(f"{'='*60}")
            for key, val in best.params.items():
                print(f"  {key}: {val}")
            print(f"\n  Expected PnL: {best.pnl:.2f}")
            print(f"{'='*60}")
    
    def get_best_params(self) -> Optional[Dict[str, Any]]:
        """Get the best parameter combination."""
        if not self.results:
            return None
        return self.results[0].params
    
    def save_results(self, filepath: str):
        """Save all results to a JSON file."""
        data = {
            'product': self.product,
            'param_ranges': {k: v.__dict__ for k, v in self.param_ranges.items()},
            'results': [r.to_dict() for r in self.results],
            'best_params': self.get_best_params(),
            'best_pnl': self.results[0].pnl if self.results else 0,
        }
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
        print(f"\nResults saved to {filepath}")


# ============================================================================
# Command Line Interface
# ============================================================================

def parse_range(range_str: str) -> Tuple[float, float]:
    """Parse a range string like '1,10' into (min, max)."""
    try:
        parts = range_str.split(',')
        if len(parts) != 2:
            raise ValueError("Range must be in format 'min,max'")
        return float(parts[0]), float(parts[1])
    except Exception as e:
        raise argparse.ArgumentTypeError(f"Invalid range format: {range_str}. Use 'min,max'")


def main():
    parser = argparse.ArgumentParser(
        description='IMC Prosperity 4 - Strategy Parameter Optimizer',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Optimize EMERALDS spread_adjustment from 1 to 10
  python optimizer.py --product EMERALDS --param spread_adjustment --range 1,10
  
  # Optimize TOMATOES ema_alpha with 20 steps
  python optimizer.py --product TOMATOES --param ema_alpha --range 0.01,0.5 --steps 20
  
  # Grid search multiple EMERALDS parameters
  python optimizer.py --product EMERALDS --grid-search --params spread_adjustment,order_size
  
  # Full grid search with all parameters
  python optimizer.py --product TOMATOES --full-grid --output results.json
        """
    )
    
    # Product selection
    parser.add_argument('--product', type=str, required=True,
                        choices=['EMERALDS', 'TOMATOES'],
                        help='Product to optimize')
    
    # Price data
    parser.add_argument('--prices', type=str, 
                        default='prices_round_0_day_-1.csv',
                        help='Path to price data CSV')
    parser.add_argument('--prices-day2', type=str,
                        default='prices_round_0_day_-2.csv',
                        help='Second day of price data for combined testing')
    parser.add_argument('--combine-days', action='store_true',
                        help='Combine both days of data for testing')
    
    # Single parameter optimization
    parser.add_argument('--param', type=str,
                        help='Single parameter to optimize')
    parser.add_argument('--range', type=parse_range,
                        help='Range for parameter in format min,max')
    parser.add_argument('--steps', type=int, default=10,
                        help='Number of steps for parameter range')
    
    # Multi-parameter grid search
    parser.add_argument('--grid-search', action='store_true',
                        help='Enable grid search mode')
    parser.add_argument('--params', type=str,
                        help='Comma-separated list of parameters to optimize')
    parser.add_argument('--full-grid', action='store_true',
                        help='Test all parameter combinations (may be slow)')
    
    # Output options
    parser.add_argument('--output', type=str,
                        help='Save results to JSON file')
    parser.add_argument('--top-n', type=int, default=10,
                        help='Number of top results to display')
    parser.add_argument('--quiet', action='store_true',
                        help='Suppress progress output')
    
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
    
    # Optionally combine with second day
    if args.combine_days and args.prices_day2:
        day2_path = Path(args.prices_day2)
        if not day2_path.exists():
            day2_path = Path(__file__).parent / args.prices_day2
        if day2_path.exists():
            print(f"Loading additional data from {day2_path}...")
            prices_df2 = load_price_data(day2_path)
            # Offset timestamps for day 2 to avoid collision
            max_ts = prices_df['timestamp'].max()
            prices_df2['timestamp'] = prices_df2['timestamp'] + max_ts + 100
            prices_df = pd.concat([prices_df, prices_df2], ignore_index=True)
    
    print(f"Loaded {len(prices_df)} rows for optimization\n")
    
    # Build parameter ranges
    param_ranges = {}
    available_params = ALL_PARAMS[args.product]
    
    if args.full_grid:
        # Use all parameters with limited steps
        for name, prange in available_params.items():
            # Reduce steps for full grid to avoid explosion
            reduced_steps = min(prange.steps, 5)
            param_ranges[name] = ParamRange(
                name, prange.min_val, prange.max_val, reduced_steps
            )
    elif args.grid_search or args.params:
        # Multi-parameter grid search
        if args.params:
            param_names = args.params.split(',')
        else:
            param_names = list(available_params.keys())[:2]  # Default to first 2
        
        for name in param_names:
            name = name.strip()
            if name in available_params:
                param_ranges[name] = available_params[name]
            else:
                print(f"Warning: Unknown parameter '{name}' for {args.product}")
    elif args.param and args.range:
        # Single parameter optimization
        min_val, max_val = args.range
        param_ranges[args.param] = ParamRange(
            args.param, min_val, max_val, args.steps
        )
    else:
        # Default: test all parameters individually
        print("No specific parameters specified. Testing all parameters individually.\n")
        all_results = []
        for param_name, prange in available_params.items():
            single_range = {param_name: prange}
            optimizer = GridSearchOptimizer(
                prices_df=prices_df,
                product=args.product,
                param_ranges=single_range,
                position_limit=POSITION_LIMIT
            )
            results = optimizer.run(verbose=not args.quiet, top_n=3)
            all_results.extend(results)
            print()
        
        # Sort all results
        all_results.sort(key=lambda x: x.pnl, reverse=True)
        
        print(f"\n{'='*60}")
        print(f"OVERALL BEST PARAMETERS ACROSS ALL TESTS")
        print(f"{'='*60}")
        for i, r in enumerate(all_results[:5], 1):
            print(f"#{i}: PnL={r.pnl:.2f}, {r.params}")
        
        return 0
    
    if not param_ranges:
        print("Error: No valid parameters to optimize")
        return 1
    
    # Warn about large search spaces
    total_combinations = 1
    for pr in param_ranges.values():
        total_combinations *= len(pr.get_values())
    
    if total_combinations > 1000:
        print(f"Warning: Large search space ({total_combinations} combinations)")
        print("Consider reducing steps or parameters")
        response = input("Continue? (y/n): ")
        if response.lower() != 'y':
            return 0
    
    # Run optimization
    optimizer = GridSearchOptimizer(
        prices_df=prices_df,
        product=args.product,
        param_ranges=param_ranges,
        position_limit=POSITION_LIMIT
    )
    
    results = optimizer.run(verbose=not args.quiet, top_n=args.top_n)
    
    # Save results if requested
    if args.output:
        optimizer.save_results(args.output)
    
    return 0


# ============================================================================
# Utility Functions for Programmatic Use
# ============================================================================

def optimize_single_param(product: str, 
                          param_name: str,
                          min_val: float,
                          max_val: float,
                          steps: int = 10,
                          prices_df: pd.DataFrame = None,
                          prices_path: str = 'prices_round_0_day_-1.csv') -> Dict:
    """
    Optimize a single parameter programmatically.
    
    Args:
        product: 'EMERALDS' or 'TOMATOES'
        param_name: Name of parameter to optimize
        min_val: Minimum value
        max_val: Maximum value
        steps: Number of steps
        prices_df: DataFrame with price data (optional)
        prices_path: Path to price data if prices_df not provided
        
    Returns:
        Dictionary with best parameters and PnL
    """
    if prices_df is None:
        prices_df = load_price_data(prices_path)
    
    param_ranges = {
        param_name: ParamRange(param_name, min_val, max_val, steps)
    }
    
    optimizer = GridSearchOptimizer(
        prices_df=prices_df,
        product=product,
        param_ranges=param_ranges
    )
    
    results = optimizer.run(verbose=False)
    
    if results:
        best = results[0]
        return {
            'best_params': best.params,
            'best_pnl': best.pnl,
            'all_results': [r.to_dict() for r in results]
        }
    return {}


def quick_optimize(product: str, 
                   prices_df: pd.DataFrame = None,
                   prices_path: str = 'prices_round_0_day_-1.csv') -> Dict:
    """
    Quick optimization with sensible defaults.
    
    Tests key parameters with a few steps each.
    """
    if prices_df is None:
        prices_df = load_price_path(prices_path)
    
    if product == 'EMERALDS':
        param_ranges = {
            'spread_adjustment': ParamRange('spread_adjustment', 1, 10, 5),
            'order_size': ParamRange('order_size', 3, 8, 3),
        }
    else:
        param_ranges = {
            'ema_alpha': ParamRange('ema_alpha', 0.05, 0.3, 5),
            'threshold': ParamRange('threshold', 1.0, 4.0, 4),
        }
    
    optimizer = GridSearchOptimizer(
        prices_df=prices_df,
        product=product,
        param_ranges=param_ranges
    )
    
    results = optimizer.run(verbose=True, top_n=5)
    
    return optimizer.get_best_params() or {}


if __name__ == '__main__':
    sys.exit(main())
