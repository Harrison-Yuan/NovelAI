# NovelAI

> AI 网文创作引擎。一个 LLM Agent + 8 个原子工具，解决中文网文写作场景中的上下文记忆、Token 成本、写作质量和模型不可靠四大工程难题。

**与多数网文编辑器的区别**：它们把稿子存在平台云端、AI 停在"选中一段、续写一次"；这里反过来——文稿与你自己的模型 key 只待在你机器上（不经过任何我们的服务器），而 AI 是一个先把你这本书逐章读成结构（事件、实体、冲突、伏笔）再动笔的本地 Agent，它对稿子的每一次改动都只是等你采纳的提案。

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

### 一键启动（推荐）

```bash
pnpm setup   # 首次：装桌面端依赖 + 同步后端虚拟环境
pnpm dev     # 后端 + Vite + Electron，Ctrl+C 一起停
```

如果命令跑起来但**没有弹出窗口**，且 Electron 进程立刻以 `3221225477` 退出：这是受限环境
（虚拟机 / 远程桌面 / 容器）里 Chromium sandbox 起不来，改用 `pnpm dev:nosandbox`。
普通桌面优先用 `pnpm dev`。

后端由 Electron 主进程拉起，与打包态走同一条启动路径；开发态已开 `--reload`，
改后端代码不用重启 Electron。需要单独调试时：

```bash
pnpm dev:frontend   # 只起前端，后端自己管
pnpm dev:backend    # 只起后端（uvicorn --reload）
```

### 后端（一个进程）

模型调用走 **BYOK**：你自己的 DeepSeek key，桌面后端直连厂商，**不经过任何我们的服务器**。
所以本地跑起来只有一个进程，也不需要第二个进程、不需要往 `backend/.env` 填任何 key。

```bash
cd backend
uv sync
cp .env.example .env      # 里面没有模型 key 这一项了——模型 key 不在这个文件里
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18888
```

模型 key 住在**机器级**的一份配置里（与作品库刻意不同命：导出、备份、分享作品都不会带上它）。
**填它的那一个输入框在界面上**——应用里点「配置模型 key」（第一屏那颗按钮，或右上角用户菜单里的设置），
粘进 key 就当场验一次真，不用重启、也不用碰任何文件：

```bash
# 它落在 ~/.novelai/model_config.json（权限 0600），但**不需要手写**。
# 只想用命令行看的话，它的形状是：
{
  "version": 1,
  "providers": {
    "deepseek": { "api_key": "sk-你的key" }
  }
}
```

> 手写也能生效（改完不用重启进程），但**优先走界面**：那个输入框会立刻发一次真请求，
> 把厂商的拒绝按档说成人话（key 被拒 / 余额不足 / 被限流 / 模型不认识 / 连不上 /
> 厂商没回话 / 本机还没存上——八档各说一句，合成一句"配置有误"会让人去查错的地方）。
> 判据与施工次序见 [docs/launch-checklist.md](docs/launch-checklist.md) 的 v3.0–v3.2 与 L0-2。

> **数据目录**（作品、数据库、日志）只认一个配置项：`AINOVEL_USER_DATA_DIR`
> （旧名 `USER_DATA_DIR` 仍然认）。不设时：macOS/Linux 是 `~/.novelai`，
> Windows 是 `%LOCALAPPDATA%\.novelai` —— **不用 `%APPDATA%`**：Roaming 在域策略、
> 漫游配置或安全软件下常被设成只读，建作品目录会直接报 `[WinError 5] 拒绝访问`。
> Windows 上首次启动会把旧目录 `%APPDATA%\.novelai` 原子改名到新位置；改不动
> （被占用/无权限）就继续用旧目录并打一行提示，不会留下半份数据。

验链路是否接通，看这一条就够了：

```bash
curl -s http://127.0.0.1:18888/api/models -H "Authorization: Bearer <access_token>"
# 期望 "availability": "ready" + 有 key 的 provider 下那几个别名。
# "unconfigured" + reason "no_model_key" = 上面那份文件还没写；
# reason "config_unreadable" = 写了但读不出来（JSON 坏了），这两句是刻意分开的。
```

`<access_token>` 从本机注册口拿（`ENV=development` 下桌面后端的鉴权是"存在即信任"，见 L0-3）：

```bash
curl -s -X POST http://127.0.0.1:18888/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@local.test","password":"dev-pass-123"}'   # 已注册过就改 /api/auth/login
```

> 旧版本这里教的"起一个 `AINOVEL_ROLE=gateway` 的进程 + 把 `VITE_AUTH_API_BASE_URL` 指回本机"
> 那一整套，随 2026-10-14 的决策①改判（平台出 key → BYOK）**作废**，代码里那条桌面走网关的腿也已删除。
> 一份 README 需要解释"为什么有两个进程"，本身就是路线错了的症状——这条记在清单 v3.0。

🪞 一条仍然成立的边界（实测）：**桌面后端**因为 Electron 写死了 `ENV: 'dev'`，鉴权是"存在即信任"，
任何 token 都落回同一个**镜像用户**（`local@local.dev`）——在这台后端面前，两个人就是一个人。
BYOK 之后这件事不再挡模型调用（出网要的是本机那份模型 key，与"这次运行是谁"无关），
但它仍挂在 L0-3 的账上：桌面发布态不该带着这句短路。

### 前端（桌面端）

```bash
# 在仓库根目录
pnpm setup                                   # 首次：pnpm install + uv sync
cp frontend-electron/env.example frontend-electron/.env
pnpm dev                                     # 启动 Electron + HMR（后端由 Electron 自己拉起）
```

只改前端、后端已在别处跑着时，用 `pnpm dev:frontend`。

---

## 打包与发布

产物只能在**目标平台本机**构建：后端是 PyInstaller 现场产出的，不能交叉编译。
所以多平台交付由 GitHub Actions 的**四台**原生 runner 完成（Windows、macOS 两个芯片、Linux），
本机只负责打当前平台的包或扣交付扳机。

```bash
# 本机打包当前平台（含发布门禁、后端可执行文件、前端构建、electron-builder）
pnpm package
pnpm package:clean        # 先清旧构建

# 触发多平台交付（产物传到 build.publish.url 指的那个下载源，不再发 GitHub Release）
# 1) 先改 frontend-electron/package.json 的 version 并提交（tag 名 = v<version>）
# 2) dry-run：只打印这次要交出去的内容
pnpm release -- --remote <github-mirror-url>
# 3) 真发：推单 commit 镜像 + 打 tag ⇒ 触发 .github/workflows/release.yml
pnpm release -- --remote <github-mirror-url> --push --release
```

说明：

- `pnpm package` / `pnpm release` 复用仓库里同一份 bash 脚本（CI 也跑它），Windows 上由
  `scripts/run-bash.mjs` 自动找 Git Bash。
- 发布脚本需要 `rsync`。Windows 上先装 MSYS2 与 rsync（`scripts/run-bash.mjs` 会自动识别）：
  `winget install --id MSYS2.MSYS2 -e`，然后 `C:\msys64\usr\bin\pacman.exe -S --needed rsync`。
  没装时脚本会在第一步直接说明，不会留下"推到一半"的状态。
- **2026-11-25 换了介质**：产物不再挂 GitHub 仓的 Release（私有仓那格存储到了上限），
  改传到匿名可读的对象存储（Cloudflare R2 + 自定义域）。地址的产地只有一个：
  `frontend-electron/package.json` 的 `build.publish`（它同时是应用内自动更新读的那个地址）。
  签名、公证与下载源的 secrets 见 [release.yml](.github/workflows/release.yml) 顶部说明。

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
