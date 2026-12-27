# -*- coding: utf-8 -*-
"""HelpPilot · 电商售后智能客服 Agent（M2/M3 演示）。

运行：
    .venv/Scripts/python.exe -m streamlit run app.py
"""
import json
import os
import uuid
from datetime import datetime

import streamlit as st

# Streamlit Cloud：在平台 Secrets 里配 DEEPSEEK_API_KEY；本地仍走 .env
try:
    _sec = dict(st.secrets)
except Exception:
    _sec = {}
for _k in ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL", "SUPABASE_DB_URL", "DATABASE_URL"):
    if not os.getenv(_k) and _k in _sec:
        os.environ[_k] = str(_sec[_k])

from src import db
from src.graph import build_graph, resume_approval, start_turn
from src.seed import seed

st.set_page_config(page_title="HelpPilot · 电商售后 Agent", page_icon="🛟", layout="centered")


@st.cache_resource
def init_all():
    db.init_db()
    seed()
    return build_graph()


graph = init_all()

from src.theme import CSS as _HP_CSS, HERO as _HP_HERO, SIDEBAR_BRAND as _HP_BRAND

st.markdown(_HP_CSS, unsafe_allow_html=True)
st.markdown(_HP_HERO, unsafe_allow_html=True)

st.sidebar.markdown(_HP_BRAND, unsafe_allow_html=True)
role = st.sidebar.radio("视角", ["客户", "员工"])

# ---------- 每个浏览器 session 一个 visitor id（隔离聊天记录） ----------
# 第一次打开时随机生成，并写进 URL 的 ?sid=... —— 刷新后还是同一个会话。
if "visitor_id" not in st.session_state:
    _sid = st.query_params.get("sid") or uuid.uuid4().hex[:10]
    st.session_state["visitor_id"] = _sid
visitor = st.session_state["visitor_id"]
if st.query_params.get("sid") != visitor:
    st.query_params["sid"] = visitor

CONV_PREFIX = f"conv-{visitor}-"   # 例如 conv-a1b2c3d4e5-c1

st.sidebar.markdown("---")

# M3：日志导出 Excel
try:
    from src.export_logs import export_bytes

    st.sidebar.download_button(
        "⬇️ 导出日志 Excel",
        data=export_bytes(CONV_PREFIX),
        file_name=f"helppilot_logs_{datetime.now():%Y%m%d_%H%M}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    st.sidebar.caption("对话 / 检索原文 / 工具调用 / 审核 / 审批 / 异常")
except Exception as _e:
    st.sidebar.caption(f"日志导出不可用：{_e}")


def _save_snapshot(conv_id: str, snap) -> None:
    """把这一轮 Agent 的回复存进会话；若是 interrupt，则把会话标成等待审批。"""
    reply = (snap.values or {}).get("reply") or ""
    if reply:
        db.add_message(conv_id, "assistant", reply)
    if getattr(snap, "next", None):
        db.set_conversation_status(conv_id, "waiting_approval")
    else:
        db.set_conversation_status(conv_id, "open")


if role == "客户":
    customers = db.list_customers()
    labels = {f"{c['name']}（{c['phone']}）": c for c in customers}
    label = st.sidebar.selectbox("选择客户", list(labels))
    cust = labels[label]
    cid = cust["id"]
    conv_id = f"{CONV_PREFIX}c{cid}"
    conv = db.get_or_create_conversation(conv_id, cid)

    st.markdown(
        f'<div class="hp-sec"><span class="hp-sec-dot"></span>客户会话'
        f'<span class="hp-sec-name">{cust["name"]}</span></div>',
        unsafe_allow_html=True,
    )
    with st.expander("我的订单"):
        for o in db.list_orders(cid):
            st.write(f"**{o['order_no']}** ｜ {o['product']} ｜ ¥{o['amount']:.2f} ｜ {o['status']}")

    waiting = conv["status"] == "waiting_approval"
    if waiting:
        st.info("⏳ 你的退款申请正在等待人工审核，审核结果会在这里通知你。期间你可以继续问其他问题（暂不能提交新的退款申请）。")

    for m in db.get_messages(conv_id):
        with st.chat_message(m["role"], avatar=("🧑‍💼" if m["role"] == "user" else "🤖")):
            # 防止 `1~3 … 3~7` 里的两个半角 ~ 被 Markdown 当成删除线
            st.markdown((m["content"] or "").replace("~", "～"))

    q = st.chat_input("输入你的问题，例如：帮我查订单 A1001 的物流")
    if q:
        db.add_message(conv_id, "user", q)
        with st.spinner("Agent 思考中…"):
            if waiting:
                # 等待审批期间：主线程被 interrupt 占着，新消息走一条旁路线程
                if any(k in q for k in ("退款", "退货", "退钱", "退")):
                    db.add_message(
                        conv_id, "assistant",
                        "您的退款申请正在人工审核中，请等审核结果出来后再提交新的退款申请。",
                    )
                else:
                    main_cfg = {"configurable": {"thread_id": conv_id}}
                    main_values = graph.get_state(main_cfg).values or {}
                    last_order = main_values.get("last_order_no")
                    side_snap = start_turn(
                        graph, f"{conv_id}__side", cid, q,
                        extra={"last_order_no": last_order},
                    )
                    side_reply = (side_snap.values or {}).get("reply") or ""
                    if side_reply:
                        db.add_message(conv_id, "assistant", side_reply)
            else:
                snap = start_turn(graph, conv_id, cid, q)
                _save_snapshot(conv_id, snap)
        st.rerun()

else:
    st.markdown(
        '<div class="hp-sec"><span class="hp-sec-dot"></span>员工审批台'
        '<span class="hp-sec-name">HUMAN REVIEW</span></div>',
        unsafe_allow_html=True,
    )
    pending = db.list_pending_approvals(conv_prefix=CONV_PREFIX)

    if not pending:
        st.success("没有待审批的退款申请。")
    for p in pending:
        with st.container(border=True):
            st.markdown(
                f"**{p['id']}** ｜ {p.get('customer_name') or '—'} ｜ "
                f"{p.get('product') or ''} ｜ **¥{p['amount']:.2f}**"
            )
            st.write(f"**退款原因**：{p.get('reason') or '—'}")
            st.caption(f"申请时间：{p.get('created_at')} ｜ 订单：{p.get('order_no')}")

            try:
                rev = json.loads(p.get("ai_review") or "{}")
                st.write(
                    f"**AI 预审**：{rev.get('summary', '—')}　"
                    f"（建议：{rev.get('recommend', '—')} · 风险：{rev.get('risk', '—')}）"
                )
            except Exception:
                st.write(f"**AI 预审**：{p.get('ai_review') or '—'}")

            note = st.text_input("审批意见（选填）", key=f"note-{p['id']}")
            c1, c2 = st.columns(2)
            if c1.button("✅ 通过", key=f"ok-{p['id']}", use_container_width=True):
                with st.spinner("回传审批结果…"):
                    snap = resume_approval(graph, p["id"], True, note)
                    db.add_message(p["conversation_id"], "assistant", (snap.values or {}).get("reply", ""))
                    db.set_conversation_status(p["conversation_id"], "open")
                st.rerun()
            if c2.button("❌ 驳回", key=f"no-{p['id']}", use_container_width=True):
                with st.spinner("回传审批结果…"):
                    snap = resume_approval(graph, p["id"], False, note)
                    db.add_message(p["conversation_id"], "assistant", (snap.values or {}).get("reply", ""))
                    db.set_conversation_status(p["conversation_id"], "open")
                st.rerun()

    st.markdown("---")
    with st.expander("最近的审批记录"):
        for a in db.list_approvals(20, conv_prefix=CONV_PREFIX):
            st.write(
                f"{a['id']} ｜ {a.get('customer_name') or '—'} ｜ ¥{a['amount']:.2f} ｜ "
                f"**{a['status']}** ｜ {a.get('staff_note') or ''}"
            )
