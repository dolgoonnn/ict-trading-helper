"""
Order Block Detection

Order blocks are zones where institutional orders were placed,
typically the last bearish candle before a bullish move (bullish OB)
or the last bullish candle before a bearish move (bearish OB).
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

from config.settings import ICT


@dataclass
class OrderBlock:
    index: int
    timestamp: datetime
    type: str  # 'bullish' or 'bearish'
    high: float
    low: float
    body_high: float
    body_low: float
    is_mitigated: bool = False
    mitigated_at: Optional[datetime] = None

    @property
    def zone_high(self) -> float:
        return self.high

    @property
    def zone_low(self) -> float:
        return self.low

    @property
    def midpoint(self) -> float:
        return (self.high + self.low) / 2


class OrderBlockDetector:
    """
    Detects Order Blocks based on ICT methodology

    Bullish OB: Last bearish candle before significant bullish move
    Bearish OB: Last bullish candle before significant bearish move
    """

    def __init__(
        self,
        max_age_candles: int = None,
        min_move_percent: float = None
    ):
        self.max_age = max_age_candles or ICT.ob_max_age_candles
        self.min_move = min_move_percent or ICT.ob_min_move_percent

    def _is_bullish_candle(self, row: pd.Series) -> bool:
        """Check if candle is bullish (close > open)"""
        return row['close'] > row['open']

    def _is_bearish_candle(self, row: pd.Series) -> bool:
        """Check if candle is bearish (close < open)"""
        return row['close'] < row['open']

    def _get_body_range(self, row: pd.Series) -> tuple:
        """Get candle body high and low"""
        body_high = max(row['open'], row['close'])
        body_low = min(row['open'], row['close'])
        return body_high, body_low

    def _calculate_move_percent(self, start_price: float, end_price: float) -> float:
        """Calculate percentage move"""
        return abs(end_price - start_price) / start_price * 100

    def detect_order_blocks(self, df: pd.DataFrame) -> List[OrderBlock]:
        """
        Detect all order blocks in the dataframe

        Algorithm:
        1. Find bullish/bearish candles
        2. Check if followed by significant move in opposite direction
        3. Validate OB zone hasn't been mitigated
        """
        order_blocks = []

        if len(df) < 5:
            return order_blocks

        for i in range(len(df) - 3):  # Need at least 3 candles after
            row = df.iloc[i]
            timestamp = df.index[i]

            # Look for bullish OB (bearish candle before bullish move)
            if self._is_bearish_candle(row):
                # Check for significant bullish move after
                future_high = df.iloc[i+1:i+4]['high'].max()
                move = self._calculate_move_percent(row['close'], future_high)

                if move >= self.min_move:
                    body_high, body_low = self._get_body_range(row)
                    ob = OrderBlock(
                        index=i,
                        timestamp=timestamp,
                        type='bullish',
                        high=row['high'],
                        low=row['low'],
                        body_high=body_high,
                        body_low=body_low
                    )
                    order_blocks.append(ob)

            # Look for bearish OB (bullish candle before bearish move)
            if self._is_bullish_candle(row):
                # Check for significant bearish move after
                future_low = df.iloc[i+1:i+4]['low'].min()
                move = self._calculate_move_percent(row['close'], future_low)

                if move >= self.min_move:
                    body_high, body_low = self._get_body_range(row)
                    ob = OrderBlock(
                        index=i,
                        timestamp=timestamp,
                        type='bearish',
                        high=row['high'],
                        low=row['low'],
                        body_high=body_high,
                        body_low=body_low
                    )
                    order_blocks.append(ob)

        return order_blocks

    def check_mitigation(
        self,
        order_blocks: List[OrderBlock],
        df: pd.DataFrame
    ) -> List[OrderBlock]:
        """
        Check which order blocks have been mitigated

        Mitigation occurs when price returns to the OB zone
        """
        for ob in order_blocks:
            if ob.is_mitigated:
                continue

            # Check candles after OB formation
            for i in range(ob.index + 4, len(df)):
                row = df.iloc[i]

                if ob.type == 'bullish':
                    # Bullish OB mitigated when price returns to the zone
                    if row['low'] <= ob.zone_high and row['low'] >= ob.zone_low:
                        ob.is_mitigated = True
                        ob.mitigated_at = df.index[i]
                        break
                else:
                    # Bearish OB mitigated when price returns to the zone
                    if row['high'] >= ob.zone_low and row['high'] <= ob.zone_high:
                        ob.is_mitigated = True
                        ob.mitigated_at = df.index[i]
                        break

        return order_blocks

    def get_active_order_blocks(
        self,
        df: pd.DataFrame,
        ob_type: Optional[str] = None
    ) -> List[OrderBlock]:
        """
        Get unmitigated order blocks within max age

        Args:
            df: OHLCV dataframe
            ob_type: Filter by type ('bullish' or 'bearish')

        Returns:
            List of active (unmitigated) order blocks
        """
        all_obs = self.detect_order_blocks(df)
        all_obs = self.check_mitigation(all_obs, df)

        # Filter by age
        current_idx = len(df) - 1
        active = [
            ob for ob in all_obs
            if not ob.is_mitigated and (current_idx - ob.index) <= self.max_age
        ]

        # Filter by type if specified
        if ob_type:
            active = [ob for ob in active if ob.type == ob_type]

        return active

    def is_price_at_ob(
        self,
        price: float,
        order_blocks: List[OrderBlock],
        tolerance_percent: float = 0.1
    ) -> Optional[OrderBlock]:
        """
        Check if current price is at an order block zone

        Returns the OB if price is within the zone (with tolerance)
        """
        for ob in order_blocks:
            zone_size = ob.zone_high - ob.zone_low
            tolerance = zone_size * (tolerance_percent / 100) if zone_size > 0 else price * 0.001

            if ob.zone_low - tolerance <= price <= ob.zone_high + tolerance:
                return ob

        return None

    def analyze(self, df: pd.DataFrame) -> dict:
        """
        Complete order block analysis

        Returns:
            - all_obs: All detected order blocks
            - active_bullish: Unmitigated bullish OBs
            - active_bearish: Unmitigated bearish OBs
            - price_at_ob: OB at current price (if any)
        """
        all_obs = self.detect_order_blocks(df)
        all_obs = self.check_mitigation(all_obs, df)

        current_idx = len(df) - 1
        current_price = df.iloc[-1]['close']

        active_bullish = [
            ob for ob in all_obs
            if not ob.is_mitigated
            and ob.type == 'bullish'
            and (current_idx - ob.index) <= self.max_age
        ]

        active_bearish = [
            ob for ob in all_obs
            if not ob.is_mitigated
            and ob.type == 'bearish'
            and (current_idx - ob.index) <= self.max_age
        ]

        price_at_ob = self.is_price_at_ob(
            current_price,
            active_bullish + active_bearish
        )

        return {
            'all_obs': all_obs,
            'active_bullish': active_bullish,
            'active_bearish': active_bearish,
            'price_at_ob': price_at_ob,
            'current_price': current_price
        }


# Singleton instance
order_block_detector = OrderBlockDetector()
