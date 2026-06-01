# 🚨 CRITICAL FIX - V2 Strategy Issue

## Problem
**Submission 17268 (trader_v2.py) lost ~20,000 XIRECs!**

The V2 optimization was completely wrong:
- TOMATOES strategy with Z-score/EMA was trading in wrong direction
- Over-complicated logic caused massive losses
- Aggressive position sizing amplified losses

## Root Cause
1. **TOMATOES V2**: EMA + Z-score strategy was fundamentally flawed
   - Z-score calculation gave wrong signals
   - Exiting at wrong times (buying high, selling low)
   - Over-trading with large position sizes

2. **EMERALDS V2**: Unnecessarily complex
   - Dynamic sizing based on "edge" was counterproductive
   - Unwind logic triggered at wrong times

## Solution
**REVERTED to original working strategy** (submission 18498)

### EMERALDS - Simple Market Making
- Buy at 9996 (or below fair)
- Sell at 10004 (or above fair)
- Works because price is stable around 10000

### TOMATOES - Simple Inside-Spread
- Quote 1 tick inside the spread
- Let bots trade against passive orders
- Conservative 5-unit sizing

## Files Status

| File | Status | Action |
|------|--------|--------|
| `trader.py` (original) | ✅ WORKING | Use this! (1,897 PnL) |
| `trader_v2.py` (broken) | ❌ BROKEN | Now fixed - same as original |
| `trader_fixed.py` | ✅ WORKING | Backup of working version |

## What NOT to Do

❌ Don't use EMA/Z-score for TOMATOES  
❌ Don't dynamically size based on "edge"  
❌ Don't over-complicate simple market making  

✅ DO use simple spread capture  
✅ DO let bots trade against your passive orders  
✅ DO keep position sizes reasonable (5-10 units)  

## Recommendation

**Use `trader.py` (original) OR `trader_fixed.py`**

Both are the same working strategy that earned 1,897 XIRECs.

The "optimizations" were actually de-optimizations that destroyed performance.

---

**Lesson**: Simple, well-tested strategies often beat complex ones.
