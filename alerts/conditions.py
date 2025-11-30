"""
Alert Conditions - Define what triggers alerts

Combines ICT concepts into actionable alert conditions.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

from ict import (
    Direction,
    StructureType,
    StructureBreak,
    OrderBlock,
    FairValueGap,
    LiquiditySweep,
)


class AlertType(Enum):
    # Individual ICT concepts
    CHOCH = "choch"
    BOS = "bos"
    ORDER_BLOCK = "order_block"
    FVG = "fvg"
    LIQUIDITY_SWEEP = "liquidity_sweep"
    KILL_ZONE_START = "kill_zone_start"

    # Confluence setups
    SETUP_ALERT = "setup_alert"  # Full ICT setup with confluence


class AlertPriority(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class Alert:
    type: AlertType
    symbol: str
    timeframe: str
    timestamp: datetime
    priority: AlertPriority
    message: str
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            'type': self.type.value,
            'symbol': self.symbol,
            'timeframe': self.timeframe,
            'timestamp': self.timestamp.isoformat(),
            'priority': self.priority.value,
            'message': self.message,
            'data': self.data
        }


@dataclass
class SetupAlert(Alert):
    """
    High-confluence ICT setup alert

    This is triggered when multiple conditions align:
    - HTF bias confirmed
    - Liquidity swept
    - CHoCH on LTF
    - Entry zone identified (OB/FVG in discount/premium)
    """
    bias: Direction = Direction.BULLISH
    entry_zone_high: float = 0
    entry_zone_low: float = 0
    stop_loss: float = 0
    take_profit: float = 0
    rr_ratio: float = 0
    confluence_factors: List[str] = field(default_factory=list)


class AlertConditions:
    """
    Evaluates market data and generates alerts based on ICT concepts
    """

    def __init__(self):
        self.pending_alerts: List[Alert] = []

    def check_choch(
        self,
        symbol: str,
        timeframe: str,
        structure_break: Optional[StructureBreak]
    ) -> Optional[Alert]:
        """Generate alert for Change of Character"""
        if structure_break is None:
            return None

        if structure_break.type != StructureType.CHOCH:
            return None

        direction_emoji = "🟢" if structure_break.direction == Direction.BULLISH else "🔴"

        return Alert(
            type=AlertType.CHOCH,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=structure_break.timestamp,
            priority=AlertPriority.HIGH,
            message=f"CHoCH {structure_break.direction.value}",
            data={
                'direction': structure_break.direction.value,
                'price': structure_break.price,
                'broken_level': structure_break.broken_level,
            }
        )

    def check_bos(
        self,
        symbol: str,
        timeframe: str,
        structure_break: Optional[StructureBreak]
    ) -> Optional[Alert]:
        """Generate alert for Break of Structure"""
        if structure_break is None:
            return None

        if structure_break.type != StructureType.BOS:
            return None

        return Alert(
            type=AlertType.BOS,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=structure_break.timestamp,
            priority=AlertPriority.MEDIUM,
            message=f"BOS {structure_break.direction.value}",
            data={
                'direction': structure_break.direction.value,
                'price': structure_break.price,
                'broken_level': structure_break.broken_level,
            }
        )

    def check_order_block(
        self,
        symbol: str,
        timeframe: str,
        order_block: Optional[OrderBlock],
        is_new: bool = True
    ) -> Optional[Alert]:
        """Generate alert for new Order Block formation"""
        if order_block is None or not is_new:
            return None

        return Alert(
            type=AlertType.ORDER_BLOCK,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=order_block.timestamp,
            priority=AlertPriority.MEDIUM,
            message=f"{order_block.type.title()} OB formed",
            data={
                'ob_type': order_block.type,
                'zone_high': order_block.zone_high,
                'zone_low': order_block.zone_low,
            }
        )

    def check_fvg(
        self,
        symbol: str,
        timeframe: str,
        fvg: Optional[FairValueGap],
        is_new: bool = True
    ) -> Optional[Alert]:
        """Generate alert for new Fair Value Gap"""
        if fvg is None or not is_new:
            return None

        return Alert(
            type=AlertType.FVG,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=fvg.timestamp,
            priority=AlertPriority.LOW,
            message=f"{fvg.type.title()} FVG ({fvg.size_percent:.2f}%)",
            data={
                'fvg_type': fvg.type,
                'gap_high': fvg.gap_high,
                'gap_low': fvg.gap_low,
                'size_percent': fvg.size_percent,
            }
        )

    def check_liquidity_sweep(
        self,
        symbol: str,
        timeframe: str,
        sweep: Optional[LiquiditySweep]
    ) -> Optional[Alert]:
        """Generate alert for liquidity sweep"""
        if sweep is None:
            return None

        priority = AlertPriority.CRITICAL if sweep.reversal_confirmed else AlertPriority.HIGH

        return Alert(
            type=AlertType.LIQUIDITY_SWEEP,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=sweep.timestamp,
            priority=priority,
            message=f"{sweep.side.replace('_', ' ').title()} swept" + (" (reversal!)" if sweep.reversal_confirmed else ""),
            data={
                'side': sweep.side,
                'level': sweep.level.price,
                'sweep_high': sweep.sweep_high,
                'sweep_low': sweep.sweep_low,
                'reversal_confirmed': sweep.reversal_confirmed,
            }
        )

    def check_full_setup(
        self,
        symbol: str,
        htf_bias: Direction,
        ltf_choch: Optional[StructureBreak],
        liquidity_swept: bool,
        entry_ob: Optional[OrderBlock],
        entry_fvg: Optional[FairValueGap],
        is_in_ote: bool,
        is_in_correct_zone: bool,  # Discount for longs, premium for shorts
        current_price: float,
        swing_high: float,
        swing_low: float,
    ) -> Optional[SetupAlert]:
        """
        Check for complete ICT setup with confluence

        Requirements for a valid setup:
        1. HTF bias determined
        2. Liquidity swept (ideally)
        3. CHoCH on LTF
        4. Entry zone available (OB or FVG)
        5. Price in correct zone (OTE preferred)
        """
        confluence = []

        # Check minimum requirements
        if ltf_choch is None or ltf_choch.type != StructureType.CHOCH:
            return None

        if ltf_choch.direction != htf_bias:
            return None

        confluence.append(f"✅ HTF bias: {htf_bias.value}")
        confluence.append(f"✅ LTF CHoCH: {ltf_choch.direction.value}")

        if liquidity_swept:
            confluence.append("✅ Liquidity swept")

        # Determine entry zone
        entry_zone_high = None
        entry_zone_low = None

        if entry_ob:
            entry_zone_high = entry_ob.zone_high
            entry_zone_low = entry_ob.zone_low
            confluence.append(f"✅ Order Block: {entry_ob.type}")
        elif entry_fvg:
            entry_zone_high = entry_fvg.gap_high
            entry_zone_low = entry_fvg.gap_low
            confluence.append(f"✅ FVG: {entry_fvg.type}")
        else:
            return None  # No entry zone

        if is_in_ote:
            confluence.append("✅ In OTE zone")

        if is_in_correct_zone:
            zone_name = "discount" if htf_bias == Direction.BULLISH else "premium"
            confluence.append(f"✅ In {zone_name}")

        # Calculate SL and TP
        if htf_bias == Direction.BULLISH:
            stop_loss = min(entry_zone_low, swing_low) - (current_price * 0.001)  # Below entry zone/swing low
            take_profit = swing_high  # Target: buy-side liquidity
        else:
            stop_loss = max(entry_zone_high, swing_high) + (current_price * 0.001)  # Above entry zone/swing high
            take_profit = swing_low  # Target: sell-side liquidity

        # Calculate R:R
        risk = abs(current_price - stop_loss)
        reward = abs(take_profit - current_price)
        rr_ratio = reward / risk if risk > 0 else 0

        if rr_ratio < 2:
            confluence.append(f"⚠️ R:R below 2 ({rr_ratio:.1f})")

        # Determine priority based on confluence count
        if len(confluence) >= 6 and rr_ratio >= 2:
            priority = AlertPriority.CRITICAL
        elif len(confluence) >= 4:
            priority = AlertPriority.HIGH
        else:
            priority = AlertPriority.MEDIUM

        return SetupAlert(
            type=AlertType.SETUP_ALERT,
            symbol=symbol,
            timeframe="Multi-TF",
            timestamp=datetime.utcnow(),
            priority=priority,
            message=f"ICT Setup: {htf_bias.value.upper()}",
            data={
                'confluence_count': len(confluence),
            },
            bias=htf_bias,
            entry_zone_high=entry_zone_high,
            entry_zone_low=entry_zone_low,
            stop_loss=stop_loss,
            take_profit=take_profit,
            rr_ratio=rr_ratio,
            confluence_factors=confluence,
        )


# Singleton instance
alert_conditions = AlertConditions()
