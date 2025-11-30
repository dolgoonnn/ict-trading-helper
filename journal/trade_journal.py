"""
Trade Journal System

Comprehensive trade logging, review, and learning system.
"""
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from dataclasses import dataclass, field
from pathlib import Path
import json

DATABASE_PATH = "data/trading.db"


@dataclass
class JournalEntry:
    """Complete trade journal entry"""
    # Trade identification
    id: Optional[int] = None
    date: str = ""
    symbol: str = ""
    direction: str = ""  # 'long' or 'short'

    # Prices
    entry_price: float = 0
    stop_loss: float = 0
    take_profit: float = 0
    exit_price: Optional[float] = None

    # Position
    position_size: float = 0
    risk_amount: float = 0
    risk_percent: float = 1.0

    # Timing
    session: str = ""  # 'london', 'ny', 'asia'
    entry_time: str = ""
    exit_time: Optional[str] = None

    # ICT Setup Details
    htf_bias: str = ""  # 'bullish' or 'bearish'
    liquidity_swept: bool = False
    choch_confirmed: bool = False
    entry_type: str = ""  # 'ob', 'fvg', 'ote'
    in_discount_premium: bool = False
    confluence_score: int = 0

    # Result
    status: str = "open"  # 'open', 'win', 'loss', 'breakeven'
    pnl: float = 0
    pnl_r: float = 0

    # Execution quality
    entry_quality: int = 0  # 1-5
    exit_quality: int = 0  # 1-5
    followed_plan: bool = True

    # Psychology
    emotions_before: str = ""  # 'confident', 'fearful', 'fomo', 'revenge', 'calm'
    emotions_during: str = ""
    emotions_after: str = ""

    # Notes
    setup_notes: str = ""
    execution_notes: str = ""
    lessons_learned: str = ""
    screenshot_path: str = ""

    # Mistakes tracking
    mistakes: List[str] = field(default_factory=list)


class TradeJournal:
    """
    Trade journaling system for tracking and reviewing trades
    """

    MISTAKE_TYPES = [
        "entered_without_htf_bias",
        "no_liquidity_sweep",
        "no_choch_confirmation",
        "wrong_zone",  # premium for longs, discount for shorts
        "rr_below_minimum",
        "outside_killzone",
        "during_news",
        "oversized_position",
        "moved_stop_loss",
        "early_exit",
        "late_entry",
        "revenge_trade",
        "fomo_entry",
        "ignored_checklist",
    ]

    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize journal database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS journal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,

                entry_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                take_profit REAL NOT NULL,
                exit_price REAL,

                position_size REAL,
                risk_amount REAL,
                risk_percent REAL DEFAULT 1.0,

                session TEXT,
                entry_time TEXT,
                exit_time TEXT,

                htf_bias TEXT,
                liquidity_swept BOOLEAN DEFAULT FALSE,
                choch_confirmed BOOLEAN DEFAULT FALSE,
                entry_type TEXT,
                in_discount_premium BOOLEAN DEFAULT FALSE,
                confluence_score INTEGER DEFAULT 0,

                status TEXT DEFAULT 'open',
                pnl REAL DEFAULT 0,
                pnl_r REAL DEFAULT 0,

                entry_quality INTEGER,
                exit_quality INTEGER,
                followed_plan BOOLEAN DEFAULT TRUE,

                emotions_before TEXT,
                emotions_during TEXT,
                emotions_after TEXT,

                setup_notes TEXT,
                execution_notes TEXT,
                lessons_learned TEXT,
                screenshot_path TEXT,

                mistakes TEXT,

                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Daily stats table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_stats (
                date TEXT PRIMARY KEY,
                trades_taken INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                pnl REAL DEFAULT 0,
                pnl_r REAL DEFAULT 0,
                max_drawdown REAL DEFAULT 0,
                trading_allowed BOOLEAN DEFAULT TRUE,
                notes TEXT
            )
        """)

        conn.commit()
        conn.close()

    def add_trade(self, entry: JournalEntry) -> int:
        """Add new trade to journal"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO journal (
                date, symbol, direction,
                entry_price, stop_loss, take_profit, exit_price,
                position_size, risk_amount, risk_percent,
                session, entry_time, exit_time,
                htf_bias, liquidity_swept, choch_confirmed,
                entry_type, in_discount_premium, confluence_score,
                status, pnl, pnl_r,
                entry_quality, exit_quality, followed_plan,
                emotions_before, emotions_during, emotions_after,
                setup_notes, execution_notes, lessons_learned,
                screenshot_path, mistakes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entry.date or datetime.now().strftime('%Y-%m-%d'),
            entry.symbol, entry.direction,
            entry.entry_price, entry.stop_loss, entry.take_profit, entry.exit_price,
            entry.position_size, entry.risk_amount, entry.risk_percent,
            entry.session, entry.entry_time, entry.exit_time,
            entry.htf_bias, entry.liquidity_swept, entry.choch_confirmed,
            entry.entry_type, entry.in_discount_premium, entry.confluence_score,
            entry.status, entry.pnl, entry.pnl_r,
            entry.entry_quality, entry.exit_quality, entry.followed_plan,
            entry.emotions_before, entry.emotions_during, entry.emotions_after,
            entry.setup_notes, entry.execution_notes, entry.lessons_learned,
            entry.screenshot_path, json.dumps(entry.mistakes)
        ))

        trade_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Update daily stats
        self._update_daily_stats(entry.date or datetime.now().strftime('%Y-%m-%d'))

        return trade_id

    def close_trade(
        self,
        trade_id: int,
        exit_price: float,
        exit_time: str = None,
        exit_quality: int = 3,
        emotions_after: str = "",
        lessons_learned: str = "",
        mistakes: List[str] = None
    ):
        """Close an open trade with results"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Get trade details
        cursor.execute("SELECT * FROM journal WHERE id = ?", (trade_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            return None

        # Calculate P&L
        entry_price = row[4]
        stop_loss = row[5]
        take_profit = row[6]
        direction = row[3]
        position_size = row[8] or 1

        if direction == 'long':
            pnl = (exit_price - entry_price) * position_size
            risk = abs(entry_price - stop_loss)
        else:
            pnl = (entry_price - exit_price) * position_size
            risk = abs(stop_loss - entry_price)

        pnl_r = pnl / (risk * position_size) if risk > 0 else 0

        # Determine status
        if pnl > 0:
            status = 'win'
        elif pnl < 0:
            status = 'loss'
        else:
            status = 'breakeven'

        # Update trade
        cursor.execute("""
            UPDATE journal SET
                exit_price = ?,
                exit_time = ?,
                status = ?,
                pnl = ?,
                pnl_r = ?,
                exit_quality = ?,
                emotions_after = ?,
                lessons_learned = ?,
                mistakes = ?
            WHERE id = ?
        """, (
            exit_price,
            exit_time or datetime.now().strftime('%H:%M'),
            status,
            pnl,
            pnl_r,
            exit_quality,
            emotions_after,
            lessons_learned,
            json.dumps(mistakes or []),
            trade_id
        ))

        conn.commit()
        conn.close()

        # Update daily stats
        self._update_daily_stats(row[1])

        return {'status': status, 'pnl': pnl, 'pnl_r': pnl_r}

    def _update_daily_stats(self, date: str):
        """Update daily statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Get all trades for the day
        cursor.execute("""
            SELECT status, pnl, pnl_r FROM journal
            WHERE date = ? AND status != 'open'
        """, (date,))

        trades = cursor.fetchall()

        if trades:
            wins = len([t for t in trades if t[0] == 'win'])
            losses = len([t for t in trades if t[0] == 'loss'])
            total_pnl = sum(t[1] for t in trades)
            total_r = sum(t[2] for t in trades)

            cursor.execute("""
                INSERT OR REPLACE INTO daily_stats
                (date, trades_taken, wins, losses, pnl, pnl_r)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (date, len(trades), wins, losses, total_pnl, total_r))

            conn.commit()

        conn.close()

    def get_trade(self, trade_id: int) -> Optional[Dict]:
        """Get single trade by ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM journal WHERE id = ?", (trade_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row))
        return None

    def get_open_trades(self) -> List[Dict]:
        """Get all open trades"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM journal WHERE status = 'open' ORDER BY entry_time DESC",
            conn
        )
        conn.close()
        return df.to_dict('records')

    def get_trades_by_date(self, date: str) -> pd.DataFrame:
        """Get all trades for a specific date"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM journal WHERE date = ? ORDER BY entry_time",
            conn,
            params=(date,)
        )
        conn.close()
        return df

    def get_recent_trades(self, limit: int = 20) -> pd.DataFrame:
        """Get recent trades"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            f"SELECT * FROM journal ORDER BY date DESC, entry_time DESC LIMIT {limit}",
            conn
        )
        conn.close()
        return df

    def get_daily_stats(self, date: str) -> Optional[Dict]:
        """Get stats for a specific day"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM daily_stats WHERE date = ?", (date,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return {
                'date': row[0],
                'trades_taken': row[1],
                'wins': row[2],
                'losses': row[3],
                'pnl': row[4],
                'pnl_r': row[5],
                'max_drawdown': row[6],
                'trading_allowed': row[7],
                'notes': row[8]
            }
        return None

    def get_weekly_summary(self) -> Dict:
        """Get summary for current week"""
        conn = sqlite3.connect(self.db_path)

        # Get start of week
        today = datetime.now()
        start_of_week = (today - timedelta(days=today.weekday())).strftime('%Y-%m-%d')

        df = pd.read_sql_query(
            "SELECT * FROM journal WHERE date >= ? AND status != 'open'",
            conn,
            params=(start_of_week,)
        )
        conn.close()

        if df.empty:
            return {
                'trades': 0, 'wins': 0, 'losses': 0,
                'win_rate': 0, 'pnl': 0, 'pnl_r': 0
            }

        wins = len(df[df['status'] == 'win'])
        losses = len(df[df['status'] == 'loss'])

        return {
            'trades': len(df),
            'wins': wins,
            'losses': losses,
            'win_rate': wins / len(df) * 100 if len(df) > 0 else 0,
            'pnl': df['pnl'].sum(),
            'pnl_r': df['pnl_r'].sum()
        }

    def get_common_mistakes(self, days: int = 30) -> List[tuple]:
        """Get most common mistakes over period"""
        conn = sqlite3.connect(self.db_path)

        cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

        cursor = conn.cursor()
        cursor.execute(
            "SELECT mistakes FROM journal WHERE date >= ? AND mistakes IS NOT NULL",
            (cutoff,)
        )

        all_mistakes = []
        for row in cursor.fetchall():
            if row[0]:
                mistakes = json.loads(row[0])
                all_mistakes.extend(mistakes)

        conn.close()

        # Count occurrences
        from collections import Counter
        return Counter(all_mistakes).most_common(10)

    def print_trade_summary(self, trade_id: int):
        """Print formatted trade summary"""
        trade = self.get_trade(trade_id)
        if not trade:
            print(f"Trade {trade_id} not found")
            return

        status_emoji = {'win': '✅', 'loss': '❌', 'breakeven': '➖', 'open': '⏳'}

        print(f"\n{'='*50}")
        print(f"TRADE #{trade['id']} - {trade['symbol']}")
        print(f"{'='*50}")
        print(f"Status: {status_emoji.get(trade['status'], '?')} {trade['status'].upper()}")
        print(f"Direction: {trade['direction'].upper()}")
        print(f"Date: {trade['date']} | Session: {trade['session']}")
        print(f"\n{'PRICES':^50}")
        print(f"Entry: {trade['entry_price']}")
        print(f"Stop Loss: {trade['stop_loss']}")
        print(f"Take Profit: {trade['take_profit']}")
        if trade['exit_price']:
            print(f"Exit: {trade['exit_price']}")
        print(f"\n{'RESULT':^50}")
        print(f"P&L: ${trade['pnl']:.2f} ({trade['pnl_r']:.1f}R)")
        print(f"\n{'ICT SETUP':^50}")
        print(f"HTF Bias: {trade['htf_bias']}")
        print(f"Liquidity Swept: {'Yes' if trade['liquidity_swept'] else 'No'}")
        print(f"CHoCH Confirmed: {'Yes' if trade['choch_confirmed'] else 'No'}")
        print(f"Entry Type: {trade['entry_type']}")
        print(f"Confluence: {trade['confluence_score']}/5")
        if trade['lessons_learned']:
            print(f"\n{'LESSONS':^50}")
            print(trade['lessons_learned'])
        print(f"{'='*50}\n")


# Singleton
trade_journal = TradeJournal()
