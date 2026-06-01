#!/usr/bin/env python3
"""
IMC Prosperity 4 Backtest Runner

Run this script to test trading strategies on historical data.

Usage:
    python run_backtest.py
    python run_backtest.py --strategy arbitrage
    python run_backtest.py --file prices_round_0_day_-2.csv --verbose
"""

import argparse
import sys
from pathlib import Path

# Import the backtester and traders
from backtester import Backtester
from trader_example import (
    Trader, 
    SimpleMarketMaker, 
    BuyAndHold, 
    ArbitrageTrader
)


def get_strategy(name: str):
    """Get a trader instance by strategy name."""
    strategies = {
        'tutorial': Trader,
        'market_maker': SimpleMarketMaker,
        'buy_and_hold': BuyAndHold,
        'arbitrage': ArbitrageTrader,
    }
    
    if name.lower() not in strategies:
        print(f"Unknown strategy: {name}")
        print(f"Available strategies: {', '.join(strategies.keys())}")
        sys.exit(1)
    
    return strategies[name.lower()]()


def main():
    parser = argparse.ArgumentParser(
        description='Run backtest on IMC Prosperity trading strategies'
    )
    parser.add_argument(
        '--file', '-f',
        type=str,
        default='prices_round_0_day_-1.csv',
        help='Price data file to use (default: prices_round_0_day_-1.csv)'
    )
    parser.add_argument(
        '--strategy', '-s',
        type=str,
        default='tutorial',
        help='Trading strategy to use (default: tutorial)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose output (shows each trade)'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        help='Output file for trade history (CSV format)'
    )
    
    args = parser.parse_args()
    
    # Check if file exists
    price_file = Path(args.file)
    if not price_file.is_absolute():
        price_file = Path(__file__).parent / args.file
    
    if not price_file.exists():
        print(f"Error: File not found: {price_file}")
        sys.exit(1)
    
    print(f"=" * 60)
    print(f"IMC Prosperity 4 Backtest")
    print(f"=" * 60)
    print(f"Data file:  {price_file}")
    print(f"Strategy:   {args.strategy}")
    print(f"Verbose:    {args.verbose}")
    print(f"=" * 60)
    print()
    
    # Initialize backtester
    backtester = Backtester(str(price_file), verbose=args.verbose)
    
    # Get strategy
    trader = get_strategy(args.strategy)
    
    # Run backtest
    print("Running backtest...")
    print("-" * 60)
    result = backtester.run_backtest(trader)
    
    # Print results
    print()
    backtester.print_summary(result)
    
    # Save trade history if requested
    if args.output:
        trade_df = backtester.get_trade_history()
        trade_df.to_csv(args.output, index=False)
        print(f"\nTrade history saved to: {args.output}")
    
    return result


def run_all_strategies():
    """Run all strategies on both data files for comparison."""
    strategies = {
        'tutorial': Trader,
        'market_maker': SimpleMarketMaker,
        'buy_and_hold': BuyAndHold,
        'arbitrage': ArbitrageTrader,
    }
    
    files = [
        'prices_round_0_day_-1.csv',
        'prices_round_0_day_-2.csv',
    ]
    
    print("=" * 80)
    print("IMC Prosperity 4 - Strategy Comparison")
    print("=" * 80)
    print()
    
    results = []
    
    for file_name in files:
        price_file = Path(__file__).parent / file_name
        if not price_file.exists():
            print(f"Skipping {file_name} (not found)")
            continue
        
        print(f"\n{'='*80}")
        print(f"Data: {file_name}")
        print(f"{'='*80}\n")
        
        for strategy_name, strategy_class in strategies.items():
            backtester = Backtester(str(price_file), verbose=False)
            trader = strategy_class()
            result = backtester.run_backtest(trader)
            
            results.append({
                'file': file_name,
                'strategy': strategy_name,
                'total_pnl': result.total_pnl,
                'num_trades': result.num_trades,
                'sharpe': result.sharpe_ratio,
            })
            
            print(f"{strategy_name:20} | PnL: {result.total_pnl:>10.2f} | "
                  f"Trades: {result.num_trades:>3} | Sharpe: {result.sharpe_ratio:>6.4f}")
    
    print("\n" + "=" * 80)
    print("Summary")
    print("=" * 80)
    
    # Find best strategy per file
    for file_name in files:
        file_results = [r for r in results if r['file'] == file_name]
        if file_results:
            best = max(file_results, key=lambda x: x['total_pnl'])
            print(f"\n{best['file']}:")
            print(f"  Best: {best['strategy']} with PnL = {best['total_pnl']:.2f}")


if __name__ == "__main__":
    # If run with --compare, run all strategies
    if len(sys.argv) > 1 and sys.argv[1] == '--compare':
        run_all_strategies()
    else:
        main()
