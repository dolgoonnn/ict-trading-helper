"""
Daily Trading Dashboard

Pre-market overview with bias, levels, news, and session info.
"""
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass

from config import PAIRS, Market, Timeframe
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    session_analyzer,
    Direction,
)
from journal import trade_journal


@dataclass
class PairBias:
    symbol: str
    bias: str
    confidence: str  # 'high', 'medium', 'low'
    key_levels: Dict
    notes: str


@dataclass
class DailyOverview:
    date: str
    day_of_week: str
    current_session: str
    is_trading_time: bool
    avoid_reason: str

    # Pair analysis
    pair_biases: List[PairBias]

    # Account status
    daily_pnl: float
    daily_trades: int
    trading_allowed: bool
    loss_limit_remaining: float

    # News events
    high_impact_news: List[Dict]

    # Session times
    next_session: str
    next_session_time: str


class DailyDashboard:
    """
    Generates daily trading dashboard with all relevant information
    """

    def __init__(self, account_balance: float = 1000):
        self.account_balance = account_balance
        self.daily_loss_limit = 0.03  # 3%

    def analyze_pair_bias(self, symbol: str, market: Market) -> PairBias:
        """Analyze bias for a single pair"""
        try:
            # Fetch 4H data for HTF bias
            df = fetcher.fetch(symbol, market, Timeframe.H4, limit=100)

            if df.empty:
                return PairBias(
                    symbol=symbol,
                    bias="unknown",
                    confidence="low",
                    key_levels={},
                    notes="Failed to fetch data"
                )

            # Market structure analysis
            ms = market_structure.analyze(df)
            bias = ms['bias'].value

            # Determine confidence
            if ms['latest_break'] and ms['latest_break'].type.value == 'choch':
                confidence = 'high'
            elif len(ms['swing_highs']) >= 3 and len(ms['swing_lows']) >= 3:
                confidence = 'medium'
            else:
                confidence = 'low'

            # Key levels
            key_levels = {}
            if ms['swing_highs']:
                key_levels['resistance'] = [sh.price for sh in ms['swing_highs'][-3:]]
            if ms['swing_lows']:
                key_levels['support'] = [sl.price for sl in ms['swing_lows'][-3:]]

            # Liquidity levels
            liq = liquidity_detector.analyze(df)
            if liq['nearest_buy_side']:
                key_levels['bsl'] = liq['nearest_buy_side'].price
            if liq['nearest_sell_side']:
                key_levels['ssl'] = liq['nearest_sell_side'].price

            # Notes
            notes = []
            if ms['latest_break']:
                notes.append(f"Recent {ms['latest_break'].type.value.upper()}")

            ob = order_block_detector.analyze(df)
            if ob['active_bullish']:
                notes.append(f"{len(ob['active_bullish'])} bullish OBs")
            if ob['active_bearish']:
                notes.append(f"{len(ob['active_bearish'])} bearish OBs")

            return PairBias(
                symbol=symbol,
                bias=bias,
                confidence=confidence,
                key_levels=key_levels,
                notes="; ".join(notes) if notes else "No notable patterns"
            )

        except Exception as e:
            return PairBias(
                symbol=symbol,
                bias="error",
                confidence="low",
                key_levels={},
                notes=str(e)
            )

    def get_account_status(self) -> Dict:
        """Get current account status from journal"""
        today = datetime.now().strftime('%Y-%m-%d')
        stats = trade_journal.get_daily_stats(today)

        if stats:
            daily_pnl = stats['pnl']
            daily_trades = stats['trades_taken']
        else:
            daily_pnl = 0
            daily_trades = 0

        # Calculate remaining loss allowance
        max_daily_loss = self.account_balance * self.daily_loss_limit
        loss_remaining = max_daily_loss + daily_pnl  # daily_pnl is negative if losing

        trading_allowed = loss_remaining > 0

        return {
            'daily_pnl': daily_pnl,
            'daily_trades': daily_trades,
            'trading_allowed': trading_allowed,
            'loss_limit_remaining': max(0, loss_remaining),
            'max_daily_loss': max_daily_loss
        }

    def generate_overview(self) -> DailyOverview:
        """Generate complete daily overview"""
        # Session info
        session_info = session_analyzer.get_session_summary()

        # Current session name
        active_sessions = [s.name for s in session_info['active_sessions']]
        current_session = active_sessions[0] if active_sessions else "No active session"

        # Next session
        next_session = ""
        next_session_time = ""
        if session_info['next_sessions']:
            first_pair = list(session_info['next_sessions'].keys())[0]
            next_info = session_info['next_sessions'][first_pair]
            next_session = next_info['session']
            hours = next_info['hours_until']
            next_session_time = f"in {hours:.1f}h"

        # Analyze all pairs
        pair_biases = []
        for pair in PAIRS:
            bias = self.analyze_pair_bias(pair.symbol, pair.market)
            pair_biases.append(bias)

        # Account status
        account = self.get_account_status()

        return DailyOverview(
            date=datetime.now().strftime('%Y-%m-%d'),
            day_of_week=session_info['day_of_week'],
            current_session=current_session,
            is_trading_time=session_info['is_trading_time'],
            avoid_reason=session_info.get('avoid_reason', ''),
            pair_biases=pair_biases,
            daily_pnl=account['daily_pnl'],
            daily_trades=account['daily_trades'],
            trading_allowed=account['trading_allowed'],
            loss_limit_remaining=account['loss_limit_remaining'],
            high_impact_news=[],  # Will be filled by economic calendar
            next_session=next_session,
            next_session_time=next_session_time
        )

    def print_dashboard(self, overview: DailyOverview = None):
        """Print formatted dashboard"""
        if overview is None:
            overview = self.generate_overview()

        print("\n" + "=" * 60)
        print(f"{'DAILY TRADING DASHBOARD':^60}")
        print("=" * 60)

        # Date & Time
        print(f"\n📅 {overview.date} ({overview.day_of_week})")
        print(f"🕐 Current Time: {datetime.now().strftime('%H:%M')} UTC")

        # Session Status
        print(f"\n{'SESSION STATUS':^60}")
        print("-" * 60)

        if overview.is_trading_time:
            print(f"🟢 ACTIVE: {overview.current_session}")
        else:
            print(f"🔴 NO ACTIVE SESSION")
            if overview.next_session:
                print(f"⏰ Next: {overview.next_session} ({overview.next_session_time})")

        if overview.avoid_reason:
            print(f"⚠️  {overview.avoid_reason}")

        # Account Status
        print(f"\n{'ACCOUNT STATUS':^60}")
        print("-" * 60)

        pnl_emoji = "🟢" if overview.daily_pnl >= 0 else "🔴"
        print(f"{pnl_emoji} Daily P&L: ${overview.daily_pnl:.2f}")
        print(f"📊 Trades Today: {overview.daily_trades}")

        if overview.trading_allowed:
            print(f"✅ Trading Allowed (${overview.loss_limit_remaining:.2f} loss limit remaining)")
        else:
            print(f"🛑 TRADING STOPPED - Daily loss limit reached")

        # Pair Biases
        print(f"\n{'PAIR ANALYSIS (4H)':^60}")
        print("-" * 60)

        for pb in overview.pair_biases:
            bias_emoji = "🟢" if pb.bias == "bullish" else "🔴" if pb.bias == "bearish" else "⚪"
            conf_stars = {"high": "★★★", "medium": "★★☆", "low": "★☆☆"}.get(pb.confidence, "?")

            print(f"\n{pb.symbol}")
            print(f"  {bias_emoji} Bias: {pb.bias.upper()} ({conf_stars})")

            if pb.key_levels.get('bsl'):
                print(f"  📈 BSL: {pb.key_levels['bsl']:.5f}")
            if pb.key_levels.get('ssl'):
                print(f"  📉 SSL: {pb.key_levels['ssl']:.5f}")

            if pb.notes:
                print(f"  📝 {pb.notes}")

        # High Impact News
        if overview.high_impact_news:
            print(f"\n{'HIGH IMPACT NEWS':^60}")
            print("-" * 60)
            for news in overview.high_impact_news:
                print(f"🔴 {news['time']} - {news['currency']} - {news['event']}")

        # Trading Reminders
        print(f"\n{'REMINDERS':^60}")
        print("-" * 60)
        print("✓ Check economic calendar for news")
        print("✓ Wait for kill zone")
        print("✓ Follow your checklist")
        print("✓ Max 1% risk per trade")

        print("\n" + "=" * 60 + "\n")


# Singleton
daily_dashboard = DailyDashboard()
