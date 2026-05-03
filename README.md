# 📚 NovelAI - AI 智能小说创作助手

**NovelAI** 是一款基于 AI 的智能小说创作辅助系统，采用 **LangGraph Agent** 架构实现类似 Cursor 的实时交互体验。系统通过 **Supervisor + Subagents** 的星形拓扑，为作者提供从创意构思、世界观设定、大纲规划到正文写作、文本润色的全流程 AI 辅助。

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
│                Agent Layer (LangGraph)                   │
│  ┌─────────────────────────────────────────────────┐    │
│  │              Supervisor (唯一大脑)               │    │
│  │  ┌──────────┐ ┌──────────┐ ┌────────────────┐  │    │
│  │  │LoreKeeper│ │Ghostwriter│ │   Architect   │  │    │
│  │  │ (知识查询)│ │  (创作)   │ │    (大纲)     │  │    │
│  │  └──────────┘ └──────────┘ └────────────────┘  │    │
│  │  ┌──────────┐ ┌──────────┐                      │    │
│  │  │ Polisher │ │IDE Editor│                      │    │
│  │  │  (润色)  │ │(文件操作)│                      │    │
│  │  └──────────┘ └──────────┘                      │    │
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
│                    Tool System (Harness)                  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │ Chapter  │ │  Search  │ │  Context │ │  External  │ │
│  │  Tools   │ │  Tools   │ │  Tools   │ │   Tools    │ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘ │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │ Quality  │ │Knowledge │ │WorldBible│ │    Meta    │ │
│  │  Tools   │ │  Tools   │ │  Tools   │ │   Tools    │ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────┘ │
└─────────────────────────────────────────────────────────┘
```

### 核心模块

#### 1. 📊 数据索引体系（Ln 层级架构）

```
L0: 原始文本 (chapters/*.md)
  ↓
L1: 章节索引 (.novelai/indexes/l1_index/*.json)
    - 事件、角色、关系、伏笔、冲突提取
  ↓
L2: 剧情弧 (.novelai/indexes/ln_index/L2/*.json)
    - ~10 章聚合摘要
  ↓
L3: 篇章 (.novelai/indexes/ln_index/L3/*.json)
  ↓
L4: 全局大纲 (.novelai/indexes/ln_index/L4/*.json)
```

- **L1 提取**: 对每个章节进行结构化信息提取（角色、事件、关系等）
- **Ln 递归构建**: 自底向上递归摘要，构建多层级剧情索引
- **向量索引**: 基于 FAISS 的语义向量索引，支持相似度搜索
- **全局索引**: 跨作品的全局信息索引和查询

#### 2. 🤖 LangGraph Agent 系统

基于 **Supervisor + Subagents** 星形拓扑的智能 Agent 架构：

| 组件 | 职责 |
|------|------|
| **Supervisor** | 唯一决策者，动态调度 Subagents，管理对话流程 |
| **LoreKeeper** | 知识管理专家，查询世界观、角色、设定等信息 |
| **Ghostwriter** | 剧情写作专家，负责正文创作和剧情推进 |
| **Architect** | 结构大纲专家，负责故事结构设计和章节规划 |
| **Polisher** | 风格润色专家，负责文本润色和一致性检查 |
| **IDE Editor** | 文件操作专家，负责章节文件读写和项目管理 |

**关键能力**:
- 实时 WebSocket 通信，流式输出（SSE 协议）
- 状态持久化（AsyncSqliteSaver Checkpoint），支持断点续传
- 智能上下文加载（分层按需、预算监控）
- 意图路由和变更检测
- 计划审批和人工审核节点
- 错误恢复和取消管理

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

#### 6. 🛠️ 工具体系（Harness）

基于注册表模式的工具调用基础设施：

| 工具分类 | 包含工具 |
|----------|----------|
| **章节工具** | 读写章节、生成内容、管理章节版本 |
| **搜索工具** | 语义搜索、精确搜索 |
| **上下文工具** | 上下文管理、Memory Bank、世界圣经查询 |
| **知识工具** | 图谱查询、L1/Ln 索引查询、LLM 问答 |
| **质量工具** | 一致性检查、内容质量评估 |
| **外部工具** | Code Interpreter、Web 搜索 |
| **元工具** | 工具发现、历史记录、输出管理 |
| **世界观工具** | 世界观信息查询 |

**支架能力**:
- **工具注册表**: 统一注册、分类管理和延迟加载
- **RBAC 权限**: 基于 Worker 角色的细粒度工具权限控制
- **自动 Schema**: 自动生成 OpenAI Function Calling Schema
- **执行追踪**: 工具调用链路追踪和性能统计
- **路径安全**: 沙盒路径校验，防止目录穿越攻击
- **结果压缩**: 自动压缩工具结果为 Markdown 摘要，减少 Token 消耗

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
| **质量检查** | 内容质量评估、迭代修复引擎 |
| **异步任务** | 后台任务调度（索引构建、导入等） |
| **LLM 服务** | DeepSeek / OpenAI / Qwen 多模型支持 |
| **Agent 记忆** | 会话记忆存储、摘要合并 |
| **分析服务** | 章节深度分析、分层内容分析、变更检测 |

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
│   │   ├── core/                    # 核心配置（设置、日志、异常）
│   │   ├── db/                      # 数据库会话和查询
│   │   ├── langgraph_agent/         # 🤖 LangGraph Agent 系统
│   │   │   ├── nodes/              # Agent 节点（Supervisor, Worker）
│   │   │   ├── subagents/          # 子图（Architect, Ghostwriter 等）
│   │   │   ├── sse/                # SSE 流式传输协议
│   │   │   └── ...                 # 上下文、状态、规划、缓存
│   │   ├── middlewares/             # 中间件（安全、认证、审计）
│   │   ├── services/               # 业务服务层
│   │   │   ├── summary/            # Ln 索引体系
│   │   │   ├── search/             # 搜索服务
│   │   │   ├── world_bible/        # 世界圣经
│   │   │   ├── knowledge_graph/    # 知识图谱
│   │   │   ├── chapter/            # 章节服务
│   │   │   ├── project/            # 项目管理
│   │   │   ├── creation/           # 创作辅助
│   │   │   ├── quality/            # 质量检查
│   │   │   └── novel_import/       # 小说导入
│   │   ├── tools/                  # � 工具体系（Harness）
│   │   │   ├── chapter/            # 章节工具
│   │   │   ├── search/             # 搜索工具
│   │   │   ├── context/            # 上下文工具
│   │   │   ├── knowledge/          # 知识工具
│   │   │   ├── quality/            # 质量工具
│   │   │   ├── meta/               # 元工具
│   │   │   └── external/           # 外部工具
│   │   ├── models/                 # 数据模型
│   │   ├── schemas/                # Pydantic 验证模式
│   │   ├── streaming/              # 流式通信协议
│   │   ├── payment/                # 支付系统
│   │   └── llm/                    # LLM 适配层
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

**最后更新**: 2026-05-03
