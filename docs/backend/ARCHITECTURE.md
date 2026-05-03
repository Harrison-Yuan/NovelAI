# NovelAI 后端架构文档

> 基于最新代码，最后更新: 2026-05-03

---

## 1. 总览

NovelAI 是一个**本地桌面应用**，为长篇小说作者提供 AI 辅助创作能力。
采用 **Electron + Python** 双进程架构，后端基于 **FastAPI + LangGraph**。

```
┌────────────────────────────────────────────┐
│                Electron (UI)               │
│     React + TipTap + G6 + Zustand          │
└──────────────────┬─────────────────────────┘
                   │ HTTP / WebSocket / SSE
┌──────────────────▼─────────────────────────┐
│           Python FastAPI 后端               │
│                 端口: 8888                  │
│  ┌──────────────────────────────────────┐  │
│  │         API 层 (endpoints/)          │  │
│  └──────────────┬───────────────────────┘  │
│  ┌──────────────▼───────────────────────┐  │
│  │       Agent 系统 (langgraph_agent/)   │  │
│  │   Supervisor + 5 Subagents            │  │
│  └──────────────┬───────────────────────┘  │
│  ┌──────────────▼───────────────────────┐  │
│  │         服务层 (services/)            │  │
│  └──────────────┬───────────────────────┘  │
│  ┌──────────────▼───────────────────────┐  │
│  │    数据层 (KùzuDB + FAISS + SQLite)  │  │
│  └──────────────────────────────────────┘  │
└────────────────────────────────────────────┘
```

---

## 2. 进程架构

| 层 | 技术栈 | 职责 |
|---|--------|------|
| **前端** | Electron 33 + React 18 + TypeScript + Vite 5 | UI渲染、编辑器、图谱可视化、用户交互 |
| **后端** | Python 3.12 + FastAPI + LangGraph | AI代理、数据提取、检索、文件IO |
| **通信** | HTTP REST + WebSocket + SSE | 同步/异步/流式数据推送 |

---

## 3. API 层

### 3.1 路由注册（router.py）

```
/api/ws-agent              WebSocket Agent 实时交互（核心入口）
/api/users/*               用户管理 + Auth Proxy（转发到 auth-service:8887）
/api/works/*               作品管理（数据库）
/api/works-simple/*        作品简要信息（数据库）
/api/project/*             项目文件系统管理
/api/characters/*           世界圣经 - 角色（文件存储）
/api/conflicts/*            世界圣经 - 矛盾（文件存储）
/api/foreshadowing/*        世界圣经 - 伏笔（文件存储）
/api/worldbuilding/*        世界圣经 - 世界观（文件存储）
/api/outline/*              世界圣经 - 大纲（文件存储）
/api/search/*               搜索服务
/api/name-generator/*        名称生成器
/api/conflict-systems/*     冲突系统
/api/graph-relationships/*   图谱关系查询
/api/graph-maintenance/*     图谱维护
/api/global-index/*         全局索引查询
/api/global-index-sse/*     索引进度 SSE 推送
/api/settings/*             设置管理
/api/tasks/*                任务管理（异步任务状态追踪）
/api/artifacts/*            Artifact 审批（创作计划审阅）
/api/payment/*              支付（支付宝/微信/Stripe）
/api/storage/*              对象存储
/api/import/*               小说导入（TXT/EPUB）
/api/filesystem/*           文件系统操作
/api/oauth/*                Casdoor OAuth2 登录
/api/deepseek/*             DeepSeek 代理
/api/agent-results/*        Agent 结果文件链接
```

### 3.2 中间件栈

| 中间件 | 文件 | 职责 |
|--------|------|------|
| CORS | `main.py` | 跨域处理 |
| RequestBody | `main.py` | 解析请求体到 `request.state.body` |
| Security | `middlewares/security_middleware.py` | 安全头、速率限制 |
| Audit | `middlewares/audit_middleware.py` | 操作审计日志 |
| Auth | `middlewares/auth_middleware.py` | Token 验证 |
| ResourceOwnership | `middlewares/resource_ownership.py` | 资源归属校验 |
| ResponseFormatter | `middlewares/response_formatter.py` | 统一响应格式 |

---

## 4. Agent 系统 - Supervisor 架构

### 4.1 拓扑结构

```
                        ┌─────────────┐
         用户输入 ──────▶│intent_router│────── 简单查询 ──▶ output
                        └──────┬──────┘
                               │ 复杂创作
                        ┌──────▼──────┐
                        │ supervisor  │◀───────────────────────┐
                        │  (唯一大脑)  │                         │
                        └──┬──┬──┬──┬─┘                         │
                  ┌────────┘  │  │  └──────────┐                │
                  ▼           ▼  ▼              ▼               │
          ┌──────────┐ ┌──────────┐ ┌──────────────┐           │
          │lore_keeper│ │ghostwriter│ │  architect   │  polisher │
          │ (ReAct)  │ │(Reflect) │ │(Linear Chain)│(Linear)  │
          └────┬─────┘ └────┬─────┘ └──────┬───────┘ ───┬─────┘
               │            │              │               │
               └────────────┴──────────────┴───────────────┘
                                    │ ① 回到 supervisor
                                    │ ② ghostwriter 细纲 → human_review
                          ┌─────────▼────────┐
                          │   human_review    │
                          │ (审核 暂停/继续)  │
                          └────────┬─────────┘
                                   │ approved
                          ┌────────▼────────┐
                          │   ide_editor     │ → applier → output
                          │ (纯Python 写入)  │
                          └─────────────────┘
```

### 4.2 节点职责

| 图层 | 节点 | 代码位置 | 职责 |
|------|------|----------|------|
| 入口 | `intent_router` | `nodes/intent_router_node.py` | 分析用户意图，分流到 chat/query/creation |
| 核心 | `supervisor` | `nodes/supervisor_node.py` | LLM 驱动的动态任务分解与 Worker 调度 |
| | `sub_lore_keeper` | `subagents/lore_keeper/` | 知识检索（包装器→主图调用子图） |
| | `sub_ghostwriter` | `subagents/ghostwriter/` | 内容生成（包装器→主图调用子图） |
| | `sub_architect` | `subagents/architect/` | 结构设计（包装器→主图调用子图） |
| | `sub_polisher` | `subagents/polisher/` | 文风润色（包装器→主图调用子图） |
| | `sub_ide_editor` | `subagents/ide_editor/` | 文件写入（包装器→主图调用子图） |
| 交互 | `human_review` | `nodes/human_review_node.py` | 中断执行，等待用户审批 |
| | `applier` | `nodes/applier_node.py` | 纯 SSE 推送，告知前端写入完成 |
| 输出 | `output` | `nodes/output_node.py` | 格式化最终输出 |

### 4.3 路由逻辑

| 路由点 | 决策者 | 可能的下一节点 |
|--------|--------|---------------|
| `intent_router` → | 规则引擎 `get_next_node` | `output` / `sub_lore_keeper` / `supervisor` |
| `supervisor` → | LLM `route_supervisor` | 5 个 Worker / `output` / `human_review` |
| `sub_ghostwriter` → | 规则引擎 `route_after_ghostwriter` | `human_review` (细纲未审) / `supervisor` |
| `human_review` → | 规则引擎 `route_after_human_review` | `sub_ide_editor` (通过) / `supervisor` (拒绝) |
| 其他 Worker → | 固定边 | `supervisor` |

### 4.4 状态管理

**三层状态分层**（`langgraph_agent/state.py`）：

| 层级 | 类型 | 持久化 | 内容 |
|------|------|:---:|------|
| L0 | `EphemeralState` | ❌ | 流式缓冲、当前思考过程、临时工具状态 |
| L1+L2 | `CoreState` | ✅ Checkpoint | 会话状态 + 任务元数据（合并） |
| L3 | `HistoricalState` | ✅ 独立存储 | 历史会话记录，供回溯分析 |

**主图到子图的数据传递**：通过 `scratchpad` 字段：

| 子图 | 主图字段 | 传递方向 |
|------|----------|----------|
| LoreKeeper | `core.lore_scratchpad` | 主→子: instruction、context / 子→主: final_result |
| Architect | `core.architect_scratchpad` | 主→子: instruction + lore_context / 子→主: final_result |
| Ghostwriter | `core.draft_scratchpad` | 主→子: instruction + lore_context + outline / 子→主: final_result |
| Polisher | `core.polisher_scratchpad` | 主→子: instruction + original_text / 子→主: final_result |
| IDEEditor | `core.ide_editor_scratchpad` | 主→子: content + chapter_id + project_path / 子→主: result |

**Checkpoint 持久化**：使用 `AsyncSqliteSaver`，非 Docker 环境基于 `langgraph-checkpoint-sqlite`。

---

## 5. 五个子图详解

### 5.1 LoreKeeper — 知识检索专家

- **模式**: ReAct（Reasoning + Acting）
- **拓扑**: `plan → execute_tool → observe → (needs_more?) → plan ↩ / output`
- **职责**: 接收 Supervisor 的查询指令，调用工具检索知识图谱/向量库/章节数据
- **工具调用**: plan 节点让 LLM 输出 JSON 调用计划，execute_tool 节点执行工具，observe 节点解析结果
- **硬限制**: `max_tool_calls=9`（3轮×3步）

### 5.2 Ghostwriter — 剧情写作专家

- **模式**: Reflection（反思迭代）
- **拓扑**: `draft → critic → (score ≥ 85?) → output / refine → critic ↩`
- **职责**: 根据大纲+角色设定生成正文/细纲，critic 做 5 维度评分，不合格则 refine 修正
- **Critic 评分维度**: 大纲覆盖率、逻辑一致性、人物还原度、文风一致性、阅读钩子密度
- **缓存优化**: 使用 `prompt_cache_utils.build_messages_for_deepseek()` 分离静态规则与动态上下文
- **内容类型**: 支持 `outline`（细纲）和 `draft`（正文）两种模式

### 5.3 Architect — 结构设计专家

- **模式**: Linear Chain
- **拓扑**: `analyze → design → END`
- **职责**: 分析创作需求，生成结构化的 Beat Sheet / 大纲

### 5.4 Polisher — 文风润色专家

- **模式**: Linear Chain
- **拓扑**: `analyze_style → rewrite → END`
- **职责**: 分析原文风格特征，按要求改写润色

### 5.5 IDEEditor — 文件写入执行层

- **模式**: Pure Python（不调用 LLM）
- **拓扑**: `plan_edit → execute_write → verify_write → output`
- **职责**: 接收已定稿的纯文本内容+目标章节元数据，写入磁盘，自闭环错误恢复
- **安全**: 通过 `_safe_chapter_path` 做沙盒路径校验

---

## 6. 上下文预填充系统（Context Pre-filler）

**代码位置**: `langgraph_agent/subagents/context_prefiller.py`

在子图调用前，根据 `scenario` 自动并发查询所有所需上下文：

| 上下文类别 | 查询内容 | 用途 |
|-----------|---------|------|
| `novel_outline` | 全文大纲架构 | 续写时了解全局走向 |
| `latest_chapter_tail` | 上一章结尾段落 | 续写衔接 |
| `current_chapter_l1` | 当前章节 L1 摘要 | 定位上下文 |
| `character_states` | 角色当前状态 | 保持角色一致性 |
| `active_conflicts` | 活跃矛盾 | 保持剧情连贯 |
| `world_settings` | 世界设定 | 设定一致性 |
| `character_relationships` | 角色关系网 | 关系网络 |
| `prev_chapters_l1` | 前文 L1 摘要 | 前情回顾 |
| `plot_events` | 伏笔/事件 | 伏笔追踪 |

**优先级排序**: `novel_outline` > `latest_chapter_tail` > ... > `current_chapter_content`（越靠前越关键，限 token 时优先保留）

**缓存**: 相同参数的查询结果缓存 30 秒。

---

## 7. 服务层

### 7.1 World Bible（世界圣经）

**代码位置**: `services/world_bible/`

| 组件 | 文件 | 职责 |
|------|------|------|
| 数据模型 | `models.py` | Character, Conflict, Foreshadowing, Worldbuilding, Outline |
| 文件存储 | `storage.py` | JSON 文件读写 |
| 管理器 | `manager.py` | CRUD 操作 + 项目上下文管理 |
| 同步服务 | `sync_service.py` | 用户手动 ⇄ L1 自动提取的双向同步 |
| L1 提取存储 | `l1_extracted_storage.py` | L1 自动提取结果的分文件存储 |
| 向量化 | `vectorizer.py` | 世界圣经内容的向量化索引 |

**存储方式**: 基于文件系统（JSON），每个小说项目有独立的 World Bible。

**数据来源优先级**: 用户手动创建（高） > L1 自动提取（低）

### 7.2 知识图谱

**代码位置**: `services/knowledge_graph/`

| 组件 | 文件 | 职责 |
|------|------|------|
| 图数据库客户端 | `kuzu_client.py` | KùzuDB 读写操作 |
| 工具函数 | `kuzu_utils.py` | 图谱查询/写入辅助 |
| 提取模型 | `extraction_models.py` | LLM 提取结果的数据模型 |
| 提取 Prompt | `comprehensive_extraction_prompt.py` | 完整的提取 Prompt 模板 |
| Gardener Agent | `gardener_agent.py` | 图谱维护智能体 |
| Gardener 调度 | `gardener_scheduler.py` | 定期维护任务调度 |

**Schema**: Person / Location / Event / Item / Concept 节点，INTERACT / LOCATED_AT / NEXT / CAUSED / PARTICIPATED 关系边。

### 7.3 搜索服务

**代码位置**: `services/search/`

| 组件 | 职责 |
|------|------|
| `BM25SearchService` | 关键词搜索 |
| `OpenAIEmbeddingService` | 文本嵌入 |
| `FAISSLocalSearch` | FAISS 向量相似搜索 |
| `HybridSearchService` | BM25 + 向量混合搜索 |

### 7.4 其他服务

| 服务 | 文件 | 职责 |
|------|------|------|
| 项目管理 | `services/project/project_manager.py` | 本地项目创建、打开、文件管理 |
| 文件系统 | `services/filesystem/project_manager.py` | 文件系统级项目管理 |
| 章节管理 | `services/chapter/chapter_registry.py` | 章节索引与同步 |
| 小说导入 | `services/novel_import/` | TXT/EPUB 导入、拆分、格式化 |
| 全局索引 | `services/summary/global_index_builder.py` | L1/L2/L3 多级摘要索引 |
| 质量检查 | `services/quality/` | 内容质量评估、迭代修复 |
| Agent 记忆 | `services/agent_memory/` | 会话记忆存储、摘要合并 |
| 支付 | `services/unified_payment.py` | 统一支付（支付宝/微信/Stripe） |
| 任务管理 | `services/task/task_manager.py` | 异步任务调度与状态追踪 |

---

## 8. 工具系统

**代码位置**: `tools/`

### 8.1 架构

- **自动扫描加载**（`loader.py`）：递归扫描 `tools/` 目录，识别 `@tool` 装饰器函数
- **注册表**（`registry.py`）：`ToolRegistry` 单例，支持按分类/Worker 过滤
- **权限控制**（`permissions.py`）：基于角色的工具访问控制
- **执行追踪**（`tracing.py`）：工具调用的次数/耗时统计

### 8.2 工具分类

| 分类 | 目录 | 典型工具 |
|------|------|---------|
| **chapter** | `tools/chapter/` | 章节读取、章节生成、编辑操作 |
| **context** | `tools/context/` | 上下文查询、World Bible 查询、Memory Bank |
| **knowledge** | `tools/knowledge/` | 图谱查询、L1 查询、语义搜索、LLM问答 |
| **external** | `tools/external/` | 网络搜索、代码解释器 |
| **meta** | `tools/meta/` | 发现工具列表、历史会话、输出控制 |
| **quality** | `tools/quality/` | 一致性检查 |
| **search** | `tools/search/` | 精确搜索、语义搜索 |
| **worldbuilding** | `tools/worldbuilding/` | 世界观设定查询 |

---

## 9. LLM 层

**代码位置**: `llm/`

| 组件 | 文件 | 职责 |
|------|------|------|
| 抽象基类 | `base.py` | `LLMProvider`, `Message`, `LLMResponse`, `ToolCall` |
| 工厂 | `factory.py` | `get_llm_provider(model)` — 获取缓存实例 |
| DeepSeek | `deepseek.py` | DeepSeek API 适配 |
| OpenAI | `openai.py` | OpenAI API 适配 |
| 配置 | `core/llm_config.py` | 模型配置（API Key、Base URL、参数） |

**支持的模型**: `deepseek`（默认）, `gpt-4o`, `gpt-4`, `gpt-3.5-turbo`

**Prompt 缓存优化**（`llm/prompt_cache_utils.py`）：
- `build_messages_for_deepseek()`: 分离静态 system message 和动态 user message
- 静态规则块注册（`register_static_block`）：内容变更时输出警告

---

## 10. 流式传输

**代码位置**: `langgraph_agent/sse/`

基于 LangGraph `astream_events` API，实现分层可观测性：

| 层级 | 事件类型 | 内容 | 前端展示 |
|------|---------|------|---------|
| L0 | `stream` / `artifact` | AI 生成内容、最终产物 | 主内容区 |
| L1 | `status` / `metadata` | 状态变更、token 用量、耗时 | 底部折叠栏 |
| L2 | `thought` / `log` | 思考过程、工具调用 | 可选展开 |
| L3 | `debug` | 调试信息 | 开发模式 |

**核心组件**: `SSEEventMapper`（LangGraph事件→业务事件映射）+ `SSEStreamService`（asyncio.Queue 架构）

**通信方式**: Server-Sent Events (SSE)，通过 `/api/ws-agent/*` 端点。

---

## 11. 数据层总结

| 存储引擎 | 用途 | 数据内容 |
|----------|------|---------|
| **SQLite** | 用户/作品元数据 | User, Work, 会话记录, 支付订单 |
| **KùzuDB** | 时序图谱 | Person, Location, Event, 关系边(带时间区间) |
| **FAISS** | 文风向量 | 角色对话片段, 场景描写, 风格参考 |
| **文件系统** | World Bible | 角色/矛盾/伏笔/世界观/大纲 JSON |
| **文件系统** | 章节内容 | 各章节 .txt/.md 文本文件 |
| **AsyncSqliteSaver** | Checkpoint | LangGraph 状态图持久化 |

---
