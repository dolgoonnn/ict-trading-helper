"""
Paper Trading Bot - Auto-executes trades based on ICT signals
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Callable
from dataclasses import dataclass, field

from .position import Position, PositionStatus
from config import PAIRS, RISK, Timeframe
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
)

logger = logging.getLogger(__name__)


@dataclass
class BotConfig:
    """Paper trading bot configuration"""
    initial_balance: float = 10000.0
    risk_per_trade: float = 0.01  # 1% risk per trade
    max_concurrent_positions: int = 3
    min_rr_ratio: float = 2.0
    min_confluence_score: int = 60  # Minimum score to take a trade
    auto_execute: bool = True
    check_interval: int = 60  # seconds between scans


@dataclass
class BotStats:
    """Trading statistics"""
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    total_pnl: float = 0.0
    total_r: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    consecutive_wins: int = 0
    consecutive_losses: int = 0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0

    @property
    def win_rate(self) -> float:
        if self.total_trades == 0:
            return 0.0
        return (self.wins / self.total_trades) * 100

    @property
    def profit_factor(self) -> float:
        if self.largest_loss == 0:
            return float('inf') if self.total_pnl > 0 else 0
        # Simplified - would need to track gross profit/loss separately
        return abs(self.total_pnl / self.largest_loss) if self.largest_loss != 0 else 0


class PaperTradingBot:
    """Automated paper trading bot using ICT signals"""

    def __init__(self, config: BotConfig = None):
        self.config = config or BotConfig()
        self.balance = self.config.initial_balance
        self.positions: List[Position] = []
        self.closed_positions: List[Position] = []
        self.stats = BotStats()
        self.next_position_id = 1
        self._running = False
        self._callbacks: List[Callable] = []
        self._data_path = Path("data/paper_bot.json")

        # Load saved state
        self._load_state()

    def _load_state(self):
        """Load bot state from file"""
        if self._data_path.exists():
            try:
                with open(self._data_path, 'r') as f:
                    data = json.load(f)

                self.balance = data.get('balance', self.config.initial_balance)
                self.next_position_id = data.get('next_position_id', 1)

                # Load positions
                self.positions = [
                    Position.from_dict(p) for p in data.get('positions', [])
                ]
                self.closed_positions = [
                    Position.from_dict(p) for p in data.get('closed_positions', [])
                ]

                # Load stats
                stats_data = data.get('stats', {})
                for key, value in stats_data.items():
                    if hasattr(self.stats, key):
                        setattr(self.stats, key, value)

                logger.info(f"Loaded bot state: Balance=${self.balance:.2f}, Open={len(self.positions)}")

            except Exception as e:
                logger.error(f"Error loading bot state: {e}")

    def _save_state(self):
        """Save bot state to file"""
        try:
            self._data_path.parent.mkdir(parents=True, exist_ok=True)

            data = {
                'balance': self.balance,
                'next_position_id': self.next_position_id,
                'positions': [p.to_dict() for p in self.positions],
                'closed_positions': [p.to_dict() for p in self.closed_positions[-100:]],  # Keep last 100
                'stats': {
                    'total_trades': self.stats.total_trades,
                    'wins': self.stats.wins,
                    'losses': self.stats.losses,
                    'total_pnl': self.stats.total_pnl,
                    'total_r': self.stats.total_r,
                    'largest_win': self.stats.largest_win,
                    'largest_loss': self.stats.largest_loss,
                    'max_consecutive_wins': self.stats.max_consecutive_wins,
                    'max_consecutive_losses': self.stats.max_consecutive_losses,
                },
                'last_saved': datetime.utcnow().isoformat(),
            }

            with open(self._data_path, 'w') as f:
                json.dump(data, f, indent=2)

        except Exception as e:
            logger.error(f"Error saving bot state: {e}")

    def add_callback(self, callback: Callable):
        """Add callback for trade events"""
        self._callbacks.append(callback)

    async def _notify(self, event: str, data: dict):
        """Notify callbacks of events"""
        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(event, data)
                else:
                    callback(event, data)
            except Exception as e:
                logger.error(f"Callback error: {e}")

    def analyze_pair(self, symbol: str, market) -> Optional[dict]:
        """
        Analyze a pair for potential trade setup

        Returns setup info if valid signal found, None otherwise
        """
        try:
            # Fetch data
            df_4h = fetcher.fetch(symbol, market, Timeframe.H4, limit=200)
            df_15m = fetcher.fetch(symbol, market, Timeframe.M15, limit=200)

            if df_4h.empty or df_15m.empty:
                return None

            current_price = float(df_15m.iloc[-1]['close'])

            # Market structure analysis
            ms_4h = market_structure.analyze(df_4h)
            ms_15m = market_structure.analyze(df_15m)

            # Get ICT elements
            obs = order_block_detector.analyze(df_15m)
            fvgs = fvg_detector.analyze(df_15m)
            liq = liquidity_detector.analyze(df_15m)
            fib = fibonacci_analyzer.analyze_with_swings(
                df_15m, ms_15m['swing_highs'], ms_15m['swing_lows'], ms_4h['bias']
            )

            # Calculate confluence score
            score = 0
            reasons = []

            # HTF/LTF alignment (30 points)
            if ms_4h['bias'].value == ms_15m['bias'].value:
                score += 30
                reasons.append(f"Bias aligned: {ms_4h['bias'].value}")

            # Structure break (20 points)
            if ms_15m['latest_break']:
                score += 20
                reasons.append(f"Structure break: {ms_15m['latest_break'].type.value}")

            # OTE zone (20 points)
            if fib.get('in_ote'):
                score += 20
                reasons.append("Price in OTE zone")

            # Premium/Discount (10 points)
            if ms_4h['bias'].value == 'bullish' and fib.get('is_discount'):
                score += 10
                reasons.append("Discount zone for longs")
            elif ms_4h['bias'].value == 'bearish' and fib.get('is_premium'):
                score += 10
                reasons.append("Premium zone for shorts")

            # Order blocks nearby (10 points)
            if ms_4h['bias'].value == 'bullish' and len(obs['active_bullish']) > 0:
                # Check if price is near an OB
                for ob in obs['active_bullish']:
                    if ob.zone_low <= current_price <= ob.zone_high * 1.005:
                        score += 10
                        reasons.append("Near bullish OB")
                        break
            elif ms_4h['bias'].value == 'bearish' and len(obs['active_bearish']) > 0:
                for ob in obs['active_bearish']:
                    if ob.zone_low * 0.995 <= current_price <= ob.zone_high:
                        score += 10
                        reasons.append("Near bearish OB")
                        break

            # FVG present (10 points)
            if ms_4h['bias'].value == 'bullish' and len(fvgs['active_bullish']) > 0:
                score += 10
                reasons.append("Bullish FVG present")
            elif ms_4h['bias'].value == 'bearish' and len(fvgs['active_bearish']) > 0:
                score += 10
                reasons.append("Bearish FVG present")

            # Liquidity sweep (bonus 10 points)
            if len(liq['recent_sweeps']) > 0:
                score += 10
                reasons.append("Recent liquidity sweep")

            # Determine direction
            direction = 'long' if ms_4h['bias'].value == 'bullish' else 'short'

            # Calculate SL and TP
            if direction == 'long':
                # SL below recent swing low or OB low
                if ms_15m['swing_lows']:
                    sl = ms_15m['swing_lows'][-1].price * 0.998  # Slightly below
                else:
                    sl = current_price * 0.98  # 2% default

                # TP at next liquidity or swing high
                if liq['nearest_buy_side']:
                    tp = liq['nearest_buy_side'].price
                elif ms_15m['swing_highs']:
                    tp = ms_15m['swing_highs'][-1].price
                else:
                    tp = current_price * 1.04  # 4% default
            else:
                # Short
                if ms_15m['swing_highs']:
                    sl = ms_15m['swing_highs'][-1].price * 1.002
                else:
                    sl = current_price * 1.02

                if liq['nearest_sell_side']:
                    tp = liq['nearest_sell_side'].price
                elif ms_15m['swing_lows']:
                    tp = ms_15m['swing_lows'][-1].price
                else:
                    tp = current_price * 0.96

            # Calculate R:R
            risk = abs(current_price - sl)
            reward = abs(tp - current_price)
            rr_ratio = reward / risk if risk > 0 else 0

            return {
                'symbol': symbol,
                'direction': direction,
                'entry_price': current_price,
                'stop_loss': sl,
                'take_profit': tp,
                'score': min(score, 100),
                'rr_ratio': rr_ratio,
                'reasons': reasons,
                'htf_bias': ms_4h['bias'].value,
                'ltf_bias': ms_15m['bias'].value,
            }

        except Exception as e:
            logger.error(f"Error analyzing {symbol}: {e}")
            return None

    def calculate_position_size(self, entry: float, stop_loss: float) -> float:
        """Calculate position size based on risk"""
        risk_amount = self.balance * self.config.risk_per_trade
        price_risk = abs(entry - stop_loss)
        risk_percent = price_risk / entry

        if risk_percent > 0:
            position_size = risk_amount / risk_percent
        else:
            position_size = risk_amount

        return min(position_size, self.balance * 0.2)  # Max 20% of balance per trade

    def open_position(self, setup: dict) -> Optional[Position]:
        """Open a new position based on setup"""
        # Check max positions
        open_positions = [p for p in self.positions if p.status == PositionStatus.OPEN]
        if len(open_positions) >= self.config.max_concurrent_positions:
            logger.info("Max concurrent positions reached")
            return None

        # Check if already have position in this symbol
        if any(p.symbol == setup['symbol'] and p.status == PositionStatus.OPEN for p in self.positions):
            logger.info(f"Already have open position in {setup['symbol']}")
            return None

        # Check minimum R:R
        if setup['rr_ratio'] < self.config.min_rr_ratio:
            logger.info(f"R:R ratio {setup['rr_ratio']:.2f} below minimum {self.config.min_rr_ratio}")
            return None

        # Check minimum score
        if setup['score'] < self.config.min_confluence_score:
            logger.info(f"Score {setup['score']} below minimum {self.config.min_confluence_score}")
            return None

        # Calculate position size
        size = self.calculate_position_size(setup['entry_price'], setup['stop_loss'])

        # Create position
        position = Position(
            id=self.next_position_id,
            symbol=setup['symbol'],
            direction=setup['direction'],
            entry_price=setup['entry_price'],
            stop_loss=setup['stop_loss'],
            take_profit=setup['take_profit'],
            size=size,
            signal_score=setup['score'],
            entry_reason=', '.join(setup['reasons']),
        )

        self.positions.append(position)
        self.next_position_id += 1

        logger.info(
            f"Opened {position.direction.upper()} {position.symbol} @ {position.entry_price:.8f} "
            f"(SL: {position.stop_loss:.8f}, TP: {position.take_profit:.8f}, Size: ${size:.2f})"
        )

        self._save_state()
        return position

    def update_positions(self):
        """Check and update all open positions"""
        for position in self.positions:
            if position.status != PositionStatus.OPEN:
                continue

            # Get current price
            pair = next((p for p in PAIRS if p.symbol == position.symbol), None)
            if not pair:
                continue

            df = fetcher.fetch(position.symbol, pair.market, Timeframe.M1, limit=1)
            if df.empty:
                continue

            candle = df.iloc[-1]
            high = float(candle['high'])
            low = float(candle['low'])
            close = float(candle['close'])

            # Check for exit
            if position.check_exit(high, low, close):
                self._process_closed_position(position)

    def _process_closed_position(self, position: Position):
        """Process a closed position and update stats"""
        self.balance += position.pnl
        self.stats.total_trades += 1
        self.stats.total_pnl += position.pnl
        self.stats.total_r += position.pnl_r

        if position.pnl > 0:
            self.stats.wins += 1
            self.stats.consecutive_wins += 1
            self.stats.consecutive_losses = 0
            self.stats.max_consecutive_wins = max(
                self.stats.max_consecutive_wins,
                self.stats.consecutive_wins
            )
            self.stats.largest_win = max(self.stats.largest_win, position.pnl)
        else:
            self.stats.losses += 1
            self.stats.consecutive_losses += 1
            self.stats.consecutive_wins = 0
            self.stats.max_consecutive_losses = max(
                self.stats.max_consecutive_losses,
                self.stats.consecutive_losses
            )
            self.stats.largest_loss = min(self.stats.largest_loss, position.pnl)

        # Move to closed
        self.positions.remove(position)
        self.closed_positions.append(position)

        result = "WIN" if position.pnl > 0 else "LOSS"
        logger.info(
            f"{result}: Closed {position.symbol} {position.direction.upper()} "
            f"P&L: ${position.pnl:.2f} ({position.pnl_r:.1f}R)"
        )

        self._save_state()

    async def scan_and_trade(self):
        """Scan for setups and execute trades"""
        for pair in PAIRS:
            setup = self.analyze_pair(pair.symbol, pair.market)

            if setup and setup['score'] >= self.config.min_confluence_score:
                logger.info(
                    f"Signal: {setup['symbol']} {setup['direction'].upper()} "
                    f"Score: {setup['score']} R:R: {setup['rr_ratio']:.2f}"
                )

                if self.config.auto_execute:
                    position = self.open_position(setup)
                    if position:
                        await self._notify('position_opened', position.to_dict())

    async def run(self):
        """Run the paper trading bot"""
        self._running = True
        logger.info("Paper trading bot started")

        while self._running:
            try:
                # Update existing positions
                self.update_positions()

                # Scan for new setups
                await self.scan_and_trade()

                # Wait for next scan
                await asyncio.sleep(self.config.check_interval)

            except Exception as e:
                logger.error(f"Bot error: {e}")
                await asyncio.sleep(10)

    def stop(self):
        """Stop the bot"""
        self._running = False
        self._save_state()
        logger.info("Paper trading bot stopped")

    def get_status(self) -> dict:
        """Get current bot status"""
        open_positions = [p for p in self.positions if p.status == PositionStatus.OPEN]

        # Calculate unrealized P&L
        unrealized_pnl = 0
        for pos in open_positions:
            pair = next((p for p in PAIRS if p.symbol == pos.symbol), None)
            if pair:
                df = fetcher.fetch(pos.symbol, pair.market, Timeframe.M1, limit=1)
                if not df.empty:
                    current_price = float(df.iloc[-1]['close'])
                    unrealized_pnl += pos.get_unrealized_pnl(current_price)

        return {
            'running': self._running,
            'balance': self.balance,
            'unrealized_pnl': unrealized_pnl,
            'equity': self.balance + unrealized_pnl,
            'open_positions': len(open_positions),
            'total_trades': self.stats.total_trades,
            'win_rate': self.stats.win_rate,
            'total_pnl': self.stats.total_pnl,
            'total_r': self.stats.total_r,
            'largest_win': self.stats.largest_win,
            'largest_loss': self.stats.largest_loss,
            'positions': [p.to_dict() for p in open_positions],
        }

    def reset(self):
        """Reset the bot to initial state"""
        self.balance = self.config.initial_balance
        self.positions = []
        self.closed_positions = []
        self.stats = BotStats()
        self.next_position_id = 1
        self._save_state()
        logger.info("Paper trading bot reset")

    def print_status(self):
        """Print formatted status"""
        status = self.get_status()

        print("\n" + "=" * 50)
        print(f"{'PAPER TRADING BOT STATUS':^50}")
        print("=" * 50)

        print(f"\nBalance: ${status['balance']:.2f}")
        print(f"Unrealized P&L: ${status['unrealized_pnl']:.2f}")
        print(f"Equity: ${status['equity']:.2f}")

        print(f"\nOpen Positions: {status['open_positions']}")
        print(f"Total Trades: {status['total_trades']}")
        print(f"Win Rate: {status['win_rate']:.1f}%")
        print(f"Total P&L: ${status['total_pnl']:.2f}")
        print(f"Total R: {status['total_r']:.1f}R")

        if status['positions']:
            print("\nOpen Positions:")
            for pos in status['positions']:
                print(f"  {pos['symbol']} {pos['direction'].upper()} @ {pos['entry_price']:.8f}")

        print("\n" + "=" * 50)


# Singleton instance
paper_bot = PaperTradingBot()
