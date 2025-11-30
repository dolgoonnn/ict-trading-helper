"""
Liquidity Detection

Identifies liquidity pools (equal highs/lows) and liquidity sweeps.
Smart money targets these levels to fill orders before reversing.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Tuple
from datetime import datetime

from config.settings import ICT


@dataclass
class LiquidityLevel:
    index: int
    timestamp: datetime
    price: float
    type: str  # 'buy_side' (equal highs) or 'sell_side' (equal lows)
    touch_count: int  # Number of times level was touched
    is_swept: bool = False
    swept_at: Optional[datetime] = None
    sweep_candle_index: Optional[int] = None


@dataclass
class LiquiditySweep:
    index: int
    timestamp: datetime
    level: LiquidityLevel
    sweep_high: float
    sweep_low: float
    side: str  # 'buy_side' or 'sell_side'
    reversal_confirmed: bool = False


class LiquidityDetector:
    """
    Detects liquidity pools and sweeps based on ICT methodology

    Buy-side liquidity: Equal highs / clustered highs (stops above)
    Sell-side liquidity: Equal lows / clustered lows (stops below)
    """

    def __init__(self, tolerance_percent: float = 0.05, min_touches: int = 2):
        """
        Args:
            tolerance_percent: How close prices need to be to form a level
            min_touches: Minimum touches to confirm a liquidity level
        """
        self.tolerance = tolerance_percent
        self.min_touches = min_touches

    def _prices_are_equal(self, price1: float, price2: float) -> bool:
        """Check if two prices are approximately equal within tolerance"""
        tolerance = price1 * (self.tolerance / 100)
        return abs(price1 - price2) <= tolerance

    def find_equal_highs(self, df: pd.DataFrame) -> List[LiquidityLevel]:
        """
        Find equal highs (buy-side liquidity)

        These are levels where price has touched multiple times
        from below, creating a cluster of highs.
        """
        levels = []
        highs = df['high'].values
        timestamps = df.index

        # Group highs that are approximately equal
        used_indices = set()

        for i in range(len(highs)):
            if i in used_indices:
                continue

            current_high = highs[i]
            touches = [i]

            # Find all highs approximately equal to this one
            for j in range(i + 1, len(highs)):
                if j in used_indices:
                    continue
                if self._prices_are_equal(current_high, highs[j]):
                    touches.append(j)
                    used_indices.add(j)

            if len(touches) >= self.min_touches:
                # Calculate average price of the level
                avg_price = np.mean([highs[idx] for idx in touches])
                latest_touch = max(touches)

                levels.append(LiquidityLevel(
                    index=latest_touch,
                    timestamp=timestamps[latest_touch],
                    price=avg_price,
                    type='buy_side',
                    touch_count=len(touches)
                ))

        return levels

    def find_equal_lows(self, df: pd.DataFrame) -> List[LiquidityLevel]:
        """
        Find equal lows (sell-side liquidity)

        These are levels where price has touched multiple times
        from above, creating a cluster of lows.
        """
        levels = []
        lows = df['low'].values
        timestamps = df.index

        used_indices = set()

        for i in range(len(lows)):
            if i in used_indices:
                continue

            current_low = lows[i]
            touches = [i]

            for j in range(i + 1, len(lows)):
                if j in used_indices:
                    continue
                if self._prices_are_equal(current_low, lows[j]):
                    touches.append(j)
                    used_indices.add(j)

            if len(touches) >= self.min_touches:
                avg_price = np.mean([lows[idx] for idx in touches])
                latest_touch = max(touches)

                levels.append(LiquidityLevel(
                    index=latest_touch,
                    timestamp=timestamps[latest_touch],
                    price=avg_price,
                    type='sell_side',
                    touch_count=len(touches)
                ))

        return levels

    def find_previous_day_levels(self, df: pd.DataFrame) -> Tuple[Optional[float], Optional[float]]:
        """
        Find previous day's high and low (important liquidity levels)

        Returns (previous_day_high, previous_day_low)
        """
        if len(df) < 2:
            return None, None

        # Assuming 4H timeframe, 6 candles = 1 day
        candles_per_day = 6  # For 4H timeframe

        if len(df) < candles_per_day * 2:
            return None, None

        # Previous day candles
        prev_day_start = -candles_per_day * 2
        prev_day_end = -candles_per_day

        prev_day_df = df.iloc[prev_day_start:prev_day_end]

        if len(prev_day_df) > 0:
            return prev_day_df['high'].max(), prev_day_df['low'].min()

        return None, None

    def detect_sweeps(
        self,
        df: pd.DataFrame,
        liquidity_levels: List[LiquidityLevel]
    ) -> List[LiquiditySweep]:
        """
        Detect liquidity sweeps

        A sweep occurs when price breaks above/below a liquidity level
        and then reverses (ideally closing back inside).
        """
        sweeps = []

        for level in liquidity_levels:
            if level.is_swept:
                continue

            # Check candles after the level formed
            for i in range(level.index + 1, len(df)):
                row = df.iloc[i]
                timestamp = df.index[i]

                if level.type == 'buy_side':
                    # Check for buy-side sweep (price goes above level then closes below)
                    if row['high'] > level.price:
                        # Sweep occurred
                        sweep = LiquiditySweep(
                            index=i,
                            timestamp=timestamp,
                            level=level,
                            sweep_high=row['high'],
                            sweep_low=row['low'],
                            side='buy_side'
                        )

                        # Check if reversal confirmed (close below level)
                        if row['close'] < level.price:
                            sweep.reversal_confirmed = True

                        sweeps.append(sweep)
                        level.is_swept = True
                        level.swept_at = timestamp
                        level.sweep_candle_index = i
                        break

                else:  # sell_side
                    # Check for sell-side sweep (price goes below level then closes above)
                    if row['low'] < level.price:
                        sweep = LiquiditySweep(
                            index=i,
                            timestamp=timestamp,
                            level=level,
                            sweep_high=row['high'],
                            sweep_low=row['low'],
                            side='sell_side'
                        )

                        if row['close'] > level.price:
                            sweep.reversal_confirmed = True

                        sweeps.append(sweep)
                        level.is_swept = True
                        level.swept_at = timestamp
                        level.sweep_candle_index = i
                        break

        return sweeps

    def get_active_levels(
        self,
        df: pd.DataFrame,
        max_age: int = 50
    ) -> Tuple[List[LiquidityLevel], List[LiquidityLevel]]:
        """
        Get active (not yet swept) liquidity levels

        Returns: (buy_side_levels, sell_side_levels)
        """
        buy_side = self.find_equal_highs(df)
        sell_side = self.find_equal_lows(df)

        # Check for sweeps
        self.detect_sweeps(df, buy_side)
        self.detect_sweeps(df, sell_side)

        current_idx = len(df) - 1

        # Filter to active levels within max age
        active_buy = [
            l for l in buy_side
            if not l.is_swept and (current_idx - l.index) <= max_age
        ]
        active_sell = [
            l for l in sell_side
            if not l.is_swept and (current_idx - l.index) <= max_age
        ]

        return active_buy, active_sell

    def get_recent_sweeps(
        self,
        df: pd.DataFrame,
        lookback: int = 5
    ) -> List[LiquiditySweep]:
        """
        Get recent liquidity sweeps (within last N candles)
        """
        buy_side = self.find_equal_highs(df)
        sell_side = self.find_equal_lows(df)

        all_sweeps = self.detect_sweeps(df, buy_side + sell_side)

        current_idx = len(df) - 1

        return [s for s in all_sweeps if (current_idx - s.index) <= lookback]

    def analyze(self, df: pd.DataFrame) -> dict:
        """
        Complete liquidity analysis

        Returns:
            - buy_side_levels: Active buy-side liquidity (equal highs)
            - sell_side_levels: Active sell-side liquidity (equal lows)
            - recent_sweeps: Recent liquidity sweeps
            - prev_day_high: Previous day's high
            - prev_day_low: Previous day's low
            - nearest_buy_side: Nearest buy-side liquidity above price
            - nearest_sell_side: Nearest sell-side liquidity below price
        """
        buy_side, sell_side = self.get_active_levels(df)
        recent_sweeps = self.get_recent_sweeps(df)
        pdh, pdl = self.find_previous_day_levels(df)

        current_price = df.iloc[-1]['close']

        # Find nearest levels
        buy_above = [l for l in buy_side if l.price > current_price]
        sell_below = [l for l in sell_side if l.price < current_price]

        nearest_buy = min(buy_above, key=lambda l: l.price - current_price) if buy_above else None
        nearest_sell = max(sell_below, key=lambda l: current_price - l.price) if sell_below else None

        return {
            'buy_side_levels': buy_side,
            'sell_side_levels': sell_side,
            'recent_sweeps': recent_sweeps,
            'prev_day_high': pdh,
            'prev_day_low': pdl,
            'nearest_buy_side': nearest_buy,
            'nearest_sell_side': nearest_sell,
            'current_price': current_price
        }


# Singleton instance
liquidity_detector = LiquidityDetector()
