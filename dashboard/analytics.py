"""
Performance Analytics

Understand your edge: what's working, what's not.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass
import sqlite3

DATABASE_PATH = "data/trading.db"


@dataclass
class PerformanceMetrics:
    total_trades: int
    wins: int
    losses: int
    win_rate: float
    total_pnl: float
    total_r: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float
    max_drawdown: float
    best_trade: float
    worst_trade: float
    avg_hold_time: str


class PerformanceAnalytics:
    """
    Comprehensive trading performance analysis
    """

    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path

    def _get_trades(self, days: int = None, symbol: str = None) -> pd.DataFrame:
        """Get trades from database with optional filters"""
        conn = sqlite3.connect(self.db_path)

        query = "SELECT * FROM journal WHERE status != 'open'"
        params = []

        if days:
            cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
            query += " AND date >= ?"
            params.append(cutoff)

        if symbol:
            query += " AND symbol = ?"
            params.append(symbol)

        query += " ORDER BY date, entry_time"

        df = pd.read_sql_query(query, conn, params=params)
        conn.close()

        return df

    def calculate_metrics(self, df: pd.DataFrame) -> PerformanceMetrics:
        """Calculate performance metrics from trade DataFrame"""
        if df.empty:
            return PerformanceMetrics(
                total_trades=0, wins=0, losses=0, win_rate=0,
                total_pnl=0, total_r=0, avg_win=0, avg_loss=0,
                profit_factor=0, expectancy=0, max_drawdown=0,
                best_trade=0, worst_trade=0, avg_hold_time="N/A"
            )

        total = len(df)
        wins = len(df[df['status'] == 'win'])
        losses = len(df[df['status'] == 'loss'])
        win_rate = wins / total * 100 if total > 0 else 0

        total_pnl = df['pnl'].sum()
        total_r = df['pnl_r'].sum()

        winning_trades = df[df['pnl'] > 0]['pnl']
        losing_trades = df[df['pnl'] < 0]['pnl'].abs()

        avg_win = winning_trades.mean() if len(winning_trades) > 0 else 0
        avg_loss = losing_trades.mean() if len(losing_trades) > 0 else 0

        gross_profit = winning_trades.sum() if len(winning_trades) > 0 else 0
        gross_loss = losing_trades.sum() if len(losing_trades) > 0 else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0

        expectancy = (win_rate/100 * avg_win) - ((1 - win_rate/100) * avg_loss)

        # Calculate drawdown
        cumulative = df['pnl'].cumsum()
        running_max = cumulative.cummax()
        drawdown = running_max - cumulative
        max_drawdown = drawdown.max()

        return PerformanceMetrics(
            total_trades=total,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            total_pnl=total_pnl,
            total_r=total_r,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            expectancy=expectancy,
            max_drawdown=max_drawdown,
            best_trade=df['pnl'].max(),
            worst_trade=df['pnl'].min(),
            avg_hold_time="N/A"  # Would need proper time tracking
        )

    def get_overall_stats(self, days: int = 30) -> PerformanceMetrics:
        """Get overall performance metrics"""
        df = self._get_trades(days=days)
        return self.calculate_metrics(df)

    def get_stats_by_symbol(self, days: int = 30) -> Dict[str, PerformanceMetrics]:
        """Get performance breakdown by symbol"""
        df = self._get_trades(days=days)

        if df.empty:
            return {}

        result = {}
        for symbol in df['symbol'].unique():
            symbol_df = df[df['symbol'] == symbol]
            result[symbol] = self.calculate_metrics(symbol_df)

        return result

    def get_stats_by_session(self, days: int = 30) -> Dict[str, PerformanceMetrics]:
        """Get performance breakdown by session"""
        df = self._get_trades(days=days)

        if df.empty:
            return {}

        result = {}
        for session in df['session'].dropna().unique():
            session_df = df[df['session'] == session]
            result[session] = self.calculate_metrics(session_df)

        return result

    def get_stats_by_day_of_week(self, days: int = 90) -> Dict[str, PerformanceMetrics]:
        """Get performance breakdown by day of week"""
        df = self._get_trades(days=days)

        if df.empty:
            return {}

        df['day_of_week'] = pd.to_datetime(df['date']).dt.day_name()

        result = {}
        for day in ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']:
            day_df = df[df['day_of_week'] == day]
            if not day_df.empty:
                result[day] = self.calculate_metrics(day_df)

        return result

    def get_stats_by_setup(self, days: int = 30) -> Dict[str, PerformanceMetrics]:
        """Get performance breakdown by entry type (OB, FVG, OTE)"""
        df = self._get_trades(days=days)

        if df.empty:
            return {}

        result = {}
        for setup in df['entry_type'].dropna().unique():
            setup_df = df[df['entry_type'] == setup]
            result[setup] = self.calculate_metrics(setup_df)

        return result

    def get_mistake_analysis(self, days: int = 30) -> Dict[str, Dict]:
        """Analyze impact of different mistakes"""
        conn = sqlite3.connect(self.db_path)

        cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

        df = pd.read_sql_query(
            """SELECT mistakes, pnl, status FROM journal
               WHERE date >= ? AND status != 'open' AND mistakes IS NOT NULL""",
            conn,
            params=(cutoff,)
        )
        conn.close()

        if df.empty:
            return {}

        import json

        mistake_stats = {}
        for _, row in df.iterrows():
            try:
                mistakes = json.loads(row['mistakes']) if row['mistakes'] else []
                for mistake in mistakes:
                    if mistake not in mistake_stats:
                        mistake_stats[mistake] = {'count': 0, 'total_pnl': 0, 'losses': 0}
                    mistake_stats[mistake]['count'] += 1
                    mistake_stats[mistake]['total_pnl'] += row['pnl']
                    if row['status'] == 'loss':
                        mistake_stats[mistake]['losses'] += 1
            except:
                pass

        # Sort by cost (most costly mistakes first)
        sorted_stats = dict(sorted(
            mistake_stats.items(),
            key=lambda x: x[1]['total_pnl']
        ))

        return sorted_stats

    def get_streak_analysis(self, days: int = 30) -> Dict:
        """Analyze winning and losing streaks"""
        df = self._get_trades(days=days)

        if df.empty:
            return {'max_win_streak': 0, 'max_loss_streak': 0, 'current_streak': 0}

        # Calculate streaks
        df['is_win'] = (df['status'] == 'win').astype(int)

        max_win_streak = 0
        max_loss_streak = 0
        current_win = 0
        current_loss = 0

        for is_win in df['is_win']:
            if is_win:
                current_win += 1
                current_loss = 0
                max_win_streak = max(max_win_streak, current_win)
            else:
                current_loss += 1
                current_win = 0
                max_loss_streak = max(max_loss_streak, current_loss)

        # Current streak
        last_results = df['is_win'].tail(10).tolist()
        current_streak = 0
        if last_results:
            last_type = last_results[-1]
            for result in reversed(last_results):
                if result == last_type:
                    current_streak += 1
                else:
                    break
            if not last_type:
                current_streak = -current_streak  # Negative for losing streak

        return {
            'max_win_streak': max_win_streak,
            'max_loss_streak': max_loss_streak,
            'current_streak': current_streak
        }

    def print_full_report(self, days: int = 30):
        """Print comprehensive performance report"""
        overall = self.get_overall_stats(days)
        by_symbol = self.get_stats_by_symbol(days)
        by_session = self.get_stats_by_session(days)
        by_day = self.get_stats_by_day_of_week(days)
        mistakes = self.get_mistake_analysis(days)
        streaks = self.get_streak_analysis(days)

        print("\n" + "=" * 70)
        print(f"{'PERFORMANCE REPORT':^70}")
        print(f"{'Last ' + str(days) + ' Days':^70}")
        print("=" * 70)

        # Overall Stats
        print(f"\n{'OVERALL PERFORMANCE':^70}")
        print("-" * 70)
        print(f"Total Trades: {overall.total_trades}")
        print(f"Win Rate: {overall.win_rate:.1f}% ({overall.wins}W / {overall.losses}L)")
        print(f"Total P&L: ${overall.total_pnl:.2f} ({overall.total_r:.1f}R)")
        print(f"Profit Factor: {overall.profit_factor:.2f}")
        print(f"Expectancy: ${overall.expectancy:.2f} per trade")
        print(f"Max Drawdown: ${overall.max_drawdown:.2f}")
        print(f"Best Trade: ${overall.best_trade:.2f}")
        print(f"Worst Trade: ${overall.worst_trade:.2f}")

        # Streaks
        print(f"\n{'STREAKS':^70}")
        print("-" * 70)
        print(f"Max Win Streak: {streaks['max_win_streak']}")
        print(f"Max Loss Streak: {streaks['max_loss_streak']}")
        streak_type = "winning" if streaks['current_streak'] > 0 else "losing"
        print(f"Current: {abs(streaks['current_streak'])} {streak_type}")

        # By Symbol
        if by_symbol:
            print(f"\n{'BY SYMBOL':^70}")
            print("-" * 70)
            print(f"{'Symbol':<15} {'Trades':<10} {'Win Rate':<12} {'P&L':<12} {'PF':<8}")
            for symbol, stats in by_symbol.items():
                print(f"{symbol:<15} {stats.total_trades:<10} {stats.win_rate:.1f}%{'':<6} ${stats.total_pnl:<10.2f} {stats.profit_factor:.2f}")

        # By Session
        if by_session:
            print(f"\n{'BY SESSION':^70}")
            print("-" * 70)
            print(f"{'Session':<15} {'Trades':<10} {'Win Rate':<12} {'P&L':<12} {'PF':<8}")
            for session, stats in by_session.items():
                print(f"{session:<15} {stats.total_trades:<10} {stats.win_rate:.1f}%{'':<6} ${stats.total_pnl:<10.2f} {stats.profit_factor:.2f}")

        # By Day
        if by_day:
            print(f"\n{'BY DAY OF WEEK':^70}")
            print("-" * 70)
            print(f"{'Day':<15} {'Trades':<10} {'Win Rate':<12} {'P&L':<12}")
            for day, stats in by_day.items():
                pnl_emoji = "🟢" if stats.total_pnl >= 0 else "🔴"
                print(f"{day:<15} {stats.total_trades:<10} {stats.win_rate:.1f}%{'':<6} {pnl_emoji} ${stats.total_pnl:.2f}")

        # Mistakes
        if mistakes:
            print(f"\n{'COSTLY MISTAKES':^70}")
            print("-" * 70)
            print("(Sorted by P&L impact)")
            for mistake, data in list(mistakes.items())[:5]:
                print(f"  ❌ {mistake.replace('_', ' ').title()}")
                print(f"     Count: {data['count']} | Cost: ${data['total_pnl']:.2f}")

        # Recommendations
        print(f"\n{'RECOMMENDATIONS':^70}")
        print("-" * 70)

        if overall.win_rate < 50:
            print("⚠️  Win rate below 50% - Focus on entry quality")
        if overall.profit_factor < 1.5:
            print("⚠️  Low profit factor - Improve R:R or cut losses faster")
        if streaks['current_streak'] < -3:
            print("🛑 On a losing streak - Consider taking a break")

        # Best performers
        if by_session:
            best_session = max(by_session.items(), key=lambda x: x[1].profit_factor)
            print(f"💡 Best session: {best_session[0]} (PF: {best_session[1].profit_factor:.2f})")

        if by_symbol:
            best_symbol = max(by_symbol.items(), key=lambda x: x[1].profit_factor)
            print(f"💡 Best symbol: {best_symbol[0]} (PF: {best_symbol[1].profit_factor:.2f})")

        print("\n" + "=" * 70 + "\n")


# Singleton
performance_analytics = PerformanceAnalytics()
