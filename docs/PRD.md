# HelpPilot · 电商售后智能客服 Agent — PRD

| 项 | 内容 |
|---|---|
| 产品名称 | HelpPilot · 电商售后智能客服 Agent |
| 文档版本 | v0.1（M1 版本） |
| 日期 | 2026-12-26 |
| 作者 | 胡成宾 |
| 状态 | **M4 已实现（可部署版本）** |

> 演示项目：客户、订单、物流、政策均为虚构数据。

---

## 1. 背景与问题

电商售后有三类高频问题：**订单查询、物流追踪、退款政策咨询**，以及最终要落到「退款」这类**敏感操作**。

现状痛点：

| 痛点 | 说明 |
|---|---|
| 人工客服重复劳动多 | 同样的问题一天被问几十遍 |
| 响应慢、非工作时间没人 | 用户只能等 |
| FAQ 机器人只会「念文档」 | 不知道具体订单，不能查物流/订单 |
| 大模型直接答有风险 | 会胡说；**不能让大模型自己保证「给你退钱」** |

**机会点**：大模型 + 工具 + 知识库能做客服，但**敏感操作必须保留人工把关**。

---

## 2. 目标

| 角色 | 目标 |
|---|---|
| **客户** | 用自然语言问 → 快速拿到订单/物流/政策答案；可发起退款，知道进度 |
| **员工** | 一个待审批队列；看到 AI 预审意见；一键通过/驳回 |
| **公司** | 不合规退款被拦下；政策口径一致；每一步有记录可查 |

**非目标（本期）**：真实支付/打款、真实物流/订单接入、登录鉴权、多商家多租户、移动端 App。

---

## 3. 用户与核心场景

**用户**

- 客户：张三（订单 A1001 已签收 3 天、A1002 已签收 15 天、A1003 待发货、A1006 已签收 1 天）
- 员工：售后审核员

**核心场景（用户故事）**

```
US-1  客户：我想知道我的订单到哪了
US-2  客户：我想问退款多久到账
US-3  客户：我想把这笔订单退了
US-4  员工：我看到一笔待审批的退款，要能看 AI 预审意见，再决定通过/驳回
US-5  客户：审批完，我要收到结果
```

---

## 4. 核心流程

```
客户提问
  ↓
① 意图识别（DeepSeek，JSON：intent + order_no）
  ├─ order_status → get_order      → 回复
  ├─ logistics    → get_logistics  → 回复
  ├─ policy_qa    → Chroma 检索    → DeepSeek 带引用回答
  ├─ other        → 闲聊/引导
  └─ refund       → 资格校验（规则）+ AI 预审
                       ├─ 不符合 → 说明原因
                       └─ 符合   → ③ 生成退款工单（pending）
                                    → ⏸ interrupt：会话暂停
                                    → ④ 员工审批：通过 / 驳回（+ 意见）
                                    → resume → ⑤ 结果回传 → 回复客户
```

（流程图：`../helppilot-flowchart.png`）

---

## 5. 功能需求

### 5.1 客户侧

| 编号 | 需求 | 说明 | 优先级 |
|---|---|---|---|
| FR-01 | **意图识别** | 输入用户消息 + 该用户订单列表 → 输出 intent（order_status / logistics / policy_qa / refund / other）+ order_no（可空）。DeepSeek JSON 模式，失败兜底 other | P0 |
| FR-02 | **订单查询** | 按订单号返回商品/金额/状态/签收日期；校验订单属于当前客户；没给订单号 → 列出他的订单并追问 | P0 |
| FR-03 | **物流查询** | 返回物流事件（时间、状态、说明） | P0 |
| FR-04 | **政策问答（RAG）** | Chroma 检索 top-3 政策片段 → DeepSeek 回答；**每句带 [n] 引用**；无依据回答「资料中未提及」 | P0 |
| FR-05 | **退款申请** | 规则校验 + AI 预审；符合 → 建审批单并暂停会话；不符合 → 说明原因 | P0 |
| FR-06 | **等待态** | 审批期间会话状态 `waiting_approval`，客户不能再发消息；显示「正在等待人工审核」 | P0 |
| FR-07 | **结果通知** | 审批通过/驳回后，把结果回复到同一会话 | P0 |

### 5.2 员工侧

| 编号 | 需求 | 说明 | 优先级 |
|---|---|---|---|
| FR-08 | **待审批列表** | 显示：审批单号、客户、商品、金额、退款原因、申请时间、**AI 预审** | P0 |
| FR-09 | **通过 / 驳回** | 可填审批意见；写回审批记录（status、reviewer、note、decided_at） | P0 |
| FR-10 | **审批历史** | 最近已处理的审批记录（可选查看） | P1 |

### 5.3 知识库 / 数据

| 编号 | 需求 | 说明 | 优先级 |
|---|---|---|---|
| FR-11 | **政策知识库** | 3 份 md 文档（退款退货 / 物流配送 / FAQ）→ chunk → bge-small-zh 向量 → Chroma | P0 |
| FR-12 | **AI 预审** | DeepSeek 输出：`recommend`（approve/reject）、`risk`（低/中/高）、`summary`；存 `approvals.ai_review` | P0 |

### 5.4 后续里程碑

| 编号 | 需求 | 里程碑 |
|---|---|---|
| FR-13 | **答复审核**：检查引用是否可查、是否有依据、未审批不得承诺退款 | M2 ✅ |
| FR-14 | **评测集**：20~30 条（订单/物流/政策/退款/其他），算准确率 | M2 ✅（23 条，整体 23/23） |
| FR-15 | **日志导出 Excel**：检索原文、工具调用、审核结果、异常信息 | M3 ✅ |
| FR-16 | **部署**：GitHub + Streamlit Cloud；可选 Supabase | M4 ✅ |

---

## 6. 业务规则（退款资格）

| 订单状态 | 处理 |
|---|---|
| 待发货 | ✅ 可申请取消并全额退款 |
| 已签收，签收 ≤ 7 天 | ✅ 可申请七天无理由退货退款 |
| 已签收，签收 > 7 天 | ❌ 不支持无理由退款 |
| 已发货（在途） | ❌ 提示签收后再申请，或拒收后退款 |
| 其他 | ❌ 说明原因 |

**退款到账说明**：审核通过后 1~3 个工作日处理，3~7 个工作日到账。

---

## 7. 状态与数据模型

**会话状态**：`open` →（发起退款）→ `waiting_approval` →（审批完）→ `open`

**审批状态**：`pending` → `approved` ｜ `rejected`

**数据表（SQLite）**

| 表 | 作用 |
|---|---|
| `customers` | 客户 |
| `orders` | 订单（order_no、customer_id、product、amount、status、paid_at、delivered_at） |
| `logistics` | 物流事件 |
| `conversations` | 会话（id = conv-c{customer_id}，status） |
| `messages` | 对话消息（role：user / assistant） |
| `approvals` | 审批单（id、conversation_id、order_no、amount、reason、ai_review、status、reviewer、staff_note、created_at、decided_at） |
| `event_log` | 事件日志（kind：intent / tool / retrieval / llm_usage / precheck / approval_created / approval_decision / error） |

---

## 8. 非功能需求

| 维度 | 要求 |
|---|---|
| **安全** | 退款这类敏感操作**不能由模型直接执行**，必须人工审批；工具参数要校验；订单须属于当前客户 |
| **可追溯** | 每次意图判断、工具调用、检索、审批决定都写入 `event_log` |
| **成本** | 记录 `llm_usage`；单次对话控制 token |
| **性能** | 单轮响应目标 ≤ 10 秒（P95） |
| **持久化** | M4：`SqliteSaver` 持久 checkpoint（重启可 resume）；Streamlit Cloud 文件系统临时 → Supabase 可选 |
| **隐私** | 演示数据全部虚构；不接真实个人信息 |

---

## 9. 成功指标

| 指标 | 说明 |
|---|---|
| **意图识别准确率** | 意图判对的比例（目标 ≥ 90%） |
| **检索命中（Hit@3）** | 政策问题的 Top-3 片段包含正确依据 |
| **答案正确率** | 人工核对评测集（目标 ≥ 90%） |
| **无依据题正确率** | 「资料中没有」的题，能说「资料中未提及」的比例 |
| **审批链路完成率** | pending → 审批 → resume → 客户收到结果 的比例 = 100% |
| **响应耗时** | 每轮用时 |
| **单次成本** | 每次对话的 token / 费用 |

---

## 10. 里程碑

| 里程碑 | 内容 | 状态 |
|---|---|---|
| **M1** | 数据层 + LangGraph 流程 + interrupt/resume + DeepSeek + Chroma + Streamlit 双视图 | ✅ **2026-12-26 完成** |
| **M2** | 答复审核 + 评测集 | ✅ **2026-12-27 完成** |
| **M3** | 日志导出 Excel | ✅ **2026-12-27 完成** |
| **M4** | GitHub + Streamlit Cloud 部署（Supabase） | ✅ **2026-12-27 完成（可部署版本）** |

**M2 实测（2026-12-27，23 条）**：意图 23/23 ｜ 结果 23/23 ｜ 关键词 23/23 ｜ 整体 23/23；首轮答复审核通过 22/23（1 条缺引用被拦下并改写）。

**M3 实测（2026-12-27）**：导出 8 个 sheet（概览 / 对话记录 / 事件日志 / 检索记录 / 工具调用 / 审核记录 / 审批记录 / 异常信息）；样例 `data/helppilot_logs.xlsx`。

**M4 实测（2026-12-27）**：`st.secrets` 读 key；`SqliteSaver` 持久 checkpoint（重建 graph 后仍能 resume 待审批）；`Dockerfile` + `docs/DEPLOY.md`；GitHub 仓库 `hhhhhcb123/helppilot`。Streamlit Cloud 登录部署由用户操作。

**2026-12-27 迭代修复**：多轮上下文 —— state 新增 `pending_intent` / `last_order_no`；修「说退款 → 报订单号 → 忘了退款」「这个订单」指代丢失；M2 复测 23/23。

**2026-12-27 迭代修复 2**：
- 等待审批期间聊天框可用（等待中的新消息走旁路 thread，不动主 thread 的 interrupt 状态；再次提退款会被拦截提示）
- 每个浏览器 session 独立：`visitor_id`（URL `?sid=...`）→ 会话 id `conv-{visitor}-c{cid}`；消息 / 审批 / 导出日志按前缀过滤；员工视角只看本 session

**2026-12-27 迭代 3 · Supabase Postgres**：设置 `SUPABASE_DB_URL` 后，业务表走 Postgres（psycopg 适配层，`?` → `%s`，AUTOINCREMENT → SERIAL），checkpoint 用 `PostgresSaver`；未设置则仍用 SQLite。`seed` 改成兼容两种数据库。依赖新增 psycopg[binary]、psycopg-pool、langgraph-checkpoint-postgres。

---

## 11. 风险与限制

| 风险 | 应对 |
|---|---|
| LLM 意图判错 | JSON + 兜底 other；后续加规则 / few-shot |
| 模型幻觉 | RAG + 引用 + 无依据拦截 + 答复审核（M2） |
| 审批中断后重启丢失 | M1 `InMemorySaver` 限制；M4 换持久 checkpointer |
| Chroma PersistentClient 本机报错 | 暂用 `EphemeralClient`（内存，启动重建） |
| 政策 / 订单是虚构数据 | 文档中明确标注「演示」 |

---

## 12. 待决问题

- 审批权限要不要登录 / 多角色？
- 超过 7 天但商品有质量问题，要不要开放人工特批？
- 退款单的「审批超时」怎么处理？
- 多轮对话里用户改订单号怎么支持？
- 要不要接真实订单/物流数据源？
