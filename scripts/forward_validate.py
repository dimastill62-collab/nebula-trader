#!/usr/bin/env python3
"""Forward-only validation for the frozen CRASH200 BUY 30s candidate.

Only candles closing after the historical Strategy Lab run are eligible.
No strategy parameters are tuned from these forward outcomes.
"""
import bisect
import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["DATA_PROVIDER"] = "deriv"

import main
from strategy_lab import signal_for

SYMBOL = "CRASH200"
VARIANT = "trend_momentum"
DURATION = 30
# Previous all-market backtest finished at 2026-12-07 08:40 UTC.
FORWARD_START_EPOCH = 1796632800
OUT = ROOT / "backtest-results"
STATE_PATH = OUT / "forward-validation-state.json"
CSV_PATH = OUT / "forward-validation.csv"
FIELDS = ["candle_time", "entry_time", "exit_time", "symbol", "variant",
          "direction", "duration_seconds", "entry_price", "exit_price", "result"]


def load_state():
    if not STATE_PATH.exists():
        return {"last_candle_time": FORWARD_START_EPOCH - 60}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def main_cli():
    OUT.mkdir(exist_ok=True)
    if not CSV_PATH.exists():
        with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=FIELDS).writeheader()
    state = load_state()
    candles_data = main.deriv_candles(SYMBOL, 60, count=1000)
    candles = sorted(
        (c for c in candles_data.get("candles", []) if c.get("closed")),
        key=lambda c: int(c["time"])
    )
    if len(candles) < 70:
        raise RuntimeError("Not enough closed 1m candles for the frozen strategy.")

    ticks = main.deriv_tick_history(SYMBOL, count=10000)
    times = [int(x[0]) for x in ticks]
    prices = [float(x[1]) for x in ticks]
    latest_matured = times[-1] - DURATION
    last_processed = int(state.get("last_candle_time", FORWARD_START_EPOCH - 60))

    new_rows = []
    processed = last_processed
    for idx, candle in enumerate(candles):
        candle_time = int(candle["time"])
        close_time = candle_time + 60
        if candle_time < FORWARD_START_EPOCH or candle_time <= last_processed:
            continue
        if close_time > latest_matured:
            break

        # A signal is generated only from candles closed at this point.
        signal = signal_for(candles[:idx + 1], VARIANT)
        entry_idx = bisect.bisect_left(times, close_time)
        if entry_idx < len(times):
            entry_time, entry_price = times[entry_idx], prices[entry_idx]
            exit_idx = bisect.bisect_left(times, entry_time + DURATION)
            if exit_idx < len(times) and signal and signal.get("signal") == "BUY":
                exit_time, exit_price = times[exit_idx], prices[exit_idx]
                outcome = "DRAW" if exit_price == entry_price else (
                    "WIN" if exit_price > entry_price else "LOSS"
                )
                new_rows.append({
                    "candle_time": candle_time,
                    "entry_time": entry_time,
                    "exit_time": exit_time,
                    "symbol": SYMBOL,
                    "variant": VARIANT,
                    "direction": "BUY",
                    "duration_seconds": DURATION,
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "result": outcome,
                })
        # Advance even when no signal occurred; the candle is now fully assessed.
        processed = candle_time

    if new_rows:
        exists = CSV_PATH.exists()
        with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            if not exists:
                writer.writeheader()
            writer.writerows(new_rows)

    state["last_candle_time"] = processed
    state["symbol"] = SYMBOL
    state["variant"] = VARIANT
    state["duration_seconds"] = DURATION
    state["forward_start_epoch"] = FORWARD_START_EPOCH
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    rows = []
    if CSV_PATH.exists():
        with CSV_PATH.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    wins = sum(r["result"] == "WIN" for r in rows)
    losses = sum(r["result"] == "LOSS" for r in rows)
    draws = sum(r["result"] == "DRAW" for r in rows)
    resolved = wins + losses
    accuracy = round(100 * wins / resolved, 2) if resolved else None
    print(json.dumps({
        "status": "forward_validation_running",
        "symbol": SYMBOL,
        "variant": VARIANT,
        "direction": "BUY",
        "duration_seconds": DURATION,
        "new_samples": len(new_rows),
        "total_samples": len(rows),
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "accuracy": accuracy,
        "minimum_required": 100,
        "qualification": "PENDING" if resolved < 100 else "REVIEW_REQUIRED",
        "last_processed_candle": processed,
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main_cli()
