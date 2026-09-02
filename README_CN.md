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

### 后端

```bash
cd backend
uv sync
cp .env.example .env    # 填入你的 DEEPSEEK_API_KEY
./start-dev.sh           # 启动在 http://localhost:8000
```

### 前端（桌面端）

```bash
cd frontend-electron
npm install
cp env.example .env
npm run dev              # 启动 Electron + HMR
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
| 检索 | FAISS（L1 实体/事件向量）+ 章节正文关键词检索 |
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
