# NEBULA TRADER — Quantum AI

Read-only market analysis terminal for BinoDex OTC instruments.

## Current architecture

- FastAPI web application (main.py).
- OTCharts is the market-data provider for the BinoDex book.
- OTCHARTS_API_KEY is read only on the server and must never be exposed to the browser.
- Quantum AI signal engine calculates EMA 9/21/50, RSI(14), MACD histogram, ADX(14), ATR(14), recent candle momentum and local breakout checks from OHLC candles.
- BUY/SELL requires multiple agreeing conditions; otherwise the result is HOLD.
- No BinoDex login, SSID, order placement, balance access or automatic trading.

## Render configuration

- Build command: pip install -r requirements.txt
- Start command: uvicorn main:app --host 0.0.0.0 --port $PORT
- Required environment variable: OTCHARTS_API_KEY
- Optional: MAX_SCAN_ASSETS (defaults to 5), CANDLE_CACHE_SECONDS (defaults to 30).

## API routes

- /api/health — health check.
- /api/status — verifies OTCharts access to the BinoDex book and reports the number of scan instruments.
- /api/assets — returns the accessible BinoDex catalogue subset.
- /api/scan?timeframe=1m — analyzes the accessible instruments. Supported intervals: 30s, 1m, 5m, 15m.

## Important data limits

OTCharts is a third-party, read-only data provider, not an official BinoDex API. The provider's free tier is limited to five instruments and 200 requests during the first month; availability depends on the selected book and plan. The scanner caches candle responses briefly and does not poll candle history continuously. See https://otcharts.com/api and https://otcharts.com/binodex-api.

A setup score is a measure of indicator confluence, not a probability of winning or a verified accuracy rate. Measure performance with chronological out-of-sample backtests before relying on signals.
