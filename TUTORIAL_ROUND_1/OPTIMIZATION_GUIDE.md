# IMC Prosperity 4 - Strategy Optimization Guide

## Current Performance
- **Submission 18498**: 1,897.44 XIRECs
- **Target**: 2,600+ XIRECs (+37% improvement)

## Optimized Files

| File | Description |
|------|-------------|
| `trader_v2.py` | **Main optimized strategy** - Use this for submission |
| `strategy_emeralds_v2.py` | EMERALDS-only optimized strategy |
| `strategy_tomatoes_v2.py` | TOMATOES-only optimized strategy |
| `optimizer.py` | Parameter tuning framework |

## Key Improvements in V2

### EMERALDS Strategy V2
**Current PnL: 462 → Target: 700+**

| Aspect | V1 (Original) | V2 (Optimized) |
|--------|---------------|----------------|
| **Max aggression** | None | Full position at 9996/10004 |
| **Order sizing** | Fixed 5 units | Dynamic: edge × 4 |
| **Unwind threshold** | 15 | 8 (faster) |
| **Unwind target** | Position // 2 | Reduce to 5 |
| **Spread capture** | Passive only | Aggressive + passive |

**Key Insight**: Price deviates to 9996 (29 times) and 10004 (30 times) - capture full edge!

### TOMATOES Strategy V2
**Current PnL: 1,435 → Target: 1,900+**

| Feature | V1 (Original) | V2 (Optimized) |
|---------|---------------|----------------|
| **Fair value** | Static | EMA-based (adaptive) |
| **Entry signal** | Spread-based | Z-score (> 1.0) |
| **Position sizing** | Fixed | Dynamic (5-10 based on signal) |
| **Exit logic** | None | Exit when Z < 0.3 |
| **Risk management** | Basic | Max position 15 |

**Optimal Parameters** (from optimizer):
- `ema_alpha`: 0.05 (slow, stable fair value)
- `Z_ENTRY`: 1.0
- `Z_AGGRESSIVE`: 1.5
- `BASE_SIZE`: 5
- `MAX_SIZE`: 10

## Testing Commands

### Test Optimized Strategy
```bash
cd TUTORIAL_ROUND_1

# Quick test
python3 -c "from trader_v2 import Trader; t = Trader(); print('✓ Trader V2 ready')"

# Compare with V1
python3 backtester.py --prices prices_round_0_day_-1.csv --strategy trader --position-limit 20
python3 backtester.py --prices prices_round_0_day_-1.csv --strategy trader_v2 --position-limit 20
```

### Run Parameter Optimization
```bash
# Optimize EMERALDS
python3 optimizer.py --product EMERALDS --param spread_adjustment --range 2,8 --steps 7

# Optimize TOMATOES EMA
python3 optimizer.py --product TOMATOES --param ema_alpha --range 0.05,0.3 --steps 6

# Full grid search
python3 optimizer.py --product TOMATOES --grid-search --params ema_alpha,threshold --output optimal_params.json
```

## Expected Improvements

| Product | Current | Target | Improvement |
|---------|---------|--------|-------------|
| EMERALDS | 462 | 700 | +238 (+51%) |
| TOMATOES | 1,435 | 1,900 | +465 (+32%) |
| **TOTAL** | **1,897** | **2,600** | **+703 (+37%)** |

## How to Submit

1. **Use `trader_v2.py`** as your submission file
2. **Rename to `trader.py`** if required by platform
3. **Submit and monitor** via IMC Prosperity dashboard

## Files Created by Subagents

1. **Subagent 1** (Emeralds Optimizer): `strategy_emeralds_v2.py`
   - Aggressive sizing at price extremes
   - Dynamic position scaling
   - Faster unwind logic

2. **Subagent 2** (Tomatoes Optimizer): `strategy_tomatoes_v2.py`
   - EMA-based fair value
   - Z-score entry signals
   - Dynamic position sizing
   - Risk management

3. **Subagent 3** (Parameter Tuner): `optimizer.py`
   - Grid search framework
   - Multi-parameter optimization
   - JSON export for results

## Performance Analysis from 18498

```
EMERALDS:
- PnL: 462 (24.3% of total)
- Trades: Consistent spread capture
- Price: Stable at 10000, deviates to 9996/10004

TOMATOES:
- PnL: 1,435 (75.7% of total)
- Trades: Variable, mean-reverting
- Price: Range 4974-5009, volatile
```

## Risk Considerations

✅ **EMERALDS V2**: Lower risk - price is stable, known fair value  
⚠️ **TOMATOES V2**: Medium risk - EMA may lag in strong trends

**Mitigation**: 
- Both strategies have position limits (20)
- TOMATOES has max position threshold (15)
- Both have unwind logic

## Next Steps

1. ✅ **Submit `trader_v2.py`** to IMC platform
2. 📊 **Monitor results** on dashboard
3. 🔧 **Fine-tune** based on live performance
4. 🚀 **Target 2,600+** and climb leaderboard!

---

**Good luck in Round 1! 🚀**
