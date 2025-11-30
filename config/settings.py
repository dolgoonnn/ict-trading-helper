"""
Trading System Configuration
"""
import os
from dataclasses import dataclass, field
from typing import List, Dict
from enum import Enum
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Market(Enum):
    CRYPTO = "crypto"
    FOREX = "forex"


class Timeframe(Enum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"


@dataclass
class PairConfig:
    symbol: str
    market: Market
    htf: Timeframe = Timeframe.H4
    ltf: Timeframe = Timeframe.M15
    ltf_entry: Timeframe = Timeframe.M5


# Pairs to monitor - All crypto (Binance free data)
PAIRS: List[PairConfig] = [
    # Major caps
    PairConfig("BTC/USDT", Market.CRYPTO),
    PairConfig("ETH/USDT", Market.CRYPTO),

    # Large caps - High volume, good for ICT
    PairConfig("SOL/USDT", Market.CRYPTO),
    PairConfig("XRP/USDT", Market.CRYPTO),
    PairConfig("BNB/USDT", Market.CRYPTO),
    PairConfig("DOGE/USDT", Market.CRYPTO),

    # Mid caps - More volatile, bigger moves
    PairConfig("AVAX/USDT", Market.CRYPTO),
    PairConfig("LINK/USDT", Market.CRYPTO),
    PairConfig("SUI/USDT", Market.CRYPTO),
    PairConfig("PEPE/USDT", Market.CRYPTO),
]

# Risk Management
@dataclass
class RiskConfig:
    risk_per_trade: float = 0.01  # 1%
    max_daily_loss: float = 0.03  # 3%
    max_weekly_loss: float = 0.06  # 6%
    min_rr_ratio: float = 2.0  # Minimum 1:2 R:R
    max_concurrent_trades: int = 3


RISK = RiskConfig()


# ICT Detection Parameters
@dataclass
class ICTConfig:
    # Swing detection
    swing_lookback: int = 5  # Candles to look back for swing points

    # Order Block
    ob_max_age_candles: int = 50  # Max candles before OB expires
    ob_min_move_percent: float = 0.3  # Min % move after OB formation

    # Fair Value Gap
    fvg_min_size_percent: float = 0.1  # Min FVG size as % of price
    fvg_max_age_candles: int = 30  # Max candles before FVG expires

    # Fibonacci OTE
    ote_start: float = 0.62  # OTE zone start
    ote_end: float = 0.79  # OTE zone end

    # Premium/Discount
    equilibrium: float = 0.5  # 50% level


ICT = ICTConfig()


# Kill Zones (UTC times)
@dataclass
class KillZone:
    name: str
    start_hour: int
    end_hour: int
    pairs: List[str]


# Crypto Kill Zones - Based on traditional market overlap
# Crypto trades 24/7 but volume spikes during these windows
CRYPTO_PAIRS = [
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT",
    "BNB/USDT", "DOGE/USDT", "AVAX/USDT", "LINK/USDT",
    "SUI/USDT", "PEPE/USDT"
]

KILL_ZONES: List[KillZone] = [
    # Asia session - moderate volume
    KillZone("Asia", 0, 4, CRYPTO_PAIRS),

    # London open - volume picks up
    KillZone("London", 7, 11, CRYPTO_PAIRS),

    # NY open - highest volume (best for ICT)
    KillZone("NY Open", 13, 16, CRYPTO_PAIRS),

    # NY afternoon - still good volume
    KillZone("NY Afternoon", 16, 21, CRYPTO_PAIRS),
]


# API Configuration
@dataclass
class APIConfig:
    # Binance (crypto) - no API key needed for public data
    binance_base_url: str = "https://api.binance.com"

    # Alpha Vantage (forex) - free tier: 5 calls/min
    alpha_vantage_key: str = os.getenv("ALPHA_VANTAGE_KEY", "")
    alpha_vantage_base_url: str = "https://www.alphavantage.co/query"

    # Twelve Data (backup) - free tier: 800 calls/day
    twelve_data_key: str = os.getenv("TWELVE_DATA_KEY", "")
    twelve_data_base_url: str = "https://api.twelvedata.com"


API = APIConfig()


# Database
DATABASE_PATH = "data/candles.db"


# Scanning interval (seconds)
SCAN_INTERVAL = 60  # Check every minute


# Alert cooldown (seconds) - prevent spam
ALERT_COOLDOWN = 300  # 5 minutes between same alerts
