"""
Position Management for Paper Trading Bot
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import json


class PositionStatus(Enum):
    OPEN = "open"
    CLOSED_TP = "closed_tp"
    CLOSED_SL = "closed_sl"
    CLOSED_MANUAL = "closed_manual"


@dataclass
class Position:
    """Represents a paper trading position"""
    id: int
    symbol: str
    direction: str  # 'long' or 'short'
    entry_price: float
    stop_loss: float
    take_profit: float
    size: float  # Position size in quote currency
    entry_time: datetime = field(default_factory=datetime.utcnow)
    status: PositionStatus = PositionStatus.OPEN
    exit_price: Optional[float] = None
    exit_time: Optional[datetime] = None
    pnl: float = 0.0
    pnl_percent: float = 0.0
    pnl_r: float = 0.0  # P&L in R multiples
    signal_score: int = 0  # Signal confluence score
    entry_reason: str = ""  # ICT setup type

    def calculate_risk(self) -> float:
        """Calculate risk per trade"""
        return abs(self.entry_price - self.stop_loss) * (self.size / self.entry_price)

    def calculate_reward(self) -> float:
        """Calculate potential reward"""
        return abs(self.take_profit - self.entry_price) * (self.size / self.entry_price)

    def get_rr_ratio(self) -> float:
        """Get risk-reward ratio"""
        risk = abs(self.entry_price - self.stop_loss)
        reward = abs(self.take_profit - self.entry_price)
        return reward / risk if risk > 0 else 0

    def check_exit(self, high: float, low: float, close: float) -> bool:
        """
        Check if position should be closed based on price action

        Returns True if position was closed
        """
        if self.status != PositionStatus.OPEN:
            return False

        if self.direction == 'long':
            # Check stop loss (price went below SL)
            if low <= self.stop_loss:
                self._close(self.stop_loss, PositionStatus.CLOSED_SL)
                return True
            # Check take profit (price reached TP)
            if high >= self.take_profit:
                self._close(self.take_profit, PositionStatus.CLOSED_TP)
                return True
        else:  # short
            # Check stop loss (price went above SL)
            if high >= self.stop_loss:
                self._close(self.stop_loss, PositionStatus.CLOSED_SL)
                return True
            # Check take profit (price reached TP)
            if low <= self.take_profit:
                self._close(self.take_profit, PositionStatus.CLOSED_TP)
                return True

        return False

    def _close(self, exit_price: float, status: PositionStatus):
        """Close the position"""
        self.exit_price = exit_price
        self.exit_time = datetime.utcnow()
        self.status = status

        # Calculate P&L
        if self.direction == 'long':
            price_change = exit_price - self.entry_price
        else:
            price_change = self.entry_price - exit_price

        self.pnl = price_change * (self.size / self.entry_price)
        self.pnl_percent = (price_change / self.entry_price) * 100

        # Calculate R multiple
        risk = abs(self.entry_price - self.stop_loss)
        if risk > 0:
            self.pnl_r = price_change / risk

    def close_manual(self, exit_price: float):
        """Manually close position"""
        self._close(exit_price, PositionStatus.CLOSED_MANUAL)

    def get_unrealized_pnl(self, current_price: float) -> float:
        """Calculate unrealized P&L"""
        if self.status != PositionStatus.OPEN:
            return self.pnl

        if self.direction == 'long':
            price_change = current_price - self.entry_price
        else:
            price_change = self.entry_price - current_price

        return price_change * (self.size / self.entry_price)

    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'symbol': self.symbol,
            'direction': self.direction,
            'entry_price': self.entry_price,
            'stop_loss': self.stop_loss,
            'take_profit': self.take_profit,
            'size': self.size,
            'entry_time': self.entry_time.isoformat(),
            'status': self.status.value,
            'exit_price': self.exit_price,
            'exit_time': self.exit_time.isoformat() if self.exit_time else None,
            'pnl': self.pnl,
            'pnl_percent': self.pnl_percent,
            'pnl_r': self.pnl_r,
            'signal_score': self.signal_score,
            'entry_reason': self.entry_reason,
            'rr_ratio': self.get_rr_ratio(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Position':
        """Create from dictionary"""
        pos = cls(
            id=data['id'],
            symbol=data['symbol'],
            direction=data['direction'],
            entry_price=data['entry_price'],
            stop_loss=data['stop_loss'],
            take_profit=data['take_profit'],
            size=data['size'],
            entry_time=datetime.fromisoformat(data['entry_time']),
            status=PositionStatus(data['status']),
            signal_score=data.get('signal_score', 0),
            entry_reason=data.get('entry_reason', ''),
        )
        if data.get('exit_price'):
            pos.exit_price = data['exit_price']
        if data.get('exit_time'):
            pos.exit_time = datetime.fromisoformat(data['exit_time'])
        pos.pnl = data.get('pnl', 0)
        pos.pnl_percent = data.get('pnl_percent', 0)
        pos.pnl_r = data.get('pnl_r', 0)
        return pos
