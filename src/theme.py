# -*- coding: utf-8 -*-
"""HelpPilot · 暖色主题（CSS + Hero HTML）。

在 app.py 里用 st.markdown(..., unsafe_allow_html=True) 注入。
配色：奶油白背景 + 橙棕主色 #EA580C + 琥珀 #F59E0B。
"""

CSS = """
<style>
/* ===== HelpPilot warm theme ===== */
.stApp {
  background:
    radial-gradient(900px 520px at 8% -10%, rgba(251,191,36,.28), transparent 60%),
    radial-gradient(760px 470px at 100% 0%, rgba(244,162,97,.25), transparent 55%),
    #FFF8F0;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.0rem; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #FFF1E1 0%, #FFF8F0 100%);
  border-right: 1px solid rgba(234,88,12,.16);
}
.hp-brand { padding: 4px 2px 12px; }
.hp-brand .tag {
  font-size: 10px; letter-spacing: 2.5px; color: #B45309;
  text-transform: uppercase; font-weight: 700;
}
.hp-brand .logo {
  font-size: 24px; font-weight: 800; letter-spacing: .3px; color: #33221A;
  line-height: 1.2; margin-top: 2px;
}
.hp-brand .logo span { color: #EA580C; }

/* ---------- hero ---------- */
.hp-hero {
  position: relative; overflow: hidden;
  padding: 30px 34px 26px;
  margin: 4px 0 22px;
  border-radius: 22px;
  border: 1px solid rgba(234,88,12,.22);
  background: linear-gradient(135deg, #FFFDF8 0%, #FFF3DF 55%, #FFE7CE 100%);
  box-shadow: 0 12px 34px rgba(190,90,20,.10), inset 0 1px 0 rgba(255,255,255,.8);
}
.hp-hero:after {
  content: ""; position: absolute; right: -70px; top: -80px;
  width: 260px; height: 260px; border-radius: 50%;
  background: radial-gradient(circle, rgba(251,191,36,.42), transparent 65%);
  pointer-events: none;
}
.hp-kicker {
  font-size: 11px; letter-spacing: .26em; color: #C2410C;
  text-transform: uppercase; font-weight: 700; margin-bottom: 10px;
}
.hp-title {
  font-size: 42px; font-weight: 800; line-height: 1.12;
  color: #2B1B12; letter-spacing: .5px;
}
.hp-title em {
  font-style: normal;
  background: linear-gradient(90deg, #EA580C, #D97706);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}

/* ---------- chat / cards ---------- */
[data-testid="stChatMessage"] {
  border: 1px solid rgba(180,100,50,.18);
  border-radius: 16px;
  padding: 10px 14px;
  background: rgba(255,255,255,.78);
  margin-bottom: 4px;
}
[data-testid="stExpander"] {
  border: 1px solid rgba(234,88,12,.18);
  border-radius: 14px;
  background: rgba(255,255,255,.62);
}

/* ---------- buttons ---------- */
.stButton > button, .stDownloadButton > button {
  border-radius: 10px;
  border: 1px solid rgba(234,88,12,.35);
  background: rgba(234,88,12,.08);
  color: #C2410C;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: #EA580C;
  background: rgba(234,88,12,.16);
  color: #9A3412;
}

/* ---------- section headings ---------- */
.hp-sec {
  display: flex; align-items: center; gap: 9px;
  font-size: 20px; font-weight: 700; color: #33221A;
  margin: 2px 0 10px;
}
.hp-sec-dot {
  display: inline-block; width: 8px; height: 8px; border-radius: 50%;
  background: #EA580C; box-shadow: 0 0 10px rgba(234,88,12,.55);
}
.hp-sec-name { color: #9C7C66; font-size: 13px; font-weight: 500; margin-left: 6px; }

/* ---------- subtle headings ---------- */
h2, h3 { letter-spacing: .2px; color: #33221A; }
</style>
"""

HERO = """
<div class="hp-hero">
  <div class="hp-kicker">HELPPILOT · AI CUSTOMER OPERATIONS</div>
  <div class="hp-title">售后智能客服 <em>Agent</em></div>
</div>
"""

SIDEBAR_BRAND = """
<div class="hp-brand">
  <div class="tag">AI CUSTOMER OPS</div>
  <div class="logo">🛟 Help<span>Pilot</span></div>
</div>
"""
