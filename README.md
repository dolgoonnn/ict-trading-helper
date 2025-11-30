# ICT Trading Alert System

Automated ICT (Inner Circle Trader) setup detection and alerting system.

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
python main.py analyze BTCUSDT
```

## Documentation

| Document | Description |
|----------|-------------|
| [Trading Strategy](docs/TRADING_STRATEGY.md) | Complete ICT trading methodology |
| [Usage Guide](docs/USAGE_GUIDE.md) | System commands and configuration |

## Commands

```bash
python main.py analyze BTCUSDT      # Analyze a pair
python main.py scan                  # Scan all pairs once
python main.py run                   # Continuous scanner + Telegram
python main.py backtest BTC/USDT    # Run backtest
```

## Features

- Market structure detection (BOS, CHoCH)
- Order block identification
- Fair value gap detection
- Liquidity sweep alerts
- Full ICT setup alerts with entry/SL/TP
- Telegram notifications
- Backtesting engine
