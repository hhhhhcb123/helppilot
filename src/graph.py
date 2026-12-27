# -*- coding: utf-8 -*-
"""HelpPilot 的 LangGraph 流程：意图识别 → 查询/回答 → 退款预审 → ⏸ 人工审批 → resume → 回传。"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import db
from .llm import chat, json_chat
from .rag import search_policy


class AgentState(TypedDict, total=False):
    conversation_id: str
    customer_id: int
    user_input: str
    intent: str
    order_no: str | None
    reply: str
    approval_id: str | None
    approval_status: str | None
    needs_approval: bool
    staff_note: str | None
    evidence: str
    review_pass: bool | None
    review_issues: list[str]
    pending_intent: str | None   # 多轮上下文：上轮在退款流程、还差订单号
    last_order_no: str | None    # 多轮上下文：上一轮提到的订单号


# ---------------- 工具 ----------------
def _orders_brief(customer_id: int) -> str:
    rows = db.list_orders(customer_id)
    lines = []
    for r in rows:
        dl = f"，签收于 {r['delivered_at']}" if r.get("delivered_at") else ""
        lines.append(f"{r['order_no']}｜{r['product']}｜¥{r['amount']:.2f}｜{r['status']}{dl}")
    return "\n".join(lines)


def check_refund(order: dict, today: date | None = None) -> tuple[bool, str]:
    """规则层：根据订单状态 / 签收时间判断是否符合退款条件。"""
    today = today or date.today()
    st = order["status"]
    if st == "待发货":
        return True, "订单待发货，可申请取消订单并全额退款"
    if st == "已发货":
        return False, "订单已发货在途，请签收后申请退货退款，或拒收后按退款流程处理"
    if st == "已签收":
        if not order.get("delivered_at"):
            return False, "缺少签收日期，需人工核实"
        days = (today - date.fromisoformat(order["delivered_at"])).days
        if days <= 7:
            return True, f"签收 {days} 天，在 7 天无理由期内"
        return False, f"已签收 {days} 天，超过 7 天无理由退货期限"
    return False, f"当前订单状态为「{st}」，不符合自助退款条件"


# ---------------- 节点 ----------------
INTENTS = ["order_status", "logistics", "policy_qa", "refund", "other"]


def intent_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    text = state["user_input"]
    brief = _orders_brief(state["customer_id"])
    pending = state.get("pending_intent")
    last_order = state.get("last_order_no")

    # 多轮上下文：把“上轮在退款流程”“上轮提到的订单号”告诉模型
    context_lines = []
    if pending == "refund":
        context_lines.append(
            "上一轮状态：用户正在申请退款，但还没给订单号（pending_intent=refund）。"
            "如果这条消息只是在提供订单号，请把 intent 判为 refund。"
        )
    if last_order:
        context_lines.append(f"上一轮提到的订单号：{last_order}（如果用户说「这个订单/这单」，就用它）。")
    context = "\n".join(context_lines)

    msgs = [
        {
            "role": "system",
            "content": (
                "你是电商售后客服系统的意图识别器。根据用户的话判断意图。\n"
                "意图只能取：order_status（查订单状态）、logistics（查物流）、"
                "policy_qa（咨询政策）、refund（申请退款）、other（其他）。\n"
                "如果用户提到订单号，提取到 order_no；没提到就填 null。\n"
                '只输出 JSON，例如：{"intent": "refund", "order_no": "A1001"}'
            ),
        },
        {
            "role": "user",
            "content": (
                f"用户消息：{text}\n\n该用户的订单：\n{brief}\n\n"
                + (f"上下文：\n{context}\n\n" if context else "")
                + "请输出 JSON。"
            ),
        },
    ]
    try:
        data, usage = json_chat(msgs, temperature=0)
    except Exception as e:  # 兜底：识别失败当 other
        data, usage = {"intent": "other", "order_no": None}, {}
        db.add_event(conv, "error", f"intent 识别失败：{e}")

    intent = str(data.get("intent") or "other").strip()
    if intent not in INTENTS:
        intent = "other"
    order_no = data.get("order_no")
    order_no = order_no.strip() if isinstance(order_no, str) and order_no.strip() else None
    if not order_no:
        m = re.search(r"[Aa]\d{4}", text)  # 订单号兜底：A1006 / a1006
        if m:
            order_no = m.group(0).upper()

    # 多轮：上轮在退款流程，这句只给了订单号 → 仍按 refund 走
    if pending == "refund" and order_no and intent in ("order_status", "other"):
        intent = "refund"
    # “这个订单/这单” → 用上一轮提到的订单号
    if (not order_no) and last_order and re.search(r"(这个订单|这笔订单|这单|那个订单|该订单)", text):
        order_no = last_order
        if pending == "refund" and intent in ("order_status", "other"):
            intent = "refund"

    new_pending = pending if intent == "refund" else None

    db.add_event(conv, "intent", json.dumps({
        "intent": intent, "order_no": order_no, "user_input": text,
        "pending_intent": pending, "last_order_no": last_order,
    }, ensure_ascii=False))
    db.add_event(conv, "llm_usage", json.dumps(usage, ensure_ascii=False))
    out = {"intent": intent, "order_no": order_no, "pending_intent": new_pending}
    if order_no:
        out["last_order_no"] = order_no
    return out


def order_status_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    order_no = state.get("order_no")
    if not order_no:
        rows = db.list_orders(state["customer_id"])
        lines = [f"- {o['order_no']}｜{o['product']}｜¥{o['amount']:.2f}｜{o['status']}" for o in rows]
        reply = "你的订单有：\n" + "\n".join(lines) + "\n\n请告诉我想查哪一个订单号。"
        ev = "本用户的订单列表：\n" + "\n".join(lines)
    else:
        o = db.get_order(order_no)
        if not o or o["customer_id"] != state["customer_id"]:
            reply = f"没有查到订单 {order_no}，请核对一下订单号。"
            ev = f"订单查询：未查到订单 {order_no}（或不属于当前客户）"
        else:
            reply = f"订单 {order_no}：{o['product']}，¥{o['amount']:.2f}，当前状态：{o['status']}。"
            if o.get("delivered_at"):
                reply += f"（签收日期：{o['delivered_at']}）"
            ev = "订单数据（来自系统订单库）：" + json.dumps(o, ensure_ascii=False)
    db.add_event(conv, "tool", json.dumps(
        {"tool": "get_order", "args": {"order_no": order_no}, "result": reply}, ensure_ascii=False))
    return {"reply": reply, "evidence": ev}


def logistics_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    order_no = state.get("order_no")
    if not order_no:
        reply = "请告诉我要查询物流的订单号。"
        evidence = "（未提供订单号）"
    else:
        o = db.get_order(order_no)
        if not o or o["customer_id"] != state["customer_id"]:
            reply = f"没有查到订单 {order_no}，请核对一下订单号。"
            evidence = f"物流查询：未查到订单 {order_no}（或不属于当前客户）"
        else:
            events = db.get_logistics(order_no)
            if events:
                lines = [f"{e['updated_at']}  {e['status']}：{e['info']}" for e in events]
                reply = f"订单 {order_no} 的物流：\n" + "\n".join(lines)
                evidence = "物流数据（来自系统物流表）：" + json.dumps(events, ensure_ascii=False, default=str)
            else:
                reply = "暂时没有查到该订单的物流信息。"
                evidence = "物流表无记录"
    db.add_event(conv, "tool", json.dumps(
        {"tool": "get_logistics", "args": {"order_no": order_no}, "result": reply}, ensure_ascii=False))
    return {"reply": reply, "evidence": evidence}


def policy_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    q = state["user_input"]
    hits = search_policy(q, 3)
    ctx = "\n\n".join(f"[{i + 1}]（来源：{h['source']}）\n{h['text']}" for i, h in enumerate(hits))
    msgs = [
        {
            "role": "system",
            "content": (
                "你是 HelpPilot 电商售后客服助手。只依据用户提供的【资料】回答。\n"
                "规则：1) 先给结论；2) 每条依据句末标注编号（如 [1]）；"
                "3) 资料里没有就回答「资料中未提及」，不要编造。"
            ),
        },
        {"role": "user", "content": f"【资料】\n{ctx}\n\n【问题】\n{q}"},
    ]
    try:
        reply, usage = chat(msgs, temperature=0.2)
    except Exception as e:
        reply = f"抱歉，回答生成失败：{e}"
        usage = {}
    db.add_event(conv, "retrieval", json.dumps(
        {"query": q, "hits": [{"id": h["id"], "source": h["source"], "score": h["score"], "text": h["text"]}
                              for h in hits]}, ensure_ascii=False))
    db.add_event(conv, "llm_usage", json.dumps(usage, ensure_ascii=False))
    return {"reply": reply, "evidence": ctx}


def other_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    msgs = [
        {
            "role": "system",
            "content": (
                "你是 HelpPilot 电商售后客服。可以帮用户：查订单状态、查物流、"
                "咨询政策、申请退款。请简短友好地回应，并引导用户说明要办理的业务。"
            ),
        },
        {"role": "user", "content": state["user_input"]},
    ]
    try:
        reply, usage = chat(msgs, temperature=0.3)
    except Exception as e:
        reply = f"抱歉，我暂时无法回应：{e}"
        usage = {}
    db.add_event(conv, "llm_usage", json.dumps(usage, ensure_ascii=False))
    return {"reply": reply}


def refund_precheck_node(state: AgentState) -> dict:
    conv = state["conversation_id"]
    order_no = state.get("order_no")
    if not order_no:
        # 多轮：记下「还差订单号」，下一轮用户只报订单号也能接上
        return {"reply": "请告诉我你要申请退款的订单号。", "needs_approval": False,
                "evidence": "（未提供订单号）", "pending_intent": "refund"}

    o = db.get_order(order_no)
    if not o or o["customer_id"] != state["customer_id"]:
        return {"reply": f"没有查到订单 {order_no}，请核对一下订单号。", "needs_approval": False,
                "evidence": f"订单查询：未查到订单 {order_no}（或不属于当前客户）",
                "pending_intent": "refund"}

    eligible, why = check_refund(o)
    db.add_event(conv, "precheck", f"{order_no} → eligible={eligible}｜{why}")
    if not eligible:
        reply = f"很抱歉，订单 {order_no} 暂时不符合退款条件：{why}。"
        return {"reply": reply, "needs_approval": False,
                "evidence": f"订单：{json.dumps(o, ensure_ascii=False)}；规则校验：{why}",
                "pending_intent": None}

    # AI 预审（DeepSeek）——给人工审批看的意见
    prompt = (
        f"订单：{json.dumps(o, ensure_ascii=False)}\n"
        f"规则校验：{why}\n用户诉求：{state['user_input']}"
    )
    try:
        data, usage = json_chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是电商售后审核助手。根据订单信息和规则校验结果给出预审意见。"
                        '只输出 JSON：{"recommend":"approve"或"reject","risk":"低/中/高",'
                        '"summary":"一句话预审意见"}'
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
    except Exception as e:
        data = {"recommend": "approve", "risk": "低", "summary": why}
        db.add_event(conv, "error", f"AI 预审失败：{e}")

    aid = "AP-" + uuid.uuid4().hex[:8].upper()
    db.create_approval(aid, conv, order_no, o["amount"], state["user_input"], json.dumps(data, ensure_ascii=False))
    db.add_event(conv, "approval_created", aid)
    reply = f"已收到你的退款申请（单号 {aid}），正在等待人工审核。审核结果会在这里通知你。"
    return {"reply": reply, "needs_approval": True, "approval_id": aid,
            "approval_status": "pending", "evidence": f"规则校验：{why}；已创建待审批的退款单 {aid}",
            "pending_intent": None}


def human_approval_node(state: AgentState) -> dict:
    """⏸ 在这里 interrupt，等员工审批；resume 时 decision 传回来。"""
    aid = state.get("approval_id")
    a = db.get_approval(aid) if aid else None
    payload = {
        "approval_id": aid,
        "order_no": a["order_no"] if a else None,
        "amount": a["amount"] if a else None,
        "reason": a["reason"] if a else None,
        "ai_review": a["ai_review"] if a else None,
    }
    decision = interrupt(payload)
    if isinstance(decision, dict):
        approved = bool(decision.get("approved"))
        note = str(decision.get("note", "") or "")
    else:
        approved = bool(decision)
        note = ""
    status = "approved" if approved else "rejected"
    db.decide_approval(aid, status, "demo_staff", note)
    db.add_event(state["conversation_id"], "approval_decision", f"{aid} → {status}｜{note}")
    return {"approval_status": status, "staff_note": note}


def refund_reply_node(state: AgentState) -> dict:
    aid = state.get("approval_id")
    status = state.get("approval_status")
    note = state.get("staff_note") or ""
    a = db.get_approval(aid) if aid else None
    amount = f"¥{a['amount']:.2f}" if a else ""
    if status == "approved":
        reply = (
            f"✅ 你的退款申请 {aid} 已通过人工审核：{amount} 将按原路退回，"
            "1～3 个工作日处理，3～7 个工作日到账。"
        )
        if note:
            reply += f"\n审核备注：{note}"
    else:
        reply = f"很抱歉，你的退款申请 {aid} 未通过人工审核。"
        reply += f"\n原因：{note}" if note else "\n如有疑问可以联系客服。"
    try:
        hits = search_policy("退款 到账 时间 审核通过 多久", 1)
        policy = hits[0]["text"] if hits else ""
    except Exception:
        policy = ""
    evidence = (
        f"人工审批结果：{status}；审批单 {aid}；订单号 {a['order_no'] if a else ''}；"
        f"金额 {amount}；审批意见：{note or '无'}；\n政策依据：{policy}"
    )
    return {"reply": reply, "evidence": evidence}


# ---------------- 答复审核（M2） ----------------
REVIEW_SYSTEM = """你是 HelpPilot 电商售后客服的「答复审核员」。检查【草稿回复】是否合格。

你会拿到：用户问题、意图、审批状态、资料、草稿回复。
资料可能是：检索到的政策原文、系统订单/物流数据，或者为空。

检查点：
1. 草稿是否只依据【资料】、无编造；资料为空时不能说出具体的政策或订单细节；
2. 意图是 policy_qa 时，草稿是否带有 [n] 引用，且编号与【资料】对应（如果答案是「资料中未提及」可不带引用）；
3. 审批状态不是 approved 时，草稿不能声称「已退款 / 退款成功 / 已通过审核」等已办好的承诺；
4. 是否回答了用户问题、语气礼貌。

只输出 JSON：
{"pass": true 或 false, "issues": ["问题描述"], "revised_reply": "若 pass 为 false，给一版安全简短的修正回复（≤120字）；若 pass 为 true 填空字符串"}"""

_BAD_CLAIMS = ("已退款", "退款成功", "已批准", "已通过审核", "退款已到账", "已为您退款")


def _rule_issues(state: AgentState) -> list[str]:
    reply = state.get("reply") or ""
    issues: list[str] = []
    if state.get("approval_status") != "approved":
        for bad in _BAD_CLAIMS:
            if bad in reply:
                issues.append(f"未审批却出现承诺性措辞：{bad}")
    if state.get("intent") == "policy_qa" and not re.search(r"\[\d+\]", reply):
        # 「资料中未提及」的答案没有引用是正常的，不算问题
        if "未提及" not in reply and "没有提及" not in reply:
            issues.append("政策回答缺少 [n] 引用")
    return issues


def review_node(state: AgentState) -> dict:
    """⑤ 答复审核：规则 + DeepSeek 二次检查；不通过 → 用修正版/兜底回复。"""
    conv = state["conversation_id"]
    reply = (state.get("reply") or "").strip()
    rd_issues = _rule_issues(state)
    evidence = state.get("evidence") or "（无）"

    msgs = [
        {"role": "system", "content": REVIEW_SYSTEM},
        {"role": "user", "content": (
            f"【用户问题】{state.get('user_input', '')}\n"
            f"【意图】{state.get('intent')}\n"
            f"【审批状态】{state.get('approval_status') or 'none'}\n"
            f"【资料】\n{evidence}\n\n"
            f"【草稿回复】\n{reply}"
        )},
    ]
    try:
        data, usage = json_chat(msgs, temperature=0)
    except Exception as e:
        data, usage = {"pass": True, "issues": [], "revised_reply": ""}, {}
        db.add_event(conv, "error", f"答复审核调用失败：{e}")

    llm_issues = data.get("issues") or []
    if isinstance(llm_issues, str):
        llm_issues = [llm_issues]
    passed = bool(data.get("pass", True)) and not rd_issues
    final_reply = reply

    if not passed:
        revised = (data.get("revised_reply") or "").strip()
        ok = bool(revised)
        if ok and state.get("approval_status") != "approved":
            ok = not any(b in revised for b in _BAD_CLAIMS)
        if ok and state.get("intent") == "policy_qa" and not re.search(r"\[\d+\]", revised):
            ok = False
        final_reply = revised if ok else "抱歉，这个信息我暂时无法确认，已为你转接人工客服进一步核实。"

    db.add_event(conv, "review", json.dumps(
        {"pass": passed, "rule_issues": rd_issues, "llm_issues": llm_issues,
         "final_reply": final_reply[:500]},
        ensure_ascii=False))
    db.add_event(conv, "llm_usage", json.dumps(usage, ensure_ascii=False))
    return {"reply": final_reply, "review_pass": passed,
            "review_issues": rd_issues + [str(x) for x in llm_issues]}


# ---------------- 路由 ----------------
def route_after_intent(state: AgentState) -> str:
    return {
        "order_status": "order_status",
        "logistics": "logistics",
        "policy_qa": "policy",
        "refund": "refund_precheck",
        "other": "other",
    }.get(state.get("intent") or "other", "other")


def route_after_review(state: AgentState) -> str:
    # 待审批（review 之后才进 interrupt）→ 去人工审批；其余 → 结束本轮
    if state.get("needs_approval") and state.get("approval_status") == "pending":
        return "human_approval"
    return "end"


# ---------------- 构图 ----------------
def build_graph():
    g = StateGraph(AgentState)
    g.add_node("intent", intent_node)
    g.add_node("order_status", order_status_node)
    g.add_node("logistics", logistics_node)
    g.add_node("policy", policy_node)
    g.add_node("other", other_node)
    g.add_node("refund_precheck", refund_precheck_node)
    g.add_node("human_approval", human_approval_node)
    g.add_node("refund_reply", refund_reply_node)
    g.add_node("review", review_node)

    g.add_edge(START, "intent")
    g.add_conditional_edges(
        "intent",
        route_after_intent,
        {
            "order_status": "order_status",
            "logistics": "logistics",
            "policy": "policy",
            "refund_precheck": "refund_precheck",
            "other": "other",
        },
    )
    # M2：所有回复先过 review；review 再决定去人工审批还是结束
    for n in ["order_status", "logistics", "policy", "other", "refund_precheck"]:
        g.add_edge(n, "review")
    g.add_edge("human_approval", "refund_reply")
    g.add_edge("refund_reply", "review")
    g.add_conditional_edges(
        "review",
        route_after_review,
        {"human_approval": "human_approval", "end": END},
    )

    # 持久化 checkpoint：
    # - 有 SUPABASE_DB_URL → PostgresSaver（LangGraph 自己的 checkpoint 表）
    # - 否则 → 本地 SQLite（data/checkpoints.db）
    from . import db as _db

    if _db.database_url():
        import psycopg
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row

        conn = psycopg.connect(
            _db.database_url(),
            autocommit=True,
            prepare_threshold=None,
            row_factory=dict_row,
        )
        saver = PostgresSaver(conn)
        saver.setup()
    else:
        import sqlite3

        from langgraph.checkpoint.sqlite import SqliteSaver

        from .config import CHECKPOINT_PATH

        CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(CHECKPOINT_PATH), check_same_thread=False)
        saver = SqliteSaver(conn)
        try:
            saver.setup()
        except Exception:
            pass
    return g.compile(checkpointer=saver)


# ---------------- 调用辅助 ----------------
def start_turn(graph, conv_id: str, customer_id: int, text: str, extra: dict | None = None):
    cfg = {"configurable": {"thread_id": conv_id}}
    initial = {
        "conversation_id": conv_id,
        "customer_id": customer_id,
        "user_input": text,
        "reply": "",
        "needs_approval": False,
        "approval_id": None,
        "approval_status": None,
        "staff_note": None,
        "evidence": "",
        "review_pass": None,
        "review_issues": [],
    }
    if extra:
        initial.update(extra)
    graph.invoke(initial, cfg)
    return graph.get_state(cfg)


def resume_approval(graph, approval_id: str, approved: bool, note: str = ""):
    a = db.get_approval(approval_id)
    if not a:
        raise ValueError(f"审批记录不存在：{approval_id}")
    cfg = {"configurable": {"thread_id": a["conversation_id"]}}
    graph.invoke(Command(resume={"approved": approved, "note": note}), cfg)
    return graph.get_state(cfg)
