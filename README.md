# HelpPilot · 电商售后智能客服 Agent

面向电商售后的智能客服 Agent：**客户侧 + 员工审核侧双视图**。
退款这类敏感操作走 **AI 预审 → 人工审批 → 结果回传**：会话在审批期间暂停（LangGraph `interrupt`），审批后 `resume` 继续回复客户。

> 演示项目：数据、政策、订单均为虚构。

---

## 当前进度：M4 ✅（可部署版本）

- [x] SQLite 数据：客户 / 订单 / 物流 / 会话 / 消息 / 审批 / 事件日志；种子数据（2 客户、6 订单）
- [x] **LangGraph** 状态机：意图识别 → 订单 / 物流 / 政策 / 退款 → ⏸ 人工审批 → resume → 回传
- [x] **DeepSeek**：意图识别、政策回答、AI 预审（全部用 DeepSeek）
- [x] **Chroma** 知识库（3 份政策文档）+ fastembed `bge-small-zh-v1.5`
- [x] **Streamlit 双视图**：客户对话 / 员工审批台
- [x] 已实测：退款中断→通过→回传、驳回、不符合条件、政策问答（带引用）、物流、订单状态
- [x] **M2 · 答复审核**：所有回复先过 `review` 节点（规则 + DeepSeek）；不通过 → 用修正版 / 兜底
- [x] **M2 · 评测集**：23 条 case —— 意图 23/23、结果 23/23、关键词 23/23、整体 23/23；审核通过 22/23（1 条缺引用被拦下并改写）
- [x] **M3 · 日志导出 Excel**：`src/export_logs.py` + 侧栏「⬇️ 导出日志 Excel」；8 个 sheet（概览 / 对话 / 事件 / 检索原文 / 工具调用 / 审核 / 审批 / 异常）
- [x] **M4 · 可部署版本**：`st.secrets` 读 key + `SqliteSaver` 持久 checkpoint（重启可 resume）+ `Dockerfile` + `docs/DEPLOY.md` + GitHub 仓库
  - 部署：Streamlit Community Cloud（见 [docs/DEPLOY.md](docs/DEPLOY.md)）

---

## 快速开始

```powershell
cd "E:\360MoveData\Users\test\Documents\deepseek-harness\default-workspace\helppilot"

# 1) 初始化种子数据（会清空重来）
.\.venv\Scripts\python.exe -m src.seed --force

# 2) 启动界面
.\.venv\Scripts\python.exe -m streamlit run app.py
# 打开 http://localhost:8501
```

`.env` 里配了 `DEEPSEEK_API_KEY`（复用 campus-qa 的，不提交）。

**首次运行**：Chroma 会从 `data/policies/*.md` 建内存索引；embedding 用隔壁 `campus-qa/fastembed_cache` 的 bge-small-zh 模型。

---

## 怎么演示（3 分钟）

1. 左侧栏 **视角 = 客户**，客户选 **张三**
2. 输入：`我想把订单 A1001 退款`
   → 回复「已收到你的退款申请（单号 AP-XXXX），正在等待人工审核…」；状态变为等待审批（**输入框仍可用**，可以继续问物流 / 政策等；再提退款会被拦）
3. 左侧栏切到 **视角 = 员工**
   → 待审批列表里有这条申请（显示订单 / 金额 / 原因 / **AI 预审**）
   → 点 **✅ 通过**（可填审批意见）
4. 切回 **客户** → 看到「✅ 你的退款申请 AP-XXXX 已通过人工审核：¥199.00 将按原路退回…」

> 等待审批期间发的消息会走一条旁路 thread（不动主 thread 的 interrupt 状态）→ 审批完仍能正常 resume。

**其他可以试的：**
- `退款多久到账？` → 政策 RAG，答案带 [1] 引用
- `帮我查一下订单 A1001 的物流`
- `我的订单 A1002 现在是什么状态？`
- `我的订单 A1002 想退款` → 不符合（已签收 15 天，超过 7 天）
- `我的订单 A1003 想退款` → 待发货，可全额退（走审批）
- `你好` → 其他

**订单小抄（张三）**：A1001 已签收 3 天（可退）｜A1002 已签收 15 天（不可退）｜A1003 待发货（可退）｜A1006 已签收 1 天（可退）

---

## 流程

```
客户提问
  ↓
① 意图识别（DeepSeek，JSON：intent + order_no）
  ├─ order_status → get_order → 草稿回复
  ├─ logistics    → get_logistics → 草稿回复
  ├─ policy_qa    → Chroma 检索 → DeepSeek 带引用回答（草稿）
  ├─ other        → 闲聊回复（草稿）
  └─ refund       → 资格校验（规则） + AI 预审（DeepSeek）
                        ├─ 不符合 → 草稿回复
                        └─ 符合 → ③ 生成退款工单（pending）→ 草稿回复「等待审核」
  ↓
⑤ 答复审核（规则 + DeepSeek）：引用 [n]？有依据？未审批不承诺？
   ├─ 不通过 → 用审核给的修正版；没有就兜底「已转人工客服核实」
   └─ 通过 → 下一步
  ↓
（仅待审批的退款单）⏸ interrupt → ④ 员工审批 → resume → refund_reply
   → 再过一次 review → 回传客户
  ↓
回复客户
```

流程图图片：`../helppilot-flowchart.png`（M1 版；M2 在「回复」前加了答复审核节点）

---

## 目录结构

```
helppilot/
├─ app.py                  Streamlit 双视图
├─ src/
│  ├─ config.py            路径 + .env + DeepSeek 配置
│  ├─ db.py                SQLite 数据层（客户/订单/物流/会话/审批/事件）
│  ├─ seed.py              种子数据
│  ├─ llm.py               DeepSeek /chat/completions（含 JSON 模式）
│  ├─ rag.py               Chroma 知识库 + fastembed
│  ├─ graph.py             LangGraph 状态机（interrupt / resume / review）
│  ├─ evaluate_m2.py       M2 评测脚本（23 条 case）
│  └─ export_logs.py       M3 日志导出 Excel
├─ data/
│  ├─ policies/*.md        3 份虚构政策文档（退款 / 物流 / FAQ）
│  ├─ eval_m2.csv          23 条评测 case
│  ├─ eval_m2_results.csv  评测结果（逐条）
│  ├─ helppilot_logs.xlsx  导出样例（M3）
│  └─ helppilot.db         运行时生成
├─ docs/
│  └─ PRD.md
└─ README.md
```

---

## 关键设计

| 点 | 做法 |
|---|---|
| 状态机 | `StateGraph(AgentState)`；节点：intent / order_status / logistics / policy / other / refund_precheck / human_approval / refund_reply |
| 会话暂停 | `human_approval_node` 里 `interrupt(payload)`；回复通过 `graph.invoke(Command(resume={"approved":..., "note":...}), {"configurable":{"thread_id": conv_id}})` 继续 |
| 状态保存 | **M4 起 `SqliteSaver`**（`data/checkpoints.db`，重启后可 resume）；`thread_id = conv-c{customer_id}` |
| 意图识别 | DeepSeek JSON mode → `{"intent","order_no"}`，失败兜底 `other` |
| 退款资格 | 规则：待发货可退；已签收 ≤7 天可退；已发货/超期不可退 |
| AI 预审 | DeepSeek → `{"recommend","risk","summary"}` 存 `approvals.ai_review` |
| 知识库 | Chroma EphemeralClient + fastembed bge-small-zh-v1.5（query 加 BGE 中文指令前缀） |
| **答复审核（M2）** | 所有草稿 → `review` 节点：规则检查（未审批禁承诺词 / policy_qa 必须有 `[n]` 引用）+ DeepSeek 审核；不通过 → 用修正版，否则兜底「已转人工客服核实」 |

---

## M2 评测结果（2026-12-27）

**命令**：`.\.venv\Scripts\python.exe -m src.evaluate_m2`（23 条 case，会自动重置种子数据）

| 指标 | 结果 |
|---|---:|
| 意图准确率 | 23/23 (100%) |
| 结果判断（是否 interrupt） | 23/23 (100%) |
| 关键词命中 | 23/23 (100%) |
| 无违禁词 | 23/23 (100%) |
| **整体通过** | **23/23 (100%)** |
| 答复审核通过（首轮） | 22/23 (95.7%) |

**唯一被审核拦截的一条**：「你们支持花呗分期吗？」（政策里没有）
初稿没有 `[n]` 引用 → 规则检查判「政策回答缺少 [n] 引用」→ 审核给出修正版（带引用 + 「资料中未提及…建议联系人工客服」）。
**这正是答复审核要干的事：拦下没有引用的回答并改写。**

**评测集分类**：order_status 3 ／ logistics 3 ／ policy_qa 7 ／ refund 7 ／ other 3。
逐条结果：`data/eval_m2_results.csv`。

---

## M3 日志导出（2026-12-27）

**入口**：

- 界面左侧栏 **⬇️ 导出日志 Excel**（随时可下）
- 命令行：`.\.venv\Scripts\python.exe -m src.export_logs` → `data/helppilot_logs.xlsx`

**8 个 sheet**：

| sheet | 内容 |
|---|---|
| 概览 | 会话数 / 消息数 / 事件数 / 检索次数 / 工具调用 / 审核通过 / 审批状态计数 / Token 用量 / 事件类型分布 |
| 对话记录 | 时间、会话、客户、角色、内容 |
| 事件日志 | 原始 event_log（kind + 中文名 + 内容） |
| 检索记录 | **检索词、排名、chunk_id、来源、相似度、原文**（逐条展平） |
| 工具调用 | 工具名、参数（JSON）、结果 |
| 审核记录 | 是否通过、规则问题、LLM 问题、最终回复 |
| 审批记录 | 审批单号、客户、商品、订单号、金额、原因、AI 预审、状态、审批人、审批意见、时间 |
| 异常信息 | 所有 kind=error 的事件 |

**M3 同步增强的事件日志**：

- `tool`：从 `get_order(A1001)` → JSON `{tool, args, result}`
- `retrieval`：从 chunk id 列表 → `{query, hits:[{id, source, score, text}]}`
- `review`：加上 `final_reply`
- `intent`：加上 `user_input`

**样例**：`data/helppilot_logs.xlsx`（用 3 条对话生成：政策问答 + 物流 + 退款审批 → 8 个 sheet 都有内容）

---

## 多轮上下文修复（2026-12-27）

**发现的问题**：用户说「我想退款」→ 机器人问「请告诉我订单号」→ 用户回「a1006」→ 被当成 order_status，忘了退款。

**修法**：在 state 里加两个**跨轮**字段（由 SqliteSaver 持久化）：
- **`pending_intent`**：上轮在退款流程、还差订单号 → 下一轮即使只回订单号，也判成 refund
- **`last_order_no`**：上一轮提到的订单号 → 用户说「这个订单 / 这单」也能接上

**验证**（本地）：

- 场景 A：`我想退款` → `a1006` → intent=refund、order_no=A1006、next=('human_approval',) ✅
- 场景 B：`查一下订单 A1002` → `我想退这个订单` → 接上 A1002 ✅
- 重跑 M2 评测：**23/23**；同时修了「资料中未提及」的答案不再强制要求 `[n]` 引用

---

## 每个浏览器独立 session（2026-12-27）

**之前的问题**：所有访客共用 `conv-c1` / `conv-c2`，别人打开也能看到你的聊天记录（没有登录、没有隔离）。

**现在**：

- 每个浏览器 session 随机生成 `visitor_id` → 写进 URL `?sid=...`（**刷新后还是同一个会话**）
- 会话 id = `conv-{visitor}-c{cid}` → **消息、审批、导出日志全部按这个前缀过滤**
- 「员工审批台」也只显示本 session 的申请（同一个浏览器里切「客户 / 员工」仍能走完整流程）
- 新访客打开 `https://pilot-hcb.streamlit.app`（不带 sid）→ 自动分到一个新 session，看不到别人的记录

**注意**：

- 带 `?sid=...` 的链接 = 你的会话凭证，**别直接转发**；分享用不带参数的网址
- 这是**演示级隔离**（sid 在 URL 里，不是登录鉴权）；要真安全得上登录/权限系统

---

## 切换 Supabase Postgres（2026-12-27）

**默认仍是 SQLite。** 只要设置环境变量 `SUPABASE_DB_URL` 就自动走 Postgres：

```
Streamlit Cloud → app → Settings → Secrets：

SUPABASE_DB_URL = "postgresql://postgres.<ref>:<密码>@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres"
```

连接串获取：Supabase → 顶部 **Connect** → **直接 / 连接字符串** → **会话池程序（Session pooler）** → URI → 把 `[YOUR-PASSWORD]` 换成数据库密码。

**设置后**：

- `src/db.py` → 用 `psycopg` 连 Postgres（同一个 SQL，`?` 占位符自动换 `%s`；`AUTOINCREMENT` → `SERIAL`）
- `build_graph()` → checkpoint 用 **`PostgresSaver`**（LangGraph 自己的表：checkpoints / checkpoint_blobs / checkpoint_writes / checkpoint_migrations）→ 重启不丢 pending interrupt
- 首次启动自动建表 + seed 演示数据

**没设置 → 本地 SQLite + SqliteSaver（和以前一样）**

依赖：`psycopg[binary]`、`psycopg-pool`、`langgraph-checkpoint-postgres`（已在 requirements.txt）。

> 注意：Supabase 免费版闲置 7 天会 pause；连接串/密码不要提交到 GitHub。

---

## 已知限制

- **Streamlit Cloud 的文件系统是临时的**：重启 / 重新部署后 SQLite / checkpoint 会重置 → app 启动时自动重建 seed 数据（演示够用）。要真持久化 → 接 Supabase。
- **Chroma PersistentClient 在本机报 sqlite "unable to open database file"** → 用 `EphemeralClient`（内存），启动时重建索引（文档只有 3 份，很快）。
- 演示只有两个客户 / 一个固定会话；未做登录鉴权。
- **公开链接谁都能用**（会消耗你的 DeepSeek 额度）→ 上线后要限流 / 口令。
