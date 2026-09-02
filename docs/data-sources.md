# 数据来源规范

> 版本：v3.2
> 更新时间：2026-08-29
> 路径权威定义分两处，不要混用：
> 项目级（`{project_path}/.novelai/**`，含 Agent 事件流）→ `app/services/summary/storage_config.py::StorageConfig`；
> 全局用户级（`{USER_DATA_DIR}/**`）→ `app/core/paths.py` + `app/core/settings.py::USER_DATA_DIR`。

## 核心原则

**作品数据 = 本地文件系统；账号与交易数据 = SQLite；Agent 行为 = 事件流**

不存在"向量库是唯一事实源"的设定：所有索引都是**可丢弃、可重建的派生数据**。
删除 `.novelai/indexes/` 后系统必须仍然能工作（退化为直接读原文）。

---

## 一、章节原文与身份（唯一事实源）

```
{project_path}/chapters/chapter_00001_开局.md     # chapter_<不可变编号>[_<标题投影>]
{project_path}/.novelai/chapters.json             # 顺序的唯一权威（数组位置即顺序）
```

一个事实只存一处：

| 事实 | 唯一权威 | 说明 |
|---|---|---|
| 身份 | `chapter_no`（正整数） | 创建即固定、删除永不复用，不随标题/顺序变化 |
| 顺序 | `chapters.json` 的数组位置 | 插章、挪章只改这里，不碰文件与编号 |
| 标题 | 该文件首行 `# 标题` | 不在任何索引里复制一份 |
| 文件名 | `f(chapter_no, 标题)` 派生投影 | 只为在访达里可读，永不当键，坏了用 `repair_chapter_projections` 重命名修复 |
| 规范标识 | `chapter_identity.format_id(chapter_no)` → `chapter_00035` | **所有下游工件都用它命名/当键** |

- 读写一律通过 `project_context.get_project_path()` 拼路径，禁止硬编码
- 访问门面：`app/novel_services/chapter_utils`（读）；底层 `app/services/chapter/`
  的 `chapter_identity` / `chapter_manifest` / `chapter_index`
- 门面不提供"登记/更新章节"的函数：派生数据读时现算，写一次就多一份会漂移的真相

## 二、L1 章节索引（派生，可选）

```
{project_path}/.novelai/indexes/l1_index/chapter_NNNNN.json
```

- 由 `extract_chapter_l1` 工具按需提取（一次 LLM 调用 + 5 个并行后处理步骤）
- 读取门面：`app/novel_services/data/l1_reader.py`
- 存储门面：`app/services/summary/l1_index_store.py`
- **不存在时直接读原文**；禁止因为 L1 缺失就编造摘要

## 三、Ln 递归聚合索引（派生，可选）

```
{project_path}/.novelai/indexes/ln_index/L2/*.json      # 剧情弧
{project_path}/.novelai/indexes/ln_index/L3/*.json      # 篇章
{project_path}/.novelai/indexes/ln_index/layers_summary.json
{project_path}/.novelai/indexes/ln_intermediate/        # 逐层聚合中间产物
```

构建器：`app/services/summary/ln_recursive_builder.py`

## 四、故事状态账本（长篇一致性）

```
{project_path}/.novelai/state/story_state.json
```

- 定义：`app/novel_services/data/story_state.py`
- **L1 一次提取、多处消费**：`updates_from_l1()` 把 L1 结构化数据折算为账本增量
- 写入工具 `update_story_state`，读取工具 `read_story_state`
- 章节保存后经 `schedule_auto_update()` 异步排队更新

## 五、章节版本与差分（R3）

```
{project_path}/.novelai/chapter_versions/
```

- 门面：`app/novel_services/data/chapter_version_manager.py`（`read_diff` 等）
- HTTP：`GET /api/project/chapter/version-diff`
- 工具：`read_chapter_version_diff`
- 前端：`frontend-electron/src/components/**/DiffViewer.tsx`

## 六、会话事件流（Agent 行为的唯一事实源，R1）

```
{project_path}/.novelai/agent/events/{session_id}.jsonl
```

append-only JSONL，实现见 `app/langgraph_agent/event_log.py::SessionEventLog`：

| 事件类型（`event_log.EventType`） | 写入方 |
|---------|--------|
| `session/created`、`session/end-seed`、`session/title` | ws_agent、会话 fork |
| `turn/start`、`turn/end`、`step/start`、`step/end` | agent_node |
| `user/message`、`assistant/message` | ws_agent → project_context |
| `llm/request`、`llm/response` | LLM 客户端层 |
| `tool/call`、`tool/result` | 工具执行层 |
| `goal/change` | goal 工具 |

体积控制：`llm/request` 单条消息、`tool/result`、`turn/end` 最终输出均截断
（阈值见 `event_log._LLM_REQUEST_MSG_MAX` 等），**对话消息不裁剪**。

派生视图（`conversation` / `conversation_history` / `trajectory` / `token_stats`
/ `session_meta`）全部由事件流计算，**不存在第二份消息表**。

访问方式：

```python
history = project_context.get_chat_history(session_id)
project_context.save_chat_message(session_id, message)
```

- 旧格式 `sessions/{session_id}.json` 仅作历史数据回退读取
- `save_chat_history_full` 已废弃（事件流不支持覆盖）
- SqliteCheckpointer 已退役，不再有 `checkpoints.db`

HTTP 出口都在 `app/api/endpoints/ws_agent_sessions.py`（前缀 `/api/ws-agent`）：
`GET /sessions/{id}/history`（派生对话）、`GET /sessions/{id}/events`（原始事件流）、
`POST /sessions/{id}/fork`（分叉）、`POST /sessions/{id}/cancel`、
`DELETE /sessions/{id}`（真删 `.jsonl`，会话执行中返回 409）。
**会话不可预先创建**：`.jsonl` 由首条事件产生，空会话不会出现在会话列表里。

## 七、环境变化通知（R2）

```
{project_path}/.novelai/agent/notices.jsonl        # append-only 变更通知
{project_path}/.novelai/agent/notices_cursor.json  # 已消费游标
```

- 生产者：`app/langgraph_agent/watch_service.py`（2s 轮询快照 diff → `fs/observed`）
- 消费：`app/langgraph_agent/notices.py`，在下一轮由 `agent_node._build_dynamic_context` 注入

## 八、后台任务

```
{project_path}/.novelai/agent/jobs/{job_id}.json
```

- 管理器：`app/services/background_tasks.py::BackgroundTaskManager`（重启后可恢复查询）
- HTTP：`app/api/endpoints/jobs.py`
- 工具：`submit_job` / `query_job`
- handler：`app/services/job_handlers.py`

## 九、Agent 产出物

```
{project_path}/.novelai/agent/results/      # 查询结果、草稿等卡片化产物
{project_path}/.novelai/tool_outputs/       # 工具大输出落盘
{project_path}/.novelai/agent/tasks/        # 任务目录
```

HTTP：`app/api/endpoints/agent_results.py`

## 十、能力包配置（E3）

```
{project_path}/.novelai/agent/skills.json
```

- 读写与注册：`app/tools/skills.py::SkillManager`
- 三个能力包：`core` / `knowledge` / `web`
- 决定哪些工具进入本轮 tool schema，消费方在
  `app/langgraph_agent/tool_schemas.py` 与 `tool_runner.py`

## 十一、向量索引（派生，可选，全局用户目录）

```
{USER_DATA_DIR}/index/faiss/                      # FAISS HNSW 索引（只有 L1 实体库这一份）
{USER_DATA_DIR}/index/faiss/l1_entities_<work>.{db,index}
```

- 常量定义：`app/core/paths.py::FAISS_INDEX_DIR` —— 这是该目录的唯一路径来源
- 实现：`app/services/search/l1_entity_vector_store.py` **直接复用上述常量**
  （以前它自己从 `USER_DATA_DIR` 重拼一遍，等于"常量指 A、实际写 B"的双线，已收敛）
- 文件按作品分片：分片键来自 `search_common.resolve_work_scope()`（`work_id`，
  缺失时退化为项目路径短哈希）。章节编号每部作品都从 1 开始，不分片会互相覆盖
- 消费工具：`search_entities_events`、`search`
- **索引不可用时降级**，不阻断主流程

> `paths.py` 现在只有 `FAISS_INDEX_DIR` / `LOG_DIR` / `PROJECTS_ROOT` 三个常量，且每个都有真实
> 消费者（守卫见 `tests/test_global_paths.py`）。原先并列的 `CHARACTER_INDEX_DIR` /
> `WORLDBUILDING_INDEX_DIR` / `RELATIONSHIP_INDEX_DIR` / `OUTLINE_INDEX_DIR` / `CACHE_DIR` /
> `EMBEDDING_CACHE_DIR` / `ANALYSIS_CACHE_DIR` 全仓零消费者，只在启动时凭空 mkdir 空目录，
> 已删除——角色、设定、大纲、索引一律落在作品自己的 `.novelai/` 下（见 §十三），
> 全局用户目录里不另建一套。

> 注意一：曾有第二套"整章正文 FAISS 向量索引"（`faiss_local_search.py` + `vector_reader.py`），
> 唯一写入方法 `add_or_update_content` 全仓零调用方 —— 索引永远是空的，读通道却注册成 agent 工具
> `search_chapters_semantic`，每次搜索都静默降级。两套都已删除；章节正文检索改成显式关键词匹配
> （`novel_services/query/chapter_search.py`，工具名 `search_chapters`）。
> 因此 `{USER_DATA_DIR}/index/faiss/vector_index.db` 若还在，是那次删除留下的孤儿文件，可直接删。
> 注意二：`app/services/search/bm25_search.py`（BM25 关键词检索）全仓零 importer，且默认落盘目录
> 写成进程相对路径 `./data/bm25`，跟着启动位置漂移 —— 已删除。章节正文检索只有
> `search_chapters`（关键词全文匹配）一条路，不再并存两套关键词检索。
> 因此 `rank-bm25` / `jieba` 两个依赖一并去掉（jieba 的唯一消费方就是 BM25 分词）。

## 十二、知识图谱（派生，可选）

```
{project_path}/.novelai/indexes/kuzu/       # KuzuDB 嵌入式图库
```

- 客户端：`app/services/knowledge_graph/kuzu_client.py`
- 写入方：`app/services/summary/unified_index_extractor.py`、`ln_recursive_builder.py`
- 图查询端点：`app/api/endpoints/graph_relationships.py`、`character_relationships.py`

## 十三、创作规划与配置（用户维护）

```
{project_path}/.novelai/creation/outline.json     # 创作大纲
{project_path}/.novelai/config/project.json       # 项目元数据（work_id 等）
{project_path}/.novelai/config/settings.json      # 项目设置
{project_path}/.novelai/outline/                  # 大纲结构
{project_path}/.novelai/characters/               # 人物设定
{project_path}/.novelai/worldbuilding.md          # 世界观汇总
{project_path}/.novelai/worldbuilding/            # 世界观分层结构
```

## 十四、SQLite（系统级）

```
{USER_DATA_DIR}/novelai.db
```

- 用途：用户账号、社区、支付订单等**应用级**数据
- 定义：`app/core/settings.py::DATABASE_URL` + SQLAlchemy 模型

### 不用于

- ❌ 章节内容存储
- ❌ 索引数据存储
- ❌ Agent 会话状态（已由事件流承载）

## 十五、运行日志（诊断产物）

```
{USER_DATA_DIR}/logs/app_{date}.log       # INFO，每天轮转、留 30 天、旧的压成 zip
{USER_DATA_DIR}/logs/error_{date}.log     # ERROR，100MB 轮转、留 90 天
{USER_DATA_DIR}/logs/import_{date}.log    # 导入链路 DEBUG，10MB 轮转、留 7 天
{USER_DATA_DIR}/logs/app_json_{date}.log  # 仅 production，serialize=True
```

- 目录常量：`app/core/paths.py::LOG_DIR`；唯一写入方 `app/core/logging_config.py::setup_logging`
- **不是事实源**：删掉不影响任何数据，Agent 行为的事实源是 §六 的会话事件流
- 以前 `logging_config` 自己写 `Path("logs")`（进程相对）：从哪儿启动就落在哪儿。
  实测后果是 `backend/logs/` 攒了 237 个文件 49MB——大头是每次跑测试都往里追加一份。
  该目录连同同样进程相对的 `backend/data/`（68MB，bm25 / faiss / cursor_index /
  kuzu_novel_graph 等已删模块的落盘残留）一并清掉了。
- 容器部署要显式设 `USER_DATA_DIR`（`docker/docker-compose.prod.yml` 里设成 `/app`，
  日志才落在挂载的 `/app/logs`）

---

## 重要规则

### ✅ 必须遵守

1. 读取任何作品数据前先确认项目已打开（`project_context.is_project_open()`）
2. 文件/索引不存在时返回明确错误（`not_found()` / `fail(..., ErrorCode.NOT_FOUND)`）
3. 派生数据缺失时降级，或提示重建，**绝不返回凭印象生成的内容**
4. 返回结果时如实填写 `grade`（`FRESH` / `CACHED` / `ESTIMATED` / `STALE` / `EMPTY`）
   标识数据新鲜度——`ToolResult` **没有** `source` 字段，来源信息放 `metadata`

### ❌ 绝对禁止

1. 编造数据
2. 硬编码项目路径或用户目录路径
3. 跨项目访问
4. 把索引当事实源（索引永远可删可重建）
