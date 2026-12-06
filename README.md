# NEBULA TRADER · QUANTUM AI

Read-only market analysis service with a web interface, optional Telegram bot, and historical backtests. The default free data source is **Deriv Synthetic public market data**. No Deriv account token is required for public quotes, active symbols, contract metadata, or historical tick requests.

## User interfaces

- Web Mini App: `/` and `/miniapp`
- Telegram bot: optional; requires `TELEGRAM_BOT_TOKEN`
- Health: `/api/health`
- Quote connection status: `/api/status`
- Standard candle backtest: `/backtest/run`
- Deriv multi-expiry historical tick backtest: `/backtest/durations`

## Default provider: Deriv Synthetic

- Public Deriv WebSocket market-data API; no authorization token needed for active symbols, ticks, tick history, candle history and `contracts_for`.
- Scanner restricts the catalogue to Deriv Synthetic indices; it does not mix in Forex, BinoDex OTC or other market classes.
- The scanner reads actual per-symbol Rise/Fall availability and allowed duration ranges.
- Candle analysis supports 1m, 5m and 15m; historical duration testing uses 1m signal candles and tick-accurate entry/exit quotes.
- Rise/Fall evaluation horizons: 15, 30, 45, 60, 90, 120, 180, 240 and 300 seconds, but each asset is tested only at durations actually supported by its Deriv contract metadata.
- Signal engine uses EMA, RSI(14), MACD histogram, ADX(14), ATR(14), candle momentum and local breakouts.
- BUY/SELL requires indicator confluence; otherwise HOLD.
- No account authorization, order placement, balance access, or automatic trading.

## Alternative providers

Set `DATA_PROVIDER=biquote` for free public indicative quotes from real markets (Forex, Crypto, Metals and Indices). Biquote is a quote provider, not a binary-options broker. It does not publish Deriv Rise/Fall contracts, so its candle backtests are research-only and cannot validate Deriv Synthetic signals.

Set `DATA_PROVIDER=otcharts` for the legacy OTCharts/BinoDex adapter; it requires `OTCHARTS_API_KEY` and an eligible plan. It is not the recommended free source.

## Backtests

### Deriv mass multi-expiry backtest

The GitHub Actions workflow `Deriv Synthetic duration mass backtest` runs `scripts/deriv_duration_backtest.py` with `DATA_PROVIDER=deriv` and writes JSON, summary CSV and per-asset diagnostics CSV artifacts.

- Default: all available Synthetic assets, up to 15,000 historical ticks per asset.
- Test horizons: nine durations from 15 to 300 seconds.
- Entry and expiry prices are selected from actual historical ticks, not approximated from candle highs/lows.
- The signal is generated from closed historical 1m candles.
- Results report train and later out-of-sample (OOS) windows, BUY/SELL splits, draws, Wilson 95% confidence intervals and maximum losing streak.
- Actual contract limits are read per symbol; unsupported durations are excluded.
- Historical data is requested in bounded pages and API calls must be paced to respect Deriv's rate limits.

The duration backtest can take a long time when all symbols and 15,000 ticks are selected. Use the workflow's `max_assets` and `tick_count` inputs for a faster smoke test before a full run.

### Candle backtest

`/backtest/run` provides a chronological candle-based check. It is separate from the tick-accurate multi-expiry backtest and should not be treated as an equivalent measure.

## Render deployment

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Default `DATA_PROVIDER`: `deriv`
- Optional secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `OTCHARTS_API_KEY`
- Optional settings: `DATA_PROVIDER`, `MAX_SCAN_ASSETS`, `CANDLE_CACHE_SECONDS`.

## Safety and limitations

A setup score is indicator confluence, not a probability of winning. Public historical data may be limited by retention, market availability, API limits, gaps and network failures. Backtest results depend on signal rules, sample size and execution assumptions; they do not guarantee future outcomes or profitability. The application is an analysis tool only and never places trades.
