import os
import json
import hashlib
import hmac
import math
import re
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from html import escape
import bisect
import threading
import sys
import subprocess
import websocket

SCRIPTS_DIR = os.path.join(os.path.dirname(__file__), "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from fastapi import FastAPI, Query, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

# Deriv duration backtest progress is emitted to stdout for hosted runners.
APP_NAME = "NEBULA TRADER · QUANTUM AI"
VENUE = "binodex"
DATA_PROVIDER = os.getenv("DATA_PROVIDER", "deriv").strip().lower()
DERIV_WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
MAX_SCAN_ASSETS = max(1, min(500, int(os.getenv("MAX_SCAN_ASSETS", "500"))))
CACHE_SECONDS = max(5, int(os.getenv("CANDLE_CACHE_SECONDS", "30")))

app = FastAPI(title=APP_NAME, version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

PAGE = r"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA TRADER — Quantum AI</title><meta name="theme-color" content="#080b13">
<style>
:root{color-scheme:dark;--bg:#080b13;--panel:#101624;--line:#202b3d;--muted:#8794aa;--text:#edf3ff;--cyan:#54d9ef;--blue:#6c8cff;--green:#3cdaa0;--red:#ff6b7b;--amber:#ffbf69}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% -15%,#182b4b 0,transparent 42%),var(--bg);color:var(--text);font:14px Inter,system-ui,Segoe UI,sans-serif}
.shell{max-width:1440px;margin:auto;padding:26px 30px}.top{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:22px}
.brand{display:flex;align-items:center;gap:12px;font-weight:800;letter-spacing:2px}.logo{width:38px;height:38px;border-radius:12px;background:linear-gradient(135deg,#62e5ee,#657bff);display:grid;place-items:center;color:#07101d;font-size:20px;font-weight:900}
.brand small{display:block;color:var(--muted);font-size:9px;letter-spacing:2.4px;margin-top:3px}.topright{display:flex;align-items:center;gap:18px;color:var(--muted);font-size:12px}
.live{display:flex;align-items:center;gap:8px;color:#b9c7d9}.dot{width:7px;height:7px;background:var(--amber);border-radius:50%}
.hero{padding:42px 0 26px;display:flex;justify-content:space-between;align-items:flex-end;gap:20px}.eyebrow{color:var(--cyan);font-size:10px;font-weight:800;letter-spacing:2.4px}
.hero h1{font-size:clamp(28px,4vw,44px);line-height:1.05;margin:12px 0 10px;letter-spacing:-1.6px}.hero p{color:var(--muted);margin:0;max-width:620px;line-height:1.65}
.statusbox{background:#121c2c;border:1px solid #293951;padding:14px 18px;border-radius:14px;min-width:235px}.statusbox span{color:var(--muted);font-size:10px;letter-spacing:1.4px}.statusbox strong{display:block;margin-top:7px;font-size:13px;color:var(--amber)}
.grid{display:grid;grid-template-columns:1.5fr .85fr;gap:18px}.panel{background:linear-gradient(145deg,#111a2a,#0d1421);border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 14px 45px #0002}
.panelhead{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.panelhead h2{font-size:13px;letter-spacing:1.2px;margin:0}.sub{color:var(--muted);font-size:11px}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.tf{background:#101a2a;color:#aab8cb;border:1px solid #26354b;border-radius:9px;padding:9px 13px;cursor:pointer}.tf.active{border-color:var(--cyan);color:var(--cyan);background:#102531}
button.scan{margin-top:16px;width:100%;border:0;border-radius:11px;padding:14px;background:linear-gradient(100deg,#54d9ef,#7186ff);color:#06101b;font-weight:800;letter-spacing:.8px;cursor:pointer}button.scan:disabled{opacity:.42;cursor:not-allowed}
.notice{margin-top:13px;padding:12px 14px;background:#151e2c;border:1px solid #293951;border-radius:10px;color:#c1cde0;font-size:11px;line-height:1.55}
.metric{padding:15px 0;border-bottom:1px solid var(--line)}.metric:last-child{border:0}.metric span{display:block;color:var(--muted);font-size:10px;letter-spacing:1px}.metric b{display:block;margin-top:7px;font-size:17px}.muted{color:var(--muted)}
.results{margin-top:18px;display:grid;gap:9px}.result{background:#0b1320;border:1px solid #243248;border-radius:12px;padding:13px}.resulttop{display:flex;justify-content:space-between;gap:10px;align-items:center}.symbol{font-weight:800}.signal{font-size:10px;font-weight:800;padding:5px 8px;border-radius:7px}.buy{color:var(--green);background:#12352c}.sell{color:var(--red);background:#3a1c29}.hold{color:var(--amber);background:#3b3020}
.details{font-size:11px;color:#aebbd0;line-height:1.6;margin-top:8px}.score{color:var(--cyan);font-weight:700}
.bottom{margin-top:18px;display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.mini{background:#0d1420;border:1px solid var(--line);border-radius:13px;padding:15px}.mini b{font-size:12px}.mini p{font-size:10px;color:var(--muted);line-height:1.55;margin:7px 0 0}
footer{padding:28px 2px;color:#65738a;font-size:10px;display:flex;justify-content:space-between;gap:12px}
@media(max-width:850px){.shell{padding:18px}.hero{align-items:flex-start;flex-direction:column}.grid{grid-template-columns:1fr}.bottom{grid-template-columns:1fr}}
@media(max-width:480px){.topright .hide{display:none}.statusbox{width:100%}}
</style></head><body><main class="shell">
<header class="top"><div class="brand"><div class="logo">N</div><div>NEBULA TRADER<small>POWERED BY QUANTUM AI</small></div></div><div class="topright"><span class="hide">MARKET INTELLIGENCE</span><span class="live"><i class="dot"></i><span id="feedLabel">CHECKING FEED</span></span></div></header>
<section class="hero"><div><div class="eyebrow">QUANTUM AI / SIGNAL ENGINE 01</div><h1>See the market.<br><span style="color:var(--cyan)">Read the move.</span></h1><p>Аналитический агент для рынков Deriv Synthetic. Проверяет минутные свечи и историю тиков. Только аналитика — без автоматических сделок. Проверяет свечи, тренд, импульс и волатильность. Только реальные данные и объяснимые сигналы — без автоматических сделок.</p></div><div class="statusbox"><span>DATA CONNECTION</span><strong id="connection">Проверяем Deriv…</strong></div></section>
<section class="grid"><div class="panel"><div class="panelhead"><h2>MARKET SCANNER / DERIV SYNTHETIC</h2><span class="sub" id="assetCount">— instruments</span></div>
<div class="panelhead" style="margin:22px 0 10px"><h2>TIMEFRAME</h2><span class="sub">Свечи рынка</span></div><div class="controls"><button class="tf active" data-tf="1m">1 MIN</button><button class="tf" data-tf="5m">5 MIN</button><button class="tf" data-tf="15m">15 MIN</button></div>
<button class="scan" id="scan" disabled>RUN QUANTUM AI SCAN</button><div class="notice" id="notice">Используются данные Deriv Synthetic. Сигналы не создаются при устаревшей истории, пропусках или недостатке данных.</div><div class="results" id="results"></div></div>
<aside class="panel"><div class="panelhead"><h2>AGENT STATUS</h2><span class="sub">READ ONLY</span></div><div class="metric"><span>QUOTE PROVIDER</span><b id="provider">Deriv · проверка</b></div><div class="metric"><span>AVAILABLE ASSETS</span><b class="muted" id="assetsValue">—</b></div><div class="metric"><span>ANALYSIS MODEL</span><b>EMA · RSI · MACD · ADX · ATR</b></div><div class="metric"><span>DECISION POLICY</span><b>Confluence scoring</b></div><div class="metric"><span>EXECUTION MODE</span><b style="color:var(--green)">NO AUTO-TRADING</b></div></aside></section>
<section class="bottom"><div class="mini"><b>01 / VERIFIED INPUTS</b><p>Расчёты выполняются на исторических данных Deriv Synthetic. Нет достоверных данных — нет сигнала. Нет данных — нет сигнала.</p></div><div class="mini"><b>02 / EXPLAINABLE DECISIONS</b><p>Каждый BUY/SELL сопровождается оценкой совпадения индикаторов и объяснением условий.</p></div><div class="mini"><b>03 / HONEST STATISTICS</b><p>Сила сетапа не является вероятностью выигрыша. Точность можно оценить только отдельным тестированием.</p></div></section>
<footer><span>NEBULA TRADER · QUANTUM AI © 2026</span><span>Independent analytical tool · Not investment advice</span></footer>
</main><script>
function esc(v){return String(v??'').replace(/[&<>\"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[ch]));}\nlet timeframe='1m';document.querySelectorAll('.tf').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.tf').forEach(x=>x.classList.remove('active'));b.classList.add('active');timeframe=b.dataset.tf}));
async function status(){try{const r=await fetch('/api/status');const d=await r.json();document.getElementById('connection').textContent=d.connected?'Deriv Synthetic · доступен':'Источник не подтверждён';document.getElementById('provider').textContent=d.provider;document.getElementById('feedLabel').textContent=d.connected?'FEED READY':'FEED OFFLINE';document.getElementById('scan').disabled=!d.connected;document.getElementById('notice').textContent=d.message;document.getElementById('assetCount').textContent=d.asset_count+' instruments';document.getElementById('assetsValue').textContent=d.asset_count}catch(e){document.getElementById('connection').textContent='API недоступен'}}
document.getElementById('scan').addEventListener('click',async()=>{const btn=document.getElementById('scan'),n=document.getElementById('notice'),out=document.getElementById('results');btn.disabled=true;out.innerHTML='';n.textContent='Quantum AI анализирует доступные инструменты…';try{const r=await fetch('/api/scan?timeframe='+timeframe);const d=await r.json();if(!r.ok)throw new Error(d.message||'Ошибка API');n.textContent=d.message;out.innerHTML=d.signals.map(s=>'<div class="result"><div class="resulttop"><span class="symbol">'+esc(s.symbol)+'</span><span class="signal '+esc(s.signal.toLowerCase())+'">'+esc(s.signal)+'</span></div><div class="details">Сила сетапа: <span class="score">'+esc(s.score)+'/6</span> · RSI '+esc(s.rsi)+' · ADX '+esc(s.adx)+' · ATR '+esc(s.atr)+'<br>'+esc(s.reason)+'</div></div>').join('')}catch(e){n.textContent=e.message}finally{btn.disabled=false}});
status();
</script></body></html>"""

# Short in-process cache prevents repeated history requests from consuming the API quota.
_cache = {}

def api_get(path, params=None):
    key = os.getenv("OTCHARTS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("В Render не задан OTCHARTS_API_KEY.")
    query = "?" + urllib.parse.urlencode(params or {}) if params else ""
    req = urllib.request.Request(
        "https://otcharts.com" + path + query,
        headers={
            "Authorization": "Bearer " + key,
            "Accept": "application/json",
            "User-Agent": "NEBULA-TRADER/1.0 (OTCharts API client)",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=18) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("OTCharts HTTP " + str(exc.code) + ": " + detail)

def cached_get(path, params=None, ttl=CACHE_SECONDS):
    cache_key = (path, tuple(sorted((params or {}).items())))
    now = time.time()
    item = _cache.get(cache_key)
    if item and now - item[0] < ttl:
        return item[1]
    value = api_get(path, params)
    _cache[cache_key] = (now, value)
    return value

_DERIV_RATE_LOCK = threading.Lock()
_DERIV_LAST_REQUEST = 0.0

def deriv_request(payload, expected_type, timeout=15):
    """Read-only, gently rate-limited request to Deriv's public market-data WebSocket."""
    global _DERIV_LAST_REQUEST
    ws = None
    last_error = None
    for attempt in range(5):
        with _DERIV_RATE_LOCK:
            # One new public WebSocket handshake per second avoids Deriv's
            # connection-rate limiter during long catalogue backtests.
            wait = 1.05 - (time.monotonic() - _DERIV_LAST_REQUEST)
            if wait > 0:
                time.sleep(wait)
            _DERIV_LAST_REQUEST = time.monotonic()
        try:
            ws = websocket.create_connection(DERIV_WS_URL, timeout=timeout)
            break
        except Exception as exc:
            last_error = exc
            detail = str(exc)
            if ("429" not in detail and "503" not in detail) or attempt == 4:
                raise
            time.sleep(2 ** attempt * 3)
    if ws is None:
        raise RuntimeError("Deriv WebSocket connection failed after retries: " + str(last_error))
    try:
        request_id = int(time.time() * 1000) % 2147483647
        payload = dict(payload)
        payload["req_id"] = request_id
        ws.send(json.dumps(payload))
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = ws.recv()
            if not raw:
                continue
            message = json.loads(raw)
            if message.get("error"):
                err = message["error"]
                raise RuntimeError("Deriv API: " + str(err.get("message", err)))
            if message.get("req_id") == request_id and message.get("msg_type") in (expected_type if isinstance(expected_type, (tuple, list, set)) else (expected_type,)):
                return message
        raise RuntimeError("Deriv API timeout while waiting for " + expected_type)
    finally:
        ws.close()

def deriv_catalogue():
    # CALL and PUT are Deriv's directional Rise/Fall contract types.
    response = deriv_request({
        "active_symbols": "full",
        "contract_type": ["CALL", "PUT"]
    }, "active_symbols", timeout=30)
    items = response.get("active_symbols", [])
    available = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        symbol = item.get("symbol") or item.get("underlying_symbol")
        # Keep this project strictly on Deriv Synthetic markets.
        # OTC_* symbols belong to a different OTC catalogue and are not part
        # of the Synthetic Rise/Fall validation universe.
        # Deriv Synthetic markets only; exclude Forex, OTC and other market classes.
        if (symbol and item.get("market") == "synthetic_index" and symbol not in seen):
            seen.add(symbol)
            available.append(item)
    return available[:MAX_SCAN_ASSETS], len(available)

def deriv_candles(symbol, seconds, count=120):
    response = deriv_request({
        "ticks_history": symbol, "end": "latest", "count": max(70, min(1000, int(count))),
        "style": "candles", "granularity": seconds
    }, ("history", "candles"))
    raw = response.get("candles", [])
    if not raw and isinstance(response.get("history"), dict):
        raw = response["history"].get("candles", [])
    now = int(time.time())
    candles = []
    for item in raw:
        epoch = int(item.get("epoch", item.get("open_time", 0)))
        candles.append({
            "time": epoch, "open": float(item["open"]), "high": float(item["high"]),
            "low": float(item["low"]), "close": float(item["close"]),
            "closed": epoch + seconds <= now
        })
    return {"candles": candles, "open": True, "gaps": {}}

def deriv_tick_history(symbol, count=15000):
    """Fetch several bounded pages of public ticks, newest to oldest."""
    target = max(1000, min(100000, int(count)))
    # Public Deriv ticks_history currently returns at most about 2,000 ticks
    # per response even when a larger count is requested; page at that size.
    page_size = 2000
    # Keep every quote: multiple Deriv ticks can share the same Unix second.
    # Deduplicating by timestamp would silently discard valid entry/exit ticks.
    collected = []
    end = "latest"
    for _ in range((target + page_size - 1) // page_size):
        remaining = target - len(collected)
        if remaining <= 0:
            break
        response = deriv_request({
            "ticks_history": symbol, "end": end,
            "count": min(page_size, remaining), "style": "ticks"
        }, "history", timeout=35)
        history = response.get("history", {})
        times = history.get("times", []) or []
        prices = history.get("prices", []) or []
        page = [(int(ts), float(price)) for ts, price in zip(times, prices)]
        if not page:
            break
        before = len(collected)
        collected.extend(page)
        if len(collected) == before or len(page) < min(page_size, remaining):
            break
        oldest = min(ts for ts, _ in page)
        if oldest <= 0:
            break
        end = str(oldest - 1)
    ticks = sorted(collected, key=lambda item: item[0])
    if len(ticks) < 100:
        raise RuntimeError("Deriv вернул слишком мало исторических тиков: " + str(len(ticks)))
    return ticks


def candles_from_ticks(ticks, granularity=60):
    buckets = {}
    for ts, price in ticks:
        start = (int(ts) // granularity) * granularity
        candle = buckets.get(start)
        if candle is None:
            buckets[start] = {"time": start, "open": price, "high": price,
                              "low": price, "close": price, "closed": True}
        else:
            candle["high"] = max(candle["high"], price)
            candle["low"] = min(candle["low"], price)
            candle["close"] = price
    now = int(time.time())
    return [buckets[k] for k in sorted(buckets) if k + granularity <= now]


def timeframe_seconds(value):
    allowed = {"1m": 60, "5m": 300, "15m": 900}
    if value not in allowed:
        raise ValueError("Недопустимый таймфрейм свечей.")
    return allowed[value]


# Rise/Fall trade durations requested: 15 seconds through 5 minutes.
_DURATION_PRESETS = [15, 30, 45, 60, 90, 120, 180, 240, 300]
_duration_cache = {}


def parse_contract_duration(value):
    match = re.fullmatch(r"\s*(\d+)\s*([smhd])\s*", str(value or "").lower())
    if not match:
        raise ValueError("Deriv вернул неизвестный формат длительности: " + str(value))
    amount = int(match.group(1))
    multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
    return amount * multiplier


def format_contract_duration(seconds):
    seconds = int(seconds)
    if seconds % 86400 == 0:
        return str(seconds // 86400) + " д"
    if seconds % 3600 == 0:
        return str(seconds // 3600) + " ч"
    if seconds % 60 == 0:
        return str(seconds // 60) + " мин"
    return str(seconds) + " сек"


def deriv_rise_fall_durations(symbol):
    """Read the actual Rise/Fall duration limits for this symbol from Deriv."""
    cached = _duration_cache.get(symbol)
    if cached and time.time() - cached[0] < 300:
        return cached[1]
    response = deriv_request({"contracts_for": symbol}, "contracts_for", timeout=20)
    available = response.get("contracts_for", {}).get("available", [])
    rise_fall = [c for c in available if c.get("contract_type") in ("CALL", "PUT")
                 or c.get("contract_category") == "callput"]
    if not rise_fall:
        raise RuntimeError("Для этого инструмента Deriv не вернул контракты Rise/Fall.")
    bounds = []
    for contract in rise_fall:
        try:
            bounds.append((parse_contract_duration(contract.get("min_contract_duration")),
                           parse_contract_duration(contract.get("max_contract_duration"))))
        except (TypeError, ValueError):
            continue
    if not bounds:
        raise RuntimeError("Deriv не сообщил допустимые границы экспирации Rise/Fall.")
    # A preset is supported only if at least one actual CALL/PUT contract
    # range contains it; do not infer availability from a broad min/max envelope.
    choices = [preset for preset in _DURATION_PRESETS
               if any(low <= preset <= high for low, high in bounds)]
    if not choices:
        raise RuntimeError("Для этого инструмента нет экспираций Rise/Fall в диапазоне 15 секунд — 5 минут.")
    minimum, maximum = min(choices), max(choices)
    if not choices:
        raise RuntimeError("Для этого инструмента нет доступных экспираций в диапазоне 15 секунд — 5 минут.")
    result = {"symbol": symbol, "min_seconds": minimum, "max_seconds": maximum,
              "durations": [{"seconds": x, "label": format_contract_duration(x)} for x in choices]}
    _duration_cache[symbol] = (time.time(), result)
    return result

def ema(values, period):
    if not values:
        return 0.0
    alpha = 2.0 / (period + 1.0)
    result = float(values[0])
    for value in values[1:]:
        result = alpha * float(value) + (1.0 - alpha) * result
    return result

def rsi_value(closes, period=14):
    if len(closes) <= period:
        return 50.0
    changes = [closes[i] - closes[i-1] for i in range(1, len(closes))]
    gains = [max(x, 0.0) for x in changes]
    losses = [max(-x, 0.0) for x in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

def atr_value(candles, period=14):
    trs = []
    for i, c in enumerate(candles):
        high, low = float(c["high"]), float(c["low"])
        prev_close = float(candles[i-1]["close"]) if i else float(c["close"])
        trs.append(max(high-low, abs(high-prev_close), abs(low-prev_close)))
    if len(trs) < period:
        return sum(trs) / max(1, len(trs))
    value = sum(trs[:period]) / period
    for tr in trs[period:]:
        value = (value * (period - 1) + tr) / period
    return value

def adx_value(candles, period=14):
    if len(candles) < period * 2 + 1:
        return 0.0
    plus_dm, minus_dm, tr_values = [], [], []
    for i in range(1, len(candles)):
        cur, prev = candles[i], candles[i-1]
        up = float(cur["high"]) - float(prev["high"])
        down = float(prev["low"]) - float(cur["low"])
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        tr_values.append(max(
            float(cur["high"]) - float(cur["low"]),
            abs(float(cur["high"]) - float(prev["close"])),
            abs(float(cur["low"]) - float(prev["close"]))
        ))
    def smooth(values):
        current = sum(values[:period])
        out = [current]
        for v in values[period:]:
            current = current - current / period + v
            out.append(current)
        return out
    trs, pds, mds = smooth(tr_values), smooth(plus_dm), smooth(minus_dm)
    dx = []
    for tr, pdm, mdm in zip(trs, pds, mds):
        if tr <= 0:
            dx.append(0.0)
        else:
            pdi, mdi = 100.0 * pdm / tr, 100.0 * mdm / tr
            dx.append(100.0 * abs(pdi-mdi) / max(1e-9, pdi+mdi))
    if not dx:
        return 0.0
    value = sum(dx[:period]) / min(period, len(dx))
    for v in dx[period:]:
        value = (value * (period - 1) + v) / period
    return value

def macd_hist(closes):
    if len(closes) < 35:
        return 0.0
    fast = ema(closes, 12)
    slow = ema(closes, 26)
    macd_line = fast - slow
    # Signal line approximated from the historical MACD series.
    series = []
    for i in range(26, len(closes) + 1):
        segment = closes[:i]
        series.append(ema(segment, 12) - ema(segment, 26))
    signal = ema(series, 9) if series else 0.0
    return macd_line - signal

def analyze_symbol(symbol, timeframe, seconds):
    if DATA_PROVIDER == "deriv":
        candle_data = deriv_candles(symbol, seconds)
    else:
        candle_data = cached_get("/v1/candles", {
            "venue": VENUE, "symbol": symbol, "tf": seconds, "limit": 120
        })
    if candle_data.get("open") is False:
        return {"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—", "reason": "Инструмент закрыт на стороне источника."}
    candles = candle_data.get("candles", [])
    gaps = candle_data.get("gaps", {}) or {}
    if gaps.get("missingBars", 0) > 0:
        return {"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—",
                "reason": "В истории обнаружены пропуски свечей — сигнал заблокирован."}
    if len(candles) < 70:
        return {"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—",
                "reason": "Недостаточно истории для строгой проверки."}
    candles = sorted(candles, key=lambda x: int(x.get("time", 0)))
    if candles and candles[-1].get("closed") is False:
        candles = candles[:-1]
    if len(candles) < 70:
        return {"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—",
                "reason": "После исключения незакрытой свечи истории недостаточно."}
    last_time = int(candles[-1].get("time", 0))
    age = int(time.time()) - last_time
    if last_time and age > seconds * 3:
        return {"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—",
                "reason": "Последняя свеча устарела; ждём свежие данные."}

    closes = [float(c["close"]) for c in candles]
    last = candles[-1]
    prev = candles[-2]
    e9 = ema(closes[-60:], 9)
    e21 = ema(closes[-60:], 21)
    e50 = ema(closes[-60:], 50)
    prev_e21 = ema(closes[-61:-1], 21)
    rsi = rsi_value(closes)
    macd = macd_hist(closes)
    atr = atr_value(candles)
    adx = adx_value(candles)
    close = float(last["close"])
    open_price = float(last["open"])
    prev_close = float(prev["close"])
    body = close - open_price
    body_size = abs(body)
    atr_safe = max(float(atr), 1e-12)
    recent_high = max(float(c["high"]) for c in candles[-11:-1])
    recent_low = min(float(c["low"]) for c in candles[-11:-1])
    two_bullish = body > 0 and prev_close > float(prev["open"])
    two_bearish = body < 0 and prev_close < float(prev["open"])

    # Six evidence groups. ADX is counted only as trend strength, not as a second EMA vote.
    bull_trend = e9 > e21 > e50 and e21 > prev_e21
    bear_trend = e9 < e21 < e50 and e21 < prev_e21
    bull_macd = macd > 0
    bear_macd = macd < 0
    bull_rsi = 52 <= rsi <= 68
    bear_rsi = 32 <= rsi <= 48
    strong_trend = adx >= 20
    bull_candle = body > 0 and body_size >= 0.10 * atr_safe and close > e9 and not two_bearish
    bear_candle = body < 0 and body_size >= 0.10 * atr_safe and close < e9 and not two_bullish
    bull_breakout = close > recent_high
    bear_breakout = close < recent_low

    buy_checks = [bull_trend, bull_macd, bull_rsi, strong_trend, bull_candle, bull_breakout]
    sell_checks = [bear_trend, bear_macd, bear_rsi, strong_trend, bear_candle, bear_breakout]
    buy_score = sum(bool(x) for x in buy_checks)
    sell_score = sum(bool(x) for x in sell_checks)

    # Five of six independent evidence groups are required. The first five are mandatory;
    # breakout is the optional sixth confirmation. No "best guess" fallback is emitted.
    buy_ready = bull_trend and bull_macd and bull_rsi and strong_trend and bull_candle and buy_score >= 5
    sell_ready = bear_trend and bear_macd and bear_rsi and strong_trend and bear_candle and sell_score >= 5
    signal = "BUY" if buy_ready and not sell_ready else ("SELL" if sell_ready and not buy_ready else "HOLD")
    score = buy_score if signal == "BUY" else (sell_score if signal == "SELL" else max(buy_score, sell_score))

    if signal == "BUY":
        explanation = "Строгое подтверждение: EMA 9>21>50 и рост EMA21; MACD выше нуля; RSI 52–68; ADX≥20; бычья свеча с телом не меньше 0.1 ATR и закрытием выше EMA9."
        if bull_breakout:
            explanation += " Есть пробой максимума последних 10 свечей."
    elif signal == "SELL":
        explanation = "Строгое подтверждение: EMA 9<21<50 и снижение EMA21; MACD ниже нуля; RSI 32–48; ADX≥20; медвежья свеча с телом не меньше 0.1 ATR и закрытием ниже EMA9."
        if bear_breakout:
            explanation += " Есть пробой минимума последних 10 свечей."
    else:
        explanation = "Недостаточно независимых подтверждений. Слабый или противоречивый сетап пропущен; дождись следующей закрытой свечи."

    return {
        "symbol": symbol, "signal": signal, "score": score,
        "rsi": round(rsi, 2), "adx": round(adx, 2), "atr": round(atr, 6),
        "price": close, "timeframe": timeframe,
        "expiry_bars": 1, "reason": explanation,
        "evaluated_at": datetime.now(timezone.utc).isoformat()
    }


def historical_signal(candles, timeframe, seconds):
    """Apply the live strict strategy to a historical prefix without looking ahead."""
    if len(candles) < 70:
        return None
    window = candles[-120:]
    for left, right in zip(window, window[1:]):
        if int(right.get("time", 0)) - int(left.get("time", 0)) != seconds:
            return None
    closes = [float(c["close"]) for c in window]
    last, prev = window[-1], window[-2]
    e9, e21, e50 = ema(closes[-60:], 9), ema(closes[-60:], 21), ema(closes[-60:], 50)
    prev_e21 = ema(closes[-61:-1], 21)
    rsi, macd, atr, adx = rsi_value(closes), macd_hist(closes), atr_value(window), adx_value(window)
    close, op = float(last["close"]), float(last["open"])
    body = close - op
    prev_close = float(prev["close"])
    atr_safe = max(float(atr), 1e-12)
    two_bullish = body > 0 and prev_close > float(prev["open"])
    two_bearish = body < 0 and prev_close < float(prev["open"])
    bull_trend = e9 > e21 > e50 and e21 > prev_e21
    bear_trend = e9 < e21 < e50 and e21 < prev_e21
    bull_macd, bear_macd = macd > 0, macd < 0
    bull_rsi, bear_rsi = 52 <= rsi <= 68, 32 <= rsi <= 48
    strong_trend = adx >= 20
    bull_candle = body > 0 and abs(body) >= 0.10 * atr_safe and close > e9 and not two_bearish
    bear_candle = body < 0 and abs(body) >= 0.10 * atr_safe and close < e9 and not two_bullish
    prior_high = max(float(c["high"]) for c in window[-11:-1])
    prior_low = min(float(c["low"]) for c in window[-11:-1])
    bull_breakout, bear_breakout = close > prior_high, close < prior_low
    buy_checks = [bull_trend, bull_macd, bull_rsi, strong_trend, bull_candle, bull_breakout]
    sell_checks = [bear_trend, bear_macd, bear_rsi, strong_trend, bear_candle, bear_breakout]
    buy_score, sell_score = sum(bool(x) for x in buy_checks), sum(bool(x) for x in sell_checks)
    buy_ready = bull_trend and bull_macd and bull_rsi and strong_trend and bull_candle and buy_score >= 5
    sell_ready = bear_trend and bear_macd and bear_rsi and strong_trend and bear_candle and sell_score >= 5
    if buy_ready and not sell_ready:
        return {"signal": "BUY", "score": buy_score}
    if sell_ready and not buy_ready:
        return {"signal": "SELL", "score": sell_score}
    return None


_backtest_state = {
    "status": "idle", "timeframe": None, "provider": None, "assets_total": 0,
    "assets_done": 0, "signals": 0, "wins": 0, "losses": 0, "draws": 0,
    "errors": 0, "accuracy": None, "max_losing_streak": 0, "by_direction": {},
    "results": [], "started_at": None, "finished_at": None, "message": "Бэктест ещё не запускался."
}
_backtest_lock = threading.Lock()

_duration_backtest_state = {
    "status": "idle", "provider": None, "assets_total": 0, "assets_done": 0,
    "errors": 0, "tick_count": 0, "durations": [], "started_at": None,
    "finished_at": None, "message": "Мультиэкспирационный бэктест ещё не запускался."
}
_duration_backtest_lock = threading.Lock()

# Durable checkpoint: Postgres survives Render instance replacement and deploys.
_DURATION_STATE_FILE = os.getenv("DURATION_BACKTEST_STATE_FILE", "/tmp/nebula_duration_backtest.json")
_DURATION_DB_TABLE = "public.nebula_duration_backtest_checkpoint"


def _checkpoint_db():
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        return None
    import psycopg2
    if "sslmode=" not in dsn:
        dsn += ("&" if "?" in dsn else "?") + "sslmode=require"
    return psycopg2.connect(dsn, connect_timeout=8)


def _save_duration_backtest_state():
    payload = json.dumps(_duration_backtest_state, ensure_ascii=False)
    try:
        temporary = _DURATION_STATE_FILE + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temporary, _DURATION_STATE_FILE)
    except Exception as exc:
        print("[duration-backtest] File checkpoint warning: " + str(exc)[:160], flush=True)
    conn = None
    try:
        conn = _checkpoint_db()
        if conn is None:
            return
        with conn:
            with conn.cursor() as cur:
                cur.execute(f"""
                    CREATE TABLE IF NOT EXISTS {_DURATION_DB_TABLE} (
                        checkpoint_id smallint PRIMARY KEY DEFAULT 1 CHECK (checkpoint_id = 1),
                        payload jsonb NOT NULL,
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                """)
                cur.execute(f"""
                    INSERT INTO {_DURATION_DB_TABLE} (checkpoint_id, payload, updated_at)
                    VALUES (1, %s::jsonb, now())
                    ON CONFLICT (checkpoint_id) DO UPDATE
                    SET payload = EXCLUDED.payload, updated_at = now()
                """, (payload,))
    except Exception as exc:
        print("[duration-backtest] Postgres checkpoint warning: " + str(exc)[:180], flush=True)
    finally:
        if conn is not None:
            conn.close()


def _restore_duration_backtest_state():
    conn = None
    try:
        conn = _checkpoint_db()
        if conn is not None:
            with conn.cursor() as cur:
                cur.execute(f"SELECT payload FROM {_DURATION_DB_TABLE} WHERE checkpoint_id = 1")
                row = cur.fetchone()
                if row:
                    saved = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                    if isinstance(saved, dict):
                        if saved.get("status") in ("running", "starting"):
                            saved["status"] = "interrupted"
                            saved["message"] = "Render перезапустился. Сохранённые результаты восстановлены; тест можно продолжить."
                            saved["finished_at"] = None
                        return saved
    except Exception as exc:
        print("[duration-backtest] Postgres restore warning: " + str(exc)[:180], flush=True)
    finally:
        if conn is not None:
            conn.close()
    try:
        with open(_DURATION_STATE_FILE, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if isinstance(saved, dict) and saved.get("status") in ("completed", "failed", "running", "starting", "interrupted"):
            if saved.get("status") in ("running", "starting"):
                saved["status"] = "interrupted"
                saved["message"] = "Процесс перезапустился. Последний локальный снимок восстановлен."
                saved["finished_at"] = None
            return saved
    except (OSError, ValueError, TypeError):
        pass
    return None


_restored_duration_state = _restore_duration_backtest_state()
if _restored_duration_state:
    _duration_backtest_state.update(_restored_duration_state)


def run_mass_duration_backtest(max_assets=0, tick_count=30000, selected_symbols=None, duration_filter=None):
    global _duration_backtest_state
    try:
        if DATA_PROVIDER != "deriv":
            raise RuntimeError("Тест экспираций 15–300 секунд требует исторических тиков Deriv.")
        symbols, total = get_catalogue()
        if selected_symbols:
            wanted = set(selected_symbols)
            symbols = [item for item in symbols if (item.get("symbol") or item.get("underlying_symbol")) in wanted]
        if max_assets > 0 and not selected_symbols:
            symbols = symbols[:max_assets]
        duration_presets = [duration_filter] if duration_filter else _DURATION_PRESETS
        stats = {
            duration: {
                "seconds": duration, "label": format_contract_duration(duration),
                "signals": 0, "wins": 0, "losses": 0, "draws": 0,
                "assets_supported": 0, "accuracy": None, "max_losing_streak": 0,
                "by_direction": {
                    "BUY": {"wins": 0, "losses": 0, "draws": 0},
                    "SELL": {"wins": 0, "losses": 0, "draws": 0}
                },
                "by_period": {
                    "train": {"signals": 0, "wins": 0, "losses": 0, "draws": 0},
                    "test": {"signals": 0, "wins": 0, "losses": 0, "draws": 0}
                }
            } for duration in duration_presets
        }
        previous = _duration_backtest_state
        can_resume = (
            previous.get("status") == "interrupted"
            and int(previous.get("tick_count_per_asset") or 0) == int(tick_count)
            and list(previous.get("requested_durations") or []) == list(duration_presets)
            and list(previous.get("selected_symbols") or []) == list(selected_symbols or [])
            and int(previous.get("assets_total") or 0) == len(symbols)
        )
        if can_resume:
            saved_rows = previous.get("durations") or []
            restored_stats = {int(row["seconds"]): dict(row) for row in saved_rows if row.get("seconds") is not None}
            if all(duration in restored_stats for duration in duration_presets):
                stats = restored_stats
                asset_results = list(previous.get("asset_results") or [])
                completed_symbols = set(previous.get("completed_symbols") or [])
                if not completed_symbols:
                    completed_symbols.update(x.get("symbol") for x in asset_results if x.get("symbol"))
                    completed_symbols.update(previous.get("unsupported_assets") or [])
                    completed_symbols.update(x.get("symbol") for x in (previous.get("asset_errors") or []) if x.get("symbol"))
                _duration_backtest_state.update({
                    "status": "running",
                    "assets_total": len(symbols),
                    "assets_done": len(completed_symbols),
                    "completed_symbols": sorted(completed_symbols),
                    "message": "Продолжаю тест с последнего сохранённого актива; ранее обработанные результаты сохранены."
                })
                print("[duration-backtest] RESUME " + str(len(completed_symbols)) + "/" + str(len(symbols)), flush=True)
            else:
                can_resume = False
        if not can_resume:
            completed_symbols = set()
            asset_results = []
            _duration_backtest_state.update({
                "status": "running", "provider": "Deriv public tick history · Synthetic markets",
                "strategy": "trend_momentum_aligned_1m_5m", "direction_filter": "BUY + SELL with aligned 1m/5m confirmation",
                "assets_total": len(symbols), "assets_done": 0, "errors": 0,
                "asset_errors": [], "unsupported_assets": [], "completed_symbols": [],
                "tick_count_per_asset": tick_count, "ticks_received": 0,
                "selected_symbols": list(selected_symbols or []), "requested_durations": list(duration_presets),
                "durations": list(stats.values()), "asset_results": [],
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "message": "Загружаю историю; тестирую двустороннюю стратегию: BUY/SELL при совпадении направлений 1m и 5m."
            })
        _save_duration_backtest_state()
        for item in symbols:
            symbol = item.get("symbol") or item.get("underlying_symbol")
            if symbol and symbol in completed_symbols:
                continue
            if not symbol:
                _duration_backtest_state["assets_done"] += 1
                continue
            try:
                supported_info = deriv_rise_fall_durations(symbol)
                supported_durations = {x["seconds"] for x in supported_info.get("durations", [])}
                for duration in supported_durations:
                    if duration in stats:
                        stats[duration]["assets_supported"] += 1
                # Use up to 1,000 closed minute candles for a wider chronological
                # sample. The tick window is used for exact entry/expiry prices.
                candle_data = deriv_candles(symbol, 60, count=1000)
                candles = sorted(
                    (c for c in candle_data.get("candles", []) if c.get("closed")),
                    key=lambda candle: int(candle["time"])
                )
                ticks = deriv_tick_history(symbol, tick_count)
                tick_times = [x[0] for x in ticks]
                tick_prices = [x[1] for x in ticks]
                if len(candles) < 420:
                    raise RuntimeError("Для PRECISION 90 нужно минимум 420 закрытых минутных свечей; получено: " + str(len(candles)))
                # Align the chronological split to candles that are actually
                # covered by the downloaded tick window. Candle history can be
                # much longer than 15,000 recent ticks; splitting all candles
                # first silently discarded nearly the entire training period.
                applicable_durations = [d for d in duration_presets if d in supported_durations]
                max_applicable_duration = max(applicable_durations, default=0)
                candidate_indices = [
                    idx for idx in range(349, len(candles))
                    if tick_times[0] <= int(candles[idx]["time"]) + 60
                    and int(candles[idx]["time"]) + 60 + max_applicable_duration <= tick_times[-1]
                ]
                if len(candidate_indices) >= 2:
                    split_position = min(len(candidate_indices) - 1, max(1, int(len(candidate_indices) * 0.70)))
                else:
                    split_position = 0
                from strategy_lab import precision_signal_for as _duration_precision_signal_for
                per_asset_streak = {duration: 0 for duration in duration_presets}
                asset_stats = {d: {"wins": 0, "losses": 0, "draws": 0,
                    "by_direction": {"BUY": {"wins": 0, "losses": 0, "draws": 0}, "SELL": {"wins": 0, "losses": 0, "draws": 0}},
                    "by_period": {"train": {"wins": 0, "losses": 0, "draws": 0}, "test": {"wins": 0, "losses": 0, "draws": 0}},
                    "test_by_direction": {"BUY": {"wins": 0, "losses": 0, "draws": 0}, "SELL": {"wins": 0, "losses": 0, "draws": 0}}}
                    for d in supported_durations if d in stats}
                for candidate_position, idx in enumerate(candidate_indices):
                    # Same two-sided 1m/5m confluence gate as live; no hard-coded bullish bias.
                    signal = _duration_precision_signal_for(candles[:idx + 1])
                    if not signal:
                        continue
                    signal_close_time = int(candles[idx]["time"]) + 60
                    entry_idx = bisect.bisect_left(tick_times, signal_close_time)
                    if entry_idx >= len(tick_times):
                        continue
                    entry_time = tick_times[entry_idx]
                    entry_price = tick_prices[entry_idx]
                    direction = str(signal.get("signal", "")).upper()
                    if direction not in ("BUY", "SELL"):
                        continue
                    period = "train" if candidate_position < split_position else "test"
                    for duration in duration_presets:
                        if duration not in supported_durations:
                            continue
                        exit_idx = bisect.bisect_left(tick_times, entry_time + duration)
                        if exit_idx >= len(tick_times):
                            continue
                        exit_price = tick_prices[exit_idx]
                        bucket = stats[duration]
                        bucket["signals"] += 1
                        side = bucket["by_direction"][direction]
                        period_stats = bucket["by_period"][period]
                        period_stats["signals"] += 1
                        asset_bucket = asset_stats[duration]
                        asset_side = asset_bucket["by_direction"][direction]
                        asset_period = asset_bucket["by_period"][period]
                        if exit_price == entry_price:
                            asset_bucket["draws"] += 1
                            asset_side["draws"] += 1
                            asset_period["draws"] += 1
                            if period == "test":
                                asset_bucket["test_by_direction"][direction]["draws"] += 1
                            bucket["draws"] += 1
                            side["draws"] += 1
                            period_stats["draws"] += 1
                            per_asset_streak[duration] = 0
                        elif ((exit_price > entry_price and direction == "BUY") or
                              (exit_price < entry_price and direction == "SELL")):
                            asset_bucket["wins"] += 1
                            asset_side["wins"] += 1
                            asset_period["wins"] += 1
                            if period == "test":
                                asset_bucket["test_by_direction"][direction]["wins"] += 1
                            bucket["wins"] += 1
                            side["wins"] += 1
                            period_stats["wins"] += 1
                            per_asset_streak[duration] = 0
                        else:
                            asset_bucket["losses"] += 1
                            asset_side["losses"] += 1
                            asset_period["losses"] += 1
                            if period == "test":
                                asset_bucket["test_by_direction"][direction]["losses"] += 1
                            bucket["losses"] += 1
                            side["losses"] += 1
                            period_stats["losses"] += 1
                            per_asset_streak[duration] += 1
                            bucket["max_losing_streak"] = max(
                                bucket["max_losing_streak"], per_asset_streak[duration]
                            )
                _duration_backtest_state["ticks_received"] = _duration_backtest_state.get("ticks_received", 0) + len(ticks)
                for d, values in asset_stats.items():
                    n = values["wins"] + values["losses"]
                    test = values["by_period"]["test"]
                    tn = test["wins"] + test["losses"]
                    asset_results.append({
                        "symbol": symbol, "seconds": d,
                        **{k: values[k] for k in ("wins", "losses", "draws")},
                        "accuracy": round(100 * values["wins"] / n, 2) if n else None,
                        "test_signals": tn, "test_wins": test["wins"], "test_losses": test["losses"],
                        "test_accuracy": round(100 * test["wins"] / tn, 2) if tn else None,
                        "by_direction": values["by_direction"],
                        "test_by_direction": values["test_by_direction"]
                    })
            except Exception as exc:
                detail = str(exc)
                if "нет экспираций Rise/Fall в диапазоне" in detail:
                    _duration_backtest_state.setdefault("unsupported_assets", []).append(symbol)
                else:
                    _duration_backtest_state["errors"] += 1
                    _duration_backtest_state.setdefault("asset_errors", []).append(
                        {"symbol": symbol, "error": detail[:180]}
                    )
            if symbol:
                completed_symbols.add(symbol)
            _duration_backtest_state["completed_symbols"] = sorted(completed_symbols)
            _duration_backtest_state["assets_done"] = len(completed_symbols)
            def _wilson_interval(wins, losses, z=1.96):
                n = wins + losses
                if not n:
                    return None, None
                p = wins / n
                den = 1 + z * z / n
                center = (p + z * z / (2 * n)) / den
                half = z * math.sqrt((p * (1 - p) / n) + (z * z / (4 * n * n))) / den
                return round(100 * (center - half), 2), round(100 * (center + half), 2)

            _duration_rows = []
            for x in stats.values():
                lower, upper = _wilson_interval(x["wins"], x["losses"])
                train = x["by_period"]["train"]
                test = x["by_period"]["test"]
                train_lower, train_upper = _wilson_interval(train["wins"], train["losses"])
                test_lower, test_upper = _wilson_interval(test["wins"], test["losses"])
                _duration_rows.append(dict(
                    x,
                    accuracy=round(100 * x["wins"] / (x["wins"] + x["losses"]), 2)
                        if x["wins"] + x["losses"] else None,
                    ci_lower=lower, ci_upper=upper,
                    train_accuracy=round(100 * train["wins"] / (train["wins"] + train["losses"]), 2)
                        if train["wins"] + train["losses"] else None,
                    train_ci_lower=train_lower, train_ci_upper=train_upper,
                    test_accuracy=round(100 * test["wins"] / (test["wins"] + test["losses"]), 2)
                        if test["wins"] + test["losses"] else None,
                    test_ci_lower=test_lower, test_ci_upper=test_upper
                ))
            # Qualification is direction-specific and based only on the chronological OOS tail.
            # A strong BUY result must never authorize SELL (or vice versa).
            min_oos_trades = 100
            qualification_rows = []
            for asset_row in asset_results:
                eligible_directions = []
                direction_qualification = {}
                test_by_direction = asset_row.get("test_by_direction") or {}
                for direction in ("BUY", "SELL"):
                    side = test_by_direction.get(direction) or {}
                    side_wins = int(side.get("wins") or 0)
                    side_losses = int(side.get("losses") or 0)
                    side_n = side_wins + side_losses
                    side_accuracy = round(100 * side_wins / side_n, 2) if side_n else None
                    side_eligible = bool(
                        side_n >= min_oos_trades and side_accuracy is not None and side_accuracy >= 90.0
                    )
                    direction_qualification[direction] = {
                        "test_signals": side_n,
                        "test_wins": side_wins,
                        "test_losses": side_losses,
                        "test_accuracy": side_accuracy,
                        "eligible": side_eligible,
                    }
                    if side_eligible:
                        eligible_directions.append(direction)
                asset_row["eligible_directions"] = eligible_directions
                asset_row["direction_qualification"] = direction_qualification
                asset_row["qualification"] = "QUALIFIED" if eligible_directions else (
                    "INSUFFICIENT_SAMPLE" if max(
                        (x["test_signals"] for x in direction_qualification.values()), default=0
                    ) < min_oos_trades else "BELOW_90_PERCENT"
                )
                asset_row["min_oos_trades_required"] = min_oos_trades
                asset_row["eligible_for_signals"] = bool(eligible_directions)
                qualification_rows.append(asset_row)
            qualified_pairs = [
                {"symbol": x["symbol"], "seconds": x["seconds"], "direction": direction}
                for x in qualification_rows for direction in x["eligible_directions"]
            ]
            _duration_backtest_state["qualification"] = {
                "target_oos_accuracy": 90.0,
                "minimum_oos_trades": min_oos_trades,
                "qualified_asset_expiry_directions": len(qualified_pairs),
                "tested_asset_expiries": len(qualification_rows),
                "policy": "Only direction-specific QUALIFIED asset/expiry pairs may be enabled; no result is fabricated."
            }
            _duration_backtest_state["durations"] = _duration_rows
            _duration_backtest_state["asset_results"] = qualification_rows
            _save_duration_backtest_state()
            _duration_backtest_state["message"] = (
                "Обработано активов: " + str(_duration_backtest_state["assets_done"]) +
                "/" + str(len(symbols)) + "."
            )
            print("[duration-backtest] " + _duration_backtest_state["message"], flush=True)
        _duration_backtest_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        if (_duration_backtest_state.get("assets_total", 0) and
                _duration_backtest_state.get("errors", 0) >= _duration_backtest_state.get("assets_total", 0)):
            _duration_backtest_state["status"] = "failed"
            _duration_backtest_state["message"] = (
                "Бэктест не состоялся: не удалось обработать ни одного актива. "
                "Смотрите диагностику ошибок; статистика не является результатом стратегии."
            )
        else:
            _duration_backtest_state["status"] = "completed"
            _duration_backtest_state["message"] = (
                "Бэктест экспираций завершён. Поддерживаемых активов: " +
                str(_duration_backtest_state["assets_total"] - len(_duration_backtest_state.get("unsupported_assets", [])) - _duration_backtest_state.get("errors", 0)) +
                "; без подходящей экспирации: " + str(len(_duration_backtest_state.get("unsupported_assets", []))) +
                "; ошибок данных: " + str(_duration_backtest_state.get("errors", 0)) +
                ". Точность рассчитана по тикам без ничьих."
            )
        _save_duration_backtest_state()
        print("[duration-backtest] FINAL_SUMMARY " + json.dumps({
            "status": _duration_backtest_state["status"],
            "assets_total": _duration_backtest_state["assets_total"],
            "assets_done": _duration_backtest_state["assets_done"],
            "errors": _duration_backtest_state["errors"],
            "durations": _duration_backtest_state["durations"]
        }, ensure_ascii=False, separators=(",", ":")), flush=True)
    except Exception as exc:
        _duration_backtest_state["status"] = "failed"
        _duration_backtest_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        _duration_backtest_state["message"] = "Бэктест экспираций остановлен: " + str(exc)[:240]
        _save_duration_backtest_state()




def run_mass_backtest(timeframe, max_assets, history_count):
    global _backtest_state
    seconds = timeframe_seconds(timeframe)
    try:
        symbols, total = get_catalogue()
        if max_assets > 0:
            symbols = symbols[:max_assets]
        _backtest_state.update({
            "status": "running", "timeframe": timeframe,
            "provider": "Deriv public synthetic markets" if DATA_PROVIDER == "deriv" else "OTCharts/BinoDex",
            "assets_total": len(symbols), "assets_done": 0,
            "signals": 0, "wins": 0, "losses": 0, "draws": 0, "errors": 0,
            "accuracy": None, "max_losing_streak": 0,
            "by_direction": {"BUY": {"wins": 0, "losses": 0, "draws": 0},
                              "SELL": {"wins": 0, "losses": 0, "draws": 0}},
            "results": [], "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "message": "Загружаю историю и проверяю каждый закрытый сигнал на следующей свече."
        })
        global_wins = global_losses = global_draws = global_signals = 0
        current_streak = max_streak = 0
        for item in symbols:
            symbol = item.get("symbol") or item.get("underlying_symbol")
            if not symbol:
                _backtest_state["assets_done"] += 1
                continue
            try:
                if DATA_PROVIDER == "deriv":
                    data = deriv_candles(symbol, seconds, count=history_count)
                else:
                    data = cached_get("/v1/candles", {
                        "venue": VENUE, "symbol": symbol, "tf": seconds, "limit": history_count
                    }, ttl=1)
                candles = sorted(data.get("candles", []), key=lambda x: int(x.get("time", 0)))
                now_ts = int(time.time())
                candles = [c for c in candles if c.get("closed") is not False and int(c.get("time", 0)) + seconds <= now_ts]
                aw, al, ad, n = 0, 0, 0, 0
                streak = 0
                for idx in range(69, len(candles) - 1):
                    prefix = candles[:idx + 1]
                    signal = historical_signal(prefix, timeframe, seconds)
                    if not signal:
                        continue
                    # Entry is assumed at the next candle open; expiry is one full candle.
                    outcome_candle = candles[idx + 1]
                    entry = float(outcome_candle["open"])
                    exit_price = float(outcome_candle["close"])
                    direction = signal["signal"]
                    n += 1
                    global_signals += 1
                    if exit_price == entry:
                        ad += 1
                        global_draws += 1
                        streak = 0
                        _backtest_state["by_direction"][direction]["draws"] += 1
                    elif (exit_price > entry and direction == "BUY") or (exit_price < entry and direction == "SELL"):
                        aw += 1
                        global_wins += 1
                        streak = 0
                        _backtest_state["by_direction"][direction]["wins"] += 1
                    else:
                        al += 1
                        global_losses += 1
                        streak += 1
                        max_streak = max(max_streak, streak)
                        _backtest_state["by_direction"][direction]["losses"] += 1
                _backtest_state["results"].append({
                    "symbol": symbol, "signals": n, "wins": aw, "losses": al, "draws": ad,
                    "accuracy": round(100 * aw / (aw + al), 2) if aw + al else None
                })
            except Exception as exc:
                _backtest_state["errors"] += 1
                _backtest_state["results"].append({"symbol": symbol, "error": str(exc)[:180]})
            _backtest_state["assets_done"] += 1
            _backtest_state["signals"] = global_signals
            _backtest_state["wins"] = global_wins
            _backtest_state["losses"] = global_losses
            _backtest_state["draws"] = global_draws
            _backtest_state["accuracy"] = round(100 * global_wins / (global_wins + global_losses), 2) if global_wins + global_losses else None
            _backtest_state["max_losing_streak"] = max_streak
            _backtest_state["message"] = "Обработано активов: " + str(_backtest_state["assets_done"]) + "/" + str(len(symbols)) + "."
        _backtest_state["status"] = "completed"
        _backtest_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        _backtest_state["message"] = "Бэктест завершён. Процент рассчитан без ничьих; результаты не гарантируют будущую доходность."
    except Exception as exc:
        _backtest_state["status"] = "failed"
        _backtest_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        _backtest_state["message"] = "Бэктест остановлен: " + str(exc)[:240]



@app.get("/backtest/durations", response_class=HTMLResponse)
def duration_backtest_page():
    return HTMLResponse(r"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA · Rise/Fall expiry backtest</title><style>
body{margin:0;background:#080d18;color:#edf4ff;font:15px system-ui;padding:24px}main{max-width:980px;margin:auto}
.panel,.stat{background:#111a2a;border:1px solid #24334a;border-radius:14px;padding:16px;margin:12px 0}
.muted{color:#91a1b8}button{background:#5ce1f2;color:#07101b;border:0;border-radius:9px;padding:12px 18px;font-weight:800;cursor:pointer}
progress{width:100%;height:13px;accent-color:#5ce1f2}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;padding:10px;border-bottom:1px solid #24334a}
@media(max-width:650px){.grid{grid-template-columns:repeat(2,1fr)}}
</style><main><h1>NEBULA TRADER · RISE/FALL MASS BACKTEST</h1>
<p class="muted">Один и тот же сигнал на закрытии минутной свечи оценивается по тикам через 15, 30, 45, 60, 90, 120, 180, 240 и 300 секунд. Для каждого актива учитываются только сроки в его границах Rise/Fall по contracts_for. Это Deriv Synthetic, не BinoDex OTC.</p>
<div class="panel"><div id="state">Готов к запуску</div><progress id="progress" max="100" value="0"></progress><p class="muted" id="detail">Тест использует до 15 000 последних тиков на актив (страницы по 2 000).</p><button id="start">ЗАПУСТИТЬ МАССОВЫЙ БЭКТЕСТ</button></div>
<div class="grid"><div class="stat">Активы<b id="assets">0/0</b></div><div class="stat">Без экспирации<b id="unsupported">0</b></div><div class="stat">Ошибки<b id="errors">0</b></div><div class="stat">Источник<b>Deriv ticks</b></div><div class="stat">Сроки<b>9</b></div></div>
<div class="panel"><h3>Результаты по экспирации</h3><div style="overflow:auto"><table><thead><tr><th>Экспирация</th><th>Поддерживают активы</th><th>Сигналы</th><th>W</th><th>L</th><th>D</th><th>Точность</th><th>95% CI</th><th>OOS W/L</th><th>OOS accuracy</th><th>BUY W/L</th><th>SELL W/L</th><th>Макс. серия L</th></tr></thead><tbody id="rows"></tbody></table></div></div>
<div class="panel"><h3>Диагностика ошибок</h3><pre id="errlist" style="white-space:pre-wrap;overflow-wrap:anywhere;color:#ffb6b6">Ожидание диагностики…</pre></div>
<p class="muted">Вход — первый доступный тик после закрытия сигнальной минутной свечи; выход — первый тик на/после срока экспирации. Ничьи не входят в точность. Для каждого инструмента отдельно показана хронологическая проверка: первые 70% истории — train, последние 30% — нетронутый out-of-sample test. Если в тестовом окне мало сигналов, выводы ненадёжны. Результат не является прогнозом доходности.</p></main>
<script>
const $=id=>document.getElementById(id);
function render(d){const pct=d.assets_total?Math.round(d.assets_done/d.assets_total*100):0;
$('state').textContent=d.status==='completed'?'БЭКТЕСТ ЗАВЕРШЁН':d.status==='failed'?'БЭКТЕСТ ОСТАНОВЛЕН':d.status==='running'?'ИДЁТ МАССОВЫЙ БЭКТЕСТ':'ОЖИДАНИЕ';
$('progress').value=pct;$('detail').textContent=(d.message||'')+' · '+pct+'%';$('assets').textContent=d.assets_done+'/'+d.assets_total;$('unsupported').textContent=(d.unsupported_assets||[]).length;$('errors').textContent=d.errors||0;$('start').disabled=d.status==='running'||d.status==='starting';
$('errlist').textContent=(d.asset_errors||[]).slice(0,12).map(x=>x.symbol+': '+x.error).join(' | ')||(d.errors?'Подробности ошибок не сохранены.':'Ошибок пока нет.');$('rows').innerHTML=(d.durations||[]).map(x=>{const b=x.by_direction||{},buy=b.BUY||{},sell=b.SELL||{},test=(x.by_period||{}).test||{};return '<tr><td>'+x.label+'</td><td>'+x.assets_supported+'</td><td>'+x.signals+'</td><td>'+x.wins+'</td><td>'+x.losses+'</td><td>'+x.draws+'</td><td>'+(x.accuracy===null?'—':x.accuracy+'%')+'</td><td>'+(x.ci_lower===undefined?'—':x.ci_lower+'–'+x.ci_upper+'%')+'</td><td>'+test.wins+'/'+test.losses+'</td><td>'+(x.test_accuracy===null||x.test_accuracy===undefined?'—':x.test_accuracy+'% ('+test.signals+'; '+x.test_ci_lower+'–'+x.test_ci_upper+'%)')+'</td><td>'+buy.wins+'/'+buy.losses+'</td><td>'+sell.wins+'/'+sell.losses+'</td><td>'+x.max_losing_streak+'</td></tr>'}).join('')}
async function poll(){try{const r=await fetch('/api/backtest/durations/status');const d=await r.json();render(d);if(d.status==='running'||d.status==='starting')setTimeout(poll,5000)}catch(e){$('detail').textContent=e.message;setTimeout(poll,8000)}}
async function startRun(){ $('start').disabled=true;try{const r=await fetch('/api/backtest/durations/start',{method:'POST'});const d=await r.json();if(!r.ok&&r.status!==409)throw Error(d.message||'Не удалось запустить');render(d.status||{});poll()}catch(e){$('state').textContent=e.message;$('start').disabled=false}}
$('start').onclick=startRun;
async function boot(){try{const r=await fetch('/api/backtest/durations/status');const d=await r.json();render(d);if(d.status==='running'||d.status==='starting')poll()}catch(e){$('detail').textContent=e.message}}
boot();
</script></html>""")


@app.post("/api/backtest/durations/start")
@app.get("/api/backtest/durations/start")
def start_duration_backtest(max_assets: int = Query(0), symbols: str = Query(""), duration: int = Query(0)):
    if max_assets < 0 or max_assets > 500:
        return JSONResponse(status_code=400, content={"message": "max_assets: 0–500."})
    if duration not in (0, *_DURATION_PRESETS):
        return JSONResponse(status_code=400, content={"message": "duration must be 0 or one of the supported Rise/Fall durations."})
    selected_symbols = list(dict.fromkeys(x.strip().upper() for x in symbols.split(",") if x.strip()))
    if len(selected_symbols) > 20:
        return JSONResponse(status_code=400, content={"message": "Можно выбрать не более 20 активов."})
    with _duration_backtest_lock:
        if _duration_backtest_state.get("status") in ("running", "starting"):
            return JSONResponse(status_code=409, content={"message": "Мультиэкспирационный бэктест уже выполняется.", "status": _duration_backtest_state})
        _duration_backtest_state["status"] = "starting"
        thread = threading.Thread(target=run_mass_duration_backtest, args=(max_assets, 100000, selected_symbols or None, duration or None), daemon=True)
        thread.start()
    return {"ok": True, "message": "Массовый бэктест экспираций запущен.", "status": _duration_backtest_state}


@app.post("/api/backtest/durations/resume")
def resume_duration_backtest():
    with _duration_backtest_lock:
        if _duration_backtest_state.get("status") in ("running", "starting"):
            return JSONResponse(status_code=409, content={"message": "Бэктест уже выполняется."})
        if _duration_backtest_state.get("status") != "interrupted":
            return JSONResponse(status_code=409, content={"message": "Нет прерванного теста для продолжения.", "status": _duration_backtest_state})
        requested = _duration_backtest_state.get("requested_durations") or _DURATION_PRESETS
        duration_filter = requested[0] if len(requested) == 1 else None
        thread = threading.Thread(
            target=run_mass_duration_backtest,
            kwargs={
                "max_assets": 0,
                "tick_count": int(_duration_backtest_state.get("tick_count_per_asset") or 30000),
                "selected_symbols": _duration_backtest_state.get("selected_symbols") or None,
                "duration_filter": duration_filter,
            },
            daemon=True,
        )
        thread.start()
    return {"ok": True, "message": "Продолжаю бэктест с сохранённого checkpoint.", "status": _duration_backtest_state}


@app.get("/api/backtest/durations/status")
def duration_backtest_status():
    return dict(_duration_backtest_state)


@app.get("/backtest/run", response_class=HTMLResponse)
def backtest_run_page():
    return HTMLResponse(r"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA · Mass Backtest</title><style>
body{margin:0;background:#080d18;color:#edf4ff;font:15px system-ui;padding:24px}main{max-width:900px;margin:auto}
h1{font-size:27px}.muted{color:#91a1b8}.panel{background:#111a2a;border:1px solid #24334a;border-radius:15px;padding:18px;margin:14px 0}
progress{width:100%;height:14px;accent-color:#5ce1f2}button{background:#5ce1f2;color:#07101b;border:0;border-radius:10px;padding:12px 18px;font-weight:800}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.stat{background:#0b1422;padding:12px;border-radius:10px}.stat b{display:block;font-size:23px;margin-top:5px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;padding:9px;border-bottom:1px solid #24334a}
@media(max-width:600px){.grid{grid-template-columns:repeat(2,1fr)}}
</style><main><h1>NEBULA TRADER · MASS BACKTEST</h1>
<p class="muted">Историческая проверка строгой стратегии на закрытых свечах. Источник данных и рынок будут указаны в результатах. Это тест, не гарантия будущей доходности.</p>
<div class="panel"><div id="state">Подготовка к запуску…</div><progress id="progress" max="100" value="0"></progress><p class="muted" id="detail">Загружаю тестовую задачу.</p></div>
<div class="grid">
<div class="stat">Проверено активов<b id="assets">0/0</b></div><div class="stat">Сигналов<b id="signals">0</b></div>
<div class="stat">Успешность<b id="accuracy">—</b></div><div class="stat">Ошибки<b id="errors">0</b></div>
</div>
<div class="grid"><div class="stat">Победы<b id="wins">0</b></div><div class="stat">Поражения<b id="losses">0</b></div>
<div class="stat">Ничьи<b id="draws">0</b></div><div class="stat">Макс. серия минусов<b id="streak">0</b></div></div>
<div class="panel"><h3>Результаты по активам</h3><div style="overflow:auto"><table><thead><tr><th>Актив</th><th>Сигналы</th><th>W</th><th>L</th><th>D</th><th>Успешность</th></tr></thead><tbody id="rows"></tbody></table></div></div>
<p class="muted" id="note">Экспирация: одна следующая свеча. Вход условно считается по open следующей свечи, выход — по её close. Ничьи не включаются в процент успешности.</p>
</main><script>
const $=id=>document.getElementById(id);
async function start(){try{const r=await fetch('/api/backtest/start?timeframe=1m&history=500',{method:'POST'});const d=await r.json();if(!r.ok&&r.status!==409)throw new Error(d.message||'Не удалось запустить');$('state').textContent=d.message||'Бэктест уже выполняется';poll()}catch(e){$('state').textContent='Ошибка запуска: '+e.message}}
async function poll(){try{const r=await fetch('/api/backtest/status');const d=await r.json();const pct=d.assets_total?Math.round(d.assets_done/d.assets_total*100):0;
$('state').textContent=d.status==='completed'?'БЭКТЕСТ ЗАВЕРШЁН':d.status==='failed'?'БЭКТЕСТ ОСТАНОВЛЕН':d.status==='running'?'ИДЁТ МАССОВЫЙ БЭКТЕСТ':'ОЖИДАНИЕ';
$('progress').value=pct;$('detail').textContent=d.message+' · '+pct+'%';
$('assets').textContent=d.assets_done+'/'+d.assets_total;$('signals').textContent=d.signals;$('accuracy').textContent=d.accuracy===null?'—':d.accuracy+'%';
$('errors').textContent=d.errors;$('wins').textContent=d.wins;$('losses').textContent=d.losses;$('draws').textContent=d.draws;$('streak').textContent=d.max_losing_streak;
$('rows').innerHTML=(d.results||[]).map(x=>'<tr><td>'+x.symbol+'</td><td>'+(x.signals??'—')+'</td><td>'+(x.wins??'—')+'</td><td>'+(x.losses??'—')+'</td><td>'+(x.draws??'—')+'</td><td>'+(x.accuracy===null||x.accuracy===undefined?'—':x.accuracy+'%')+'</td></tr>').join('');
if(d.status==='running'||d.status==='starting')setTimeout(poll,5000);
}catch(e){$('detail').textContent='Не удалось обновить статус: '+e.message;setTimeout(poll,8000)}}
start();
</script></html>""")

@app.post("/api/backtest/start")
def start_mass_backtest(timeframe: str = Query("1m"), max_assets: int = Query(0), history: int = Query(500)):
    try:
        timeframe_seconds(timeframe)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})
    if max_assets < 0 or max_assets > 500 or history < 100 or history > 1000:
        return JSONResponse(status_code=400, content={"message": "max_assets: 0–500, history: 100–1000."})
    with _backtest_lock:
        if _backtest_state.get("status") == "running":
            return JSONResponse(status_code=409, content={"message": "Бэктест уже выполняется.", "status": _backtest_state})
        _backtest_state["status"] = "starting"
        thread = threading.Thread(target=run_mass_backtest, args=(timeframe, max_assets, history), daemon=True)
        thread.start()
    return {"ok": True, "message": "Массовый бэктест запущен.", "status": _backtest_state}


@app.get("/api/backtest/status")
def mass_backtest_status():
    return dict(_backtest_state)

MINI_APP_HTML = r"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#080d18"><title>NEBULA TRADER</title>
<style>
:root{color-scheme:dark;--bg:#080d18;--panel:#111a2a;--line:#24334a;--muted:#91a1b8;--text:#edf4ff;--cyan:#5ce1f2;--green:#42dda2;--red:#ff7184;--amber:#ffc36f}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 80% -10%,#1b3153 0,transparent 42%),var(--bg);color:var(--text);font:14px Inter,system-ui,Segoe UI,sans-serif}
main{max-width:760px;margin:auto;padding:20px 16px calc(28px + env(safe-area-inset-bottom))}
header{display:flex;align-items:center;justify-content:space-between;padding:8px 0 20px;border-bottom:1px solid var(--line)}
.brand{font-weight:900;letter-spacing:1.6px}.brand small{display:block;color:var(--muted);font-size:9px;letter-spacing:2px;margin-top:4px}
.pill{font-size:10px;color:var(--green);border:1px solid #285844;padding:6px 9px;border-radius:20px}
h1{font-size:27px;line-height:1.1;margin:24px 0 8px}p.lead{color:var(--muted);font-size:12px;line-height:1.6;margin:0 0 18px}
.panel{background:linear-gradient(145deg,#121d2e,#0d1523);border:1px solid var(--line);border-radius:16px;padding:16px;margin:12px 0}
.label{font-size:10px;letter-spacing:1.5px;color:var(--muted);font-weight:800;margin-bottom:9px}
select,button{font:inherit}select{width:100%;background:#0b1422;color:var(--text);border:1px solid #2b3c55;border-radius:10px;padding:13px;margin:3px 0 12px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:10px}.seg{display:flex;gap:7px;flex-wrap:wrap;margin:3px 0 12px}
.seg button{background:#0b1422;color:#aab9cf;border:1px solid #2b3c55;border-radius:9px;padding:10px 12px;flex:1;min-width:55px}
.seg button.active{border-color:var(--cyan);color:var(--cyan);background:#102637}
.primary{width:100%;padding:14px;border:0;border-radius:11px;background:linear-gradient(100deg,#54d9ef,#7186ff);color:#06101b;font-weight:900;letter-spacing:.5px}
.primary:disabled{opacity:.5}.muted{color:var(--muted)}.status{font-size:12px;color:#c5d2e5;line-height:1.5;margin-top:10px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.stat{background:#0b1422;border:1px solid var(--line);border-radius:11px;padding:12px}.stat b{font-size:21px;display:block}.stat span{font-size:9px;color:var(--muted);letter-spacing:1px}
.signal{border:1px solid var(--line);background:#0b1422;border-radius:12px;padding:13px;margin-top:9px}
.signal-head{display:flex;justify-content:space-between;align-items:center;gap:8px}.symbol{font-weight:900}.direction{font-weight:900;font-size:11px;padding:6px 8px;border-radius:7px}.BUY{color:var(--green);background:#12372d}.SELL{color:var(--red);background:#3a1c29}
.tier{font-size:9px;border:1px solid #52647e;border-radius:20px;padding:4px 7px;color:#c6d4e8;margin-left:6px}.tier.strong{color:var(--green);border-color:#286149}.tier.early{color:var(--amber);border-color:#70562d}
.details{font-size:11px;color:#afbdd1;line-height:1.7;margin-top:9px}.empty{color:var(--muted);font-size:12px;padding:14px 2px}
footer{text-align:center;color:#718099;font-size:10px;line-height:1.6;padding:20px 5px}
@media(min-width:600px){main{padding-top:28px}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.grid2 .panel{margin:0}}
</style></head><body><main>
<header><div class="brand">NEBULA TRADER<small>QUANTUM AI · MARKET INTELLIGENCE</small></div><div class="pill">● READ ONLY</div></header>
<h1>Рынок под контролем.<br><span style="color:var(--cyan)">Сигналы в одном окне.</span></h1>
<p class="lead">Аналитика Deriv Rise/Fall. Сигналы не гарантируют результат; автосделки отключены.</p>
<div class="grid2">
<section class="panel"><div class="label">ВЫБОР АКТИВА</div><select id="asset"><option>Загружаем инструменты…</option></select>
<div class="label">ТАЙМФРЕЙМ</div><div class="seg" id="tf"><button data-v="1m" class="active">1 мин</button><button data-v="5m">5 мин</button><button data-v="15m">15 мин</button></div>
<div class="label">ЭКСПИРАЦИЯ RISE/FALL · ПО ДОПУСКУ АКТИВА</div><div class="seg" id="expiry"><span class="muted">Загружаем допустимые длительности…</span></div>
<button class="primary" id="one">ПОЛУЧИТЬ СИГНАЛ</button><div class="status" id="oneStatus">Выбери актив и параметры.</div><div id="oneResult"></div></section>
<section class="panel"><div class="label">СКАНЕР РЫНКА</div><div class="stats"><div class="stat"><b id="checked">—</b><span>ПРОВЕРЕНО</span></div><div class="stat"><b id="buys">—</b><span>BUY</span></div><div class="stat"><b id="sells">—</b><span>SELL</span></div></div>
<button class="primary" id="scan" style="margin-top:14px">СКАНИРОВАТЬ ВСЕ РЫНКИ</button><div class="status" id="scanStatus">Сканирование использует актуальные свечи Deriv.</div><div id="results"></div></section>
</div>
<footer>Сигнал выдаётся только при 5–6 независимых подтверждениях из 6<br>Уровень отражает число совпавших признаков, а не вероятность выигрыша.<br>NEBULA TRADER · QUANTUM AI</footer>
</main>
<script>
let tf='1m',expirySeconds=60;
document.querySelectorAll('#tf button').forEach(b=>b.onclick=()=>{document.querySelectorAll('#tf button').forEach(x=>x.classList.remove('active'));b.classList.add('active');tf=b.dataset.v});
async function loadDurations(){
 const box=document.getElementById('expiry'),symbol=document.getElementById('asset').value;
 box.innerHTML='<span class="muted">Проверяем доступные экспирации…</span>';
 try{
  const r=await fetch('/api/miniapp/durations?symbol='+encodeURIComponent(symbol)),d=await r.json();
  if(!r.ok)throw Error(d.message||'Не удалось получить экспирации');
  const items=d.durations||[];
  if(!items.length)throw Error('Для этого актива нет доступных длительностей Rise/Fall.');
  expirySeconds=items.some(x=>x.seconds===expirySeconds)?expirySeconds:items[0].seconds;
  box.innerHTML=items.map(x=>'<button data-v="'+x.seconds+'" class="'+(x.seconds===expirySeconds?'active':'')+'">'+esc(x.label)+'</button>').join('');
  box.querySelectorAll('button').forEach(b=>b.onclick=()=>{box.querySelectorAll('button').forEach(x=>x.classList.remove('active'));b.classList.add('active');expirySeconds=Number(b.dataset.v)});
 }catch(e){box.innerHTML='<span class="muted">'+esc(e.message)+'</span>'}
}
document.getElementById('asset').addEventListener('change',loadDurations);
function esc(v){return String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function tier(score){return score>=5?['STRONG','strong']:['STRICT','']}
function card(s,expiryText){const t=tier(Number(s.score)||0);return '<div class="signal"><div class="signal-head"><span class="symbol">'+esc(s.symbol)+' <span class="tier '+t[1]+'">'+t[0]+'</span></span><span class="direction '+esc(s.signal)+'">'+(s.signal==='BUY'?'BUY ↑':'SELL ↓')+'</span></div><div class="details">Цена: '+esc(s.price)+'<br>Сила: '+esc(s.score)+'/6 · RSI '+esc(s.rsi)+' · ADX '+esc(s.adx)+(expiryText?'<br>Экспирация: '+esc(expiryText):'')+'<br>'+esc(s.reason)+'</div></div>'}
async function loadAssets(){const sel=document.getElementById('asset');try{const r=await fetch('/api/miniapp/assets');const d=await r.json();if(!r.ok)throw Error(d.message||'Не удалось получить активы');sel.innerHTML=d.assets.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');document.getElementById('oneStatus').textContent='Доступно активов: '+d.count;await loadDurations()}catch(e){sel.innerHTML='<option>Ошибка загрузки</option>';document.getElementById('oneStatus').textContent=e.message}}
document.getElementById('one').onclick=async()=>{const btn=document.getElementById('one'),status=document.getElementById('oneStatus'),out=document.getElementById('oneResult');btn.disabled=true;out.innerHTML='';status.textContent='Анализирую выбранный инструмент…';try{const q=new URLSearchParams({symbol:document.getElementById('asset').value,timeframe:tf,duration:String(expirySeconds)+'s'});const r=await fetch('/api/miniapp/signal?'+q);const d=await r.json();if(!r.ok)throw Error(d.message||'Ошибка анализа');status.textContent='Анализ завершён';out.innerHTML=d.signal==='BUY'||d.signal==='SELL'?card(d, d.expiry_label || (d.expiry_minutes+' мин')):'<div class="empty">Сейчас нет подтверждённого BUY/SELL. '+esc(d.reason)+'</div>'}catch(e){status.textContent=e.message}finally{btn.disabled=false}};
document.getElementById('scan').onclick=async()=>{const btn=document.getElementById('scan'),status=document.getElementById('scanStatus'),out=document.getElementById('results');btn.disabled=true;out.innerHTML='';status.textContent='Сканер проверяет рынки. Это может занять несколько минут…';try{const r=await fetch('/api/miniapp/scan?timeframe='+tf);const d=await r.json();if(!r.ok)throw Error(d.message||'Ошибка сканирования');const a=d.signals||[];document.getElementById('checked').textContent=d.count;document.getElementById('buys').textContent=a.filter(x=>x.signal==='BUY').length;document.getElementById('sells').textContent=a.filter(x=>x.signal==='SELL').length;status.textContent='Сканирование завершено · '+a.length+' подтверждённых сигналов';out.innerHTML=a.length?a.map(x=>card(x,'')).join(''):'<div class="empty">Подтверждённых сигналов нет. Не будем угадывать направление.</div>'}catch(e){status.textContent=e.message}finally{btn.disabled=false}};
loadAssets();
</script></body></html>"""

@app.get("/", response_class=HTMLResponse)
@app.get("/miniapp", response_class=HTMLResponse)
def home():
    return MINI_APP_HTML

@app.get("/api/miniapp/durations")
def miniapp_durations(symbol: str = Query(...)):
    try:
        symbols, _ = get_catalogue()
        allowed = {x.get("symbol") or x.get("underlying_symbol") for x in symbols}
        if symbol not in allowed:
            raise ValueError("Актив не найден в доступном каталоге.")
        if DATA_PROVIDER == "deriv":
            return deriv_rise_fall_durations(symbol)
        # OTCharts mode has no public per-contract duration metadata.
        return {"symbol": symbol, "min_seconds": 60, "max_seconds": 86400,
                "durations": [{"seconds": x, "label": format_contract_duration(x)}
                              for x in _DURATION_PRESETS]}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc), "durations": []})
    except Exception as exc:
        return JSONResponse(status_code=502, content={"message": str(exc)[:240], "durations": []})


@app.get("/api/miniapp/assets")
def miniapp_assets():
    try:
        symbols, total = get_catalogue()
        names = [x.get("symbol") or x.get("underlying_symbol") for x in symbols]
        return {"assets": [x for x in names if x], "count": len([x for x in names if x]), "catalogue_total": total}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"message": str(exc)[:240], "assets": []})

@app.get("/api/miniapp/scan")
def miniapp_scan(timeframe: str = Query("1m")):
    try:
        payload = quantum_scan(timeframe)
        candidates = [x for x in payload["signals"] if x.get("signal") in ("BUY", "SELL")]
        candidates.sort(key=lambda x: (x.get("score", 0), x.get("adx", 0)), reverse=True)
        return {"ok": True, "timeframe": timeframe, "count": payload["count"], "signals": candidates,
                "message": "Сила сетапа не является вероятностью выигрыша."}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"ok": False, "signals": [], "message": str(exc)[:300]})

@app.get("/api/miniapp/signal")
def miniapp_signal(symbol: str = Query(...), timeframe: str = Query("1m"),
                   bars: int = Query(1), duration: str = Query(None)):
    try:
        seconds = timeframe_seconds(timeframe)
        expiry_seconds = parse_contract_duration(duration) if duration else seconds * bars

        symbols, _ = get_catalogue()
        allowed = {x.get("symbol") or x.get("underlying_symbol") for x in symbols}
        if symbol not in allowed:
            raise ValueError("Актив не найден в доступном каталоге.")
        result = analyze_symbol(symbol, timeframe, seconds)
        if DATA_PROVIDER == "deriv":
            limits = deriv_rise_fall_durations(symbol)
            valid = {x["seconds"] for x in limits["durations"]}
            if expiry_seconds not in valid:
                raise ValueError("Эта экспирация недоступна для выбранного инструмента.")
        result["expiry_seconds"] = expiry_seconds
        result["expiry_label"] = format_contract_duration(expiry_seconds)
        result["expiry_minutes"] = round(expiry_seconds / 60, 2)
        return result
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=502, content={"message": str(exc)[:300]})

@app.get("/api/health")
def health():
    return {"ok": True, "service": "nebula-trader", "engine": "quantum-ai", "time": datetime.now(timezone.utc).isoformat()}

def quantum_scan(timeframe="1m"):
    """Run the same read-only candle analysis used by the public scan endpoint."""
    seconds = timeframe_seconds(timeframe)
    if DATA_PROVIDER != "deriv":
        if not os.getenv("OTCHARTS_API_KEY", "").strip():
            raise RuntimeError("Не задан OTCHARTS_API_KEY в Render.")
        venues = cached_get("/v1/venues", ttl=300).get("venues", [])
        book = next((v for v in venues if v.get("id") == VENUE), None)
        if not book or not book.get("open", False):
            raise RuntimeError("Ключ OTCharts не имеет доступа к книге BinoDex.")
    symbols, total = get_catalogue()
    if not symbols:
        raise RuntimeError("Deriv не вернул доступных инструментов." if DATA_PROVIDER == "deriv" else "OTCharts не вернул доступных инструментов BinoDex.")
    results = []
    for item in symbols:
        symbol = item.get("symbol") or item.get("underlying_symbol")
        if not symbol:
            continue
        try:
            results.append(analyze_symbol(symbol, timeframe, seconds))
        except Exception as exc:
            results.append({
                "symbol": symbol, "signal": "HOLD", "score": 0,
                "rsi": "—", "adx": "—", "atr": "—",
                "reason": "Анализ остановлен: " + str(exc)[:160],
            })
    return {"ok": True, "timeframe": timeframe, "count": len(results),
            "catalogue_total": total, "signals": results}


def get_catalogue():
    if DATA_PROVIDER == "deriv":
        return deriv_catalogue()
    data = cached_get("/v1/symbols", {"venue": VENUE}, ttl=300)
    symbols = data.get("symbols", [])
    available = [x for x in symbols if x.get("open") is not False]
    return available[:MAX_SCAN_ASSETS], data.get("count", len(symbols))

@app.get("/api/status")
def status():
    if DATA_PROVIDER == "deriv":
        try:
            assets, total = get_catalogue()
            return {"connected": bool(assets), "provider": "Deriv · public market data",
                    "asset_count": len(assets), "catalogue_total": total,
                    "message": "Deriv public feed connected. Available symbols: " + str(len(assets)) + ". No account token required for quotes."}
        except Exception as exc:
            return {"connected": False, "provider": "Deriv · connection error", "asset_count": 0,
                    "message": "Deriv feed check failed: " + str(exc)[:220]}
    if not os.getenv("OTCHARTS_API_KEY", "").strip():
        return {"connected": False, "provider": "OTCharts · ключ не задан", "asset_count": 0,
                "message": "Render не видит OTCHARTS_API_KEY. Добавьте ключ в Environment сервиса nebula-trader-site."}
    try:
        venues = cached_get("/v1/venues", ttl=300).get("venues", [])
        book = next((v for v in venues if v.get("id") == VENUE), None)
        if not book or not book.get("open", False):
            return {"connected": False, "provider": "OTCharts · BinoDex закрыт для ключа", "asset_count": 0,
                    "message": "Ключ распознан, но план OTCharts не открывает книгу BinoDex. Проверьте доступ книги в аккаунте OTCharts."}
        assets, total = get_catalogue()
        return {"connected": True, "provider": "OTCharts · BinoDex", "asset_count": len(assets),
                "catalogue_total": total,
                "message": "Источник подтверждён. Доступно инструментов для сканирования: " + str(len(assets)) + ". Нажмите RUN QUANTUM AI SCAN."}
    except Exception as exc:
        detail = str(exc)
        if "HTTP 401" in detail:
            message = "OTCharts отклонил ключ (401). Обновите OTCHARTS_API_KEY в Render."
        elif "HTTP 403" in detail:
            message = "Ключ работает, но доступ к книге BinoDex или инструментам ограничен тарифом."
        else:
            message = "Проверка OTCharts не пройдена: " + detail[:220]
        return {"connected": False, "provider": "OTCharts · ошибка проверки", "asset_count": 0, "message": message}

@app.get("/api/assets")
def assets():
    try:
        symbols, total = get_catalogue()
        return {"assets": symbols, "count": len(symbols), "catalogue_total": total}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"assets": [], "message": str(exc)})

@app.get("/api/scan")
def scan(timeframe: str = Query("1m")):
    try:
        seconds = timeframe_seconds(timeframe)
        if DATA_PROVIDER != "deriv":
            if not os.getenv("OTCHARTS_API_KEY", "").strip():
                raise RuntimeError("Не задан OTCHARTS_API_KEY в Render.")
            venues = cached_get("/v1/venues", ttl=300).get("venues", [])
            book = next((v for v in venues if v.get("id") == VENUE), None)
            if not book or not book.get("open", False):
                raise RuntimeError("Ключ OTCharts не имеет доступа к книге BinoDex.")
        symbols, _ = get_catalogue()
        if not symbols:
            raise RuntimeError("Deriv не вернул доступных инструментов.") if DATA_PROVIDER == "deriv" else RuntimeError("OTCharts не вернул доступных инструментов BinoDex.")
        results = []
        for item in symbols:
            symbol = item.get("symbol") or item.get("underlying_symbol")
            if symbol:
                try:
                    analyzed = analyze_symbol(symbol, timeframe, seconds)
                    if DATA_PROVIDER == "deriv":
                        direction = str(analyzed.get("signal", "HOLD")).upper()
                        qualified = [
                            row for row in (_duration_backtest_state.get("asset_results") or [])
                            if str(row.get("symbol", "")).upper() == str(symbol).upper()
                            and int(row.get("seconds", 0) or 0) == int(seconds)
                            and direction in (row.get("eligible_directions") or [])
                        ]
                        analyzed["qualified_expiries"] = sorted({
                            int(row["seconds"]) for row in (_duration_backtest_state.get("asset_results") or [])
                            if str(row.get("symbol", "")).upper() == str(symbol).upper()
                            and direction in (row.get("eligible_directions") or [])
                            and row.get("seconds") is not None
                        })
                        if direction in ("BUY", "SELL") and not qualified:
                            analyzed["signal"] = "HOLD"
                            analyzed["score"] = 0
                            analyzed["reason"] = "Не допущен: именно это направление и экспирация не подтвердили ≥90% минимум на 100 OOS-сделках."
                        elif qualified:
                            analyzed["qualification"] = "OOS ≥90% · минимум 100 сделок именно по этому направлению"
                    results.append(analyzed)
                except Exception as exc:
                    results.append({"symbol": symbol, "signal": "HOLD", "score": 0, "rsi": "—", "adx": "—", "atr": "—",
                                    "reason": "Анализ остановлен: " + str(exc)[:160]})
        source_label = "Deriv" if DATA_PROVIDER == "deriv" else "OTCharts/BinoDex"
        return {"ok": True, "engine": "Quantum AI", "timeframe": timeframe, "signals": results,
                "scanned": len(results), "message": "Сканирование завершено по свечам " + source_label + ". Сила сетапа не является вероятностью выигрыша."}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "signals": [], "message": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=502, content={"ok": False, "signals": [], "message": str(exc)})





# Authenticated, one-at-a-time forward validation runner (historical data only).
_FORWARD_TEST_LOCK = threading.Lock()
_FORWARD_TEST_PROCESS = None
_FORWARD_TEST_LOG = "/tmp/nebula_crash600_forward_test.log"
_FORWARD_TEST_RESULT = os.path.join(os.path.dirname(__file__), "backtest-results", "candidate-forward-crash600.json")

def _forward_test_authorized(request: Request):
    expected = os.getenv("DERIV_AUTO_TRADER_KEY", "").strip()
    supplied = request.headers.get("X-Auto-Trader-Key", "").strip()
    return bool(expected and supplied and hmac.compare_digest(expected, supplied))

@app.post("/api/forward-test/crash600/start")
def start_crash600_forward_test(request: Request):
    global _FORWARD_TEST_PROCESS
    if not _forward_test_authorized(request):
        return JSONResponse(status_code=403, content={"ok": False, "message": "Неверный ключ управления."})
    with _FORWARD_TEST_LOCK:
        if _FORWARD_TEST_PROCESS is not None and _FORWARD_TEST_PROCESS.poll() is None:
            return {"ok": True, "status": "running", "message": "Проверка CRASH600 уже выполняется."}
        try:
            os.makedirs(os.path.dirname(_FORWARD_TEST_RESULT), exist_ok=True)
            with open(_FORWARD_TEST_LOG, "w", encoding="utf-8") as log:
                _FORWARD_TEST_PROCESS = subprocess.Popen(
                    [sys.executable, os.path.join(SCRIPTS_DIR, "candidate_forward_test.py")],
                    cwd=os.path.dirname(__file__), stdout=log, stderr=subprocess.STDOUT,
                    env={**os.environ, "DATA_PROVIDER": "deriv"},
                )
            return {"ok": True, "status": "running", "pid": _FORWARD_TEST_PROCESS.pid,
                    "message": "Запущена историческая forward-проверка CRASH600; сделки не открываются."}
        except Exception as exc:
            return JSONResponse(status_code=500, content={"ok": False, "message": str(exc)[:240]})

@app.get("/api/forward-test/crash600/status")
def crash600_forward_test_status():
    with _FORWARD_TEST_LOCK:
        process = _FORWARD_TEST_PROCESS
        running = process is not None and process.poll() is None
        exit_code = None if process is None or running else process.returncode
    result = None
    try:
        with open(_FORWARD_TEST_RESULT, "r", encoding="utf-8") as handle:
            result = json.load(handle)
    except Exception:
        pass
    log_tail = ""
    try:
        with open(_FORWARD_TEST_LOG, "r", encoding="utf-8") as handle:
            log_tail = handle.read()[-3000:]
    except Exception:
        pass
    return {"ok": True, "status": "running" if running else ("completed" if result else "idle"),
            "exit_code": exit_code, "result": result, "log_tail": log_tail}

@app.get("/forward-test", response_class=HTMLResponse)
def forward_test_page():
    return HTMLResponse(r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA · Forward validation</title><style>
:root{color-scheme:dark}body{margin:0;padding:20px;background:#080d18;color:#edf4ff;font:15px system-ui}
main{max-width:780px;margin:auto}.panel{background:#111a2a;border:1px solid #293951;border-radius:15px;padding:18px;margin:14px 0}
a{color:#54d9ef}h1{font-size:26px}.muted{color:#91a1b8;line-height:1.55}
input{width:100%;box-sizing:border-box;padding:13px;border-radius:9px;border:1px solid #33445d;background:#0b1422;color:#fff;margin-top:8px}
button{border:0;border-radius:10px;padding:13px 18px;font-weight:800;cursor:pointer;margin:10px 8px 0 0;background:#54d9ef;color:#06101b}
button:disabled{opacity:.5;cursor:not-allowed}.status{font-size:20px;font-weight:800;margin:10px 0;color:#54d9ef}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b1422;border-radius:10px;padding:12px;font-size:12px;color:#c7d5e8}
.warn{border-color:#76572c;color:#ffd28a;background:#211b12}
</style></head><body><main>
<p><a href="/auto-trader">← К автотрейдеру</a></p><h1>CRASH600 · Forward validation</h1>
<p class="muted">Историческая проверка заранее зафиксированной стратегии: BUY, подтверждение 1m + 5m, экспирация 120 секунд. Никаких сделок на счёте не открывается.</p>
<div class="panel warn"><b>Важно</b><p>Первый прогон может пересекаться с ранее использованными данными и сам по себе не доказывает устойчивую доходность. Для серьёзной оценки нужны последующие независимые окна и достаточная выборка.</p></div>
<div class="panel"><label for="key">Ключ управления (вводится только в этом браузере)</label><input id="key" type="password" autocomplete="off" placeholder="Вставь DERIV_AUTO_TRADER_KEY из Render">
<button id="start">ЗАПУСТИТЬ ИСТОРИЧЕСКУЮ ПРОВЕРКУ</button><button id="refresh">ОБНОВИТЬ СТАТУС</button>
<p class="muted" id="message">Ожидание запуска.</p><div class="status" id="state">IDLE</div></div>
<div class="panel"><b>Результат проверки</b><pre id="result">Пока нет результата.</pre></div>
<div class="panel"><b>Последний журнал</b><pre id="log">Журнал появится после запуска.</pre></div>
<p class="muted">Ключ не сохраняется в localStorage/cookies и очищается после запроса запуска. Не отправляй его в чат и не публикуй.</p>
</main><script>
const $=id=>document.getElementById(id);
async function refresh(){try{const r=await fetch('/api/forward-test/crash600/status',{cache:'no-store'});const d=await r.json();if(!r.ok)throw Error(d.message||'Ошибка статуса');$('state').textContent=(d.status||'unknown').toUpperCase();$('message').textContent=d.status==='running'?'Проверка выполняется. Можно обновлять статус.':d.status==='completed'?'Проверка завершена. Изучи метрики и размер выборки.':d.status==='idle'?'Проверка ещё не запускалась.':'Проверка завершилась без итогового файла.';$('start').disabled=d.status==='running';$('result').textContent=d.result?JSON.stringify(d.result,null,2):'Пока нет итогового результата.';$('log').textContent=d.log_tail||'Журнал пока пуст.'}catch(e){$('message').textContent=e.message}}
$('start').onclick=async()=>{const key=$('key').value.trim();if(!key){$('message').textContent='Введи ключ управления из Render.';return}const b=$('start');b.disabled=true;$('message').textContent='Отправляю запрос…';try{const r=await fetch('/api/forward-test/crash600/start',{method:'POST',headers:{'X-Auto-Trader-Key':key}});const d=await r.json();if(!r.ok)throw Error(d.message||'Не удалось запустить');$('message').textContent=d.message||'Запуск принят.'}catch(e){$('message').textContent=e.message}finally{$('key').value='';await refresh()}};
$('refresh').onclick=refresh;refresh();setInterval(refresh,5000);
</script></body></html>""")

@app.get("/auto-trader", response_class=HTMLResponse)
def auto_trader_page():
    return HTMLResponse(r"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA · Auto Trader DEMO</title><style>
:root{color-scheme:dark}body{margin:0;background:#080d18;color:#edf4ff;font:15px system-ui;padding:22px}
main{max-width:850px;margin:auto}.panel{background:#111a2a;border:1px solid #293951;border-radius:15px;padding:18px;margin:14px 0}
h1{font-size:27px}.muted{color:#91a1b8;line-height:1.55}.status{font-size:20px;font-weight:800;margin:12px 0}
.badge{display:inline-block;padding:6px 10px;border-radius:8px;background:#12372d;color:#42dda2;font-size:11px;font-weight:800}
button{border:0;border-radius:10px;padding:13px 18px;font-weight:800;cursor:pointer;margin:8px 8px 0 0}
.start{background:#54d9ef;color:#06101b}.stop{background:#ff7184;color:#220810}
input{width:100%;box-sizing:border-box;padding:13px;border-radius:9px;border:1px solid #33445d;background:#0b1422;color:#fff;margin-top:8px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.stat{background:#0b1422;padding:12px;border-radius:10px}.stat b{display:block;font-size:20px;margin-top:5px}
table{width:100%;border-collapse:collapse;font-size:12px}td,th{text-align:left;padding:9px;border-bottom:1px solid #293951}
.warn{border-color:#76572c;background:#211b12;color:#ffd28a}
@media(max-width:600px){.grid{grid-template-columns:repeat(2,1fr)}}
</style><main><p><a href="/" style="color:#54d9ef">← NEBULA TRADER</a></p>
<h1>NEBULA TRADER · AUTO EXECUTION</h1>
<p class="muted">Автоматическое открытие Rise/Fall на Deriv. Только DEMO-счёт. Реальные счета технически заблокированы в этом модуле.</p>
<div class="panel warn"><b>Режим безопасности</b><p>CRASH600 · BUY/CALL и SELL/PUT по направлению · Trend Momentum · 1m + 5m подтверждение · экспирация 120–300 секунд (доступность проверяется Deriv) · ставка задаётся вручную · максимум 5 сделок за сессию · стоп при убытке 3 выбранных ставок. Начальный и текущий баланс берутся с фактического DEMO-счёта Deriv. Это ограничения кода, не обещание доходности.</p></div>
<div class="panel"><div class="badge">DEMO ONLY</div><div class="status" id="state">Проверяем настройки…</div><p class="muted" id="message">Загрузка статуса.</p>
<div class="grid"><div class="stat">Сделок<b id="trades">0/5</b></div><div class="stat">W / L<b id="wl">0 / 0</b></div><div class="stat">P/L сессии<b id="profit">0.00</b></div><div class="stat">Начальный баланс<b id="initialBalance">—</b></div><div class="stat">Текущий баланс<b id="currentBalance">—</b></div><div class="stat">Ставка<b id="shownStake">1.00</b></div></div>
<p class="muted">Последний сигнал: <b id="signal">—</b><br>Последняя проверка: <span id="scan">—</span><br>Активный контракт: <span id="active">нет</span></p>
<label for="stake">Ставка за одну сделку (в валюте DEMO-счёта)</label><input id="stake" type="number" min="0.01" step="0.01" value="1.00"><label for="duration">Экспирация контракта</label><select id="duration" style="width:100%;padding:13px;border-radius:9px;border:1px solid #33445d;background:#0b1422;color:#fff;margin-top:8px"><option value="120" selected>2 минуты</option><option value="180">3 минуты</option><option value="240">4 минуты</option><option value="300">5 минут</option></select><p class="muted">Анализ остаётся на 1 минуте. Робот работает только с CRASH600 и рассматривает BUY/CALL или SELL/PUT, только когда направление 1m совпадает с 5m (score 5/5 и 4/5+). Доступные для CRASH600 экспирации: 2, 3, 4 или 5 минут (перед входом проверяются на Deriv). Стоп-лимит убытка: 3 выбранные ставки.</p><label for="control">Ключ управления (DERIV_AUTO_TRADER_KEY из Render)</label><input id="control" type="password" autocomplete="off" placeholder="Введи ключ управления">
<button class="start" id="start">ЗАПУСТИТЬ DEMO-АВТОТОРГОВЛЮ</button><button class="stop" id="stop">ОСТАНОВИТЬ</button>
<p class="muted" id="config">Проверка конфигурации…</p></div>
<div class="panel"><h3>Общая статистика · все сессии</h3><div class="grid"><div class="stat">Всего сделок<b id="allTrades">—</b></div><div class="stat">Победы / поражения / ничьи<b id="allWL">—</b></div><div class="stat">Проходимость<b id="allRate">—</b></div><div class="stat">Общий P/L<b id="allProfit">—</b></div><div class="stat">Сессий<b id="allSessions">—</b></div></div><div style="overflow:auto;margin-top:12px"><table><thead><tr><th>Экспирация</th><th>Сделки</th><th>W/L/D</th><th>Проходимость</th><th>P/L</th></tr></thead><tbody id="durationStats"></tbody></table></div><p class="muted" id="historyStatus">Загрузка постоянной статистики…</p></div>
<div class="panel"><h3>История сессии</h3><div style="overflow:auto"><table><thead><tr><th>Время</th><th>Актив</th><th>Сторона</th><th>Ставка</th><th>Результат</th><th>P/L</th><th>Контракт</th></tr></thead><tbody id="history"></tbody></table></div></div>
<p class="muted">Ключ управления не сохраняется в браузере. Токен Deriv вводить сюда не нужно: он хранится только в Render Environment. Остановка запрещает новые входы; уже открытый контракт отслеживается до закрытия. На бесплатном Render сервис может засыпать, поэтому непрерывная работа не гарантируется.</p>
</main><script>
const $=id=>document.getElementById(id);
function key(){return $('control').value.trim()}
async function call(path,method='GET',body=null){const headers={};if(method!=='GET')headers['X-Auto-Trader-Key']=key();if(body!==null)headers['Content-Type']='application/json';const r=await fetch(path,{method,headers,body:body===null?undefined:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.message||'Ошибка запроса');return d}
function render(d){$('state').textContent=(d.status||'unknown').toUpperCase()+(d.armed?' · ВКЛЮЧЁН':'');$('message').textContent=d.message||'—';$('trades').textContent=(d.trades_this_session||0)+'/'+(d.max_trades_per_session||5);$('wl').textContent=(d.wins||0)+' / '+(d.losses||0);$('profit').textContent=Number(d.realized_profit||0).toFixed(2)+' '+(d.currency||'USD');$('initialBalance').textContent=d.initial_balance===null||d.initial_balance===undefined?'—':Number(d.initial_balance).toFixed(2)+' '+(d.balance_currency||d.currency||'USD');$('currentBalance').textContent=d.current_balance===null||d.current_balance===undefined?'—':Number(d.current_balance).toFixed(2)+' '+(d.balance_currency||d.currency||'USD');$('shownStake').textContent=Number(d.stake||1).toFixed(2)+' '+(d.currency||'USD');$('signal').textContent=d.last_signal?((d.last_signal.symbol||'CRASH600')+' · '+d.last_signal.signal+' · '+d.last_signal.score+'/5'):'—';$('scan').textContent=d.last_scan_at||'—';$('active').textContent=d.active_contract?String(d.active_contract.contract_id):'нет';$('config').textContent='Сервер настроен: '+(d.configured?'да':'нет')+' · Администратор включил DEMO-автоторговлю: '+(d.enabled_by_admin?'да':'нет')+' · Режим: DEMO ONLY';$('history').innerHTML=(d.trades||[]).slice().reverse().map(t=>'<tr><td>'+String(t.opened_at||'').replace('T',' ').slice(0,19)+'</td><td>'+t.symbol+'</td><td>'+t.direction+'</td><td>'+t.stake+' '+t.currency+'</td><td>'+t.status+'</td><td>'+(t.profit===null?'—':t.profit+' '+t.currency)+'</td><td>'+t.contract_id+'</td></tr>').join('')}
async function poll(){try{render(await call('/api/auto-trader/status'))}catch(e){$('message').textContent=e.message}}
async function loadOverall(){try{const r=await fetch('/api/auto-trader/history');const d=await r.json();if(!r.ok)throw Error(d.message||'База недоступна');const t=d.totals||{};$('allTrades').textContent=t.trades??0;$('allWL').textContent=(t.wins??0)+' / '+(t.losses??0)+' / '+(t.draws??0);$('allRate').textContent=(t.win_rate??0).toFixed(1)+'%';$('allProfit').textContent=Number(t.profit??0).toFixed(2);$('allSessions').textContent=t.sessions??0;$('durationStats').innerHTML=(d.by_duration||[]).map(x=>'<tr><td>'+x.duration_seconds+' сек</td><td>'+x.trades+'</td><td>'+x.wins+'/'+x.losses+'/'+x.draws+'</td><td>'+Number(x.win_rate||0).toFixed(1)+'%</td><td>'+Number(x.profit||0).toFixed(2)+'</td></tr>').join('');$('historyStatus').textContent='Учитываются только закрытые контракты, подтверждённые Deriv.'}catch(e){$('historyStatus').textContent='Статистика временно недоступна: '+e.message}}
$('start').onclick=async()=>{try{render(await call('/api/auto-trader/start','POST',{stake:Number($('stake').value),duration_seconds:Number($('duration').value)}));poll()}catch(e){$('message').textContent=e.message}};
$('stop').onclick=async()=>{try{render(await call('/api/auto-trader/stop','POST'));poll()}catch(e){$('message').textContent=e.message}};
poll();loadOverall();setInterval(poll,5000);setInterval(loadOverall,15000);
</script></html>""")


@app.get("/api/auto-trader/status")
def auto_trader_status():
    from auto_trader import manager
    return manager.status()

@app.get("/api/auto-trader/history")
def auto_trader_history():
    try:
        import nebula_store
        return nebula_store.history_stats()
    except Exception as exc:
        return JSONResponse(status_code=503, content={"ok": False, "message": "История Supabase недоступна: " + str(exc)[:180]})


@app.post("/api/auto-trader/start")
async def auto_trader_start(request: Request):
    from auto_trader import manager
    try:
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        return manager.start(request.headers.get("X-Auto-Trader-Key", ""), payload.get("stake", 1.0), payload.get("duration_seconds", 120))
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"message": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)[:300]})


@app.post("/api/auto-trader/stop")
def auto_trader_stop(request: Request):
    from auto_trader import manager
    try:
        return manager.stop(request.headers.get("X-Auto-Trader-Key", ""))
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"message": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)[:300]})


# Telegram bot: read-only commands backed by the same Deriv signal engine.
_TELEGRAM_SEEN_UPDATES = set()
_TELEGRAM_WEBHOOK_DEFAULT = "https://nebula-trader-site.onrender.com/telegram/webhook"

def _telegram_token():
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

def _telegram_secret(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]

def _telegram_api(method, payload):
    token = _telegram_token()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured.")
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("Telegram API " + method + " failed: " + str(result.get("description", "unknown error"))[:200])
    return result.get("result")

def _telegram_send(chat_id, text):
    try:
        _telegram_api("sendMessage", {
            "chat_id": chat_id,
            "text": text[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
    except Exception as exc:
        print("Telegram sendMessage error:", str(exc)[:240])

def _telegram_timeframe(value):
    value = (value or "1m").strip().lower()
    if value not in ("1m", "5m", "15m"):
        raise ValueError("Таймфрейм должен быть 1m, 5m или 15m.")
    return value

def _telegram_signal_line(item):
    direction = item.get("signal", "HOLD")
    arrow = "🟢 BUY ↑" if direction == "BUY" else "🔴 SELL ↓"
    return (
        "<b>" + escape(str(item.get("symbol", "—"))) + "</b> · " + arrow
        + " · сила " + escape(str(item.get("score", "—"))) + "/6"
        + "\nЦена: " + escape(str(item.get("price", "—")))
        + " · RSI: " + escape(str(item.get("rsi", "—")))
        + " · ADX: " + escape(str(item.get("adx", "—")))
        + "\n" + escape(str(item.get("reason", "")))[:220]
    )

def _telegram_run_scan(chat_id, timeframe, best_only=False):
    try:
        payload = quantum_scan(timeframe)
        candidates = [
            item for item in payload.get("signals", [])
            if item.get("signal") in ("BUY", "SELL")
        ]
        candidates.sort(
            key=lambda item: (float(item.get("score") or 0), float(item.get("adx") or 0)),
            reverse=True,
        )
        if not candidates:
            _telegram_send(
                chat_id,
                "🔎 <b>NEBULA TRADER</b>\n"
                "Подтверждённых BUY/SELL сейчас нет. Сканирование не будет угадывать направление.\n"
                "Проверено инструментов: " + str(payload.get("count", len(payload.get("signals", []))))
                + "\nТаймфрейм: " + escape(timeframe),
            )
            return
        if best_only:
            text = "🏆 <b>ЛУЧШИЙ ТЕКУЩИЙ СЕТАП</b>\n" + _telegram_signal_line(candidates[0])
        else:
            lines = [
                "🧠 <b>NEBULA TRADER · SCAN</b>",
                "Таймфрейм: " + escape(timeframe)
                + " · Проверено: " + str(payload.get("count", len(payload.get("signals", [])))),
                "Подтверждённых сигналов: " + str(len(candidates)),
                "",
            ]
            lines.extend(_telegram_signal_line(item) for item in candidates[:10])
            if len(candidates) > 10:
                lines.append("\nПоказаны 10 из " + str(len(candidates)) + " сигналов.")
            text = "\n\n".join(lines)
        text += "\n\n⚠️ Сила сетапа — не вероятность выигрыша. Только аналитика, без автоматических сделок."
        _telegram_send(chat_id, text)
    except Exception as exc:
        _telegram_send(chat_id, "⚠️ Не удалось выполнить сканирование: " + escape(str(exc)[:500]))

def _telegram_handle_update(update):
    message = update.get("message") or update.get("edited_message")
    if not message or not message.get("chat"):
        return
    chat_id = message["chat"]["id"]
    raw = (message.get("text") or "").strip()
    if not raw.startswith("/"):
        return
    parts = raw.split()
    command = parts[0].split("@", 1)[0].lower()
    args = parts[1:]
    if command in ("/start", "/help"):
        _telegram_send(
            chat_id,
            "🧠 <b>NEBULA TRADER · QUANTUM AI</b>\n\n"
            "Аналитика рынков Deriv Synthetic на публичных рыночных данных.\n\n"
            "/scan [1m|5m|15m] — сканировать рынки\n"
            "/best [1m|5m|15m] — лучший текущий BUY/SELL\n"
            "/signal SYMBOL [1m|5m|15m] — анализ одного инструмента\n"
            "/markets — доступные инструменты\n"
            "/help — помощь\n\n"
            "Режим только для чтения. Бот не подключается к торговому счёту и не открывает сделки.",
        )
    elif command in ("/scan", "/best"):
        try:
            timeframe = _telegram_timeframe(args[0] if args else "1m")
        except ValueError as exc:
            _telegram_send(chat_id, escape(str(exc)))
            return
        _telegram_send(chat_id, "⏳ Запустил анализ Deriv Synthetic (" + escape(timeframe) + "). Результат пришлю отдельным сообщением.")
        _telegram_run_scan(chat_id, timeframe, best_only=(command == "/best"))
    elif command == "/markets":
        try:
            symbols, total = get_catalogue()
            names = [item.get("symbol") or item.get("underlying_symbol") for item in symbols]
            names = [name for name in names if name]
            _telegram_send(
                chat_id,
                "📊 <b>Доступные рынки Deriv Synthetic</b>\n"
                + "Инструментов: " + str(len(names)) + " / " + str(total) + "\n"
                + escape(", ".join(names[:70]))
                + ("\n…" if len(names) > 70 else ""),
            )
        except Exception as exc:
            _telegram_send(chat_id, "⚠️ Не удалось получить каталог: " + escape(str(exc)[:400]))
    elif command == "/signal":
        if not args:
            _telegram_send(chat_id, "Использование: <code>/signal 1HZ10V 1m</code>")
            return
        symbol = args[0].upper()
        try:
            timeframe = _telegram_timeframe(args[1] if len(args) > 1 else "1m")
            symbols, _ = get_catalogue()
            allowed = {item.get("symbol") or item.get("underlying_symbol") for item in symbols}
            if symbol not in allowed:
                raise ValueError("Инструмент не найден в доступном каталоге Deriv.")
            result = analyze_symbol(symbol, timeframe, timeframe_seconds(timeframe))
            if result.get("signal") in ("BUY", "SELL"):
                _telegram_send(chat_id, "📍 <b>АНАЛИЗ ИНСТРУМЕНТА</b>\n" + _telegram_signal_line(result)
                               + "\n\nТаймфрейм: " + escape(timeframe)
                               + "\n⚠️ Сила сетапа не является вероятностью выигрыша.")
            else:
                _telegram_send(chat_id, "⏸ <b>" + escape(symbol) + " · HOLD</b>\n"
                               + escape(str(result.get("reason", "Нет подтверждённого направления.")))
                               + "\nТаймфрейм: " + escape(timeframe))
        except Exception as exc:
            _telegram_send(chat_id, "⚠️ " + escape(str(exc)[:450]))
    else:
        _telegram_send(chat_id, "Неизвестная команда. Используй /help.")

@app.post("/telegram/webhook")
async def telegram_webhook(request: Request, background_tasks: BackgroundTasks):
    token = _telegram_token()
    if not token:
        return JSONResponse(status_code=503, content={"ok": False, "message": "Telegram bot is not configured."})
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(supplied, _telegram_secret(token)):
        return JSONResponse(status_code=403, content={"ok": False})
    try:
        update = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"ok": False})
    update_id = update.get("update_id")
    if update_id is not None:
        if update_id in _TELEGRAM_SEEN_UPDATES:
            return {"ok": True}
        _TELEGRAM_SEEN_UPDATES.add(update_id)
        if len(_TELEGRAM_SEEN_UPDATES) > 2000:
            _TELEGRAM_SEEN_UPDATES.clear()
    background_tasks.add_task(_telegram_handle_update, update)
    return {"ok": True}

@app.get("/api/bot-status")
def telegram_bot_status():
    return {
        "configured": bool(_telegram_token()),
        "webhook_url": os.getenv("TELEGRAM_WEBHOOK_URL", _TELEGRAM_WEBHOOK_DEFAULT),
        "mode": "webhook" if _telegram_token() else "disabled",
        "trading": False,
    }

@app.on_event("startup")
def auto_start_duration_backtest_for_target_deploy():
    # One-shot launch only on the exact deployment explicitly selected in Render.
    target_commit = os.getenv("AUTO_START_DURATION_BACKTEST_COMMIT", "").strip()
    deployed_commit = os.getenv("RENDER_GIT_COMMIT", "").strip()
    marker = "/tmp/nebula_duration_backtest_autostarted"
    resume_pending = _duration_backtest_state.get("status") == "interrupted"
    if not resume_pending and (not target_commit or not deployed_commit.startswith(target_commit)):
        return
    if os.path.exists(marker) and not resume_pending:
        return
    try:
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write(deployed_commit)
        print("[duration-backtest] Автозапуск полного теста для целевого деплоя.", flush=True)
        threading.Thread(
            target=run_mass_duration_backtest,
            kwargs={"max_assets": 0, "tick_count": 30000, "selected_symbols": None},
            daemon=True
        ).start()
    except Exception as exc:
        print("[duration-backtest] Ошибка автозапуска: " + str(exc)[:180], flush=True)


@app.on_event("startup")
def configure_telegram_webhook():
    token = _telegram_token()
    if not token:
        print("Telegram bot disabled: TELEGRAM_BOT_TOKEN is not configured.")
        return
    webhook_url = os.getenv("TELEGRAM_WEBHOOK_URL", _TELEGRAM_WEBHOOK_DEFAULT).strip()
    try:
        _telegram_api("setWebhook", {
            "url": webhook_url,
            "secret_token": _telegram_secret(token),
            "allowed_updates": ["message"],
            "drop_pending_updates": False,
        })
        _telegram_api("setMyCommands", {"commands": [
            {"command": "scan", "description": "Сканировать рынки Deriv"},
            {"command": "best", "description": "Лучший текущий сетап"},
            {"command": "signal", "description": "Анализ одного инструмента"},
            {"command": "markets", "description": "Список доступных рынков"},
            {"command": "help", "description": "Помощь"},
        ]})
        print("Telegram webhook configured:", webhook_url)
    except Exception as exc:
        print("Telegram webhook configuration failed:", str(exc)[:300])

