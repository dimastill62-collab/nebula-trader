#!/usr/bin/env python3
"""Compare pre-registered signal variants on Deriv Synthetic tick history.

The same per-asset candles/ticks are reused across variants. Parameters are fixed
before the run; train is reported separately from the chronological 30% OOS tail.
This is research only and does not change the live signal engine.
"""
import argparse
import csv
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATA_PROVIDER"] = "deriv"
import main

DURATIONS = (15, 30, 45, 60, 90, 120, 180, 240, 300)
VARIANTS = ("baseline_strict", "relaxed_confluence", "trend_momentum",
            "breakout_confirmed", "pullback_trend", "aligned_1m_5m")


def wilson(w, l):
    n = w + l
    if not n:
        return None, None
    p = w / n
    z = 1.96
    den = 1 + z*z/n
    center = (p + z*z/(2*n))/den
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return round(100*(center-half), 2), round(100*(center+half), 2)


def signal_for(candles, variant):
    if len(candles) < 70:
        return None
    window = candles[-120:]
    closes = [float(c["close"]) for c in window]
    last, prev = window[-1], window[-2]
    e9 = main.ema(closes[-60:], 9)
    e21 = main.ema(closes[-60:], 21)
    e50 = main.ema(closes[-60:], 50)
    prev_e21 = main.ema(closes[-61:-1], 21)
    rsi = main.rsi_value(closes)
    macd = main.macd_hist(closes)
    atr = main.atr_value(window)
    adx = main.adx_value(window)
    close, op = float(last["close"]), float(last["open"])
    body = close-op
    atr_safe = max(float(atr), 1e-12)
    prev_close = float(prev["close"])
    two_bullish = body > 0 and prev_close > float(prev["open"])
    two_bearish = body < 0 and prev_close < float(prev["open"])
    bull_trend = e9 > e21 > e50 and e21 > prev_e21
    bear_trend = e9 < e21 < e50 and e21 < prev_e21
    bull_candle = body > 0 and abs(body) >= 0.10*atr_safe and close > e9 and not two_bearish
    bear_candle = body < 0 and abs(body) >= 0.10*atr_safe and close < e9 and not two_bullish
    bull_break = close > max(float(c["high"]) for c in window[-11:-1])
    bear_break = close < min(float(c["low"]) for c in window[-11:-1])
    bull_macd, bear_macd = macd > 0, macd < 0

    if variant == "baseline_strict":
        return main.historical_signal(candles, "1m", 60)

    if variant == "aligned_1m_5m":
        return precision_signal_for(candles)

    if variant == "relaxed_confluence":
        bull = [bull_trend, bull_macd, 50 <= rsi <= 70, adx >= 18, body > 0 and abs(body) >= .05*atr_safe and close > e9 and not two_bearish]
        bear = [bear_trend, bear_macd, 30 <= rsi <= 50, adx >= 18, body < 0 and abs(body) >= .05*atr_safe and close < e9 and not two_bullish]
        if sum(bull) >= 4 and sum(bull) > sum(bear):
            return {"signal": "BUY", "score": sum(bull)}
        if sum(bear) >= 4 and sum(bear) > sum(bull):
            return {"signal": "SELL", "score": sum(bear)}
        return None

    if variant == "trend_momentum":
        bull = [bull_trend, bull_macd, 45 <= rsi <= 72, adx >= 16,
                body > 0 and close > e9 and not two_bearish]
        bear = [bear_trend, bear_macd, 28 <= rsi <= 55, adx >= 16,
                body < 0 and close < e9 and not two_bullish]
        if sum(bull) >= 4 and sum(bull) > sum(bear):
            return {"signal": "BUY", "score": sum(bull)}
        if sum(bear) >= 4 and sum(bear) > sum(bull):
            return {"signal": "SELL", "score": sum(bear)}
        return None

    if variant == "breakout_confirmed":
        bull = bull_trend and bull_macd and 50 <= rsi <= 68 and adx >= 20 and bull_candle and bull_break
        bear = bear_trend and bear_macd and 32 <= rsi <= 50 and adx >= 20 and bear_candle and bear_break
        if bull and not bear:
            return {"signal": "BUY", "score": 6}
        if bear and not bull:
            return {"signal": "SELL", "score": 6}
        return None

    if variant == "pullback_trend":
        bull = bull_trend and bull_macd and 48 <= rsi <= 63 and adx >= 16 and close > e21 and body > 0 and close > e9
        bear = bear_trend and bear_macd and 37 <= rsi <= 52 and adx >= 16 and close < e21 and body < 0 and close < e9
        if bull and not bear:
            return {"signal": "BUY", "score": 5}
        if bear and not bull:
            return {"signal": "SELL", "score": 5}
        return None

    raise ValueError("Unknown strategy variant: " + variant)


def aggregate_candles(candles, interval_seconds=300):
    """Aggregate complete, contiguous closed 1m candles into higher-timeframe bars."""
    groups = {}
    for candle in candles:
        ts = int(candle["time"])
        bucket = (ts // interval_seconds) * interval_seconds
        groups.setdefault(bucket, []).append(candle)
    result = []
    step = 60
    expected = interval_seconds // step
    for bucket, rows in sorted(groups.items()):
        rows = sorted(rows, key=lambda x: int(x["time"]))
        times = [int(x["time"]) for x in rows]
        if len(rows) != expected or times != list(range(bucket, bucket + interval_seconds, step)):
            continue
        result.append({
            "time": bucket,
            "open": float(rows[0]["open"]),
            "high": max(float(x["high"]) for x in rows),
            "low": min(float(x["low"]) for x in rows),
            "close": float(rows[-1]["close"]),
            "closed": True,
        })
    return result


def precision_signal_for(candles_1m, candles_5m=None):
    """Confluence gate: 1m momentum and 5m trend must agree in either direction.

    This is a signal-quality filter, not a 90% accuracy claim. Both CALL/BUY
    and PUT/SELL are evaluated so the backtest does not bake in a bullish bias.
    """
    one_minute = signal_for(candles_1m, "trend_momentum")
    if not one_minute:
        return None
    direction = str(one_minute.get("signal", "")).upper()
    if direction not in ("BUY", "SELL") or int(one_minute.get("score", 0)) < 5:
        return None
    higher_bars = candles_5m if candles_5m is not None else aggregate_candles(candles_1m)
    five_minute = signal_for(higher_bars, "trend_momentum")
    if not five_minute or str(five_minute.get("signal", "")).upper() != direction:
        return None
    if int(five_minute.get("score", 0)) < 4:
        return None
    return {
        "signal": direction,
        "score": int(one_minute.get("score", 0)),
        "higher_timeframe": direction,
        "higher_score": int(five_minute.get("score", 0)),
        "filter_mode": "aligned_1m_5m",
    }


def blank_bucket():
    return {"signals": 0, "wins": 0, "losses": 0, "draws": 0}


def main_cli():
    p = argparse.ArgumentParser()
    p.add_argument("--max-assets", type=int, default=0)
    p.add_argument("--tick-count", type=int, default=15000)
    p.add_argument("--symbols", type=str, default="", help="Comma-separated market symbols to validate")
    args = p.parse_args()
    if args.max_assets < 0 or not 1000 <= args.tick_count <= 30000:
        p.error("max-assets must be >=0; tick-count must be 1000..30000")

    symbols, total = main.get_catalogue()
    if args.symbols.strip():
        requested = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
        available = {str(x.get("symbol") or x.get("underlying_symbol") or "").upper() for x in symbols}
        missing = [x for x in requested if x not in available]
        if missing:
            p.error("unknown symbols: " + ", ".join(missing))
        wanted = set(requested)
        symbols = [x for x in symbols if str(x.get("symbol") or x.get("underlying_symbol") or "").upper() in wanted]
    if args.max_assets:
        symbols = symbols[:args.max_assets]
    summary = {v: {d: {"train": blank_bucket(), "test": blank_bucket(),
                       "by_direction": {period: {"BUY": blank_bucket(), "SELL": blank_bucket()}
                                        for period in ("train", "test")}}
                   for d in DURATIONS} for v in VARIANTS}
    asset_rows, errors, unsupported, done = [], [], [], 0

    for item in symbols:
        symbol = item.get("symbol") or item.get("underlying_symbol")
        if not symbol:
            done += 1
            continue
        try:
            supported = {x["seconds"] for x in main.deriv_rise_fall_durations(symbol).get("durations", [])}
            use_durations = [d for d in DURATIONS if d in supported]
            if not use_durations:
                unsupported.append(symbol)
                done += 1
                print(f"[lab] {done}/{len(symbols)} {symbol}: no supported 30/60/120s", flush=True)
                continue
            data = main.deriv_candles(symbol, 60, count=1000)
            candles = sorted((c for c in data.get("candles", []) if c.get("closed")),
                             key=lambda c: int(c["time"]))
            ticks = main.deriv_tick_history(symbol, args.tick_count)
            times, prices = [x[0] for x in ticks], [x[1] for x in ticks]
            if len(candles) < 120:
                raise RuntimeError(f"only {len(candles)} closed candles")
            split = max(70, int(len(candles)*.70))
            local = {(v,d): {"train": blank_bucket(), "test": blank_bucket(),
                             "by_direction": {period: {"BUY": blank_bucket(), "SELL": blank_bucket()}
                                               for period in ("train", "test")}}
                     for v in VARIANTS for d in use_durations}
            for idx in range(69, len(candles)):
                prefix = candles[:idx+1]
                close_time = int(candles[idx]["time"])+60
                if close_time < times[0]:
                    continue
                entry_idx = __import__("bisect").bisect_left(times, close_time)
                if entry_idx >= len(times):
                    continue
                entry_time, entry_price = times[entry_idx], prices[entry_idx]
                period = "train" if idx < split else "test"
                for variant in VARIANTS:
                    sig = signal_for(prefix, variant)
                    if not sig:
                        continue
                    direction = sig["signal"]
                    for duration in use_durations:
                        exit_idx = __import__("bisect").bisect_left(times, entry_time+duration)
                        if exit_idx >= len(times):
                            continue
                        exit_price = prices[exit_idx]
                        bucket = local[(variant,duration)][period]
                        side = local[(variant,duration)]["by_direction"][period][direction]
                        bucket["signals"] += 1
                        side["signals"] += 1
                        if exit_price == entry_price:
                            bucket["draws"] += 1; side["draws"] += 1
                        elif (exit_price > entry_price and direction == "BUY") or (exit_price < entry_price and direction == "SELL"):
                            bucket["wins"] += 1; side["wins"] += 1
                        else:
                            bucket["losses"] += 1; side["losses"] += 1

            for (variant, duration), values in local.items():
                row = {"symbol": symbol, "variant": variant, "seconds": duration}
                for period in ("train", "test"):
                    b = values[period]
                    n = b["wins"]+b["losses"]
                    lo, hi = wilson(b["wins"], b["losses"])
                    row.update({f"{period}_{k}": b[k] for k in ("signals","wins","losses","draws")})
                    row[f"{period}_accuracy"] = round(100*b["wins"]/n,2) if n else None
                    row[f"{period}_ci_low"], row[f"{period}_ci_high"] = lo, hi
                    for direction in ("BUY", "SELL"):
                        b = values["by_direction"][period][direction]
                        n = b["wins"] + b["losses"]
                        lo, hi = wilson(b["wins"], b["losses"])
                        row.update({f"{period}_{direction.lower()}_{k}": b[k]
                                    for k in ("signals", "wins", "losses", "draws")})
                        row[f"{period}_{direction.lower()}_accuracy"] = round(100*b["wins"]/n, 2) if n else None
                        row[f"{period}_{direction.lower()}_ci_low"] = lo
                        row[f"{period}_{direction.lower()}_ci_high"] = hi
                asset_rows.append(row)
        except Exception as exc:
            message = str(exc)
            if "нет экспираций" in message.lower() or "no rise/fall" in message.lower() or "duration" in message.lower() and "not" in message.lower():
                unsupported.append(symbol)
            else:
                errors.append({"symbol": symbol, "error": message[:220]})
        done += 1
        print(f"[lab] {done}/{len(symbols)} {symbol}", flush=True)

    for row in asset_rows:
        v, d = row["variant"], row["seconds"]
        for period in ("train","test"):
            b = summary[v][d][period]
            for k in ("signals","wins","losses","draws"):
                b[k] += row[f"{period}_{k}"]
        # The direction detail is separately accumulated from the same raw outcome.
    for row in asset_rows:
        v, d = row["variant"], row["seconds"]
        for period in ("train", "test"):
            for direction in ("buy", "sell"):
                b = summary[v][d]["by_direction"][period][direction.upper()]
                for k in ("signals", "wins", "losses", "draws"):
                    b[k] += row.get(f"{period}_{direction}_{k}", 0)


    result = {"status": "completed" if done == len(symbols) else "partial",
              "provider": "Deriv public tick history · Synthetic markets",
              "assets_total": len(symbols), "assets_done": done, "errors": errors,
              "unsupported_assets": unsupported, "tick_count_per_asset": args.tick_count,
              "durations": [], "direction_totals": []}
    for variant in VARIANTS:
        for duration in DURATIONS:
            item = summary[variant][duration]
            train, test = item["train"], item["test"]
            tn = test["wins"]+test["losses"]
            lo, hi = wilson(test["wins"], test["losses"])
            result["durations"].append({
                "variant": variant, "seconds": duration,
                "train": train, "test": test,
                "train_accuracy": round(100*train["wins"]/(train["wins"]+train["losses"]),2) if train["wins"]+train["losses"] else None,
                "test_accuracy": round(100*test["wins"]/tn,2) if tn else None,
                "test_ci_low": lo, "test_ci_high": hi,
                "by_direction": item["by_direction"]
            })
            for period in ("train", "test"):
                for direction in ("BUY", "SELL"):
                    b = item["by_direction"][period][direction]
                    n = b["wins"] + b["losses"]
                    dlo, dhi = wilson(b["wins"], b["losses"])
                    result["direction_totals"].append({
                        "variant": variant, "seconds": duration, "period": period,
                        "direction": direction, **b,
                        "accuracy": round(100*b["wins"]/n, 2) if n else None,
                        "ci_low": dlo, "ci_high": dhi
                    })
    out = Path("backtest-results"); out.mkdir(exist_ok=True)
    (out/"strategy-lab.json").write_text(json.dumps({**result,"asset_results":asset_rows},ensure_ascii=False,indent=2),encoding="utf-8")
    fields = ["variant","seconds","train_signals","train_wins","train_losses","train_draws","train_accuracy",
              "test_signals","test_wins","test_losses","test_draws","test_accuracy","test_ci_low","test_ci_high"]
    with (out/"strategy-lab-summary.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for row in result["durations"]:
            w.writerow({"variant":row["variant"],"seconds":row["seconds"],
                        **{f"{p}_{k}":row[p][k] for p in ("train","test") for k in ("signals","wins","losses","draws")},
                        "train_accuracy":row["train_accuracy"],"test_accuracy":row["test_accuracy"],
                        "test_ci_low":row["test_ci_low"],"test_ci_high":row["test_ci_high"]})
    with (out/"strategy-lab-assets.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(asset_rows[0]) if asset_rows else ["symbol","variant","seconds"]); w.writeheader(); w.writerows(asset_rows)

    # A compact, direction-aware OOS leaderboard. A high percentage on a tiny
    # sample is deliberately not treated as a qualified candidate.
    leaderboard = []
    for row in asset_rows:
        for direction in ("buy", "sell"):
            n = int(row.get(f"test_{direction}_wins", 0) or 0) + int(row.get(f"test_{direction}_losses", 0) or 0)
            wins = int(row.get(f"test_{direction}_wins", 0) or 0)
            losses = int(row.get(f"test_{direction}_losses", 0) or 0)
            accuracy = round(100 * wins / n, 2) if n else None
            lo, hi = wilson(wins, losses)
            status = "QUALIFIED_FOR_REVIEW" if n >= 100 and accuracy is not None and accuracy >= 90 else (
                "INSUFFICIENT_SAMPLE" if n < 100 else "BELOW_90_PERCENT")
            leaderboard.append({
                "symbol": row["symbol"], "variant": row["variant"], "seconds": row["seconds"],
                "direction": direction.upper(), "test_signals": n, "test_wins": wins,
                "test_losses": losses, "test_accuracy": accuracy, "test_ci_low": lo,
                "test_ci_high": hi, "qualification": status,
            })
    leaderboard.sort(key=lambda x: (
        x["qualification"] == "QUALIFIED_FOR_REVIEW",
        x["test_accuracy"] if x["test_accuracy"] is not None else -1,
        x["test_signals"],
    ), reverse=True)
    board_fields = ["symbol", "variant", "seconds", "direction", "test_signals",
                    "test_wins", "test_losses", "test_accuracy", "test_ci_low",
                    "test_ci_high", "qualification"]
    with (out/"strategy-lab-leaderboard.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=board_fields)
        w.writeheader()
        w.writerows(leaderboard)
    print("\n=== STRATEGY LAB OOS ===",flush=True)
    print("=== DIRECTION OOS ===", flush=True)
    for row in result["direction_totals"]:
        if row["seconds"] == 30 and row["period"] == "test":
            print(f'{row["variant"]:22s} {row["seconds"]:3d}s {row["direction"]:4s} · '
                  f'{row["accuracy"]}% ({row["wins"]}W/{row["losses"]}L, n={row["wins"]+row["losses"]}) '
                  f'95%CI=[{row["ci_low"]},{row["ci_high"]}]', flush=True)
    print(f"Assets {done}/{len(symbols)} · unsupported {len(unsupported)} · errors {len(errors)}",flush=True)
    for row in result["durations"]:
        if row["seconds"] in (30,60,120):
            print(f'{row["variant"]:22s} {row["seconds"]:3d}s · train={row["train_accuracy"]}% · OOS={row["test_accuracy"]}% '
                  f'({row["test"]["wins"]}W/{row["test"]["losses"]}L, n={row["test"]["signals"]}) '
                  f'95%CI=[{row["test_ci_low"]},{row["test_ci_high"]}]',flush=True)
    if errors:
        print("Errors:",json.dumps(errors,ensure_ascii=False),flush=True)
    if done != len(symbols):
        raise SystemExit(1)


if __args__ if False else False:
    pass

if __name__ == "__main__":
    main_cli()
