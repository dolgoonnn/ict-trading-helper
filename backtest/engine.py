"""
Backtesting Engine

Tests ICT trading strategies on historical data.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Callable
from datetime import datetime
from enum import Enum
import logging

from config import RISK, Timeframe, Market
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
    Direction,
    StructureType,
)

logger = logging.getLogger(__name__)


class TradeStatus(Enum):
    OPEN = "open"
    WIN = "win"
    LOSS = "loss"
    BREAKEVEN = "breakeven"


@dataclass
class Trade:
    """Represents a single trade in backtest"""
    entry_time: datetime
    entry_price: float
    direction: str  # 'long' or 'short'
    stop_loss: float
    take_profit: float
    position_size: float
    risk_amount: float

    # Filled when trade closes
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: float = 0
    pnl_r: float = 0  # P&L in R multiples
    status: TradeStatus = TradeStatus.OPEN

    # Trade metadata
    setup_type: str = ""
    confluence_score: int = 0
    notes: str = ""


@dataclass
class BacktestResult:
    """Results from a backtest run"""
    symbol: str
    timeframe: str
    start_date: datetime
    end_date: datetime
    initial_balance: float
    final_balance: float

    # Trade statistics
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    breakeven_trades: int = 0

    # Performance metrics
    win_rate: float = 0
    avg_win: float = 0
    avg_loss: float = 0
    avg_rr: float = 0
    profit_factor: float = 0
    expectancy: float = 0

    # Risk metrics
    max_drawdown: float = 0
    max_drawdown_percent: float = 0
    max_consecutive_losses: int = 0

    # All trades
    trades: List[Trade] = field(default_factory=list)

    # Equity curve
    equity_curve: List[float] = field(default_factory=list)


class BacktestEngine:
    """
    Backtests ICT trading strategies

    Simulates trading based on ICT concepts:
    - Uses HTF for bias
    - Looks for LTF entries
    - Applies risk management rules
    """

    def __init__(
        self,
        initial_balance: float = 1000,
        risk_per_trade: float = None,
        min_rr: float = None
    ):
        self.initial_balance = initial_balance
        self.risk_per_trade = risk_per_trade or RISK.risk_per_trade
        self.min_rr = min_rr or RISK.min_rr_ratio

    def _calculate_position_size(
        self,
        balance: float,
        entry: float,
        stop_loss: float
    ) -> tuple:
        """
        Calculate position size based on risk

        Returns: (position_size, risk_amount)
        """
        risk_amount = balance * self.risk_per_trade
        stop_distance = abs(entry - stop_loss)

        if stop_distance == 0:
            return 0, 0

        position_size = risk_amount / stop_distance
        return position_size, risk_amount

    def _check_trade_exit(
        self,
        trade: Trade,
        candle: pd.Series
    ) -> bool:
        """
        Check if trade should be closed based on candle data

        Returns True if trade closed
        """
        if trade.status != TradeStatus.OPEN:
            return False

        high = candle['high']
        low = candle['low']
        timestamp = candle.name if hasattr(candle, 'name') else datetime.now()

        if trade.direction == 'long':
            # Check stop loss
            if low <= trade.stop_loss:
                trade.exit_price = trade.stop_loss
                trade.exit_time = timestamp
                trade.status = TradeStatus.LOSS
                trade.pnl = (trade.exit_price - trade.entry_price) * trade.position_size
                trade.pnl_r = -1
                return True

            # Check take profit
            if high >= trade.take_profit:
                trade.exit_price = trade.take_profit
                trade.exit_time = timestamp
                trade.status = TradeStatus.WIN
                trade.pnl = (trade.exit_price - trade.entry_price) * trade.position_size
                trade.pnl_r = abs(trade.take_profit - trade.entry_price) / abs(trade.entry_price - trade.stop_loss)
                return True

        else:  # short
            # Check stop loss
            if high >= trade.stop_loss:
                trade.exit_price = trade.stop_loss
                trade.exit_time = timestamp
                trade.status = TradeStatus.LOSS
                trade.pnl = (trade.entry_price - trade.exit_price) * trade.position_size
                trade.pnl_r = -1
                return True

            # Check take profit
            if low <= trade.take_profit:
                trade.exit_price = trade.take_profit
                trade.exit_time = timestamp
                trade.status = TradeStatus.WIN
                trade.pnl = (trade.entry_price - trade.exit_price) * trade.position_size
                trade.pnl_r = abs(trade.entry_price - trade.take_profit) / abs(trade.stop_loss - trade.entry_price)
                return True

        return False

    def run_backtest(
        self,
        symbol: str,
        market: Market,
        htf: Timeframe = Timeframe.H4,
        ltf: Timeframe = Timeframe.M15,
        lookback_periods: int = 500
    ) -> BacktestResult:
        """
        Run backtest on historical data

        Strategy:
        1. Determine HTF bias
        2. Wait for liquidity sweep on LTF
        3. Look for CHoCH
        4. Enter at OB/FVG in OTE zone
        5. SL below/above structure, TP at opposite liquidity
        """
        logger.info(f"Starting backtest for {symbol}")

        # Fetch historical data
        htf_data = fetcher.fetch(symbol, market, htf, lookback_periods)
        ltf_data = fetcher.fetch(symbol, market, ltf, lookback_periods * 4)

        if htf_data.empty or ltf_data.empty:
            logger.error(f"Failed to fetch data for {symbol}")
            return BacktestResult(
                symbol=symbol,
                timeframe=ltf.value,
                start_date=datetime.now(),
                end_date=datetime.now(),
                initial_balance=self.initial_balance,
                final_balance=self.initial_balance
            )

        # Initialize tracking
        balance = self.initial_balance
        trades: List[Trade] = []
        equity_curve = [balance]
        open_trade: Optional[Trade] = None

        # Walk through LTF data
        window_size = 100  # Candles needed for analysis

        for i in range(window_size, len(ltf_data)):
            # Get data window
            ltf_window = ltf_data.iloc[i-window_size:i+1]
            current_candle = ltf_data.iloc[i]
            timestamp = ltf_data.index[i]

            # Check if open trade should be closed
            if open_trade:
                if self._check_trade_exit(open_trade, current_candle):
                    balance += open_trade.pnl
                    equity_curve.append(balance)
                    trades.append(open_trade)
                    open_trade = None
                continue  # Don't open new trade while one is open

            # Analyze market
            try:
                # Market structure
                ms_result = market_structure.analyze(ltf_window)
                htf_bias = ms_result['bias']

                # Skip if no clear structure
                if not ms_result['swing_highs'] or not ms_result['swing_lows']:
                    continue

                # Check for recent CHoCH
                if not ms_result['latest_break']:
                    continue

                latest_break = ms_result['latest_break']
                if latest_break.type != StructureType.CHOCH:
                    continue

                # CHoCH must align with bias
                if latest_break.direction != htf_bias:
                    continue

                # Check for liquidity sweep
                liq_result = liquidity_detector.analyze(ltf_window)
                recent_sweeps = liq_result['recent_sweeps']

                if not recent_sweeps:
                    continue  # Want to see liquidity taken

                # Look for entry zone
                ob_result = order_block_detector.analyze(ltf_window)
                fvg_result = fvg_detector.analyze(ltf_window)

                # Get Fibonacci analysis
                fib_result = fibonacci_analyzer.analyze_with_swings(
                    ltf_window,
                    ms_result['swing_highs'],
                    ms_result['swing_lows'],
                    htf_bias
                )

                # Determine entry
                entry_price = current_candle['close']
                entry_zone = None

                if htf_bias == Direction.BULLISH:
                    # Look for bullish OB or FVG
                    if ob_result['active_bullish']:
                        entry_zone = ob_result['active_bullish'][0]
                    elif fvg_result['active_bullish']:
                        entry_zone = fvg_result['active_bullish'][0]

                    if not entry_zone:
                        continue

                    # Check if price is in discount
                    if not fib_result.get('is_discount', False):
                        continue

                    # Set SL and TP
                    swing_low = ms_result['swing_lows'][-1].price
                    swing_high = ms_result['swing_highs'][-1].price if ms_result['swing_highs'] else entry_price * 1.02

                    stop_loss = swing_low - (entry_price * 0.001)
                    take_profit = swing_high

                    direction = 'long'

                else:  # BEARISH
                    if ob_result['active_bearish']:
                        entry_zone = ob_result['active_bearish'][0]
                    elif fvg_result['active_bearish']:
                        entry_zone = fvg_result['active_bearish'][0]

                    if not entry_zone:
                        continue

                    if not fib_result.get('is_premium', False):
                        continue

                    swing_high = ms_result['swing_highs'][-1].price
                    swing_low = ms_result['swing_lows'][-1].price if ms_result['swing_lows'] else entry_price * 0.98

                    stop_loss = swing_high + (entry_price * 0.001)
                    take_profit = swing_low

                    direction = 'short'

                # Calculate R:R
                risk = abs(entry_price - stop_loss)
                reward = abs(take_profit - entry_price)
                rr = reward / risk if risk > 0 else 0

                if rr < self.min_rr:
                    continue

                # Calculate position size
                position_size, risk_amount = self._calculate_position_size(
                    balance, entry_price, stop_loss
                )

                if position_size == 0:
                    continue

                # Open trade
                open_trade = Trade(
                    entry_time=timestamp,
                    entry_price=entry_price,
                    direction=direction,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    position_size=position_size,
                    risk_amount=risk_amount,
                    setup_type="ICT",
                    confluence_score=3,  # CHoCH + Liquidity + OB/FVG
                )

                logger.debug(f"Opened {direction} at {entry_price}, SL: {stop_loss}, TP: {take_profit}")

            except Exception as e:
                logger.debug(f"Analysis error at {timestamp}: {e}")
                continue

        # Close any remaining open trade at last price
        if open_trade:
            last_candle = ltf_data.iloc[-1]
            open_trade.exit_price = last_candle['close']
            open_trade.exit_time = ltf_data.index[-1]
            open_trade.pnl = (open_trade.exit_price - open_trade.entry_price) * open_trade.position_size
            if open_trade.direction == 'short':
                open_trade.pnl = -open_trade.pnl
            open_trade.status = TradeStatus.WIN if open_trade.pnl > 0 else TradeStatus.LOSS
            balance += open_trade.pnl
            trades.append(open_trade)

        # Calculate results
        result = self._calculate_results(
            symbol, ltf.value, ltf_data.index[0], ltf_data.index[-1],
            self.initial_balance, balance, trades, equity_curve
        )

        return result

    def _calculate_results(
        self,
        symbol: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
        initial_balance: float,
        final_balance: float,
        trades: List[Trade],
        equity_curve: List[float]
    ) -> BacktestResult:
        """Calculate backtest statistics"""
        result = BacktestResult(
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            initial_balance=initial_balance,
            final_balance=final_balance,
            trades=trades,
            equity_curve=equity_curve
        )

        if not trades:
            return result

        # Count trades
        result.total_trades = len(trades)
        result.winning_trades = len([t for t in trades if t.status == TradeStatus.WIN])
        result.losing_trades = len([t for t in trades if t.status == TradeStatus.LOSS])
        result.breakeven_trades = len([t for t in trades if t.status == TradeStatus.BREAKEVEN])

        # Win rate
        result.win_rate = result.winning_trades / result.total_trades if result.total_trades > 0 else 0

        # Average win/loss
        wins = [t.pnl for t in trades if t.status == TradeStatus.WIN]
        losses = [abs(t.pnl) for t in trades if t.status == TradeStatus.LOSS]

        result.avg_win = np.mean(wins) if wins else 0
        result.avg_loss = np.mean(losses) if losses else 0

        # Average R:R
        result.avg_rr = np.mean([t.pnl_r for t in trades if t.pnl_r > 0]) if wins else 0

        # Profit factor
        gross_profit = sum(wins)
        gross_loss = sum(losses)
        result.profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        # Expectancy
        result.expectancy = (result.win_rate * result.avg_win) - ((1 - result.win_rate) * result.avg_loss)

        # Drawdown
        peak = initial_balance
        max_dd = 0
        for equity in equity_curve:
            if equity > peak:
                peak = equity
            dd = peak - equity
            if dd > max_dd:
                max_dd = dd

        result.max_drawdown = max_dd
        result.max_drawdown_percent = (max_dd / initial_balance) * 100 if initial_balance > 0 else 0

        # Consecutive losses
        max_consec = 0
        current_consec = 0
        for trade in trades:
            if trade.status == TradeStatus.LOSS:
                current_consec += 1
                max_consec = max(max_consec, current_consec)
            else:
                current_consec = 0
        result.max_consecutive_losses = max_consec

        return result


# Singleton instance
backtest_engine = BacktestEngine()
