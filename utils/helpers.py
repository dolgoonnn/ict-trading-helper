"""
Utility Functions
"""
import logging
from typing import Optional
from datetime import datetime


def setup_logging(level: int = logging.INFO, log_file: Optional[str] = None):
    """Configure logging for the application"""
    format_str = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

    handlers = [logging.StreamHandler()]

    if log_file:
        handlers.append(logging.FileHandler(log_file))

    logging.basicConfig(
        level=level,
        format=format_str,
        handlers=handlers
    )

    # Reduce noise from external libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('ccxt').setLevel(logging.WARNING)
    logging.getLogger('telegram').setLevel(logging.WARNING)


def format_price(price: float, decimals: int = 5) -> str:
    """Format price for display"""
    return f"{price:.{decimals}f}"


def calculate_pips(price1: float, price2: float, is_jpy_pair: bool = False) -> float:
    """Calculate pips between two prices"""
    multiplier = 100 if is_jpy_pair else 10000
    return abs(price1 - price2) * multiplier


def is_jpy_pair(symbol: str) -> bool:
    """Check if symbol is a JPY pair"""
    return 'JPY' in symbol.upper()


def get_pip_value(symbol: str) -> float:
    """Get pip value for a symbol"""
    if is_jpy_pair(symbol):
        return 0.01
    return 0.0001


def format_pnl(pnl: float) -> str:
    """Format P&L for display"""
    sign = "+" if pnl >= 0 else ""
    return f"{sign}${pnl:.2f}"


def timestamp_to_str(ts: datetime, format: str = "%Y-%m-%d %H:%M") -> str:
    """Convert timestamp to string"""
    return ts.strftime(format) if ts else "N/A"
