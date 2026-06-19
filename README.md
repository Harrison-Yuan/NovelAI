# 📚 NovelAI - AI 智能小说创作助手

**NovelAI** 是一款面向商业化网文写作的 AI 创作辅助系统。基于 **LangGraph 单核 Agent + 原子工具** 架构（v3），对标 Cursor/Claude Code 的交互模式，将网文写作 know-how 体系化注入 Agent 决策链路。

---

## 🛡️ 技术壁垒

### 1. 写作规则引擎（Writing Rule Engine）

将网文创作 know-how 沉淀为可插拔的规则 JSON 文件，按创作阶段、章节号、作品类型、情绪张力等级自动激活注入 System Prompt。新增规则只需新增一个 JSON 文件，不改代码。

**规则体系**：
- 黄金三章铁律（第 1-3 章强制激活）：触点→压抑→爽点三段式结构
- Show Don't Tell 描写规范：封杀抽象情绪词，强制感官映射，潜台词优先
- 情绪节奏控制：波浪式推进、张力值指南（1-10）、先抑后扬原则

### 2. 分层记忆与 Token 预算系统

对标 Cursor/Claude Code 的三阶流水线模式：
- **L1 工作台**：保留最近 4 轮工具交互，超出窗口滑出
- **L2 压缩池**：Flash LLM 蒸馏旧轮次为进度状态，压缩比 ~20:1
- **交接机制**：token 用量超过 85% 时断点存档→新实例接手
- **conversation_history L2 压缩**：历史对话也接压缩流水线，暴力裁剪 → LLM 蒸馏

### 3. 任务锚点与注意力保障（Lost in the Middle 防护）

三层保障防止 LLM 在长工具循环中遗忘原始任务：
- **① 周期性锚点**：每 4 轮工具调用注入 `🎯 当前任务` 锚点消息（~30 tokens）
- **② 中断恢复锚点**：用户 `ask_user` 审批后重新锚定原始任务
- **③ 优先级标记**：user_input 独立为最后一条消息 + `🔴 当前指令（最高优先级）` 标记 + 历史段边界隔离

### 4. L1 结构化提取与数据飞轮

一章文本 → 一次 LLM 调用 → 事件图谱 + 实体关系 + 冲突体系 + 伏笔追踪：
- **原子单元格式**：tree_data（索引树层）+ graph_data（知识图谱层）+ chunk_map（原文层）
- **并行 fan-out**：5 个后处理步骤（Ln 向量/L1 实体向量/角色状态/KuzuDB/WB 风格）`asyncio.gather` 并行
- **Write-last 语义**：所有副作用成功后 L1 才落盘，零脏数据
- **按需提取工具**：`extract_chapter_l1` 工具化，Agent 发现缺失时可自主触发提取

### 5. Prompt Caching 经济模型

针对 DeepSeek 前缀缓存优化的消息构建：
- System Prompt 静态部分作为缓存锚点（命中后成本为 10%）
- 动态上下文与用户输入分离，不破坏前缀匹配
- 工具 Schema 预计算复用

---

## 🏗️ 项目架构

```
novelai/
├── backend/                 # 🖥️ 后端服务（Python + FastAPI + LangGraph）
├── frontend-electron/       # 🖼️ 桌面端应用（Electron + React + TypeScript）
├── docs/                    # 📚 项目文档
└── debug_tools/             # 🔧 调试工具
```

---

## 🖥️ 后端服务 (`backend/`)

### 技术栈

| 组件 | 技术选型 |
|------|----------|
| 框架 | FastAPI + Uvicorn |
| 语言 | Python 3.12+ |
| 包管理 | uv（高性能 Python 包管理器） |
| 数据库 | PostgreSQL / SQLite（桌面端） |
| ORM | SQLAlchemy + Alembic |
| Agent | LangGraph + LangChain |
| LLM | DeepSeek / OpenAI GPT-4o |
| 向量搜索 | FAISS + BM25 混合搜索 |
| 图数据库 | Kuzu（嵌入式） |
| 对象存储 | MinIO / 本地文件系统 |
| 认证 | Casdoor OAuth2 + JWT |

### 架构分层

```
┌─────────────────────────────────────────────────────────┐
│                     API Layer (FastAPI)                   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐  │
│  │ REST API │ │WebSocket │ │   SSE    │ │   OAuth    │  │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘  │
├─────────────────────────────────────────────────────────┤
│                   Middleware Layer                       │
│  ┌──────────────┐ ┌──────────────┐ ┌────────────────┐   │
│  │   Security   │ │    Auth      │ │  Response      │   │
│  │  Middleware  │ │  Middleware  │ │  Formatter     │   │
│  └──────────────┘ └──────────────┘ └────────────────┘   │
│  ┌──────────────┐ ┌──────────────┐                       │
│  │    Audit     │ │    CORS      │                       │
│  │  Middleware  │ │  Middleware  │                       │
│  └──────────────┘ └──────────────┘                       │
├─────────────────────────────────────────────────────────┤
│                Agent Layer (LangGraph v3)                  │
│  ┌─────────────────────────────────────────────────┐    │
│  │         单核 Agent (agent_node)                   │    │
│  │  ┌──────────────────────────────────────────┐  │    │
│  │  │  LLM (DeepSeek) + 工具使用循环 (≤20轮)    │  │    │
│  │  │  • 自主决策调用工具                       │  │    │
│  │  │  • ask_user → LangGraph interrupt()      │  │    │
│  │  │  • 周期性任务锚点 + 三层优先级保障        │  │    │
│  │  └──────────────────────────────────────────┘  │    │
│  │  ┌──────────────────────────────────────────┐  │    │
│  │  │  规则引擎: WritingRuleEngine             │  │    │
│  │  │  上下文: 分层注入 (L0-L3)              │  │    │
│  │  │  压缩: L2蒸馏 + 交接机制              │  │    │
│  │  └──────────────────────────────────────────┘  │    │
│  └─────────────────────────────────────────────────┘    │
├─────────────────────────────────────────────────────────┤
│                    Service Layer                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │  Project │ │  Search  │ │  World   │ │ Knowledge  │ │
│  │  Manager │ │  Service │ │  Bible   │ │   Graph    │ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘ │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │ Chapter  │ │ Summary  │ │  Novel   │ │  Quality   │ │
│  │ Service  │ │  Index   │ │  Import  │ │  Checker   │ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘ │
├─────────────────────────────────────────────────────────┤
│                     Data Layer                           │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │PostgreSQL│ │  SQLite  │ │  Local   │ │   Kuzu     │ │
│  │ / SQLite │ │Checkpoint│ │  Files   │ │Graph DB    │ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘ │
│  ┌──────────┐ ┌──────────┐                               │
│  │  FAISS   │ │  MinIO/  │                               │
│  │  Vector  │ │  LocalFS │                               │
│  └──────────┘ └──────────┘                               │
├─────────────────────────────────────────────────────────┤
│                    Tool System (8 原子工具)                │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌──────────┐ ┌──────┐ │
│  │  glob  │ │  grep  │ │  read  │ │  write   │ │search│ │
│  └────────┘ └────────┘ └────────┘ └──────────┘ └──────┘ │
│  ┌───────────────────┐ ┌──────────────┐                  │
│  │  extract_l1      │ │   ask_user   │                  │
│  │  (按需L1提取)     │ │  (人工确认)   │                  │
│  └───────────────────┘ └──────────────┘                  │
└─────────────────────────────────────────────────────────┘
```

### 核心模块

#### 1. 📊 数据索引体系（Ln 层级架构）
```

- **L1 提取**: 对每个章节进行结构化信息提取（角色、事件、关系等）
- **Ln 递归构建**: 自底向上递归摘要，构建多层级剧情索引
- **向量索引**: 基于 FAISS 的语义向量索引，支持相似度搜索
- **全局索引**: 跨作品的全局信息索引和查询

#### 2. 🤖 LangGraph Agent 系统（v3）

单核 Agent + 工具使用循环架构，对标 Cursor/Claude Code 的交互模式：

| 特性 | 说明 |
|------|------|
| **架构** | `START → agent_node (LLM + 工具循环) → END`，2 节点 |
| **LLM** | DeepSeek，自主决策调用工具 |
| **工具** | 8 个原子工具：glob / grep / read_file / write_file / search / extract_chapter_l1 / ask_user |
| **人机协作** | ask_user → LangGraph `interrupt()` 暂停等待用户确认 |
| **写作规则** | WritingRuleEngine 按 phase/chapter/genre/tension 自动激活注入 |
| **注意力保障** | 周期性任务锚点 + 三层优先级标记（排序/标记/隔离） |
| **Token 预算** | L1 滑出 + L2 Flash LLM 蒸馏 + 交接断点续传 |
| **状态持久化** | AsyncSqliteSaver Checkpoint，支持中断恢复 |
| **流式输出** | SSE 协议实时推送，WebSocket 管理会话 |

**v3 vs v2 对比**：

| | v2 (已废弃) | v3 |
|------|----------|-----|
| 节点数 | 11 (Supervisor + 5 Worker + intent_router + ...) | 2 (START + agent_node) |
| 工具数 | ~40 | 8 |
| 决策方式 | Supervisor 硬编码调度 | LLM 自主决策 |
| 维护成本 | 高（11 个节点各自的 prompt/state/校验） | 低（单一 prompt 构建器） |

#### 3. 🌍 世界圣经（World Bible）

基于**文件系统存储**的结构化创作数据管理：

| 模块 | 内容 |
|------|------|
| **角色** | 角色属性、背景故事、关系网络 |
| **冲突** | 矛盾冲突定义、发展阶段、影响范围 |
| **伏笔** | 伏笔设置、回收状态、关联章节 |
| **世界观** | 世界规则、势力分布、地理设定 |
| **大纲** | 卷纲、章纲、剧情线规划 |

#### 4. 🔗 知识图谱

基于 **Kuzu 嵌入式图数据库**的知识图谱系统：

- **实体提取**: 从章节文本中自动提取实体和关系
- **园丁 Agent**: 自动维护图数据质量（冲突消解、孤岛清理）
- **关系图谱**: 角色关系可视化展示
- **图谱查询**: 支持多跳关系查询

#### 5. 🔍 搜索系统

多策略混合搜索引擎：

| 搜索方式 | 技术 | 用途 |
|----------|------|------|
| 向量搜索 | FAISS | 语义相似度搜索 |
| 关键词搜索 | BM25 | 精确关键词匹配 |
| 混合搜索 | 向量 + BM25 | 综合排名搜索 |
| 全文搜索 | 正则 + 索引 | 精确文本定位 |

#### 6. 🛠️ 工具体系（8 原子工具）

对标 Cursor 的原子化工具设计，每个工具单一职责：

| 工具 | 用途 | LLM 可见 |
|------|------|----------|
| `read_file` | 读取 L1 索引 / Ln 摘要 / 章节 / 大纲 | ✅ OpenAI Schema |
| `glob` | 列出文件（不知道精确路径时用） | ✅ |
| `grep` | 文本搜索 | ✅ |
| `write_file` | 写入/编辑章节文件 | ✅ |
| `search` | 语义搜索（角色/事件/世界观） | ✅ |
| `extract_chapter_l1` | 按需提取章节 L1 结构化摘要 | ✅ |
| `ask_user` | 请求用户确认 → LangGraph interrupt() | ✅ |

**基础设施**:
- **工具注册表**: 统一注册、自动扫描加载（`@tool` 装饰器）
- **自动 Schema**: 自动生成 OpenAI Function Calling Schema
- **结果截断**: 工具结果 >4000 字符时保留头尾，中间截断

#### 7. 🛡️ 中间件体系

| 中间件 | 功能 |
|--------|------|
| **SecurityMiddleware** | SQL 注入检测、XSS 防护、可疑请求拦截 |
| **AuthMiddleware** | JWT 令牌验证、身份认证 |
| **AuditMiddleware** | 操作审计日志记录 |
| **ResponseFormatter** | 统一响应格式标准化（成功/错误） |
| **ResourceOwnership** | 资源所有权验证 |
| **CORS** | 跨域请求控制 |

#### 8. 🔐 认证系统

双模式认证体系：

| 模式 | 适用场景 |
|------|----------|
| **Casdoor OAuth2** | 云端服务（GitHub/微信 OAuth） |
| **JWT 本地认证** | 桌面端离线模式 |
| **Auth Proxy** | 认证服务代理转发 |

#### 9. 💳 支付系统

统一支付抽象层：

| 支付方式 | 集成状态 |
|----------|----------|
| 支付宝 | ✅ 已集成 |
| 微信支付 | ✅ 已集成 |
| Stripe | ✅ 已集成 |

#### 10. 其他服务模块

| 模块 | 功能 |
|------|------|
| **项目管理** | 本地项目创建、打开、文件管理 |
| **章节服务** | 章节增删改查、版本管理、字数统计 |
| **小说导入** | TXT/EPUB 导入、章节拆分、格式化 |
| **异步任务** | 后台任务调度（索引构建、导入等） |
| **LLM 服务** | DeepSeek / OpenAI / Qwen 多模型支持 |
| **Agent 记忆** | 会话记忆存储、摘要合并、L2 压缩

### API 端点概览

| 路由前缀 | 功能模块 |
|----------|----------|
| `/api/ws-agent` | WebSocket Agent 实时交互 |
| `/api/users` | 用户管理 + Auth Proxy |
| `/api/works` | 作品管理 |
| `/api/works-simple` | 作品简要信息 |
| `/api/project` | 项目管理（文件系统） |
| `/api/characters` | 世界圣经 - 角色管理 |
| `/api/conflicts` | 世界圣经 - 冲突管理 |
| `/api/foreshadowing` | 世界圣经 - 伏笔管理 |
| `/api/worldbuilding` | 世界圣经 - 世界观管理 |
| `/api/outline` | 世界圣经 - 大纲管理 |
| `/api/search` | 搜索服务 |
| `/api/name-generator` | 名称生成器 |
| `/api/conflict-systems` | 冲突系统管理 |
| `/api/graph-relationships` | 图谱关系查询 |
| `/api/graph-maintenance` | 图谱维护 |
| `/api/global-index` | 全局索引查询 |
| `/api/global-index-sse` | 索引进度 SSE 推送 |
| `/api/settings` | 设置管理 |
| `/api/tasks` | 任务管理 |
| `/api/artifacts` | Artifact 审批 |
| `/api/payment` | 支付管理 |
| `/api/storage` | 对象存储 |
| `/api/import` | 小说导入 |
| `/api/filesystem` | 文件系统操作 |
| `/api/oauth` | Casdoor OAuth2 |
| `/api/deepseek` | DeepSeek 代理 |
| `/api/agent-results` | Agent 结果文件链接 |

### 基础设施

**桌面端（零依赖）**:
- 数据库: SQLite（嵌入式）
- 对象存储: 本地文件系统
- 向量搜索: FAISS（嵌入式）
- 图数据库: Kuzu（嵌入式）
- 缓存: 内存缓存

**服务端**:
- 数据库: PostgreSQL 15
- 对象存储: MinIO
- 缓存: Redis
- 搜索: Elasticsearch + Qdrant（可选）

---

## 🖼️ 前端应用 (`frontend-electron/`)

### 技术栈

| 组件 | 技术选型 |
|------|----------|
| 应用框架 | Electron 33.x |
| UI 框架 | React 18.x + TypeScript |
| 构建工具 | Vite 5.x |
| 编辑器 | TipTap 2.x（基于 ProseMirror） |
| 状态管理 | Zustand |
| UI 组件 | Tailwind CSS + Shadcn UI |
| 图标 | Lucide React |
| HTTP | Axios |
| 图形 | G6 (AntV) / D3.js / ReactFlow |

### 功能模块

| 模块 | 组件 | 功能 |
|------|------|------|
| **编辑器** | NovelEditor, EditorToolbar, EditorSettings | 富文本编辑、Markdown 支持、字数统计 |
| **AI 对话** | ChatPanel, ResultCard, TaskList | 与 Agent 实时对话、任务进度展示 |
| **角色管理** | CharacterPanel, CharacterEditPanel | 角色创建、编辑、关系图谱 |
| **冲突管理** | ConflictPanel, ConflictTimeline | 矛盾冲突定义、时间线展示 |
| **伏笔管理** | ForeshadowingPanel, ForeshadowingEditor | 伏笔设置、追踪、回收 |
| **大纲管理** | OutlinePanel, VolumeEditor, MindMapView | 卷纲、章纲、思维导图 |
| **世界观** | WorldbuildingPanel, PowerSystemEditor | 世界观设定、力量体系 |
| **关系图谱** | RelationshipGraphDialog, PlotSwimlaneView | 角色关系图、剧情泳道图 |
| **设置** | SettingPanel, SettingEditPanel | 应用设置、编辑器偏好 |
| **作品管理** | Dashboard, CreateWorkDialog | 作品列表、新建/导入作品 |
| **项目管理** | Sidebar, TabBar, EditorTabs | 项目文件树、多标签页 |
| **Agent 交互** | AgentMessageCard, ExecutionStepsViewer | Agent 消息展示、执行步骤查看 |
| **认证** | LoginDialog, WeChatLoginDialog | 登录、微信扫码登录 |

### 状态管理（Zustand Stores）

| Store | 职责 |
|-------|------|
| novel.store | 作品、章节、当前视图状态 |
| auth.store | 认证状态、令牌管理 |
| chat.store | 对话消息、会话管理 |
| editor.store | 编辑器内容、编辑状态 |
| editorSettings.store | 编辑器偏好设置 |
| entities.store | 实体（角色、冲突等）缓存 |
| ui.store | UI 视图模式、折叠状态 |
| sse.store | SSE 事件流连接状态 |
| toast.store | 消息通知 |
| indexProgress.store | 索引构建进度 |
| operation-history.store | 操作历史记录 |

### 桌面端能力

| 能力 | 实现 |
|------|------|
| 原生窗口 | Electron BrowserWindow |
| 后端管理 | 开发模式手动启动，生产模式自动启动 |
| 本地文件系统 | IPC 桥接 + 后端 API |
| 快捷键 | Command/Ctrl + R 刷新, Cmd+Shift+I 开发者工具 |
| 证书处理 | 开发模式忽略过期证书（auth.cosvast.com） |

---

## 🚀 快速开始

### 环境要求

- Python 3.12+
- Node.js 18+
- uv（Python 包管理器）
- Docker（可选，仅服务端模式需要）

### 后端启动

```bash
cd backend

# 安装依赖
uv sync

# 桌面端模式（零依赖，使用 SQLite + 本地文件）
./start-dev.sh
```

### 前端启动

```bash
cd frontend-electron

# 安装依赖
npm install

# 配置环境变量
cp env.example .env

# 开发模式启动
npm run dev
```

### 服务端部署

```bash
cd backend

# 启动基础设施（PostgreSQL + MinIO + Redis）
docker compose -f docker/docker-compose.local.yml up -d

# 启动后端
./start-dev.sh
```

---

## 🧪 测试

```bash
# 运行自动化测试脚本
./test_fixes.sh

# 后端测试
cd backend
uv run pytest

# 前端 lint
cd frontend-electron
npm run lint
```

---

## � 项目结构详解

```
novelai/
├── backend/                          # 🖥️ 后端服务
│   ├── app/
│   │   ├── api/endpoints/           # API 端点（30+ 路由模块）
│   │   ├── core/                    # 核心配置（设置、日志、异常、LLM配置）
│   │   ├── db/                      # 数据库会话和查询
│   │   ├── langgraph_agent/         # 🤖 LangGraph Agent 系统（v3 单核）
│   │   │   ├── nodes/              # Agent 节点（agent_node）
│   │   │   ├── sse/                # SSE 流式传输协议
│   │   │   ├── writing_rule_engine.py  # 写作规则引擎
│   │   │   ├── context_assembler.py    # 上下文组装器
│   │   │   ├── prompt_builder.py       # Prompt 构建器
│   │   │   ├── message_compactor.py    # L1/L2 压缩 + 交接机制
│   │   │   │── state.py / graph.py     # 状态定义 / 图定义
│   │   │   └── ...
│   │   ├── middlewares/             # 中间件（安全、认证、审计）
│   │   ├── services/               # 业务服务层
│   │   │   ├── summary/            # L1/Ln 索引体系
│   │   │   ├── search/             # 搜索服务（FAISS + BM25）
│   │   │   ├── world_bible/        # 世界圣经
│   │   │   ├── knowledge_graph/    # 知识图谱（Kuzu）
│   │   │   ├── chapter/            # 章节服务
│   │   │   ├── project/            # 项目管理
│   │   │   └── novel_import/       # 小说导入
│   │   ├── tools/                  # 🛠️ 工具体系（8 原子工具）
│   │   │   ├── atomic/            # 原子工具（read/write/glob/grep/search/ask_user）
│   │   │   ├── knowledge/         # 知识工具（l1_tools/extract_chapter_l1）
│   │   │   ├── registry.py        # 工具注册表
│   │   │   └── loader.py          # 自动扫描加载器
│   │   ├── data/                   # 静态数据
│   │   │   └── writing_rules/     # 写作规则 JSON 文件
│   │   ├── models/                 # 数据模型
│   │   ├── schemas/                # Pydantic 验证模式
│   │   ├── streaming/              # 流式通信协议
│   │   ├── payment/                # 支付系统
│   │   └── llm/                    # LLM 适配层（DeepSeek + Prompt Cache）
│   ├── docker/                     # Docker 部署配置
│   ├── alembic/                    # 数据库迁移
│   ├── memory-bank/                # 架构记忆库
│   └── scripts/                    # 工具脚本
│
├── frontend-electron/               # 🖼️ 桌面端应用
│   ├── electron/                   # Electron 主进程
│   ├── src/
│   │   ├── api/                    # API 客户端（20+ 模块）
│   │   ├── components/             # UI 组件
│   │   │   ├── agent/             # Agent 交互组件
│   │   │   ├── character/         # 角色管理组件
│   │   │   ├── chat/              # 对话组件
│   │   │   ├── conflict/          # 冲突管理组件
│   │   │   ├── editor/            # 编辑器组件
│   │   │   ├── layout/            # 布局组件
│   │   │   ├── outline/           # 大纲组件
│   │   │   ├── relationship/      # 关系图谱组件
│   │   │   └── worldbuilding/     # 世界观组件
│   │   ├── stores/                 # Zustand 状态管理
│   │   ├── pages/                  # 页面组件
│   │   ├── hooks/                  # 自定义 Hooks
│   │   ├── types/                  # TypeScript 类型
│   │   └── utils/                  # 工具函数
│   └── ...config files
│
├── docs/                           # 📚 项目文档
│   ├── backend/                    # 后端架构文档
│   └── ...
└── debug_tools/                    # 🔧 调试工具
```

---

## 🔧 Harness（支架能力）总结

工具体系作为系统的核心支架基础设施，提供以下关键能力：

| 能力 | 说明 |
|------|------|
| **统一注册表** | `ToolRegistry` 单例，支持分类管理和延迟加载 |
| **权限控制** | 基于 `WorkerRole` 的 RBAC，每个 Worker 只能调用授权工具 |
| **Schema 生成** | 自动为每个工具生成 OpenAI Function Calling Schema |
| **安全沙盒** | 路径安全校验（`Path.resolve()`），防止目录穿越 |
| **结果压缩** | 自动将工具结果压缩为 Markdown 摘要，减少 Token 消耗 |
| **执行追踪** | 工具调用链路追踪，支持性能统计和调试 |
| **错误处理** | 统一的 `ToolResult` 包装，支持成功/失败状态 |
| **任务编排** | 工具结果中的 `extractable_values` 支持任务依赖链 |

中间件体系提供系统级支架能力：

| 能力 | 说明 |
|------|------|
| **安全防护** | SQL 注入检测、XSS 防护、可疑 User-Agent 拦截 |
| **统一响应** | 标准化 API 响应格式（success/code/message/data） |
| **异常处理** | 统一异常捕获和友好错误提示 |
| **操作审计** | 用户操作全量审计日志记录 |
| **资源验证** | 资源所有权验证，防止越权访问 |

---

## 📄 许可证

MIT License

---

**最后更新**: 2026-06-20
