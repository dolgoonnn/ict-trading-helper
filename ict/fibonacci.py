"""
Fibonacci & OTE (Optimal Trade Entry) Detection

Identifies premium/discount zones and OTE levels for trade entries.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Tuple
from datetime import datetime

from config.settings import ICT
from .market_structure import SwingPoint, Direction


@dataclass
class FibLevel:
    level: float  # e.g., 0.618, 0.5, 0.382
    price: float
    name: str


@dataclass
class PremiumDiscountZone:
    swing_high: float
    swing_low: float
    equilibrium: float  # 50% level
    premium_start: float  # Above 50%
    discount_end: float  # Below 50%
    ote_high: float  # 79% retracement
    ote_low: float  # 62% retracement


class FibonacciAnalyzer:
    """
    Analyzes price in relation to Fibonacci levels for ICT trading

    Key concepts:
    - Premium zone: Above 50% (better for shorts)
    - Discount zone: Below 50% (better for longs)
    - OTE (Optimal Trade Entry): 62-79% retracement zone
    """

    def __init__(
        self,
        ote_start: float = None,
        ote_end: float = None,
        equilibrium: float = None
    ):
        self.ote_start = ote_start or ICT.ote_start  # 0.62
        self.ote_end = ote_end or ICT.ote_end  # 0.79
        self.equilibrium = equilibrium or ICT.equilibrium  # 0.5

    # Standard Fibonacci levels
    FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.705, 0.79, 1]
    FIB_NAMES = {
        0: "Swing Low",
        0.236: "23.6%",
        0.382: "38.2%",
        0.5: "Equilibrium",
        0.618: "61.8%",
        0.705: "70.5%",
        0.79: "79%",
        1: "Swing High"
    }

    def calculate_fib_levels(
        self,
        swing_high: float,
        swing_low: float,
        direction: Direction = Direction.BULLISH
    ) -> List[FibLevel]:
        """
        Calculate Fibonacci retracement levels between swing points

        For bullish (retracement from high to low):
        - 0% = swing high
        - 100% = swing low

        For bearish (retracement from low to high):
        - 0% = swing low
        - 100% = swing high
        """
        fib_levels = []
        range_size = swing_high - swing_low

        for level in self.FIB_LEVELS:
            if direction == Direction.BULLISH:
                # Bullish: measuring retracement from high
                price = swing_high - (range_size * level)
            else:
                # Bearish: measuring retracement from low
                price = swing_low + (range_size * level)

            fib_levels.append(FibLevel(
                level=level,
                price=price,
                name=self.FIB_NAMES[level]
            ))

        return fib_levels

    def get_premium_discount_zones(
        self,
        swing_high: float,
        swing_low: float
    ) -> PremiumDiscountZone:
        """
        Calculate premium and discount zones

        Premium zone: Above equilibrium (50%)
        Discount zone: Below equilibrium (50%)
        OTE zone: 62-79% retracement
        """
        range_size = swing_high - swing_low
        equilibrium = swing_low + (range_size * 0.5)

        # OTE zone (for bullish entries - measured as retracement from high)
        ote_high = swing_high - (range_size * self.ote_start)  # 62% from high
        ote_low = swing_high - (range_size * self.ote_end)  # 79% from high

        return PremiumDiscountZone(
            swing_high=swing_high,
            swing_low=swing_low,
            equilibrium=equilibrium,
            premium_start=equilibrium,
            discount_end=equilibrium,
            ote_high=ote_high,
            ote_low=ote_low
        )

    def is_in_premium(self, price: float, zone: PremiumDiscountZone) -> bool:
        """Check if price is in premium zone (above 50%)"""
        return price > zone.equilibrium

    def is_in_discount(self, price: float, zone: PremiumDiscountZone) -> bool:
        """Check if price is in discount zone (below 50%)"""
        return price < zone.equilibrium

    def is_in_ote(
        self,
        price: float,
        zone: PremiumDiscountZone,
        direction: Direction
    ) -> bool:
        """
        Check if price is in OTE zone

        For bullish entries: OTE is in discount (62-79% retracement from high)
        For bearish entries: OTE is in premium (62-79% retracement from low)
        """
        range_size = zone.swing_high - zone.swing_low

        if direction == Direction.BULLISH:
            # OTE for longs: 62-79% retracement from swing high (in discount)
            ote_high = zone.swing_high - (range_size * self.ote_start)
            ote_low = zone.swing_high - (range_size * self.ote_end)
            return ote_low <= price <= ote_high
        else:
            # OTE for shorts: 62-79% retracement from swing low (in premium)
            ote_low = zone.swing_low + (range_size * self.ote_start)
            ote_high = zone.swing_low + (range_size * self.ote_end)
            return ote_low <= price <= ote_high

    def get_position_description(
        self,
        price: float,
        zone: PremiumDiscountZone
    ) -> str:
        """Get description of price position relative to zones"""
        if price >= zone.swing_high:
            return "Above range (extreme premium)"
        elif price <= zone.swing_low:
            return "Below range (extreme discount)"
        elif self.is_in_premium(price, zone):
            # Calculate how deep into premium
            premium_depth = (price - zone.equilibrium) / (zone.swing_high - zone.equilibrium)
            if premium_depth > 0.7:
                return "Deep premium (70%+)"
            else:
                return f"Premium ({premium_depth*100:.0f}%)"
        else:
            # Calculate how deep into discount
            discount_depth = (zone.equilibrium - price) / (zone.equilibrium - zone.swing_low)
            if discount_depth > 0.7:
                return "Deep discount (70%+)"
            else:
                return f"Discount ({discount_depth*100:.0f}%)"

    def analyze_with_swings(
        self,
        df: pd.DataFrame,
        swing_highs: List[SwingPoint],
        swing_lows: List[SwingPoint],
        current_bias: Direction
    ) -> dict:
        """
        Complete Fibonacci analysis using swing points

        Returns:
            - fib_levels: List of Fibonacci levels
            - zone: Premium/discount zone info
            - current_position: Description of current price position
            - in_ote: Whether price is in OTE zone
            - ideal_entry_zone: Price range for optimal entries
        """
        if not swing_highs or not swing_lows:
            return {
                'fib_levels': [],
                'zone': None,
                'current_position': 'Insufficient data',
                'in_ote': False,
                'ideal_entry_zone': None
            }

        # Get most recent swing points
        recent_high = swing_highs[-1].price
        recent_low = swing_lows[-1].price

        # Determine which swing is more recent for context
        if swing_highs[-1].index > swing_lows[-1].index:
            # Most recent is a high - likely looking for pullback
            primary_direction = Direction.BEARISH
        else:
            # Most recent is a low - likely looking for rally
            primary_direction = Direction.BULLISH

        # Calculate levels
        fib_levels = self.calculate_fib_levels(recent_high, recent_low, current_bias)
        zone = self.get_premium_discount_zones(recent_high, recent_low)

        current_price = df.iloc[-1]['close']
        current_position = self.get_position_description(current_price, zone)
        in_ote = self.is_in_ote(current_price, zone, current_bias)

        # Determine ideal entry zone based on bias
        if current_bias == Direction.BULLISH:
            ideal_entry = (zone.ote_low, zone.ote_high)  # Discount OTE for longs
        else:
            # Calculate OTE in premium for shorts
            range_size = recent_high - recent_low
            ote_low = recent_low + (range_size * self.ote_start)
            ote_high = recent_low + (range_size * self.ote_end)
            ideal_entry = (ote_low, ote_high)

        return {
            'fib_levels': fib_levels,
            'zone': zone,
            'current_position': current_position,
            'in_ote': in_ote,
            'ideal_entry_zone': ideal_entry,
            'is_premium': self.is_in_premium(current_price, zone),
            'is_discount': self.is_in_discount(current_price, zone),
            'equilibrium': zone.equilibrium,
            'swing_high': recent_high,
            'swing_low': recent_low,
            'current_price': current_price
        }


# Singleton instance
fibonacci_analyzer = FibonacciAnalyzer()
