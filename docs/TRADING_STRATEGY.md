# ICT Trading Strategy Guide

## Overview

This strategy is based on ICT (Inner Circle Trader) concepts. The core idea is simple: **trade with institutional order flow, not against it**.

Smart money (banks, institutions) move price to collect liquidity (stop losses) before reversing. We wait for them to do this, then enter in their direction.

---

## The Core Concept

```
1. They BUILD liquidity (equal highs/lows form)
2. They SWEEP liquidity (stop hunt)
3. They REVERSE (CHoCH occurs)
4. We ENTER (at OB/FVG in discount/premium)
5. We TARGET opposite liquidity
```

---

## Step-by-Step Process

### Step 1: Determine HTF Bias (4H Chart)

Look at the 4-hour chart to understand the overall direction.

**Bullish Bias:**
- Higher highs (HH) and higher lows (HL)
- Recent break of structure to the upside
- We want to BUY

**Bearish Bias:**
- Lower highs (LH) and lower lows (LL)
- Recent break of structure to the downside
- We want to SELL

```
BULLISH:                    BEARISH:
    HH                          LH
   /  \                        /  \
  HL   \                      /    LL
 /      HH                   LH      \
HL                                    LL
```

### Step 2: Mark Key Levels

On HTF, identify:

1. **Previous Day High/Low (PDH/PDL)**
   - Strong liquidity levels
   - Price often targets these

2. **Equal Highs/Lows**
   - Where stop losses cluster
   - Smart money targets these

3. **Unmitigated Order Blocks**
   - Zones where price may react

4. **Unfilled Fair Value Gaps**
   - Imbalances price may fill

### Step 3: Wait for Liquidity Sweep (15M/5M)

**For LONG setups (bullish bias):**
- Wait for price to SWEEP SELL-SIDE liquidity
- This means price takes out equal lows / previous lows
- Stop losses get triggered (liquidity collected)

**For SHORT setups (bearish bias):**
- Wait for price to SWEEP BUY-SIDE liquidity
- This means price takes out equal highs / previous highs

```
LIQUIDITY SWEEP (for longs):

Price makes equal lows:     Smart money sweeps them:

----====----  Equal lows    ----====----
                                   \
                                    V  <-- Sweep!
                                   /
                              Reversal
```

### Step 4: Wait for CHoCH (Change of Character)

After liquidity sweep, wait for structure to break in your direction.

**CHoCH for LONGS:**
- After sweeping lows, price breaks a recent high
- Shows buyers stepping in

**CHoCH for SHORTS:**
- After sweeping highs, price breaks a recent low
- Shows sellers stepping in

```
CHoCH Example (Bullish):

        CHoCH (break above)
           |
     ------+------
    /      |
   /       |
  V Sweep  |
   \       |
    \------+

1. Price sweeps low
2. Price breaks above previous high = CHoCH
3. Trend potentially reversing to bullish
```

### Step 5: Identify Entry Zone

After CHoCH, look for entry at:

1. **Order Block (OB)**
   - Last opposite candle before the move
   - Bullish OB = last red candle before green move
   - Bearish OB = last green candle before red move

2. **Fair Value Gap (FVG)**
   - Gap between candle 1 high and candle 3 low
   - Price tends to fill these gaps

3. **OTE Zone (Optimal Trade Entry)**
   - 62% to 79% Fibonacci retracement
   - Best risk:reward zone

**For LONGS:** Entry zone should be in DISCOUNT (below 50%)
**For SHORTS:** Entry zone should be in PREMIUM (above 50%)

```
OTE Zone:

Swing High -------- 0%
              |
              |     PREMIUM (sell zone)
              |
Equilibrium ------- 50%
              |
         OTE  |     DISCOUNT (buy zone)
        Zone  |
              |     62% ----
              |            |  <-- OTE Zone
Swing Low -------- 79% ----
              |
              100%
```

### Step 6: Set Stop Loss

**For LONGS:**
- Below the swing low that caused CHoCH
- Or below the Order Block

**For SHORTS:**
- Above the swing high that caused CHoCH
- Or above the Order Block

### Step 7: Set Take Profit

**For LONGS:**
- Target buy-side liquidity (equal highs above)
- Or previous resistance level

**For SHORTS:**
- Target sell-side liquidity (equal lows below)
- Or previous support level

---

## Entry Checklist

Before every trade, confirm:

```
[ ] HTF Bias clear? (Bullish or Bearish)
[ ] Liquidity swept? (Stops taken)
[ ] CHoCH confirmed? (Structure broken)
[ ] Entry zone valid? (OB/FVG in correct zone)
[ ] In OTE? (62-79% retracement)
[ ] R:R minimum 1:2?
[ ] In kill zone? (London/NY session)
[ ] No high-impact news?
[ ] Risk calculated? (1% of account)
[ ] Psychology good? (Not revenge trading)
```

**If ANY box is unchecked = NO TRADE**

---

## Kill Zones (Best Trading Times)

| Session | Time (UTC) | Best Pairs |
|---------|------------|------------|
| London Open | 07:00-10:00 | EUR/USD, GBP/USD |
| NY Open | 12:00-15:00 | All pairs |
| London Close | 15:00-17:00 | EUR/USD, GBP/USD |
| Crypto NY | 13:00-21:00 | BTC, ETH |

**Avoid:**
- Friday after 16:00 UTC
- Asian session (unless trading JPY)
- During high-impact news

---

## Risk Management Rules

| Rule | Value |
|------|-------|
| Risk per trade | 1% of account |
| Max daily loss | 3% (stop trading) |
| Max weekly loss | 6% (review strategy) |
| Minimum R:R | 1:2 |
| Max open trades | 2-3 |

**Position Size Formula:**
```
Position Size = (Account × 1%) / |Entry - Stop Loss|

Example:
Account: $1000
Risk: 1% = $10
Entry: 1.0850
Stop: 1.0820 (30 pips)

Size = $10 / 0.0030 = 3,333 units
```

---

## Trade Examples

### Example 1: Long Trade

```
1. 4H shows bullish bias (HH, HL pattern)
2. 15M: Price sweeps equal lows at 1.0800
3. 15M: CHoCH - breaks above 1.0830
4. Bullish OB at 1.0810-1.0815 (discount zone)
5. Entry: 1.0812
6. Stop: 1.0795 (below sweep low)
7. Target: 1.0860 (buy-side liquidity)
8. Risk: 17 pips, Reward: 48 pips = 2.8R
```

### Example 2: Short Trade

```
1. 4H shows bearish bias (LH, LL pattern)
2. 15M: Price sweeps equal highs at 1.2750
3. 15M: CHoCH - breaks below 1.2720
4. Bearish OB at 1.2735-1.2745 (premium zone)
5. Entry: 1.2740
6. Stop: 1.2758 (above sweep high)
7. Target: 1.2680 (sell-side liquidity)
8. Risk: 18 pips, Reward: 60 pips = 3.3R
```

---

## Common Mistakes to Avoid

1. **Trading without HTF bias**
   - Always check 4H first

2. **Entering before liquidity sweep**
   - Wait for stops to be taken

3. **Entering before CHoCH**
   - Need confirmation of reversal

4. **Trading in premium for longs**
   - Longs in discount only

5. **R:R below 1:2**
   - Never take trades below 1:2

6. **Trading outside kill zones**
   - Stick to high-volume sessions

7. **Risking more than 1%**
   - Protects from drawdowns

8. **Revenge trading**
   - Stop after 3% daily loss

---

## Glossary

| Term | Meaning |
|------|---------|
| HTF | Higher Timeframe (4H) |
| LTF | Lower Timeframe (15M/5M) |
| BOS | Break of Structure (trend continuation) |
| CHoCH | Change of Character (potential reversal) |
| OB | Order Block (supply/demand zone) |
| FVG | Fair Value Gap (imbalance) |
| OTE | Optimal Trade Entry (62-79% fib) |
| PDH/PDL | Previous Day High/Low |
| BSL | Buy-Side Liquidity (above highs) |
| SSL | Sell-Side Liquidity (below lows) |
| Premium | Above 50% of range (sell zone) |
| Discount | Below 50% of range (buy zone) |

---

## Daily Routine

**Before Market Open:**
1. Check economic calendar
2. Mark HTF levels (PDH/PDL, liquidity)
3. Determine bias for each pair

**During Kill Zone:**
1. Watch for liquidity sweeps
2. Wait for CHoCH confirmation
3. Identify entry zones
4. Execute if checklist complete

**After Trading:**
1. Journal all trades (win or loss)
2. Screenshot setups
3. Note what went well/poorly
4. Review if daily loss hit 3%

---

## Progress Path

1. **Week 1-2:** Study this document, watch charts
2. **Week 3-4:** Paper trade, use the alert system
3. **Month 2:** Continue paper trading, run backtests
4. **Month 3+:** Small real money if consistent on demo

**Don't rush.** Consistency on demo first.
