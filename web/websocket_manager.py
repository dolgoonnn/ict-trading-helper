"""
WebSocket Manager - Handles real-time connections for live dashboard
"""
import asyncio
import json
from typing import Dict, Set, Optional
from datetime import datetime
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections and broadcasts"""

    def __init__(self):
        # Active connections by channel
        self.connections: Dict[str, Set[WebSocket]] = {
            "prices": set(),
            "alerts": set(),
            "analysis": set(),
        }
        self._price_task: Optional[asyncio.Task] = None
        self._analysis_task: Optional[asyncio.Task] = None

    async def connect(self, websocket: WebSocket, channel: str = "prices"):
        """Accept a new WebSocket connection"""
        await websocket.accept()
        if channel not in self.connections:
            self.connections[channel] = set()
        self.connections[channel].add(websocket)
        logger.info(f"WebSocket connected to channel: {channel}")

    async def disconnect(self, websocket: WebSocket, channel: str = "prices"):
        """Remove a WebSocket connection"""
        if channel in self.connections:
            self.connections[channel].discard(websocket)
            logger.info(f"WebSocket disconnected from channel: {channel}")

    async def broadcast(self, message: dict, channel: str = "prices"):
        """Broadcast message to all connections in a channel"""
        if channel not in self.connections:
            return

        disconnected = set()
        for websocket in self.connections[channel]:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to websocket: {e}")
                disconnected.add(websocket)

        # Clean up disconnected clients
        for ws in disconnected:
            self.connections[channel].discard(ws)

    async def send_personal(self, websocket: WebSocket, message: dict):
        """Send message to a specific client"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")

    async def start_price_feed(self):
        """Start real-time price feed"""
        from data import fetcher
        from config import PAIRS, Timeframe

        while True:
            try:
                prices = {}
                for pair in PAIRS:
                    df = fetcher.fetch(pair.symbol, pair.market, Timeframe.M1, limit=2)
                    if not df.empty:
                        current = df.iloc[-1]
                        prev = df.iloc[-2] if len(df) > 1 else df.iloc[-1]
                        change = ((current['close'] - prev['close']) / prev['close']) * 100

                        prices[pair.symbol] = {
                            "price": float(current['close']),
                            "open": float(current['open']),
                            "high": float(current['high']),
                            "low": float(current['low']),
                            "volume": float(current['volume']),
                            "change": round(change, 2),
                            "timestamp": datetime.utcnow().isoformat(),
                        }

                await self.broadcast({
                    "type": "prices",
                    "data": prices,
                    "timestamp": datetime.utcnow().isoformat(),
                }, channel="prices")

            except Exception as e:
                logger.error(f"Error in price feed: {e}")

            await asyncio.sleep(5)  # Update every 5 seconds

    async def start_analysis_feed(self):
        """Start real-time ICT analysis feed"""
        from data import fetcher
        from config import PAIRS, Timeframe
        from ict import (
            market_structure,
            order_block_detector,
            fvg_detector,
            liquidity_detector,
        )

        while True:
            try:
                analysis = {}

                for pair in PAIRS[:5]:  # Analyze top 5 pairs
                    df_4h = fetcher.fetch(pair.symbol, pair.market, Timeframe.H4, limit=100)
                    df_15m = fetcher.fetch(pair.symbol, pair.market, Timeframe.M15, limit=100)

                    if df_4h.empty or df_15m.empty:
                        continue

                    # Market structure
                    ms_4h = market_structure.analyze(df_4h)
                    ms_15m = market_structure.analyze(df_15m)

                    # Order blocks
                    obs = order_block_detector.analyze(df_15m)

                    # FVGs
                    fvgs = fvg_detector.analyze(df_15m)

                    # Liquidity
                    liq = liquidity_detector.analyze(df_15m)

                    analysis[pair.symbol] = {
                        "htf_bias": ms_4h['bias'].value,
                        "ltf_bias": ms_15m['bias'].value,
                        "bullish_obs": len(obs['active_bullish']),
                        "bearish_obs": len(obs['active_bearish']),
                        "bullish_fvgs": len(fvgs['active_bullish']),
                        "bearish_fvgs": len(fvgs['active_bearish']),
                        "buy_side_liq": len(liq['buy_side_levels']),
                        "sell_side_liq": len(liq['sell_side_levels']),
                        "recent_sweeps": len(liq['recent_sweeps']),
                        "latest_break": ms_15m['latest_break'].type.value if ms_15m['latest_break'] else None,
                    }

                await self.broadcast({
                    "type": "analysis",
                    "data": analysis,
                    "timestamp": datetime.utcnow().isoformat(),
                }, channel="analysis")

            except Exception as e:
                logger.error(f"Error in analysis feed: {e}")

            await asyncio.sleep(60)  # Update every minute


# Singleton instance
ws_manager = WebSocketManager()
