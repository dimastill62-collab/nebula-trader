# NEBULA TRADER · Demo Auto-Trading Setup

The auto-trader is disabled by default and has a hard-coded DEMO-only connection check. It trades only CRASH600 BUY/CALL using the existing `trend_momentum` signal, a 1-minute candle, 120-second expiry, and a fixed 1-unit stake.

## Required Deriv setup

1. Sign in to the Deriv developer dashboard at https://developers.deriv.com/.
2. Register a new **PAT** application and note its new App ID.
3. Create a Personal Access Token with the **trade** scope only. Do not grant payment or account-management permissions.
4. Copy the account ID for your **demo/virtual** Deriv Options account. It must be a demo account; the server rejects an OTP URL that points to the real endpoint.
5. Never paste the PAT into chat, GitHub, source code, or the browser page.

## Render environment variables

In Render → `nebula-trader-site` → Environment, add:

- `DERIV_API_TOKEN`: the PAT with `trade` scope
- `DERIV_APP_ID`: the new App ID from developers.deriv.com
- `DERIV_ACCOUNT_ID`: the demo account ID (not a real account ID)
- `DERIV_CURRENCY`: `USD` (Deriv Options accounts currently use USD)
- `DERIV_AUTO_TRADER_KEY`: a long random secret used only to protect Start/Stop controls
- `DERIV_AUTO_TRADING_ENABLED`: `true`

Save changes and wait for the Render deploy/restart. The service starts disarmed. It will not open a trade until the user enters the control key on `/auto-trader` and explicitly presses Start.

## Hard-coded safeguards

- Only the Deriv authenticated WebSocket URL whose path contains `/ws/demo` is accepted. A real-account URL is rejected.
- Only CRASH600 BUY/CALL is eligible.
- Strategy: `trend_momentum`, 1-minute closed candles, minimum score 4/5.
- Expiry: 120 seconds; stake: 1 USD.
- Maximum 3 contracts per manually started session.
- Stop after cumulative session P/L reaches -3 USD.
- No overlapping contracts; wait for each contract to close before another entry.
- If contract status cannot be confirmed after purchase, the engine disarms and blocks further entries.
- Restart/deploy does not automatically re-arm the trader.

## Important limitations

The current Render service is on a free plan. Free web services can spin down after inactivity, so this is not suitable for unattended 24/7 execution. Session counters are in memory and reset on process restart; because the service starts disarmed after restart, the user must inspect the Deriv demo portfolio before manually arming a new session.

This is a demo integration only, not a claim of profitability. The prior 85.54% result was a first, partly overlapping forward sample and is not proof of a stable edge.
