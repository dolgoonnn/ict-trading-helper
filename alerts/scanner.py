"""
Multi-Pair Scanner

Scans multiple pairs across timeframes and generates alerts.
"""
import asyncio
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, field
import logging

from config import (
    PAIRS,
    SCAN_INTERVAL,
    ALERT_COOLDOWN,
    PairConfig,
    Timeframe,
)
from data import fetcher, storage
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
    session_analyzer,
    Direction,
)
from .conditions import (
    Alert,
    AlertType,
    AlertConditions,
    alert_conditions,
)

logger = logging.getLogger(__name__)


@dataclass
class PairAnalysis:
    """Complete analysis for a single pair"""
    symbol: str
    timeframe: str
    timestamp: datetime

    # Market Structure
    bias: Direction = Direction.BULLISH
    swing_highs: List = field(default_factory=list)
    swing_lows: List = field(default_factory=list)
    latest_break: Optional[any] = None

    # Order Blocks
    active_bullish_obs: List = field(default_factory=list)
    active_bearish_obs: List = field(default_factory=list)
    price_at_ob: Optional[any] = None

    # FVGs
    active_bullish_fvgs: List = field(default_factory=list)
    active_bearish_fvgs: List = field(default_factory=list)
    price_in_fvg: Optional[any] = None

    # Liquidity
    buy_side_levels: List = field(default_factory=list)
    sell_side_levels: List = field(default_factory=list)
    recent_sweeps: List = field(default_factory=list)

    # Fibonacci
    is_in_ote: bool = False
    is_premium: bool = False
    is_discount: bool = False
    equilibrium: float = 0

    # Current price
    current_price: float = 0


class Scanner:
    """
    Scans configured pairs for ICT setups and generates alerts
    """

    def __init__(self, pairs: List[PairConfig] = None):
        self.pairs = pairs or PAIRS
        self.alert_conditions = alert_conditions
        self.last_alerts: Dict[str, datetime] = {}  # Track cooldowns
        self.seen_events: Set[str] = set()  # Track already-alerted events

    def _get_alert_key(self, symbol: str, alert_type: AlertType, extra: str = "") -> str:
        """Generate unique key for alert cooldown tracking"""
        return f"{symbol}:{alert_type.value}:{extra}"

    def _is_on_cooldown(self, key: str) -> bool:
        """Check if alert is on cooldown"""
        if key not in self.last_alerts:
            return False
        elapsed = (datetime.utcnow() - self.last_alerts[key]).total_seconds()
        return elapsed < ALERT_COOLDOWN

    def _mark_alerted(self, key: str):
        """Mark alert as sent"""
        self.last_alerts[key] = datetime.utcnow()

    def _create_event_id(self, symbol: str, event_type: str, timestamp: datetime) -> str:
        """Create unique ID for an event to prevent duplicate alerts"""
        return f"{symbol}:{event_type}:{timestamp.isoformat()}"

    def analyze_pair(
        self,
        pair: PairConfig,
        timeframe: Timeframe
    ) -> Optional[PairAnalysis]:
        """
        Perform complete ICT analysis on a single pair/timeframe

        Returns PairAnalysis object with all detected elements
        """
        try:
            # Fetch data
            df = fetcher.fetch(pair.symbol, pair.market, timeframe)

            if df.empty or len(df) < 50:
                logger.warning(f"Insufficient data for {pair.symbol} {timeframe.value}")
                return None

            # Market Structure Analysis
            ms_result = market_structure.analyze(df)

            # Order Block Analysis
            ob_result = order_block_detector.analyze(df)

            # FVG Analysis
            fvg_result = fvg_detector.analyze(df)

            # Liquidity Analysis
            liq_result = liquidity_detector.analyze(df)

            # Fibonacci Analysis
            fib_result = fibonacci_analyzer.analyze_with_swings(
                df,
                ms_result['swing_highs'],
                ms_result['swing_lows'],
                ms_result['bias']
            )

            return PairAnalysis(
                symbol=pair.symbol,
                timeframe=timeframe.value,
                timestamp=datetime.utcnow(),
                bias=ms_result['bias'],
                swing_highs=ms_result['swing_highs'],
                swing_lows=ms_result['swing_lows'],
                latest_break=ms_result['latest_break'],
                active_bullish_obs=ob_result['active_bullish'],
                active_bearish_obs=ob_result['active_bearish'],
                price_at_ob=ob_result['price_at_ob'],
                active_bullish_fvgs=fvg_result['active_bullish'],
                active_bearish_fvgs=fvg_result['active_bearish'],
                price_in_fvg=fvg_result['price_in_fvg'],
                buy_side_levels=liq_result['buy_side_levels'],
                sell_side_levels=liq_result['sell_side_levels'],
                recent_sweeps=liq_result['recent_sweeps'],
                is_in_ote=fib_result.get('in_ote', False),
                is_premium=fib_result.get('is_premium', False),
                is_discount=fib_result.get('is_discount', False),
                equilibrium=fib_result.get('equilibrium', 0),
                current_price=df.iloc[-1]['close']
            )

        except Exception as e:
            logger.error(f"Error analyzing {pair.symbol}: {e}")
            return None

    def generate_alerts(
        self,
        htf_analysis: PairAnalysis,
        ltf_analysis: PairAnalysis
    ) -> List[Alert]:
        """
        Generate alerts based on HTF and LTF analysis

        Combines data from both timeframes to find high-probability setups
        """
        alerts = []
        symbol = htf_analysis.symbol

        # Check for CHoCH on LTF
        if ltf_analysis.latest_break:
            alert_key = self._get_alert_key(
                symbol,
                AlertType.CHOCH,
                ltf_analysis.latest_break.timestamp.isoformat()
            )

            if not self._is_on_cooldown(alert_key):
                choch_alert = self.alert_conditions.check_choch(
                    symbol,
                    ltf_analysis.timeframe,
                    ltf_analysis.latest_break
                )
                if choch_alert:
                    alerts.append(choch_alert)
                    self._mark_alerted(alert_key)

                bos_alert = self.alert_conditions.check_bos(
                    symbol,
                    ltf_analysis.timeframe,
                    ltf_analysis.latest_break
                )
                if bos_alert:
                    alerts.append(bos_alert)

        # Check for recent liquidity sweeps
        for sweep in ltf_analysis.recent_sweeps:
            event_id = self._create_event_id(symbol, 'sweep', sweep.timestamp)
            if event_id not in self.seen_events:
                sweep_alert = self.alert_conditions.check_liquidity_sweep(
                    symbol,
                    ltf_analysis.timeframe,
                    sweep
                )
                if sweep_alert:
                    alerts.append(sweep_alert)
                    self.seen_events.add(event_id)

        # Check for full ICT setup
        liquidity_swept = len(ltf_analysis.recent_sweeps) > 0

        # Determine entry zone based on bias
        entry_ob = None
        entry_fvg = None

        if htf_analysis.bias == Direction.BULLISH:
            # For longs, look for bullish OB/FVG
            if ltf_analysis.active_bullish_obs:
                entry_ob = ltf_analysis.active_bullish_obs[0]
            if ltf_analysis.active_bullish_fvgs:
                entry_fvg = ltf_analysis.active_bullish_fvgs[0]
            is_correct_zone = ltf_analysis.is_discount
        else:
            # For shorts, look for bearish OB/FVG
            if ltf_analysis.active_bearish_obs:
                entry_ob = ltf_analysis.active_bearish_obs[0]
            if ltf_analysis.active_bearish_fvgs:
                entry_fvg = ltf_analysis.active_bearish_fvgs[0]
            is_correct_zone = ltf_analysis.is_premium

        # Get swing levels for SL/TP calculation
        swing_high = htf_analysis.swing_highs[-1].price if htf_analysis.swing_highs else ltf_analysis.current_price * 1.01
        swing_low = htf_analysis.swing_lows[-1].price if htf_analysis.swing_lows else ltf_analysis.current_price * 0.99

        setup_alert = self.alert_conditions.check_full_setup(
            symbol=symbol,
            htf_bias=htf_analysis.bias,
            ltf_choch=ltf_analysis.latest_break,
            liquidity_swept=liquidity_swept,
            entry_ob=entry_ob,
            entry_fvg=entry_fvg,
            is_in_ote=ltf_analysis.is_in_ote,
            is_in_correct_zone=is_correct_zone,
            current_price=ltf_analysis.current_price,
            swing_high=swing_high,
            swing_low=swing_low,
        )

        if setup_alert:
            alert_key = self._get_alert_key(symbol, AlertType.SETUP_ALERT)
            if not self._is_on_cooldown(alert_key):
                alerts.append(setup_alert)
                self._mark_alerted(alert_key)

        return alerts

    async def scan_all_pairs(self) -> List[Alert]:
        """
        Scan all configured pairs and generate alerts
        """
        all_alerts = []

        # Check if we're in a kill zone
        session_info = session_analyzer.get_session_summary()

        if session_info['is_avoid_time']:
            logger.info(f"Avoiding trading: {session_info['avoid_reason']}")
            return []

        for pair in self.pairs:
            # Check if this pair is in an active kill zone
            is_kz, active_kz = session_analyzer.is_in_kill_zone(pair.symbol)

            if not is_kz:
                logger.debug(f"{pair.symbol} not in kill zone, skipping")
                continue

            logger.info(f"Scanning {pair.symbol} ({active_kz.name})")

            # Analyze HTF (4H)
            htf_analysis = self.analyze_pair(pair, pair.htf)
            if htf_analysis is None:
                continue

            # Analyze LTF (15m)
            ltf_analysis = self.analyze_pair(pair, pair.ltf)
            if ltf_analysis is None:
                continue

            # Generate alerts
            alerts = self.generate_alerts(htf_analysis, ltf_analysis)
            all_alerts.extend(alerts)

            # Small delay between pairs to avoid rate limiting
            await asyncio.sleep(0.5)

        return all_alerts

    async def run_continuous(self, callback=None):
        """
        Run scanner continuously

        Args:
            callback: Async function to call with alerts
        """
        logger.info("Starting continuous scanner...")

        while True:
            try:
                alerts = await self.scan_all_pairs()

                if alerts and callback:
                    await callback(alerts)

                # Wait for next scan
                await asyncio.sleep(SCAN_INTERVAL)

            except Exception as e:
                logger.error(f"Scanner error: {e}")
                await asyncio.sleep(30)  # Wait before retrying


# Singleton instance
scanner = Scanner()
