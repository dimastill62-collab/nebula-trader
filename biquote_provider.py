"""Free read-only market-data adapter for biquote.io.

This is a quote provider, not a broker or a binary-options execution API.
It exposes real-market indicative quotes for analysis and candle backtests.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://biquote.io"
_INTERVALS = {60: "1m", 300: "5m", 900: "15m"}


def _get(path, params=None, timeout=15):
    query = "?" + urllib.parse.urlencode(params or {}) if params else ""
    request = urllib.request.Request(
        BASE_URL + path + query,
        headers={
            "Accept": "application/json",
            "User-Agent": "NEBULA-TRADER/1.0 (read-only market research)",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:240]
        raise RuntimeError(f"biquote HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"biquote request failed: {str(exc)[:180]}") from exc


def catalogue(limit=100):
    """Return the broker's active catalogue and annotate which symbols are live now."""
    rows = _get("/api/Symbols", {"activeOnly": "true"})
    if not isinstance(rows, list):
        raise RuntimeError("biquote /api/Symbols returned an unexpected response")
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("name") or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        result.append({
            "symbol": symbol,
            "name": row.get("description") or symbol,
            "type": row.get("type"),
            "exchange": row.get("exchange"),
            "source": row.get("source"),
            "open": bool(row.get("hasData", False)),
        })
    result.sort(key=lambda item: (not item["open"], str(item.get("type") or ""), item["symbol"]))
    return result[:max(1, int(limit))], len(result)


def candles(symbol, seconds, count=120):
    """Return normalized OHLC candles for 1m, 5m or 15m analysis."""
    interval = _INTERVALS.get(int(seconds))
    if not interval:
        raise ValueError("biquote supports candle intervals 1m, 5m and 15m only")
    symbol = str(symbol).strip().upper()
    if not symbol or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in symbol):
        raise ValueError("Invalid biquote symbol")
    limit = max(70, min(1000, int(count)))
    payload = _get(f"/api/{urllib.parse.quote(symbol, safe='')}/ohlc", {
        "interval": interval,
        "limit": limit,
    }, timeout=20)
    bars = payload.get("bars", []) if isinstance(payload, dict) else []
    normalized = []
    for bar in bars or []:
        try:
            raw_time = str(bar.get("openTime") or "")
            parsed = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            epoch = int(parsed.timestamp())
            is_open = bool(bar.get("isOpen", False))
            normalized.append({
                "time": epoch,
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
                "closed": not is_open,
            })
        except (TypeError, ValueError, KeyError):
            continue
    normalized.sort(key=lambda item: item["time"])
    if not normalized:
        raise RuntimeError(f"biquote returned no {interval} candles for {symbol}")
    # Do not let a closed-market candle masquerade as a live signal.
    latest = normalized[-1]
    fresh_until = latest["time"] + int(seconds) + max(int(seconds) * 2, 60)
    is_live = int(datetime.now(timezone.utc).timestamp()) <= fresh_until
    return {"candles": normalized, "open": is_live, "gaps": {}}


def health():
    return _get("/Health/ready", timeout=10)
