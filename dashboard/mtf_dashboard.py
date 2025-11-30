"""
Multi-Timeframe Dashboard

See HTF and LTF analysis side-by-side for all pairs.
"""
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, field

from config import PAIRS, Market, Timeframe, PairConfig
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
    session_analyzer,
    Direction,
    StructureType,
)


@dataclass
class TimeframeAnalysis:
    """Analysis for a single timeframe"""
    timeframe: str
    bias: str
    bias_confidence: str
    latest_structure: Optional[str]  # BOS or CHoCH
    active_obs: int
    active_fvgs: int
    in_ote: bool
    zone: str  # 'premium', 'discount', or 'equilibrium'
    nearest_liquidity: Dict


@dataclass
class PairMTFAnalysis:
    """Complete multi-timeframe analysis for a pair"""
    symbol: str
    market: str
    timestamp: datetime
    htf: TimeframeAnalysis
    ltf: TimeframeAnalysis
    alignment: str  # 'aligned', 'conflicting', 'neutral'
    trade_direction: Optional[str]  # 'long', 'short', or None
    setup_quality: int  # 0-5
    notes: List[str]


class MTFDashboard:
    """
    Multi-timeframe dashboard for analyzing all pairs
    """

    def __init__(self, pairs: List[PairConfig] = None):
        self.pairs = pairs or PAIRS

    def analyze_timeframe(
        self,
        symbol: str,
        market: Market,
        timeframe: Timeframe
    ) -> Optional[TimeframeAnalysis]:
        """Analyze a single pair/timeframe"""
        try:
            df = fetcher.fetch(symbol, market, timeframe, limit=150)
            if df.empty:
                return None

            # Market structure
            ms = market_structure.analyze(df)

            # Determine bias confidence
            if ms['latest_break'] and ms['latest_break'].type == StructureType.CHOCH:
                confidence = 'high'
                latest_structure = 'CHoCH'
            elif ms['latest_break'] and ms['latest_break'].type == StructureType.BOS:
                confidence = 'medium'
                latest_structure = 'BOS'
            else:
                confidence = 'low'
                latest_structure = None

            # Order blocks and FVGs
            ob = order_block_detector.analyze(df)
            fvg = fvg_detector.analyze(df)

            # Liquidity
            liq = liquidity_detector.analyze(df)

            # Fibonacci
            fib = fibonacci_analyzer.analyze_with_swings(
                df, ms['swing_highs'], ms['swing_lows'], ms['bias']
            )

            # Determine zone
            if fib.get('is_premium'):
                zone = 'premium'
            elif fib.get('is_discount'):
                zone = 'discount'
            else:
                zone = 'equilibrium'

            # Nearest liquidity
            nearest_liq = {}
            if liq['nearest_buy_side']:
                nearest_liq['bsl'] = liq['nearest_buy_side'].price
            if liq['nearest_sell_side']:
                nearest_liq['ssl'] = liq['nearest_sell_side'].price

            return TimeframeAnalysis(
                timeframe=timeframe.value,
                bias=ms['bias'].value,
                bias_confidence=confidence,
                latest_structure=latest_structure,
                active_obs=len(ob['active_bullish']) + len(ob['active_bearish']),
                active_fvgs=len(fvg['active_bullish']) + len(fvg['active_bearish']),
                in_ote=fib.get('in_ote', False),
                zone=zone,
                nearest_liquidity=nearest_liq
            )

        except Exception as e:
            print(f"Error analyzing {symbol} {timeframe.value}: {e}")
            return None

    def analyze_pair(self, pair: PairConfig) -> Optional[PairMTFAnalysis]:
        """Complete MTF analysis for a single pair"""
        htf = self.analyze_timeframe(pair.symbol, pair.market, pair.htf)
        ltf = self.analyze_timeframe(pair.symbol, pair.market, pair.ltf)

        if not htf or not ltf:
            return None

        # Determine alignment
        if htf.bias == ltf.bias:
            alignment = 'aligned'
        elif htf.bias_confidence == 'low' or ltf.bias_confidence == 'low':
            alignment = 'neutral'
        else:
            alignment = 'conflicting'

        # Determine trade direction
        trade_direction = None
        notes = []

        if alignment == 'aligned':
            if htf.bias == 'bullish':
                trade_direction = 'long'
                notes.append("✅ HTF & LTF aligned bullish")
            else:
                trade_direction = 'short'
                notes.append("✅ HTF & LTF aligned bearish")

        # Calculate setup quality (0-5)
        quality = 0

        # HTF bias clear
        if htf.bias_confidence in ['high', 'medium']:
            quality += 1
            notes.append("✅ HTF bias clear")

        # LTF CHoCH
        if ltf.latest_structure == 'CHoCH':
            quality += 1
            notes.append("✅ LTF CHoCH present")

        # In correct zone
        if trade_direction == 'long' and ltf.zone == 'discount':
            quality += 1
            notes.append("✅ Price in discount")
        elif trade_direction == 'short' and ltf.zone == 'premium':
            quality += 1
            notes.append("✅ Price in premium")

        # OTE
        if ltf.in_ote:
            quality += 1
            notes.append("✅ In OTE zone")

        # Entry zones available
        if ltf.active_obs > 0 or ltf.active_fvgs > 0:
            quality += 1
            notes.append(f"✅ Entry zones: {ltf.active_obs} OBs, {ltf.active_fvgs} FVGs")

        return PairMTFAnalysis(
            symbol=pair.symbol,
            market=pair.market.value,
            timestamp=datetime.utcnow(),
            htf=htf,
            ltf=ltf,
            alignment=alignment,
            trade_direction=trade_direction,
            setup_quality=quality,
            notes=notes
        )

    def analyze_all_pairs(self) -> List[PairMTFAnalysis]:
        """Analyze all configured pairs"""
        results = []
        for pair in self.pairs:
            analysis = self.analyze_pair(pair)
            if analysis:
                results.append(analysis)
        return results

    def print_dashboard(self):
        """Print formatted MTF dashboard"""
        print("\n" + "=" * 80)
        print(f"{'MULTI-TIMEFRAME DASHBOARD':^80}")
        print(f"{datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC")
        print("=" * 80)

        # Session info
        session = session_analyzer.get_session_summary()
        active = [s.name for s in session['active_sessions']]
        print(f"\n📍 Active Sessions: {', '.join(active) if active else 'None'}")

        if session['is_avoid_time']:
            print(f"⚠️  {session['avoid_reason']}")

        # Analyze all pairs
        analyses = self.analyze_all_pairs()

        if not analyses:
            print("\n❌ No data available")
            return

        # Sort by setup quality
        analyses.sort(key=lambda x: x.setup_quality, reverse=True)

        for analysis in analyses:
            self._print_pair_analysis(analysis)

        # Summary
        print("\n" + "=" * 80)
        print(f"{'SUMMARY':^80}")
        print("-" * 80)

        high_quality = [a for a in analyses if a.setup_quality >= 4]
        if high_quality:
            print(f"🎯 High Quality Setups ({len(high_quality)}):")
            for a in high_quality:
                direction = a.trade_direction.upper() if a.trade_direction else "WAIT"
                print(f"   {a.symbol}: {direction} (Quality: {a.setup_quality}/5)")
        else:
            print("   No high-quality setups currently")

        print("=" * 80 + "\n")

    def _print_pair_analysis(self, analysis: PairMTFAnalysis):
        """Print single pair analysis"""
        # Quality indicator
        quality_bar = "█" * analysis.setup_quality + "░" * (5 - analysis.setup_quality)
        quality_color = "🟢" if analysis.setup_quality >= 4 else "🟡" if analysis.setup_quality >= 2 else "🔴"

        print(f"\n{'─' * 80}")
        print(f"📊 {analysis.symbol} ({analysis.market.upper()})")
        print(f"   Quality: {quality_color} [{quality_bar}] {analysis.setup_quality}/5")

        # Alignment
        align_emoji = {"aligned": "✅", "conflicting": "❌", "neutral": "⚪"}
        print(f"   Alignment: {align_emoji.get(analysis.alignment, '?')} {analysis.alignment.upper()}")

        # Trade direction
        if analysis.trade_direction:
            dir_emoji = "🟢 LONG" if analysis.trade_direction == 'long' else "🔴 SHORT"
            print(f"   Direction: {dir_emoji}")
        else:
            print(f"   Direction: ⏳ WAIT")

        # HTF Analysis
        htf = analysis.htf
        htf_emoji = "🟢" if htf.bias == 'bullish' else "🔴"
        print(f"\n   4H (HTF):")
        print(f"      Bias: {htf_emoji} {htf.bias.upper()} ({htf.bias_confidence})")
        if htf.latest_structure:
            print(f"      Structure: {htf.latest_structure}")

        # LTF Analysis
        ltf = analysis.ltf
        ltf_emoji = "🟢" if ltf.bias == 'bullish' else "🔴"
        print(f"\n   15M (LTF):")
        print(f"      Bias: {ltf_emoji} {ltf.bias.upper()} ({ltf.bias_confidence})")
        if ltf.latest_structure:
            print(f"      Structure: {ltf.latest_structure}")
        print(f"      Zone: {ltf.zone.upper()}")
        print(f"      OTE: {'Yes' if ltf.in_ote else 'No'}")
        print(f"      OBs: {ltf.active_obs} | FVGs: {ltf.active_fvgs}")

        # Key levels
        if ltf.nearest_liquidity:
            print(f"\n   Key Levels:")
            if 'bsl' in ltf.nearest_liquidity:
                print(f"      BSL (target): {ltf.nearest_liquidity['bsl']:.5f}")
            if 'ssl' in ltf.nearest_liquidity:
                print(f"      SSL (target): {ltf.nearest_liquidity['ssl']:.5f}")

        # Notes
        if analysis.notes:
            print(f"\n   Confluence:")
            for note in analysis.notes:
                print(f"      {note}")


# Singleton
mtf_dashboard = MTFDashboard()
