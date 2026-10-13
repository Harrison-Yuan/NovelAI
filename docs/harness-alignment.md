# harness 对齐说明（编号定义与落地状态）

本文是 **R1 / R2 / R3 / E3 四个编号的唯一权威定义**。其他文档（`ARCHITECTURE.md`、
`docs/agent-rules.md`、`docs/backend-guardrails.md`）出现这些编号时，一律指向此处，不在别处重复定义。

对齐对象是 DeepSeek Harness（下称 harness）的工程基座：能力通过**事件**与**接缝（Seam）**
扩展，而不是通过模块间直接 import。本项目没有照搬 harness 的代码结构，只搬它四条被验证过的
基座约束。

**核实方式**：以下每一行都对应一次 Grep 或实跑，代码基线为 `dev@f6d278ae4` 之后的工作区。
标注「缺口」的是已确认存在但尚未实现的部分，不是笔误。

---

## 零、基座：EventBus

| 项 | 事实 |
|----|------|
| 实现 | `backend/app/events/bus.py` |
| 分发模式 | 5 种：`emit` / `parallel` / `serial` / `bail` / `waterfall`（常量 `MODE_*`，L35-39） |
| 终止哨兵 | `WATERFALL_STOP = object()`（L42）——监听器返回它则终止链路并保留当前 target |
| 注销 | `on()` 返回 disposer 函数，调用即注销 |

四种模式不是并列选项，语义差别决定了谁被用在哪儿：`serial` 用于「任一监听器给出结果就短路」
（审批拒绝），`waterfall` 用于「链式改写同一个对象」（审计改写结果），`emit` 用于「不依赖返回值
的广播」（记账、通知、指标）。

### 已登记的事件与真实监听方

| 事件名 | 常量位置 | 模式 | 广播方 | 监听方 | 状态 |
|--------|---------|------|--------|--------|------|
| `tools/pre-execute` | `tools/registry.py:52` | serial | `registry.execute()` L276 | `install_builtin_policies()`（L114，由 `tools/loader.py` 在装载后调用）装的 `audit_approval_declarations()`（L70）；`add_pre_execute_hook()`（L128）转注 | **闭环（audit-only）**：`approval_required` 有读取方，记一笔 WARNING 后放行，不拦截 |
| `tools/post-execute` | `tools/registry.py:53` | waterfall | `registry.execute()` L295 | 仅 `add_post_execute_hook()`（L149）转注 | **接缝有、生产无监听器**（只有 `tests/test_tool_hooks.py` 注册） |
| `tools/executed` | `tools/registry.py:54` | emit | `registry.execute()` L326 | 无 | 预留广播点 |
| `fs/observed` | `langgraph_agent/watch_service.py:27` | emit | `watch_service.py:146` | `watch_service.py:82/83` 两个默认消费者 | **闭环** |
| `jobs/status` | `services/background_tasks.py:30` | emit | `background_tasks.py:416` | `services/job_handlers.py:139` | **闭环** |
| `goal/change` | `langgraph_agent/event_log.py:59`（EventType） | — | `langgraph_agent/goal.py:145` | 无事件监听器；目标由 `fold_goals(events)` 从事件流派生 | 派生式，不靠监听器 |

`tools/executed` 的注释写着「为 watch/notice 预留」——诚实的说法是：目前确实没有订阅者，
R2 的感知来自磁盘轮询而不是工具执行广播。

**N8 的口径是 audit-only，不是「审批已可用」。** 闭合的是「声明有没有人读」这一段：
钩子签名从 `(tool_name, parameters)` 扩成携带 `ToolCallContext`（`session_id` + `Tool`），
于是策略第一次看得见调用者是谁、声明了什么风险。刻意只记不拦——拦截会把一个从未在
真实流量上跑过的判定路径直接放到用户的写作会话里。要变成真护栏，需要的是配置面与
UI 确认，那是另一件事。

---

## R1 — 会话事件溯源（append-only 唯一事实源）

| 项 | 事实 |
|----|------|
| 实现 | `backend/app/langgraph_agent/event_log.py`（`SessionEventLog`） |
| 存储 | `{project_path}/.novelai/agent/events/{session_id}.jsonl`，一行一事件，只追加 |
| 核心约束 | 「模型可见即已记录」：任何进入上下文的内容都能从事件流重建；**不维护任何平行的中间产物** |

### 事件域（`EventType`，L57-94）

```
session/created  session/end-seed  session/title
turn/start       turn/end          turn/voided
user/message     assistant/message     assistant/attempt
llm/request      llm/response
tool/call        tool/result           subagent/spawn
goal/change      notice              nonchapter/write
```

（`assistant/attempt` / `notice` / `subagent/spawn` 是投影重构三步里新增的，
形状与理由见 `transcript-projection.md` §6.3。`turn/voided` 是其后为「撤回的第三层」
新增的第四个：它**不记录任何新内容**，只声明"哪一轮不再进入模型的上下文" ——
事件流仍然 append-only，被撤的那一轮在作者眼前一字未少。
`nonchapter/write`（v1.13）是**第一个刻意沉默的业务事件**：登记在 `_SILENT_EVENTS` 里，
投影一格都不画，今天的唯一读者是 `services/analytics/decisions.py`（先记不拦的账，
理由见 creation-scenarios §6.13）。）

### 唯一写入方（5 类）

| 写入方 | 方法 |
|--------|------|
| `api/endpoints/ws_agent.py` 对话落库 | `project_context.save_chat_message`（user 在锁内 L214；**assistant 已改由 agent_node 写**） |
| agent 生命周期 | `record_turn_start` / `record_turn_end` / `record_notice` / `record_attempt` / `record_goal_change` |
| LLM 客户端层 | `record_llm_request` / `record_llm_response` |
| 工具注册表 / 子运行 | `registry.execute()` 内统一埋点（派发时刻）；`run_subagent_once` 写 `subagent/spawn` |
| 工具内部的**业务事实** | `file_tools` 两条写盘流程（`write_file` / `edit_file`，各在 `os.replace` 成功之后调 `_note_nonchapter_change`）与 `json_edit` 的 `_save_json`，三者都只经由唯一入口 `event_log.note_nonchapter_write()`（归属由事件流自持盖章，调用方不传；失败只 debug；没有当前流就什么都不做）。封条断它**一个定义、两个调用文件** |

~~`record_step` 与 `step/*` 两个常量~~ —— 已随历史会话一起删除（步 9）。
它们此前的理由是"老会话 jsonl 里有这些事件，拿掉常量投影会满屏假告警"，
那是**读侧的事实**；老会话清空后事实消失，常量和写入方就成了零读者。
同一批删掉的还有 `legacy_format` 诊断与"按到达顺序 + 同名猜配"那条旁路，
理由见 `transcript-projection.md` §10.6 改判：**那段旁路不是被动兼容，是会主动猜错** ——
它能在一格里把 A 工具的结果写成 B 工具的事实，而界面上一切看起来正常（§2.4 的机理）。

会话事件的另一半：**`call_id` 是必填**。`record_tool_call` / `record_tool_result`
缺它就在调用那一刻 `TypeError`，而不是等到投影去猜。唯一的工具执行口
（`registry.execute`）本来就保证每条 call 有号（模型没给就自己造一个），
所以这条约束对生产路径零成本，只是把"忘了传"从静默降级变成响亮失败。

### 写入必须串行，且落点必须跟着运行走

事件流 append-only，只存在一个"先后"。三条不变量：

| 不变量 | 事实 |
|---|---|
| **一轮对话 = 一个临界区** | 「写 user → 跑 agent → 写 assistant」整段在 `session_lock_manager` 的会话锁内（`ws_agent.py:205-206` 取锁，`finally` 里 L306 释放）。此前这把锁只管 DELETE 与 fork，最该串行化的写入路径反而裸奔。 |
| **用户消息在真正开跑时才落库** | 写入点在生成器锁**内**（L214），不在端点收到请求时。排队的第二句若提前写入，事件流里会出现"用户先说了第二句、助手才回答第一句"这种从未发生的顺序——且无人能事后修正。 |
| **落点以运行为权威** | `save_chat_message` 走 `_event_log_project_path()`（`project_context.py:260`）→ `current_project_path()`，不再现读全局单例。写错目录无法事后纠正（纠正 = 改写已落盘事件，违反 R1）。 |

第三条是 2026-09-06 补的漏：那轮"作品路径以 RunContext 为唯一权威"的改造覆盖了**读侧**
（工具、提示词、产物），漏掉了 R1 的**写侧** —— 而写侧才是不可逆的那一侧。
`project_path=None` 的运行（"这次执行不属于任何作品"）此前会回落一次全局，把对话塞进
界面上恰好开着的那本书里。回归由 `test_run_context.py::test_chat_events_land_in_the_running_work`
与 `::test_run_without_a_work_does_not_write_into_the_opened_one` 钉住。

体积控制只对轨迹生效，**对话消息不裁剪**：`_LLM_REQUEST_MSG_MAX = 2000`、
`_TOOL_RESULT_MAX = 4000`、`_FINAL_OUTPUT_MAX = 4000`（L138-140）。

### 派生视图（全部从事件流计算）

只有四个：`conversation()`（展示侧那份对话历史，`/chat/history` 的来源）、
`context_messages()`（喂模型的那一份 = 前者减去被 `turn/voided` 作废的轮次；
跨轮上下文的唯一来源）、`session_meta()`（L838，会话清单）、`trajectory()`（L867，
`scripts/analyze_trajectory.py` 的分析入口）。
曾有 `conversation_history()` / `token_stats()` / `tool_calls()` 三个视图与
`events_of_type()`，零读者（只有自己的测试在读）且各自与一份现役实现重复，已随零读者清理删除。

> ⚠️ 这里从三个变四个不是"多加一份视图"，是把**一份视图的两个读者**拆开命名：
> 作者撤回过的那几轮，给人看的那份要留着、喂模型的那份要剔掉。
> 用布尔形参而不是两个名字，等于让"忘了传"变成一个静默的错。
> 判据（"什么算一条对话"）只在 `_chat_events()` 一处，两侧共用。
> 见 `data-sources.md` §六「同一份流的两个读者」。

此外 `fork(new_session_id, boundary_seq)`（L619）实现会话分叉，
`seed_info()`（L690）区分父历史与子工作，`repair_interrupted_events()`（L710）修复进程崩溃留下的
半截事件（`open_session_event_log` 对**还有活写入方**的会话跳过修复）。

### 消费方

| 消费者 | 用途 |
|--------|------|
| `ws_agent_sessions.py:51`（`GET /sessions/{id}/history`） | 经 `project_context.get_chat_history()` 由事件流派生对话 |
| `ws_agent_sessions.py:127`（`DELETE /sessions/{id}`） | 整文件下线事件流（执行中 409、锁内 unlink） |
| `ws_agent_sessions.py:262`（`GET /sessions/{id}/events`）、`:308`（`POST /sessions/{id}/fork`） | 事件回放与分叉的 HTTP 出口 |
| `project_context.py` 的 `session_meta()` 三处调用（L316 / L344 / L371） | 组装会话列表 |
| `run_context.py:113` 的 `event_log` 属性 | 一次运行绑定一条会话事件流（按需打开会话文件） |
| `runtime.py` 的「跨轮上下文恢复」段（`_pc.get_chat_history` → `state.core.conversation_history`） | 每轮开跑前从事件流重建消息链 |
| `transcript.py` 的 `Projector` / `fold_session` | **过程的唯一上线形态**（HTTP `/transcript` 与 SSE `process` 帧同一份折叠，见 `transcript-projection.md`） |

> 行号会漂。这一张表 2026-09-07 逐个核对过一遍；再发现对不上，以符号为准。

### 缺口

**没有归档与批量清理能力**。`SessionEventLog` 只追加；单会话删除已由
`DELETE /api/ws-agent/sessions/{id}` 真删 `events/{id}.jsonl`（见 `ARCHITECTURE.md` §8.2 N1/N3），
但跨会话的归档、过期回收仍无入口。
这不是纯洁癖问题：事件流是 append-only，删除必须是显式的「整文件下线」，不能靠改写。

---

## R2 — 实时感知（外部变化 → 下一轮上下文）

两条链路，一条检测、一条投递，中间用 notices 文件解耦。

### 检测：ProjectWatcher

| 项 | 事实 |
|----|------|
| 实现 | `backend/app/langgraph_agent/watch_service.py` |
| 机制 | **轮询，不是 watchfiles**。理由写在模块 docstring：chokidar 等价物需安装，且网络受限环境不可用；与 harness 的 `watchFile` 轮询兜底同构 |
| 间隔 | `POLL_INTERVAL = 2.0`（L30），扫描约 1500 文件 < 50ms |
| 监听根 | `_WATCH_ROOTS`（L33-38）：`chapters/`、`.novelai/tracking/`、`.novelai/world_bible/`、`.novelai/state/story_state.json` |
| 忽略 | `_IGNORED`（L41）：`worldbuilding.db`、`kuzu`、`kuzu.wal`、`.history` |
| 出口 | 变化摘要 → `emit("fs/observed")`（L146） |

两个默认监听器（L82-83，按 `order` 排队）：
`_on_fs_observed_bookkeep` → `story_state.schedule_auto_update`（自动记账，复用 L1 链路）；
`_on_fs_observed_notice` → `notices.append_notice`。

生命周期由开/关项目驱动：`services/project/project_context.py:131-134 ensure_watcher()`、
`:182-184 stop_watcher()`。

### 投递：notices + 消费游标

| 项 | 事实 |
|----|------|
| 实现 | `backend/app/langgraph_agent/notices.py` |
| 事实源 | `{project}/.novelai/agent/notices.jsonl`（append-only，**项目级**，不污染会话事件流） |
| 游标 | `{project}/.novelai/agent/notices_cursor.json`——只记录「已看到哪」，**按消费者分份**（`{"consumers": {name: seq}}`） |
| 单次注入上限 | `MAX_INJECT = 10`（L37） |
| 写入 / 读取 | `append_notice()`（L60）/ `read_unconsumed_notices(project_path, limit, consumer)`（L98）/ `mark_consumed(project_path, seq, consumer)`（L127） |

消费方**目前只有一个**：`langgraph_agent/nodes/agent_node.py:127-141` 在构建动态上下文时读
未消费 notices，经 `render_notices()` 注入「📌 外部环境变化」区块。
`services/job_handlers.py:109-116` 是**第二个生产者**（`jobs/status → append_notice`），不是消费者
—— 上一版把它记成了消费者，顺手记一笔以免下一个人再查一遍。

那为什么现在就给游标加 `consumer` 维度：多生产者已经就位，多消费者只差一个（后台任务侧读取、
或将来的子运行）。共用一份游标时，谁先读谁就替所有人"看过"了。旧格式（单个 `seq`）读出后
归入默认消费者 `agent`，不迁移、不丢历史位置。

### 缺口

notices.jsonl 与 R1 事件流同样**无清理**。项目长期写作下它只增不减，
且游标文件与 notices 文件之间没有一致性保障（游标丢失 = 全量重注入）。

---

## R3 — 差分（写操作的可解释产物）

harness 的立场是：diff 不是给 UI 加的花边，而是「模型改了什么」这件事的一等记录。
本项目的落地方式与之有一处**有意的偏离**：harness 把 diff 当产物存下来，
我们把它当**派生值现算**——因为写操作已经留下了全量快照，再存一份差异就是第二份事实，
而第二份事实迟早和真相不一致（历史上的 `.patch` 正是这样：截断、静默失败、基准被淘汰后失真）。

### 计算层

| 项 | 事实 |
|----|------|
| 实现 | `backend/app/tools/diff.py` |
| 函数 | `compute_unified_diff(old, new, label)`——`difflib.unified_diff`，上下文 `n=3`，无变化返回空串 |
| 统计 | `diff_stats(diff)` → 新增/删除行数（排除 `+++`/`---` 头） |
| 截断 | **无**。截断的答案就是错的答案；要控制体积由消费方自己裁预览（如给 LLM 的 message） |

唯一的生产方是章节版本库：`write_file` / `edit_file` / 保存章节时先落一份改动前的**全文快照**
（`chapter_version_manager.save_version`，来源标记 `pre_write_backup` / `pre_edit_backup` /
`manual_save` / `user_edit`），差异在被问到的时候由两份快照现算。

> 曾经的第二条生产链路——`file_tools` 把 unified diff 塞进 `ToolResult.metadata`，
> 再由 `registry.execute()` 写进 `tool/result` 事件的 `meta.diffs`——已整体拆除：
> 事件流的 `meta` 全仓零读者，`ToolResult.metadata` 也随之失去唯一使用者。
> 「回放时逐字复现 diff 卡片」当时只是文档承诺，并未实现。

### 版本库层

`chapter_version_manager.read_diff(chapter_id, version)`：取该版与前一版的快照现算，
返回 `{"diff", "version", "from_version", "reason", "stats"}`；版本不存在 → `None`。

`reason` 是"为什么没有差异"，`None` 才表示确有内容可看：

| reason | 事实 | 前端文案位置 |
|--------|------|--------------|
| `initial` | 第 1 版，按定义没有上一版 | `DiffViewer.tsx` `EMPTY_HINTS` |
| `baseline_missing` | 上一版已被 FIFO 清理，无从比较 | 同上 |
| `unchanged` | 两版一字不差（重复备份会有） | 同上 |
| `same_as_version` | 仅 `diff_against` 返回：正文与那一版一字不差 | 同上 |

`diff_against(chapter_id, version, content)`：某一版 vs **手上这份正文**（未成版的改动），
额外带 `against="content"`。算法只此一处，前端不实现第二套逐行比较。

读路径一律无写副作用（`_chapter_dir` 只拼路径，目录在写快照/manifest 时才建）。

### 消费层（HTTP → 前端）

```
chapter_version_manager.read_diff()            # novel_services/data/chapter_version_manager.py
  → GET  /api/project/chapter/version-diff     # api/endpoints/project.py
  → POST /api/project/chapter/diff-vs-content  # 同一层，正文 vs 某版
    → frontend-electron/src/api/project.api.ts （VersionDiffResult 与后端字段一一对应）
      → components/editor/DiffViewer.tsx       # 按 reason 分文案 + 显示 +n/−n
        → components/editor/VersionHistoryBar.tsx
```

入口常驻状态栏：没有版本时显示灰态「无历史版本」并可点开菜单看说明，
不再整块消失（入口消失等于功能消失）。

### Agent 侧消费

`read_chapter_version_diff` 工具（`backend/app/tools/atomic/chapter_diff_tool.py`，
`ToolCategory.READ`）让模型自己能读差分，不必把两版正文都塞进上下文；
`reason` 非空时按原因据实汇报，version 猜错时错误信息里带回可用版本号。
系统提示词的 `[工具]` 与 `[输出] 交付内容` 两处点名它——**注册了却没人引导它被调用，
等于没有这条能力**（历史上正是如此：189 条请求里 129 条带着它，调用 0 次）。

契约测试：`backend/tests/test_chapter_versions_diff.py`（三态、FIFO 基准缺失、
不截断、无落盘产物、读无副作用、来源标记、Agent 工具消费端）。

---

## E3 — 能力包（Skill：Definition / Provider / Consumer 三段式）

| 段 | 实现 | 关键行 |
|----|------|--------|
| **Definition** | `backend/app/tools/skills.py` 的 `Skill` dataclass（L30-35：`name` / `description` / `default_enabled`）+ `Tool.skill` 字段（`tools/base.py:193`，默认 `"core"`） | `SKILLS` 注册表 L42-58 |
| **Provider** | `backend/app/tools/loader.py` 自动装载时按模块前缀标注归属，并登记到 skill_manager | `loader.py:75 get_skill_manager().register_tool(attr)`；映射表 `skills.py:61-65 _DIR_TO_SKILL`，推断函数 `skill_for_module_prefix()` L68（**未知前缀回落到 `core`**） |
| **Consumer** | 注入过滤 + 执行拒止，两处缺一不可 | `langgraph_agent/tool_schemas.py:30`（`is_tool_enabled` 决定哪些工具出 Schema）、`langgraph_agent/tool_runner.py:47-52`（能力包被禁用时拒绝执行，注释原文「防绕过注入直接调用」） |

三个内置能力包与工具数：**core 17 / knowledge 8 / web 2 = 27**。

配置面：`{project}/.novelai/agent/skills.json`；装载时机
`services/project/project_context.py:144 get_skill_manager().reload_from_project()`。
**配置缺失或未打开项目 → 全部默认启用**（docstring 明写「向后兼容，行为不变」）。

Schema 缓存与开关联动：`tools_signature()`（`tool_schemas.py:34-45`）把
`enabled_tool_names()` 纳入签名，能力包配置一变，工具 Schema 前缀缓存自动失效。

设计约束（`skills.py:13-15` 原文）：「单一路径：skill 是工具的唯一分组维度（不再维护第二套工具清单）」。
这条是硬约束——任何「额外写一份工具白名单」的做法都算违例。

### 状态注记

- **底层能力活着，HTTP 配置面已删除**：`api/endpoints/ws_agent_skills.py`
  （`GET/PUT /api/ws-agent/skills`）前端零调用，已在死端点清理中整体删除并解除注册。
  `get_skill_manager()` 被 `loader` / `tool_schemas` / `tool_runner` / `project_context`
  四处直调，因此 E3 本身成立；但用户目前只能手改 `skills.json`。
  **若将来要开放能力包开关 UI，需要重新实现而非恢复**。
- `ToolCategory`（7 值，`tools/base.py:33-43`）与 skill 是**正交的两个维度**：category 描述
  「副作用与并发语义」，skill 描述「能力包归属」。E3 只用 skill 做过滤，不用 category。

---

## 相关机制：jobs 注册制（不属于 R/E 编号）

`services/background_tasks.py:132 register_job_handler(job_type, handler)` 是唯一的任务类型入口，
`submit_job()`（L186）按 `job_type` 分派。**当前全库只注册了一种**：
`services/job_handlers.py:132 "chapter_audit" → _chapter_audit`（L27）。
状态变更通过 `jobs/status` 事件广播（见 §零）。

---

## 相关机制：思考模式与输出预算（不属于 R/E 编号）

对齐对象是根目录 `deepseek-harness/`（下称 harness）的 LLM 生成参数策略。
下列每条 harness 证据都经实地 Read 核对，路径相对 `deepseek-harness/`。

### 1. 机械型子任务关思考

| harness 事实 | 位置 |
|---|---|
| `purpose === 'session-title'` → 强制 `{ thinking: 'disabled' }`，短路在任何 effort 解析之前 | `packages/llm/llm-deepseek/src/serialize.ts:84` |
| 关思考时只发 `thinking.type`，不发 `reasoning_effort` | 同上 `:356-369` |
| 标题输出预算 `maxOutputTokens: 64` | `packages/bundle/base/cordis.patch.yml:55-62` |
| 撞上限直接报错，不加预算不重试 | `packages/session/session-title-llm/src/index.ts:200-218` |

**本项目已对齐**：`agent_node.py` 的逻辑审查（`thinking disabled` + `temperature 0.3` + `max_tokens 200`）
与 L2 历史压缩（同配置 + `max_tokens 400`）都显式关思考。仓内更早的同类约定见
`services/summary/unified_index_extractor.py:88-99`、`ln_recursive_builder.py:385-395`。

**有意分歧**：harness 的 compaction **不关思考**——它把压缩指令作为**最后一条 user message**
接在 replayed 会话之后，使辅助调用成为上一次请求的真正前缀，从而复用 provider 的 KV cache
（`packages/compaction/compaction-basic/src/summarizer.ts:24-30`，预算 8192 见 `config.ts:91`）。
本项目的 L2 压缩是自造的 system+user 两条消息、前缀完全不同、无缓存可复用，
所以思考只剩"与摘要抢预算"这一件事，关掉才是对的。

### 2. effort 档位与升降策略

| harness 事实 | 位置 |
|---|---|
| 枚举 `off / low / high / max`，`off` 永不上线为 wire effort | `packages/llm/llm-deepseek/src/adapter.ts:161-193` |
| 默认档 `high` | 同上 `:417-428` |
| 档位只由入口/用户/持久 header 决议，**没有任何自动升降档代码路径** | `packages/core/agent-loop/src/agent.ts:454-479` |

**本项目已对齐**：主循环固定 `reasoning_effort="high"`；轮次耗尽的兜底总结用 `low`
（它是"汇报已有进展"，不重新推理，而思考 token 按实际生成计费）。
曾经实现过的「撞顶自动升 max」已删除——理由见下一节。

### 3. 输出预算：一次给宽，而不是撞顶后恢复

| harness 事实 | 位置 |
|---|---|
| 默认输出预算 `DEFAULT_MAX_TOKENS = 256_000`，接近模型 384K 上限 | `packages/llm/llm-deepseek/src/adapter.ts:141` |
| 全 Agent 生命周期所有 step 用同一个值，无"长输出轮"动态调高 | `packages/core/agent-loop/src/agent.ts:465` |
| 预算按**请求身份**分档（对话 256K / 压缩 8192 / 标题 64），非按轮次 | 各 owning 包的 Config 字段 |

**本项目已对齐**：`token_budget.get_agent_max_output_tokens()` = `min(64_000, 模型上限)`，
单一来源、不按轮分档。关键前提是 DeepSeek 按**实际生成**的 token 计费（官方：
"We will bill based on the total number of input and output tokens by the model"），
`max_tokens` 只是上限声明，不预扣、不排队、不影响并发配额——压小它省不了一分钱，
只会把共享同一份额度的思考与正文一起截断。

> 本节推翻了自己此前的方案：原先实现的是「常态 8000 + 撞顶抬到 32768 原样重试」，
> 依据是 learn-claude-code 的 Error Recovery。它把一个"预算给得太抠"的问题
> 当成了需要恢复策略处理的问题。harness 的经验是**先把预算给到不构成约束**，
> 于是截断只剩如实上报一件事。64K 而非直接抄 384K，是为了给上下文留安全垫：
> compactor 在窗口 50%（500K）触发，500K + 64K = 564K，距 1M 仍有 436K。

### 4. 撞顶（max-tokens）的上报

| harness 事实 | 位置 |
|---|---|
| 重试只按 `failure.code` 与退避计时，**不改写 maxTokens / reasoningEffort** | `packages/llm/llm-retry/src/index.ts:156-207` |
| 截断保块：**丢掉 tool-call，保留 text / reasoning** | `packages/llm/llm/src/assembler.ts:129-138` |
| `max-tokens` **粘性**：后续正常完成的 step 不得把 turn 结果降级 | `packages/core/agent-loop/src/agent.ts:292-297`、`:426` |
| 对外状态由 `maxTokensAsSuccess` 决定，默认 `false` → 记 error | `packages/sdk/server/src/server.ts:64-67` |
| 输入侧溢出走压缩，不走抬预算 | `packages/compaction/compaction-basic/src/index.ts:179-221` |

**本项目已对齐**：`agent_node` 在**每轮末尾**统一判定 `finish_reason == "length"` 并置粘性
`turn_truncated`（放在轮末而非空输出分支，否则会漏掉"正文写一半被截"与"tool_calls 被截丢"两类轮次）。
`turn/end.status` 改为三态 `truncated > failed > completed`；`failed` 覆盖分层退出被真正触发的三种情况
（空转超限 / 截断超限 / 轮次安全网）。此前恒记 `completed`，事故会话里被空转防护误杀的那一轮
在事件流中与成功无差别。

### 5. 思考内容的处置（呈现层）

harness 把 reasoning 当**一等数据全量保留**，同时**默认不摊给用户**：

| 方向 | 事实 | 位置 |
|---|---|---|
| 入站 | `reasoning_content` → `reasoning-delta`，空串不开块 | `packages/llm/llm-deepseek/src/translate.ts:139-149` |
| 持久化 | 逐 chunk 落 `assistant/chunk`，连续 delta 行程打包，不丢文本 | `packages/core/agent-loop/src/agent.ts:364-368`；`packages/core/session/src/chunk-rows.ts:65-68` |
| 回喂 | 每个带 reasoning 的轮次都回传 CoT | `packages/llm/llm-deepseek/src/serialize.ts:228-234` |
| 计量 | reasoning 参与 token 估算 | `packages/llm/token-meter/src/estimate.ts:40-44` |
| 检索 | **索引排除 reasoning** | `packages/session-query/session-query/src/extraction.ts:70-84` |
| 呈现 | `expanded` 初值 false、**无自动展开**；折叠行只给一行：`running ? 末行 : 首行` | `packages/client/ui-chat/src/client/chat/ReasoningRow.tsx:9-18, 28-30` |
| 展开体 | 不设高度上限（`white-space: pre-wrap`，无 `max-height`） | `ReasoningRow.module.css:71-79` |
| 唯一长度上限 | 只在 trajectory 预览：2048 源字符 → 512 输出字符 | `packages/client/ui-trajectory/src/client/trajectory-preview.ts:5-20` |

**本项目已对齐呈现层**（本轮）：`ThoughtBlock` 去掉"流式即自动展开"的副作用，改为默认折叠 +
一行重点（阶段结论 → 思考单行 → 动作名）；`AgentMessageCard` 传的 `isStreaming` 语义从
「整条消息在流式」收窄为「本轮是否为流式尾部」——原先所有轮次会同时展开、同时跳动，
长任务的思维链瞬间铺满屏幕，这正是"思考大段没重点"的观感来源。

**本项目已对齐观测面**（本轮），但与 harness 有一处**有意的量级差别**：

| 项 | harness | 本项目 | 差别理由 |
|---|---|---|---|
| 单轮用量 | 每轮落 `assistant/chunk`，usage 进 message | `llm/response.usage` 现为真实值 | 此前恒为 0：流式在 chunk 循环内已按 usage 记账，收尾时为避免重复累加把同一份 usage 传成了 0，事件流因此丢失用量。现改为 `_finalize_response(record_tokens=False)` —— 记账只一次，用量照常上报 |
| 思考文本 | 全量落盘（行程打包）+ 全量回喂 + 参与计量 | 只记 `reasoning_chars` **长度**，请求侧与响应侧都记 | 事件流是每会话一个 jsonl，全文落盘会让单轮膨胀数万字符；复核「这轮为什么没正文」只需长度与 usage 两个数，不需要 CoT 原文 |
| 检索 | 索引排除 reasoning | 不适用（本项目无会话检索索引） | — |

`llm/response.data` 的字段因此从 `{content, finish_reason, usage, tool_calls?}`
扩展为额外带 `reasoning_chars`（仅在有思考时出现）。

### 6. temperature

harness 生产代码从不设置 temperature，可选字段一律「不发而非发 null」，交给 provider 默认
（`packages/llm/llm-deepseek/src/serialize.ts:367` 是唯一透传点，理由见 `:373-379`）。
本项目 `llm.chat()` 签名默认带 `0.7` 且总会发出；思考模式下该参数被服务端忽略，
**关掉思考后它会突然生效**——所以两处关思考的调用必须显式写定值（取仓内抽取类约定的 `0.3`）。

---

## 决策：不引入 subagent（已否决的对齐项）

harness 实现了完整的 subagent 能力。经调研后**决定不对齐**，理由是本项目曾实现等价架构并主动删除。

> **2026-09-06 复述**：因"要并行产出多个角色"重新调研过一轮，结论仍是**不引入**，
> 但依据换了位置——四条理由里只有第 1 条（场景反向）是本项目特有的，其余三条
> 都只解释"为什么现在不做"，不解释"为什么不该做"。本轮落了 Stage 0（并发与委派的
> 地基，见 R1 的写入不变量与下文 N8 收口），**没有**落任何 subagent 语义。
> 下面「本节的现状修正」记录了哪些外部证据已失效，评估时请以那里为准。

### 前提事实：这是回头路，不是新路

| 证据 | 位置 |
|---|---|
| 「无 intent_router，无 Supervisor，无 Worker 子图」 | `nodes/agent_node.py` 模块 docstring |
| `nodes/` 目录下只剩 `agent_node.py` 一个文件 | 子图全部已删 |
| 「SqliteCheckpointer 已退役（supervisor 遗产）」 | `langgraph_agent/runtime.py` |
| v2 的 Supervisor + Subagents 星形拓扑被列为废弃架构，删除理由含「上下文在多 Agent 间割裂」 | `ARCHITECTURE.md` §1 |

### 当初没删干净的残留（本轮已全部清除）

这些残留构成一个真实风险：让人以为「subagent 已有地基，接上就行」。

| 残留 | 状态（清理前） |
|---|---|
| `tools/permissions.py` 整文件（`WorkerRole` / `TOOL_PERMISSIONS` / `get_allowed_tools`） | 零 importer —— 它正是 harness `toolFilter` + `tools.restrict()` 的对应物 |
| `token_budget.py` 的 `get_supervisor_budget` / `supervisor_*_max_tokens` / `ghostwriter_*` / `architect_*` / `polisher_*` / `lorekeeper_*` 共 14 个函数 + 6 个常量 | 全部只有定义行 |
| `llm_config.SUPERVISOR_MODEL` / `get_supervisor_context_budget` | 零调用；后者 docstring 还指向不存在的 `context_budget_monitor` |
| `log_utils.summarize_subagent_result` | 零调用；**整个 `app/core/log_utils.py` 已在零读者清理中删除**（模块本身零 importer，见 `tests/test_module_imports.py` 的零读者封条） |
| `CoreState.subagent_results` / `max_iterations` | 只写不读 |
| `state.py` 的 `StateEvent` / `ScratchpadVersion` 两个 TypedDict | 零引用，字段全是 `worker_started` / `scratchpad_updated` 时代的产物 |
| `ws_agent.get_phase_from_node` / `get_phase_display` | 零调用，映射表里全是已删除的节点名 |

### harness 侧的规模与复杂度重心

`packages/subagent/`：10 个包，`src` 10897 行，`tests`（`*.spec.ts` + `*.e2e.ts`）20745 行
（src:test ≈ 1:1.9）。不变量文件只有 2 份（`subagent/src/invariant.ts`、
`tool-subagent/src/invariant.ts`）——不变量集中在核心包，不是每包一份。
复杂度**不在委派本身**：

| 能力 | 实现规模 |
|---|---|
| 一次性 spawn（全新上下文，返回 tool result） | `subagent-spawn-in-process/src/index.ts` 70 行 |
| fork（继承父已完成轮次前缀） | `subagent-fork-in-process/src/index.ts` 95 行 |
| **可续跑子 agent（continuable）** | `subagent/src/continuation.ts` **1727 行** |

（行数随 harness 上游漂移；本节数字在 `d347e70390` 上重测。上一版记的是 11 个包 / 11221
行 / 1569 行，差值主要来自 continuable 仍在长。）

贵的全是「儿子活着时父怎么办」：residency、settlement、FIFO、树级取消（自顶向下停/自底向上放）、冷恢复、descriptor 版本化。委派动作本身是那 70 行。

### 不对齐的四条理由

1. **场景反向。** harness 的委派价值主张写进模型可见文案（`tool-subagent/src/index.ts:258,269`）：
   *"You receive its result, not its intermediate steps"*。写代码时丢掉中间步骤是优点；
   网文创作时中间步骤（读了哪段、为什么这么处理）**就是一致性依据**，蒸馏回传恰好丢掉它。
   ~~harness 自己在子侧提示里也承认这个漏洞（`tool-subagent-report/src/index.ts:57-61`）~~
   —— 该包已从 `packages/subagent/` 移除，这条证据作废；但结论不依赖它，理由 1 本身成立。
2. **瓶颈不在此。** 事故会话实测 1M 窗口、缓存命中 90.09%、整 turn 成本 ¥0.0843。
   真实瓶颈是输出预算配错与退出判定错，已在本轮修掉。
3. **前置缺失。** harness 把子的审批钉死为 `'never'`（`subagent/src/child-agent.ts:245`，
   且仅在 approval 能力被 compose 时钉），前提是审批策略本身是 per-session 折叠的。
   ~~本项目审批链尚未闭合（N8）~~ —— N8 已按 audit-only 收口（见上文事件表），
   但仍**不满足这条的前提**：audit-only 的策略不会拦，因此"子的审批钉死为 never"
   在本项目等价于"子和父一样只被记账"，省不掉的是 per-session 折叠这一层。
   另外缺 lineage header（`parentSession` / `delegationDepth` / `seedLength`）与后台 jobs 结算通道。
4. **基座级互斥：已不再是硬阻塞，但对本项目仍然成立。** 上一版记的「harness 主动禁用了
   continuable 的 fork（`subagent-fork-in-process/src/index.ts:84-89` TODO）」**已被 harness
   自己推翻**：该文件现在实现了 `prepareContinuable()`，
   `packages/bundle/base/cordis.patch.yml:373` 的 fork 行仍留 `backgroundMode: one-shot`，
   但 `cordis` / `standard` / `ptc` 三个 CLI preset 都已把 fork 绑到 continuable
   （`presets/cordis/agent.cordis.yml:185`、`standard:197`、`ptc:204`）。
   官方注解（`.agents/notes/implemented/architecture/2026-08-10-fork-children-stay-one-shot.md:11`）
   把原因说得很清楚：*"That restriction was a consequence of the former child-only return tool,
   not an intrinsic property of continuable fork."* —— 挡前缀复用的是那个**已删除的**子侧专用
   返回工具，不是 continuable 本身。
   **但这恰好在我们的用例上复活**：同一份注解限定 *"A fork delegation that applies a child
   persona or `toolFilter` may still change the request head"*。我们要的是**并行产出多个角色**，
   每个子必然带自己的 persona，fork 赖以成立的「父已完成轮次前缀逐字节复用」当场失效。
   所以这条从"互斥"降级为"我们的用法拿不到 fork 的红利"——不是不能做，是别指望它省钱。

### 重新评估的触发条件（满足任一即应重启该讨论）

- 需要**并行产出**多章（注意：并行*检索*不算，那由离线 L1/LN 索引抽取链路承担，成本远低于子 agent）
- 需要把工作进程外隔离（不同作品 / 不同人格 / 不可信插件）
- 有实测数据显示父上下文的缓存命中率被检索量打下来

届时的第一版应**只做 one-shot spawn，明确不做 continuable**，并先完成第 3 条的两个前置。

### 本节的现状修正（2026-09-06）

上面四条理由的**结论仍然成立**，但其中两条援引的 harness 证据已经失效（理由 1 的
`tool-subagent-report` 包被删除；理由 4 的「主动禁用 continuable fork」被上游推翻并已改为
三个 preset 发布），已在原条目上就地标注，不改写为"当时判断错了"——当时判断是对的，
只是依据漂移了。这类失效是本文档引用第三方仓库时的固有风险，因此修订时一律附上
被测 commit（`d347e70390`）。

另一个变化是**地基**：并发/委派的前置阻塞（流式结果挂在 Provider 实例上、压缩池是模块级
单例、`AgentRunContext.__aexit__` 置 None 而非恢复外层、作品路径现读全局单例）已在
`refactor/agent-concurrency-foundation` 上清掉，理由 3 说的「审批链尚未闭合」也按
audit-only 收口。也就是说：**第 3 条的前置从"两个都不具备"变成"lineage header 与结算通道
缺，地基与审批读取方不缺"**。这不构成引入 subagent 的理由，只意味着将来真要引入时
不必先补一轮地基手术。

### 重新评估的结果（2026-09-07：条件命中，按本节规定的形态开工）

触发条件第 ①② 条被实际诉求命中：**需要并行产出多个角色**（每个子带自己的 persona），
以及把工作进程隔离到不同上下文。按 :484 的约定，第一版**只做 one-shot spawn，不做
continuable**，并先做完理由 3 的两个前置。

**理由 1 的前提被"过程唯一权威"消解了。** 那条理由说的是"蒸馏回传恰好丢掉中间步骤，
而网文创作里中间步骤就是一致性依据"。它在 `docs/transcript-projection.md` 落地之后
不再成立：中间步骤现在**只有一份**、在事件流里、可回放可 diff，聚合读就是对子的
session 调同一个 `fold()`。回传仍然只带结果文本给模型，但那一次运行"读了哪段、
改了什么、哪一步失败"对作者与对下一轮审计都还在 —— 丢的是**上下文体积**，不再是**依据**。
这一条变化本身就是 §8 说"本架构里它不需要新概念"的意思。

**前置 1（lineage header）已完成**，形态是 `session/created` 头补 `delegation_depth`
+ 深度闸 `MAX_DELEGATION_DEPTH = 3` + 三条拒绝（成环 / 超深 / 目标已存在）且**拒绝不留
半截文件**。顺带把这条一直没人读过的链子第一次测试化（`tests/test_lineage.py`，12 条；
此前 `fork()` / `seed_info()` 的测试数量是 0）。落地时还修掉一个潜伏问题：`fork()`
会把父自己的血缘头复制进子系统，于是 `seed_info()`（读首事件）看到的是祖父的谱系 ——
继承的是**深度**，不是那张头。

**前置 2（结算通道）已完成**：`settle_child_run(子, 父)` 把子的用量并进父会话的账，
成本熔断因此看得见子；换算仍只有 `build_turn_metadata` 一处。两个细节值得记：
并的是**花掉的量**，刻意不并 `last_prompt_tokens` / `context_estimated`（那两格是
"父此刻这条消息链多大"，压缩判据的输入，被子顶高会让下一轮该压缩时不压缩）；
取走 + 并账在**同一把锁**里做（并行多子各结一次，分两步就会有一个子的账落在
"父的条目还不存在"上）。失败/超时/被取消三种出口都必须结算 —— 少结一次不会报错，
只是父的预算偏小，这正是"委派成为绕开熔断的后门"的形态。

两个前置齐了，one-shot spawn 的工具与投影引用节点可以进主干。

---

## 完成度总览

| 编号 | 基座 | 写入 | 消费 | 缺口 |
|------|------|------|------|------|
| R1 | 事件溯源 | 闭环（4 类唯一写入方） | 闭环（HTTP 回放 / 会话列表 / 跨轮重建） | 单会话真删已就绪，仍无归档与批量清理（N3） |
| R2 | 实时感知 | 闭环（轮询 → `fs/observed` → notices） | 闭环（agent 注入「📌 外部环境变化」） | notices 无清理；`tools/executed` 未接入 |
| R3 | 差分 | 闭环（写入前落**全文快照**，差异不落盘） | 闭环（现算 read_diff / HTTP×2 / DiffViewer / Agent 工具） | — |
| E3 | 能力包 | 闭环（Definition + Provider 标注） | 闭环（注入过滤 + 执行拒止） | HTTP 配置面已删除，开关只能改 `skills.json` |
| — | 审批策略 | `pre-execute` 接缝就绪 + 内建策略装配点（`install_builtin_policies`） | **闭环（audit-only）** | `approval_required` 有读取方并记审计；但只放行不拦截，`web_fetch` 的文案已改成如实描述（N8 收口） |

N1-N21 的处置状态见 [`ARCHITECTURE.md` §8.2](../ARCHITECTURE.md)。

---

**最后更新**: 2026-10-09（随创作主线 v1.13 一并同步：事件域新增 `nonchapter/write`（第一个
刻意沉默的业务事件），「唯一写入方」由 4 类改 5 类——工具内部的业务事实经唯一入口
`note_nonchapter_write` 落进同一条流，归属仍由事件流自持盖章。上一版：2026-09-06，
harness 侧证据在 `d347e70390` 重测：`packages/subagent/` 由 11 包
变 10 包（`tool-subagent-report` 已删除），三档实现行数改写，continuable fork 的"主动禁用"
已被上游推翻。本项目侧随 `refactor/agent-concurrency-foundation` 同步：N8 按 audit-only 收口、
事件表与完成度总览相应改写。首建于 2026-08-29，随 `dev@f6d278ae4` 之后的工作区逐条
Grep/实跑核实；同日 N1/N2 处置完成后同步了端点行号与缺口描述；同日新增「思考模式与
输出预算」一节，其中 harness 侧证据均为实地 Read 核对，非转述）
