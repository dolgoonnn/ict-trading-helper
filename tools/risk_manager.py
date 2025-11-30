"""
Risk Management Tools

- Daily Loss Limiter: Stops trading after hitting daily loss limit
- Revenge Trade Blocker: Enforces cooldown after losses
"""
import sqlite3
from datetime import datetime, timedelta
from typing import Tuple, Optional, Dict
from dataclasses import dataclass
import json
import os

DATABASE_PATH = "data/trading.db"


@dataclass
class RiskState:
    """Current risk management state"""
    trading_allowed: bool
    daily_pnl: float
    daily_trades: int
    daily_losses: int
    consecutive_losses: int
    last_trade_time: Optional[datetime]
    cooldown_until: Optional[datetime]
    block_reason: str


class DailyLossLimiter:
    """
    Stops trading when daily loss limit is reached
    """

    def __init__(
        self,
        account_balance: float = 1000,
        daily_loss_percent: float = 3.0,
        db_path: str = DATABASE_PATH
    ):
        self.account_balance = account_balance
        self.daily_loss_limit = account_balance * (daily_loss_percent / 100)
        self.db_path = db_path

    def get_daily_stats(self) -> Dict:
        """Get today's trading statistics"""
        today = datetime.now().strftime('%Y-%m-%d')

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT
                    COUNT(*) as trades,
                    COALESCE(SUM(CASE WHEN status = 'loss' THEN 1 ELSE 0 END), 0) as losses,
                    COALESCE(SUM(pnl), 0) as pnl
                FROM journal
                WHERE date = ? AND status != 'open'
            """, (today,))

            row = cursor.fetchone()
            conn.close()

            return {
                'trades': row[0] or 0,
                'losses': row[1] or 0,
                'pnl': row[2] or 0
            }
        except:
            return {'trades': 0, 'losses': 0, 'pnl': 0}

    def is_trading_allowed(self) -> Tuple[bool, str]:
        """
        Check if trading is allowed based on daily loss limit

        Returns: (allowed, reason)
        """
        stats = self.get_daily_stats()

        # Check if loss limit exceeded
        if stats['pnl'] <= -self.daily_loss_limit:
            return False, f"Daily loss limit reached (${stats['pnl']:.2f} / -${self.daily_loss_limit:.2f})"

        # Warning if close to limit
        if stats['pnl'] <= -self.daily_loss_limit * 0.7:
            remaining = self.daily_loss_limit + stats['pnl']
            return True, f"⚠️ Warning: Only ${remaining:.2f} remaining before daily limit"

        return True, "Trading allowed"

    def get_remaining_risk(self) -> float:
        """Get remaining daily risk allowance"""
        stats = self.get_daily_stats()
        return max(0, self.daily_loss_limit + stats['pnl'])

    def update_balance(self, new_balance: float):
        """Update account balance (recalculates limits)"""
        self.account_balance = new_balance
        self.daily_loss_limit = new_balance * 0.03  # 3%


class RevengeTradeBlocker:
    """
    Prevents revenge trading by enforcing cooldown after losses
    """

    def __init__(
        self,
        cooldown_minutes: int = 30,
        max_consecutive_losses: int = 3,
        extended_cooldown_minutes: int = 120,
        db_path: str = DATABASE_PATH
    ):
        self.cooldown_minutes = cooldown_minutes
        self.max_consecutive_losses = max_consecutive_losses
        self.extended_cooldown = extended_cooldown_minutes
        self.db_path = db_path
        self.state_file = "data/risk_state.json"

        self._load_state()

    def _load_state(self):
        """Load persisted state"""
        try:
            if os.path.exists(self.state_file):
                with open(self.state_file, 'r') as f:
                    self.state = json.load(f)
            else:
                self.state = {
                    'consecutive_losses': 0,
                    'cooldown_until': None,
                    'last_loss_time': None
                }
        except:
            self.state = {
                'consecutive_losses': 0,
                'cooldown_until': None,
                'last_loss_time': None
            }

    def _save_state(self):
        """Persist state"""
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        with open(self.state_file, 'w') as f:
            json.dump(self.state, f)

    def record_trade_result(self, is_win: bool):
        """Record trade result and update state"""
        if is_win:
            # Reset consecutive losses on win
            self.state['consecutive_losses'] = 0
            self.state['cooldown_until'] = None
        else:
            # Increment consecutive losses
            self.state['consecutive_losses'] += 1
            self.state['last_loss_time'] = datetime.now().isoformat()

            # Set cooldown
            if self.state['consecutive_losses'] >= self.max_consecutive_losses:
                # Extended cooldown after max consecutive losses
                cooldown = self.extended_cooldown
            else:
                cooldown = self.cooldown_minutes

            cooldown_until = datetime.now() + timedelta(minutes=cooldown)
            self.state['cooldown_until'] = cooldown_until.isoformat()

        self._save_state()

    def is_trading_allowed(self) -> Tuple[bool, str]:
        """
        Check if trading is allowed based on revenge trade rules

        Returns: (allowed, reason)
        """
        # Check cooldown
        if self.state['cooldown_until']:
            cooldown_until = datetime.fromisoformat(self.state['cooldown_until'])
            if datetime.now() < cooldown_until:
                remaining = (cooldown_until - datetime.now()).seconds // 60
                return False, f"Cooldown active: {remaining} minutes remaining"

        # Check consecutive losses
        if self.state['consecutive_losses'] >= self.max_consecutive_losses:
            return False, f"Max consecutive losses reached ({self.max_consecutive_losses}). Take a break."

        # Warning if close to limit
        if self.state['consecutive_losses'] == self.max_consecutive_losses - 1:
            return True, f"⚠️ Warning: {self.state['consecutive_losses']} consecutive losses"

        return True, "Trading allowed"

    def reset(self):
        """Reset state (use after taking a proper break)"""
        self.state = {
            'consecutive_losses': 0,
            'cooldown_until': None,
            'last_loss_time': None
        }
        self._save_state()

    def get_status(self) -> Dict:
        """Get current status"""
        return {
            'consecutive_losses': self.state['consecutive_losses'],
            'cooldown_active': self.state['cooldown_until'] is not None and
                               datetime.now() < datetime.fromisoformat(self.state['cooldown_until']),
            'cooldown_until': self.state['cooldown_until']
        }


class RiskManager:
    """
    Combined risk management that checks all rules
    """

    def __init__(self, account_balance: float = 1000):
        self.loss_limiter = DailyLossLimiter(account_balance)
        self.revenge_blocker = RevengeTradeBlocker()

    def can_trade(self) -> RiskState:
        """
        Check all risk rules and return comprehensive state
        """
        # Get stats
        stats = self.loss_limiter.get_daily_stats()

        # Check daily loss limit
        loss_allowed, loss_reason = self.loss_limiter.is_trading_allowed()

        # Check revenge trading
        revenge_allowed, revenge_reason = self.revenge_blocker.is_trading_allowed()

        # Determine if trading is allowed
        trading_allowed = loss_allowed and revenge_allowed

        # Determine block reason
        if not trading_allowed:
            if not loss_allowed:
                block_reason = loss_reason
            else:
                block_reason = revenge_reason
        else:
            block_reason = ""

        # Get cooldown info
        cooldown_until = None
        if self.revenge_blocker.state['cooldown_until']:
            cooldown_dt = datetime.fromisoformat(self.revenge_blocker.state['cooldown_until'])
            if datetime.now() < cooldown_dt:
                cooldown_until = cooldown_dt

        return RiskState(
            trading_allowed=trading_allowed,
            daily_pnl=stats['pnl'],
            daily_trades=stats['trades'],
            daily_losses=stats['losses'],
            consecutive_losses=self.revenge_blocker.state['consecutive_losses'],
            last_trade_time=None,  # Would need to track this
            cooldown_until=cooldown_until,
            block_reason=block_reason
        )

    def record_trade(self, pnl: float):
        """Record a completed trade"""
        is_win = pnl > 0
        self.revenge_blocker.record_trade_result(is_win)

    def print_status(self):
        """Print current risk status"""
        state = self.can_trade()

        print("\n" + "=" * 50)
        print(f"{'RISK MANAGER STATUS':^50}")
        print("=" * 50)

        # Trading Status
        if state.trading_allowed:
            print(f"\n🟢 TRADING ALLOWED")
        else:
            print(f"\n🔴 TRADING BLOCKED")
            print(f"   Reason: {state.block_reason}")

        # Daily Stats
        print(f"\n{'Daily Statistics':^50}")
        print("-" * 50)
        pnl_emoji = "🟢" if state.daily_pnl >= 0 else "🔴"
        print(f"  P&L Today: {pnl_emoji} ${state.daily_pnl:.2f}")
        print(f"  Trades: {state.daily_trades}")
        print(f"  Losses: {state.daily_losses}")
        print(f"  Remaining Risk: ${self.loss_limiter.get_remaining_risk():.2f}")

        # Streak
        print(f"\n{'Psychology Check':^50}")
        print("-" * 50)
        if state.consecutive_losses > 0:
            print(f"  ⚠️  Consecutive Losses: {state.consecutive_losses}")
        else:
            print(f"  ✅ No consecutive losses")

        if state.cooldown_until:
            remaining = (state.cooldown_until - datetime.now()).seconds // 60
            print(f"  ⏰ Cooldown: {remaining} minutes remaining")

        print("\n" + "=" * 50 + "\n")


# Singletons
loss_limiter = DailyLossLimiter()
revenge_blocker = RevengeTradeBlocker()
risk_manager = RiskManager()
