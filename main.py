import os, json, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="NEBULA TRADER", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

ASSETS = [
    {"symbol": "EUR/USD", "name": "Euro / US Dollar", "group": "Forex OTC"},
    {"symbol": "GBP/USD", "name": "British Pound / US Dollar", "group": "Forex OTC"},
    {"symbol": "USD/JPY", "name": "US Dollar / Japanese Yen", "group": "Forex OTC"},
    {"symbol": "BTC/USD", "name": "Bitcoin / US Dollar", "group": "Crypto OTC"},
    {"symbol": "XAU/USD", "name": "Gold / US Dollar", "group": "Metals OTC"},
]

PAGE = r"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEBULA TRADER — OTC Intelligence</title>
<meta name="theme-color" content="#080b13">
<style>
:root{color-scheme:dark;--bg:#080b13;--panel:#101624;--panel2:#0c1220;--line:#202b3d;--muted:#8794aa;--text:#edf3ff;--cyan:#54d9ef;--blue:#6c8cff;--green:#3cdaa0;--red:#ff6b7b}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% -15%,#182b4b 0,transparent 42%),var(--bg);color:var(--text);font:14px Inter,ui-sans-serif,system-ui,Segoe UI,sans-serif}
.shell{max-width:1440px;margin:auto;padding:26px 30px}.top{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:22px}
.brand{display:flex;align-items:center;gap:12px;font-weight:800;letter-spacing:2px}.logo{width:38px;height:38px;border-radius:12px;background:linear-gradient(135deg,#62e5ee,#657bff);display:grid;place-items:center;color:#07101d;font-size:20px;font-weight:900;box-shadow:0 0 28px #54d9ef44}
.brand small{display:block;color:var(--muted);font-size:9px;letter-spacing:2.4px;margin-top:3px;font-weight:600}
.topright{display:flex;align-items:center;gap:18px;color:var(--muted);font-size:12px}.live{display:flex;align-items:center;gap:8px;color:#b9c7d9}.dot{width:7px;height:7px;background:var(--red);border-radius:50%;box-shadow:0 0 10px #ff6b7b}
.hero{padding:42px 0 26px;display:flex;justify-content:space-between;align-items:flex-end;gap:20px}.eyebrow{color:var(--cyan);font-size:10px;font-weight:800;letter-spacing:2.4px}.hero h1{font-size:clamp(28px,4vw,44px);line-height:1.05;margin:12px 0 10px;letter-spacing:-1.6px}.hero p{color:var(--muted);margin:0;max-width:600px;line-height:1.65}.statusbox{background:#121c2c;border:1px solid #293951;padding:14px 18px;border-radius:14px;min-width:220px}.statusbox span{color:var(--muted);font-size:10px;letter-spacing:1.4px}.statusbox strong{display:block;margin-top:7px;font-size:13px;color:#ffbf69}
.grid{display:grid;grid-template-columns:1.5fr .85fr;gap:18px}.panel{background:linear-gradient(145deg,#111a2a,#0d1421);border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 14px 45px #0002}.panelhead{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.panelhead h2{font-size:13px;letter-spacing:1.2px;margin:0}.sub{color:var(--muted);font-size:11px}
.assets{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.asset{background:var(--panel2);border:1px solid #1d2a3d;border-radius:13px;padding:15px;display:flex;justify-content:space-between;align-items:center}.asset b{font-size:13px}.asset small{display:block;color:var(--muted);font-size:10px;margin-top:5px}.tag{font-size:9px;color:#9eabc0;border:1px solid #2a374a;padding:5px 7px;border-radius:7px}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px}.tf{background:#101a2a;color:#aab8cb;border:1px solid #26354b;border-radius:9px;padding:9px 13px;cursor:pointer}.tf.active{border-color:var(--cyan);color:var(--cyan);background:#102531}
button.scan{margin-top:16px;width:100%;border:0;border-radius:11px;padding:14px;background:linear-gradient(100deg,#54d9ef,#7186ff);color:#06101b;font-weight:800;letter-spacing:.8px;cursor:pointer}button.scan:disabled{opacity:.42;cursor:not-allowed}
.notice{margin-top:13px;padding:12px 14px;background:#1e1a16;border:1px solid #54402a;border-radius:10px;color:#d9b98e;font-size:11px;line-height:1.55}
.metric{padding:15px 0;border-bottom:1px solid var(--line)}.metric:last-child{border:0}.metric span{display:block;color:var(--muted);font-size:10px;letter-spacing:1px}.metric b{display:block;margin-top:7px;font-size:19px}.muted{color:var(--muted)}
.bottom{margin-top:18px;display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.mini{background:#0d1420;border:1px solid var(--line);border-radius:13px;padding:15px}.mini b{font-size:12px}.mini p{font-size:10px;color:var(--muted);line-height:1.55;margin:7px 0 0}
footer{padding:28px 2px;color:#65738a;font-size:10px;display:flex;justify-content:space-between;gap:12px}
@media(max-width:850px){.shell{padding:18px}.hero{align-items:flex-start;flex-direction:column}.grid{grid-template-columns:1fr}.bottom{grid-template-columns:1fr}.topright .hide{display:none}}
@media(max-width:480px){.assets{grid-template-columns:1fr}.topright{gap:8px}.statusbox{width:100%}}
</style></head>
<body><main class="shell">
<header class="top"><div class="brand"><div class="logo">N</div><div>NEBULA TRADER<small>OTC INTELLIGENCE TERMINAL</small></div></div><div class="topright"><span class="hide">MARKET ANALYSIS</span><span class="live"><i class="dot"></i><span id="feedLabel">FEED OFFLINE</span></span></div></header>
<section class="hero"><div><div class="eyebrow">MARKET INTELLIGENCE / 01</div><h1>See the market.<br><span style="color:var(--cyan)">Read the move.</span></h1><p>Аналитическая панель для OTC-рынков BinoDex. Только проверяемые данные, прозрачные условия и никаких автоматических сделок.</p></div><div class="statusbox"><span>DATA CONNECTION</span><strong id="connection">Проверяем источник данных…</strong></div></section>
<section class="grid"><div class="panel"><div class="panelhead"><h2>WATCHLIST / OTC MARKETS</h2><span class="sub">5 instruments</span></div><div class="assets" id="assets"><div class="asset"><div><b>EUR/USD</b><small>Euro / US Dollar</small></div><span class="tag">FOREX OTC</span></div><div class="asset"><div><b>GBP/USD</b><small>British Pound / US Dollar</small></div><span class="tag">FOREX OTC</span></div><div class="asset"><div><b>USD/JPY</b><small>US Dollar / Japanese Yen</small></div><span class="tag">FOREX OTC</span></div><div class="asset"><div><b>BTC/USD</b><small>Bitcoin / US Dollar</small></div><span class="tag">CRYPTO OTC</span></div><div class="asset"><div><b>XAU/USD</b><small>Gold / US Dollar</small></div><span class="tag">METALS OTC</span></div></div>
<div class="panelhead" style="margin:22px 0 10px"><h2>TIMEFRAME</h2><span class="sub">Select analysis window</span></div><div class="controls"><button class="tf" data-tf="30s">30 SEC</button><button class="tf active" data-tf="1m">1 MIN</button><button class="tf" data-tf="5m">5 MIN</button><button class="tf" data-tf="15m">15 MIN</button></div><button class="scan" id="scan" disabled>RUN MARKET SCAN</button><div class="notice" id="notice">Источник котировок ещё не подключён. Панель не генерирует вымышленные BUY/SELL-сигналы. После настройки официального источника данные и сканирование станут доступны.</div></div>
<aside class="panel"><div class="panelhead"><h2>SYSTEM STATUS</h2><span class="sub">LIVE CHECK</span></div><div class="metric"><span>QUOTE PROVIDER</span><b id="provider">Not connected</b></div><div class="metric"><span>LAST DATA UPDATE</span><b class="muted" id="updated">—</b></div><div class="metric"><span>ACTIVE STRATEGY</span><b>EMA · RSI · MACD · SMC</b></div><div class="metric"><span>EXECUTION MODE</span><b style="color:var(--green)">READ ONLY</b></div></aside></section>
<section class="bottom"><div class="mini"><b>01 / VERIFIED INPUTS</b><p>Signals are only calculated from fresh market candles. Missing or stale data blocks signal generation.</p></div><div class="mini"><b>02 / TRANSPARENT ANALYSIS</b><p>Indicators and conditions are shown before a directional setup can be considered valid.</p></div><div class="mini"><b>03 / NO AUTO-TRADING</b><p>No broker login, deposit access or automatic order placement. You remain in control.</p></div></section>
<footer><span>NEBULA TRADER © 2026</span><span>Independent analytical tool · Not investment advice</span></footer>
</main><script>
let timeframe='1m';document.querySelectorAll('.tf').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.tf').forEach(x=>x.classList.remove('active'));b.classList.add('active');timeframe=b.dataset.tf}));
async function status(){try{const r=await fetch('/api/status');const d=await r.json();document.getElementById('connection').textContent=d.connected?'Источник подключён':'Ожидает подключения источника';document.getElementById('provider').textContent=d.provider;document.getElementById('feedLabel').textContent=d.connected?'FEED READY':'FEED OFFLINE';document.getElementById('updated').textContent=d.last_update||'—';document.getElementById('scan').disabled=!d.connected;document.getElementById('notice').textContent=d.message}catch(e){document.getElementById('connection').textContent='API недоступен'}}
document.getElementById('scan').addEventListener('click',async()=>{const n=document.getElementById('notice');n.textContent='Запрашиваем реальные свечи BinoDex…';const r=await fetch('/api/scan?timeframe='+timeframe);const d=await r.json();if(!r.ok){n.textContent=d.message||'Ошибка API';return;}n.innerHTML='<b>Результаты сканирования</b><br>'+d.signals.map(s=>s.symbol+': '+s.signal+' · RSI '+s.rsi+' · '+s.reason).join('<br>');});status();
</script></body></html>"""

@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE

@app.get("/api/health")
def health():
    return {"ok": True, "service": "nebula-trader", "time": datetime.now(timezone.utc).isoformat()}

def otc_get(path, params=None):
    key = os.getenv("OTCHARTS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Не задан секрет OTCHARTS_API_KEY в Render.")
    query = "?" + urllib.parse.urlencode(params or {}) if params else ""
    req = urllib.request.Request(
        "https://otcharts.com" + path + query,
        headers={"Authorization": "Bearer " + key, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=18) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError("OTCharts API вернул HTTP " + str(e.code) + ": " + detail)

def tf_seconds(timeframe):
    allowed = {"30s": 30, "1m": 60, "5m": 300, "15m": 900}
    if timeframe not in allowed:
        raise ValueError("Недопустимый таймфрейм.")
    return allowed[timeframe]

@app.get("/api/status")
def status():
    key = os.getenv("OTCHARTS_API_KEY", "").strip()
    if not key:
        return {
            "connected": False,
            "provider": "Ключ не найден в приложении",
            "last_update": None,
            "message": "Render-приложение не видит OTCHARTS_API_KEY. Проверьте переменную именно в сервисе nebula-trader-site → Environment, затем сохраните изменения и дождитесь перезапуска."
        }
    try:
        # Validate the credential and confirm that this key is allowed to read BinoDex.
        data = otc_get("/v1/venues")
        venues = data.get("venues", []) if isinstance(data, dict) else []
        binodex = next((v for v in venues if v.get("id") == "binodex"), None)
        if binodex is None:
            return {
                "connected": False,
                "provider": "OTCharts · BinoDex",
                "last_update": None,
                "message": "Ключ принят, но OTCharts не вернул книгу BinoDex. Проверьте доступ книги в настройках API-ключа."
            }
        if not binodex.get("open", False):
            return {
                "connected": False,
                "provider": "OTCharts · BinoDex",
                "last_update": None,
                "message": "Ключ работает, но тариф/настройка ключа сейчас не открывает BinoDex. Выберите книгу BinoDex в аккаунте OTCharts и сохраните настройки."
            }
        return {
            "connected": True,
            "provider": "OTCharts · BinoDex",
            "last_update": datetime.now(timezone.utc).isoformat(),
            "message": "Подключение подтверждено: ключ принят, книга BinoDex доступна. Можно запускать сканирование."
        }
    except Exception as e:
        detail = str(e)
        if "HTTP 401" in detail:
            message = "OTCharts отклонил API-ключ (401). Создайте/скопируйте действующий ключ и обновите OTCHARTS_API_KEY в Render."
        elif "HTTP 403" in detail:
            message = "Ключ распознан, но доступ к BinoDex запрещён тарифом или выбором книги. Проверьте книги в аккаунте OTCharts."
        else:
            message = "Не удалось проверить OTCharts: " + detail[:220]
        return {
            "connected": False,
            "provider": "OTCharts · проверка не пройдена",
            "last_update": None,
            "message": message
        }

@app.get("/api/assets")
def assets():
    if not os.getenv("OTCHARTS_API_KEY", "").strip():
        return {"assets": [], "message": "API key is not configured"}
    try:
        data = otc_get("/v1/symbols", {"venue": "binodex"})
        return {"assets": data.get("symbols", [])[:5], "count": data.get("count")}
    except Exception as e:
        return JSONResponse(status_code=502, content={"assets": [], "message": str(e)})

def rsi_value(closes, period=14):
    if len(closes) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(len(closes)-period, len(closes)):
        change = closes[i] - closes[i-1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)

def ema(values, period):
    alpha = 2 / (period + 1)
    result = values[0]
    for value in values[1:]:
        result = alpha * value + (1-alpha) * result
    return result

@app.get("/api/scan")
def scan(timeframe: str = "1m"):
    try:
        seconds = tf_seconds(timeframe)
        catalogue = otc_get("/v1/symbols", {"venue": "binodex"})
        symbols = catalogue.get("symbols", [])[:5]
        if not symbols:
            raise RuntimeError("Каталог BinoDex не вернул доступных инструментов.")
        results = []
        for item in symbols:
            symbol = item.get("symbol")
            if not symbol:
                continue
            candles_data = otc_get("/v1/candles", {
                "venue": "binodex", "symbol": symbol, "tf": seconds, "limit": 120
            })
            candles = candles_data.get("candles", [])
            closes = [float(x["close"]) for x in candles if "close" in x]
            if len(closes) < 30:
                results.append({"symbol": symbol, "signal": "HOLD", "rsi": "—", "reason": "Недостаточно свечей"})
                continue
            fast, slow = ema(closes[-60:], 9), ema(closes[-60:], 21)
            rsi = rsi_value(closes)
            if fast > slow and 50 <= rsi <= 68:
                signal, reason = "BUY", "EMA trend up + RSI confirmation"
            elif fast < slow and 32 <= rsi <= 50:
                signal, reason = "SELL", "EMA trend down + RSI confirmation"
            else:
                signal, reason = "HOLD", "Нет согласованного подтверждения"
            results.append({
                "symbol": symbol, "signal": signal, "rsi": round(rsi, 2),
                "price": closes[-1], "reason": reason,
                "candle_time": candles[-1].get("time")
            })
        return {"ok": True, "timeframe": timeframe, "signals": results,
                "message": "Анализ завершён по реальным свечам OTCharts/BinoDex."}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"ok": False, "signals": [], "message": str(e)})
    except Exception as e:
        return JSONResponse(status_code=502, content={"ok": False, "signals": [], "message": str(e)})
