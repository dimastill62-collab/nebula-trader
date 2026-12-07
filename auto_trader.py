"""Demo-only Deriv Rise/Fall auto trader for NEBULA TRADER.

Live-account endpoints are deliberately rejected. The process starts disarmed
and only trades after an explicit authenticated start request.
"""
import json
import math
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import websocket
import nebula_store

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

SYMBOL = "CRASH600"
TIMEFRAME = "1m"
DURATION_SECONDS = 120
SUPPORTED_DURATIONS = (15, 30, 45, 60, 90, 120, 180, 240, 300)
STRATEGY = "trend_momentum"
STAKE = 1.0
MAX_TRADES_PER_SESSION = 5
MAX_SESSION_LOSS = 3.0
MIN_SCORE = 4
SCAN_INTERVAL_SECONDS = 5
MAX_SCAN_SYMBOLS = 15


def _candidate_symbols(main):
    """Return a bounded list of currently available Deriv Synthetic indices."""
    assets, _ = main.get_catalogue()
    available = set()
    for item in assets:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("symbol") or item.get("underlying_symbol") or "").upper()
        if symbol and (
            __import__("re").fullmatch(r"(?:CRASH|BOOM)\d+", symbol)
            or __import__("re").fullmatch(r"R_(?:10|25|50|75|100)", symbol)
            or __import__("re").fullmatch(r"1HZ(?:10|25|50|75|100)V", symbol)
        ):
            available.add(symbol)
    priority = [
        "CRASH600", "CRASH500", "CRASH300", "CRASH900", "CRASH1000",
        "BOOM500", "BOOM300", "BOOM600", "BOOM900", "BOOM1000",
        "R_10", "R_25", "R_50", "R_75", "R_100",
        "1HZ10V", "1HZ25V", "1HZ50V", "1HZ75V", "1HZ100V",
    ]
    ordered = [symbol for symbol in priority if symbol in available]
    ordered.extend(sorted(available.difference(ordered)))
    return ordered[:MAX_SCAN_SYMBOLS]


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _credentials():
    return {
        "token": os.getenv("DERIV_API_TOKEN", "").strip(),
        "app_id": os.getenv("DERIV_APP_ID", "").strip(),
        "account_id": os.getenv("DERIV_ACCOUNT_ID", "").strip(),
        "currency": os.getenv("DERIV_CURRENCY", "USD").strip().upper(),
        "control_key": os.getenv("DERIV_AUTO_TRADER_KEY", "").strip(),
        "enabled": os.getenv("DERIV_AUTO_TRADING_ENABLED", "").strip().lower() == "true",
    }


def _resolve_demo_account_id(cfg):
    """Resolve and verify a DEMO Options account using the Trade-scoped PAT."""
    accounts_url = "https://api.derivws.com/trading/v1/options/accounts"
    req = urllib.request.Request(
        accounts_url,
        headers={
            "Authorization": "Bearer " + cfg["token"],
            "Deriv-App-ID": cfg["app_id"],
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:240]
        raise RuntimeError("Deriv accounts HTTP " + str(exc.code) + ": " + detail)

    data = payload.get("data", [])
    if isinstance(data, dict):
        data = data.get("accounts", [data])
    if not isinstance(data, list):
        raise RuntimeError("Deriv вернул неожиданный формат списка счетов.")

    demo_accounts = [
        item for item in data
        if isinstance(item, dict)
        and str(item.get("account_type", "")).lower() == "demo"
        and str(item.get("status", "active")).lower() == "active"
    ]
    requested = cfg["account_id"]
    if requested:
        match = next((a for a in demo_accounts if str(a.get("account_id", "")) == requested), None)
        if not match:
            raise RuntimeError("DERIV_ACCOUNT_ID не найден среди активных DEMO-счетов. Реальные счета заблокированы.")
        return requested

    usd_accounts = [a for a in demo_accounts if str(a.get("currency", "")).upper() == "USD"]
    candidates = usd_accounts or demo_accounts
    if len(candidates) != 1:
        if not candidates:
            raise RuntimeError("Deriv не вернул активный DEMO Options-счёт.")
        raise RuntimeError("Найдено несколько DEMO-счетов. Укажи нужный ID в DERIV_ACCOUNT_ID в Render.")
    account_id = str(candidates[0].get("account_id", "")).strip()
    if not account_id or not account_id.isalnum():
        raise RuntimeError("Deriv вернул некорректный ID DEMO-счёта.")
    return account_id


def _get_demo_ws_url():
    cfg = _credentials()
    if not cfg["enabled"]:
        raise RuntimeError("Автоторговля не активирована в настройках сервера.")
    missing = [k for k in ("token", "app_id", "control_key") if not cfg[k]]
    if missing:
        raise RuntimeError("Не настроены обязательные секреты Deriv/контроля в Render Environment.")
    account_id = _resolve_demo_account_id(cfg)

    url = "https://api.derivws.com/trading/v1/options/accounts/" + urllib.parse.quote(account_id, safe="") + "/otp"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + cfg["token"],
            "Deriv-App-ID": cfg["app_id"],
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:240]
        raise RuntimeError("Deriv OTP HTTP " + str(exc.code) + ": " + detail)

    ws_url = ((payload.get("data") or {}).get("url") or payload.get("url") or "").strip()
    parsed = urllib.parse.urlparse(ws_url)
    # Hard safety boundary: no URL pointing at the real-account endpoint is accepted.
    if parsed.scheme != "wss" or parsed.hostname != "api.derivws.com" or "/ws/demo" not in parsed.path:
        raise RuntimeError("Deriv не подтвердил DEMO WebSocket. Реальные счета заблокированы.")
    return ws_url


class DemoAutoTrader:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.state = {
            "status": "disabled",
            "armed": False,
            "account_mode": "DEMO ONLY",
            "symbol": "MULTI-SYNTHETIC",
            "strategy": STRATEGY,
            "timeframe": TIMEFRAME,
            "duration_seconds": DURATION_SECONDS,
            "stake": STAKE,
            "currency": "USD",
            "max_trades_per_session": MAX_TRADES_PER_SESSION,
            "max_session_loss": MAX_SESSION_LOSS,
            "initial_balance": None,
            "current_balance": None,
            "balance_currency": "USD",
            "session_id": None,
            "draws": 0,
            "trades_this_session": 0,
            "wins": 0,
            "losses": 0,
            "realized_profit": 0.0,
            "active_contract": None,
            "last_signal": None,
            "last_scan_at": None,
            "last_trade_at": None,
            "last_error": None,
            "started_at": None,
            "finished_at": None,
            "trades": [],
            "message": "Автоторговля выключена. Требуется настройка DEMO-доступа.",
        }

    def _configured(self):
        c = _credentials()
        return bool(c["enabled"] and c["token"] and c["app_id"] and c["control_key"])

    def status(self):
        with self.lock:
            data = dict(self.state)
            data["trades"] = list(self.state["trades"][-20:])
            data["configured"] = self._configured()
            data["enabled_by_admin"] = _credentials()["enabled"]
            data["account_mode"] = "DEMO ONLY"
            return data

    def _check_control_key(self, supplied):
        expected = _credentials()["control_key"]
        if not expected or not supplied or not __import__("hmac").compare_digest(expected, supplied):
            raise PermissionError("Неверный ключ управления. Проверь DERIV_AUTO_TRADER_KEY в Render.")

    def _ws_call(self, ws, payload, expected_type, timeout=20):
        req_id = int(time.time_ns() % 2_000_000_000) + 1
        message = dict(payload)
        message["req_id"] = req_id
        ws.send(json.dumps(message))
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = ws.recv()
            if not raw:
                continue
            response = json.loads(raw)
            if response.get("error"):
                err = response["error"]
                raise RuntimeError("Deriv " + str(err.get("code", "API")) + ": " + str(err.get("message", err))[:240])
            if response.get("req_id") == req_id and response.get("msg_type") == expected_type:
                return response
        raise RuntimeError("Таймаут Deriv при ожидании " + expected_type)

    def _read_demo_balance(self, ws):
        response = self._ws_call(ws, {"balance": 1}, "balance", timeout=12)
        item = response.get("balance") or {}
        amount = float(item.get("balance"))
        currency = str(item.get("currency") or _credentials()["currency"]).upper()
        if not math.isfinite(amount) or amount < 0:
            raise RuntimeError("Deriv вернул некорректный баланс DEMO-счёта.")
        return amount, currency

    def _fetch_demo_balance(self):
        ws = websocket.create_connection(_get_demo_ws_url(), timeout=15)
        try:
            return self._read_demo_balance(ws)
        finally:
            ws.close()

    def _validate_demo_connection(self):
        ws = websocket.create_connection(_get_demo_ws_url(), timeout=15)
        try:
            self._ws_call(ws, {"ping": 1}, "ping", timeout=10)
            return self._read_demo_balance(ws)
        finally:
            ws.close()

    def start(self, supplied_key, stake=STAKE, duration_seconds=DURATION_SECONDS):
        self._check_control_key(supplied_key)
        with self.lock:
            if self.state["armed"] or self.state["status"] in ("starting", "running", "trading", "stopping"):
                return self.status()
        try:
            stake = float(stake)
        except (TypeError, ValueError):
            raise ValueError("Укажи корректную сумму ставки.")
        if not math.isfinite(stake) or stake <= 0 or stake > 1000000:
            raise ValueError("Ставка должна быть положительным числом не больше 1 000 000.")
        try:
            duration_seconds = int(duration_seconds)
        except (TypeError, ValueError):
            raise ValueError("Экспирация должна быть одним из доступных интервалов от 15 секунд до 5 минут.")
        if duration_seconds not in SUPPORTED_DURATIONS:
            raise ValueError("Доступные экспирации: 15, 30, 45, 60, 90, 120, 180, 240 или 300 секунд.")
        import main
        symbols = _candidate_symbols(main)
        if not symbols:
            raise RuntimeError("В каталоге Deriv не найдено поддерживаемых синтетических индексов для Rise/Fall.")
        supported_symbols = []
        for candidate in symbols:
            try:
                supported = {x["seconds"] for x in main.deriv_rise_fall_durations(candidate).get("durations", [])}
                if duration_seconds in supported:
                    supported_symbols.append(candidate)
            except Exception as duration_error:
                print("[NEBULA] duration_check_skip=" + candidate + " " + str(duration_error)[:120], flush=True)
        if not supported_symbols:
            raise ValueError("Выбранная экспирация не поддерживается ни одним из доступных синтетических индексов.")
        initial_balance, balance_currency = self._validate_demo_connection()
        if stake > initial_balance:
            raise ValueError("Ставка больше текущего баланса DEMO-счёта (" + str(round(initial_balance, 2)) + " " + balance_currency + ").")
        session_loss_limit = round(stake * 3, 2)
        session_id = nebula_store.create_session("MULTI-SYNTHETIC", STRATEGY, TIMEFRAME, stake, balance_currency, initial_balance)
        with self.lock:
            self.stop_event.clear()
            self.state.update({
                "status": "running",
                "armed": True,
                "stake": stake,
                "duration_seconds": duration_seconds,
                "session_id": session_id,
                "currency": balance_currency,
                "balance_currency": balance_currency,
                "initial_balance": initial_balance,
                "current_balance": initial_balance,
                "max_session_loss": session_loss_limit,
                "trades_this_session": 0,
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "realized_profit": 0.0,
                "active_contract": None,
                "last_signal": None,
                "last_trade_at": None,
                "last_error": None,
                "started_at": _utc_now(),
                "finished_at": None,
                "trades": [],
                "message": "DEMO-режим включён. Сканирую несколько синтетических индексов и ищу лучший сигнал BUY/SELL.",
            })
            self.thread = threading.Thread(target=self._run, name="nebula-demo-auto-trader", daemon=True)
            self.thread.start()
            return self.status()

    def stop(self, supplied_key):
        self._check_control_key(supplied_key)
        self.stop_event.set()
        with self.lock:
            self.state["armed"] = False
            if self.state.get("active_contract"):
                self.state["status"] = "stopping"
                self.state["message"] = "Остановка запрошена. Текущий DEMO-контракт будет отслежен до экспирации; новые сделки запрещены."
            else:
                self.state["status"] = "stopped"
                self.state["message"] = "Автоторговля остановлена. Новые сделки не открываются."
                self.state["finished_at"] = _utc_now()
            return self.status()

    def _run(self):
        last_candle_times = {}
        last_batch_scan = 0.0
        consecutive_errors = 0
        try:
            while not self.stop_event.is_set():
                try:
                    if time.time() - last_batch_scan < 50:
                        time.sleep(SCAN_INTERVAL_SECONDS)
                        continue
                    last_batch_scan = time.time()
                    import main
                    from strategy_lab import signal_for
                    symbols = _candidate_symbols(main)
                    if not symbols:
                        raise RuntimeError("Deriv не вернул подходящие синтетические индексы.")
                    with self.lock:
                        chosen_duration = int(self.state["duration_seconds"])
                        if self.state["active_contract"]:
                            self.state["message"] = "Открытый DEMO-контракт отслеживается; новые входы запрещены."
                            continue
                        self.state["message"] = "Сканирую " + str(len(symbols)) + " синтетических индексов; выбираю лучший BUY/SELL…"
                    candidates = []
                    checked = 0
                    errors = []
                    for symbol in symbols:
                        if self.stop_event.is_set():
                            break
                        try:
                            data = main.deriv_candles(symbol, 60, count=300)
                            candles = sorted((c for c in data.get("candles", []) if c.get("closed")), key=lambda c: int(c["time"]))
                            if len(candles) < 70:
                                continue
                            candle_time = int(candles[-1]["time"])
                            if candle_time == last_candle_times.get(symbol):
                                continue
                            last_candle_times[symbol] = candle_time
                            signal = signal_for(candles, STRATEGY) or {"signal": "HOLD", "score": 0}
                            direction = str(signal.get("signal", "HOLD")).upper()
                            score = int(signal.get("score", 0))
                            checked += 1
                            print(f"[NEBULA] {symbol} candle={candle_time} signal={direction} score={score}/{MIN_SCORE}", flush=True)
                            if direction in ("BUY", "SELL") and score >= MIN_SCORE:
                                durations = main.deriv_rise_fall_durations(symbol).get("durations", [])
                                if chosen_duration not in {x["seconds"] for x in durations}:
                                    continue
                                candidates.append((score, float(signal.get("adx") or 0), symbol, candle_time, direction, signal))
                        except Exception as symbol_error:
                            errors.append(symbol + ": " + str(symbol_error)[:100])
                            print("[NEBULA] asset_scan_skip=" + symbol + " " + str(symbol_error)[:180], flush=True)
                    with self.lock:
                        self.state["last_scan_at"] = _utc_now()
                        best_candidate = max(candidates, key=lambda x: (x[0], x[1])) if candidates else None
                        self.state["last_signal"] = {
                            "symbol": best_candidate[2] if best_candidate else "MULTI-SYNTHETIC",
                            "signal": best_candidate[4] if best_candidate else "HOLD",
                            "score": best_candidate[0] if best_candidate else 0,
                            "checked": checked,
                            "candidates": len(candidates),
                        }
                    if best_candidate:
                        score, adx, symbol, candle_time, direction, signal = best_candidate
                        with self.lock:
                            self.state["message"] = f"Лучший сигнал: {symbol} {direction} {score}/5 · открываю одну DEMO-сделку…"
                        self._execute_demo_trade(signal, candle_time, symbol, direction)
                        consecutive_errors = 0
                    else:
                        detail = (" Ошибок отдельных активов: " + str(len(errors)) + ".") if errors else ""
                        with self.lock:
                            self.state["message"] = f"Проверено новых свечей: {checked}/{len(symbols)} · подходящих BUY/SELL нет. Жду следующий цикл.{detail}"
                        consecutive_errors = 0
                except Exception as exc:
                    consecutive_errors += 1
                    print(f"[NEBULA] scan_error={str(exc)[:240]}", flush=True)
                    with self.lock:
                        self.state["last_error"] = str(exc)[:300]
                        self.state["message"] = "Ошибка проверки: " + str(exc)[:220]
                    if consecutive_errors >= 3:
                        raise RuntimeError("Три последовательные ошибки. Автоторговля остановлена: " + str(exc)[:180])
                    time.sleep(min(15, 3 * consecutive_errors))
        except Exception as exc:
            with self.lock:
                self.state["last_error"] = str(exc)[:300]
                self.state["status"] = "error"
                self.state["armed"] = False
                self.state["message"] = str(exc)[:260]
                self.state["finished_at"] = _utc_now()
        finally:
            with self.lock:
                if self.state["status"] == "stopping" or self.stop_event.is_set():
                    self.state["status"] = "stopped"
                    self.state["armed"] = False
                    self.state["finished_at"] = _utc_now()
                    if not self.state["active_contract"]:
                        self.state["message"] = "Автоторговля остановлена."
                elif self.state["status"] == "running":
                    self.state["status"] = "stopped"
                    self.state["armed"] = False
                    self.state["finished_at"] = _utc_now()
                session_id = self.state.get("session_id")
                snapshot = dict(self.state)
            try:
                nebula_store.finish_session(session_id, snapshot)
            except Exception as db_error:
                print("[NEBULA] history_session_finish_error=" + str(db_error)[:180], flush=True)

    def _execute_demo_trade(self, signal, candle_time, symbol=SYMBOL, direction="BUY"): 
        direction = str(direction or signal.get("signal", "BUY")).upper()
        if direction not in ("BUY", "SELL"):
            raise ValueError("Недопустимое направление сделки.")
        contract_type = "CALL" if direction == "BUY" else "PUT"
        with self.lock:
            if not self.state["armed"] or self.stop_event.is_set():
                return
            if self.state["active_contract"]:
                return
            if self.state["trades_this_session"] >= MAX_TRADES_PER_SESSION:
                self.state["status"] = "stopped"
                self.state["armed"] = False
                self.state["message"] = "Лимит сделок за сессию достигнут."
                self.stop_event.set()
                return
            if self.state["realized_profit"] <= -float(self.state.get("max_session_loss", MAX_SESSION_LOSS)):
                self.state["status"] = "stopped"
                self.state["armed"] = False
                self.state["message"] = "Достигнут лимит убытка за сессию."
                self.stop_event.set()
                return
            if self.state["last_trade_at"]:
                last = datetime.fromisoformat(self.state["last_trade_at"])
                if (datetime.now(timezone.utc) - last).total_seconds() < int(self.state['duration_seconds']):
                    return
            self.state["status"] = "trading"
            self.state["message"] = "Получаю цену контракта и открываю DEMO-сделку…"

        cfg = _credentials()
        with self.lock:
            stake = float(self.state["stake"])
            duration_seconds = int(self.state["duration_seconds"])
            session_id = self.state.get("session_id")
            cfg["currency"] = self.state["currency"]
        ws_url = _get_demo_ws_url()
        ws = websocket.create_connection(ws_url, timeout=20)
        contract = None
        try:
            proposal_response = self._ws_call(ws, {
                "proposal": 1,
                "amount": stake,
                "basis": "stake",
                "contract_type": contract_type,
                "currency": cfg["currency"],
                "duration": duration_seconds,
                "duration_unit": "s",
                "underlying_symbol": symbol,
            }, "proposal", timeout=20)
            proposal = proposal_response.get("proposal") or {}
            proposal_id = proposal.get("id")
            ask_price = float(proposal.get("ask_price", stake))
            if not proposal_id or ask_price <= 0 or ask_price > stake + 0.000001:
                raise RuntimeError("Deriv вернул некорректное предложение или цену выше лимита ставки.")
            buy_response = self._ws_call(ws, {
                "buy": str(proposal_id),
                "price": ask_price,
            }, "buy", timeout=20)
            contract = buy_response.get("buy") or {}
            contract_id = contract.get("contract_id")
            if not contract_id:
                raise RuntimeError("Deriv не вернул contract_id после покупки.")
            trade = {
                "contract_id": contract_id,
                "symbol": symbol,
                "direction": direction,
                "contract_type": contract_type,
                "strategy": STRATEGY,
                "score": int(signal.get("score", 0)),
                "duration_seconds": duration_seconds,
                "stake": float(contract.get("buy_price", ask_price)),
                "currency": cfg["currency"],
                "status": "open",
                "opened_at": _utc_now(),
                "candle_time": candle_time,
                "profit": None,
            }
            with self.lock:
                self.state["active_contract"] = trade
                self.state["trades"].append(trade)
                self.state["trades_this_session"] += 1
                self.state["last_trade_at"] = trade["opened_at"]
                self.state["symbol"] = symbol
                self.state["message"] = "DEMO-контракт открыт на " + symbol + ". Отслеживаю результат до экспирации."
            try:
                nebula_store.record_open_trade(session_id, trade)
            except Exception as db_error:
                print("[NEBULA] history_open_write_error=" + str(db_error)[:180], flush=True)

            deadline = time.time() + duration_seconds + 90
            final_contract = None
            while time.time() < deadline:
                response = self._ws_call(ws, {
                    "proposal_open_contract": 1,
                    "contract_id": contract_id,
                }, "proposal_open_contract", timeout=20)
                current = response.get("proposal_open_contract") or {}
                final_contract = current
                if current.get("is_sold") or current.get("is_expired"):
                    break
                time.sleep(4)
            if not final_contract or not (final_contract.get("is_sold") or final_contract.get("is_expired")):
                raise RuntimeError("Не удалось подтвердить закрытие контракта. Новые сделки остановлены до проверки портфеля.")

            profit = float(final_contract.get("profit", 0.0))
            won = profit > 0
            try:
                actual_balance, actual_currency = self._fetch_demo_balance()
            except Exception as balance_error:
                actual_balance, actual_currency = None, cfg["currency"]
                print("[NEBULA] balance_refresh_error=" + str(balance_error)[:180], flush=True)
            with self.lock:
                trade.update({
                    "status": "won" if won else ("lost" if profit < 0 else "draw"),
                    "profit": round(profit, 2),
                    "closed_at": _utc_now(),
                    "exit_price": final_contract.get("exit_tick"),
                })
                self.state["realized_profit"] = round(self.state["realized_profit"] + profit, 2)
                self.state["current_balance"] = round(actual_balance, 2) if actual_balance is not None else round(float(self.state.get("initial_balance") or 0) + self.state["realized_profit"], 2)
                if actual_balance is not None:
                    self.state["balance_currency"] = actual_currency
                if won:
                    self.state["wins"] += 1
                elif profit < 0:
                    self.state["losses"] += 1
                else:
                    self.state["draws"] = self.state.get("draws", 0) + 1
                self.state["active_contract"] = None
                self.state["status"] = "running"
                self.state["message"] = "Контракт закрыт: " + trade["status"].upper() + " · результат " + str(round(profit, 2)) + " " + cfg["currency"] + " · баланс DEMO " + str(self.state["current_balance"]) + " " + self.state["balance_currency"]
            try:
                nebula_store.settle_trade(contract_id, trade["status"], round(profit, 2), trade["closed_at"], trade.get("exit_price"))
            except Exception as db_error:
                print("[NEBULA] history_settle_write_error=" + str(db_error)[:180], flush=True)
            with self.lock:
                if self.state["realized_profit"] <= -float(self.state.get("max_session_loss", MAX_SESSION_LOSS)):
                    self.state["armed"] = False
                    self.state["status"] = "stopped"
                    self.state["message"] += ". Достигнут лимит убытка; автоторговля остановлена."
                    self.stop_event.set()
                elif self.state["trades_this_session"] >= MAX_TRADES_PER_SESSION:
                    self.state["armed"] = False
                    self.state["status"] = "stopped"
                    self.state["message"] += ". Достигнут лимит сделок за сессию."
                    self.stop_event.set()
        except Exception:
            # If buy succeeded but final status is unknown, fail closed and do not open more.
            with self.lock:
                if contract and contract.get("contract_id"):
                    if self.state.get("active_contract"):
                        self.state["active_contract"]["status"] = "unknown"
                    self.state["status"] = "error"
                    self.state["armed"] = False
                    self.state["message"] = "Состояние контракта не подтверждено. Новые сделки заблокированы."
                    self.state["last_error"] = "Не удалось безопасно подтвердить состояние контракта."
                    self.stop_event.set()
                else:
                    self.state["status"] = "running"
            raise
        finally:
            ws.close()


manager = DemoAutoTrader()
