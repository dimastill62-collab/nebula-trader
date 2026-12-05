# NEBULA TRADER — Telegram-only Quantum AI bot

NEBULA TRADER is delivered to users only through Telegram. The Render web service is a private-purpose webhook receiver; it does not serve a user-facing website.

## Features

- Telegram commands: /start, /scan, /best, /help.
- Inline buttons for market scan and best current setup.
- OTCharts read-only BinoDex candles.
- Quantum AI confluence engine: EMA 9/21/50, RSI(14), MACD histogram, ADX(14), ATR(14), candle momentum and local breakouts.
- BUY/SELL requires multiple agreeing conditions; otherwise HOLD.
- No BinoDex login, SSID, order placement, balance access or automatic trading.

## Render configuration

- Build: pip install -r requirements.txt
- Start: uvicorn main:app --host 0.0.0.0 --port $PORT
- Required secrets: OTCHARTS_API_KEY, TELEGRAM_BOT_TOKEN.
- Optional: TELEGRAM_WEBHOOK_SECRET, MAX_SCAN_ASSETS (default 5), CANDLE_CACHE_SECONDS (default 30).
- Webhook is configured automatically at startup to https://nebula-trader-site.onrender.com/telegram/webhook.
- The webhook endpoint verifies Telegram's secret-token header.

## Telegram commands

- /start — open the bot and show controls.
- /scan — scan the accessible BinoDex instruments on 1-minute candles.
- /best — show the strongest BUY/SELL setup among scanned instruments.
- /help — help.

## Data limits and safety

OTCharts is a third-party read-only market-data provider, not an official BinoDex API. Its available markets and request limits depend on the user's OTCharts plan. The default scanner is limited to five assets to avoid exhausting the current free-tier allowance. Candle and venue responses are cached.

A setup score measures indicator confluence; it is not a probability of winning or verified accuracy. Run chronological out-of-sample backtests before relying on signals. The bot does not place trades.
