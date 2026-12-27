# -*- coding: utf-8 -*-
"""建库 + 种子数据（演示用）。运行：python -m src.seed"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import db


def _d(days_ago: int) -> str:
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def seed(force: bool = False) -> None:
    db.init_db()
    con = db.connect()
    n = con.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    if n and not force:
        con.close()
        print("already seeded")
        return

    if force:
        for t in ["customers", "orders", "logistics", "conversations", "messages", "approvals", "event_log"]:
            con.execute(f"DELETE FROM {t}")

    con.executemany(
        "INSERT OR REPLACE INTO customers (id, name, phone) VALUES (?,?,?)",
        [(1, "张三", "138****0001"), (2, "李四", "139****0002")],
    )

    # order_no, customer_id, product, amount, status, paid_days_ago, delivered_days_ago
    orders = [
        ("A1001", 1, "无线蓝牙耳机 Pro", 199.00, "已签收", 5, 3),
        ("A1002", 1, "智能手表 S2", 599.00, "已签收", 20, 15),
        ("A1003", 1, "便携蓝牙音箱", 259.00, "待发货", 1, None),
        ("A1004", 2, "机械键盘 K8", 399.00, "已发货", 2, None),
        ("A1005", 2, "无线鼠标 M3", 89.00, "已签收", 7, 5),
        ("A1006", 1, "手机充电器 65W", 79.00, "已签收", 2, 1),
    ]
    for order_no, cid, product, amount, status, paid_ago, delivered_ago in orders:
        con.execute(
            """INSERT OR REPLACE INTO orders
               (order_no, customer_id, product, amount, status, paid_at, delivered_at)
               VALUES (?,?,?,?,?,?,?)""",
            (order_no, cid, product, amount, status, _d(paid_ago),
             _d(delivered_ago) if delivered_ago is not None else None),
        )

    logistics = [
        ("A1001", "已签收", "您的包裹已签收，签收人：本人", _d(3)),
        ("A1002", "已签收", "您的包裹已签收，签收人：本人", _d(15)),
        ("A1003", "待发货", "商家正在备货，预计 48 小时内发出", _d(1)),
        ("A1004", "运输中", "包裹已到达西安转运中心，预计明天送达", _d(0)),
        ("A1005", "已签收", "您的包裹已签收，签收人：本人", _d(5)),
        ("A1006", "已签收", "您的包裹已签收，签收人：本人", _d(1)),
    ]
    con.executemany(
        "INSERT INTO logistics (order_no, status, info, updated_at) VALUES (?,?,?,?)", logistics
    )
    con.commit()
    con.close()
    print("seeded: 2 customers, 6 orders")


if __name__ == "__main__":
    import sys

    seed(force="--force" in sys.argv)
