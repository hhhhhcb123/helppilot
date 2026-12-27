# HelpPilot · 部署上线（M4）

目标：**点开一个链接就能用**（Streamlit Community Cloud，免费）。

> 已准备好：`requirements.txt`（含全部依赖）、`app.py` 读取 `st.secrets`、`Dockerfile`、`.streamlit/config.toml`、`.gitignore`（不提交 `.env`）。

---

## 第 1 步：把代码推到 GitHub（仓库：`helppilot`）

```powershell
cd "E:\360MoveData\Users\test\Documents\deepseek-harness\default-workspace\helppilot"

git init -b main
git add .
git commit -m "HelpPilot M4: deployable"
# GitHub 上新建空仓库 helppilot（不要勾 README）
git remote add origin https://github.com/<你的用户名>/helppilot.git
git push -u origin main
```

`.env` / `.venv` / 数据库 已被 `.gitignore` 排除。

---

## 第 2 步：Streamlit Community Cloud 部署

1. 打开 **https://share.streamlit.io** → **Sign in with GitHub**
2. 点 **New app** → **Deploy a public app from GitHub**
3. 填：

```
Repository:  <你的用户名>/helppilot
Branch:      main
Main file:   app.py
```

4. 点 **Advanced settings** → **Secrets**，粘贴：

```toml
DEEPSEEK_API_KEY = "sk-你的key"
```

5. 点 **Deploy** → 等 1~2 分钟 → 得到 `https://<name>.streamlit.app`

**首次打开可能慢**：需要下载 `bge-small-zh-v1.5` embedding 模型（约 90MB）。
之后再打开就快了。

---

## 第 3 步：验证

1. 打开链接 → 看到 **HelpPilot · 电商售后智能客服 Agent**
2. 客户端选「张三」→ 输入 `我要把订单 A1001 退了`
3. 切「员工」→ 看到待审批 → 点「通过」
4. 切回「客户」→ 看到审核通过回复
5. 左侧栏 **⬇️ 导出日志 Excel** 能下载

---

## 云端注意事项（重要）

| 问题 | 说明 |
|---|---|
| **数据是临时的** | Streamlit Cloud 的文件系统在重启 / 重新部署后会重置：SQLite（订单、审批、消息）和 checkpoint 会清空 → `app.py` 启动时会自动 `init_db + seed`（演示数据重新生成） |
| **休眠** | 免费版闲置会休眠；下次打开要等十几秒到 1 分钟 |
| **谁都能用你的 key** | 公开链接 = 任何人都能消耗你的 DeepSeek 额度 → 先小范围，或加访问口令；注意观察用量 |
| **Secrets** | 只放 Streamlit Cloud 的 Secrets；不要在 repo 里出现 key（`.env` 已忽略） |
| **冷启动** | 第一次运行要下 embedding 模型（90MB），可能要等 1~2 分钟 |

想在云端做**真持久化**（重启不丢）→ 接 **Supabase（Postgres）**：把 SQLite 换成 Supabase client / 或 Postgres checkpoint。这个留作可选项，不是必须。

---

## 备选：自己的服务器 / Docker

```bash
docker build -t helppilot .
docker run -d --name helppilot -p 8501:8501 --env-file .env helppilot
# 打开 http://<服务器IP>:8501
```

不用 Docker：

```bash
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

---

## 本地怎么跑

```powershell
cd "E:\360MoveData\Users\test\Documents\deepseek-harness\default-workspace\helppilot"
.\.venv\Scripts\python.exe -m streamlit run app.py
# http://localhost:8501
```

本地 `.venv` 已装好依赖（含 `langgraph-checkpoint-sqlite`）；云端用 `pip install -r requirements.txt` 自动安装。
