"""
Fair Value Gap (FVG) Detection

Fair Value Gaps are price imbalances created by aggressive buying/selling,
visible as gaps between candle wicks. Price tends to return to fill these gaps.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

from config.settings import ICT


@dataclass
class FairValueGap:
    index: int  # Index of the middle candle
    timestamp: datetime
    type: str  # 'bullish' or 'bearish'
    gap_high: float
    gap_low: float
    size: float
    size_percent: float
    is_filled: bool = False
    filled_at: Optional[datetime] = None
    fill_percent: float = 0.0  # How much of the gap has been filled

    @property
    def midpoint(self) -> float:
        return (self.gap_high + self.gap_low) / 2

    @property
    def is_partially_filled(self) -> bool:
        return 0 < self.fill_percent < 100


class FairValueGapDetector:
    """
    Detects Fair Value Gaps (Imbalances) based on ICT methodology

    Bullish FVG: Gap between candle 1's high and candle 3's low (in 3-candle bullish move)
    Bearish FVG: Gap between candle 1's low and candle 3's high (in 3-candle bearish move)
    """

    def __init__(
        self,
        min_size_percent: float = None,
        max_age_candles: int = None
    ):
        self.min_size = min_size_percent or ICT.fvg_min_size_percent
        self.max_age = max_age_candles or ICT.fvg_max_age_candles

    def detect_fvgs(self, df: pd.DataFrame) -> List[FairValueGap]:
        """
        Detect all fair value gaps in the dataframe

        Algorithm:
        For bullish FVG (3 candle bullish move):
        - Gap exists if candle 1's high < candle 3's low

        For bearish FVG (3 candle bearish move):
        - Gap exists if candle 1's low > candle 3's high
        """
        fvgs = []

        if len(df) < 3:
            return fvgs

        for i in range(len(df) - 2):
            candle1 = df.iloc[i]
            candle2 = df.iloc[i + 1]  # Middle candle (where FVG is)
            candle3 = df.iloc[i + 2]

            timestamp = df.index[i + 1]  # Use middle candle timestamp
            base_price = candle2['close']

            # Check for bullish FVG
            # Gap between candle 1's high and candle 3's low
            if candle1['high'] < candle3['low']:
                gap_low = candle1['high']
                gap_high = candle3['low']
                gap_size = gap_high - gap_low
                gap_percent = (gap_size / base_price) * 100

                if gap_percent >= self.min_size:
                    fvg = FairValueGap(
                        index=i + 1,
                        timestamp=timestamp,
                        type='bullish',
                        gap_high=gap_high,
                        gap_low=gap_low,
                        size=gap_size,
                        size_percent=gap_percent
                    )
                    fvgs.append(fvg)

            # Check for bearish FVG
            # Gap between candle 1's low and candle 3's high
            if candle1['low'] > candle3['high']:
                gap_high = candle1['low']
                gap_low = candle3['high']
                gap_size = gap_high - gap_low
                gap_percent = (gap_size / base_price) * 100

                if gap_percent >= self.min_size:
                    fvg = FairValueGap(
                        index=i + 1,
                        timestamp=timestamp,
                        type='bearish',
                        gap_high=gap_high,
                        gap_low=gap_low,
                        size=gap_size,
                        size_percent=gap_percent
                    )
                    fvgs.append(fvg)

        return fvgs

    def check_fill_status(
        self,
        fvgs: List[FairValueGap],
        df: pd.DataFrame
    ) -> List[FairValueGap]:
        """
        Check which FVGs have been filled or partially filled

        An FVG is considered filled when price trades through the entire gap
        """
        for fvg in fvgs:
            if fvg.is_filled:
                continue

            # Check candles after FVG formation
            for i in range(fvg.index + 2, len(df)):
                row = df.iloc[i]

                if fvg.type == 'bullish':
                    # Bullish FVG filled when price drops into the gap
                    if row['low'] <= fvg.gap_high:
                        # Calculate fill percentage
                        low_point = min(row['low'], fvg.gap_low)
                        filled = fvg.gap_high - max(low_point, fvg.gap_low)
                        fvg.fill_percent = (filled / fvg.size) * 100

                        if row['low'] <= fvg.gap_low:
                            fvg.is_filled = True
                            fvg.fill_percent = 100
                            fvg.filled_at = df.index[i]
                            break
                else:
                    # Bearish FVG filled when price rises into the gap
                    if row['high'] >= fvg.gap_low:
                        # Calculate fill percentage
                        high_point = max(row['high'], fvg.gap_high)
                        filled = min(high_point, fvg.gap_high) - fvg.gap_low
                        fvg.fill_percent = (filled / fvg.size) * 100

                        if row['high'] >= fvg.gap_high:
                            fvg.is_filled = True
                            fvg.fill_percent = 100
                            fvg.filled_at = df.index[i]
                            break

        return fvgs

    def get_active_fvgs(
        self,
        df: pd.DataFrame,
        fvg_type: Optional[str] = None,
        include_partial: bool = True
    ) -> List[FairValueGap]:
        """
        Get unfilled FVGs within max age

        Args:
            df: OHLCV dataframe
            fvg_type: Filter by type ('bullish' or 'bearish')
            include_partial: Include partially filled FVGs

        Returns:
            List of active (unfilled/partially filled) FVGs
        """
        all_fvgs = self.detect_fvgs(df)
        all_fvgs = self.check_fill_status(all_fvgs, df)

        current_idx = len(df) - 1

        # Filter by fill status and age
        if include_partial:
            active = [
                fvg for fvg in all_fvgs
                if not fvg.is_filled and (current_idx - fvg.index) <= self.max_age
            ]
        else:
            active = [
                fvg for fvg in all_fvgs
                if fvg.fill_percent == 0 and (current_idx - fvg.index) <= self.max_age
            ]

        # Filter by type if specified
        if fvg_type:
            active = [fvg for fvg in active if fvg.type == fvg_type]

        return active

    def is_price_in_fvg(
        self,
        price: float,
        fvgs: List[FairValueGap]
    ) -> Optional[FairValueGap]:
        """
        Check if current price is inside an FVG zone

        Returns the FVG if price is within the gap
        """
        for fvg in fvgs:
            if fvg.gap_low <= price <= fvg.gap_high:
                return fvg
        return None

    def get_nearest_fvg(
        self,
        price: float,
        fvgs: List[FairValueGap],
        direction: str = 'any'
    ) -> Optional[FairValueGap]:
        """
        Get the nearest FVG to current price

        Args:
            price: Current price
            fvgs: List of FVGs to search
            direction: 'above', 'below', or 'any'

        Returns:
            Nearest FVG or None
        """
        if not fvgs:
            return None

        candidates = []
        for fvg in fvgs:
            if direction == 'above' and fvg.gap_low > price:
                candidates.append((abs(fvg.gap_low - price), fvg))
            elif direction == 'below' and fvg.gap_high < price:
                candidates.append((abs(price - fvg.gap_high), fvg))
            elif direction == 'any':
                # Distance to nearest edge of FVG
                if price < fvg.gap_low:
                    dist = fvg.gap_low - price
                elif price > fvg.gap_high:
                    dist = price - fvg.gap_high
                else:
                    dist = 0  # Inside FVG
                candidates.append((dist, fvg))

        if candidates:
            candidates.sort(key=lambda x: x[0])
            return candidates[0][1]

        return None

    def analyze(self, df: pd.DataFrame) -> dict:
        """
        Complete FVG analysis

        Returns:
            - all_fvgs: All detected FVGs
            - active_bullish: Unfilled bullish FVGs
            - active_bearish: Unfilled bearish FVGs
            - price_in_fvg: FVG at current price (if any)
            - nearest_above: Nearest FVG above price
            - nearest_below: Nearest FVG below price
        """
        all_fvgs = self.detect_fvgs(df)
        all_fvgs = self.check_fill_status(all_fvgs, df)

        current_idx = len(df) - 1
        current_price = df.iloc[-1]['close']

        active_bullish = [
            fvg for fvg in all_fvgs
            if not fvg.is_filled
            and fvg.type == 'bullish'
            and (current_idx - fvg.index) <= self.max_age
        ]

        active_bearish = [
            fvg for fvg in all_fvgs
            if not fvg.is_filled
            and fvg.type == 'bearish'
            and (current_idx - fvg.index) <= self.max_age
        ]

        all_active = active_bullish + active_bearish

        return {
            'all_fvgs': all_fvgs,
            'active_bullish': active_bullish,
            'active_bearish': active_bearish,
            'price_in_fvg': self.is_price_in_fvg(current_price, all_active),
            'nearest_above': self.get_nearest_fvg(current_price, all_active, 'above'),
            'nearest_below': self.get_nearest_fvg(current_price, all_active, 'below'),
            'current_price': current_price
        }


# Singleton instance
fvg_detector = FairValueGapDetector()
