# -*- coding: utf-8 -*-
"""HelpPilot · 深色科技风主题（CSS + Hero HTML）。

在 app.py 里用 st.markdown(..., unsafe_allow_html=True) 注入。
配色：深海军蓝背景 + 青色主色 #22D3EE + 紫色辅助 #8B5CF6。
"""

CSS = """
<style>
/* ===== HelpPilot tech-dark theme ===== */
.stApp {
  background:
    radial-gradient(900px 520px at 8% -10%, rgba(34,211,238,.16), transparent 60%),
    radial-gradient(780px 480px at 100% 0%, rgba(139,92,246,.14), transparent 55%),
    #070B14;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.0rem; }   /* 居中列：宽度交给 Streamlit 的 centered 布局 */

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0B1220 0%, #070B14 100%);
  border-right: 1px solid rgba(56,189,248,.18);
}
.hp-brand { padding: 4px 2px 12px; }
.hp-brand .tag {
  font-size: 10px; letter-spacing: 2.5px; color: #475569;
  text-transform: uppercase; font-weight: 700;
}
.hp-brand .logo {
  font-size: 24px; font-weight: 800; letter-spacing: .3px; color: #E5E7EB;
  line-height: 1.2; margin-top: 2px;
}
.hp-brand .logo span { color: #22D3EE; }

/* ---------- hero ---------- */
.hp-hero {
  position: relative; overflow: hidden;
  padding: 30px 34px 26px;
  margin: 4px 0 22px;
  border-radius: 22px;
  border: 1px solid rgba(56,189,248,.28);
  background: linear-gradient(135deg, rgba(11,18,32,.96) 0%, rgba(15,23,42,.78) 55%, rgba(22,18,48,.85) 100%);
  box-shadow: 0 0 70px rgba(34,211,238,.08), inset 0 1px 0 rgba(255,255,255,.06);
}
.hp-hero:after {
  content: ""; position: absolute; right: -70px; top: -80px;
  width: 260px; height: 260px; border-radius: 50%;
  background: radial-gradient(circle, rgba(34,211,238,.28), transparent 65%);
  pointer-events: none;
}
.hp-kicker {
  font-size: 11px; letter-spacing: .26em; color: #22D3EE;
  text-transform: uppercase; font-weight: 700; margin-bottom: 10px;
}
.hp-title {
  font-size: 42px; font-weight: 800; line-height: 1.12;
  color: #F8FAFC; letter-spacing: .5px;
}
.hp-title em {
  font-style: normal;
  background: linear-gradient(90deg, #22D3EE, #8B5CF6);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.hp-sub { color: #94A3B8; font-size: 14px; margin: 8px 0 16px; }
.hp-flow { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.hp-step {
  font-size: 12px; padding: 5px 11px; border-radius: 999px;
  border: 1px solid rgba(148,163,184,.28); color: #CBD5E1;
  background: rgba(15,23,42,.6); white-space: nowrap;
}
.hp-arrow { color: #334155; font-size: 13px; }
.hp-step.hot {
  border-color: rgba(34,211,238,.55); color: #67E8F9;
  box-shadow: 0 0 18px rgba(34,211,238,.22);
}

/* ---------- chat / cards ---------- */
[data-testid="stChatMessage"] {
  border: 1px solid rgba(148,163,184,.14);
  border-radius: 16px;
  padding: 10px 14px;
  background: rgba(15,23,42,.55);
  margin-bottom: 4px;
}
[data-testid="stExpander"] {
  border: 1px solid rgba(56,189,248,.16);
  border-radius: 14px;
  background: rgba(15,23,42,.45);
}

/* ---------- buttons ---------- */
.stButton > button, .stDownloadButton > button {
  border-radius: 10px;
  border: 1px solid rgba(34,211,238,.35);
  background: rgba(34,211,238,.08);
  color: #67E8F9;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: #22D3EE;
  background: rgba(34,211,238,.18);
  color: #A5F3FC;
}

/* ---------- section headings ---------- */
.hp-sec {
  display: flex; align-items: center; gap: 9px;
  font-size: 20px; font-weight: 700; color: #E2E8F0;
  margin: 2px 0 10px;
}
.hp-sec-dot {
  display: inline-block; width: 8px; height: 8px; border-radius: 50%;
  background: #22D3EE; box-shadow: 0 0 10px #22D3EE;
}
.hp-sec-name { color: #94A3B8; font-size: 13px; font-weight: 500; margin-left: 6px; }

/* ---------- subtle headings ---------- */
h2, h3 { letter-spacing: .2px; }
</style>
"""

HERO = """
<div class="hp-hero">
  <div class="hp-kicker">HELPPILOT · AI CUSTOMER OPERATIONS</div>
  <div class="hp-title">售后智能客服 <em>Agent</em></div>
  <div class="hp-sub">意图识别 → 工具 / RAG → 答复审核 → 人工审批 → 结果回传，全流程可追踪、可审计。</div>
  <div class="hp-flow">
    <span class="hp-step">01 意图识别</span><span class="hp-arrow">▸</span>
    <span class="hp-step">02 工具 / RAG</span><span class="hp-arrow">▸</span>
    <span class="hp-step">03 答复审核</span><span class="hp-arrow">▸</span>
    <span class="hp-step hot">04 人工审批</span><span class="hp-arrow">▸</span>
    <span class="hp-step">05 回传客户</span>
  </div>
</div>
"""

SIDEBAR_BRAND = """
<div class="hp-brand">
  <div class="tag">AI CUSTOMER OPS</div>
  <div class="logo">🛟 Help<span>Pilot</span></div>
</div>
"""
