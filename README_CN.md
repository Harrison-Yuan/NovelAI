# NovelAI

> AI 网文创作引擎。一个 LLM Agent + 8 个原子工具，解决中文网文写作场景中的上下文记忆、Token 成本、写作质量和模型不可靠四大工程难题。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Ready-important)](https://github.com/langchain-ai/langgraph)
[![DeepSeek](https://img.shields.io/badge/LLM-DeepSeek%20V4-green)](https://deepseek.com)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#参与贡献)

---

## 特性

- **单 Agent + 工具循环** — 一个 LLM 自主调用 8 个原子工具，无需硬编码意图路由，无多 Agent 架构的开销
- **上下文预算管理** — L1 滑动窗口 → L2 Flash LLM 蒸馏 → 交接协议。50 章的长篇剧情线也不会丢失
- **任务锚点** — 周期性重新锚定，防止 LLM 在长工具链中注意力漂移
- **写作规则引擎** — JSON 驱动，按创作阶段/章节/体裁/张力自动激活，新增规则无需改代码
- **L1 结构化提取** — 每章一次 LLM 调用，提取事件/实体/冲突/伏笔为结构化数据
- **人机协作** — `ask_user` 通过 LangGraph `interrupt()` 在规划/起草/审阅阶段暂停等待用户确认
- **Token 经济** — 前缀缓存优化、System Prompt 压缩 69%、`edit_file` 比全量重写节省 97% 输出 tokens、工具结果智能截断
- **模型不可靠补偿** — 虚构 tool_call XML 恢复、响应净化、轮次预算感知与优雅降级

---

## 架构总览

```
LangGraph 图（2 个节点）:

  START → agent_node (LLM + 8 原子工具, ≤20 轮) → END

工具: read_file | write_file | edit_file | glob | grep | search | extract_chapter_l1 | ask_user
```

详细技术深度分析见 [ARCHITECTURE.md](ARCHITECTURE.md)（英文）。

---

## 快速开始

### 环境要求

- Python 3.12+
- Node.js 18+
- [uv](https://github.com/astral-sh/uv) (Python 包管理器)
- DeepSeek API key

### 后端（本地跑通模型调用 = 两个进程）

> ⚠️ **这一段描述的是"当前代码"，不是目标的上线形态。** 决策①已于 2026-10-14 改判为
> **BYOK（用户自己在界面里填 DeepSeek key，桌面直连厂商）**；平台代付那档降级为以后的事。
> 改判落地之后，下面这套"两个进程 + 本机注册口签 token + 认证口指回本机"的步骤**整段作废**
> （没有第二个进程要起，也没有登录态要递给谁）。在那之前，代码仍是网关形态，照下面做才跑得通。
> 判据与施工次序见 [docs/launch-checklist.md](docs/launch-checklist.md) 的 v3.0 与 L0-2 的 b1/b2 两格。

桌面角色的模型调用**只有网关这一个出口**（旧决策①：平台出 key，厂商 key 绝不进分发包）。
所以本机要真跑起来，得一个网关进程（持厂商 key）+ 一个桌面后端进程（作品目录、鉴权、前端对面）：

```bash
cd backend
uv sync
cp .env.example .env      # 在这里填 DEEPSEEK_API_KEY
                          # ⚠️ 它只对 `AINOVEL_ROLE=gateway` 那个进程生效；
                          # 桌面角色填了也不会用——缺网关地址就是直接报错，不回退厂商 key。

# 终端 1：推理网关
#   `gateway` + 开发态是**拒绝启动**的组合（开发态鉴权是"Bearer 后面有东西就算登录"，
#   而这个进程持着平台的 key ⇒ 任何连得上端口的人都能白拿额度），所以本地也按 production 起。
AINOVEL_ROLE=gateway ENV=production \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18889

# 终端 2：桌面后端（Electron 自己拉的是 18888；手动跑就对齐它）
AINOVEL_GATEWAY_URL=http://127.0.0.1:18889 \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18888
```

两个进程必须共用**同一份 `SECRET_KEY` 与同一个 sqlite 库**（默认都在 `~/.novelai/novelai.db`）：
网关验的是"本机签发给本机用户"的 token —— 它既要能解签，也要在 `users` 表里查得到那个人。
（`AINOVEL_DATABASE_URL` 那条 postgres 串在 sqlite 形态下不被读取，别被它误导。）

拿一个能用的 token，开发期就一条命令：

```bash
curl -s -X POST http://127.0.0.1:18888/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@local.test","password":"dev-pass-123"}'   # 已注册过就改 /api/auth/login
```

把返回里的 `access_token` 塞进 Electron devtools 的 `localStorage.authToken`，`client.ts`
每次请求都会带上它。验链路是否接通，看这一条就够了：

```bash
curl -s http://127.0.0.1:18888/api/models -H "Authorization: Bearer <access_token>"
# 期望："availability": "fresh" + 平台真配了 key 的那几个别名（可用性由平台答，不由本机表猜）
```

**还差最后一步**（不配它，应用里的模型调用会 401）：桌面 app 手里的 token 是**登录那台服务器**签的，
而本机网关解不开另一把对称密钥签出来的 JWT（`HS256` 验签＝签发，同一个串）。本地开发就把认证也指到本机后端：

```bash
# frontend-electron/.env
VITE_API_BASE_URL=http://localhost:18888
VITE_AUTH_API_BASE_URL=http://localhost:18888   # 认证也走这台后端（它自己就签发本机用户）
VITE_WEB_BASE_URL=http://localhost:18888        # /device 授权页由这台后端承载
```

然后在登录窗里选"浏览器授权"，用上面 `register` 建的那个账号在那张页面里登录并确认。
之后应用带着的就是本机网关认得的 token —— 设备授权那三个口（`/api/auth/device`、
`/device/authorize`、`/device/token`）本机全都注册着，`GET /device` 实测 200。

⚠️ 这一套只解决**开发形态**。生产分发包的登录口与网关都是云端的，两边共用同一套签发——
"云端 token 打不进本机网关"不是要修的 bug，是两个形态本来就该分开的证据。
（真正还欠的是 L0-3：本机后端那句"Bearer 后面有东西就算登录"的开发态短路，桌面发布态不该再有。）

🪞 一条容易搞混的边界（实测）：**桌面后端**因为 Electron 写死了 `ENV: 'dev'`，鉴权是"存在即信任"，
任何 token 都落回同一个**镜像用户**（`local@local.dev`）——在这台后端面前，两个人就是一个人。
但**网关进程**必须按 `production` 起（`gateway + development` 是拒起的组合），它验的是真签名：
实测 alice 与 bob 两个 token 打过去，网关分别记成 `user=2` 和 `user=3`，乱写的 token 直接 401。
⇒ 所以"按人记账""按人限流"（清单里的 3d / 3e）住在网关侧，**本地双进程就测得出来**；
被抹平的只有挂在桌面后端 `current_user.id` 上的那批逻辑。

### 前端（桌面端）

```bash
cd frontend-electron
npm install
cp env.example .env
# Electron 拉起后端时是 `...process.env` 透传的（backend-manager.js:75-81），
# 所以在这个 shell 里导出网关地址就够了，不用改代码：
AINOVEL_GATEWAY_URL=http://127.0.0.1:18889 npm run dev   # 启动 Electron + HMR
```

---

## 项目结构

```
novelai/
├── backend/
│   └── app/
│       ├── langgraph_agent/       # Agent 循环、上下文压缩、规则引擎
│       │   ├── nodes/agent_node.py
│       │   ├── message_compactor.py
│       │   ├── context_assembler.py
│       │   └── writing_rule_engine.py
│       ├── tools/atomic/          # 8 个原子工具实现
│       ├── services/             # 业务服务（摘要、搜索、世界圣经、知识图谱）
│       ├── llm/                  # LLM 适配层、前缀缓存、响应净化、Token 追踪
│       └── api/endpoints/        # 30+ REST + WebSocket + SSE 端点
├── frontend-electron/            # Electron + React + TypeScript + TipTap 编辑器
├── docs/                         # 文档
└── ARCHITECTURE.md               # 深度技术架构分析（英文）
```

---

## 技术栈

| 组件 | 选型 |
|-----------|--------|
| Agent 框架 | LangGraph（2 节点图） |
| LLM | DeepSeek V4 (Pro / Flash), OpenAI GPT-4o |
| 后端 | Python 3.12+, FastAPI, uv |
| 检索 | 章节正文关键词全文匹配（无索引，不会与正文不同步） |
| 图数据库 | Kuzu（嵌入式） |
| 前端 | Electron 33, React 18, TypeScript, TipTap |
| 认证 | Casdoor OAuth2 + JWT |
| 支付 | 支付宝、微信支付、Stripe |
| 存储 | SQLite（桌面端）/ PostgreSQL（服务端）+ MinIO |

---

## 核心原则

- **最小化轮次数，而非工具调用数** — 每轮 = 一次 LLM API 调用 = 成本。每个工具调用是 LLM 的判断决策，不是预设指令
- **原子工具，而非 Agent** — 8 个工具足够。增加工具数量会提升 LLM 的选择成本，边际收益递减
- **数据优于推理** — L1 结构化提取让 LLM 读 300 tokens 的摘要，而非 3000 tokens 的原文
- **优雅失败** — 达到轮次上限？输出已完成的部分 + 询问用户是否继续。永远不给用户"处理超时"

---

## 参与贡献

欢迎贡献。请先开 issue 对齐范围，再提交 PR。

提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/) 规范：`type: 简述`，其中 `type` 取 `feat` / `fix` / `refactor` / `docs` / `chore` / `perf`。

---

## License

MIT License。详见 [LICENSE](LICENSE)。
