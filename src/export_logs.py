# -*- coding: utf-8 -*-
"""M3：把运行日志导出为 Excel。

用法（在 helppilot 目录下）：
    .venv/Scripts/python.exe -m src.export_logs
    → data/helppilot_logs.xlsx

Sheets：概览 / 对话记录 / 事件日志 / 检索记录 / 工具调用 / 审核记录 / 审批记录 / 异常信息
"""
from __future__ import annotations

import json
from datetime import datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import db
from .config import DATA_DIR

KIND_CN = {
    "intent": "意图识别",
    "llm_usage": "LLM 用量",
    "tool": "工具调用",
    "retrieval": "知识检索",
    "precheck": "退款资格校验",
    "approval_created": "创建审批单",
    "approval_decision": "审批决定",
    "review": "答复审核",
    "error": "异常",
}

HDR_FILL = PatternFill("solid", fgColor="1E3A5F")
HDR_FONT = Font(bold=True, color="FFFFFF")
BODY_FONT = Font(size=10)
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")


def _j(x):
    try:
        return json.loads(x) if isinstance(x, (str, bytes)) else x
    except Exception:
        return None


def _txt(x):
    if x is None:
        return ""
    if isinstance(x, (dict, list)):
        return json.dumps(x, ensure_ascii=False)
    return str(x)


def _write_sheet(wb, title, headers, rows, widths=None, wrap_cols=()):
    ws = wb.create_sheet(title)
    ws.append(list(headers))
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append([_txt(v) if isinstance(v, (dict, list)) else ("" if v is None else v) for v in r])

    for ri in range(2, ws.max_row + 1):
        for ci in range(1, len(headers) + 1):
            cell = ws.cell(row=ri, column=ci)
            cell.font = BODY_FONT
            if ci in wrap_cols:
                cell.alignment = WRAP
            else:
                cell.alignment = TOP

    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _read_all(conv_prefix: str | None = None):
    """conv_prefix（如 conv-<sid>-）不为空时，只读取该访客 session 的数据（按会话隔离）。"""
    like = (conv_prefix + "%") if conv_prefix else None
    params = (like,) if like else ()
    con = db.connect()
    events = [dict(r) for r in con.execute(
        "SELECT * FROM event_log" + (" WHERE conversation_id LIKE ?" if like else "") + " ORDER BY id", params)]
    messages = [dict(r) for r in con.execute(
        "SELECT m.*, c.name AS customer_name FROM messages m "
        "LEFT JOIN conversations cv ON cv.id = m.conversation_id "
        "LEFT JOIN customers c ON c.id = cv.customer_id"
        + (" WHERE m.conversation_id LIKE ?" if like else "") + " ORDER BY m.id", params)]
    approvals = [dict(r) for r in con.execute(
        """SELECT a.*, o.product, c.name AS customer_name
           FROM approvals a
           LEFT JOIN orders o ON o.order_no = a.order_no
           LEFT JOIN conversations cv ON cv.id = a.conversation_id
           LEFT JOIN customers c ON c.id = cv.customer_id"""
        + (" WHERE a.conversation_id LIKE ?" if like else "") + " ORDER BY a.created_at", params)]
    conversations = [dict(r) for r in con.execute(
        "SELECT * FROM conversations" + (" WHERE id LIKE ?" if like else "") + " ORDER BY id", params)]
    con.close()
    return events, messages, approvals, conversations


def build_workbook(conv_prefix: str | None = None) -> Workbook:
    events, messages, approvals, conversations = _read_all(conv_prefix)

    # ---------- 解析事件 ----------
    retrieval_rows, tool_rows, review_rows, error_rows = [], [], [], []
    tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    kind_count: dict[str, int] = {}

    for e in events:
        k = e["kind"]
        kind_count[k] = kind_count.get(k, 0) + 1
        d = _j(e["content"])
        if k == "retrieval":
            if isinstance(d, dict) and isinstance(d.get("hits"), list):
                for i, h in enumerate(d["hits"], 1):
                    retrieval_rows.append([
                        e["created_at"], e["conversation_id"], d.get("query", ""), i,
                        h.get("id", ""), h.get("source", ""), h.get("score", ""), h.get("text", ""),
                    ])
        elif k == "tool":
            if isinstance(d, dict):
                tool_rows.append([e["created_at"], e["conversation_id"], d.get("tool", ""),
                                  _txt(d.get("args", "")), d.get("result", "")])
            else:
                tool_rows.append([e["created_at"], e["conversation_id"], "", "", e["content"]])
        elif k == "review":
            if isinstance(d, dict):
                review_rows.append([
                    e["created_at"], e["conversation_id"],
                    "通过" if d.get("pass") else "未通过",
                    "；".join(str(x) for x in (d.get("rule_issues") or [])),
                    "；".join(str(x) for x in (d.get("llm_issues") or [])),
                    d.get("final_reply", ""),
                ])
        elif k == "error":
            error_rows.append([e["created_at"], e["conversation_id"], e["content"]])
        elif k == "llm_usage" and isinstance(d, dict):
            for key in tokens:
                v = d.get(key)
                if isinstance(v, (int, float)):
                    tokens[key] += v

    n_rev_pass = sum(1 for r in review_rows if r[2] == "通过")
    n_pending = sum(1 for a in approvals if a.get("status") == "pending")
    n_approved = sum(1 for a in approvals if a.get("status") == "approved")
    n_rejected = sum(1 for a in approvals if a.get("status") == "rejected")

    wb = Workbook()
    wb.remove(wb.active)

    # ---------- 概览 ----------
    overview = [
        ["导出时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["会话数", len(conversations)],
        ["对话消息数", len(messages)],
        ["事件总数", len(events)],
        ["检索次数", kind_count.get("retrieval", 0)],
        ["工具调用次数", kind_count.get("tool", 0)],
        ["答复审核次数", len(review_rows)],
        ["答复审核通过", n_rev_pass],
        ["答复审核未通过", len(review_rows) - n_rev_pass],
        ["审批单：pending", n_pending],
        ["审批单：approved", n_approved],
        ["审批单：rejected", n_rejected],
        ["异常条数", kind_count.get("error", 0)],
        ["Token · prompt", tokens["prompt_tokens"]],
        ["Token · completion", tokens["completion_tokens"]],
        ["Token · total", tokens["total_tokens"]],
    ]
    ws = _write_sheet(wb, "概览", ["指标", "值"], overview, widths=[24, 85])
    ws.cell(row=1, column=1).fill = HDR_FILL
    # 事件类型分布
    r0 = ws.max_row + 3
    ws.cell(row=r0, column=1, value="事件类型").font = Font(bold=True)
    ws.cell(row=r0, column=2, value="次数").font = Font(bold=True)
    for i, (k, n) in enumerate(sorted(kind_count.items(), key=lambda kv: -kv[1]), r0 + 1):
        ws.cell(row=i, column=1, value=f"{k} · {KIND_CN.get(k, '')}")
        ws.cell(row=i, column=2, value=n)
    ws.cell(row=r0 + len(kind_count) + 2, column=1,
            value="说明：由 HelpPilot 自动导出；时间为本地时间；数据均为演示数据。")

    # ---------- 对话记录 ----------
    _write_sheet(wb, "对话记录", ["时间", "会话", "客户", "角色", "内容"],
                 [[m["created_at"], m["conversation_id"], m.get("customer_name") or "",
                   "客户" if m["role"] == "user" else "客服", m["content"]] for m in messages],
                 widths=[20, 12, 10, 8, 100], wrap_cols=(5,))

    # ---------- 事件日志 ----------
    _write_sheet(wb, "事件日志", ["时间", "会话", "类型", "类型名", "内容"],
                 [[e["created_at"], e["conversation_id"], e["kind"], KIND_CN.get(e["kind"], ""), e["content"]]
                  for e in events],
                 widths=[20, 14, 18, 14, 100], wrap_cols=(5,))

    # ---------- 检索记录 ----------
    _write_sheet(wb, "检索记录", ["时间", "会话", "检索词", "排名", "chunk_id", "来源", "相似度", "原文"],
                 retrieval_rows, widths=[20, 12, 36, 6, 30, 28, 8, 110], wrap_cols=(8,))

    # ---------- 工具调用 ----------
    _write_sheet(wb, "工具调用", ["时间", "会话", "工具", "参数", "结果"],
                 tool_rows, widths=[20, 12, 16, 30, 100], wrap_cols=(4, 5))

    # ---------- 审核记录 ----------
    _write_sheet(wb, "审核记录", ["时间", "会话", "是否通过", "规则问题", "LLM 问题", "最终回复"],
                 review_rows, widths=[20, 12, 10, 30, 40, 100], wrap_cols=(4, 5, 6))

    # ---------- 审批记录 ----------
    appr_rows = [[a["id"], a["conversation_id"], a.get("customer_name") or "", a.get("product") or "",
                  a["order_no"], a["amount"], a["reason"], a.get("ai_review", ""), a["status"],
                  a.get("reviewer") or "", a.get("staff_note") or "", a.get("created_at") or "",
                  a.get("decided_at") or ""] for a in approvals]
    _write_sheet(wb, "审批记录",
                 ["审批单号", "会话", "客户", "商品", "订单号", "金额", "退款原因", "AI 预审", "状态",
                  "审批人", "审批意见", "创建时间", "决定时间"],
                 appr_rows, widths=[20, 12, 8, 20, 10, 10, 40, 50, 10, 10, 25, 20, 20],
                 wrap_cols=(7, 8, 11))

    # ---------- 异常信息 ----------
    _write_sheet(wb, "异常信息", ["时间", "会话", "内容"], error_rows, widths=[20, 14, 100], wrap_cols=(3,))

    return wb


def export_logs(out: str | Path | None = None, conv_prefix: str | None = None) -> Path:
    out = Path(out) if out else DATA_DIR / "helppilot_logs.xlsx"
    wb = build_workbook(conv_prefix)
    wb.save(out)
    return out


def export_bytes(conv_prefix: str | None = None) -> bytes:
    bio = BytesIO()
    build_workbook(conv_prefix).save(bio)
    return bio.getvalue()


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--conv-prefix", default=None)
    args = ap.parse_args()
    p = export_logs(args.out, args.conv_prefix)
    print("exported:", p)
