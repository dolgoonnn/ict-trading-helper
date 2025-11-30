"""
Data Storage - SQLite database for candle data and detected patterns
"""
import sqlite3
import pandas as pd
from datetime import datetime
from typing import Optional, List
from pathlib import Path

from config.settings import DATABASE_PATH


class Storage:
    """SQLite storage for candle data and ICT patterns"""

    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Candles table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS candles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL DEFAULT 0,
                UNIQUE(symbol, timeframe, timestamp)
            )
        """)

        # Order blocks table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                ob_type TEXT NOT NULL,
                zone_high REAL NOT NULL,
                zone_low REAL NOT NULL,
                formed_at DATETIME NOT NULL,
                mitigated_at DATETIME,
                is_active BOOLEAN DEFAULT TRUE,
                UNIQUE(symbol, timeframe, formed_at, ob_type)
            )
        """)

        # Fair value gaps table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fair_value_gaps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                fvg_type TEXT NOT NULL,
                gap_high REAL NOT NULL,
                gap_low REAL NOT NULL,
                formed_at DATETIME NOT NULL,
                filled_at DATETIME,
                is_active BOOLEAN DEFAULT TRUE,
                UNIQUE(symbol, timeframe, formed_at, fvg_type)
            )
        """)

        # Liquidity levels table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS liquidity_levels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                level_type TEXT NOT NULL,
                price REAL NOT NULL,
                formed_at DATETIME NOT NULL,
                swept_at DATETIME,
                is_active BOOLEAN DEFAULT TRUE,
                UNIQUE(symbol, timeframe, formed_at, level_type, price)
            )
        """)

        # Market structure table (BOS, CHoCH)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS market_structure (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                structure_type TEXT NOT NULL,
                direction TEXT NOT NULL,
                price REAL NOT NULL,
                occurred_at DATETIME NOT NULL,
                UNIQUE(symbol, timeframe, occurred_at, structure_type)
            )
        """)

        # Alerts history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                message TEXT NOT NULL,
                sent_at DATETIME NOT NULL,
                data TEXT
            )
        """)

        # Trades journal table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,
                entry_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                take_profit REAL NOT NULL,
                position_size REAL NOT NULL,
                risk_amount REAL NOT NULL,
                rr_ratio REAL NOT NULL,
                entry_time DATETIME NOT NULL,
                exit_time DATETIME,
                exit_price REAL,
                pnl REAL,
                status TEXT DEFAULT 'open',
                notes TEXT
            )
        """)

        # Create indexes for performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_candles_symbol_tf
            ON candles(symbol, timeframe, timestamp)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_ob_active
            ON order_blocks(symbol, timeframe, is_active)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_fvg_active
            ON fair_value_gaps(symbol, timeframe, is_active)
        """)

        conn.commit()
        conn.close()

    def save_candles(self, df: pd.DataFrame):
        """Save candle data to database"""
        if df.empty:
            return

        conn = sqlite3.connect(self.db_path)

        # Prepare data
        df_save = df.reset_index()
        if 'timestamp' not in df_save.columns:
            df_save = df_save.rename(columns={'index': 'timestamp'})

        df_save = df_save[['symbol', 'timeframe', 'timestamp', 'open', 'high', 'low', 'close', 'volume']]

        # Use INSERT OR REPLACE to handle duplicates
        df_save.to_sql('candles', conn, if_exists='append', index=False,
                       method='multi')

        conn.commit()
        conn.close()

    def get_candles(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 500,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> pd.DataFrame:
        """Retrieve candle data from database"""
        conn = sqlite3.connect(self.db_path)

        query = """
            SELECT timestamp, open, high, low, close, volume
            FROM candles
            WHERE symbol = ? AND timeframe = ?
        """
        params = [symbol, timeframe]

        if start_time:
            query += " AND timestamp >= ?"
            params.append(start_time.isoformat())

        if end_time:
            query += " AND timestamp <= ?"
            params.append(end_time.isoformat())

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        df = pd.read_sql_query(query, conn, params=params)
        conn.close()

        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            df = df.sort_index()

        return df

    def save_order_block(
        self,
        symbol: str,
        timeframe: str,
        ob_type: str,
        zone_high: float,
        zone_low: float,
        formed_at: datetime
    ):
        """Save detected order block"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR IGNORE INTO order_blocks
            (symbol, timeframe, ob_type, zone_high, zone_low, formed_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (symbol, timeframe, ob_type, zone_high, zone_low, formed_at.isoformat()))

        conn.commit()
        conn.close()

    def get_active_order_blocks(
        self,
        symbol: str,
        timeframe: str
    ) -> List[dict]:
        """Get all active (unmitigated) order blocks"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, ob_type, zone_high, zone_low, formed_at
            FROM order_blocks
            WHERE symbol = ? AND timeframe = ? AND is_active = TRUE
            ORDER BY formed_at DESC
        """, (symbol, timeframe))

        results = []
        for row in cursor.fetchall():
            results.append({
                'id': row[0],
                'type': row[1],
                'high': row[2],
                'low': row[3],
                'formed_at': row[4]
            })

        conn.close()
        return results

    def mitigate_order_block(self, ob_id: int, mitigated_at: datetime):
        """Mark order block as mitigated"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE order_blocks
            SET is_active = FALSE, mitigated_at = ?
            WHERE id = ?
        """, (mitigated_at.isoformat(), ob_id))

        conn.commit()
        conn.close()

    def save_fvg(
        self,
        symbol: str,
        timeframe: str,
        fvg_type: str,
        gap_high: float,
        gap_low: float,
        formed_at: datetime
    ):
        """Save detected fair value gap"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR IGNORE INTO fair_value_gaps
            (symbol, timeframe, fvg_type, gap_high, gap_low, formed_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (symbol, timeframe, fvg_type, gap_high, gap_low, formed_at.isoformat()))

        conn.commit()
        conn.close()

    def get_active_fvgs(
        self,
        symbol: str,
        timeframe: str
    ) -> List[dict]:
        """Get all active (unfilled) fair value gaps"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, fvg_type, gap_high, gap_low, formed_at
            FROM fair_value_gaps
            WHERE symbol = ? AND timeframe = ? AND is_active = TRUE
            ORDER BY formed_at DESC
        """, (symbol, timeframe))

        results = []
        for row in cursor.fetchall():
            results.append({
                'id': row[0],
                'type': row[1],
                'high': row[2],
                'low': row[3],
                'formed_at': row[4]
            })

        conn.close()
        return results

    def fill_fvg(self, fvg_id: int, filled_at: datetime):
        """Mark FVG as filled"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE fair_value_gaps
            SET is_active = FALSE, filled_at = ?
            WHERE id = ?
        """, (filled_at.isoformat(), fvg_id))

        conn.commit()
        conn.close()

    def save_alert(
        self,
        symbol: str,
        alert_type: str,
        message: str,
        data: Optional[str] = None
    ):
        """Log sent alert"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO alerts (symbol, alert_type, message, sent_at, data)
            VALUES (?, ?, ?, ?, ?)
        """, (symbol, alert_type, message, datetime.utcnow().isoformat(), data))

        conn.commit()
        conn.close()

    def get_last_alert(
        self,
        symbol: str,
        alert_type: str
    ) -> Optional[datetime]:
        """Get timestamp of last alert of this type for cooldown check"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT sent_at FROM alerts
            WHERE symbol = ? AND alert_type = ?
            ORDER BY sent_at DESC
            LIMIT 1
        """, (symbol, alert_type))

        row = cursor.fetchone()
        conn.close()

        if row:
            return datetime.fromisoformat(row[0])
        return None


# Singleton instance
storage = Storage()
