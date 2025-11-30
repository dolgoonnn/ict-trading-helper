# System Usage Guide

## Quick Start

### 1. Install Dependencies

```bash
cd /Users/apple/projects/trading
pip install -r requirements.txt
```

### 2. Create Environment File

```bash
cp .env.example .env
```

Edit `.env` and add your keys (see Telegram Setup below).

### 3. Test the System

```bash
# Analyze BTC
python main.py analyze BTCUSDT

# Analyze forex pair
python main.py analyze EURUSD --market forex
```

---

## Commands Reference

### Analyze a Pair

Get complete ICT analysis for any pair.

```bash
# Crypto
python main.py analyze BTCUSDT
python main.py analyze ETHUSDT

# Forex
python main.py analyze EURUSD --market forex
python main.py analyze GBPUSD --market forex
```

**Output includes:**
- Market structure (bias, swing points, BOS/CHoCH)
- Active order blocks
- Active fair value gaps
- Liquidity levels and recent sweeps
- Fibonacci zones (OTE, premium/discount)
- Current session info

### Run Scanner Once

Check all configured pairs for alerts.

```bash
python main.py scan
```

### Run Continuous Scanner

Run 24/7 scanner with Telegram notifications.

```bash
python main.py run
```

Press `Ctrl+C` to stop.

### Run Backtest

Test strategy on historical data.

```bash
# Backtest crypto
python main.py backtest BTC/USDT

# Backtest forex
python main.py backtest EUR/USD --market forex
```

Results saved to `backtest_results/` folder.

### Debug Mode

Add `-d` for verbose logging.

```bash
python main.py analyze BTCUSDT -d
python main.py scan -d
```

---

## Telegram Setup

### Step 1: Create Bot

1. Open Telegram
2. Search for `@BotFather`
3. Send `/newbot`
4. Follow prompts to name your bot
5. Copy the **bot token** (looks like: `123456:ABC-DEF...`)

### Step 2: Get Chat ID

1. Start a chat with your new bot
2. Send any message to it
3. Run:

```bash
python -c "from config.telegram_config import get_chat_id; import asyncio; asyncio.run(get_chat_id())"
```

4. Copy the **chat ID** (a number like: `123456789`)

### Step 3: Configure

Edit `.env`:

```
TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
TELEGRAM_CHAT_ID=123456789
```

### Step 4: Test

```bash
python main.py run
```

You should receive a startup message in Telegram.

### Telegram Bot Commands

Once running, you can message your bot:

| Command | Description |
|---------|-------------|
| `/start` | Show bot info and chat ID |
| `/status` | Current session status |
| `/pairs` | List monitored pairs |
| `/help` | Show help |

---

## Configuration

### Modify Pairs

Edit `config/settings.py`:

```python
PAIRS: List[PairConfig] = [
    PairConfig("BTC/USDT", Market.CRYPTO),
    PairConfig("ETH/USDT", Market.CRYPTO),
    PairConfig("EUR/USD", Market.FOREX),
    PairConfig("GBP/USD", Market.FOREX),
    # Add more pairs here
]
```

### Modify Risk Settings

Edit `config/settings.py`:

```python
@dataclass
class RiskConfig:
    risk_per_trade: float = 0.01  # 1% risk
    max_daily_loss: float = 0.03  # 3% daily max
    min_rr_ratio: float = 2.0     # Minimum R:R
```

### Modify ICT Detection

Edit `config/settings.py`:

```python
@dataclass
class ICTConfig:
    swing_lookback: int = 5          # Swing detection sensitivity
    ob_max_age_candles: int = 50     # OB expiry
    fvg_min_size_percent: float = 0.1  # Min FVG size
    ote_start: float = 0.62          # OTE zone start
    ote_end: float = 0.79            # OTE zone end
```

### Modify Scan Interval

Edit `config/settings.py`:

```python
SCAN_INTERVAL = 60      # Check every 60 seconds
ALERT_COOLDOWN = 300    # 5 min between same alerts
```

---

## Alert Types

| Alert | Priority | Meaning |
|-------|----------|---------|
| CHoCH | HIGH | Change of character - potential reversal |
| BOS | MEDIUM | Break of structure - trend continuation |
| Liquidity Sweep | HIGH/CRITICAL | Stops taken, watch for reversal |
| Order Block | MEDIUM | New OB formed |
| FVG | LOW | New imbalance formed |
| Setup Alert | CRITICAL | Full confluence setup detected |

---

## Backtest Results

After running backtest, check `backtest_results/` folder:

```
backtest_results/
├── BTC_USDT/
│   ├── equity_curve.html      # Visual equity curve
│   ├── trade_distribution.html # R-multiple distribution
│   ├── monthly_returns.html   # Monthly P&L
│   └── trade_log.csv          # All trades
```

### Understanding Results

```
ACCOUNT
─────────────────────────
Initial Balance:     $1,000.00
Final Balance:       $1,234.56
Net P&L:             $234.56
Return:              23.46%

TRADES
─────────────────────────
Total Trades:        45
Winning Trades:      27
Losing Trades:       18
Win Rate:            60.0%

PERFORMANCE
─────────────────────────
Average Win:         $15.67
Average Loss:        $8.50
Average R:R:         2.3
Profit Factor:       1.84
Expectancy:          $5.21

RISK
─────────────────────────
Max Drawdown:        $85.00 (8.5%)
Max Consec. Losses:  4
```

**Good results:**
- Win rate > 50%
- Profit factor > 1.5
- Max drawdown < 15%
- Expectancy > $0

---

## Workflow Examples

### Daily Workflow

```bash
# Morning: Check what's happening
python main.py analyze BTCUSDT
python main.py analyze EURUSD --market forex

# Start scanner during your trading session
python main.py run

# When alert comes:
# 1. Check the pair manually
# 2. Verify against your checklist
# 3. If valid, execute trade
# 4. Journal the trade
```

### Weekend Workflow

```bash
# Review past week's trades
# Run backtests on different pairs

python main.py backtest BTC/USDT
python main.py backtest ETH/USDT
python main.py backtest EUR/USD --market forex

# Study the results
# Adjust strategy if needed
```

### Paper Trading Workflow

1. Run scanner: `python main.py run`
2. When alert comes, note it in journal
3. Track what would have happened
4. After 50+ paper trades, evaluate results
5. If profitable, consider small real trades

---

## Troubleshooting

### "No data" or empty analysis

```bash
# Check if API is working
python -c "from data import fetcher; print(fetcher.fetch_crypto('BTC/USDT', 'H4'))"
```

### Telegram not sending

1. Verify `.env` has correct token and chat ID
2. Make sure you messaged the bot first
3. Check logs with `-d` flag

### "Module not found"

```bash
pip install -r requirements.txt
```

### Rate limiting

The system has built-in delays. If you see rate limit errors:
- Wait a few minutes
- Reduce number of pairs in config

---

## File Structure Reference

```
trading/
├── config/
│   ├── settings.py        # Main configuration
│   └── telegram_config.py # Telegram settings
├── data/
│   ├── fetcher.py         # API data fetching
│   └── storage.py         # Database operations
├── ict/
│   ├── market_structure.py # Swing, BOS, CHoCH
│   ├── order_blocks.py     # OB detection
│   ├── fair_value_gaps.py  # FVG detection
│   ├── liquidity.py        # Liquidity levels
│   ├── fibonacci.py        # OTE zones
│   └── sessions.py         # Kill zones
├── alerts/
│   ├── conditions.py       # Alert logic
│   ├── scanner.py          # Multi-pair scanner
│   └── telegram_bot.py     # Notifications
├── backtest/
│   ├── engine.py           # Backtest simulator
│   └── visualize.py        # Charts
├── docs/
│   ├── TRADING_STRATEGY.md # Strategy guide
│   └── USAGE_GUIDE.md      # This file
├── utils/
│   └── helpers.py          # Utilities
├── main.py                 # Entry point
├── requirements.txt        # Dependencies
└── .env                    # Your API keys
```

---

## Next Steps

1. **Read** `docs/TRADING_STRATEGY.md` thoroughly
2. **Run** analysis on your pairs
3. **Set up** Telegram for alerts
4. **Paper trade** for at least 1 month
5. **Backtest** to understand expected performance
6. **Small real money** only after consistent demo results
