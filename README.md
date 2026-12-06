# NEBULA TRADER · QUANTUM AI

Read-only market analysis service with a web interface, Telegram bot, and historical backtests. The default free quote source is **biquote public market data**. These are indicative real-market quotes (Forex, Crypto, Metals, Indices and other listed instruments), not Deriv Synthetic or BinoDex OTC quotes, and biquote is a data provider rather than a broker.

## User interfaces

- Web Mini App: `/` and `/miniapp`
- Telegram bot: `@NebulaTrader_Quantum_Bot` (optional; requires `TELEGRAM_BOT_TOKEN`)
- Health: `/api/health`
- Quote connection status: `/api/status`

## Market data and signals

- Default provider: biquote public REST API at `https://biquote.io`; no API key or account required.
- The adapter reads the active instrument catalogue and 1m, 5m and 15m OHLC candles.
- The scanner prioritizes instruments currently receiving quotes and returns HOLD when quotes are stale or unavailable.
- The provider publishes public market data; it is not a binary-options broker and does not provide Rise/Fall contracts or trade execution.
- Analysis timeframes: 1m, 5m, 15m.
- Signal engine uses EMA 9/21/50, RSI(14), MACD histogram, ADX(14), ATR(14), candle momentum and local breakouts.
- BUY/SELL requires strict confluence; otherwise the result is HOLD.
- No account authorization, order placement, balance access, or automatic trading.

### Alternative providers

Set `DATA_PROVIDER=deriv` to use Deriv public Synthetic-market WebSocket data instead. This mode requires no account token for public quotes and retains Deriv's actual Rise/Fall contract metadata.

Set `DATA_PROVIDER=otcharts` for the legacy OTCharts/BinoDex adapter; it requires `OTCHARTS_API_KEY` and an eligible plan. The free OTCharts API tier is currently limited and paused, so it is not the recommended free default.

## Backtests

- `/backtest/run` — chronological one-candle historical signal test. Supports biquote candles (1m/5m/15m) and Deriv candles.
- The candle backtest uses up to 1,000 bars per instrument, enters at the next candle open and evaluates at that candle's close.
- Each instrument is split chronologically: first 70% of candle history is reported as train; the later 30% is reported separately as untouched out-of-sample (OOS) validation. No strategy tuning is performed on the OOS window.
- Accuracy includes wins and losses only (draws are shown separately); Wilson 95% confidence intervals and BUY/SELL splits are exported to the results CSV/JSON.
- `/backtest/durations` — Deriv-only multi-expiry test (15–300 seconds) using historical ticks and actual per-instrument Rise/Fall contract limits. It is not available in biquote mode because biquote does not publish equivalent binary contracts or deep paginated historical tick data.
- The GitHub Actions workflow `Deriv Synthetic duration mass backtest` explicitly sets `DATA_PROVIDER=deriv` and remains independent of the default biquote feed.
- Results are source-specific. Biquote's terms describe its quotes as indicative and without an uptime or accuracy warranty; results are not predictions.

## Render deployment

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Default `DATA_PROVIDER`: `biquote`
- Optional secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `OTCHARTS_API_KEY`
- Optional settings: `DATA_PROVIDER`, `MAX_SCAN_ASSETS` (default 100), `CANDLE_CACHE_SECONDS`.
- The Telegram webhook is configured at startup for `https://nebula-trader-site.onrender.com/telegram/webhook` when a bot token is present.

## Safety and limitations

A setup score is indicator confluence, not a probability of winning. Biquote data is indicative, may be delayed or incomplete, and has no service-level guarantee. Its real-market quotes are not BinoDex OTC prices and cannot validate a strategy for a different broker's synthetic/OTC feed. The candle backtest uses next-candle OHLC assumptions, not a broker's binary payout or actual execution. Historical results can be limited by data depth, missing candles, market closures, spread, latency and execution assumptions. Accuracy does not by itself establish profitability. Do not treat signals or backtest results as guaranteed income. The application is an analysis tool only and never places trades.
