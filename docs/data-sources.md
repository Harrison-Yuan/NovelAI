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

### 作品住在哪里（唯一根）

```
{PROJECTS_ROOT}/<work_id>/          # app/core/paths.py::PROJECTS_ROOT，默认 ~/.novelai/projects
{PROJECTS_ROOT}/<work_id>/chapters/
{PROJECTS_ROOT}/<work_id>/.novelai/
```

一部作品在系统里只有**一个位置**。三个入口落盘时目录名一律用 `work_id`；
存量作品若目录名还是作品名（早期 `/create`、`/import-txt` 把作品名当目录名），
只要位置在根内就照常可用——**位置是唯一性的判据，目录名不是**，因此不做改名迁移。
下文所有 `{project_path}` 都指这里。

进系统只有三个入口，且三者同规则落盘：

| 入口 | 端点 | 是否搬进根 |
|---|---|---|
| 新建 | `POST /api/project/create` | 直接建在根下 |
| 导入 txt | `POST /api/project/import-txt` | 建在根下 |
| **入库** | `POST /api/project/ingest` | 校验是作品 → `shutil.move` 进根并改名 `work_id` → 改掉 `user_local_projects` 里的旧路径 |

- `POST /api/project/open` **不注册库外目录**：路径合法但不在根下 → 400 并指向 `/ingest`。
  它只做"打开一部已在库内的作品"这一件事。
- `GET /api/project/root` 存在的唯一理由：让目录选择框开在根里（前端 `projectApi.getProjectsRoot()`）。
  以前列表读绑定表、选择框读系统默认位置，同一个用户"下拉里 3 部、框里 2 部"。
- 判定"是不是作品"用 `ProjectManager.is_novelai_project()`（看 `.novelai/config/project.json` 在不在），
  别再拼第二份路径判据；该函数**无副作用**（链路上的 `StorageConfig.get_*_dir(..., create=False)`）。
- `user_local_projects.project_path` 是**绑定关系**（哪部作品属于哪个用户），不是位置的第二权威：
  路径改了要同步改它（`_relocate_bindings`），留着指老路径的行会被 `/list` 静默过滤。
- **前端不许持久化作品路径**。清单的唯一来源是 `/list`：`localStorage['novel.workPaths']`
  只是"/list 打不通时的离线快照"，`/list 成功一次就整表覆盖它，结果里绝不并回它`；
  `lastOpenedProjectPath` 只活在本窗口内存里（localStorage 在同一应用的所有窗口间共享，
  落盘等于让 A 窗口替 B 窗口决定后端当前作品）。
  反面教材就是那次"项目目录不存在: …/迷踪谍影txt下载"：绑定表里早就没有这部书，
  是客户端那份永不过期的副本去打的 `/open`。
- **目录树只 eager 建两个根**：`chapters/` 与 `.novelai/`（`ProjectManager.STANDARD_DIRS`）。
  其余目录由各自的 owner（`StorageConfig.get_xxx_dir`）现取现建。
  这张表曾有 15 项、其中 10 项全仓无写入方，等于每建一部作品就凭空 mkdir 十个空壳；
  空壳的真正代价是**让 `.novelai/` 看起来像一套数据源**，于是有人进去翻，翻到的却是死文件。
  守卫：`tests/test_project_structure.py`（新加目录必须有一个"确实被人调用"的 getter）。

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
- **新建章节只有一个入口**：`ChapterStore.create()`（HTTP `POST /projects/chapters/create`、
  agent 工具 `create_chapter` 都是它的薄封装）。发号、按标题投影文件名、进顺序表，三件事一起做
- **`write_file` / `edit_file` 有闸门**（`file_tools._chapter_write_gate`）：`chapters/` 下
  `chapter_*.md` 若①解析不出合法编号，或②要凭空写一章未登记的编号 → 拒写并报错。
  曾经它静默接受 `chapter_00000.md`（编号从 1 起）并回报成功，那篇 3299 字的正文因此对
  列表/检索/L1/图谱永久隐身。这类文件由 `ChapterIndex.problems()["unresolved"]` 报出，
  打开作品时在日志里给一次（不静默，也不按请求刷屏）

## 二、L1 章节索引（派生，可选）

```
{project_path}/.novelai/indexes/l1_index/chapter_NNNNN.json
```

- 由 `extract_chapter_l1` 工具按需提取（一次 LLM 调用 + 5 个并行后处理步骤）
- 读取门面：`app/novel_services/data/l1_reader.py`
- 存储门面：`app/services/summary/l1_index_store.py`
- 下游消费：故事状态账本（§四）、圣经候选聚合（§十三）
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
{project_path}/.novelai/chapter_versions/{chapter_id}/
    manifest.json     # 版本元数据（版本号 / 时间 / 来源 / 快照文件名）
    vNNN_时间戳.md     # 全量快照 —— 这里落盘的**只有快照**
```

- **差异不落盘**：diff 是两份快照的派生值，`read_diff()` 读时现算。
  存第二份事实就迟早和真相打架（历史上的 `.patch` 截断 4000 字符、生成失败静默吞掉、
  FIFO 淘汰基准后失真——三处都是这么坏的）
- `read_diff(chapter_id, version)` → `{diff, version, from_version, reason, stats}`；
  `reason ∈ initial | baseline_missing | unchanged`（`None` 才表示确有差异）
- `diff_against(chapter_id, version, content)` → 某一版 vs 手上这份正文（未成版的改动）
- 门面：`app/novel_services/data/chapter_version_manager.py`
- HTTP：`GET /api/project/chapter/version-diff`、`POST /api/project/chapter/diff-vs-content`
- 工具：`read_chapter_version_diff`（Agent 侧审计自己改了什么；系统提示词点名引导）
- 前端：`components/editor/DiffViewer.tsx` ← `VersionHistoryBar.tsx`（状态栏常驻入口）
- 读路径无写副作用：查询不存在的章节不会在版本库里留下目录

## 六、会话事件流（Agent 行为的唯一事实源，R1）

```
{project_path}/.novelai/agent/events/{session_id}.jsonl
```

append-only JSONL，实现见 `app/langgraph_agent/event_log.py::SessionEventLog`：

| 事件类型（`event_log.EventType`） | 写入方 |
|---------|--------|
| `session/created`、`session/end-seed`、`session/title` | ws_agent、会话 fork |
| `turn/start`、`turn/end` | agent_node |
| `user/message` | ws_agent（"这句话到达过"只有传输层知道） |
| `assistant/message` | agent_node 收尾时（答案的产生者写自己的答案） |
| `assistant/attempt` | agent_node（一轮里模型说的与想的，**不进**跨轮上下文） |
| `llm/request`、`llm/response` | LLM 客户端层 |
| `tool/call`、`tool/result` | 工具注册表（`call` 记在**派发时刻**） |
| `subagent/spawn` | `run_subagent_once`（派发那一刻就有，不等子跑完） |
| `goal/change` | goal 工具 |
| `notice` | `push_notice` / `push_error`（给作者看的系统话术） |

（`step/start` / `step/end` 与写入方 `record_step` 已整条删除：新写入方早已不存在，
而唯一读它们的历史会话也已清空 ⇒ 零读者。见 `transcript-projection.md` §10.6 改判 / §10.17。）

体积控制：`llm/request` 单条消息、`tool/result`、`turn/end` 最终输出均截断
（阈值见 `event_log._LLM_REQUEST_MSG_MAX` 等），**对话消息不裁剪**。

派生视图只有三个：`conversation`（跨轮上下文与 `/chat/history` 的唯一来源）、
`session_meta`（会话清单）、`trajectory`（`scripts/analyze_trajectory.py` 的分析入口）。
**不存在第二份消息表**。曾有 `conversation_history` / `token_stats` / `tool_calls`
三个视图，各自与一份现役实现重复而无人读，随本轮清理删除（理由见
`event_log.py` 的"派生视图"注释与 `tests/test_event_log.py`）。

访问方式：

```python
history = project_context.get_chat_history(session_id)
project_context.save_chat_message(session_id, message)
```

- 旧格式 `sessions/{session_id}.json` **连回退读取都没有**：`get_chat_history()` 只读事件流，
  读不到就是空对话。盘上那批残留（17 个文件）已随历史会话清空，
  `scripts/clean_old_sessions.py`（它的整个前提是"统一成那个格式"）同时删除，
  `scripts/migrate_storage.py` 里"把 `chat_history/` 搬进 `agent/sessions/`"那一步也去掉 ——
  搬进一个没人读的目录只会让下一轮以为它还有用
- `save_chat_history_full` 已废弃（事件流不支持覆盖）
- SqliteCheckpointer 已退役，不再有 `checkpoints.db`（那张 `agent_checkpoints` 表里的
  4 行孤儿已删）

HTTP 出口都在 `app/api/endpoints/ws_agent_sessions.py`（前缀 `/api/ws-agent`）：
`GET /sessions/{id}/history`（派生对话）、`GET /sessions/{id}/events`（原始事件流）、
`POST /sessions/{id}/fork`（分叉）、`POST /sessions/{id}/cancel`、
`DELETE /sessions/{id}`（真删 `.jsonl`，会话执行中返回 409）。
**会话不可预先创建**：`.jsonl` 由首条事件产生，空会话不会出现在会话列表里。
因此**会话 id 也只由后端发**（`event_log.new_session_id`，`/chat` 收到不带号的请求时调用）：
前端那句"新对话"表达成 `currentSessionId = null`，真号随第一帧带回再采纳。
前端自己造号会坏两次 —— 造完立刻读投影必然 404（文件还不存在），
而毫秒粒度的号在同毫秒开两个窗口时会让两条对话写进同一个 `.jsonl`。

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
{project_path}/.novelai/tool_outputs/       # 超长工具输出的全文缓存（模型侧，非用户数据）
{project_path}/.novelai/agent/tasks/        # 任务目录
```

> `agent/results/`（"查询结果、草稿等卡片化产物" + `index.json`）与它的两个只读端点
> `app/api/endpoints/agent_results.py` 已整体删除：唯一写入方
> `app/langgraph_agent/result_materializer.py::materialize()` 全仓零调用，
> 于是端点永远返回 404 / 空列表（GET 本身还会把空目录建出来），前端也从没调过。
> 这与 §八里那条"索引永远是空的"的检索链是同一个病灶。
> **老会话盘上可能还留着 `.novelai/agent/results/` 目录**：现在没有任何代码读它，可直接删。

### `tool_outputs/` —— 超长工具输出的落盘缓存

写入方：`app/langgraph_agent/message_compactor.py::bound_tool_result`（在 `agent_node`
把 tool 消息追加进链之前调用）。一条工具结果超过 `TOOL_RESULT_INLINE_CHARS = 20000` 字符时，
进历史的是头尾 + 一句"本次输出全文已存到 …"，全文写在这里，模型可以用
`read_file(".novelai/tool_outputs/xxx.txt", offset, limit)` 续读中间那段。

- 文件名 `YYYYmmdd-HHMMSS_<工具名>_<8位随机>.txt`。时间戳打头 ⇒ 字典序即时间序，清理不必逐个 stat。
- **只留最近 40 份**（`_SPILL_KEEP_FILES`），每次写入后就地 GC；超过 2MB 的结果不写盘（`_SPILL_MAX_BYTES`）。
- 落盘失败**不会**把成功的工具调用变成 error，只退回普通头尾截断。
- `read_file` 自己的结果一律不落盘（它本来就能分页，落盘会造 read → spill → read 循环）。
- 它在 `.novelai/` 下 ⇒ `glob` / `grep` 检索不到（判据 `file_tools._is_visible`）。这是有意的：
  这份文本是**作品内容的副本**，被当成内容检索到就等于同一份东西喂两遍，还会污染"正文里有几处"的计数。
- 这里只放**模型下一轮要读回**的东西。"给人看的成果卡片"是另一件事，那条链已删除（见本节开头）。
- 删掉整个目录不影响任何功能：里面只有模型下一轮就要忘掉的东西。

> 这个条目在本文件里躺了很久，但**从来没有一个写入方** —— 实测 `~/.novelai/projects/宇宙文明/.novelai/`
> 下没有 `tool_outputs/`。一个只在文档里存在的落盘位置比没有这个位置更糟：它让人以为
> "超长工具结果已经处理过了"。现在它真的有写入方了，2026-09-04 在真实作品上端到端验过：
> 60057 字符 → 收口后 19630，落盘 106761 字节与原文逐字相等，`read_file` 从第 21 行读回被截掉的记号，
> `glob **/*` 7 个可见文件里不含它，`grep` 拿它独有的句子搜是 0 命中而拿正文里的句子搜是 2 命中。

## 十、能力包配置（E3）

```
{project_path}/.novelai/agent/skills.json
```

- 读写与注册：`app/tools/skills.py::SkillManager`
- 三个能力包：`core` / `knowledge` / `web`
- 决定哪些工具进入本轮 tool schema，消费方在
  `app/langgraph_agent/tool_schemas.py` 与 `tool_runner.py`

## 十一、检索（无索引，逐章扫正文）

**当前系统里没有任何检索索引**，唯一的检索是关键词全文匹配：

```
GET/工具 search_chapters(query, limit)
  → app/novel_services/query/chapter_search.py
  → 逐章 ChapterIndex 定位 + 读正文 + 子串匹配（命中处 ±60 字作为 snippet）
```

- 无常驻产物、无预热、无缓存：删不掉什么，也不会与正文不同步
- 结果带 `chapter_id` / `chapter_no` / `order` / `title`，模型可直接回传给
  `read_file` / `extract_chapter_l1`
- 没有相关度分数：子串匹配不排序，就不摆一个像排过序的 `score`
- 查询规范化只有一处：`app/services/search/search_common.py::normalize_query`
- **`limit` 是"凑够就停手"，不是"只扫前 limit 章"**：服务层因此回一个 `truncated`，
  含义是**还有章节没被打开过**（不是"还有章节命中"）。它只能由扫描者给出 —— 调用方拿
  `len(results) == limit` 猜不出来：全书 12 章只命中 1 章时 `limit=3` 也满足这个式子，
  而那一趟其实翻完了整本书。`truncated=True` 时结果头部会写
  "后面的章节没有翻开过……不是全书的完整命中数"。
- `limit < 1` 直接拒绝。旧行为是 `limit=0` 让循环在第一章节上 break、返回空列表，
  然后原样走进那条"没有任何一章的正文包含「q」"——对着明明都写着那个词的书说一句
  斩钉截铁的假话。`grep` 的 `max_matches` 同理由（0 会让它在第一条命中上就停手，
  却返回 1 条 + `success=True`）。

> 曾经有三条检索索引，全部静默失效，现已摘除（教训写进
> `docs/backend-guardrails.md` §已退役组件）：
>
> 1. **整章正文 FAISS 向量索引**（`faiss_local_search.py` + `vector_reader.py`）：
>    唯一写入方法 `add_or_update_content` 全仓零调用方 —— 索引永远是空的，读通道却注册成
>    agent 工具 `search_chapters_semantic`，每次搜索都静默降级。
> 2. **BM25 关键词检索**（`bm25_search.py`）：零 importer，且默认落盘目录写成进程相对路径
>    `./data/bm25`，跟着启动位置漂移。`rank-bm25` / `jieba` 依赖随之去掉。
> 3. **L1 实体/事件向量库**（`l1_entity_vector_store.py` + `embedding_service.py` +
>    `openai_embedding_service.py` + 工具 `search_entities_events`）：**有**写入方
>    （提取器每章都调），但喂进去的是 `atomic_unit`，而索引函数读的是顶层
>    `events/entities/relations` —— 键根本不存在，`added` 恒为 0、`_save_all()` 永不触发。
>    实测旁证：`{USER_DATA_DIR}/index/faiss/` 下只有旧命名的 `l1_entities.db`，
>    从未出现过按作品分片的 `l1_entities_<work>.db`。
>    `faiss-cpu` 依赖、`OPENAI_EMBEDDING_*` / `EMBEDDING_PROVIDER` 配置一并删除。
>
> 三条的共性问题不是"没接线"，而是**没人验证过它写进去的数据能被读出来**。
> 重新引入任何索引的前提：先有一条"写入 → 读回 → 命中"的测试。

> `paths.py` 现在只有 `LOG_DIR` / `PROJECTS_ROOT` / `MIGRATION_BACKUP_ROOT` 三个常量，
> 且每个都有真实消费者
> （守卫见 `tests/test_global_paths.py`）。原先并列的 `FAISS_INDEX_DIR` /
> `CHARACTER_INDEX_DIR` / `WORLDBUILDING_INDEX_DIR` / `RELATIONSHIP_INDEX_DIR` /
> `OUTLINE_INDEX_DIR` / `CACHE_DIR` / `EMBEDDING_CACHE_DIR` / `ANALYSIS_CACHE_DIR`
> 全仓零消费者或随所属模块一起消失，只在启动时凭空 mkdir 空目录。
> 角色、设定、大纲、索引一律落在作品自己的 `.novelai/` 下（见 §十四），
> 全局用户目录里不另建一套。
> 若 `{USER_DATA_DIR}/index/` 还留着（`faiss/`、`bm25/` 等），是这些删除留下的孤儿，可直接删。
>
> 作品内部同样有这类孤儿。实测 `~/.novelai/projects/宇宙文明/.novelai/` 下：
>
> | 目录 | 状态 | 为什么还在 |
> |---|---|---|
> | `registry/chapter_registry.json` | 唯一有内容的一个 | `ChapterRegistry` 已退役，运行时**零读取方**（只有一次性迁移工具 `chapter_migrate.py` 认它，用来还原作者手排的顺序）。它里面照样写着 title / word_count / file_path，**长得极像权威注册表**——一本已经迁完的作品留着它，只会让人以为"界面和注册表对不上"（实测就误来过一次） |
> | `characters/`、`worldbuilding/`、`outline/`、`assets/`、`exports/`、`backups/`、`cache/`、`chat_history/`、`indexes/l1_atomic_units/`、`indexes/l2_arcs/` | 全空 | 所属模块已删或从未存在；它们是 `STANDARD_DIRS` 当年凭空 mkdir 的壳，现在已从那张表里删掉（新作品不再长出） |
>
> `indexes/ln_index/`、`indexes/l2_errors/` **不在此列**：Ln 聚合（§三）还活着，只是这部作品没建过。
> 已有的存量壳没人清：`chapter_migrate --apply` 会顺手删掉 `registry/`、`cache/`、
> `indexes/l1_atomic_units/`、`indexes/l2_arcs/` 这几个，其余空壳直接 `rm -rf` 即可，不用对账。

## 十二、关系图谱（L1 的只读投影，无独立存储）

图谱**没有自己的存储**：每次请求从 `l1_index/*.json` 的 `graph_data` 现算
（`app/services/graph/projection.py`，带 `(name, size, mtime_ns)` 指纹缓存），
再并上世界圣经角色条目里手填的关系（`origin=user`）。

| 事实 | 唯一来源 |
|---|---|
| 事件、参与者、事件间因果/动机、状态变更 | `l1_index/*.json` 的 `graph_data`（`ESMGraphBuilder` 的产物） |
| 手填的角色关系 | `world_bible/characters.json` 的 `Character.relationships`（API：`characters_new.py`） |
| 图上的人/物/地点标签 | `graph_data` 里的实体 label，认不出的兜底成 person |

- 读端点：`app/api/endpoints/graph_relationships.py`（`/graph-relationships`、`/chapters-with-graph`）
- 没有"重建图谱"这一步：删了 L1 就是删了图，`_purge_chapter_derived` 只管删 L1
- 以前这里另存一份 KuzuDB 图库（`services/knowledge_graph/`，已删）。同一份事实存两处、
  两处之间没有对账，结果一句写错的 `CREATE TABLE` 让整条写入链停摆了很久，
  盘上只剩一个 7MB 的旧 schema 库，而读端照常返回"成功 + 空图"
- 也以前角色关系另存一张 SQL 表（`character_relationships`，端点与 schema 已删）：
  图谱读不到它，角色面板写不进圣经，两条线各自空转

## 十三、世界圣经（用户资产）与 L1 候选

```
{project_path}/.novelai/world_bible/characters.json        # 角色
{project_path}/.novelai/world_bible/worldbuilding.json     # 设定（含地点/组织/概念）
{project_path}/.novelai/world_bible/conflicts.json         # 矛盾
{project_path}/.novelai/world_bible/foreshadowing.json     # 伏笔
{project_path}/.novelai/world_bible/outline.json           # 大纲
{project_path}/.novelai/world_bible/candidates_ignored.json # 用户"不要这条"的名单
{project_path}/.novelai/world_bible/.history/               # 每次保存前的一份备份
```

- 存储：`app/services/world_bible/storage.py`；门面：`manager.py::WorldBible`
- **圣经是用户资产**：条目只有两个来源——用户手填，或用户点"采纳"把 L1 候选写进来
- L1 是派生缓存，永远不覆盖圣经（`app/services/world_bible/candidates.py`）

### 候选（candidate）的三个不变量

| 编号 | 内容 | 谁钉住它 |
|---|---|---|
| N1 | 派生永不覆盖手填：命中同名条目只补 `origin_chapters` | `test_adopt_never_overwrites_hand_filled_fields` |
| N2 | 候选不落盘：每次从 `l1_index` 现算，目录里只存已采纳条目 + 忽略名单 | `test_candidates_are_never_persisted` |
| N3 | 每条候选带 `origin_chapters`（不可变 chapter_no），面板"提及章节"就是它 | `test_adopted_character_mentions_come_from_origin_chapters` |

### L1 字段 → 候选 kind → 圣经条目

| kind | L1 来源 | 采纳写入 |
|---|---|---|
| `characters` | `story_state.characters[{name,status,aliases}]` | `Character(description=最新 status, origin_chapters)` |
| `concepts` | `tree_data.concepts[{name,category,description,importance}]` | `Concept(...)` → 设定面板 |
| `conflicts` | `tree_data.conflicts[{type,desc,participants,status}]` | `Conflict(...)`，type/status 走枚举映射表 |
| `foreshadowing` | `story_state.foreshadowing[{description,status}]` | `Foreshadowing(planted_at=首现章)` |

`story_state` 的 locations / items / organizations 与 `tree_data.open_loops` **不进候选**：
它们是状态跟踪与章内悬念，不是世界观设定，塞进设定面板只会与 concepts 撞车。

HTTP：`GET /api/bible/candidates?kind=`、`POST /api/bible/candidates/{adopt,ignore,restore}`

> 曾经有第二条写入线：L1 提取完起后台线程跑 `rebuild_worldbuilding()`，
> 把聚合出的 concepts 直接 append 进设定库（前端"从素材刷新设定"按钮）。
> 它与"候选 → 采纳"语义冲突（绕过用户写用户资产），
> 连同 `ConceptAggregator` / `llm_integrator.py` / `POST /worldbuilding/rebuild` 一起删除。
> 顺带修掉的是：那条线上 `aggregator.deduplicate()` 读的是 `source_chapter`
> 而写入方给的是 `source_chapters`，出处章节从来没合并成功过。

## 十四、创作规划与配置（用户维护）

```
{project_path}/.novelai/config/project.json       # 项目元数据（work_id 等）
{project_path}/.novelai/config/settings.json      # 项目设置
```

> 这里曾列着 `.novelai/creation/outline.json`：**从来没被写过**，盘上也没有这个目录。
> 大纲的真实位置是 §十三 的 `world_bible/outline.json`（`world_bible/storage.py` 读写、
> `prompt_registry/providers/builtin.py` 取 L0 大纲都走那里）。对应的
> `StorageConfig.get_creation_dir` 同样零调用方。
> 同类待收的一处：`StorageConfig.get_world_bible_dir` 无人调用，
> `.novelai/world_bible` 这个路径现在被拼了四遍
> （`world_bible/storage.py:41`、`builtin.py:177`、`tracking_state.py:198`、`watch_service.py:36`）——
> 权威定义只该有一处，这四行早晚会有一处写错。
>
> 这里也曾列着 `.novelai/outline/`：它没有任何写入方（`get_outline_dir` 零调用），
> 唯一碰它的是 `tracking_state` 的一句"有没有大纲"检查——而它靠 `exists()` 判断，
> 目录在不在都给出同一个答案。以前还列过 `.novelai/characters/` 与
> `worldbuilding.md`（§十二 说明它零读者），三者都已删除。
> `config/project.json` 的 `structure` 段仍写着这些目录名，
> 那只是新建作品时写下的模板字符串，没有任何读者。

## 十五、SQLite（系统级）

```
{USER_DATA_DIR}/novelai.db
```

- 用途：用户账号、社区、支付订单等**应用级**数据
- 定义：`app/core/settings.py::DATABASE_URL` + SQLAlchemy 模型

### 不用于

- ❌ 章节内容存储
- ❌ 索引数据存储
- ❌ Agent 会话状态（已由事件流承载）

## 十六、运行日志（诊断产物）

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
   标识数据新鲜度——`ToolResult` **没有** `source` / `metadata` 字段，
   来源与可信度就靠 `grade` 与 `message` 表达，不要为一次性需求新增扩展口袋

### ❌ 绝对禁止

1. 编造数据
2. 硬编码项目路径或用户目录路径
3. 跨项目访问
4. 把索引当事实源（索引永远可删可重建）
5. 给一个派生事实另建第二处存储。图谱曾经同时存在于 `l1_index` 与 KuzuDB，
   中间没有对账：写端报错被吞、读端返回空图，停摆很久无人察觉。
   需要"另一种形状看同一份数据"时，写一个**现算的投影**，不要写一份副本
