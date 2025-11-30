"""
Trading Sessions / Kill Zones

Identifies optimal trading times based on ICT methodology.
"""
from datetime import datetime, time, timedelta
from typing import List, Optional, Tuple
from dataclasses import dataclass
import pytz

from config.settings import KILL_ZONES, KillZone


@dataclass
class ActiveSession:
    name: str
    start: datetime
    end: datetime
    pairs: List[str]
    is_active: bool
    minutes_remaining: int


class SessionAnalyzer:
    """
    Analyzes trading sessions and kill zones

    Kill zones are high-probability trading windows where
    institutional activity is highest.
    """

    def __init__(self, timezone: str = 'UTC'):
        self.tz = pytz.timezone(timezone)
        self.utc = pytz.UTC

    def get_current_utc(self) -> datetime:
        """Get current UTC time"""
        return datetime.now(self.utc)

    def is_in_kill_zone(
        self,
        symbol: str,
        current_time: Optional[datetime] = None
    ) -> Tuple[bool, Optional[KillZone]]:
        """
        Check if current time is within a kill zone for the symbol

        Returns: (is_in_kill_zone, active_kill_zone)
        """
        if current_time is None:
            current_time = self.get_current_utc()

        current_hour = current_time.hour

        for kz in KILL_ZONES:
            if symbol in kz.pairs or symbol.replace('/', '') in [p.replace('/', '') for p in kz.pairs]:
                if kz.start_hour <= current_hour < kz.end_hour:
                    return True, kz

        return False, None

    def get_active_sessions(
        self,
        current_time: Optional[datetime] = None
    ) -> List[ActiveSession]:
        """
        Get all currently active kill zones
        """
        if current_time is None:
            current_time = self.get_current_utc()

        current_hour = current_time.hour
        active = []

        for kz in KILL_ZONES:
            is_active = kz.start_hour <= current_hour < kz.end_hour

            # Calculate session times for today
            session_start = current_time.replace(
                hour=kz.start_hour, minute=0, second=0, microsecond=0
            )
            session_end = current_time.replace(
                hour=kz.end_hour, minute=0, second=0, microsecond=0
            )

            if is_active:
                minutes_remaining = int((session_end - current_time).total_seconds() / 60)
            else:
                minutes_remaining = 0

            active.append(ActiveSession(
                name=kz.name,
                start=session_start,
                end=session_end,
                pairs=kz.pairs,
                is_active=is_active,
                minutes_remaining=max(0, minutes_remaining)
            ))

        return active

    def get_next_kill_zone(
        self,
        symbol: str,
        current_time: Optional[datetime] = None
    ) -> Optional[Tuple[KillZone, datetime]]:
        """
        Get the next upcoming kill zone for a symbol

        Returns: (kill_zone, start_time) or None
        """
        if current_time is None:
            current_time = self.get_current_utc()

        current_hour = current_time.hour
        upcoming = []

        for kz in KILL_ZONES:
            if symbol in kz.pairs or symbol.replace('/', '') in [p.replace('/', '') for p in kz.pairs]:
                if kz.start_hour > current_hour:
                    # Today's session
                    start_time = current_time.replace(
                        hour=kz.start_hour, minute=0, second=0, microsecond=0
                    )
                else:
                    # Tomorrow's session
                    tomorrow = current_time + timedelta(days=1)
                    start_time = tomorrow.replace(
                        hour=kz.start_hour, minute=0, second=0, microsecond=0
                    )
                upcoming.append((kz, start_time))

        if upcoming:
            # Return the soonest
            upcoming.sort(key=lambda x: x[1])
            return upcoming[0]

        return None

    def is_avoid_time(self, current_time: Optional[datetime] = None) -> Tuple[bool, str]:
        """
        Check if current time should be avoided for trading

        Avoid times:
        - Friday after 16:00 UTC (position squaring)
        - Sunday before 22:00 UTC (low liquidity)
        - Major news events (not implemented here)
        """
        if current_time is None:
            current_time = self.get_current_utc()

        weekday = current_time.weekday()  # Monday = 0, Sunday = 6
        hour = current_time.hour

        # Friday after 16:00 UTC
        if weekday == 4 and hour >= 16:
            return True, "Friday close - position squaring"

        # Saturday
        if weekday == 5:
            return True, "Weekend - markets closed"

        # Sunday before 22:00 UTC
        if weekday == 6:
            if hour < 22:
                return True, "Weekend - low liquidity"

        return False, ""

    def get_session_summary(
        self,
        current_time: Optional[datetime] = None
    ) -> dict:
        """
        Get complete session summary

        Returns:
            - current_time: Current UTC time
            - active_sessions: List of active kill zones
            - is_trading_time: Whether it's a good time to trade
            - avoid_reason: Reason to avoid if applicable
            - next_sessions: Upcoming kill zones
        """
        if current_time is None:
            current_time = self.get_current_utc()

        active = self.get_active_sessions(current_time)
        is_avoid, avoid_reason = self.is_avoid_time(current_time)

        active_kzs = [s for s in active if s.is_active]
        is_trading_time = len(active_kzs) > 0 and not is_avoid

        # Get next sessions for each major pair type
        next_sessions = {}
        for symbol in ['EUR/USD', 'GBP/USD', 'BTC/USDT', 'ETH/USDT']:
            next_kz = self.get_next_kill_zone(symbol, current_time)
            if next_kz:
                kz, start = next_kz
                next_sessions[symbol] = {
                    'session': kz.name,
                    'starts_at': start,
                    'hours_until': (start - current_time).total_seconds() / 3600
                }

        return {
            'current_time': current_time,
            'active_sessions': active_kzs,
            'is_trading_time': is_trading_time,
            'is_avoid_time': is_avoid,
            'avoid_reason': avoid_reason,
            'next_sessions': next_sessions,
            'day_of_week': current_time.strftime('%A')
        }


# Singleton instance
session_analyzer = SessionAnalyzer()
