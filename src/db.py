# -*- coding: utf-8 -*-
"""数据层：客户 / 订单 / 物流 / 会话 / 消息 / 审批 / 事件日志。

- 设置环境变量 SUPABASE_DB_URL（Supabase Postgres 连接串）→ 用 Postgres
- 没设置 → 本地 SQLite（data/helppilot.db）
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime

from .config import DB_PATH


def database_url() -> str:
    """云端 Postgres（Supabase）的连接串；设置了就走 Postgres，否则本地 SQLite。"""
    return (os.getenv("SUPABASE_DB_URL") or os.getenv("DATABASE_URL") or "").strip()


class _PgConn:
    """把 psycopg 连接包装成 sqlite3 的调用方式（? 占位符 → %s）。

    长连接：autocommit + 每个线程复用一个连接
    （否则每次 db 调用都新建 Supabase 连接，一次要 1~2 秒）。
    """

    def __init__(self):
        self._conn = self._new_conn()

    @staticmethod
    def _new_conn():
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(
            database_url(),
            row_factory=dict_row,
            connect_timeout=20,
            prepare_threshold=None,   # 兼容 Supabase pooler（不做 prepared statements）
            autocommit=True,
        )

    @staticmethod
    def _q(sql: str) -> str:
        return sql.replace("?", "%s")

    def execute(self, sql, params=()):
        try:
            return self._conn.execute(self._q(sql), params)
        except Exception:
            if self._conn.closed:      # 连接被 pooler 断开 → 重连一次
                self._conn = self._new_conn()
                return self._conn.execute(self._q(sql), params)
            raise

    def executemany(self, sql, seq):
        cur = self._conn.cursor()
        cur.executemany(self._q(sql), seq)
        return cur

    def executescript(self, script):
        # psycopg 一次只能执行一条语句 → 按 ; 拆开
        for stmt in script.split(";"):
            if stmt.strip():
                self._conn.execute(stmt)

    def commit(self):
        pass   # autocommit=True：每条语句已自动提交

    def close(self):
        pass   # 长连接不真的关；线程退出后连接对象被回收

    @property
    def closed(self) -> bool:
        return self._conn.closed


_PG_LOCAL = threading.local()


def _thread_pg() -> _PgConn:
    con = getattr(_PG_LOCAL, "conn", None)
    if con is None or con.closed:
        con = _PgConn()
        _PG_LOCAL.conn = con
    return con

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    order_no TEXT PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    product TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL,
    paid_at TEXT,
    delivered_at TEXT
);
CREATE TABLE IF NOT EXISTS logistics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL,
    status TEXT,
    info TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    customer_id INTEGER,
    status TEXT DEFAULT 'open',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    conversation_id TEXT,
    order_no TEXT,
    amount REAL,
    reason TEXT,
    ai_review TEXT,
    status TEXT DEFAULT 'pending',
    reviewer TEXT,
    staff_note TEXT,
    created_at TEXT,
    decided_at TEXT
);
CREATE TABLE IF NOT EXISTS event_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT,
    kind TEXT,
    content TEXT,
    created_at TEXT
);
"""


def connect():
    if database_url():
        return _thread_pg()
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    con = connect()
    if database_url():
        # Postgres：SQLite 的 AUTOINCREMENT → SERIAL
        con.executescript(SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY"))
    else:
        con.executescript(SCHEMA)
    con.commit()
    con.close()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------- 事件日志 ----------
def add_event(conversation_id: str | None, kind: str, content: str) -> None:
    con = connect()
    con.execute(
        "INSERT INTO event_log (conversation_id, kind, content, created_at) VALUES (?,?,?,?)",
        (conversation_id, kind, str(content)[:12000], now()),
    )
    con.commit()
    con.close()


def get_events(conversation_id: str | None = None, limit: int = 200):
    con = connect()
    if conversation_id:
        rows = con.execute(
            "SELECT * FROM event_log WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    else:
        rows = con.execute("SELECT * FROM event_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------- 客户 / 订单 / 物流 ----------
def list_customers():
    con = connect()
    rows = con.execute("SELECT * FROM customers ORDER BY id").fetchall()
    con.close()
    return [dict(r) for r in rows]


def get_customer(cid: int):
    con = connect()
    r = con.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    con.close()
    return dict(r) if r else None


def get_order(order_no: str):
    con = connect()
    r = con.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
    con.close()
    return dict(r) if r else None


def list_orders(customer_id: int):
    con = connect()
    rows = con.execute(
        "SELECT * FROM orders WHERE customer_id=? ORDER BY order_no", (customer_id,)
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def get_logistics(order_no: str):
    con = connect()
    rows = con.execute(
        "SELECT * FROM logistics WHERE order_no=? ORDER BY id", (order_no,)
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------- 会话 / 消息 ----------
def get_conversation(conv_id: str):
    con = connect()
    r = con.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    con.close()
    return dict(r) if r else None


def get_or_create_conversation(conv_id: str, customer_id: int):
    con = connect()
    r = con.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    if not r:
        con.execute(
            "INSERT INTO conversations (id, customer_id, status, created_at) VALUES (?,?,?,?)",
            (conv_id, customer_id, "open", now()),
        )
        con.commit()
        r = con.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    con.close()
    return dict(r)


def set_conversation_status(conv_id: str, status: str) -> None:
    con = connect()
    con.execute("UPDATE conversations SET status=? WHERE id=?", (status, conv_id))
    con.commit()
    con.close()


def add_message(conv_id: str, role: str, content: str) -> None:
    con = connect()
    con.execute(
        "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?,?,?,?)",
        (conv_id, role, content, now()),
    )
    con.commit()
    con.close()


def get_messages(conv_id: str):
    con = connect()
    rows = con.execute(
        "SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (conv_id,)
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------- 审批 ----------
def create_approval(aid: str, conv_id: str, order_no: str, amount: float,
                    reason: str, ai_review: str) -> None:
    con = connect()
    con.execute(
        """INSERT INTO approvals
           (id, conversation_id, order_no, amount, reason, ai_review, status, created_at)
           VALUES (?,?,?,?,?,?, 'pending', ?)""",
        (aid, conv_id, order_no, amount, reason, ai_review, now()),
    )
    con.commit()
    con.close()


def get_approval(aid: str):
    con = connect()
    r = con.execute("SELECT * FROM approvals WHERE id=?", (aid,)).fetchone()
    con.close()
    return dict(r) if r else None


def list_pending_approvals(conv_prefix: str | None = None):
    con = connect()
    sql = """SELECT a.*, o.product, c.name AS customer_name
           FROM approvals a
           LEFT JOIN orders o ON o.order_no = a.order_no
           LEFT JOIN conversations cv ON cv.id = a.conversation_id
           LEFT JOIN customers c ON c.id = cv.customer_id
           WHERE a.status = 'pending'"""
    params: list = []
    if conv_prefix:
        sql += " AND a.conversation_id LIKE ?"
        params.append(conv_prefix + "%")
    sql += " ORDER BY a.created_at"
    rows = con.execute(sql, params).fetchall()
    con.close()
    return [dict(r) for r in rows]


def list_approvals(limit: int = 20, conv_prefix: str | None = None):
    con = connect()
    sql = """SELECT a.*, o.product, c.name AS customer_name
           FROM approvals a
           LEFT JOIN orders o ON o.order_no = a.order_no
           LEFT JOIN conversations cv ON cv.id = a.conversation_id
           LEFT JOIN customers c ON c.id = cv.customer_id"""
    params: list = []
    if conv_prefix:
        sql += " WHERE a.conversation_id LIKE ?"
        params.append(conv_prefix + "%")
    sql += " ORDER BY a.created_at DESC LIMIT ?"
    params.append(limit)
    rows = con.execute(sql, params).fetchall()
    con.close()
    return [dict(r) for r in rows]


def decide_approval(aid: str, status: str, reviewer: str, note: str) -> None:
    con = connect()
    con.execute(
        "UPDATE approvals SET status=?, reviewer=?, staff_note=?, decided_at=? WHERE id=?",
        (status, reviewer, note, now(), aid),
    )
    con.commit()
    con.close()
