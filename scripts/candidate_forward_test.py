#!/usr/bin/env python3
"""Forward-only confirmation for the pre-registered CRASH600 BUY candidate.

Candidate fixed before this run: aligned 1m/5m precision BUY, 120-second expiry.
Only the latest 300 closed one-minute candles are evaluated. This script does
not tune thresholds and does not modify the live scanner.
"""
import bisect
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["DATA_PROVIDER"] = "deriv"

import main
from strategy_lab import precision_signal_for

SYMBOL = "CRASH600"
DURATION_SECONDS = 120
CANDLES_WINDOW = 1000
TICK_COUNT = 100000
MINIMUM_TRADES = 30


def wilson(wins, losses):
    n = wins + losses
    if not n:
        return None, None
    p = wins / n
    z = 1.96
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round(100 * (center - half), 2), round(100 * (center + half), 2)


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def main_cli():
    out_dir = Path("backtest-results")
    out_dir.mkdir(exist_ok=True)
    output_path = out_dir / "candidate-forward-crash600.json"
    result = {
        "status": "starting",
        "provider": "Deriv public tick history · Synthetic markets",
        "symbol": SYMBOL,
        "candidate": "aligned_1m_5m precision BUY",
        "expiry_seconds": DURATION_SECONDS,
        "candles_window": CANDLES_WINDOW,
        "tick_count_requested": TICK_COUNT,
        "minimum_trades_for_interpretation": MINIMUM_TRADES,
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Pre-registered forward confirmation. This first run may overlap the discovery sample; only later non-overlapping daily windows count as independent confirmation.",
        "trades": [],
    }
    try:
        supported = {
            x["seconds"]
            for x in main.deriv_rise_fall_durations(SYMBOL).get("durations", [])
        }
        if DURATION_SECONDS not in supported:
            raise RuntimeError(f"{SYMBOL} does not currently support {DURATION_SECONDS}s Rise/Fall")

        candle_data = main.deriv_candles(SYMBOL, 60, count=1000)
        candles = sorted(
            (c for c in candle_data.get("candles", []) if c.get("closed")),
            key=lambda c: int(c["time"]),
        )
        if len(candles) < 120:
            raise RuntimeError(f"Only {len(candles)} closed candles returned")

        ticks = main.deriv_tick_history(SYMBOL, TICK_COUNT)
        if not ticks or len(ticks) < 100:
            raise RuntimeError(f"Insufficient tick history: {len(ticks) if ticks else 0}")
        times = [int(x[0]) for x in ticks]
        prices = [float(x[1]) for x in ticks]

        first_idx = max(69, len(candles) - CANDLES_WINDOW)
        result["candle_window_start_utc"] = iso(int(candles[first_idx]["time"]))
        result["candle_window_end_utc"] = iso(int(candles[-1]["time"]) + 60)
        result["ticks_received"] = len(ticks)
        result["tick_window_start_utc"] = iso(times[0])
        result["tick_window_end_utc"] = iso(times[-1])

        raw_wins = raw_losses = raw_draws = skipped = 0
        raw_trades = []
        for idx in range(first_idx, len(candles)):
            candle = candles[idx]
            close_time = int(candle["time"]) + 60
            entry_idx = bisect.bisect_left(times, close_time)
            if entry_idx >= len(times):
                skipped += 1
                continue
            entry_time, entry_price = times[entry_idx], prices[entry_idx]
            if entry_time < times[0]:
                skipped += 1
                continue
            sig = precision_signal_for(candles[: idx + 1])
            if not sig or sig.get("signal") != "BUY" or int(sig.get("score", 0)) < 5:
                continue
            exit_idx = bisect.bisect_left(times, entry_time + DURATION_SECONDS)
            if exit_idx >= len(times):
                skipped += 1
                continue
            exit_time, exit_price = times[exit_idx], prices[exit_idx]
            if exit_price > entry_price:
                outcome = "WIN"
                raw_wins += 1
            elif exit_price < entry_price:
                outcome = "LOSS"
                raw_losses += 1
            else:
                outcome = "DRAW"
                raw_draws += 1
            raw_trades.append({
                "candle_close_utc": iso(close_time),
                "entry_time_utc": iso(entry_time),
                "exit_time_utc": iso(exit_time),
                "entry_price": entry_price,
                "exit_price": exit_price,
                "outcome": outcome,
            })

        # Contracts last two minutes but signals are evaluated every minute.
        # The primary metric therefore counts sequential, non-overlapping trades only.
        accepted = []
        next_allowed_entry = 0
        overlap_excluded = 0
        for trade in raw_trades:
            entry_ts = int(datetime.fromisoformat(trade["entry_time_utc"]).timestamp())
            exit_ts = int(datetime.fromisoformat(trade["exit_time_utc"]).timestamp())
            if entry_ts < next_allowed_entry:
                overlap_excluded += 1
                continue
            accepted.append(trade)
            next_allowed_entry = exit_ts

        wins = sum(t["outcome"] == "WIN" for t in accepted)
        losses = sum(t["outcome"] == "LOSS" for t in accepted)
        draws = sum(t["outcome"] == "DRAW" for t in accepted)
        n = wins + losses
        low, high = wilson(wins, losses)
        raw_n = raw_wins + raw_losses
        raw_low, raw_high = wilson(raw_wins, raw_losses)
        result.update({
            "status": "completed" if n >= MINIMUM_TRADES else "insufficient_sample",
            "signals": len(accepted),
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "decisive_trades": n,
            "win_rate": round(100 * wins / n, 2) if n else None,
            "ci95_low": low,
            "ci95_high": high,
            "raw_signals_including_overlaps": len(raw_trades),
            "raw_wins": raw_wins,
            "raw_losses": raw_losses,
            "raw_draws": raw_draws,
            "raw_win_rate": round(100 * raw_wins / raw_n, 2) if raw_n else None,
            "raw_ci95_low": raw_low,
            "raw_ci95_high": raw_high,
            "overlapping_signals_excluded": overlap_excluded,
            "skipped_due_to_tick_boundary": skipped,
            "trades": accepted,
            "primary_metric": "Non-overlapping sequential contracts only",
        })
        if accepted:
            result["first_trade_utc"] = accepted[0]["entry_time_utc"]
            result["last_trade_utc"] = accepted[-1]["entry_time_utc"]
    except Exception as exc:
        result.update({"status": "error", "error": str(exc)[:500]})

    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "trades"}, ensure_ascii=False, indent=2))
    if result["status"] == "error":
        raise SystemExit(1)


if __name__ == "__main__":
    main_cli()
