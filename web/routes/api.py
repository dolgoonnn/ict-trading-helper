"""
API Routes for Trading Dashboard
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from datetime import datetime, timedelta
from pydantic import BaseModel
import pandas as pd

router = APIRouter()


class PriceResponse(BaseModel):
    symbol: str
    price: float
    change: float
    high: float
    low: float
    volume: float
    timestamp: str


class AnalysisResponse(BaseModel):
    symbol: str
    htf_bias: str
    ltf_bias: str
    bullish_obs: int
    bearish_obs: int
    bullish_fvgs: int
    bearish_fvgs: int
    score: int


class PaperTrade(BaseModel):
    symbol: str
    direction: str  # long/short
    entry_price: float
    stop_loss: float
    take_profit: float
    size: float


# In-memory paper trading state (would use DB in production)
paper_trades = []
paper_balance = 10000.0  # Starting virtual balance


@router.get("/pairs")
async def get_pairs():
    """Get all monitored trading pairs"""
    from config import PAIRS
    return {
        "pairs": [
            {
                "symbol": p.symbol,
                "market": p.market.value,
                "htf": p.htf.value,
                "ltf": p.ltf.value,
            }
            for p in PAIRS
        ]
    }


@router.get("/prices")
async def get_prices():
    """Get current prices for all pairs"""
    from config import PAIRS, Timeframe
    from data import fetcher

    prices = []
    for pair in PAIRS:
        try:
            df = fetcher.fetch(pair.symbol, pair.market, Timeframe.M15, limit=2)
            if not df.empty:
                current = df.iloc[-1]
                prev = df.iloc[-2] if len(df) > 1 else current
                change = ((current['close'] - prev['close']) / prev['close']) * 100

                prices.append({
                    "symbol": pair.symbol,
                    "price": float(current['close']),
                    "change": round(change, 2),
                    "high": float(current['high']),
                    "low": float(current['low']),
                    "volume": float(current['volume']),
                    "timestamp": datetime.utcnow().isoformat(),
                })
        except Exception as e:
            continue

    return {"prices": prices}


@router.get("/analysis/{symbol}")
async def get_analysis(symbol: str):
    """Get full ICT analysis for a symbol"""
    from config import PAIRS, Market, Timeframe
    from data import fetcher
    from ict import (
        market_structure,
        order_block_detector,
        fvg_detector,
        liquidity_detector,
        fibonacci_analyzer,
    )

    # Find pair config
    symbol = symbol.replace("_", "/").upper()
    pair = next((p for p in PAIRS if p.symbol == symbol), None)

    if not pair:
        raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")

    # Fetch data
    df_4h = fetcher.fetch(symbol, pair.market, Timeframe.H4, limit=200)
    df_15m = fetcher.fetch(symbol, pair.market, Timeframe.M15, limit=200)

    if df_4h.empty or df_15m.empty:
        raise HTTPException(status_code=500, detail="Failed to fetch market data")

    # Market structure
    ms_4h = market_structure.analyze(df_4h)
    ms_15m = market_structure.analyze(df_15m)

    # Order blocks
    obs = order_block_detector.analyze(df_15m)

    # FVGs
    fvgs = fvg_detector.analyze(df_15m)

    # Liquidity
    liq = liquidity_detector.analyze(df_15m)

    # Fibonacci
    fib = fibonacci_analyzer.analyze_with_swings(
        df_15m, ms_15m['swing_highs'], ms_15m['swing_lows'], ms_4h['bias']
    )

    current_price = float(df_15m.iloc[-1]['close'])

    return {
        "symbol": symbol,
        "current_price": current_price,
        "market_structure": {
            "htf_bias": ms_4h['bias'].value,
            "ltf_bias": ms_15m['bias'].value,
            "swing_highs_4h": len(ms_4h['swing_highs']),
            "swing_lows_4h": len(ms_4h['swing_lows']),
            "swing_highs_15m": len(ms_15m['swing_highs']),
            "swing_lows_15m": len(ms_15m['swing_lows']),
            "latest_break": ms_15m['latest_break'].type.value if ms_15m['latest_break'] else None,
        },
        "order_blocks": {
            "bullish": [
                {"low": ob.zone_low, "high": ob.zone_high, "strength": getattr(ob, 'strength', 1)}
                for ob in obs['active_bullish'][:5]
            ],
            "bearish": [
                {"low": ob.zone_low, "high": ob.zone_high, "strength": getattr(ob, 'strength', 1)}
                for ob in obs['active_bearish'][:5]
            ],
        },
        "fvgs": {
            "bullish": [
                {"low": fvg.gap_low, "high": fvg.gap_high}
                for fvg in fvgs['active_bullish'][:5]
            ],
            "bearish": [
                {"low": fvg.gap_low, "high": fvg.gap_high}
                for fvg in fvgs['active_bearish'][:5]
            ],
        },
        "liquidity": {
            "buy_side": [{"price": l.price, "touch_count": l.touch_count} for l in liq['buy_side_levels'][:5]],
            "sell_side": [{"price": l.price, "touch_count": l.touch_count} for l in liq['sell_side_levels'][:5]],
            "recent_sweeps": len(liq['recent_sweeps']),
        },
        "fibonacci": {
            "in_ote": bool(fib.get('in_ote', False)),
            "is_premium": bool(fib.get('is_premium', False)),
            "is_discount": bool(fib.get('is_discount', False)),
            "current_position": str(fib.get('current_position', 'N/A')),
        },
    }


@router.get("/analysis")
async def get_all_analysis():
    """Get analysis summary for all pairs"""
    from config import PAIRS, Timeframe
    from data import fetcher
    from ict import market_structure, order_block_detector, fvg_detector

    results = []

    for pair in PAIRS:
        try:
            df_4h = fetcher.fetch(pair.symbol, pair.market, Timeframe.H4, limit=100)
            df_15m = fetcher.fetch(pair.symbol, pair.market, Timeframe.M15, limit=100)

            if df_4h.empty or df_15m.empty:
                continue

            ms_4h = market_structure.analyze(df_4h)
            ms_15m = market_structure.analyze(df_15m)
            obs = order_block_detector.analyze(df_15m)
            fvgs = fvg_detector.analyze(df_15m)

            # Calculate confluence score
            score = 0
            if ms_4h['bias'].value == ms_15m['bias'].value:
                score += 30  # Aligned bias
            if ms_15m['latest_break']:
                score += 20  # Recent structure break
            score += min(len(obs['active_bullish']) + len(obs['active_bearish']), 3) * 10
            score += min(len(fvgs['active_bullish']) + len(fvgs['active_bearish']), 3) * 10

            results.append({
                "symbol": pair.symbol,
                "htf_bias": ms_4h['bias'].value,
                "ltf_bias": ms_15m['bias'].value,
                "bullish_obs": len(obs['active_bullish']),
                "bearish_obs": len(obs['active_bearish']),
                "bullish_fvgs": len(fvgs['active_bullish']),
                "bearish_fvgs": len(fvgs['active_bearish']),
                "score": min(score, 100),
            })

        except Exception as e:
            continue

    # Sort by score
    results.sort(key=lambda x: x['score'], reverse=True)
    return {"analysis": results}


@router.get("/candles/{symbol}")
async def get_candles(
    symbol: str,
    timeframe: str = "15m",
    limit: int = Query(default=100, le=500)
):
    """Get OHLCV candle data for charting"""
    from config import PAIRS, Timeframe
    from data import fetcher

    symbol = symbol.replace("_", "/").upper()
    pair = next((p for p in PAIRS if p.symbol == symbol), None)

    if not pair:
        raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")

    # Map timeframe string to enum
    tf_map = {
        "1m": Timeframe.M1,
        "5m": Timeframe.M5,
        "15m": Timeframe.M15,
        "1h": Timeframe.H1,
        "4h": Timeframe.H4,
        "1d": Timeframe.D1,
    }
    tf = tf_map.get(timeframe, Timeframe.M15)

    df = fetcher.fetch(symbol, pair.market, tf, limit=limit)

    if df.empty:
        raise HTTPException(status_code=500, detail="Failed to fetch candle data")

    candles = []
    for idx, row in df.iterrows():
        candles.append({
            "time": int(idx.timestamp()),
            "open": float(row['open']),
            "high": float(row['high']),
            "low": float(row['low']),
            "close": float(row['close']),
            "volume": float(row['volume']),
        })

    return {"symbol": symbol, "timeframe": timeframe, "candles": candles}


@router.get("/session")
async def get_session_info():
    """Get current trading session info"""
    from ict import session_analyzer

    info = session_analyzer.get_session_summary()

    return {
        "current_time": info['current_time'].strftime('%H:%M UTC'),
        "day_of_week": info['day_of_week'],
        "is_trading_time": info['is_trading_time'],
        "active_sessions": [s.name for s in info['active_sessions']],
    }


@router.get("/alerts/recent")
async def get_recent_alerts(limit: int = Query(default=20, le=100)):
    """Get recent alerts"""
    from alerts import scanner

    # Get recent alerts from scanner cache
    alerts = getattr(scanner, '_recent_alerts', [])[-limit:]

    return {
        "alerts": [
            {
                "symbol": a.symbol,
                "message": a.message,
                "priority": a.priority.name,
                "timestamp": a.timestamp.isoformat() if hasattr(a, 'timestamp') else datetime.utcnow().isoformat(),
            }
            for a in alerts
        ]
    }


# Paper Trading Endpoints
@router.get("/paper/balance")
async def get_paper_balance():
    """Get paper trading balance"""
    global paper_balance, paper_trades

    open_pnl = 0
    for trade in paper_trades:
        if trade.get('status') == 'open':
            # Calculate unrealized P&L
            # Would need current price here
            pass

    return {
        "balance": paper_balance,
        "open_trades": len([t for t in paper_trades if t.get('status') == 'open']),
        "total_trades": len(paper_trades),
    }


@router.post("/paper/trade")
async def create_paper_trade(trade: PaperTrade):
    """Create a new paper trade"""
    global paper_trades, paper_balance

    trade_dict = trade.dict()
    trade_dict['id'] = len(paper_trades) + 1
    trade_dict['status'] = 'open'
    trade_dict['entry_time'] = datetime.utcnow().isoformat()
    trade_dict['pnl'] = 0

    paper_trades.append(trade_dict)

    return {"message": "Trade created", "trade": trade_dict}


@router.post("/paper/close/{trade_id}")
async def close_paper_trade(trade_id: int, exit_price: float):
    """Close a paper trade"""
    global paper_trades, paper_balance

    trade = next((t for t in paper_trades if t['id'] == trade_id), None)
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")

    if trade['status'] != 'open':
        raise HTTPException(status_code=400, detail="Trade already closed")

    # Calculate P&L
    if trade['direction'] == 'long':
        pnl = (exit_price - trade['entry_price']) * trade['size']
    else:
        pnl = (trade['entry_price'] - exit_price) * trade['size']

    trade['status'] = 'closed'
    trade['exit_price'] = exit_price
    trade['exit_time'] = datetime.utcnow().isoformat()
    trade['pnl'] = pnl

    paper_balance += pnl

    return {
        "message": "Trade closed",
        "trade": trade,
        "new_balance": paper_balance,
    }


@router.get("/paper/trades")
async def get_paper_trades():
    """Get all paper trades"""
    return {"trades": paper_trades, "balance": paper_balance}


@router.post("/paper/reset")
async def reset_paper_trading():
    """Reset paper trading account"""
    global paper_trades, paper_balance
    paper_trades = []
    paper_balance = 10000.0
    return {"message": "Paper trading reset", "balance": paper_balance}


# Historical data for replay
@router.get("/replay/data/{symbol}")
async def get_replay_data(
    symbol: str,
    timeframe: str = "15m",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get historical data for trade replay"""
    from config import PAIRS, Timeframe
    from data import fetcher

    symbol = symbol.replace("_", "/").upper()
    pair = next((p for p in PAIRS if p.symbol == symbol), None)

    if not pair:
        raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")

    tf_map = {
        "1m": Timeframe.M1,
        "5m": Timeframe.M5,
        "15m": Timeframe.M15,
        "1h": Timeframe.H1,
        "4h": Timeframe.H4,
        "1d": Timeframe.D1,
    }
    tf = tf_map.get(timeframe, Timeframe.M15)

    # Fetch historical data
    df = fetcher.fetch(symbol, pair.market, tf, limit=500)

    if df.empty:
        raise HTTPException(status_code=500, detail="Failed to fetch replay data")

    candles = []
    for idx, row in df.iterrows():
        candles.append({
            "time": int(idx.timestamp()),
            "open": float(row['open']),
            "high": float(row['high']),
            "low": float(row['low']),
            "close": float(row['close']),
            "volume": float(row['volume']),
        })

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": candles,
        "total": len(candles),
    }
