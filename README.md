# NEBULA TRADER — Telegram-only Quantum AI bot

NEBULA TRADER is delivered to users only through Telegram. The Render web service is a webhook receiver; it does not serve a user-facing website.

## Features

- Telegram commands: /start, /scan, /best, /help.
- Inline buttons for market scan and best current setup.
- Deriv public market-data WebSocket (read-only; no account token required for quotes).
- Historical one-minute, five-minute and fifteen-minute candles.
- Quantum AI confluence engine: EMA 9/21/50, RSI(14), MACD histogram, ADX(14), ATR(14), candle momentum and local breakouts.
- BUY/SELL requires multiple agreeing conditions; otherwise HOLD.
- No account authorization, order placement, balance access or automatic trading.

## Render configuration

- Build: pip install -r requirements.txt
- Start: uvicorn main:app --host 0.0.0.0 --port $PORT
- Required secrets: TELEGRAM_BOT_TOKEN.
- Optional: TELEGRAM_WEBHOOK_SECRET, MAX_SCAN_ASSETS (default 5), CANDLE_CACHE_SECONDS (default 30), DATA_PROVIDER (defaults to deriv).
- OTCHARTS_API_KEY is no longer required when DATA_PROVIDER=deriv.
- Webhook is configured automatically at startup to https://nebula-trader-site.onrender.com/telegram/webhook.
- The webhook endpoint verifies Telegram's secret-token header.

## Telegram commands

- /start — open the bot and show controls.
- /scan — scan the first available Deriv instruments using one-minute candles.
- /best — show the strongest BUY/SELL setup among scanned instruments.
- /help — help.

## Data limits and safety

Deriv public market-data endpoints expose active symbols, live ticks and historical candles over WebSocket without account authorization. The bot uses these endpoints read-only. Deriv prices are not BinoDex OTC prices; the strategy and backtests must be evaluated separately on Deriv data. The scanner does not place trades.

A setup score measures indicator confluence; it is not a probability of winning or verified accuracy. Run chronological out-of-sample backtests before relying on signals. The bot does not place trades.
