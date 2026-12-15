# 神作（NovelAI）

> **写到 50 章，AI 还记得第一章的伏笔。**
> 本地优先的 AI 网文创作桌面应用 —— 文稿不外传，模型 Key 自备，每一处改动都由你审过才留下。

[English](README.md) | 简体中文

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-blue.svg)](#桌面端)
[![Backend](https://img.shields.io/badge/backend-Python%203.12%20%2B%20FastAPI-3776AB.svg)](backend)
[![Frontend](https://img.shields.io/badge/frontend-Electron%20%2B%20React%20%2B%20TypeScript-61DAFB.svg)](frontend-electron)
[![Local-first](https://img.shields.io/badge/local--first-BYOK%20%C2%B7%20no%20cloud%20manuscripts-brightgreen.svg)](#为什么是神作)

---

## 为什么是神作

大多数写作工具把稿子放在云端，AI 停在“选中一段、续写一次”。神作反过来：

- **本地优先**：正文、设定、版本历史都留在你自己的电脑里（`~/.novelai` 下的普通文件 + 本地 SQLite），不经过任何我们的服务器。
- **自带模型 Key（BYOK）**：支持 DeepSeek、OpenAI 与任意 OpenAI 兼容端点。Key 只存在本机（`model_config.json`，权限 `0600`），应用直接连厂商，不经过中间服务器。
- **先读懂，再动笔**：Agent 先把整本书读成结构化记忆——人物、设定、矛盾、伏笔、大纲、章节索引——再开始起草和改稿。
- **每处改动都可审**：AI 对正文的修改以 diff / 变更记录呈现，逐处收下或退回；每次落盘都有版本快照，不怕改坏回不去。

---

## 功能

### Agent 案头：边写边问

- 单 Agent + 工具循环，WebSocket / SSE 流式输出，支持任务清单、子任务与后台作业
- 读写正文、检索章节、查询与编辑世界圣经、查询人物关系、结构分析、写作参考与检索工具
- 会话历史、事件溯源、Token 用量统计
- 模型接入即配即用：粘贴 Key 当场发一次真实验证，拒绝原因按档说人话

### 世界圣经：长篇不迷路

- **人物、设定、矛盾、伏笔** 集中管理；角色的关系与势力也可由 Agent 查询
- 书籍索引从正文提取候选条目，由你**采纳或忽略**；你对条目的采纳标记决定 Agent 能不能引用它
- **大纲画布**：场（卡片）、卷与段（泳道）、因果连线、标章、撤销重做、搜索、缩略图、快捷键与模板库
- **全书索引**：章节 L1 / LN 结构化摘要、覆盖率进度与缺口清单；派生层只可由正文重算，绝不反向污染正文
- 章节正文关键词检索，没有会与正文不同步的索引

### 正文编辑：像专业写作软件

- TipTap / ProseMirror 编辑器，多标签、多窗口、虚拟章节列表
- **变更账本**：AI 改过哪里、改了什么一目了然，支持逐处收下或退回
- **版本历史**：按来源标记的快照、版本对比与回退
- 外部编辑器改动检测与提示；保存基线校验（409）防止覆盖新稿
- 标点配对修复、命令面板、搜索替换、字数统计、主题切换

### 导入与续写

- 新建作品，或导入已有小说：分章预览确认后，自动重建人物状态、时间线、伏笔追踪等上下文，直接接着写

### 桌面端

- 跨平台桌面应用：Windows、macOS（Intel 与 Apple Silicon）、Linux
- 安装包内置本地后端（PyInstaller），应用内自动更新
- 可选账号登录：微信扫码或浏览器设备授权（用于圈子与许可）

### 圈子（可选）

- 应用内创作者社区：交流、反馈与建议

---

## 快速开始

### 下载安装

前往官网下载安装包：[https://www.cosvast.com](https://www.cosvast.com)

### 从源码运行

环境要求：Python 3.12+、Node.js 18+、pnpm 10+、[uv](https://github.com/astral-sh/uv)

```bash
pnpm setup    # 首次：安装桌面端依赖 + 同步后端虚拟环境
pnpm dev      # 启动 Vite + Electron + 本地后端
```

如果进程启动后没有弹出窗口，且立即以 `3221225477` 退出：这是受限环境（虚拟机 / 远程桌面 / 容器）里 Chromium sandbox 起不来，改用：

```bash
pnpm dev:nosandbox
```

也可以单独启动某一端：

```bash
pnpm dev:frontend   # 只起 Vite + Electron
pnpm dev:backend    # 只起后端（uvicorn --reload）
```

### 配置模型 Key

在应用首屏或右上角用户菜单点击「配置模型 key」，粘贴 Key 后会立即验证，无需重启。也可以手动编辑 `~/.novelai/model_config.json`（权限 `0600`）：

```json
{
  "version": 1,
  "providers": {
    "deepseek": { "api_key": "sk-your-key" }
  }
}
```

### 数据住在哪里

| 平台 | 默认目录 |
|---|---|
| macOS / Linux | `~/.novelai` |
| Windows | `%LOCALAPPDATA%\.novelai` |

可用环境变量 `AINOVEL_USER_DATA_DIR` 更改。模型 Key 单独保存在机器级配置中，不随作品目录导出或备份。

---

## 架构

```mermaid
flowchart LR
    UI["Electron 桌面端<br/>React + TypeScript + TipTap"] -->|HTTP / WebSocket / SSE<br/>127.0.0.1:18888| API["本地 FastAPI 后端<br/>Python 3.12"]
    API --> AGENT["单 Agent 工具循环<br/>任务清单 · 子任务 · 后台作业"]
    API --> DATA["世界圣经 · 大纲画布<br/>章节索引投影"]
    API --> LLM["LLM 客户端<br/>BYOK 直连厂商"]
    API --> STORE[("~/.novelai<br/>文稿文件 + SQLite")]
```

云端只承担可选账号、圈子与许可相关接口；**不保存正文，也不接触你的模型 Key**。

### 项目结构

```
novelai/
├── backend/                 # FastAPI + Agent 运行时 + 工具集
│   ├── app/langgraph_agent/ # 单 Agent 循环、上下文压缩、事件流
│   ├── app/tools/           # atomic / knowledge / web 工具
│   ├── app/services/        # 章节、世界圣经、索引、质量检查
│   └── app/api/endpoints/   # REST + WebSocket + SSE
├── frontend-electron/       # Electron + React + TypeScript + TipTap
├── docs/                    # 行为约定、创作场景、架构台账
├── scripts/                 # 构建、发布、门禁
└── ARCHITECTURE.md          # 架构与工程决策
```

### 技术栈

| 组件 | 选型 |
|---|---|
| 桌面端 | Electron 33、React 18、TypeScript、Vite、TipTap 2、Tailwind CSS、Zustand |
| 后端 | Python 3.12、FastAPI、SQLAlchemy、SQLite（本地）/ PostgreSQL（服务端账号） |
| Agent | 自研单 Agent 工具调用循环，WebSocket + SSE 流式输出 |
| 模型 | BYOK：DeepSeek、OpenAI、自定义 OpenAI 兼容端点 |
| 检索与索引 | 章节正文关键词检索 + 可重算的 L1 / LN 结构化投影 |
| 打包发布 | electron-builder + PyInstaller，GitHub Actions 多平台原生构建 |
| 认证 | 自建 JWT；微信开放平台扫码登录、RFC 8628 设备授权 |
| 许可 | MIT |

---

## 文档

- [创作场景与不变量](docs/creation-scenarios.md)
- [Agent 行为规则](docs/agent-rules.md)
- [大纲画布使用指南](docs/outline-canvas-guide.md)
- [数据住在哪里](docs/data-sources.md)
- [后端开发护栏](docs/backend-guardrails.md)
- [架构与工程决策](ARCHITECTURE.md)
- [上线清单](docs/launch-checklist.md)

---

## 参与贡献

欢迎提交 Issue 和 PR。请先开 Issue 对齐范围，再提交 PR。

提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)：`type: 简述`，`type` 取 `feat` / `fix` / `refactor` / `docs` / `chore` / `perf`。

提交前建议运行后端测试：

```bash
cd backend && .venv/bin/python -m pytest -q -rsf -p no:randomly
```

如果这个项目对你有帮助，欢迎给一个 Star。

---

## License

[MIT License](LICENSE)
