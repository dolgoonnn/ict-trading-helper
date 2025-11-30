"""
Data Fetcher - Retrieves candle data from various APIs
"""
import ccxt
import pandas as pd
import requests
import ssl
import os
from datetime import datetime, timedelta
from typing import Optional, List
import time

from config.settings import API, Market, Timeframe

# Handle SSL issues (corporate proxies, etc.)
SSL_VERIFY = os.getenv('SSL_VERIFY', 'true').lower() != 'false'
if not SSL_VERIFY:
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class DataFetcher:
    """Fetches OHLCV data from crypto and forex APIs"""

    def __init__(self):
        # Initialize Binance for crypto (no auth needed for public data)
        self.binance = ccxt.binance({
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'},
            'verify': SSL_VERIFY,
        })

    def _timeframe_to_ms(self, tf: Timeframe) -> int:
        """Convert timeframe to milliseconds"""
        mapping = {
            Timeframe.M1: 60 * 1000,
            Timeframe.M5: 5 * 60 * 1000,
            Timeframe.M15: 15 * 60 * 1000,
            Timeframe.H1: 60 * 60 * 1000,
            Timeframe.H4: 4 * 60 * 60 * 1000,
            Timeframe.D1: 24 * 60 * 60 * 1000,
        }
        return mapping.get(tf, 60 * 1000)

    def fetch_crypto(
        self,
        symbol: str,
        timeframe: Timeframe,
        limit: int = 500,
        since: Optional[int] = None
    ) -> pd.DataFrame:
        """
        Fetch crypto OHLCV data from Binance

        Args:
            symbol: Trading pair (e.g., 'BTC/USDT')
            timeframe: Candle timeframe
            limit: Number of candles (max 1000)
            since: Start timestamp in ms (optional)

        Returns:
            DataFrame with OHLCV data
        """
        try:
            ohlcv = self.binance.fetch_ohlcv(
                symbol,
                timeframe=timeframe.value,
                limit=limit,
                since=since
            )

            df = pd.DataFrame(
                ohlcv,
                columns=['timestamp', 'open', 'high', 'low', 'close', 'volume']
            )
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            df['symbol'] = symbol
            df['timeframe'] = timeframe.value

            return df

        except Exception as e:
            print(f"Error fetching {symbol} from Binance: {e}")
            return pd.DataFrame()

    def fetch_forex_alphavantage(
        self,
        symbol: str,
        timeframe: Timeframe,
        outputsize: str = "compact"
    ) -> pd.DataFrame:
        """
        Fetch forex OHLCV data from Alpha Vantage

        Args:
            symbol: Currency pair (e.g., 'EUR/USD')
            timeframe: Candle timeframe (limited options)
            outputsize: 'compact' (100) or 'full' (full history)

        Returns:
            DataFrame with OHLCV data
        """
        if not API.alpha_vantage_key:
            print("Warning: Alpha Vantage API key not set. Using demo data.")
            return self._generate_demo_forex_data(symbol, timeframe)

        from_currency, to_currency = symbol.split('/')

        # Alpha Vantage FREE tier only supports FX_DAILY
        # Intraday (FX_INTRADAY) requires premium subscription
        # For intraday timeframes, we use demo data based on daily patterns
        if timeframe in [Timeframe.M1, Timeframe.M5, Timeframe.M15, Timeframe.H1]:
            # Free tier doesn't support intraday - use demo data
            return self._generate_demo_forex_data(symbol, timeframe)

        if timeframe == Timeframe.H4:
            # Alpha Vantage doesn't have 4H, use daily and resample
            function = "FX_DAILY"
            params = {
                "function": function,
                "from_symbol": from_currency,
                "to_symbol": to_currency,
                "outputsize": outputsize,
                "apikey": API.alpha_vantage_key,
            }
            time_key = "Time Series FX (Daily)"
        else:
            function = "FX_DAILY"
            params = {
                "function": function,
                "from_symbol": from_currency,
                "to_symbol": to_currency,
                "outputsize": outputsize,
                "apikey": API.alpha_vantage_key,
            }
            time_key = "Time Series FX (Daily)"

        try:
            response = requests.get(API.alpha_vantage_base_url, params=params)
            data = response.json()

            if "Error Message" in data:
                print(f"Alpha Vantage error: {data['Error Message']}")
                return pd.DataFrame()

            if time_key not in data and "Time Series FX (Daily)" in data:
                time_key = "Time Series FX (Daily)"

            if time_key not in data:
                # Try to find the correct key
                for key in data.keys():
                    if "Time Series" in key:
                        time_key = key
                        break
                else:
                    print(f"Could not find time series data in response")
                    return pd.DataFrame()

            time_series = data[time_key]

            df = pd.DataFrame.from_dict(time_series, orient='index')
            df.index = pd.to_datetime(df.index)
            df = df.sort_index()

            # Rename columns
            df.columns = ['open', 'high', 'low', 'close']
            df = df.astype(float)
            df['volume'] = 0  # Forex doesn't have volume from Alpha Vantage
            df['symbol'] = symbol
            df['timeframe'] = timeframe.value

            return df

        except Exception as e:
            print(f"Error fetching {symbol} from Alpha Vantage: {e}")
            return pd.DataFrame()

    def _generate_demo_forex_data(
        self,
        symbol: str,
        timeframe: Timeframe,
        periods: int = 500
    ) -> pd.DataFrame:
        """Generate demo forex data for testing without premium API"""
        import numpy as np

        # Base prices for different pairs
        base_prices = {
            'EUR/USD': 1.0550,
            'GBP/USD': 1.2680,
            'XAU/USD': 2650.00,  # Gold
            'USD/JPY': 149.50,
            'AUD/USD': 0.6550,
        }
        base = base_prices.get(symbol, 1.0)

        # Use hour-based seed so data changes but is consistent within the hour
        seed = int(datetime.utcnow().strftime('%Y%m%d%H'))
        np.random.seed(seed)

        # Different volatility for different pairs
        volatility = 0.002 if 'XAU' in symbol else 0.001
        returns = np.random.randn(periods) * volatility
        prices = base * np.exp(np.cumsum(returns))

        # Create OHLCV
        tf_minutes = {
            Timeframe.M1: 1,
            Timeframe.M5: 5,
            Timeframe.M15: 15,
            Timeframe.H1: 60,
            Timeframe.H4: 240,
            Timeframe.D1: 1440,
        }
        minutes = tf_minutes.get(timeframe, 15)

        end_time = datetime.utcnow()
        timestamps = pd.date_range(
            end=end_time,
            periods=periods,
            freq=f'{minutes}min'
        )

        df = pd.DataFrame(index=timestamps)
        df['close'] = prices

        # Generate OHLC from close
        volatility = 0.0005
        df['high'] = df['close'] * (1 + np.abs(np.random.randn(periods)) * volatility)
        df['low'] = df['close'] * (1 - np.abs(np.random.randn(periods)) * volatility)
        df['open'] = df['close'].shift(1).fillna(df['close'])
        df['volume'] = 0
        df['symbol'] = symbol
        df['timeframe'] = timeframe.value

        return df[['open', 'high', 'low', 'close', 'volume', 'symbol', 'timeframe']]

    def fetch(
        self,
        symbol: str,
        market: Market,
        timeframe: Timeframe,
        limit: int = 500
    ) -> pd.DataFrame:
        """
        Unified fetch method that routes to appropriate API

        Args:
            symbol: Trading pair
            market: Market type (crypto/forex)
            timeframe: Candle timeframe
            limit: Number of candles

        Returns:
            DataFrame with OHLCV data
        """
        if market == Market.CRYPTO:
            return self.fetch_crypto(symbol, timeframe, limit)
        else:
            return self.fetch_forex_alphavantage(symbol, timeframe)

    def fetch_multiple_timeframes(
        self,
        symbol: str,
        market: Market,
        timeframes: List[Timeframe],
        limit: int = 500
    ) -> dict:
        """
        Fetch data for multiple timeframes

        Returns:
            Dict mapping timeframe to DataFrame
        """
        result = {}
        for tf in timeframes:
            result[tf] = self.fetch(symbol, market, tf, limit)
            time.sleep(0.2)  # Rate limiting
        return result


# Singleton instance
fetcher = DataFetcher()
