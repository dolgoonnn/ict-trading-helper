#!/usr/bin/env python3
"""
ICT Trading Alert System - Main Entry Point

Commands:
    python main.py analyze BTCUSDT     # Analyze a specific pair
    python main.py scan                # Run scanner once
    python main.py run                 # Continuous scanner + Telegram
    python main.py backtest BTC/USDT   # Run backtest

    python main.py dashboard           # Daily trading dashboard
    python main.py mtf                 # Multi-timeframe dashboard
    python main.py calendar            # Economic calendar
    python main.py stats               # Performance analytics
    python main.py checklist           # Interactive pre-trade checklist
    python main.py risk                # Risk manager status
    python main.py chart BTCUSDT       # Generate ICT chart

    python main.py journal add         # Add trade to journal
    python main.py journal list        # List recent trades
    python main.py journal close ID    # Close trade by ID

    python main.py web                 # Start live web dashboard
    python main.py paperbot            # Run paper trading bot
    python main.py paperbot status     # Show paper bot status
    python main.py paperbot reset      # Reset paper trading account
"""
import asyncio
import argparse
import logging
import sys
from datetime import datetime

from utils import setup_logging
from config import PAIRS, Market, Timeframe
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
    session_analyzer,
)
from alerts import scanner, telegram_bot, alert_callback
from backtest import backtest_engine, visualize_result

logger = logging.getLogger(__name__)


def parse_symbol(symbol: str, market_type: str = "crypto") -> tuple:
    """Parse symbol string to proper format"""
    market = Market.CRYPTO if market_type.lower() == "crypto" else Market.FOREX

    if '/' not in symbol:
        symbol = symbol.upper()
        if market == Market.CRYPTO:
            if symbol.endswith('USDT'):
                symbol = symbol[:-4] + '/USDT'
            elif symbol.endswith('BUSD'):
                symbol = symbol[:-4] + '/BUSD'
            elif symbol.endswith('USD'):
                symbol = symbol[:-3] + '/USD'
            else:
                symbol = symbol + '/USDT'
        else:
            symbol = symbol[:3] + '/' + symbol[3:]

    return symbol, market


def analyze_pair(symbol: str, market_type: str = "crypto"):
    """Analyze a single pair and print results"""
    symbol, market = parse_symbol(symbol, market_type)

    print(f"\n{'='*60}")
    print(f"ANALYZING: {symbol}")
    print(f"{'='*60}")

    print("\nFetching data...")
    df_4h = fetcher.fetch(symbol, market, Timeframe.H4, limit=200)
    df_15m = fetcher.fetch(symbol, market, Timeframe.M15, limit=200)

    if df_4h.empty or df_15m.empty:
        print("Failed to fetch data")
        return

    print(f"4H candles: {len(df_4h)}")
    print(f"15M candles: {len(df_15m)}")

    current_price = df_15m.iloc[-1]['close']
    print(f"\nCurrent Price: {current_price}")

    # Market Structure (4H)
    print(f"\n{'-'*60}")
    print("MARKET STRUCTURE (4H)")
    print(f"{'-'*60}")

    ms_4h = market_structure.analyze(df_4h)
    print(f"Bias: {ms_4h['bias'].value.upper()}")
    print(f"Swing Highs: {len(ms_4h['swing_highs'])}")
    print(f"Swing Lows: {len(ms_4h['swing_lows'])}")

    if ms_4h['swing_highs']:
        print(f"Last Swing High: {ms_4h['swing_highs'][-1].price:.5f}")
    if ms_4h['swing_lows']:
        print(f"Last Swing Low: {ms_4h['swing_lows'][-1].price:.5f}")

    if ms_4h['latest_break']:
        lb = ms_4h['latest_break']
        print(f"Latest Break: {lb.type.value.upper()} - {lb.direction.value}")

    # Market Structure (15M)
    print(f"\n{'-'*60}")
    print("MARKET STRUCTURE (15M)")
    print(f"{'-'*60}")

    ms_15m = market_structure.analyze(df_15m)
    print(f"Bias: {ms_15m['bias'].value.upper()}")

    if ms_15m['latest_break']:
        lb = ms_15m['latest_break']
        print(f"Latest Break: {lb.type.value.upper()} - {lb.direction.value}")

    # Order Blocks
    print(f"\n{'-'*60}")
    print("ORDER BLOCKS (15M)")
    print(f"{'-'*60}")

    ob_result = order_block_detector.analyze(df_15m)
    print(f"Active Bullish OBs: {len(ob_result['active_bullish'])}")
    print(f"Active Bearish OBs: {len(ob_result['active_bearish'])}")

    for ob in ob_result['active_bullish'][:3]:
        print(f"  Bullish OB: {ob.zone_low:.5f} - {ob.zone_high:.5f}")
    for ob in ob_result['active_bearish'][:3]:
        print(f"  Bearish OB: {ob.zone_low:.5f} - {ob.zone_high:.5f}")

    # Fair Value Gaps
    print(f"\n{'-'*60}")
    print("FAIR VALUE GAPS (15M)")
    print(f"{'-'*60}")

    fvg_result = fvg_detector.analyze(df_15m)
    print(f"Active Bullish FVGs: {len(fvg_result['active_bullish'])}")
    print(f"Active Bearish FVGs: {len(fvg_result['active_bearish'])}")

    # Liquidity
    print(f"\n{'-'*60}")
    print("LIQUIDITY (15M)")
    print(f"{'-'*60}")

    liq_result = liquidity_detector.analyze(df_15m)
    print(f"Buy-side Levels: {len(liq_result['buy_side_levels'])}")
    print(f"Sell-side Levels: {len(liq_result['sell_side_levels'])}")
    print(f"Recent Sweeps: {len(liq_result['recent_sweeps'])}")

    if liq_result['nearest_buy_side']:
        print(f"Nearest Buy-side: {liq_result['nearest_buy_side'].price:.5f}")
    if liq_result['nearest_sell_side']:
        print(f"Nearest Sell-side: {liq_result['nearest_sell_side'].price:.5f}")

    # Fibonacci
    print(f"\n{'-'*60}")
    print("FIBONACCI / OTE")
    print(f"{'-'*60}")

    fib_result = fibonacci_analyzer.analyze_with_swings(
        df_15m, ms_15m['swing_highs'], ms_15m['swing_lows'], ms_4h['bias']
    )

    print(f"Position: {fib_result.get('current_position', 'N/A')}")
    print(f"In OTE: {'Yes' if fib_result.get('in_ote') else 'No'}")
    print(f"Premium: {'Yes' if fib_result.get('is_premium') else 'No'}")
    print(f"Discount: {'Yes' if fib_result.get('is_discount') else 'No'}")

    # Session Info
    print(f"\n{'-'*60}")
    print("SESSION INFO")
    print(f"{'-'*60}")

    session_info = session_analyzer.get_session_summary()
    print(f"Current Time: {session_info['current_time'].strftime('%H:%M UTC')}")
    print(f"Day: {session_info['day_of_week']}")
    print(f"Trading Time: {'Yes' if session_info['is_trading_time'] else 'No'}")

    active = [s.name for s in session_info['active_sessions']]
    print(f"Active Sessions: {', '.join(active) if active else 'None'}")

    print(f"\n{'='*60}\n")


async def run_scanner_once():
    """Run scanner once"""
    print("Running scanner...")
    alerts = await scanner.scan_all_pairs()

    if alerts:
        print(f"\nFound {len(alerts)} alerts:")
        for alert in alerts:
            print(f"  [{alert.priority.name}] {alert.symbol}: {alert.message}")
    else:
        print("No alerts generated")


async def run_continuous():
    """Run continuous scanner with Telegram"""
    print("Starting continuous scanner with Telegram alerts...")
    print("Press Ctrl+C to stop")

    await telegram_bot.initialize()

    if telegram_bot.bot and telegram_bot.chat_id:
        await telegram_bot.send_startup_message()

    await scanner.run_continuous(callback=alert_callback)


def run_backtest(symbol: str = "BTC/USDT", market_type: str = "crypto"):
    """Run backtest"""
    symbol, market = parse_symbol(symbol, market_type)

    print(f"Running backtest for {symbol}...")

    result = backtest_engine.run_backtest(
        symbol=symbol,
        market=market,
        htf=Timeframe.H4,
        ltf=Timeframe.M15,
        lookback_periods=500
    )

    viz = visualize_result(result)
    viz.generate_report(f"backtest_results/{symbol.replace('/', '_')}")


def run_dashboard():
    """Show daily dashboard"""
    from dashboard import daily_dashboard
    daily_dashboard.print_dashboard()


def run_mtf_dashboard():
    """Show multi-timeframe dashboard"""
    from dashboard import mtf_dashboard
    mtf_dashboard.print_dashboard()


def run_calendar():
    """Show economic calendar"""
    from dashboard import economic_calendar
    economic_calendar.print_calendar()


def run_stats(days: int = 30):
    """Show performance statistics"""
    from dashboard import performance_analytics
    performance_analytics.print_full_report(days)


def run_checklist():
    """Run interactive pre-trade checklist"""
    from tools import pre_trade_checklist
    result = pre_trade_checklist.run_interactive()
    return result


def run_risk_status():
    """Show risk manager status"""
    from tools import risk_manager
    risk_manager.print_status()


def run_chart(symbol: str, market_type: str = "crypto"):
    """Generate ICT chart"""
    from dashboard import chart_visualizer

    symbol, market = parse_symbol(symbol, market_type)
    save_path = f"charts/{symbol.replace('/', '_')}_analysis.html"

    fig = chart_visualizer.create_full_analysis_chart(
        symbol, market, Timeframe.M15, save_path=save_path
    )

    if fig:
        print(f"Chart saved to {save_path}")
        print("Open in browser to view interactive chart")


def run_journal_command(action: str, trade_id: int = None):
    """Handle journal commands"""
    from journal import trade_journal, JournalEntry

    if action == "list":
        trades = trade_journal.get_recent_trades(20)
        if trades.empty:
            print("No trades in journal")
            return

        print("\n" + "=" * 70)
        print(f"{'RECENT TRADES':^70}")
        print("=" * 70)

        for _, trade in trades.iterrows():
            status_emoji = {'win': '✅', 'loss': '❌', 'open': '⏳'}.get(trade['status'], '?')
            print(f"\n#{trade['id']} | {trade['symbol']} | {trade['direction'].upper()}")
            print(f"   {status_emoji} {trade['status']} | P&L: ${trade['pnl']:.2f} ({trade['pnl_r']:.1f}R)")
            print(f"   Entry: {trade['entry_price']} | Date: {trade['date']}")

    elif action == "add":
        print("\n" + "=" * 50)
        print("ADD TRADE TO JOURNAL")
        print("=" * 50)

        symbol = input("\nSymbol (e.g., BTC/USDT): ").strip()
        direction = input("Direction (long/short): ").strip().lower()
        entry_price = float(input("Entry price: "))
        stop_loss = float(input("Stop loss: "))
        take_profit = float(input("Take profit: "))

        htf_bias = input("HTF Bias (bullish/bearish): ").strip().lower()
        liquidity = input("Liquidity swept? (y/n): ").strip().lower() == 'y'
        choch = input("CHoCH confirmed? (y/n): ").strip().lower() == 'y'
        entry_type = input("Entry type (ob/fvg/ote): ").strip().lower()

        session = input("Session (london/ny): ").strip().lower()
        notes = input("Setup notes: ").strip()

        entry = JournalEntry(
            symbol=symbol,
            direction=direction,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            htf_bias=htf_bias,
            liquidity_swept=liquidity,
            choch_confirmed=choch,
            entry_type=entry_type,
            session=session,
            setup_notes=notes,
            entry_time=datetime.now().strftime('%H:%M')
        )

        trade_id = trade_journal.add_trade(entry)
        print(f"\n✅ Trade #{trade_id} added to journal")

    elif action == "close" and trade_id:
        exit_price = float(input("Exit price: "))
        lessons = input("Lessons learned: ").strip()

        result = trade_journal.close_trade(
            trade_id,
            exit_price=exit_price,
            lessons_learned=lessons
        )

        if result:
            emoji = '✅' if result['status'] == 'win' else '❌'
            print(f"\n{emoji} Trade closed: {result['status'].upper()}")
            print(f"P&L: ${result['pnl']:.2f} ({result['pnl_r']:.1f}R)")

            # Update risk manager
            from tools import risk_manager
            risk_manager.record_trade(result['pnl'])
        else:
            print("Trade not found")

    elif action == "show" and trade_id:
        trade_journal.print_trade_summary(trade_id)


def main():
    parser = argparse.ArgumentParser(
        description="ICT Trading Alert System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py analyze BTCUSDT
  python main.py dashboard
  python main.py mtf
  python main.py checklist
  python main.py chart ETHUSDT
  python main.py journal add
  python main.py journal close 5
        """
    )

    parser.add_argument(
        "command",
        choices=[
            "analyze", "scan", "run", "backtest",
            "dashboard", "mtf", "calendar", "stats",
            "checklist", "risk", "chart", "journal",
            "web", "paperbot"
        ],
        help="Command to run"
    )
    parser.add_argument(
        "args",
        nargs="*",
        help="Additional arguments"
    )
    parser.add_argument(
        "--market", "-m",
        choices=["crypto", "forex"],
        default="crypto",
        help="Market type"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Number of days for stats"
    )
    parser.add_argument(
        "--debug", "-d",
        action="store_true",
        help="Enable debug logging"
    )

    args = parser.parse_args()

    level = logging.DEBUG if args.debug else logging.INFO
    setup_logging(level)

    # Execute command
    cmd = args.command

    if cmd == "analyze":
        symbol = args.args[0] if args.args else "BTC/USDT"
        analyze_pair(symbol, args.market)

    elif cmd == "scan":
        asyncio.run(run_scanner_once())

    elif cmd == "run":
        try:
            asyncio.run(run_continuous())
        except KeyboardInterrupt:
            print("\nScanner stopped")

    elif cmd == "backtest":
        symbol = args.args[0] if args.args else "BTC/USDT"
        run_backtest(symbol, args.market)

    elif cmd == "dashboard":
        run_dashboard()

    elif cmd == "mtf":
        run_mtf_dashboard()

    elif cmd == "calendar":
        run_calendar()

    elif cmd == "stats":
        run_stats(args.days)

    elif cmd == "checklist":
        run_checklist()

    elif cmd == "risk":
        run_risk_status()

    elif cmd == "chart":
        symbol = args.args[0] if args.args else "BTC/USDT"
        run_chart(symbol, args.market)

    elif cmd == "journal":
        action = args.args[0] if args.args else "list"
        trade_id = int(args.args[1]) if len(args.args) > 1 else None
        run_journal_command(action, trade_id)

    elif cmd == "web":
        run_web_server()

    elif cmd == "paperbot":
        action = args.args[0] if args.args else "run"
        run_paperbot_command(action)


def run_web_server(host: str = "0.0.0.0", port: int = 8000):
    """Start the live web dashboard server"""
    import uvicorn
    from web.app import app

    print(f"\nStarting ICT Trading Dashboard...")
    print(f"Open http://localhost:{port} in your browser")
    print(f"Press Ctrl+C to stop\n")

    uvicorn.run(app, host=host, port=port, log_level="info")


def run_paperbot_command(action: str):
    """Handle paper trading bot commands"""
    from paper_bot import paper_bot

    if action == "status":
        paper_bot.print_status()

    elif action == "reset":
        confirm = input("Reset paper trading account? This will clear all trades. (y/n): ")
        if confirm.lower() == 'y':
            paper_bot.reset()
            print("Paper trading account reset")

    elif action == "run":
        print("\nStarting Paper Trading Bot...")
        print("Bot will auto-execute trades based on ICT signals")
        print("Press Ctrl+C to stop\n")

        try:
            asyncio.run(paper_bot.run())
        except KeyboardInterrupt:
            paper_bot.stop()
            print("\nPaper bot stopped")

    else:
        print(f"Unknown action: {action}")
        print("Available actions: run, status, reset")


if __name__ == "__main__":
    main()
