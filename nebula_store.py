"""Persistent DEMO-only session and contract history for NEBULA TRADER."""
import os
from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor


def _connect():
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError("DATABASE_URL не настроен в Render.")
    if "sslmode=" not in dsn:
        dsn += ("&" if "?" in dsn else "?") + "sslmode=require"
    return psycopg2.connect(dsn, connect_timeout=8)


@contextmanager
def _connection():
    conn = _connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def create_session(symbol, strategy, timeframe, stake, currency, initial_balance):
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO nebula_private.sessions
                (started_at, symbol, strategy, timeframe, stake, currency, initial_balance, status)
                VALUES (now(), %s, %s, %s, %s, %s, %s, 'running')
                RETURNING id
            """, (symbol, strategy, timeframe, stake, currency, initial_balance))
            return str(cur.fetchone()[0])


def record_open_trade(session_id, trade):
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO nebula_private.trades
                (contract_id, session_id, symbol, direction, contract_type, strategy, score,
                 duration_seconds, stake, currency, status, opened_at, candle_time)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'open', %s, %s)
                ON CONFLICT (contract_id) DO NOTHING
            """, (str(trade["contract_id"]), session_id, trade["symbol"], trade["direction"],
                  trade["contract_type"], trade["strategy"], trade["score"],
                  trade["duration_seconds"], trade["stake"], trade["currency"],
                  trade["opened_at"], trade.get("candle_time")))


def settle_trade(contract_id, status, profit, closed_at, exit_price):
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE nebula_private.trades
                SET status=%s, profit=%s, closed_at=%s, exit_price=%s
                WHERE contract_id=%s AND status IN ('open','unknown')
            """, (status, profit, closed_at, exit_price, str(contract_id)))


def finish_session(session_id, state):
    if not session_id:
        return
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE nebula_private.sessions
                SET finished_at=%s, final_balance=%s, realized_profit=%s,
                    wins=%s, losses=%s, draws=%s, trades_count=%s, status=%s
                WHERE id=%s
            """, (state.get("finished_at"), state.get("current_balance"),
                  state.get("realized_profit", 0), state.get("wins", 0),
                  state.get("losses", 0), state.get("draws", 0),
                  state.get("trades_this_session", 0), state.get("status", "stopped"),
                  session_id))


def history_stats():
    with _connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT COUNT(*) AS trades,
                       COUNT(*) FILTER (WHERE status='won') AS wins,
                       COUNT(*) FILTER (WHERE status='lost') AS losses,
                       COUNT(*) FILTER (WHERE status='draw') AS draws,
                       COALESCE(SUM(profit) FILTER (WHERE status IN ('won','lost','draw')),0) AS profit,
                       (SELECT COUNT(*) FROM nebula_private.sessions) AS sessions
                FROM nebula_private.trades
                WHERE status IN ('won','lost','draw')
            """)
            total = dict(cur.fetchone())
            cur.execute("""
                SELECT duration_seconds,
                       COUNT(*) AS trades,
                       COUNT(*) FILTER (WHERE status='won') AS wins,
                       COUNT(*) FILTER (WHERE status='lost') AS losses,
                       COUNT(*) FILTER (WHERE status='draw') AS draws,
                       COALESCE(SUM(profit),0) AS profit
                FROM nebula_private.trades
                WHERE status IN ('won','lost','draw')
                GROUP BY duration_seconds ORDER BY duration_seconds
            """)
            durations = [dict(row) for row in cur.fetchall()]
    for row in [total] + durations:
        row["profit"] = float(row["profit"] or 0)
        for key in ("trades", "wins", "losses", "draws", "sessions", "duration_seconds"):
            if key in row and row[key] is not None:
                row[key] = int(row[key])
    resolved = total["wins"] + total["losses"]
    total["win_rate"] = round(total["wins"] / resolved * 100, 1) if resolved else 0.0
    for row in durations:
        n = row["wins"] + row["losses"]
        row["win_rate"] = round(row["wins"] / n * 100, 1) if n else 0.0
    return {"ok": True, "totals": total, "by_duration": durations}
