"""
Market Structure Detection - Swing Points, BOS, CHoCH
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Tuple
from enum import Enum

from config.settings import ICT


class StructureType(Enum):
    BOS = "bos"  # Break of Structure
    CHOCH = "choch"  # Change of Character


class Direction(Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"


@dataclass
class SwingPoint:
    index: int
    price: float
    timestamp: pd.Timestamp
    is_high: bool  # True for swing high, False for swing low


@dataclass
class StructureBreak:
    type: StructureType
    direction: Direction
    price: float
    broken_level: float
    timestamp: pd.Timestamp
    index: int


class MarketStructure:
    """
    Detects market structure:
    - Swing Highs and Lows
    - Break of Structure (BOS) - trend continuation
    - Change of Character (CHoCH) - potential reversal
    """

    def __init__(self, lookback: int = None):
        self.lookback = lookback or ICT.swing_lookback

    def find_swing_points(self, df: pd.DataFrame) -> Tuple[List[SwingPoint], List[SwingPoint]]:
        """
        Find swing highs and swing lows

        A swing high is a high with lower highs on both sides
        A swing low is a low with higher lows on both sides
        """
        swing_highs = []
        swing_lows = []
        lookback = self.lookback

        highs = df['high'].values
        lows = df['low'].values
        timestamps = df.index

        for i in range(lookback, len(df) - lookback):
            # Check for swing high
            is_swing_high = True
            for j in range(1, lookback + 1):
                if highs[i] <= highs[i - j] or highs[i] <= highs[i + j]:
                    is_swing_high = False
                    break

            if is_swing_high:
                swing_highs.append(SwingPoint(
                    index=i,
                    price=highs[i],
                    timestamp=timestamps[i],
                    is_high=True
                ))

            # Check for swing low
            is_swing_low = True
            for j in range(1, lookback + 1):
                if lows[i] >= lows[i - j] or lows[i] >= lows[i + j]:
                    is_swing_low = False
                    break

            if is_swing_low:
                swing_lows.append(SwingPoint(
                    index=i,
                    price=lows[i],
                    timestamp=timestamps[i],
                    is_high=False
                ))

        return swing_highs, swing_lows

    def get_market_bias(self, swing_highs: List[SwingPoint], swing_lows: List[SwingPoint]) -> Direction:
        """
        Determine market bias based on swing structure

        Bullish: Higher highs and higher lows
        Bearish: Lower highs and lower lows
        """
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return Direction.BULLISH  # Default

        # Get last two swing points of each type
        recent_highs = swing_highs[-2:]
        recent_lows = swing_lows[-2:]

        higher_high = recent_highs[-1].price > recent_highs[-2].price
        higher_low = recent_lows[-1].price > recent_lows[-2].price
        lower_high = recent_highs[-1].price < recent_highs[-2].price
        lower_low = recent_lows[-1].price < recent_lows[-2].price

        if higher_high and higher_low:
            return Direction.BULLISH
        elif lower_high and lower_low:
            return Direction.BEARISH
        elif higher_low:
            return Direction.BULLISH
        elif lower_high:
            return Direction.BEARISH

        return Direction.BULLISH  # Default if unclear

    def detect_structure_breaks(
        self,
        df: pd.DataFrame,
        swing_highs: List[SwingPoint],
        swing_lows: List[SwingPoint],
        current_bias: Direction
    ) -> List[StructureBreak]:
        """
        Detect BOS (Break of Structure) and CHoCH (Change of Character)

        BOS: Break in direction of trend (continuation)
        CHoCH: Break against trend direction (potential reversal)
        """
        breaks = []
        closes = df['close'].values
        timestamps = df.index

        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return breaks

        # Get the most recent swing points
        last_swing_high = swing_highs[-1]
        last_swing_low = swing_lows[-1]
        prev_swing_high = swing_highs[-2] if len(swing_highs) > 1 else None
        prev_swing_low = swing_lows[-2] if len(swing_lows) > 1 else None

        # Check recent candles for breaks
        check_from = max(last_swing_high.index, last_swing_low.index)

        for i in range(check_from + 1, len(df)):
            close = closes[i]

            # Break of swing high
            if close > last_swing_high.price:
                if current_bias == Direction.BULLISH:
                    # BOS - continuation in bullish trend
                    structure_type = StructureType.BOS
                    direction = Direction.BULLISH
                else:
                    # CHoCH - breaking high in bearish trend = potential reversal
                    structure_type = StructureType.CHOCH
                    direction = Direction.BULLISH

                breaks.append(StructureBreak(
                    type=structure_type,
                    direction=direction,
                    price=close,
                    broken_level=last_swing_high.price,
                    timestamp=timestamps[i],
                    index=i
                ))

            # Break of swing low
            if close < last_swing_low.price:
                if current_bias == Direction.BEARISH:
                    # BOS - continuation in bearish trend
                    structure_type = StructureType.BOS
                    direction = Direction.BEARISH
                else:
                    # CHoCH - breaking low in bullish trend = potential reversal
                    structure_type = StructureType.CHOCH
                    direction = Direction.BEARISH

                breaks.append(StructureBreak(
                    type=structure_type,
                    direction=direction,
                    price=close,
                    broken_level=last_swing_low.price,
                    timestamp=timestamps[i],
                    index=i
                ))

        return breaks

    def analyze(self, df: pd.DataFrame) -> dict:
        """
        Complete market structure analysis

        Returns dict with:
        - swing_highs: List of swing high points
        - swing_lows: List of swing low points
        - bias: Current market bias (bullish/bearish)
        - structure_breaks: Recent BOS/CHoCH events
        - latest_break: Most recent structure break (if any)
        """
        if len(df) < self.lookback * 2 + 1:
            return {
                'swing_highs': [],
                'swing_lows': [],
                'bias': Direction.BULLISH,
                'structure_breaks': [],
                'latest_break': None
            }

        swing_highs, swing_lows = self.find_swing_points(df)
        bias = self.get_market_bias(swing_highs, swing_lows)
        breaks = self.detect_structure_breaks(df, swing_highs, swing_lows, bias)

        # Filter to only recent breaks (last 10 candles)
        recent_breaks = [b for b in breaks if b.index >= len(df) - 10]

        return {
            'swing_highs': swing_highs,
            'swing_lows': swing_lows,
            'bias': bias,
            'structure_breaks': recent_breaks,
            'latest_break': recent_breaks[-1] if recent_breaks else None
        }

    def get_key_levels(
        self,
        swing_highs: List[SwingPoint],
        swing_lows: List[SwingPoint],
        num_levels: int = 5
    ) -> dict:
        """
        Get key support and resistance levels from swing points
        """
        recent_highs = swing_highs[-num_levels:] if len(swing_highs) >= num_levels else swing_highs
        recent_lows = swing_lows[-num_levels:] if len(swing_lows) >= num_levels else swing_lows

        return {
            'resistance': [sh.price for sh in recent_highs],
            'support': [sl.price for sl in recent_lows]
        }


# Singleton instance
market_structure = MarketStructure()
