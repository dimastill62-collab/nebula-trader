# NEBULA TRADER · QUANTUM AI

Read-only market analysis service with a web interface, Telegram bot, and historical backtests. The active quote source is **Deriv public Synthetic-market data**. These quotes are not BinoDex OTC quotes.

## User interfaces

- Web Mini App: `/` and `/miniapp`
- Telegram bot: `@NebulaTrader_Quantum_Bot`
- Health: `/api/health`
- Bot configuration status: `/api/bot-status`

## Market data and signals

- Public Deriv WebSocket: `wss://api.derivws.com/trading/v1/options/ws/public`
- Read-only requests: `active_symbols`, `ticks_history`, `contracts_for`
- No Deriv account token is required for public market quotes.
- Analysis timeframes: 1m, 5m, 15m.
- Rise/Fall expiries are read per instrument from `contracts_for`; the UI offers only durations supported by the selected instrument.
- Signal engine uses EMA 9/21/50, RSI(14), MACD histogram, ADX(14), ATR(14), candle momentum and local breakouts.
- BUY/SELL requires strict confluence; otherwise the result is HOLD.
- No account authorization, order placement, balance access, or automatic trading.

## Backtests

- `/backtest/run` — chronological one-candle historical signal test.
- `/backtest/durations` — one-minute signal evaluated at 15, 30, 45, 60, 90, 120, 180, 240 and 300 seconds, only where the instrument's Rise/Fall contract limits permit.
- The expiry test uses historical Deriv candles for indicator history and paginated historical ticks for entry/exit prices.
- Each instrument is split chronologically: first 70% of candle history is reported as train; the later 30% is reported separately as untouched out-of-sample (OOS) validation. No strategy tuning is performed on the OOS window.
- Accuracy includes wins and losses only (draws are shown separately); Wilson 95% confidence intervals and BUY/SELL splits are exported to the results CSV/JSON.
- Results are Deriv Synthetic data, not BinoDex OTC results. Past test results are not forecasts.

## Render deployment

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Required secret for Telegram: `TELEGRAM_BOT_TOKEN`
- Optional: `TELEGRAM_WEBHOOK_SECRET`, `MAX_SCAN_ASSETS`, `CANDLE_CACHE_SECONDS`, `DATA_PROVIDER`.
- `DATA_PROVIDER` defaults to `deriv`. OTCharts is legacy/optional and is not the active feed.
- The webhook is configured at startup for `https://nebula-trader-site.onrender.com/telegram/webhook`.

## Safety and limitations

A setup score is indicator confluence, not a probability of winning. Backtests can be limited by historical data availability, missing ticks, market gaps, and execution assumptions. Accuracy excludes draws and does not by itself establish profitability; payout, spread, latency, and out-of-sample performance matter. Do not treat signals or backtest results as guaranteed income. The application is an analysis tool only and never places trades.
