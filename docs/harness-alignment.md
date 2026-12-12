# harness 对齐说明（编号定义与落地状态）

本文是 **R1 / R2 / R3 / E3 / E4 / E5 / E6 七个编号的唯一权威定义**。其他文档（`ARCHITECTURE.md`、
`docs/agent-rules.md`、`docs/backend-guardrails.md`）出现这些编号时，一律指向此处，不在别处重复定义。

对齐对象是 DeepSeek Harness（下称 harness）的工程基座：能力通过**事件**与**接缝（Seam）**
扩展，而不是通过模块间直接 import。本项目没有照搬 harness 的代码结构，只搬它四条被验证过的
基座约束 —— **`R1` / `R2` / `R3` / `E3` 是那四条**。
`E4`（能力面）、`E5`（落地通道）与 `E6`（创作认知层）**不是对齐项，是本项目自有的编号**，
因为它们的判据同样建立在"事件 + 单一产地"这条基座约束上，放进同一张编号表里比另立一套编号
更容易被查到；引用时不要把 E4/E5/E6 读成"harness 里有对应东西"。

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

`seed_info()`（L690）区分父历史与子工作（存量分叉文件仍按血缘头读），
`repair_interrupted_events()`（L710）修复进程崩溃留下的
半截事件（`open_session_event_log` 对**还有活写入方**的会话跳过修复）。
> 会话分叉入口（`POST /sessions/{id}/fork` 与 `SessionEventLog.fork()`）已于 2026-11 下线：
> 写作场景里没有"从某一轮另开一条继续写"的用法，留着只是维护成本。血缘读取、
> 委派子运行、删除时的血缘连带都保留。

### 消费方

| 消费者 | 用途 |
|--------|------|
| `ws_agent_sessions.py:51`（`GET /sessions/{id}/history`） | 经 `project_context.get_chat_history()` 由事件流派生对话 |
| `ws_agent_sessions.py:127`（`DELETE /sessions/{id}`） | 整文件下线事件流（执行中 409、锁内 unlink） |
| `ws_agent_sessions.py:262`（`GET /sessions/{id}/events`） | 事件回放的 HTTP 出口 |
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
**注册了却没人引导它被调用，等于没有这条能力**（历史上正是如此：189 条请求里
129 条带着它，调用 0 次）。

引导它被调用的地方从 v3 起只有一处判据可写：`Tool.description`（随 `tools` 数组逐请求
递达）+ 它所属能力的 `tools` 声明。`[输出] 交付内容` 那一句保留，因为它讲的是
"被追问改动时不许凭记忆复述"这条跨工具协议，不是某个工具的使用说明。
⚠️ 不要再往 system 提示词里加一份 `[工具]` 清单——那正是本次改造删掉的东西，
理由与实测漂移写在 `backend/app/prompt_registry/capabilities.py` 的模块注释里。

契约测试：`backend/tests/test_chapter_versions_diff.py`（三态、FIFO 基准缺失、
不截断、无落盘产物、读无副作用、来源标记、Agent 工具消费端）。

---

## E3 — 能力包（Skill：Definition / Provider / Consumer 三段式）

| 段 | 实现 | 关键行 |
|----|------|--------|
| **Definition** | `backend/app/tools/skills.py` 的 `Skill` dataclass（L30-35：`name` / `description` / `default_enabled`）+ `Tool.skill` 字段（`tools/base.py:193`，默认 `"core"`） | `SKILLS` 注册表 L42-58 |
| **Provider** | `backend/app/tools/loader.py` 自动装载时按模块前缀标注归属，并登记到 skill_manager | `loader.py:75 get_skill_manager().register_tool(attr)`；映射表 `skills.py:61-65 _DIR_TO_SKILL`，推断函数 `skill_for_module_prefix()` L68（**未知前缀回落到 `core`**） |
| **Consumer** | 注入过滤 + 执行拒止，两处缺一不可 | `langgraph_agent/tool_schemas.py:30`（`is_tool_enabled` 决定哪些工具出 Schema）、`langgraph_agent/tool_runner.py:47-52`（能力包被禁用时拒绝执行，注释原文「防绕过注入直接调用」） |

三个内置能力包与工具数：**core 20 / knowledge 8 / web 2 = 30**
（2026-10-24 按 `backend-guardrails.md` §实跑校验命令 复测：`auto_load_tools()` 返回 30，
description 合计 5966 字，序列化后的 `tools` 数组 17070 字符。此前记的 27 少算了
`read_asset_version_diff`、28 少算了 §E4 带来的 `use_capability` —— 两次都不是算错，
是**加完工具没回来改这个数**，而这条数字唯一该等的就是实跑；第 30 个是 §E5 第二半的
`land_pending_proposals`，它同样是被实测读数（`auto_load_tools()`）而不是被记忆改过来的）。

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

## E4 — 能力面（capability：一条垂直能力一个文件，编译进 system 前缀）

E3 管的是"工具按开关装载"，它**没有**回答另一个问题：一条垂直能力（扫榜、短篇、跨章体检、
半成品导入）的触发条件、指令正文、工具面、上下文需求该写在哪里。v3 之前那四样散在
`agent_system.json` 的散文里（`[工具]` / `[写作流程]` / `[写作参考]` / `[写作规则]`），
而散文不是可装配的单元：不能单独开关、不能只在命中时装载，还会与 `Tool.description` 各说各话。

| 段 | 实现 | 关键位置 |
|----|------|--------|
| **单元** | 一条能力 = 一个 PromptAsset：`prompts/capabilities/*.json`，`task_type: "capability"`。frontmatter 是 L1 元数据（`capability_id` / `name` / `trigger` / `resident` / `tools` / `context_sections`），body 是 L2 指令 | `capabilities/_asset_to_capability()` |
| **编译** | L1 目录 + resident 正文 + 挂载清单，按资产签名缓存（配置一变重建，不变逐字节复用） | `capabilities/compile_capabilities()`、`render_catalog()`、`build_capability_sections()` |
| **装配** | 由**资产自己的 frontmatter** 声明是否装配（`assembles_capabilities: true`），`render()` 注入 `capability_catalog` / `capability_bodies` | `prompt_registry/registry.py` §render 第 2 步 |
| **装载（L2）** | `use_capability(capability_id, release?)`：本轮经工具结果递正文，此后每轮由动态上下文续；激活态折自事件流（`capability/change`），无旁路容器 | `tools/atomic/capability_tools.py`、`capabilities/fold_active_capabilities()`、`agent_node._build_dynamic_context` |
| **校验** | 幽灵工具（声明了调不动的）与孤儿工具（注册了没人引导的）= **启动期**硬失败 | `capabilities/check_tool_surface()` ← `main.py` 在 `auto_load_tools()` 之后 |
| **挂载** | 每轮注入哪些上下文段 = **resident ∪ 本轮已激活**能力 `context_sections` 的并集，顺序取 `BUILTIN_SECTIONS`；`agent_node` 不再手写清单 | `PromptRegistry.mounted_context_sections(active)` ← `capabilities/select_context_sections()` |

三级渐进披露（对齐 Agent Skills 标准的 L1/L2/L3）：

| 级 | 内容 | 何时进上下文 | 实现 |
|---|---|---|---|
| L1 | `name` + `trigger` | 常驻 system，预算帽 = 窗口 1%，超了抛而不截断 | `render_catalog()` |
| L2 | 能力正文 | resident 常驻；非 resident **命中才进**：激活那一轮在工具结果里，之后每轮在 `## 已装载的能力说明` | `use_capability` + `PromptRegistry.continuation_bodies()` |
| L3 | `refs/*.md`、`rules/*.json` | 正文点名时 `read_file` | 盘上，不进 prompt_registry |

L2 这条路的两处时机是**互斥**的，不是重复：`_build_dynamic_context` 每轮只在工具循环
开始前算一次，所以本轮刚激活的那条此刻只存在于工具结果里，而上一轮激活的那条
下一轮只存在于上下文里。同一份请求永远不会带两份同一说明书 —— 这条由
`tests/test_capability_activation.py::test_dynamic_context_built_before_activation_has_no_copy`
钉住（有人把上下文改成每轮重算时会红）。之所以必须由系统续期而不是让模型再读一遍：
工具轮的中间消息不进跨轮历史，不接手的话"我在写短篇"这件事第 2 轮就消失，
症状是模型悄悄换回长篇的调子，而作者只看见"写着写着不对了"。

五条立场是有意的取舍，不是遗漏：

1. **工具数组不因能力裁剪**。DeepSeek 前缀缓存按整条请求前缀的字节自动匹配，`tools`
   序列化后位于最前，动它就废掉其后全部缓存（命中 0.02 vs 未命中 1.0 元/M，差 50 倍）。
   而 31 个工具（2026-10-30 实跑，第 1 刀的 `edit_world_bible` 是第 31 个；2026-10-24 那笔是 30）
   刚够到"挑对工具开始退化"那个 30–50 区间的**下沿**，远没到按需检索才回本的数百量级。
   这条由 `test_capability_registry.py::test_tool_array_is_not_filtered_by_capability`
   钉住——有人"顺手优化"时会红，而它该红。
2. **prompt 层不 import `app.tools`**：工具名由启动路径递进来。两个实测代价——
   ① 多处测试会 `reset_tool_registry()` 留下空单例，渲染于是取决于前一条测试跑过什么；
   ② 为自愈去调 `auto_load_tools()`，给 `test_asset_baseline.py` 那张**按函数名**连边的
   可达性图添了一条 prompt→loader 的边，一次就把"能撞上 409 的端点"从 30 灌到 49，
   含 6 条 broad-catch 假阳性。
3. **目录不过滤 skill 关闭状态**。今天 `skills.py` 未初始化即全启用、也没有配置入口，
   这条路是死的；一旦真开能力包开关 UI，目录必须同样按 `enabled_tool_names()` 过滤，
   否则会广告一个调不动的能力。缺口记在 `capabilities.py` 模块注释里。
4. **`resident` 是形态开关，不是优先级**。只有 `chapter-dialogue` 常驻（它就是作者对话本身），
   其余四条**只在目录里占一行**，正文靠 `use_capability` 装载。曾经非 resident 的正文也常驻
   system（那等于"垂直能力还是塞在主 Agent 提示词里"）；也曾经由 `write_short_story`
   与 `scan_market` **各自再返回一份流程文本** —— 那是说明书的第二份副本，v2 起两处都归一了：
   说明书只在能力的 body 里，工具只做自己算得准的那块（类型规格 / 榜单解析）。
5. **不做 `io_contract` / `delegatable` 字段**（P5）。对照实验（arXiv:2609.09233）的结论是
   包里有清晰输入输出契约时子代理执行才赢，无契约时上下文内执行在所有模型上都不逊色 ——
   今天填进去只会是一个恒假旗标。

当前五条：`chapter-dialogue`(resident) / `market-scan` / `short-story` /
`cross-chapter-audit` / `reverse-import`。上下文段与挂载项已**等集**（P3）：
`BUILTIN_SECTIONS` 的 12 段全部被某条能力认领，"注册了没挂载"的已知欠账集合被钉成空集。
其中 `current_time` 是 v2.7 为「几点啦」那条加的第 11 段（`ARCHITECTURE.md` N25）：它是其余各段
的公共坐标系，**必须排注册表首位、且只能待在动态上下文** —— 一个每轮都变的值漏进 system，
DeepSeek 那条按请求前缀字节匹配的缓存当场整段作废（0.02 → 1.0 元/M）。
这条红线不是自然规律会自动维持，所以钉在
`tests/test_clock_authority.py::test_the_time_never_enters_the_static_system_prefix`。
其中 `plot_phase` 不是被挂载而是被**删除** —— 它读的 7 个字段全仓只有
`create_initial_state` 里的一组常量写入，挂载等于每轮对每本书宣称"当前铺垫期、
角色好感度 50/100"；`chapter_context` 则并入 resident 认领，同时删掉那 3 行
"这不代表用户要写下一章"的防御散文（`current_context` 每轮已经给出定位锚，
指代绑定归 `[核心准则]` 管 —— 一条事实能解决的事不该再花三行散文防着）。

契约测试：`backend/tests/test_capability_registry.py`（幽灵、孤儿、空注册表、逐字节静态、
目录排序与预算、第二份清单、挂载唯一来源与零欠账、激活新增段与顺序无关、数组不裁剪）与
`backend/tests/test_capability_activation.py`（正文进工具结果而不进 system、
激活前上下文无副本、跨轮续期恰好一份、release 止血、常驻不重发、重复装载回指针、
错 id 回真清单、激活不裁数组、说明书单产地、折叠是纯函数）。

---

## E5 — 落地通道（待审提案的授权与执行）：规格与判据，**两半均已落地**

> ⚠️ **2026-11-10 语义翻面（`creation-scenarios.md` §6.9 v1.25）之后，本节只有"第二半"作废**：
> 「对话通道」那套（`land_pending_proposals` 工具 + `pending_approval` 一次性凭据 +
> 前端那枚「同时保留本章 N 处待审改动」勾选框 + `approve_land_pending` 请求字段）
> 已整块删除 —— 改动既然当场落盘，就没有"未落地的改动"需要授权去落地，
> 而"勾一下把 N 处写进正文"反而成了一条作者没看过逐处 diff 的改写入口。
> 更要紧的是它会**反向生效**：`land_proposal` 现在写的是**原文**。
>
> **仍然有效、且是这一节真正的遗产**：契约 1「处置这条链只有一处实现」（现在读作
> "退回原文只有 `land_proposal` 一处"，三个写盘端点共享）、契约 2 版本归属必须取账目自带的
> `(session_id, turn_seq)`、契约 4 三态绝不半成功报成功、契约 5 幂等，
> 以及 §病灶 那整段取证（**90 次成功写入 81 次停在待审、而 29 个工具零采纳入口**——
> 那组读数正是"作者要的从来不是逐次点头，而是必然看得见"的第一手证据）。
> T1–T9 里凡以"没有凭据就落不下"为前提的条目随通道一起失效，`tests/test_pending_landing.py` 已删。
> 改动这条通道前先读本节 + §6.9，两处的口径以 §6.9 为准。

编号登记在此是因为它是 R1 的直接推论：**"作者批准了"是一个事实，事实只能有一个产地。**
当时（2026-10-23 立项）这个事实在系统里根本没有产地 —— 所以它被当成了模型的一句话。

本节仍是这条通道**唯一的规格与判据来源**：下面的契约表、三条不变量、T1–T9 清单，
以及"落地时订正本规格自己的不准"那几处，都是实现方（含未来的改动者）必须遵守的口径。
改动这条通道前先读这一节，不要另起一套判据。

### 病灶（实测，不是推论）

读数来自 `~/.novelai/projects/372bf698/.novelai/agent/events/` 全部 7 条流
（**84 轮 = 主链 33 + fork 流 50 + 委派子会话 1**；220 次 LLM 请求），四份只读探针：
`/tmp/probe_dialogue_act.py`、
`/tmp/probe_short_reply_shape.py`、`/tmp/probe_pending_confirm_loop.py`、
`/tmp/probe_gate_scope_ratio.py`（最后一份是前三份的**分母订正**，见下）。
快照含目录项与 `mtime_ns`，跑完**新增 0 / 删除 0 / 变化 0**（129 文件、今日改动 4 文件，前后一致）。

**① 先排除一个假设：对话行为识别没有坏。**
`## 你最近一次回复` 那个锚点在 **33/33** 轮真实请求里全在场（缺席原因集合为空）。
作者说「确认」「批」「动手」「全部放行」，agent 几乎每一轮都**动手了**。
所以 `[核心准则]` 那三条准则（确认即执行 / 反馈识别 / 指代绑定）不是这次的症状源。

**② 它动手之后拿不到结果。** 审阅闸门 `_review_gate`（`file_tools.py:222-336`）把
**已有章节正文**的每一次 `edit_file` / `write_file` 变成 `prop_*.json`，不落盘。
按射程分桶（只数**写进 `chapters/chapter_*.md` 且成功**的调用）：

| 下落 | 次数 |
|---|---|
| 章节文件 → **停在待审** | **81** |
| 章节文件 → 落盘 | 9 |
| 非章节文件（记账/大纲，射程外、本就不该拦） | 30 |
| `create_chapter` 成功（建章按定义就是新建 ⇒ 射程外；参数里不带路径，探针单独归一类） | 11 |
| 失败（既没落盘也没提案） | 16（`edit_file` 11 / `json_edit` 4 / `create_chapter` 1） |

（两把探针交叉对得上：v4 按工具名数出 `edit_file` 65 + `write_file` 16 = **81 停在待审**，
与 v5 按路径分桶的 81 同数；落盘侧 30 非章节 + 9 章节 + 11 建章 = 50，
与 v4 的 13 + 21 + 11 + 5 = 50 同数。不一致的是**分母该不该含那 30 + 11**，v5 才是对的口径。）

⇒ **闸门射程内 90 次成功写入里 81 次停在待审 = 90%。**
> ⚠️ **2026-10-27 复核（`ARCHITECTURE.md` N28）**：这批数**含分叉副本**（`fork()` 把父本历史
> 逐字复制进新文件，保留原 `seq`）。按血缘头剔掉副本后是 **60 待审 / 9 落盘 = 87%**，
> 而 81/20 这两个原始格子在**未去重**口径下被 `services/analytics/craft_loading.py` 逐格复现
> （落盘侧那 9 次一模一样，虚高全在待审那一侧）。**这一条的设计结论不变**（闸门那条路
> 是绝对多数，装载提醒必须挂上它），变的是绝对数与那个百分比。
⚠️ 那 9 次"落在章节文件上却没被拦"含三种合法放行：`write_file` 建了一个新章文件
（`existed=False` ⇒ 闸门按设计不拦）、正文与原文无实质差异、`auto_landing_eligible`
（AI 建且作者从没手改过）。它们都**不是**"闸门放过了同一条改动"，
所以不能反过来说闸门只拦 10% —— 这个数是上界含噪的，但它噪在**分母偏大**而不是偏小：
真实拦阻率只会 ≥ 90%。

> **这里更正一次**：前三份探针给的读数是 `81/115 = 70%`，那个分母错了 ——
> 它把 30 次非章节文件的写入也算进了"闸门该拦却没拦"的分母，而那些**本来就在射程外**。
> 错因也记一下：我最初想用 `tool/result` 里的结构化键（`chapter_no` / `existed` / `gated`）分桶，
> 读码否决 —— `record_tool_result(result: str)`（`event_log.py:706-719`）那个字段是**字符串**，
> `gated` 只活在内存里的 `tool_calls_log`（`agent_node.py:1390-1401`），事实源里没有这些键。
> 射程只能由 `tool/call` 参数里的文件路径判。

fork 流 50 轮里：20 轮作者说的是确认词、**36 轮的回复带"待审/未落盘"、
17 轮的回复是一份"核盘/取证"报告**，最长一条催稿链连着 3 轮。

**③ agent 够不着采纳，且没被告知采纳在哪。** `app/tools/` 那 29 个工具里**没有任何一个**
能采纳提案（立项时的读数；第二半落地后是 30 个，第 30 个正是补上的那一个）；
`apply_hunks` 在工具层零调用。唯一的写盘路径是
`POST /chapter/proposals/apply`（`project.py:1201`），调用者是**作者点按钮**——
`chapter_proposal.py:167-171` 把这一点写成了设计理由（"采纳是作者的 HTTP 动作，
那一刻根本不在任何轮次之内"）。而前端**已经有**批量把手：
`proposal.store.ts:235 acceptAll` + `ProposalInlineBar` 的「全保留」按钮
（⚠️ 订正一处易读错的细节：那两个快捷键 `cmd+shift+[` / `]` 只管**上一处/下一处**跳转
（`shortcuts.ts:25-26`），**「全保留」没有快捷键**，是鼠标-only 的——所以"作者一键放行"
这一键存在，但要作者看见那条栏并且点到它）。

于是这一条链闭合成了作者看到的"答非所问"（真实会话第 15–16 轮）：

| 作者说 | agent 做了什么 | 它交付回来的 |
|---|---|---|
| 「确认」 | 15 次工具（12× read_file + 3× edit_file） | "7 处改动一处未落盘。所以'待审'不是中间态，是真没写。" |
| 「我批了」 | 27 次工具（8× grep + 6× extract_chapter_l1 + 3× edit_file…） | "我现在逐章核盘取证…全部 13 处已落盘。" |
| 「全部放行」 | 核盘 | "第 6 章那 3 处仍在待审状态，磁盘是原文" |

**根子在一行回执上**（`file_tools.py:330`）：

```
磁盘上仍是原文，作者逐处同意后才会写入。
```

它没说是**哪条通道**的同意。模型据此认为"作者同意了就该落盘"，于是作者下一句「确认」时
它只能去核盘，再把系统自己造的矛盾当发现汇报回去。这与 §E4 那个病灶同族——
**回执对模型许了一个模型这条通道兑现不了、也观察不到的动作**。
而 `[核心准则]` 里"确认即执行"那句是在替这个缺口打散文补丁。

**④ 服务层还有一条现成的不对称**：批**拒**有跨章入口 `change_task.py:564 discard_task_proposals`，
批**采**没有对应函数（只有单份 `apply`）。作者能整批说"不要"，却不能整批说"要"。

### 有意不做的一件事：对话行为分类器（原 P4）

这一条**被上面的读数否决**，登记在此是为了别让它被重新提出来：

- 它要治的病（指代绑错、把确认当新指令）实测**不存在**：锚点全在场，确认词几乎每轮都触发了动作。
- 它治不了真正的病：作者的话被正确理解了，只是**没有对应的可执行动作**。
  再准的分类器也只是更精确地许一个兑现不了的诺。
- 成本可承受（命中率 93.7%，220 次请求全量折算 1.480 元），但每轮多一次往返是给
  桌面端的延迟，而收益为零。
- 顺带一条实测：主链那 33 轮里，prompt 的三张封闭词表**只盖住 2 轮**（1 轮 confirm + 1 轮 feedback，
  reference 0 轮），另有 **13 轮是 ≤8 字且三张表一张都不落**（「动手」「我批了」「全部放行」「提」
  「该」「retry」「几点了」），剩下 18 轮是长指令。
  ⇒ **封闭词表不是这道题的解**；换成一个用词表判定（或训练）的 router 会把同一个洞搬进新代码。

若将来要重启这个讨论，先带来新的读数（什么样的话被理解错了，且错误落在语义而不是落地上）。

**编号影响**：这一节顶替原 P4 的位置（§E4 取舍第 5 条引用的"P5 做 `io_contract`"、
以及后面 P6 的能力 fixtures，编号不变）。整条路线因此是
P1 能力单元 → P2 L2 装载 → P3 上下文装配 → **P4 = E5 落地通道（两半均已落地）**
→ P5 输入输出契约与委派阈值 → P6 能力 fixtures 进 CI。

### 规格：两半，第一半零风险

**第一半｜把话说准**（✅ **已落地 2026-10-24**，改文案不改能力面；判据
`backend/tests/test_pending_channel_disclosure.py`，落地时 7 条，第二半后 **9 条**）

实测一条前置事实：全份 `agent_system.json` 里"闸门/提案"只出现在 **`delegated` 那一支**
（L21「审阅模式下改动转提案」，讲给被派出去的子 Agent 听）；作者对话那一支的 `[核心准则]`
四条（确认即执行 / 反馈识别 / 指代绑定 / 提议要具体）**一条都没提审批通道在哪**。
resident 能力 `chapter-dialogue` 的正文里 `提案` / `待审` / `保留` / `闸门` 四个词也**零命中**
（grep 实测）。也就是说模型从头到尾没被告知过审批这件事发生在哪条通道上，
它唯一的线索是工具回执那一句、而那句没说出地点。
——**"确认即执行"这条准则被写在了一份根本没有确认通道的系统里。**

三处文案必须说清**同意走哪条通道**：编辑器顶部的「全保留」/ 逐处 ✓，**话不算点头**
（⚠️ 规格原文写的是"**不在对话框里**"——那是**第一半当时**的事实；第二半新增的发送勾选
就长在对话框里，这句话落地时必须改掉，见下面"订正本规格自己的不准"第三条）：

| 改哪 | 位置 | 为什么是那里 |
|---|---|---|
| 通道指南本体 | `prompts/capabilities/chapter-dialogue.json` 的 body（resident ⇒ 每次作者对话都在场） | §E4 已经定了"与作者对话的准则归这条能力"，写进 `agent_system.json` 就是又开一处手抄散文 |
| 闸门回执 | `file_tools.py:328-333` | 模型是在**这一刻**决定怎么回话的，指路要递到眼前 |
| 假完成补记 | `_PENDING_ONLY_NOTE`（`agent_node.py:484-487`） | 那一行是作者唯一看见的"本轮实际发生了什么" |

落地时订正三处本规格自己的不准（都朝"以盘上为准"改，不是朝文案改代码）：

- **逐处把手长什么样**：规格原写"逐处 ✓"是**对的**，而我第一版文案写成了
  "点「保留这一处」" —— 那是我从 `proposal.store.ts:49` 那句**注释**里抄来的，
  而界面上逐处**根本没有文字标签**：`proposalDecorations.ts:293-296` 是两个图标按钮
  （`ICON_CHECK` / `ICON_X`，`title` 才叫「保留这处改动」/「撤回这处改动」），
  而 196 行写明了为什么不摆字（"一排绿块上到处摆着'保留/撤回'四个字，比两个图标更难读，
  而且每一处都在重复同一句话"）。⇒ 判据新增一条
  `test_the_handoff_names_only_controls_that_exist_on_screen`：**文案里念的把手名
  必须能在前端源码里对上真的控件**——让作者去找一个不存在的按钮，与"同意后才会写入"
  却不说出地点是同一种失效（话是真的，指是错的）。批量那格「全保留」是真的
  （`ProposalInlineBar.tsx:188` 按钮文字）。
- **注释不是界面**：读一个组件的 docstring 只能知道它**想**表达什么，
  要知道作者眼睛能看到什么得读渲染出来的那一层（JSX 文本 / `title` / 图标常量）。
  这次两处文案都被这句注释带偏过一次，所以它被写成测试而不只是一句提醒。
- **行号会漂**：`file_tools.py:328-333` / `agent_node.py:484-487` 是规格当时的位置，
  落地后各自往下长；认锚点认的是 `_review_gate` 的返回 message 与 `_PENDING_ONLY_NOTE`
  这两个**符号**，不是行号。

代价也记一笔：`[改动怎么落地]` 给静态 system 加了 **516 字**（主 Agent 4224 → **4740**，
子 Agent 支在**这一刀里**一字不变，那段被 `{% if not delegated %}` 挡在外面）——
"一字不变"只对本节成立，§E6 那一节认知两支都得念。它长在缓存前缀上、
字节每轮稳定 ⇒ 不破坏命中，只在未命中那一次多付。计数见 `ARCHITECTURE.md` §3.2 同段。
⚠️ 这条账第二半又续了 **208 字**（⇒ 当时现量 **4948**；下一节 §E6 又给**两支各** +640 字，
现量以 `ARCHITECTURE.md` §3.2 为准），原因见下一节末尾：落地通道真多了一个入口，
那一节必须重写才能不说谎 —— 而它原先那句"两个入口都在对话框之外"恰恰被新入口打脸
（那枚勾选框就长在对话框里）。

目标行为：作者说「确认」时，agent 回"这 7 处在编辑器顶部点「全保留」一次生效"，
而不是去核盘然后汇报一个系统自己造的矛盾。这一半就能整类消灭症状。

这一半还顺手补上一个**可达性**缺口，它比"少点几次"更值钱：那条审阅操作条
**只在打开那一章、且那一章有待审项时才渲染**（`ProposalInlineBar.tsx:5-6` 原文
"它平时不渲染（无待审项 = 整条不占位），有待审项才出现"）。所以作者如果没打开那一章，
**那个把手对他不存在**——
而左侧的全书面板又刻意不做批量（§6.7）。今天没有任何人告诉他这件事，
`file_tools.py:330` 那句"作者逐处同意后才会写入"是他唯一的线索，而它没说出地点。

**第二半｜接通**（`land_pending_proposals` 工具 + 一次性授权凭据）（✅ **已落地 2026-10-24**）

授权必须由**代码可核对的事实**承载，不由模型引用的话承载。模型会挑一句作者确实说过、
但意思无关的话（例如作者那句「把第 3 章再顺一遍」被当成"批准落地当前章这 12 处"）——
逐字存在性核对挡不住这个，因为"这句话作者说过"为真而"这句话在批准这一批"为假。

三条不变量：

1. **授权是作者的一次显式动作，落在他那条消息上。** 前端在"发送"这一刻携带授权
   （输入框旁一枚写着「同时保留本章 N 处待审改动」的勾选框，**默认关闭**），
   经 `POST /chat` 请求体的 `approve_land_pending` → 落进**不可伪造的** `user/message` 事件
   （该事件由传输层写，模型没有任何写事件流的工具）。
   **默认必须关闭**：默认开启等于把作者的每一条消息都当成一次整批放行，
   那会把"作者没看 diff 就点头"变成常态。
   ⇒ 落成：`ws_agent.py` 在**会话锁内**调 `pending_approval.mint()` 快照，写进
   `save_chat_message(..., metadata={"land_pending_approval": 记录})`。锁内而不是端点入口，
   是因为等锁那几秒里上一轮可能刚提出新改动，在锁外快照会把作者**没看见过**的那一批
   算进他的点头里。勾了开关却没章可锚（没开书 / 定位不到章节）⇒ **不铸凭据并 warning 说清楚**：
   作者以为他批过了，而界面上再没有第二个地方会告诉他这次没批成。
2. **凭据一次性。** ⚠️ 规格原写"绑 `(session_id, turn_seq)`、短 TTL、消费掉就永久失效"，
   落地时**改成了更小的机制**：凭据本身不记状态、不需要 TTL、也不需要一张"已消费"表 ——
   它带的是**按下发送那一刻那份 proposal_id 清单的快照**，而"一次性"由两件已经存在的事实保证：
   · 本轮里模型新提的改动**不在这份清单上** ⇒ 落不了地（这才是一次性的实质：
     授权覆盖的是作者当时看见的那一批，不是"本轮我做的所有事"）；
   · 落地会把清单里的提案从 store 消费掉 ⇒ 同一份凭据第二次来就是"这批已不在待审"（契约 5）；
   · 作者再发一条新消息，`read()` 只读**最后一条**作者消息 ⇒ 旧凭据自动不可见。
   新增的 TTL 字段与消费表都是**第二份事实**（违反 R1），而被删掉的只是规格里那句想象。
3. **范围不由模型指定，也不跨章。** 工具**不接受** proposal_id / chapter / hunk 参数；
   它落地的是"**作者当前打开那一章**在这条会话下悬着的提案"——与 `proposal.store.ts:235`
   那个 `acceptAll` 同一个射程（它按 `chapterId` 取）。模型能选时机，选不了对象，
   也选不了"多章一起来"。
   ⇒ 落成：`land_pending_proposals` 的参数面是**零**（连章节号都不收，章节从凭据里读），
   `tests/test_pending_landing.py` 用 AST 钉住这一点。同批**否决**了一个便利的入口
   `land_chapter_pending`（按章整批落）：它的语义比凭据快照宽一档 —— 会把作者**没看过 diff**
   的新提改动一起落进稿子，正是不变量 2 要挡的那件事；留着就是 `timezone.py` 那个
   "自称管住了、其实没人读"的同形错。

由此得到的保证：**一个在幻觉里认为"作者已经批准了"的模型，落不下任何一个字。**
它只能调一个被拒绝的工具，然后照实说。

#### ⚠️ 与一条既有成文决定的关系（不推翻它，是它的另一半）

`creation-scenarios.md` §6.7 与 `ManuscriptChangesPanel.tsx:11-12` 写着同一句话：
**"一处改动要不要，只有对着那一段的作者能判断"** ⇒ 全书面板刻意不做"一键处理全部"。
本节的批量落地**不能**被读成对那条决定的翻案，两者的边界是**作者当时对着什么**：

- 全书面板的"一键保留"违例，因为作者面前是一串计数，不是那些段落；
- 而 `ProposalInlineBar` 的「全保留」**不违例**，因为那条栏长在**正文之上**、
  那些红绿块就渲染在作者眼前的原位（`ProposalInlineBar.tsx:2-9` 原文："位置在编辑器顶部、
  正文之上：改动是一路往下读的，处理到第 20 处时『全保留/全撤回』不该已经滚出屏幕"）。

⇒ 不变量 3 的"不跨章 + 只作用于当前章"就是为了**复现这个前提**：作者说话时对着的那一章。
一旦有人想把它扩成"这一轮改的所有章一起落"，那就撞回 §6.7，本节不支持。

顺带一条诚实的修正：**这条缺口的作者负担比想象的轻**（每章一次「全保留」，不是每处一次点击），
所以第二半的**主要收益不是省点击，而是消掉那一类自相矛盾的汇报**——
把"agent 报告了一件系统自己造成的矛盾"变成"agent 说出了一件真的事"。
真正的负担在**第一半**就能拿掉大半：作者不知道那个把手存在（它只在打开那一章时才出现），
而 agent 从来没告诉过他。

### 契约（实现时必须满足，违反任一条即为本仓最贵的那类失效）

| # | 契约 | 违反的后果 |
|---|---|---|
| 1 | 落地必须复用 HTTP 那条 service：把 `project.py:1201-1290` 的采纳逻辑抽成服务函数，端点与工具**同调一处** | 两份采纳实现，一份改了冲突判据另一份没改 ⇒ 同一个提案点按钮成功、走对话半写 |
| 2 | 版本记录沿用 `save_content(force_version=True, version_source="pre_accept", version_attribution=提案自带的那对)` | 归属被盖成当前轮 ⇒ 作者的一次点击记到别人那轮头上（`chapter_proposal.py:167-171` 明令禁止的那件事） |
| 3 | **不许出现第二个 `gated` 判据产地**：工具只消费 store 的事实，不自算闸门 | 已有封条会红：`test_rejection_ledger.py:765-796`（`assert len(producers) == 1`） |
| 4 | 三态如实回：`applied N` / `conflict（作者已改掉原文）` / `gone`，**绝不半成功报成功** | 与 `acceptAll` 前端那条"少算比多算危险"同一个理由（`proposal.store.ts:247-250`） |
| 5 | 幂等：同一批落两次，第二次必须报"这批已不在待审"而不是报错也不是重写 | 模型重试是常态 |
| 6 | 新增工具必须挂进某条能力的 `tools`（resident 那条），否则启动期被打断；必须登记 `presentation.py` 呈现句；必须进 `test_tool_presentation` | §E4 的三条封条本来就为拦这个而存在 |
| 7 | 不新增事件类型、不新增存储：落盘是 `version_saved`，授权是 `user/message` 的 metadata | R1 的"事件类型只增不造第二份事实"纪律 |
| 8 | `services/analytics/decisions.py` 对这条新通道**零改动**即正确计数（`ACCEPT_SOURCE = "pre_accept"`，`decisions.py:32-36`） | 若读数不对，说明第 2 条被违反了，先修第 2 条而不是补一个桶 |

八条在 2026-10-24 全部满足，钉法与实现落点：

| # | 实现落在哪 | 钉住它的判据 |
|---|---|---|
| 1 | `services/chapter/proposal_landing.py::land_proposal`（唯一落地实现）；端点只剩"状态 → HTTP 码"的翻译层 | T5 两条（同调一处 + 端点里不再有第二份 `apply_hunks`） |
| 2 | `land_proposal` 里 `version_source="pre_accept"` + `version_attribution=(提案.session_id, 提案.turn_seq)` | T6；产地唯一性另有 `test_author_decisions.py::test_the_accepted_label_matches_the_service_that_writes_it` |
| 3 | 工具只消费 store，不自算闸门 | `test_rejection_ledger.py` 那条 `len(producers) == 1` 仍绿 |
| 4 | `Landing.status` 六态（`applied`/`conflict`/`gone`/`not_found`/`unreadable`/`version_backup_failed`）；部分落地只消费选中的那份 | T7；端点与工具各自翻译成人话 |
| 5 | 重放同一批 ⇒ `not_found` 路径回"这批已不在待审"（不是 404 也不是第二次写） | T3 |
| 6 | 挂进 resident 能力 `chapter-dialogue` 的 `tools`；`presentation.py` 有三态呈现句 | `test_tool_presentation` + §E4 三条启动期封条 |
| 7 | 零新事件类型、零新存储：凭据住 `user/message.metadata.land_pending_approval`，落盘仍是 `version_saved` | T6；`docs/data-sources.md` 已登记这条格式变化 |
| 8 | `decisions.py` 一行没动 | T8（同一份事件流跑前后计数一致） |

⚠️ 契约 1 落地时**顺带搬掉了一条既有封条的家**：`test_the_accepted_label_matches_the_endpoint_that_writes_it`
原本在 `project.py` 里扫 `pre_accept` 这个字面量，实现搬家后它该扫的是服务模块。改名成
`..._matches_the_service_that_writes_it` 的同时把尺子从**字符串扫描升到 AST**（只认
`version_source=` 这个关键字实参）—— 因为按字符串扫的第一版把 `decisions.py` 里那句
`#:` 注释也算成了"第二处产地"，这是本仓**同一族失效第四次**（前三次见 N25 与
`docs/backend-guardrails.md` §时刻的口径）。**每次的处置都是升尺子层级，不是放宽判据**：
为了变绿而删掉的若是证据，下次就没有证据了。

### 残留风险（登记，不假装它被消掉了）

一次性凭据由前端铸造，而后端是桌面进程——本机理论上能伪造。
但威胁模型是**误伤**（模型自作主张落盘），不是**敌对本地进程**；
默认关闭 + 绑"按下发送那一刻的 proposal_id 快照" + 范围锁死在"作者当前打开那一章"
这三条已经把误伤压到"作者这一轮真的在那一章上点过一次，而那一章的红绿块就摊在他眼前"。

最后这半句是关键的收窄：不变量 3 把射程定成**当前章**之后，§6.7 那条
"只有对着那一段的作者能判断"就从**风险项**变成了**前提**——作者说话时正文里那些
改动就渲染在他眼前，点「全保留」与在对话框里打「确认」是同一个视觉现场。
反过来说：**任何把射程扩成"这一轮改过的所有章"的改动都会把这个前提拆掉**，
那种改法不在本规格内，要重新论证。

仍未解决的一件事照实登记：作者可以在**不展开逐处 diff** 的情况下点批量保留
（今天的 `acceptAll` 本来就能这么做，这条不是新通道带来的）。本节不解决它，
也不假装解决了；要解它得先有"作者看了多久/展没展开"的读数，那是另一条埋点。

### 契约测试清单（✅ T1–T9 已全部落成）

| 编号 | 判据 |
|---|---|
| T1 | **没有凭据就落不下**：直接调 `land_pending_proposals` ⇒ 零写入、零版本快照、回执说明原因 |
| T2 | **模型引用作者原话不等于授权**：工具**根本没有**引用参数，模型只能在回话里声称"作者已确认"——此时若无 metadata 凭据，落地仍被拒绝（这一条是这一节的核心，防的就是"存在性核对被当成授权核对"：让模型能传原话，就等于把裁决权交回给它） |
| T3 | **凭据一次性**：连调两次，第二次拒绝；两条作者消息之间的凭据不跨轮可用 |
| T4 | **范围不可指定、也不跨章**：工具的 schema 里没有 proposal_id / chapter / hunk 参数（AST 级封条，同 `test_the_analytics_layer_never_writes` 的手法）；且给定"两章都有待审"时，它只动当前章那一半，另一章的 `prop_*.json` 一字不动（这一条就是 §6.7 那条成文决定的守门测试） |
| T5 | **单一采纳实现**：端点与工具都调同一个服务函数；封条断言 `project.py` 里不再出现第二处 `apply_hunks` 调用 |
| T6 | 真链：带凭据的作者消息 ⇒ 那批 `prop_*.json` 消失、磁盘正文等于 `apply_hunks` 的结果、`pre_accept` 快照在、归属 = 提案自带 |
| T7 | 冲突：落地前作者改了那段 ⇒ 回 `conflict`，正文不被覆盖，提案仍在 |
| T8 | 作者决策读数在接通前后口径不变（同一份事件流跑 `compute_author_decisions`，accepts 不重计也不漏计） |
| T9 | **第一半的文案判据**（✅ 已落 `tests/test_pending_channel_disclosure.py`，第一半 7 条、第二半后 **9 条**）：resident 能力 `chapter-dialogue` **渲染后的 system** 里必须出现"通道 = 那一章编辑器顶部「全保留」/ 逐处 ✓"这句话，且 `delegated=True` 那支必须没有它。落地前 `提案` / `待审` / `保留` / `闸门` 四词在该正文里**零命中**（grep 实测），所以这条在改文案之前写出来就是红的 —— 它是第一半的验收位，也是防止那句指路被下一次 prompt 压缩顺手删掉的封条。断的是**渲染产物**而不是源文件文本（与 P3「注册 ≠ 挂载」同族：写在某个文件里的一句话，模型可能一个字都读不到）。同批多出一条本规格没预料的判据：**文案里念的把手名必须能在前端源码里对上真的控件**（第一版写的"点「保留这一处」"是从 `proposal.store.ts:49` 的注释抄的，而界面上逐处只有图标） |

### 落地时订正本规格自己的不准（第二半，四条）

都朝"以盘上为准"改，不是朝文案改代码：

- **不变量 2 原先要求"绑 `(session_id, turn_seq)` + 短 TTL + 消费即标记"**：这三样在实现里
  全部**不需要**，而且造出来就是第二份事实（凭据表、TTL 字段都不在事件流里，
  还得为它们新开存储 ⇒ 违反契约 7）。真正的一次性由"快照清单 + 落地会消费提案 +
  `read()` 只认最后一条作者消息"这三件**已存在**的事实给出。规格里那句是设想，
  盘上的是机制 —— 已按盘上改写（见上面不变量 2）。
- **`test_the_accepted_label_matches_the_endpoint_that_writes_it` 的家随契约 1 搬走**：
  封条断的是"这个字面量出自哪里"，实现抽进服务函数后它必然变红。改名 + 换家 +
  升尺子（AST 认 `version_source=`），**没有放宽判据**；并加了"解析失败的模块必须报错、
  不许 skip"这一句，否则尺子会因为读不到而"通过"（同族第四次，见上面契约表下的 ⚠️）。
- **第一半那句文案在第二半落地后当场变成谎**：它写的是"点头只有两个入口，**都在对话框之外**"，
  而第二半新增的那枚勾选框**就长在对话框里**（`ChatInputBar.tsx` 输入区上方，
  `checked={approveLandPending}`）。判据（T9）当时仍绿 —— 它只钉"这句话在场"，
  钉不出"这句话还真"。⇒ 三处文案全改写（正文 / 闸门回执 / `_PENDING_ONLY_NOTE` 都补上第二条入口，
  并把判据从"不在对话框里"换成"**话不是点头，点一下或勾一下才算**"——这才是那条区分本身），
  另补两条判据：第 8 条钉"新通道不许让旧区分变成谎"、第 9 条反向钉那句失效措辞不许回来 +
  认前端真的在渲染那枚开关。静态 system 因此 **+208 字**（当时现量 **4948**），其中相当一块是返工。
  教训登记进 `docs/backend-guardrails.md` §能力面第 6 条：
  **改能力面时必须回看写在能力正文里的那句话，文案的失效不是编译错误，不会自己报**。
- **那枚开关的真名带处数**：界面上是 `同时保留本章 ${pendingHunks} 处待审改动`
  （`approveLandPending.ts:47`），不是"同时保留本章待审改动"。同一族错（控件名对不上盘上）
  第二次差点再犯，所以文案里统一写成「同时保留本章 N 处待审改动」并注明 N 是当下处数。

---

## E6 — 创作认知层（agent 凭什么判断"这本书现在怎么样"）：规格、第一刀、第二刀与其补、第三刀两口、E 条第一小口、镜子读数、料的去留第一小口、换轨（影响面台账）

编号登记在此是因为它同样是 R1 那条基座约束的推论，只是换了对象：
**"这本书的情绪供给断了"也是一个事实，事实只能有一个产地，而且必须有读者。**
E5 管的是"作者批准了"这一个事实；E6 管的是**作品自身状态**这一族事实从提取到呈现的那条链。

这一节与 `creation-scenarios.md` 的 **R8**、`launch-checklist.md` 的 **L1-12** 是同一件事的三层：
R8 说"agent 是写手不是引导者"（根因），L1-12 排的是**引导作者**的施工次序（阶段 0–5），
本节排的是**agent 自己看得见什么**（认知的前置）。三处不互相替代，引用时认准层次。

### 病灶（实测，不是推论；2026-10-26 只读探针）

系统每章**花钱买回了白金判断最需要的那份观察，然后在落盘那一行把它扔了**：

1. **提取要求它**：`unified_extraction_prompts.py` 第 7 节要 `emotional_engine`
   （`core_emotion` / `intensity` / `trigger_pattern` / `emotion_curve` / `reader_hook`），
   输出 JSON 示例里也带着它（`:471-477`）。
2. **schema 不认识它**：`L1ExtractionResult`（`extraction_models.py:236-256`）没有这个字段，
   而写入走 `model_validate_json()` → `model_dump()`（`unified_index_extractor.py:163-171`）
   —— Pydantic v2 默认**静默丢弃多余键**，连一条 warning 都没有。
3. **白名单再吞一次**：`_extract_l1_raw` 的返回是一份显式白名单（`:219-235`），
   `atomic_unit` 落盘又是一份（`:342-363`）—— 两处都没有 `emotional_engine`。
4. **盘上的结果**（真实作品全部 2 部 / 11 份 L1）：**含 `emotional_engine` 的 0/11**，
   含 `style_features` 的 11/11 —— 后者活着只因为它恰好在两份白名单里被点名过。
5. **读侧把它当数据用**：`analyze_structure` 的三处正在读 `l1.get("emotional_engine", {})` ——
   情绪曲线表、节奏总览的"高强度章节（情绪≥7）: **0 章**"、爽点间隔与情绪趋势。
   ⇒ 模型每次调这个工具，读到的是**关于这本书的假统计**：
   "0 个高强度章节"会被理解成"这本书平淡"，而真相是"这一层从来没落盘"。
   而 `cross-chapter-audit` 能力的 trigger 明写着"（节奏地图、情绪曲线、黄金三章）"
   —— **一句对模型的许诺，其数据源是空的**。

这与本仓已登记过的两件事同族，且是第三次：`entities/relations` 曾被同一份白名单吞掉
（`tests/test_l1_relation_pipeline.py` 的文件头就是那次事故），faiss 实体库"喂进去的形态
与索引器读的键不匹配，`added` 恒为 0"（N13）。**同一条纪律反复失效，说明缺的不是这一次的修复，
是一次都不许再漏的对账判据。**

同批实测到的另外两处（都在 `analyze_structure` 这一条链上）：

6. **同名两产地**：`rules/golden_three_chapters.json` 的铁律讲的是"300 字内抛核心痛点 →
   压抑转折 → 第 3 章爽点爆发"，而工具里那个「黄金三章分析」量的是"前三章冲突数 ≥2、
   待回收悬念 ≥1"，docstring 还宣称检查"第一章前 500 字有钩子 / 主角第一章出场 /
   世界观不大量说明" —— 三条**从未实现**。一个名字对应两套东西，模型照着名字说话就会说错。
7. **description 广告了一个不存在的动作**：`analyze_structure` 写着"（如缺失会自动触发提取）"，
   而代码在 L1 为空时返回的是**错误 + 让模型自己去跑 `extract_chapter_l1`**（`:342-348`，
   那句 `# 尝试触发提取` 的注释同样过期）。工具语义的唯一产地是 `Tool.description`（§E4 立的规矩），
   它撒谎的下游表现就是模型重复调用、再把系统的沉默汇报成发现。
8. **判断用的词表和观测用的词表是两套**（这一条是作者给「情绪优先」那条认知时当场撞出来的，
   见下面"第二块"）：创作判断用**期待感 / 爽感 / 危机感 / 代入感**，而逐章观测
   `core_emotion` 的取值一直是"爽感释放 / 紧张好奇 / 意难平 / 治愈满足 / 愤怒复仇" ——
   **两边没有一个字相同**。后果不是不好看：模型对作者说"这段不推任何一感"，
   而系统给的情绪曲线按另一套词统计 ⇒ 判断与读数永远对不上账，而这两样本来该是同一件事的
   两侧（判据与它的观测）。

### 两条认知（作者给的口径，它们是上面那些判据要服务的对象）

这一节不只是修管道 —— 管道服务的是这两条判断口径。它们由作者在 2026-10-26 分两条消息明确给出，
原话照抄，因为**词表就是判据本身**：

- **「情绪优先级绝对高于文笔」**：读者追更的动力是"情绪体验的连续性"，不是辞藻。
  任何描写、设定、人物对话，**不能在当下章节推动「期待感 / 爽感 / 危机感 / 代入感」
  中的至少一项，就是无效内容**。
- **「agent 的认知起码是白金网文作家的水平，但要给作者足够自由度，而不是一个说教的编辑」**：
  这条划出了形态 —— 白金与编辑的差别不在懂不懂，在**说完之后选择权在谁手上**。
  编辑说"你应该先做 X"；白金说"按你现在这样开写，大概第 30 章要回头改设定，代价在这里——你定"。
  ⇒ 所以本节的认知只以**判断依据 + 提案**的形态存在，落地通道由 §E5 那道闸门兜住：
  agent 的判断永远不许绕过作者直接改盘。

`[情绪优先]` 的**落点**是 resident 能力正文（`chapter-dialogue` 那一节），而且**两支都要有**
（含 `delegated` 那一支）：被派出去写正文的那个子 Agent 同样在写，只给主 Agent 这条认知，
等于同一本书两种口径。它因此**刻意放在 `{% if not delegated %}` 之前**。
它不进 `agent_system.json`（那是第二份手抄副本，§E4 立过禁令），也不进 `refs/*.md`
（那会出现"命中才读到的那份"与"常驻那份"两种口径）。
**代价实跑**：静态 system 两支各 **+640 字**（主 4948 → **5588**、子 3843 → **4484**，
2026-10-26 `render("agent.system", {"core": {}})` 取 `.content` 复测；账目与分笔理由见
[`ARCHITECTURE.md` §3.2](../ARCHITECTURE.md)）。都涨在静态前缀上，字节每轮稳定 ⇒ 不碰缓存命中。

⇒ 第二条不变量因此有了可核对的形状：**四感既是判断词表，就必须同时是观测词表**。
本文件下面 T8–T10 钉的就是这件事，而不是"这句口号在不在"。

### 四条不变量

1. **模型被要求交付的每一项观察，都必须有产地能接住它，而读它的地方也得要点它。**
   写入这条链是**四道手逐手转交**：提取 prompt → schema → `_extract_l1_raw` 返回白名单 →
   `atomic_unit` 落盘白名单；**读侧（`.get()`）是它们的下游，不算第五道手，但必须与四道手对账**
   —— 少一环静默丢一格，多一环就是拿从没落盘过的东西做统计。
   四道手加读侧逐字对账，且**不许靠人记得改** —— 这是本节唯一的目的，其余判据都是从这条推出来的。
2. **"没测到"永远不许被印成"测到 0"。** 与 `StyleFeatures`（判不准留 `None`，不许填一个
   "看起来总不会错"的值）和 `decisions.py`（读不出的那块申报进 `unreadable`，不静默补 0）
   是同一条纪律的两个方向：写入侧不许伪造样本，读取侧不许伪造统计。
3. **一个名字一个产地。** 判据要么实现它，要么改名字，要么删掉那句宣称 —— 不许并存。
4. **判断词表 == 观测词表。** 模型用什么词判断，系统就必须用什么词统计；
   两套词各自演化成两条永不相交的流水线（病灶 8），而且**双方都不报错**。

### 契约（本节两刀必须满足）

| # | 契约 | 违反的后果 |
|---|---|---|
| 1 | `emotional_engine` 进 `L1ExtractionResult`，字段**无 plausible default**（`intensity` 是 `Optional[int]` 且无默认值，判不准 = `None`） | 少一个样本比一个伪造样本好得多；有了默认值，"这本书情绪强度 5"就成了系统编造的话 |
| 2 | 补回**两处**吞键（`_extract_l1_raw` 返回 + `atomic_unit` 落盘），只补一处等于没补 | 白名单漏一个键 = 上游所有工作归零，且**不报错** |
| 3 | 读侧（`_analyze_emotional_curve` / 节奏总览那三行）零覆盖时必须说"这一层没有数据 x/y 章"，**不许**输出只有表头的空表、不许输出 `0 章` | 模型把空表读成统计结论，然后当着作者说假话 |
| 4 | 四道手 + 读侧的对账判据落进 `tests/test_l1_extraction_contract.py`（AST，不是字符串扫描） | 本次是第三次同族失效；没有机器判据就一定有第四次 |
| 5 | 「黄金三章」这个名字只住一处：铁律在 `rules/golden_three_chapters.json`，工具那格改成它真的在量的东西（开篇三章密度）并删掉未实现的宣称 | 同名两产地，模型按名字说话就说错（与 §E5"控件名必须对得上盘上真有的东西"同族） |
| 6 | `analyze_structure` 的 description 改成如实描述（L1 缺失时报错并指向 `extract_chapter_l1`，不会自动触发） | §E4 立的规矩：工具语义唯一产地是 description，它撒谎 = 模型白烧轮次 |
| 7 | 不新增存储、不新增事件类型：`emotional_engine` 是 L1 文件里的一个键，落盘仍走 `save_l1` | R1 纪律；为一份观察新开一张表就是第二份事实 |
| 8 | 四感进 **resident 能力正文**且**两支都在场**（含 `delegated`）；它不进 `agent_system.json`，也不进 `refs/*.md` | 只给主 Agent ⇒ 同一本书两种口径；抄进 system 资产 ⇒ 第二份手抄副本（§E4 禁令）。⚠️ 这一条的"在场"判据在第三刀·第二口**升了层级**：认的是**本体被抄下来**那张形状（契约 18 要求的**指路**必然让字样多出来，按旧锚会把正确做法判成违规，见 `test_emotion_priority_doctrine.py` 的 D3′）|
| 9 | **判断词表与观测词表逐字相等**：能力正文 / 提取提示词的 `core_emotion` 取值 / `EmotionalEngine` 的字段声明，三处必须是同一集合；提示词末尾那份 **JSON 示例**也要落在集合内。⚠️ 后半句由第三刀·第二口补：**"旧词表不许回来"那把尺子扫整棵 `app/`，不扫这三处产地**（契约 23）—— 实测旧枚举活在 `tools/knowledge/short_story_tool.py` 的返回值里，只数已知产地的封条一直在真病灶上绿 | 示例与说明文字不一致时，赢的一定是示例 —— 本仓登记过的同族形状：口径写在正文里，行为跟着例子走（§E5「注释不是界面」）。**换了词表 ≠ 清了词表**：只扫"我认为该有词表的地方"，等于假设自己已经找全了产地 |

### 判据清单（T1–T10，落地时 17 条 = `test_l1_extraction_contract.py` 8 + `test_emotion_priority_doctrine.py` 9）

> ⚠️ 后一个文件**现在 12 条**（第三刀·第二口在里面加了 D4 组 T38/T39 与 D3 的镜像条，
> 见上面「第三刀·第二口」那张判据表）。这里写"落地时 17 条"而不是改成 20 条，
> 是因为这张表讲的是**第一刀那十条的形状** —— 计数以文件为准，别拿本节当总数（§6.13 那条老纪律）。

| 编号 | 判据 | 落点 |
|---|---|---|
| T1 | 提示词 JSON 示例的顶层键（减去 Python 侧补的那几个，例外清单显式列名）**== schema 字段集合**，双向 | `test_prompt_example_keys_equal_schema_fields` |
| T2 | schema 每个字段都出现在 `_extract_l1_raw` 的返回白名单里（AST 认那个 dict 字面量） | `test_every_schema_field_survives_the_raw_whitelist` |
| T3 | **读侧从 `l1` 取的键 ⊆ 写侧 `atomic_unit` 写出的键**（AST 认接收者，不认键名文本） | `test_read_side_keys_are_a_subset_of_the_written_keys` |
| T4 | 端到端：stub LLM 交付含 `emotional_engine` → 落盘文件顶层有这一格、五个键逐字对得上 | `test_extracted_l1_lands_the_emotion_engine_on_disk` |
| T5 | 零覆盖如实：给一批**没有**这一格的 L1（真实作品 11 份全是这形状），趋势/曲线/开篇三处必须说"没有数据"，且**当场免责** | `test_analyze_structure_declares_zero_instead_of_printing_zero` |
| T6 | `EmotionalEngine` 无 plausible default：空模型各项 `None`，且类体里不许出现 `default="爽感"` / `default=5` 这类伪测量 | `test_emotional_engine_has_no_plausible_default` |
| T7 | 名字单一产地：小标题不再是「黄金三章分析」、未实现的三条宣称不许回来、description 不许说"自动触发提取"（**认调用形状**：这一格里没有提取调用） | `test_the_golden_three_rules_have_one_home` + `test_the_tool_stops_promising_an_auto_extraction` |
| T8 | `[情绪优先]` 在**两支渲染后的 system** 里都在场（四感 + "无效内容"），反向对照 `[改动怎么落地]` 只在作者那一支 | `test_the_doctrine_is_in_both_branches_of_the_rendered_system` |
| T9 | **三处词表逐字相等**：能力正文那一节的成员、提示词的取值声明、JSON 示例、schema 字段说明 —— 集合相等且旧枚举不得回归 | `test_the_capability_body_declares_exactly_the_canonical_four` 等四条 |
| T10 | 依据与尺度不许被压缩掉（"情绪体验的连续性"、"当下这一章"、"不优先"、"凑数"四句都在），且相反措辞立墓碑 | `test_the_reason_survives_next_to_the_rule` 等三条 |

⇒ 上面这些判据的**验真方式**是变异，不是"跑过了"：把 `atomic_unit` 里那一格删掉，
T3 与 T4 当场红（`读侧在要这些顶层键，而落盘白名单没点它们: ['emotional_engine']` /
`又被吞了：落盘白名单没点这一格`）；把 `**意难平**（遗憾未偿）` 加回提示词的取值，
T9 当场红。**判据抓到的正是当初没抓住的那件事**，这才叫对上账。

### 第二刀（2026-10-26 落地）：让「强制」与「只读」两句话各自成真

第一刀接上了观测链，第二刀管的是**认知层的原料怎么真的进到上下文**。开工前只做了一件事：
把 7 份会话事件流全扫一遍（当晚记成"9 份"，真值 7：其中 **3 份是分叉副本、1 份是委派的子运行**
⇒ 作者直接发起的会话只有 **3 条**；另一部作品的 `agent/events/` 目录是空的）。`read_file`
记为 348 次，血缘去重后真值 **274** 次。

| 读数 | 当晚记的 | 血缘去重后（订正，见下面的「第二刀·补」） |
|---|---|---|
| 做了正文级写入的轮次里，本轮读过任何工艺料的比例 | **6 / 22 = 27.3%** | **6 / 22 = 27.3%**（分母本来就是去重过的，没变） |
| 读过料的那些轮里「先读后写」的比例 | **6 / 6 = 100%** | **6 / 6 = 100%** |
| `rules/`（正文措辞：「**强制**规则文件」）被读 | **13 次** | **9 次** |
| `refs/`（正文措辞：「**按需** read_file」）被读 | **5 次** | **3 次** |
| 13 份 refs 里从未被读过的 | **10 份** | **10 份**（"从未"不受副本影响） |
| 照每份料自己第 5 行那句「加载方式」去读的次数 | **0 次** | **0 次** |

⇒ 三行副本虚高（13/5、下面那句 348 次 `read_file` 真值 274）后来是由「第二刀·补」那条
可重算读数抓出来的 —— **探针没有判据替它兜底**，那两格当时就这么写进了设计依据。
结论没变：`rules/` 被读的次数是 `refs/` 的三倍，「强制」与「按需」那两个词真在改变行为。

三条结论，其中一条推翻了我自己的假说：

1. **时机不是问题，触发才是。** 一旦读就全在写正文之前 ⇒ 别去改工序顺序，要改"想不想得起来读"。
2. **措辞真的在改变行为，而那句措辞在撒谎。** 13 比 5 就是「强制」与「按需」两个词的产物；
   而全仓没有任何一处代码知道这一轮读没读过 ⇒ 「强制」零背书。模型于是可以（也确实会）
   回答「已按写作规则检查过」——那句话说的是它没有的东西。
3. **假说被证伪（登记它，别只登记赢的那部分）**：我以为每份料第 5 行自述的
   `read_file("data/writing_references/xxx.md")`（那不是白名单通道，照它读必然"文件不存在"）
   是漏读成因。实测**模型从没照它读过一次** ⇒ 13 份料的自述路径全是错的，但它是**潜伏的谎**，
   不是这 27.3% 的成因。修法照做（一句话的成本），只是不许把它说成病因。

顺带撞出一个真缺陷：`file_tools.py:382` 注释写着「两个目录为后端内置知识库（**只读**）」，
而 `json_edit` 有拦（`json_edit_tool.py:55`）、`write_file`/`edit_file` 走同一个
`_resolve_safe_path` 却**写侧零拦截** ⇒ 一次工具调用就能改掉所有作品共用的写作规则，
改的还是安装目录，作者不知道去哪儿恢复。

#### 三条设计选择（都不是顺手选的）

1. **状态不新建，从事件流现折。** `agent_node.py` 里明写着「那份清单是 tool/call + tool/result
   的第五种表示，已随投影切换删除。删掉，不要补回来」。所以「本轮读过哪些料」不挂 RunContext、
   不加模块级 dict，只折事件流 —— 与 `capability_tools._active_capability_ids()` 同形。
   「一轮只提醒一次」也不新建状态：折 `tool/result` 里本模块那句标记（`REMINDER_MARK`），
   与 `agent_node` 用 `PROPOSAL_MARKER` 前缀判闸门是同一个既有做法。
   ⚠️ 这条有个已知的松：`tool/result` 落盘时被 4000 字符上限裁过，标记若正好被裁掉，
   下一处写入会再提醒一次 —— **多提醒是错得轻的那一边**，宁可重复也不静默。
2. **口径是「本轮」不是「本会话」。** 规则正文躺在工具消息里会被 L1 滑出、被 L2 压缩掉，
   上一轮读过**不代表这一轮模型眼前还有**。折不出轮次边界（没有 `turn/start`）时**闭嘴**，
   不把"读不出"静默补成"没读过" —— 与 `decisions.py` 的 `unreadable` 同一条纪律。
3. **「这一章适用哪几份」不许在代码里另抄一份。** 直接读盘上文件自己的
   `activation.chapter_range`（`golden_three_chapters.json` 写的是 `"1-3"`）—— 那是那个字段
   在本仓的**第一个**读取方，N6 由此从"零读取方"改成"接了 1/4 个维度"。
   形状读不懂（`"第一章"`、倒写的 `"9-3"`）时返回 `None` ⇒ 退回"适用于所有章"并当场 warning，
   **不猜范围**（猜窄了就是该提醒时闭嘴）。
   ⚠️ 刻意**不接**的三样：`phases` / `genres` / `min_tension`（`min_tension` 的生产者
   `tension_level` 一族早已整块删除，接它就是复活一个没有源头的数据 —— `state.py` 记过这条教训）；
   `injection.target = "system_prompt"`（把规则注进 system 前缀 = 每轮多付两千余字，
   而"该读哪份"这个判断正是希望模型自己做的动作，替它决定就把白金降级成了模板）。
   **重新评估 `injection` 的触发条件**：若第二刀上线后正文级轮次的读规则率仍 < 50%，
   再来谈"由代码替它读"，别提前。
   ⚠️ 这句在 E 条·第一小口被订正过一件事：**它缺的不是阈值而是分母的产地**。基线
   `rules_rate` = **22.7%**（5/22 轮）看着已低于 50%，可那全是提醒出现**之前**的行为，
   上线后的样本是 **0 轮** —— 拿基线触发它是"拿愿望当结论"的镜像错误（**拿基线当疗效**，
   `ARCHITECTURE.md` N31）。阈值现在有机器可读的下家：读数那行按 `first_reminder_ts` 切段，
   **没样本时输出"不具备评估资格"**（`--json` 里 `reassess_triggered` 给 `None` 不是 `False`），
   有样本才给达/未达结论。判据 T43，契约 25。

#### 契约（第二刀）

| # | 契约 | 违反的后果 |
|---|---|---|
| 10 | 「本轮读没读规则」只有事件流一个产地；任何新容器（RunContext 字段 / 模块级 dict / 落盘）都算第二份事实 | 崩溃重启、子运行、HTTP 直调三种场景立刻分叉 |
| 11 | 提醒只许**尾部追加**在四条写正文出口上（`_review_gate` / `_write_file_fn` / `_apply_edit` / `_create_chapter_fn`），且四条一个都不能少 | 闸门命中时是整体 `return gated`，成功回执那句根本不构造；实测 90% 的章节写入走 pending 那条路（2026-10-27 血缘去重后射程内 87%，见上面 §E5 那条复核与本文「第二刀·补」的订正表 —— **结论不变，绝对数虚高**）⇒ 漏挂闸门等于在最常动笔的路上不说话。而 `startswith(PROPOSAL_MARKER)` 是运行层认闸门的判据，前插就改写它 |
| 12 | 提醒**不拦**：文案里不许出现「必须 / 禁止 / 不许写 / 已拒绝 / 无法写入」 | 它一旦拦，就和 §E5 那条「作者显式授权才动」混成一种东西：闸门管的是"作者同不同意"，这里管的是"你读没读书"，两者不许互相借道 |
| 13 | 每份 `refs/*.md` 自述的加载路径必须被**真解析器** `_resolve_refs_path` 解析到它自己 | 比对字符串只会让判据跟着文案一起过期；真解析意味着通道改名当天就红 |
| 14 | 「只读」这句话只有一个产地（`REFS_READONLY_REASON`），三个写盘点共用 | 一句"只读"配三套措辞，下次就有人只改一处 |

#### 判据清单（T11–T21 + T42，现 23 条已落成，`tests/test_craft_loading_reminder.py`；落地时 22 条）

编号**续上第一刀那张表**（第一刀 T1–T10，本刀 T11–T21），同属 §E6 一个序列。
⚠️ 不用 `R` 打头：`R1/R2/R3` 是本文开头的四条基座约束、`creation-scenarios.md` 另有一个 `R8`、
`launch-checklist.md` 的判据也用过 `R 组` —— 那三个 `R` 与本文无关，别再往这个命名空间里塞东西。
分组号与测试文件里的分节标题一一对应；条数按 `2 + 2 + 3 + 2 + 3 + 1 + 3 + 3 + 3 = 22` 对得上账。

| 编号 | 判据 | 落点（条数） |
|---|---|---|
| T11 | 折叠只覆盖本轮；读正文不等于读料 | `test_craft_reads_only_covers_this_turn` + `test_a_read_of_a_chapter_is_not_a_read_of_the_craft_knowledge`（2） |
| T12 | 该提就提，且按 `activation.chapter_range` 点名（第 1 章提黄金三章、第 6 章不提）；形状读不懂就退回"全部"而不是猜 | `test_reminder_names_the_rules_that_apply_to_this_chapter` + `test_chapter_range_parsing_does_not_guess`（2） |
| T13–T15 | 三处必须闭嘴：读过 / 一轮已提过 / 不是写正文 / 折不出轮次边界 | `test_silent_once_read_and_once_reminded` 等（3） |
| T16 | 四条出口都挂着（AST 认调用）+ 闸门 message 仍是 `f"{PROPOSAL_MARKER}…" + 提醒()` 这个**表达式形状** | `test_every_prose_exit_carries_the_reminder` + `test_the_gate_message_still_starts_with_the_marker`（2） |
| T17 | 端到端真挂上（真作品 + 假事件流跑真 `write_file`），且读过就消失、一轮只提一次 | `test_a_real_chapter_write_without_reading_rules_says_so` 等（3） |
| T18 | 12 份料的自述路径交给**真解析器** `_resolve_refs_path`，必须解析到它自己（原 13 份；第三刀·第三口删掉 `show-dont-tell.md` 一份） | `test_every_reference_declares_a_path_that_the_channel_can_resolve`（1） |
| T19 | 「只读」这句话拦得住：三个写盘点都拒，且说的是同一句话 | `test_writing_into_the_built_in_knowledge_base_is_refused` + `test_the_three_write_points_share_one_sentence` + `test_json_edit_still_refuses_to_write_the_knowledge_base`（3） |
| T20 | 扫描必须有界（会话文件实测最大 12 MB）：只读尾部窗口，且窗口够不到轮次边界时**闭嘴**而不是拿窗口内历史冒充本轮 | `test_the_reminder_reads_the_tail_not_the_whole_log` + `test_tail_events_is_bounded_and_drops_the_cut_first_line` + `test_no_turn_boundary_inside_the_window_means_silence`（3） |
| T21 | 无背书的旧措辞立墓碑；提醒文案不含拦截词；不新增存储也不新增事件类型 | `test_the_unbacked_word_forced_is_gone_from_the_capability_body` + `test_the_reminder_text_does_not_claim_a_block` + `test_no_new_store_or_event_type_was_introduced`（3） |

⇒ 验真同样是变异，而且这一刀的变异**留下了物证**：撤掉 `write_file` 的只读守卫那一轮，
测试当场把 `app/data/writing_rules/rhythm_control.json` **整份覆盖成 `{}`**（已从 git 恢复，
content 551 字与 §5.3 的账一致）。撤掉闸门出口那一处 ⇒ T16 的两条与 T17 的三条一起红；
把 `hooks-chapter.md` 的自述路径改回 `data/writing_references/…` ⇒ T18 当场红。
**这一条是「注释声称的约束没有代码背书」在本仓最硬的一份证据。**

#### 这一刀没做的事

- **料的重组另开第三刀**（作者已选定边界）：`refs/show-dont-tell.md` 与 `rules/show_dont_tell.json`
  是同主题**两个产地**（实测模型只读 json 那份 3 次 —— 血缘去重后；去重前那个数是 5，
  见下面的订正 —— 而 md 那份 **0 次**）；`refs/opening-design.md`
  里也写着一份「黄金三章铁律」，与 `rules/golden_three_chapters.json` 同名不同源（不变量 3）。
  还有 10 份从未被读的 refs 要去留。⚠️ **当晚那句免责是错的，在此订正**：我写的是"其中 4 份属
  short-story 能力、该能力一次都没激活过 ⇒ 那是'能力没进'的正常结果，不算病灶"。实读
  `chapter-dialogue.json` 与 `short-story.json` 的 `[写作参考]` 清单后：`reversal-toolkit.md` 与
  `hooks-paragraph.md` **两边都挂**（resident 清单里就有它们），真正只能靠"能力没激活"解释的
  **只有 `short-writing-workflow.md` 一份**。⇒ 其余 9 份是**常驻清单里点了名、却一次没被打开**的料，
  这是病灶不是免责。而 `rules/` 三份**全被读过**、`refs/` 十三份**十份没被读过**，这个反差本身
  就是"强制 vs 按需"那两个词的产物（见上面读数表 9 vs 3）：**第二刀那条提醒只数 `rules/`，
  对 `refs/` 不提 ⇒ 它一边治好了"强制"的谎，一边把 `refs/` 的零读者状态制度化了**。
  第三刀若只删重复料，会漏掉这一半。⇒ **第三刀·第一口确实没只删重复料**（实读之后病灶换了形状，
  见下面那节），但这一半仍然没做，它现在是第二口的头号问题。
- **`deslop_chapter` 是"工艺要求"的第二个产地**（`tools/knowledge/deslop_tool.py:26-67` 硬编码
  六组规则，不读 `writing_rules/*.json`）。它和上面那份重叠，属第三刀（章末那一组已随第一口收成
  "清单的子集"，其余五组词表检的东西清单里根本没有，留给下一口）。
- **`activation` 另外三个维度与 `injection` 整块仍零读取方**（口径由 N6 的"零"改为"接了 1/4"）。

### 第二刀·补（2026-10-27 落地）：把 27.3% 从一次性的探针变成可重算的读数

第二刀那条"没做的事"是这么写的：*"这一刀让'读没读'进了事件流（可折），但没有产出
'正文级轮次的读料率'这个统计"*。**补的就是这一格** —— 因为下一刀（料的重组）要回答的
"哪几份料真有人读"，以及这一刀自己该回答的"那条提醒到底有没有把 27.3% 抬起来"，
都需要一个**随时能重算、换个人跑得到同一个数**的读数，而不是一段跑完就没的探针输出。

落点：`services/analytics/craft_loading.py`（投影）+ `scripts/report_craft_loading.py`（下家）
+ `tests/test_craft_loading_stats.py`（判据 T22–T33，18 条）。

#### 三条设计选择

1. **存原料，不存数。** `CraftLoading.turns` 里是一轮一行的 `TurnRecord`，所有计数与率
   都是**现算属性**。把算好的数写进字段 = 让它和原料分叉（改一次口径，旧数还挂在那儿）。
   配套的两条：分母为 0 时率返回 `None` 不是 `0.0%`（`decisions.rejection_rate` 同一纪律），
   以及四种下落（待审/落盘/失败/无回执）的键**恒在** —— 缺格与零会在下游被读成同一件事。
2. **配对不重做、目录不重拼。** `tool/call` 与 `tool/result` 靠 `call_id` 配对，那份实现唯一的
   家是 `transcript.fold()`（`event_log.trajectory()` 因为自己写过一份配对被登记过）；
   跨会话读事件流复用 `decisions.session_events`（本次由私有 `_events_by_session` 提公开名）——
   `.novelai/agent/events` 这个目录在仓里已被四处各拼一遍，统计层再拼就是第五处。
   两条都由 AST 封条钉着（T30/T31）。
3. **分母是"动笔的轮次"，且射程不同的动笔分开数。** 读数按工具摊开下落：
   `create_chapter` 建新章不过审阅闸门（实测 9 次建章 0 次停在待审），把它和"改已有正文"
   混进一个分母算待审率，那个百分比没有一句真话可说 —— **这条正是 §E5 那个 90% 与本次
   对账对不上的唯一原因**（见下面的订正）。

#### 对账：三条独立读数必须落在同一格上

| 读数 | §E6 第二刀那晚的手工探针 | 本补的可重算投影 | 关系 |
|---|---|---|---|
| 动笔的轮次 | 22（按动作序列去重） | **22**（按血缘头去重） | 两条独立去重法给出同一个分母 ✅ |
| 本轮读过任何料 | 6 = 27.3% | **6 = 27.3%** | 逐格相等 ✅ |
| 从未被读的料 | 10 份 / 13 份 refs | **10 份 / 16 份**（含 rules 3 份） | 分母换成了盘上全清单 ✅ |
| 待审 / 落盘（未去重） | §E5：81 / 9 改章 + 11 建章 | **81 / 20** | 逐格相等 ⇒ 两边的口径本来就是同一个，只是**都没去重** ✅ |

#### 订正（登记在册的数里，有三格是虚高的）

去重之后重跑，当年那批读数的**结论全部成立，绝对数虚高**。这不是小事：那些数被写进了
设计依据（`ARCHITECTURE.md` N27、本文 §E6、`docs/data-sources.md` §十补）。

| 登记过的数 | 真实（血缘去重后） | 差在哪 |
|---|---|---|
| **9 份**会话事件流 | **7 份**（3 分叉副本 + 1 子运行 ⇒ 作者直接发起的只有 3 条） | 数文件时把 `*_fork.jsonl` 与 `*_sub_*.jsonl` 也算成了"会话"，而另一部作品的 `agent/events/` 目录是**空的**（0 条会话）—— 那两格根本不存在 |
| 348 次 `read_file` | **274** 次 | 三条 `*_fork` 会话各抄了一份父本历史（剔掉的复制事件共 **932** 条） |
| `rules/` 被读 **13** 次 vs `refs/` **5** 次 | **9** 次 vs **3** 次 | 同上。**「强制 vs 按需」那个对比仍然成立**（9 是 3 的三倍），措辞在改变行为这条结论没变 |
| 闸门射程内 **90%** 停在待审（81/90） | **87%**（60/69） | §E5 那批数没去重；落盘侧那 9 次一模一样，虚高全在待审那一侧（81 → 60） |

⇒ 一句话教训：**分母里混没混副本，是"读数能不能对上账"的第一件事**，而它恰好是探针最容易
漏的一步 —— 探针没有判据替它兜底，只有变成投影之后才有第 4 列那种交叉对账。登记为 `N28`。

#### 契约（第二刀·补）

| # | 契约 | 违反的后果 |
|---|---|---|
| 15 | 读数**现算不落盘**：写出一份"上一次的读数"就是第二份事实（律一）。`OUTCOMES` 四种下落与三个率都只能从 `turns` 现算 | 缓存一份数 ⇒ 口径改了旧数还在被引用，而 §6.13 那三条纪律（§E6 第一刀沿用）本来就为这件事立的 |
| 16 | 分母必须写明"是谁的分母"，且**射程不同的动作不许混进一个百分比**（建章不过闸门）；没样本时率是 `None`，文案印 `—` | 同一个仓里会同时出现三个"待审率"：§E5 的 `81/90 = 90%`（未去重、含建章在落盘侧）、去重后射程内的 `60/69 = 87%`、以及把建章混进来的 `60/77 = 78%`（**这一个是没有意义的**）。前两个是同一件事的两种精度，第三个是另一件事 |
| 17 | 事件流的跨会话读取只许走 `decisions.session_events`；`call_id` 配对只许走 `transcript.fold()`；动笔工具名单只许引用 `agent_node.CHAPTER_WRITE_TOOLS` | 三个都是"加一样东西时必有一处漏"的形状：目录改名、并发配对的规则、新增写章工具 —— 漏掉的后果都是读数安静地错 |

#### 判据清单（T22–T33 + T43，现 20 条已落成，`tests/test_craft_loading_stats.py`；落地时 18 条）

| 编号 | 判据 | 落点 |
|---|---|---|
| T22 | 折叠本身：动笔前读 vs 动笔后读分得开；读自己的正文不算读料 | `test_a_read_before_the_first_prose_write_counts_as_loading` + `test_reading_the_chapter_itself_is_not_reading_the_craft_knowledge`（2） |
| T23 | `create_chapter` 没有 `file_path`，但它就是动笔（盲区判据） | `test_create_chapter_counts_as_prose_even_though_it_takes_no_path`（1） |
| T24 | 下落按工具摊开：闸门回执算待审、建章永不待审、四种下落恒在；无回执不许算成落盘 | `test_the_gate_receipt_is_pending_and_a_new_chapter_never_is` + `test_a_call_with_no_receipt_is_not_silently_landed`（2） |
| T25 | 没样本不是 0%：四个率分母为 0 时全是 `None`；分母只数动笔的轮次 | `test_rates_are_none_when_there_is_no_prose_turn` + `test_rates_do_not_double_count_turns_or_mix_in_non_prose_turns`（2） |
| T26 | 疗效只数"提醒之后"的补读；**提醒那句话自己不许被数成一次读料**（自证有效的形状） | `test_reminder_response_counts_only_a_read_that_came_after_it` + `test_the_reminder_line_itself_is_not_counted_as_a_read`（2） |
| T27 | 尾部被裁 ⇒ 提醒次数申报成**下界**，文案必须说出"下界" | `test_a_truncated_tail_is_declared_instead_of_guessed`（1） |
| T28 | 血缘去重：按 `boundary_seq` 剔复制前缀；血缘头自己不算复制品；旧文件没血缘头 ⇒ 全留；没提醒 ⇒ 不许切出"上线后"样本 | `test_a_fork_does_not_count_the_inherited_history_twice` + `test_no_reminder_means_no_after_period`（2） |
| T29 | 端到端真读盘（真作品目录 + 父子两条会话）；`catalog` 来自 `REFS_DIRS` 的盘上清单而不是手写数字 | `test_the_projection_reads_a_real_work_and_dedups_by_lineage` + `test_the_catalog_is_the_disk_listing_not_a_hand_written_number`（2） |
| T30/T31 | **只有一个家**（AST 封条）：不许自己摊工具名单、不许自己拼事件流目录、不许走会修复的入口 | `test_the_prose_tool_roster_is_referenced_not_recopied` + `test_the_events_directory_is_not_spelled_out_again`（2） |
| T32 | 只读的最终验收是**盘上什么都没多**（不是"源码里找不到写的动作"） | `test_the_stats_never_leave_anything_on_disk`（1） |
| T33 | 下家真在调：脚本跑得起来、路径写错要说清楚、`--json` 有 `derived`，且无样本那句必须自己说出来 | `test_the_readout_actually_runs_and_says_so_when_there_is_no_sample`（1） |

⇒ 验真照旧是变异，四组各撤一次，**当场红的就是那四条**：不去重 ⇒ T28 + T29（`2 == 1`，
分叉那轮被数两遍）；建章也按入参判 ⇒ T23 + T24（`create_chapter` 的动笔消失）；
分母为 0 折成 `0.0%` ⇒ T25（那句判据名字就是它自己）；待审与落盘不分 ⇒ T24 + T29。

#### 这一补没做的事

- **疗效还是零样本**：事件流里 `REMINDER_MARK` 出现 **0** 次（这条提醒是 2026-10-26 才提交的，
  之后没有真实会话跑过）。读数现在只能当**基线**，"抬起来了没有"要等新会话 ——
  文案里那句"不许读成'上线了有效'"就是为这一刻写的。
- **作者界面上没有这一格**（也不该有）：这是工程疗效读数，读者是造系统的人。作者那一侧的
  入口仍属已登记的"独立面板"欠账（`docs/creation-scenarios.md` §6.13 末）。
- **第二刀那条裁切**在这里变成了可见的申报（`mark_maybe_lost`），但没去修它：投影里
  `result` 只留 600 字（`transcript._RESULT_INLINE_MAX`），而事件流存 4000 字，
  那句话挂在**尾部** —— 正是先被裁掉的一段。修法是改截断策略或让那句话改挂头部，
  两者都会动到 §E5 契约 11 那条"只许尾追不许前插"。
- **样本只有 1 部作品**：另一部作品的 `agent/events/` 目录是**空的**（0 条会话）⇒ 全部 22 个
  动笔轮次出自同一部书、同一位作者、同一段工作习惯。分母小到这个程度，任何"率"的变化在
  1–2 轮之间就能翻转。这条读数能防的是"把愿望当结论"，不能防"把噪声当趋势"，
  更不能防"把一个人的习惯当成群体规律"。

### 第三刀·第一口（2026-10-27 落地）：先收口径冲突，再谈料的去留

第三刀原来登记的是"料的重组"（双产地、同名不同源、10 份零读者、`deslop_tool` 硬编码）。
实读 16 份料之后**病灶换了形状**：内容层不是"重复"，是**互相打脸**，而且有两处指示模型去读
一个**不存在的东西**。所以这一刀拆成两口，作者定形先做口径冲突（A+B+D），去留（C 与零读者
料的处理）留到下一口：

| 编号 | 实读出来的病灶 | 这一口的收法 |
|---|---|---|
| A | 钩子/情绪密度四个产地四组数：`rules` 每 **500** 字一钩、`refs/hooks-chapter` 爽文 **3000**/情感文 5000、`rubric-qidian` 3000、`rubric-fanqie` 1000 —— 最大差 6 倍 | 作者定形：**3000/5000 是对的，500 是当初拍的**。题材分档落进 `rules/rhythm_control.json`（被读的那一族，`refs` 零读者那份不配当产地），`hooks-chapter.md` 改成引用；平台线与题材线的关系写成**覆盖**（"以平台线为准"），不是并列 |
| B | 章尾禁止清单三个产地、**条目互不重合**：`golden_three_chapters` 禁"他睡着了/天亮了/纯环境收尾"，`hooks-chapter` 禁"总结感悟/升华感叹/哲理收尾/伏笔预告"，`deslop_tool.py:44-50` 检 5 条正则 | 清单唯一产地 = `rules/golden_three_chapters.json`（合并两边 7 条）；`deslop` 的 label 必须是它的**子集**（判据 T35 从 AST 取 label 比对，不比对文案）；清单里那两条叙事判断（平铺直叙/纯环境收尾）**故意没有正则** —— 宁可少检也不假装检到 |
| C | `opening-design.md` 里那一节标题就叫「黄金三章铁律」，内容却与 rules 那份不同源（触点口径 500 字 vs 300 字） | 改名「前三章的任务清单」+ 写明"冲突时以 rules 的 300 字为准"。只改名不写覆盖关系 = 把矛盾藏进标题 |
| D | 两处**指向不存在的东西**：① `golden_three_chapters` 要模型给六个「评分维度（1-10）」打分，而这六个名字**全仓零命中**（`grep` 只命中 json 自己）；② `rhythm_control` 的「情绪张力值指南」要"根据当前情绪张力值"分档，而 `tension_level` 那族字段的**生产者早已整块删除**（§5.3 与 `state.py:91-101` 都记着，`min_tension` 因此一直没接） | ① 六维删除（不许留没人接的评分框架，任何「（1-10）」措辞都不许回来）；② 四档策略**保留**（它是有用的创作经验），但改成"这个数系统不给你，你自己判断"，并指出真能拿走势的那条路是 `analyze_structure`（读 `emotional_engine.intensity`），且"那一层没落盘时它会直说没有数据" |

#### 三条设计选择

1. **产地选被读的那一族，不选内容更全的那一族。** 题材分档本来写在 `hooks-chapter.md`（更详细），
   但它被读 **0** 次。把数字留在没人读的料里等于没有产地 ⇒ 数字进 `rules/`，refs 改引用。
2. **检测器的口径必须是清单的子集，而不是另一套。** `deslop_chapter` 在真实流里被调 **22** 次
   ⚠️（本口初稿登记的 36 是**没剔分叉复制前缀**的数，与第二刀·补那处 13/5→9/3 同族错；
   去重后全量 22 次、动笔轮内 20 次 —— 见「镜子读数」那节，结论不变但账要是对的）
   （是所有写正文工具之外最高频的创作类工具），它的报告模型一定会看到；而它的 label 以前是
   自己起的 ⇒ 模型自检说"没问题"、deslop 报出 5 类，两个答案并存时作者不知道信谁
   （这正是 §E5「存在性核对被当成授权核对」的同族：**两份都说自己在判同一件事**）。
3. **有用的指导不许因为一处错账被顺手删掉。** 张力四档（低压埋伏笔/中压小冲突/高压逼入死角/
   极限底牌尽出）本身没错，错的是"系统会给你这个数"。所以改口不删段。六个评分维度不一样——
   它们**除了让人编数之外没有任何用途**，所以整条删。

#### 契约（第三刀·第一口）

| # | 契约 | 违反的后果 |
|---|---|---|
| 18 | 一件工艺要求只有一个产地。`refs/` 要引就写"见 `rules/xxx.json` 的哪一节"，**不许抄数字、不许抄清单** | 抄的那份过期时不报错：密度差 6 倍、章尾禁项三处互不重合，都是这么长出来的 |
| 19 | 料里不许出现指向不存在读数的指示（`tension_level` 那族、以及任何「评分维度（1-10）」式的框架）。要模型判断，就写清"这个数系统不给，你自己判断" | 模型照着一份不存在的读数写，等于鼓励它编一个 —— 与 §E6 第一刀禁止的 plausible default 同族，只是长在料里不在代码里 |
| 20 | 自动检测器（`deslop_chapter`）的判定标签必须是成文清单的**子集**；清单里不可机器检的条目要显式声明"故意不检" | 检测器与自检各说一套时，作者收到两份互相矛盾的结论，而系统里没有任何一处指出哪份是准的 |

#### 判据清单（T34–T37，落地时 9 条已落成，`tests/test_craft_knowledge_single_source.py`）

判据全部**认文本形状**（料是人写的 markdown，不是代码），但只认"必须出现的声明"与
"不许出现的旧口径"，不认整句相似度 —— 否则判据会抓到自己在料里写的事故说明
（§E6 第一刀那条墓碑判据犯过这个错，处置是升尺子层级而不是放宽判据）。

| 编号 | 判据 | 落点 |
|---|---|---|
| T34 | 密度阈值：500 那个数不许回来、题材三档必须在 `rules` 里、平台线必须写成覆盖、`hooks-chapter` 不许再抄数字 | `test_the_hook_density_ladder_has_one_home_and_drops_the_shot_in_number` 等（3） |
| T35 | 章尾禁项：7 条在唯一产地、`hooks-chapter` 不许抄、deslop 的 label（AST 取）⊆ 清单 | `test_the_chapter_end_banned_list_has_one_home` + `test_the_detector_only_checks_what_the_list_declares`（2） |
| T36 | 「黄金三章铁律」这个名字只有一个产地；能力正文不许再承诺"张力指南" | `test_the_golden_three_name_is_not_reused_in_the_reference` + `test_the_capability_body_stops_promising_a_tension_guide`（2） |
| T37 | 六个假维度不许回来（且任何「（1-10）」措辞都不许）；张力四档必须明说系统不给这个数、必须指出 `analyze_structure` 那条真路、四档本身不许被顺手删掉 | `test_the_rules_stop_asking_for_scores_nothing_can_receive` + `test_the_pressure_ladder_says_the_system_does_not_give_that_number`（2） |

⇒ **四组变异各撤一次，五条当场红**：把"每 500 字一个钩子"加回 → T34 红；从章尾清单里删掉
"哲理式收尾" → T35 的两条一起红（产地缺格 + 检测器检了一个清单没有的东西，**这正是我们要防的那个
分叉现场，它一次抓到两条**）；把 `opening-design.md` 的标题改回「黄金三章铁律」→ T36 红；
把"根据当前情绪张力值调整写作策略"加回 → T37 红。

#### 这一口的代价与没做的事

- **代价：产地变长。** `rules` 三份的 `content` 从 1603 字（513+551+539）涨到 **2072**
  （570+963+539），涨的 469 字全是"把副本里的东西收进产地时必须有说全"的那部分。
  这不是回退了 §5.3 那笔按需拉取的账（`read_file` 只在写正文那几轮付，且不在前缀），
  而是给"单一产地"定了价：**副本看着省字，代价是两处数字各说一套。**
- **常驻 system 只涨 2 字**（两支各 +2，现量 **5677 / 4573**）：这一口只动了能力正文那一行
  「张力指南」的措辞。`rules`/`refs` 都不进 system（§E6 不变量 8）。
- **没做**：10 份零读者料的去留（下一口，且要先修装载机制才谈得上——见下面那条 E）；
  `refs/show-dont-tell.md` 与 `rules/show_dont_tell.json` 的**合并**（两边各有对方没有的内容，
  删任一份都会丢东西，那是内容创作不是口径收口）⚠️**已由第三刀·第三口·第一小口定形：作者选择整份删除 md 那份，不并内容**（见下面那一节）；`deslop_tool.py` 其余五组词表
  （L1/L2 禁用词、弱化副词阈值、叠加式描写、论文体、三连排比）与 rules/refs 的对应关系 ——
  它们检的东西**清单里根本没有**，属同一族，等下一口一并收。
- ⚠️ **装载机制那条债更严重（登记为 E）**：`rules/` 三份**全被读过**（9 次），
  `refs/` 十三份**十份从没被读过**（3 次）。订正后的账见下面那条免责撤回。
- ⚠️ **这一口自己造了两处新的不可执行（F），已在第二口收口**：把"B 档"与"平台线"写进产地时，
  定义与权威都押在了实测**零读者**的那两份料上 ⇒ 那几条密度线没法执行。详见下面「第三刀·第二口」。

### 第三刀·第二口（2026-10-27 落地）：产地必须自足，词表与标尺的射程扩到全仓

作者选定这一口先收 **F+G**（纯口径，不动装载机制）。两条都不是"另一处重复"，而是
**同一族病的射程外**——上一口的判据只盯它认得的产地，于是真漏口的两处一个在跑、一个从没被读：

| 编号 | 实读出来的病灶 | 是谁造成的 | 这一口的收法 |
|---|---|---|---|
| **F** | `rules/rhythm_control.json` 把「爽文每 3000 字至少 1 个 **B 档**钩子」写进产地，而 A/B/C 的定义留在 `refs/hooks-chapter.md` —— 那份实测被读 **0 次**；同一节还写「平台线更严时**以平台线为准**」，而 `refs/rubric-*.md` 三份**全部 0 次** | ⚠️ **上一口自己造的倒退**：原句「每 500 字一个钩子」数错了，但它自足；换成"B 档"之后，那三条线**没法执行** | 档位定义（三行）与「每章至少 1 个 B 档」这条**底线**一起收进产地，`hooks-chapter.md` 改成只讲"钩子长什么样、往哪埋"；平台线改成 **「你读它之前它对你不存在」+ 要用先 `read_file`**（把装载动作写进让渡关系里，而不是假设它已经发生） |
| **G** | 情绪标尺有**两把**：`refs/short-writing-workflow.md` 要「每个情节点标注情绪强度（**-9 ~ +9**，虐为负）」，另写「虐≥8，爽≥7」；而观测侧 `emotional_engine.intensity` 是 **1-10、不带方向** ⇒ "强度 8" 是虐透了还是爽透了，两种读法都成立，`analyze_structure` 只认 ≥7 | 既存（料从 `oh-story-claudecode` 带进来时就是这样） | 数字整条去掉、标尺对齐 1-10、**方向交回四感那张词表**（作者定形：先修尺，删料属第三口）。同一条改口顺带清了 `write_short_story` 的 `ending_tone`「虐≥8 / 爽≥7 / 甜≥6」—— 那个数**从来没有标尺产地** |
| **G′** | 顺着标尺查出的**活口**：`tools/knowledge/short_story_tool.py` 四个 `emotion_target` 存的是**第一刀换掉的旧观测枚举**，`refs/writing-workflow.md` 另写了一套五词「核心情绪」清单（那份被读过 1 次） | 既存，且**第一刀的封条看不见它**——`STALE` 只在三处产地的**局部**扫 | 四处全换成四感；作者定形「全换成四感」（abuse→危机感 / revenge→爽感 / suspense→期待感 / romance→代入感）|

#### 三条设计选择

1. **产地必须自带它所用单位的定义。** 契约 18 说"别处不许抄"，但它没说**引用方要能被装载到**。
   把定义押在一份零读者的料上，产地的句子就从"要求"退化成"黑话"——而且退化得毫无动静：
   没有报错、没有 warning，判据也全绿。**指路不是免费的**，它换来的自足性必须当场结算。
2. **让渡权威的那句话，必须同时说出怎么拿到权威。**「以平台线为准」在模型从没读过平台线的
   时候，比不写更坏——它会以为自己有那条线。所以新形状是"没读过就不存在 + 先 `read_file`"。
3. **尺子的射程要按"病灶可能长在哪"来定，不按"我认为产地有几处"来定。**
   第一刀钉了三处产地，第四处长在 `tools/` 的返回值里、第五处长在被读过的那份料里 ——
   **换了词表 ≠ 清了词表**，这与「注册了 ≠ 挂载了」是同一条教训换了对象。

#### 契约（第三刀·第二口）

| # | 契约 | 违反的后果 |
|---|---|---|
| 21 | 产地引用一个单位（"B 档"、"平台线"、"关键章"…）时，**该单位的定义必须能在同一份料里读到**，或者明说它现在读不到 | 要求退化成黑话，且没有任何一处会报错——模型会照常宣称自己按线检查过 |
| 22 | 一件量（情绪强度、张力、密度）在系统里只有**一把有观测的尺**；要模型判断，就写清"这个数系统不给"，**不许另起量纲**（双极刻度、百分位、五级悬念都算另起） | 两份数各自成立、互相换算不了；`analyze_structure` 的 ≥7 与料里的 7 不是同一个东西 |
| 23 | 词表与标尺的对账**扫全仓**（`app/` 整棵树），不扫"已知产地"；工具返回值、料、schema 声明、提示词示例都是产地 | 真漏口恰好在已知产地之外——本仓实测漏了一处活代码与一份被读过的料 |

#### 判据清单（T38–T41，新增 7 条；含一条改写过形状的旧判据）

| 编号 | 判据 | 落点 |
|---|---|---|
| T38 | 旧观测枚举在 `app/` **零活口**（认形状：带不带加号、以及当年没进元组的 `震撼+痛快`） | `test_emotion_priority_doctrine.py::test_the_stale_enumeration_has_no_live_home_anywhere_in_app` |
| T39 | `write_short_story` 的 `emotion_target` 必须 ∈ 四感、`ending_tone` 不许带任何数字（**从 AST 取字面值**，不扫文件文本 —— 好让"这里原先是什么"的证词留在注释里）；反向钉 `intensity` 的 1-10 边界还在 | `::test_the_short_story_tool_speaks_the_canonical_four` |
| T40 | 情绪标尺只有一把：料里凡声明「情绪强度」必须写 1-10、必须把方向交回四感、必须带上"没落盘时直说没有数据"那份免责；12 份 refs 全扫（原 13 份，见 T18 那条订正） | `test_craft_knowledge_single_source.py::test_the_material_uses_the_one_ruler_the_system_keeps` + `::test_no_other_material_invents_an_emotion_scale`（2） |
| T41 | 产地自带档位定义（A/B/C 三档 + 底线在 `rules` 里）、`hooks-chapter` 不许再抄定义 | `::test_the_density_ladder_defines_its_own_units` + `::test_the_per_chapter_floor_is_declared_where_the_units_are`（2） |
| T34′ | **这条被作者改口重写过**：原断言是 `"以平台线为准" in RHYTHM`（上一口的收法），现改成"提到平台线必须同时说 `read_file` 与'读不到就不存在'，且那句无条件让位不许回来" | `::test_the_platform_line_names_the_loading_act_not_just_who_wins` |
| D3′ | **锚升了一层**：原来数"哪些文件出现「情绪优先」字样"，现在数"哪些文件抄了**判据本体**"（三个形状：那张表 / 四感连串 / 「无效内容」那句）。因为契约 18 要求的**指路**必然让字样多出来——按旧锚它会把正确做法判成违规 | `test_the_doctrine_lives_in_exactly_these_places` + 镜像条 `::test_a_reference_to_the_doctrine_does_not_recopy_the_table`（2） |

⇒ **五组变异各撤一次，七条当场红**：`emotion_target` 改回旧词 → T38 + T39 一起红（**这正是两条尺合起来才兜住**：
全仓扫发现"有活口"，AST 取值说清"是哪一个值"）；`ending_tone` 写回「虐≥8」→ T39；
从产地删掉档位定义 → T41 的 units 那条（底线那条仍绿，说明两条钉的是不同的事）；
「以平台线为准」写回 → T34′；双极刻度写回料 → T40 两条一起红。

#### 这一口的代价与没做的事

- **代价全在按需那一侧，常驻前缀一字未涨**：`rules` 三份 `content` **2072 → 2288**（`rhythm_control`
  963 → 1179），13 份 `refs` **12037 → 12748**（+711，主要是那份短篇流程改标尺）；
  静态 system 两支**仍是 5677 / 4573**（这一口没动能力正文）。
  ⇒ 这条账正好是 §5.3 那笔"按需拉取"的连续兑现：**收口径花的字，只在动笔那几轮付**。
- **证词被自家判据抓到，本仓第五次**：`hooks-chapter.md` 里那句「拿到"每 3000 字 1 个 B 档钩子"
  却不知道 B 档是什么」被 T34 的"refs 不许抄数字"当场拦下。处置照旧——**证词改成不点字面**
  （"每若干字"），而不是放宽判据或删掉那段说明。
- **没做（第三口）**：料的**去留**（10 份零读者 + `show-dont-tell` 双产地合并 + `deslop_tool`
  其余五组词表）；`opening-design.md` 里那处 500 字与产地 300 字的**内容去留**（这一口只留了覆盖声明）；
  `short-story` 能力正文与 `short-writing-workflow.md` 的重复段（20/30/30/15/5 与"每 300 字一个小冲突"
  两处都有，注入侧那份必须自足，所以谁是产地还没定）—— ⚠️ 查这口时又数出**第三个产地**：
  `short_story_tool.SINGLE_CURVE_RATIO` 也写着同一份配比，而它的注释自己承认"与能力正文里那一条
  是同一份判据的算术部分，改动时必须同步" ⇒ 那就是契约 18 的违反项（一份手抄副本 + 一句"要同步"），
  留给第三口和上面那两条一起定；`hooks-suspense.md` 的「悬念强度五级 +
  过渡章/关键章」——同族但更弱（它没冒称系统给数），登记不修；以及 **E 条装载机制本身**，
  它仍是这三层里最贵的一条欠账。⇒ **E 条已开第一小口（措辞诚实化，机制未动）**，见下面那节。

### E 条·第一小口（2026-10-27 落地）：把「按需」那句也改口，并给那条门槛安上分母

E 条（装载提醒只点名 `rules/`，`refs/` 十三份十份零读者被制度化）是这三刀里最贵的一条欠账。
作者选定这一口**只把措辞改口诚实化，不碰机制** —— 理由是：机制改完同样无法验证（疗效仍 0 样本），
而"那句是不是真话"当场就能验。两件事：

1. **`[写作参考]` 那句「按需 read_file」一直是零背书。** 第二刀给隔壁那句「强制」装了产地，
   而"按需"没人管 —— 它比"强制"更容易被信以为真，因为它听起来无害：盘上没有任何一处统计 refs
   的装载（`load_reminder` 的触发条件只认 `rules/`、文案也只点 `rules/` 那三份），于是模型说
   「已按写作参考检查过」时**没有任何一处能否证**。改口成：**refs 系统不数**，读没读过只能是你
   自己说的 ⇒ 真读了某份就**报出文件名**，让作者至少能核对是哪一个。
   ⚠️ 代价值得单独记：这一句让常驻两支各 **+138 字**（5677 → **5815**、4573 → **4711**）。
   **给"没人统计"这件事说句真话，比补上那个统计更贵** —— 因为它进的是每轮都付的前缀
   （对照第三刀·第二口：收口径花的 927 字全落在按需侧，前缀一字未涨）。
2. **那条「上线后读规则率 < 50% 再谈'由代码替它读'」的门槛，分母没有产地。** 基线 `rules_rate`
   = **22.7%**（5/22 轮），看着已经低于 50% 了，可那**全是提醒出现之前**的行为——上线后的样本是
   **0 轮**。拿基线去触发那条决策，是「拿愿望当结论」的镜像错误：**拿基线当疗效**（登记 N31）。
   ⇒ 门槛的下家做成读数的一行：分母写死成 `first_reminder_ts` 切出来的那一段，**没样本时当场说
   "不具备评估资格"**，`--json` 里 `reassess_triggered` 给 `None` 而不是 `False`
   （"不满足"与"没法判"是两件事）；有样本时才给结论（达 / 未达）。

| # | 契约 | 违反的后果 |
|---|---|---|
| 24 | 一句**装载类措辞**（"强制"、"按需"、"自动加载"、"该读的三份"）必须同时说清**系统数不数它**；不数就写"没有凭据"，并把可核对的动作交给作者（报文件名） | 模型对作者说一句无法否证的话，而系统里没有任何一处知道它是真空口说的 —— 与 §E5「存在性核对被当成授权核对」同族 |
| 25 | 一条**决策阈值**（"X 率低于 Y 就改做 Z"）必须有机器可读的分母产地：写清是**哪一段样本**、没样本时输出"不具备评估资格"而不是 `None` 让人自由解读 | 任何时刻拿任何一个数都能读成"满足/不满足"；本仓实测差点拿基线 22.7% 触发"由代码替它读"那一支 |

判据 **T42**（`test_craft_loading_reminder.py::test_the_on_demand_family_says_the_system_does_not_count_it`：
认**渲染后的两支** system，断 `不数` / `凭据` / 那句反向免责 / 两族差别并排，另加一条对照断 `rules` 族那句
"会数"不许被顺手删掉）；**T43** 两条（`test_craft_loading_stats.py`：没样本时门槛那行必须自己说
"不具备评估资格"且把基线标成不许触发；有样本时必须翻转成结论，不许一直躲在"没资格"里）。
⇒ 五组变异各撤一次各红一条：删掉免责句 → T42；把 `rules` 族的"会数"改掉 → T42 对照半条；
阈值改 0 → T43 的"有样本该翻转"；没样本硬给结论 → T43 第一半；把 `if not after` 改成永不成立
（= 退回拿全体基线判）→ T43 第一半。

**机制那一半仍未做**：`load_reminder` 依然只认 `rules/`，`refs/` 依然没人统计。
要不要给它装产地（点名"本轮一份 refs 也没读过"，或给 13 份料加适用声明）是**下一个决定**，
而它受 §E6 第二刀那条否决的约束——"该读哪份"这个判断正是希望模型自己做的动作。

### 镜子读数（2026-10-28 落地）：自我评估在动笔轮里到底有没有发生

在动「料的去留」之前先插这一口，理由不是它更重要，是它**零副作用**：只加一张投影表，
不改任何行为、不往作者眼前塞任何一句没经他判断的话。而它回答的正是 §E6 第一刀那条
设计依据的另一半 ——「模型读了料就会按料自检」里，**"自检"这件事一直只有模型自己的说法**。
分析类工具（`ToolCategory.INSPECT`）是系统里唯一留下回执的自检，于是"动笔轮里同轮调过镜子"
是一个能核对的读数。

#### 口径（每一条都是选择）

· **名单从注册表现拉**（`inspect_tools()` 取 `category == ToolCategory.INSPECT`，实测 6 个）。
  为什么要这么费劲：我在上一轮的答复里凭记忆把镜子列成了"`deslop_chapter` / `analyze_structure`
  / **`consistency_check`**"，而 **`consistency_check` 根本不在那 30 个注册工具里** ——
  一份手抄的名单在抄下来那一刻就开始说谎，这正是本仓「别凭记忆列清单」那条纪律的又一次兑现。
· **四档并集必须等于全集**（判据 T44 核对，读盘时 `unclassified_tools` 再核一次）：
  `稿级镜子`=`deslop_chapter`、`书级镜子`=`analyze_structure` 这两档是**对本作品已写内容给出判定**
  的工具，只有它们算"照过镜子"；`索引基建`（`extract_chapter_l1`/`index_status`）是镜子的
  **前置条件**，它被调多少次说明"谁在造料"，不说明"有没有回看"；`射程不同`
  （`reverse_import`/`scan_market`）对象不是自己的稿，0 次不算病。
  分档不是清单的别名，是**一条会被机器核对的映射** —— 新增分析类工具就必须当场决定它算哪一档。
· **只有回执 `ok` 才算照过**（T45）。`analyze_structure` 的 description 自己就写着"目标章节没有 L1
  时它直接报错"，一次报错的调用什么也没评估；把它算进分子，这条读数就替它自己造假。
· **分母是动笔轮次**（与三档装载率同一个分母，同一轮只数一次）；查资料的轮次不进分母。
· **名单拉不到 ⇒ 那一格拒绝读数**（T46）。脚本那条路径不走应用启动流程，注册表没装载时
  `inspect_tools()` 返回空 —— 那是"拉不到有几个"，不是"一个都没有"。实测这条护栏**当场生效了一次**：
  第一版脚本漏了 `auto_load_tools()`，输出的正是"无从谈起"那一支，而不是一个整齐的 0。

#### 读数（真实作品 `372bf698`，7 条会话 / 61 轮 / 剔掉分叉复制 932 条事件）

| 档 | 工具 | 动笔轮同轮 | 全量调用 |
|---|---|---|---|
| 稿级镜子 | `deslop_chapter` | **11/22 = 50.0%** | 22 次，全 ok（动笔轮内 20 次） |
| 书级镜子 | `analyze_structure` | **0/22 = 0.0%** | **0 次** |
| 索引基建 | `extract_chapter_l1` / `index_status` | 13/22 = 59.1% | 35 + 12 = **47 次** |
| 射程不同 | `reverse_import` / `scan_market` | 0/22 | 0 + 2（那 2 次都在非动笔轮） |

四条发现，都不在预料里（第 1、4 条是跑到一半当场翻出来的，方向把我自己的初稿推翻了）：

1. **50% 与 0% 的差别不在"肯不肯照镜子"，在指路住在哪一侧。** 这是本口最有用的一条，
   而且是当场翻出来的（不是推测）：
   · 稿级镜子 `deslop_chapter` 住在**常驻**能力正文 `chapter-dialogue.json` 的工作流里
     （"续写: … → 正文 → deslop_chapter → edit修复"、"大修: read原文 → deslop_chapter → …"），
     每一轮都在模型眼前 ⇒ 有人走（50%）。
   · 书级镜子 `analyze_structure` 的指路只有两处，**都在按需侧**：`rules/rhythm_control.json`
     （要 `read_file` 才看见，其中一处正是**第三刀·第一口**写的，`git log -S` 指向 `b7de52ff5`）与 `cross-chapter-audit.json`
     的能力正文（那句"先 `index_status` 再 `analyze_structure`"）。工具**确实已授予主 agent**
     （`chapter-dialogue.json` 的 `tools` 白名单第 15 行就有它）⇒ **不是"注册了≠挂载了"那一族**，
     它挂着、也给了，只是没人叫它走。
   ⇒ 于是我又现跑了一次装载通道的账（探针，**尚未做成读数**）：61 轮里
   **`use_capability` 只被调用 1 次**（那 1 次是 `market-scan`，与 `scan_market` 那 2 次调用对得上），
   而 `cross-chapter-audit` **从未被装载**。所以 0 次的解释是**"指路的那两页从来没展开过"**，
   不是"模型无视了指路"。
   ⚠️ 这条订正对本仓第三刀·第一口那笔账直接有效：那一句"回看走势就调 `analyze_structure`"写进了一份
   **需要 `read_file` 才被看见**的料里 —— **写进按需侧的指路，其被走概率的上界就是那份料的读取次数**
   （`rules/rhythm_control.json` 实测被读 **2** 次）。指路了≠会被走，**写在没人读的页上更不会被走**。
2. **造料≠回看。** L1 被生产 **35** 次（每次是一次真金白银的 LLM 调用），聚合读回 **0** 次。
   第一刀给 L1 补"情绪供给"那一整层字段的投入，在动笔轮里的消费端**一次都没走过**。
   这两件事在文案里必须分成两格，合成一句"索引都建好了所以不缺分析"就是假话 —— 所以
   `书级为 0 且基建有数` 时读数当场点出来（T47 钉这一句）。
3. **稿级镜子倒真有 50%。** `deslop_chapter` 是模型实际在用的自检。于是那句"我检查过了"
   在**稿级有一半凭据**、在**书级零凭据**。E 条那一支（要不要由代码替它读）该问的问题，
   因为这个数换了形状：不是"它读不读"，是"它只读手边那面镜子"。
4. **整条按需通道的使用次数是 1。** 这一条是给 ②（料的去留）的第一份硬证据：61 轮里
   `read_file` 调了 **274** 次 —— 模型**不是不读文件**，但它读的是稿件与追踪文件，工艺料只命中
   9（`rules/`）+ 3（`refs/`）次；而 `use_capability`（能力正文那条按需通道）**只被调用 1 次**。
   ⇒ `refs/` 十份零读者的一半机制解释就在这里：**写得再对，住在只展开过一次的页面上，
   就等于没写**。这一条目前只是探针读数，**没进代码**（它是装载通道的账，不是镜子的账）。

| # | 契约 | 违反的后果 |
|---|---|---|
| 26 | 一份**按类别摊开的读数**，名单必须现拉自产地（枚举 / 注册表），且**分档的并集必须等于全集**：判据核对一次、读盘时再核对一次并申报未归档的工具 | 手抄清单与新工具静默分叉 ⇒ 调用折进了原料却没被任何一档数到，率偏低而无人知晓；本仓实测凭记忆列的名单里有一个不存在的工具（`consistency_check`） |
| 27 | 一句**指路**（"要回看走势就调 X"）必须说清它住在哪一侧：常驻（每轮都在眼前）还是按需（要被 `read_file` / `use_capability` 展开才存在）。写在按需侧的指路，**被走概率的上界就是那一页被展开的次数** | 第三刀·第一口把指路写进 `rules/rhythm_control.json`（实测被读 2 次）就当作"这条动作已经交付"；真实作品上那条工具 0 次调用，而同一批数据里 `use_capability` 只被调用 1 次 —— 于是"交付"其实是"写进了一本没打开的书"。与契约 24 同族（装载类措辞），但这次的主语是我们自己写的料 |

判据 **T44–T47**（`tests/test_craft_loading_stats.py`，新增 8 条；该文件现 **28** 条，
**计数以文件为准**）：分档并集==`inspect_tools()`（含"同一工具不许被两档重复数"）、
未归档工具在文案里申报、报错/lost 的镜子不算照过、分母只认动笔轮（只读不写 ⇒ `None`）、
跨轮不算同轮自检、没调过的工具**恒占一格**且文案明说"从没调过"（缺格与零必须能分开，
同 `outcome_totals` 那条）、名单拉不到时那一格拒绝读数、端到端"造料 vs 回看"分成两格。
⇒ 九组变异各撤一次各红一条：报错也算照过 → T45；分母换成全部轮次 → T45；读盘时不传名单 → T47；
名单空时不再拒绝 → T46；未归档不再申报 → T44 那两条；分档删掉一个工具 → T44 + T45；
"造料 vs 回看"那条不点出来 → T47；没调过的不占格 → 恒在格那条；"从没调过"印成"共 0 次" → 同上。

**这一口没做的事**：
· 不改任何运行期行为（镜子没人照，系统照旧不说、也不提醒 —— 那是 E 条机制那一支，作者已定形押后）。
· `use_capability` 那 **1 次**是手工探针，**没做成读数**。它比镜子率更接近 ② 的病灶
  （"按需侧整条通道近乎没被走过"），但它是装载通道的账，不该塞进镜子这一格；
  要不要单开一张"按需通道使用表"是下一个决定。
· 0 次的原因只查到**"指路住在没展开的页面上"**这一层，再往下没查（为什么不装载能力？
  是不知道有、还是那条路对它没收益？）。读数说形状不说动机。
· ②（料的去留）所需的"哪几份料真有人读"那张表已经在读数里，但**逐份定去留是内容判断，
  仍不许我们替作者做** —— 这一口只是把证据摆上桌，没有动任何一份料。
· ⚠️ 别把这一格读成 §6.13 那张表欠的 `deslop_hit`：那个要的是**"系统报了之后作者认不认"**（采纳率），
  本格数的是**"动笔那一轮有没有去照镜子"**（调用率）。50.0% 说的是后者 ——
  检出质量这件事**仍然没有任何读数**，两条不许互相顶替。

### 第三刀·第三口·第一小口（2026-10-28 落地）：料的去留开工——先机械收双产地

§E6 第三刀欠到最后的是**料的去留**（10 份零读者 + 双产地合并）。镜子读数把证据摆齐之后开工，
作者三处定形，其中一处**没有采纳我给的任何一个形状**：

| # | 作者定形 | 这一口的处置 |
|---|---|---|
| ① | `refs/show-dont-tell.md` 里那两条句长阈值（打斗 3-8 字 / 日常 8-15 字）「**是当初拍的，整条去掉**」 | 随那份文件一起消失，**不**收进产地 `rules/rhythm_control.json`（那是选项里的"推荐"，作者按当年处理「每 500 字一个钩」的同一判法否掉了：没有依据的阈值不许系统替它说话）。产地一字未改 |
| ② | `refs/show-dont-tell.md` **整份删除**，不与 `rules/show_dont_tell.json` 合并 | 代价作者看过并接受了：6 行 Tell→Show 替换表、5 种告知式分类、6 情绪身体反应速查，这三块 rules 那份里没有 ⇒ 盘上消失（**git 历史里还能取回**：本口之前任一提交都有那份 63 行的原文）。同时**必须**摘掉常驻能力正文里指着它的那一行 —— 见下面那条现场病 |
| ③ | 短篇那族三处副本，作者没选"等值封条 / 单产地 / 只留代码"任何一项，而是反问：**要不要一个分层认知库**（通用写作认知 → 长篇专精 → 短篇专精 → 类型专精） | 这一口只做了**最小后悔动作**：钉住等值封条（零内容改动、可随时替换），把分层作为独立决策交给作者定形。理由写在下面契约 28 —— 分层的前提是"选择哪一层"这个动作有一个**有凭据的执行者**，而那正是还没定的东西 |

#### 删料的那一刻就撞上了自己的病（现场，不是推演）

`chapter-dialogue.json` 的常驻正文里有一行「电影级微观视角(Show Don't Tell): `refs/show-dont-tell.md`」。
删掉那份文件，这一行当场变成**悬空指针** —— 模型照它调 `read_file` 只会拿到"文件不存在"，
而它会以为系统坏了。这正是第三刀·第一口 D 条立的规矩（料里不许指向不存在的东西），
可当时封的只有**读数**（`tension_level`、六个评分维度）与**工具名**
（`test_prompt_never_points_at_a_tool_that_does_not_exist`），**料路径这个指针面全仓没人核对**
⇒ "料里指路"是唯一一条没被对过账的指针。本口补上（判据 T48），并给它配一条**反向自核**：
同一把尺子必须能抓到人造的悬空引用 —— 因为变异验真第一次跑就发现，把存在性核对改成恒真，
全线无感、依旧全绿（那份绿看着正是"我们核对过了"）。

#### 契约（第三刀·第三口·第一小口）

| # | 契约 | 违反的后果 |
|---|---|---|
| 28 | **允许副本的三个条件**（本仓第一次给"一个口径一个产地"开例外）：① 三个消费者**互不可见**（代码算术 / 能力正文要 `use_capability` 才存在 / 那份料要 `read_file` 才存在）；② 必须钉**等值封条**（从 AST 取执行者那份，与每侧料精确比对，按行锚取值而不是全文正则）；③ **每一侧副本都必须当场承认自己是副本**，并指出执行者是谁（"调 `write_short_story` 取配额"），不许让读料的人以为手上那份是原本 | 抽走任何一侧的数字，那一侧就当场不可执行（与 F 条"把定义押在装载不到的料上"是同一件事的另一面）；只钉等值不写声明，读料的人仍会拿自己那份去算；只写声明不钉等值，两份会各说一套而无人知晓 |
| 29 | **一句指路必须指向存在的东西**：能力正文 / refs / rules 里出现的每个 `refs/x.md`、`rules/x.json` 路径都必须在盘上存在；且**这把尺子自己要有正例**（人造的悬空引用必须被抓到） | 删料、改名、挪目录都不报错，只有模型在那一轮撞上"文件不存在"，而它的汇报会说系统坏了 —— 与契约 27（指路了≠会被走）同族，但这次连"路"都没了 |

#### 这一口的代价（第一次是**减**）

常驻两支各 **−51 字**（5815 → **5764**、4711 → **4660**）—— §3.2 那笔账**头一回往下走**，
因为删掉一份没人读的料顺带摘掉了它那一行指路。按需侧 `refs` 12748 → **11846** 字
（13 份 → **12** 份：删掉 1038 字，两处副本声明加回 136 字）；`rules` content **2288 不变**。
内置知识库从 16 份变 **15 份**（读数里"从未被读 10/16"那一格的分母随之变）。

判据 **T48**（两条：全量核对模型可见面的料路径 + 反向自核）与 **T49**（两条：
`SINGLE_CURVE_RATIO` 从 AST 取值 ↔ 能力正文 ↔ refs 那份三处逐字相等；
三条节奏阈值按行锚取值两侧相等，且数值本身钉死为 300 / 30 / 70-85，改数要过作者定形）。
⇒ 九组变异各撤一次**各红一条**：把删掉的指路加回正文 → T48；改代码那份配比 → T49；
只改 refs 一侧 / 只改能力正文一侧 → T49；只改一侧的"每 N 字" / 爽点区间 → T49 那条节奏；
把存在性核对改成恒真 → T48 的反向自核；删掉副本声明 / 删掉执行者指路 → T49。

⚠️ **两条变异第一版是存活的，而且暴露的是我自己的两个洞**（不是产品的）：
① 封条只写"盘上没有悬空"而没有正例 ⇒ 尺子退化无人知；② 副本声明的锚抓成了"文件里有没有
`write_short_story` 这几个字" ⇒ 把"与本份同源"改成"与本份无关"照样绿。两处都补了判据后才是九条全杀。
⚠️ 还有一条**方法论的**要记：第一版变异脚本**没有在每个变异之间还原文件**，于是从第二组起，
上一组残留的红被算成了本组的功劳 —— 报告里写着"九组全被杀"，实际有六组的归因是假的。
还原一次成本极低，而假归因的代价是"以为判据护住了"（登记 N33）。

**这一口没做的事**：分层认知库（作者的问题还没定形，见本节 ③）；其余 9 份零读者料的去留
（`character-design` / `hooks-chapter` / `hooks-paragraph` / `hooks-suspense` / `reversal-toolkit` /
三份 `rubric-*` 中未被点名的那些）—— 删除的连锁反应这次是靠 T48 兜住的，逐份定去留仍要过作者；
`deslop_tool.py` 其余五组词表与清单的对应关系；`short-story` 能力正文与 `short-writing-workflow.md`
那一段重复（这一口只钉了等值，**没有定谁是产地**）。

### 换轨：先确保影响面（2026-10-28 盘点 → 同日 P0-a/P0-a2 开工）

作者在这一口之后叫了停，原话是「有点失望，还是先确保，作者和 agent 对话时，能直接通过 agent
单独读设定，读矛盾，读角色，读大纲，并且作者用户删掉章节，我们是否同步删掉或更新对应的
L1 层及更高层数据」。这三问的答案是**否**，且全部是在**他自己的书上跑真代码**跑出来的 ——
台账落在新增的 [impact-surface.md](./impact-surface.md)（登记为 `ARCHITECTURE.md` N34），
本文**一条契约都还没立**：处置口径没定形就立契约，等于把六种"D1–D6"的决策替作者做了。
（**同日订正**：D1 定形为「派生的清、资产的只标不改」之后 P0-a/P0-a2 开工，
本节下方「契约（换轨）」已补立 **31–34** 四条；未定形的 D2–D6 仍一条未立。）

三问的短答（细节与行号在那份台账里，本文不抄一份副本）：

1. **能不能单独读四类地基**：常驻注入那格是**挂载了的**，但四类实测只有一类（矛盾）真送到
   模型面前；而"单独读"这条路可发现性为 **0**（`glob`/`grep` 把作品内部的 `.novelai/` 整片
   屏蔽，且回 `success=True` + 0 条 ⇒ 模型只会断定"作者没写过"）。
2. **删章有没有同步清 L1 及更高层**：**两条链只有一条清**。而且**作者书上此刻就躺着标本** ——
   已删的第 7 章仍被账本折成事实（7 条时间线事件排在"最近事件"首位），而 `index_status`
   同时报「1/1 全部可用，无缺口」。
3. **影响面有没有对应逻辑方案**：14 格里 6 格已钉住、**8 格没有方案**（6 格 🟥 零处理 +
    2 格 ⬛「结构上就没有位置」：跨章一致性无实现产地、大纲↔章节无法对账）。
    ⬛ 那一档另有一件事要说明：**第 9 格（资产改动零触发）看着像"补个触发就行"，其实补了也不对** ——
    账本/图谱/候选全部 keyed on L1，而 L1 keyed on 正文，资产那条链与它们**在任何一处都不相交**，
    所以"改了设定该重算什么"在当前形状下没有答案（那份台账 §七.3）。

#### 这一口对我自己的两条订正（都是被盘上读数逼出来的，不是我想通的）

- **推演会把缺口写大**。开工前我判断"四类地基没有读取入口"，实跑发现 `foundation` 已挂载、
  `chapter-dialogue.json` 也确实指了路 —— 缺的是**可发现性**与**一份读不回来的大纲**，
  不是"没有入口"。把缺口写大会让下一步动错地方（去造一个已经存在的东西）。
- **登记之前先查这洞是不是早就钉过**。我差点把"大纲 17997 字节判为读不懂"写成一条新发现的
  缺陷；一查 `test_asset_unreadable.py:1-19` —— 它用的就是**同一个文件、同一个"12 个
  ValidationError"**，四层防线（S/R/W/C）已落地。真实形状因此是另一件事：
  **防线拦住了"覆盖"，但没拦住"再发生"，也没给出"读回来"**（模型手上没有一个把 schema
  端给它的写入口，于是自己编一套、编完自己读不回来）。
  ⚠️ 这正是本仓那条"别凭记忆列清单"的又一形状：**没查证的缺口登记 = 给已有防线记一笔假账**。

另一条同族纪律照旧兑现：写"实测"二字之前先消掉**探针自己的伪影** —— macOS 的
`/var`→`/private/var` 让第一次写入实验报出一个与产品无关的错，那条结论差点被写进台账。

#### 契约（换轨：影响面与字段准入）

| # | 契约 | 违反的后果 |
|---|---|---|
| 30 | **写作维度字段的准入条件**：一个字段要进作者资产的 schema，必须同时提交三件事 —— ① **谁填它**（作者入口 / 采纳链，不许由系统兜底一个值冒充作者的设计决策）② **谁据它判**（有一条判读逻辑读它，全仓 grep 只命中定义处 = 零判据，不许进）③ **判了用哪一句话送到模型眼前**（那条话的位置要说得出）。三者缺一，字段不许加 | 现成标本是 `Conflict`：`timeline`（`introduced/escalated/resolved`）与 `related_threads` **早已存在**，实测作者书上唯一那条矛盾却是 `role=""`、`timeline=[]`、`intensity=5`（`candidates.py:368-370` 的 `or 5` 与 `role=""` 是**代码自己填的**），而这两个字段全仓零读取方 ⇒ **"把认知嵌进 schema 就自动产生判断"在本仓已被证伪一次**。危害不是空转而是**说谎**：`foundation_section` 每轮把这些条目念进 prompt，那个 5 会被模型当成"作者认为这场冲突强度中等"转述给作者。**加了字段却没判据，只是把"没人管"伪装成"已经支持了"**，下一个人会以为那一格已经有人在看 —— 这是"注册了≠挂载了"（契约 27 那一族）**第一次发生在字段上** |
| 31 | **同一件事的枚举只留一个产地**：`indexes/l1_index/` 的 glob 只准出现在 `l1_coverage.all_l1_files`，"这一章还在册吗"只准出现在 `chapter_utils.live_chapter_ids`；任何消费方要读这批派生，必须经 `live_l1_files` 拿（在册, 孤儿）这个切分，不许自己 glob 完各自判断。`None`（读不出册面）与空集（这本书真的一章都没有）**不许合并** —— 前者不过滤，后者全滤。**且这条"只有一个产地"必须有 AST 封条 + 封条自己要有正例**（人造第二个产地必须被抓到） | 实测改造前 `app/` 里有 **6 处**这个 glob（分属 5 个文件，`L1IndexStore` 一个文件占两条），于是"删一章之后那一章还算不算数"有六个答案：作者真书上账本已经过滤掉了（`computed_from_chapters=[9]`），同一时刻图谱 `build_projection().chapters` 仍是 `(7, 9)`、挂着已删第 7 章的 7 个事件。**修一处漏四处**就是这么来的 —— 而且**本轮当场又漏一次**：我上一轮在注释里写"五处（账本、图谱、候选、`analyze_structure`、覆盖度）"，那是**凭记忆列的**，用 `git show HEAD` 数出来覆盖度根本不 glob、`L1IndexStore.get_indexed_count` 反倒没列进来，而它正是**侧栏"L1 进度"的分子**：1 章的书数文件得 2，一本删空而留着残留的书会被 `global_index.py:170` 那句 `> 0` 报成 `status="completed"`（与 N32 那个"名单里有一个不存在的工具"同一条律）。`None`/空集合并的代价是把一次目录读抖动演成"整本书没有剧情"，模型会照这句话向作者汇报（`test_an_unreadable_chapter_face_never_empties_the_ledger` 的第一版是**假通过**：它直接 monkeypatch 返回值，`try/except` 一行没跑） |
| 32 | **派生缓存的键必须覆盖它的全部输入**。L1 投影的输入有两个：L1 文件本身 **和** 在册章名单。只按文件指纹缓存 = 漏了一个输入 | 删一章既不写 L1 也不动它的 mtime，所以指纹前后完全相等 —— 读侧那道新加的过滤在进程内等于没生效，缓存会把刚被过滤掉的幽灵原样端回来，界面上"删了一章、账本照旧"要撑到下一次 L1 被重写才消失，而那可能永远不来。账本与图谱两台（`test_get_state_does_not_serve_the_ghost_from_cache` / `test_projection_cache_does_not_serve_the_ghost_from_cache`）是同一条律的两个实例 |
| 33 | **"删一章"的派生清理住在本体（`ChapterStore.delete`），不住在调用方**：调用方只发起一次删除，"这件事有几个来做的人"不由调用方决定。清理的**各步互不阻断**（各自 try + 各自 warning），任何一步失败都不许把整次删除变成报错或静默跳过 | 改造前清理住在 HTTP 端点的私有函数里，于是第二条链（撤回任务 `action=="delete"` 只调 `store.delete`）一个派生都没清 —— 作者书上那份 `chapter_00007.json` 就是这么留下的。**"清理失败 ≠ 删除失败"**：正文已经删了，抛异常等于对作者说"没删成"而盘上那一章已经没了（假账反着记）。⚠️ 本条的判据第一版只打爆了 L1 那一步，"提案清理失败改成 raise"这条变异活着 —— **没被执行过的 `except` 分支里的代码，删掉与改掉都没有差别**，每个 `except` 都得各炸一次 |
| 34 | **兜底与根治两条都要有，谁也不许以对方为由撤**：写侧清干净了，读侧的在册过滤仍不许撤（盘上的历史残留、清理失败的残局都还在）；读侧过滤生效了，写侧也不许说"投影会自己跟上"。而过滤掉的孤儿**必须当场说出来**，措辞还不许与"待补的缺口"互换 —— 对残留说"还没提取过"就是假话，模型会去 `extract_chapter_l1` 把已删章节的剧情重新提回账本 | 作者真书此刻就是这条的现实形态：那份 L1 还在盘上，读侧把它排除并申报成孤儿（`index_status` 单独一行 + 账本那一格 `orphan_l1_chapters`），而"要不要跑一次全书清扫"仍是作者的决策（D1 只定了派生/资产口径，没定清扫）。措辞那条由变异验真钉住：只断"说了不许 extract"挡不住同一段里再加一句"去 extract 补齐"，**必须按段做正反对断**。⚠️ 后半句当日即被作者定形作废：**残留由系统自动清**（⇒ P0-a3），"仍是作者的决策"那句不再成立 |
| 35 | **边界类判据同一条律：一句话只有一个产地，有几个执行点就调几次，且必须判在任何副作用之前**。`write_file`/`edit_file`/`json_edit` 三个写盘点各调一次 `_write_boundary_guard`，不许任何一处自己抄一份措辞或一份实现；判的位置要在 `mkdir` 与 `exists()` **之前**（否则拒写了但目录已建出来、或对受保护路径回一句"文件不存在"被模型当成"那我自己建一个"）；**取锚时不许带写副作用**（`create=False`）；**也不许留"永不可达的兜底"** —— 一条 `if 锚 == 根目录: return None` 的分支，在锚由 `root/".novelai"/"indexes"` 恒等算出来的时候永远不成立，它看着像安全网，实际是一句谁也验不了的谎 | 实测改造前"`indexes/**` 只可由正文重算"这句话**只有一个执行者**（`json_edit`），另两个写盘点直接改得动，而手改那一格 `story_state.characters` 之后 `read_story_state` 立刻当真（角色 10→11）⇒ **一次工具调用就能造出一条作者从没写过的剧情**。这与契约 31 是同一条律的两个域（枚举 / 边界），病根也一样：一份目录里躺着两份措辞，就会有第三个点一句也不说。封条 `test_the_derived_layer_has_one_guard_shared_by_the_three_write_points` 认**函数体里的调用**（含 `AsyncFunctionDef`，只认 `FunctionDef` 会得空集而误判"没人调用"），并配正例：变异 C10 让 `write_file` 绕过共享入口直接调 `_derived_write_guard` —— **行为一模一样**而封条当场红。误伤那一侧由正例钉住（`.novelai/indexes_backup/清单.md`、`notes/indexes_复盘.md` 必须仍可写，变异 C5"改成按名字猜"因此被杀）|
| 36 | **验"拦得住"的判据，本体是一段真攻击**：它的动作就是往那个受保护的对象写。⇒ 任何**撤掉保护**的变异，都**不许**跑到那条判据上（`--deselect`），且变异脚本必须**逐组比对被保护对象的指纹**，有差异直接中止。"我记得哪几条会写"不算防护 —— 以后有人往同一节里加第三条攻击用例，红的是"意料之外的判据"，而仓库已经被改了 | 本仓第一次栽在这条上就是 P0-b 当日：第一版变异脚本**整文件**跑 `test_craft_loading_reminder.py`，于是 C1/C2（撤 `write_file`/`edit_file` 的闸门）那两组里，`test_writing_into_the_built_in_knowledge_base_is_refused` 照常执行它的攻击，**真的把安装目录里的 `backend/app/data/writing_rules/rhythm_control.json` 写成了 `{}`**，下一次全量收集当场 `KeyError: 'content'`。可恢复只因为它在 git 里（`git show HEAD:<path>` 逐字节还原并核对）—— **作者真书若落在变异射程内就没有 HEAD 可还原**。修好的脚本见 `/tmp/p0b_mutations.py`：`INSTALL_DIRS` 两棵树的 sha256 基线 + 每组跑完核对 |
| 37 | **写侧改动的射程包括开发机上那个正在跑的后端**：在本仓，**一次源码存盘 = 拿作者的真实作品跑一遍新写的逻辑**。所以 ① 带删除/覆盖的改动落地前先确认有没有 `--reload` 进程活着（`pgrep -f "uvicorn.*--reload"`），活着就**别在真仓库上试错** —— 变异一律跑**影子副本**；② **进程的启动/恢复路径不许带写侧副作用**（`open_project(sweep=…)` 那个开关就是为此存在）——"恢复上次打开的项目"不是作者点了打开，那一刻没有任何人在看日志；③ **哨兵的基线为空等于没有哨兵**：受保护对象读不到时必须拒绝开工，不许默默报 ✅ | 2026-10-28 16:51 的实伤，取证到秒：`ProjectContext` 单例在 **`__init__`（import 期）**就调 `_restore_last_project() → open_project()`，而我刚把 L1 残留清理挂进 `open_project`，**存盘下一秒**（`project_context.py` mtime `16:51:01` vs 作者书 `l1_index/` 目录 mtime `16:51:02`）那个从 10 月 23 就在跑的 `uv run uvicorn app.main:app --reload`（pid 20816/20817）就 import 了新代码、恢复上次项目、**删掉作者真书里的 `chapter_00007.json`**。全书其余文件 15:00 后零改动、回收站里没有 ⇒ 排除"作者手删 / 在 app 里操作"。那次删的**内容**没错（第 7 章确实早就不在书里，也正是作者要求自动清的东西），错的是机制：下一次写侧判据写错，删的就是还活着的章。⚠️ 同一条律的第二层才是更难发现的那层：**我为这次事故写的哨兵自己也是恒真的** —— `/tmp/p0a3_mutations.py` 第一版把作者书路径写成不存在的 `~/Documents/NovelAI/372bf698`，`if REAL_L1.exists()` 恒假 ⇒ 基线里一个真书文件都没有，11 组变异跑完照样报"与基线逐字节一致"。**读不到被测对象的尺子比没有尺子更糟**（契约 29 的反向自核在此第三次重现），现在脚本基线为空即 `sys.exit(1)`，并默认跑 `/tmp/p0a3_work` 那份副本 |
| 38 | **进常驻段的枚举有三条硬约束，每条都得是判据而不是注释**：① **只 `stat`，不许读内容** —— 常驻段每轮都付，读全文等于造一笔随内容体积线性涨的 IO 账；② **一句陈述也要实测** —— 段里印出去的每个事实（"这条通道读得到"、"那条通道看不见"）都必须被真通道跑一次，正向跑（拿渲染出的路径交给 `read_file` 要求读到全文）与反向跑（拿同一个 pattern 交给 `glob` 要求列不到）**两头都要钉**，否则那句陈述自己会变成下一句谎；③ **念出去的路径必须从同一个锚推导**（`relative_to(root)`），既不许硬编码、也不许在**测试里**用同一个字面串当期望值 —— 两边一起错就一起绿。另加一条与内容无关的：**只陈述存在，不替作者定归属**（没有确认过的定义就不许说它"是什么"） | D2 的实测形状：作者真书 `world_bible/` 里有 `story_outline.md`(12077B) / `tech_base_v3.md`(14932B)，全仓 `app/` **零读取方**，而 `read_file` 读得到 4504/5476 字符全文、`glob` 回 `count=0` —— **缺的不是权限是指路**。三条约束各自对应一次我自己造的错：① 若不钉成判据，下一个改这里的人会"顺手数一下字数"，那笔账从此每轮都付而模型多半不会去读；② 只断"路径指向盘上存在的文件"挡不住通道不认它 —— 那时模型读到"文件不存在"，会向作者汇报**系统坏了**；而那句"`glob` 看不见"如果哪天不再属实，它就是新的"带着证据说没有"（正是 §可发现性 那一格的病）；③ 我在写下"不拼字符串"这句注释的**同一口**就拼了一个 `f".novelai/world_bible/{name}"`，靠变异 N3 才逼出来 —— 已改为 `f.relative_to(root)`。代价这一口实测 **+344 字符/轮**（同书同渲染、把新格 monkeypatch 成空值做对照跑出来的，不是估的）；判据 8 条 + 变异 **10 组全杀**（`/tmp/d2_mutations.py`，跑影子副本 `/tmp/d2_work`，作者真书 23 个文件 + 安装知识库 15 个逐组比对 sha256 **且盯文件个数**）|


⚠️ 这条契约的来路要记着：它不是我们想出来的，是**作者拿一段外部设计来问"是不是正解"**，
对方主张"垂直认知应该嵌进 schema 本身"并列出具体字段 —— 我们去查那些字段，**发现早就有了**，
再查填没填、有没有人读，才发现药方在我们这里已经吃过一副且正在发霉。
**被问"这样对不对"时先去盘上核它的前提，比评价它的逻辑更能产出契约。**

### 第一刀没做的事（照实登记，别让它被读成已解决）

- **旧章不会自动补上这一层。** 提取有 `text_hash` 缓存（正文没变就命中返回旧 L1），
  所以历史上那 11 份索引**永久缺这一格**，直到作者改正文或显式重提取。
  ⇒ 读侧的覆盖率申报就是把这件事当着模型说清楚。**刻意不在这刀里做批量重提取**：
  那是 220 次 LLM 调用量级的真实花费 + 会改写作者已经看过的索引，属另一条决策。
- **四张读数的另外三张**（地基成熟度已有、钩子与悬念债、作者干预画像）不在本刀。
  本刀只保证"情绪供给"这张读数**第一次有了数据源**。
- `rules/*.json` 的 `activation` / `injection` 字段仍全仓零读取方（N6）。本刀不接这个口 ——
  它要么接上生产者要么删字段，但那件事应与"工艺知识怎么被装载"一并决策，不顺手做。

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
| E4 | 能力面 | 闭环（一条能力一个 JSON + 编译进 system 前缀 + 启动期工具面校验） | 闭环（L1 目录常驻 / L2 `use_capability` 命中才进 + 跨轮续期 / 挂载清单来自能力声明） | 目录不随能力包开关过滤（今天无开关 UI，见 §E4 有意取舍第 3 条）；`io_contract` 未做（P5） |
| E5 | 落地通道 | **两半均已落地**（第一半：三处文案 + `test_pending_channel_disclosure.py` 9 条；第二半：`proposal_landing.land_proposal` 唯一实现 + `pending_approval` 凭据 + 零参数 `land_pending_proposals` + `test_pending_landing.py` 14 条） | 作者点按钮那条路闭环（顶栏「全保留」/ 逐处 ✓ 图标）；**对话那条也已接通**（发消息时勾那枚「同时保留本章 N 处待审改动」，默认关闭、一次一投），且模型知道两个入口各在哪 | 原病灶（闸门射程内 90 次成功写入有 **81 次停在待审**而 agent 无从落地）已解；服务层"有批拒无批采"的不对称随契约 1 收平；**仍未解**：作者可以在不展开逐处 diff 的情况下点批量保留（`acceptAll` 本来就能，不是新通道带来的），要治它得先有"展没展开"的读数 |
| E6 | 创作认知层 | **两刀均已落地**。第一刀：`EmotionalEngine` schema + 两道落盘白名单补键 + 读侧覆盖率申报 + `_analyze_opening_density` 改名 + description 重写（判据 8 条 T1–T7）。第二刀：「本轮读没读写作规则」收成事件流的纯投影，四条写正文出口**尾部**挂提醒（含闸门那条 90% 的路）+ `activation.chapter_range` 第一次有读取方 + 13 份料自述加载路径改真通道 + 「只读」在三个写盘点上真拦得住（判据 22 条 T11–T21）。**第二刀·补**：那条 27.3% 从一次性探针变成**可重算读数**（`services/analytics/craft_loading.py` + 脚本下家），并因此抓出当年三格副本虚高（348→274、`rules/` 13→9、`refs/` 5→3，射程内待审率 90%→87%）（判据 18 条 T22–T33）。**第三刀·第一口**：`rules`/`refs`/`deslop_tool` 里那四组**互相打脸**的口径合一（密度阈值 500 vs 3000/5000、章尾禁项三处互不重合、「黄金三章铁律」重名、两处指向**不存在读数**的悬空引用），四份料 + `chapter-dialogue` 正文一行改口（判据 9 条 T34–T37）。**第三刀·第二口**：产地自足——A/B/C 档位定义与「每章至少 1 个 B 档」底线收进 `rules`、平台线改成"你读它之前它对你不存在，要用先 `read_file`"；情绪标尺只剩一把（料里的双极刻度与 `write_short_story` 的「虐≥8/爽≥7/甜≥6」整条去掉，四个旧观测枚举换成四感）；词表与标尺的封条射程从"三处已知产地"扩到整棵 `app/`（判据新增 7 条 T38–T41，另两条旧判据改了形状）。**E 条·第一小口**：`[写作参考]` 那句「按需 read_file」也改口成"**refs 系统不数**、盘上没有凭据、真读了就报文件名"（机制未动），并给那条「上线后 < 50% 再谈由代码替它读」的门槛安上分母产地（没样本时输出"不具备评估资格"）——契约 24–25，判据 T42 + T43 两条。**镜子读数**：把「自我评估工具在动笔轮里有没有被调」做成同一张读数上的第四格（名单现拉自 `ToolCategory.INSPECT`，四档并集==全集由判据核对；只有回执 `ok` 算照过；名单拉不到时那一格**拒绝读数**）——契约 26–27，判据 T44–T47 共 8 条，九组变异全被杀。**零副作用**：不改行为、不加提醒、常驻前缀一字未涨。**第三口·第一小口**（料的去留开工）：作者三处定形 —— `refs/show-dont-tell.md` **整份删除**（不并内容）、句长阈值 3-8/8-15 **整条去掉**（"当初拍的"）、短篇那族**先钉等值封条**（作者反问"要不要分层认知库"，方向未定形，故只做最小后悔动作）。删料当场撞上本仓自己的病：常驻正文那一行「电影级微观视角: `refs/show-dont-tell.md`」变成**悬空指针** ⇒ 补契约 29 + 判据 T48（模型可见面的料路径必须存在于盘上，并带一条**反向自核**——尺子自己必须能抓到人造的悬空引用）；契约 28 是本仓第一次给"一个口径一个产地"**开例外**（三消费者互不可见时允许副本，但必须钉等值 + 每侧当场承认自己是副本并指出执行者） | 作者侧口径进了**两支共享**的常驻能力正文 `[情绪优先]`（期待感/爽感/危机感/代入感，一项都不推动 = 无效内容）；判断词表与观测词表**合一**（三处产地逐字相等）；`[写作规则]` 那句「强制」已改成有背书的说法，两支各 +87 字；第三刀·第一口两支各 **+2**（现量 **5677 / 4573**），代价主要在 `rules` 三份 `content` 1603 → **2072**（**单一产地的定价：产地必须说全，副本看着省字**）；**第二口不碰常驻**（两支仍 5677 / 4573，收口径花的字全落在按需那一侧：`rules` content → **2288**、13 份 `refs` → **12748**）；**E 条·第一小口两支各 +138**（现量 **5815 / 4711**）—— ⚠️ 这条代价值得记：**给"没人统计"说句真话，比补上那个统计更贵**，因为它进的是每轮都付的前缀。**⚠️ 第三口·第一小口两支各 −51**（现量 **5764 / 4660**）—— 那笔账**头一回往下走**（删掉一份没人读的料顺带摘掉它那一行指路）；按需侧 `refs` 12748 → **11846**（13 份 → **12** 份），`rules` content **2288 不变** | **这一刀只把链接上、把话说真，没有把数据与内容灌进去**：真实作品 11 份 L1 仍零覆盖（`text_hash` 命中，不批量重提取）；**提醒的疗效仍是零样本**（读数已经能算，但 `REMINDER_MARK` 在事件流里出现 **0** 次 —— 那条提醒之后没有真实会话跑过，基线之外无结论）；⚠️ **第三刀最大的发现是装载机制本身**：`rules/` 三份**全被读过**（9 次）、`refs/` 十三份**十份从没被读过**（3 次）—— 那条只读提醒治好了"强制"的谎，同时把 `refs` 的零读者状态**制度化了**，这一条（E）比内容重复严重，排在内容去留之前；**第三刀·第二口已收 F+G**（产地自足 + 情绪标尺只剩一把 + 词表封条扩到整棵 `app/`）；**第三口**待收：~~10 份零读者料的去留~~ → **第三口·第一小口已删 1 份**（`show-dont-tell.md`），零读者现量 **9/15 份**（`scripts/report_craft_loading.py` 2026-10-28 实测；分母从 16 变 15 是删料的结果，不是新读数）；~~`show-dont-tell` 双产地合并~~ → **作者定形：整份删除不并内容**；仍待收：`deslop_tool.py` 其余五组词表与清单的对应关系、`opening-design.md` 那处 500 字与产地 300 字去留、`short-story` 能力正文与 `short-writing-workflow.md` 的重复段（这一口只钉了**等值封条**，**谁是产地仍未定**）、其余 9 份零读者料的逐份去留；`hooks-suspense.md` 的「悬念强度五级 + 章型」同族但更弱，**登记不修**；教学层零开工。**⚠️ 作者新提的一条尚未定形**：要不要建**分层认知库**（通用写作认知 → 长篇专精 → 短篇专精 → 类型专精）—— 见下面那一节末"这一口没做的事"。**镜子读数给出的三条新欠账**：① 那句"我检查过了"在**稿级有一半凭据**（`deslop_chapter` 11/22）、**书级零凭据**（`analyze_structure` 0/22），而工具早已授予主 agent；② 原因是**指路住在没展开的页面上** —— `deslop` 的指路在常驻工作流里，`analyze_structure` 的两处指路一份在 `rules/`（被读 2 次）一份在 `cross-chapter-audit` 能力正文里，而 **`use_capability` 61 轮只被调用 1 次**（那条能力从未装载）⇒ **写在按需侧的指路，被走概率的上界就是那一页被展开的次数**（契约 27，登记 N32）；③ L1 被生产 **35** 次、被聚合读回 **0** 次，第一刀那层字段的消费端至今没人走。`use_capability` 那张账**仍是手工探针没做成读数**（它是装载通道的账，不属镜子这一格） |
| — | 审批策略 | `pre-execute` 接缝就绪 + 内建策略装配点（`install_builtin_policies`） | **闭环（audit-only）** | `approval_required` 有读取方并记审计；但只放行不拦截，`web_fetch` 的文案已改成如实描述（N8 收口） |

N1-N38 的处置状态见 [`ARCHITECTURE.md` §8.2](../ARCHITECTURE.md)。

---

**最后更新**: 2026-10-30（**刀 1b「四格」｜作者订正了一个我一直当成一体的概念 + 我违约契约 37 一次的取证**

这一口只动读侧统计，**提示词层一字未动**（复跑现量：两支仍 **5764 / 4660**）。但有两件事必须记在这里。

**① 概念的产地**：作者的原话是「**人设与设定是两个概念，人设我理解是角色相关，设定包括世界观设定，
规则设定等**」+「**矛盾和伏笔各自维护，四格**」⇒ 统计桶那一格 `bible`「人设与设定」拆成
人物 / 设定 / 矛盾 / 伏笔 四格。与本仓那条老律一致的地方是：**格名不许在统计层再抄一份中文** ——
`ASSET_BUCKETS` 逐格由 `ASSET_LABELS`（对作者说话的名字唯一产地）与 `ASSET_MODULES` 现推，
AST 封条盯着（等值断言抓不到"抄了一份"，因为抄的与取的值本来就相等）。
同目录里 `.md` 手稿与 `meta.json` / `candidates_ignored.json` **各留一格、不许冒充资产格** ——
替一份手稿判它是人设还是设定属**内容判断**，不由路径判据替作者做（契约 30 同一条立场换了对象）。
现场读数（作者真书 `372bf698` 的 19 次非章节写入）：旧「大纲 9 / 人设与设定 4 / 记账 6」→
新「大纲 8 / **手稿（未分格）5** / 记账 6」—— 那 1 次搬家就是靶心：`story_outline.md` 的写入
以前被「名字里含 outline」领进**大纲**那一格，而权威那份是 `outline.json`。

**② 我违约了契约 37，取证一起写**：我依据**上一口**写在回执里那句"后端此刻是停着的"就动了 `app/`，
而作者 11:37:40 已重启后端（并写掉第 10 章《清场夜》）。现跑后果：**真书在我存盘之后被动过的文件数 = 0**，
哨兵报的 `128 → 142` 全是作者那一轮写作留下的；没出事的原因是那两处恰好是**纯读判据**，
**这不是理由**。⇒ 立**契约 42**：**停机答复不跨轮有效** —— 动 `app/` 之前必须**现跑**
`pgrep -f "uvicorn.*--reload"` 并把结果与时刻写进回执；**哨兵基线必须在每次施工开始时重取**
（这次那 14 个文件差点把作者自己的写作报成"我搞坏了" —— **基线旧一格，尺子就假一格**）。
**同日刀 2 给这条契约补上另一半（我这边做不到的那一半）**：拿"停机窗口"授权时**不许把"替他重启后端"算进我能兑现的承诺** ——
`app/main.py` 在 import 期就 `setup_logging()`，而日志目录在 `~/.novelai/logs`（沙箱外），子进程必然
`PermissionError` 起不来；申请沙箱外执行也一样被拦。**停机窗口只能兑现"停"不能兑现"启"** ⇒ 要么作者自己跑
`backend/start-dev.sh`，要么他先把 `~/.novelai` 加进沙箱白名单；在他启回之前**新代码不在活服务上**，
报数时不许写成"已生效"。（取证见 `impact-surface.md` §十八）

判据 5 条 + 变异 8 组全杀（`/tmp/e_mutations.py`，影子副本，每组还原 + 被保护对象逐组指纹），
全量 **`2100 passed`**、ruff 干净。回执 [docs/impact-surface.md](./impact-surface.md) §十六，
登记 `ARCHITECTURE.md` v2.24 / N37。
**四条定形只落了 1/4**：② 采纳态与读侧闸门（代价已量：15 次真调用全成功，
而它挡得住「模型自己去翻原料」、挡不住「系统把原料递到它面前」）、③ **要返工昨天那把 `create`**
（作者答了"落盘 + 标识字段"，但那份文件住哪未点名，且要订正 `candidates.py` 的 N2「候选不落盘」）、
④ **D9 作者选了「其他」却没留下文字 ⇒ 那条现在是空的，我不替他填**。
（⚠️ 原本登记在这里的那条"前端候选区 角色/设定、后端 人物/设定、作者口中的人设**三个词并存**，等作者点名再动"—— **同日已由刀 1c 收口**，见下面那段。）
**同日续口｜刀 1c「格名统一」**（登记 `ARCHITECTURE.md` v2.25 / N38，回执 §十七）：我把那三个词并存登记成等作者点名的措辞决策，作者回的是判据 ——
「**你认为人物和角色是不是同一个东西，是的话你就直接统一成角色**」⇒ 答案**是同一个东西**，而凭据在仓里：`StepCharacterConfig` 的**类文档串写「人物塑造配置」、它自己的字段说明写「角色列表」**，
同一个类里两个词，不待跨端对账就自证。落地：格名唯一产地 `ASSET_LABELS["characters"]` 定名**「角色」** ——
**一处改则常驻段、409 文案、改动卡 label、两把工具回执、过程面板全跟着变**，连昨天刚立的统计桶名都没动一行代码就跟着变了（那就是"逐格取自产地"要吃的红利）。
模型可见面三份手抄一起改（能力正文那行指路 + `edit_world_bible` / `read_asset_version_diff` 的 description）——
**这三份手抄本来就是第二个家**：本轮只把词对齐，"那一行该由产地渲染而不是手写"仍欠着，排在第 3 刀。
⚠️ **两处刻意不动并各立判据**：权益功能名「人物关系图谱」指 graph 那件事（与端点 `require_feature` 同名同源，
改了立刻断 —— 变异 m-f5 实测判据红 **加** collection 期 `KeyError`）、`readiness.py` 里那句「设定，人物，矛盾…」是**作者的原话引语**（改引语=伪造证据）。
判据 **5 条**（含一条**跨端对账**：读不到前端文件就红，**不许用 skip 把"看不见"造成"通过"**）+ 变异 **9 组全杀**；
全量 **`2105 passed`**、**前端 `npm run test:lib` 195 passed**、常驻前缀两支 **±0 字**（复跑 5764 / 4660 ——
"人物"与"角色"等长，但等长不等于免费，这次确实没涨）。
⚠️ 两条方法论都关于**沙箱**而不是代码：只读的那棵树也必须在副本里存在（第一版只复制两份 `.tsx`，基线 3 条红 —— 那不是代码坏，是**尺子读不到对象**）；
collection 期的 `KeyError` 会把整组吃掉 —— **"采集失败分开报"之后还得让判据真跑起来**，否则"没跑到"会被读成"没杀掉"。
**契约 42 这一口是现跑执行的**：动 `app/` 之前 `pgrep` 于 14:07:22 确认零热重载，不是引用上一轮那句"停着"；哨兵按本轮重取的基线（142 / 1526 / 3）逐组比对，末次一字不差。）

**同日续口｜刀 2「采纳态」**（登记 `ARCHITECTURE.md` v2.26 / N39，回执 [docs/impact-surface.md](./impact-surface.md) §十八）：作者三条定形落成 json 上一格 `adoption`（`pending` / `approved` / **`None`**，`None` = 已采纳）——
「采纳后才允许 agent 读」+「agent 自建的**也要等作者打标才可见**」+「**落盘后增加标识字段，标注采纳状态即可**」。
他这一口还问我"这些数据是数据库还是 json"：**纯 json**（现跑坐实：五个面板端点零 DB 依赖、库里 `characters`/`outlines`/`work_worldbuilding`/`work_conflict_systems` 全 0 行；ORM 声明 35 张表而库里 22 张不存在，死 schema 记第 3 刀）
⇒ 这一刀**没搬家**，只在条目上加一格。
⚠️ **上面那句「ORM 声明 35 张表而库里 22 张不存在」是取证错误，第 3 刀已订正**（不是改写读数，是拿错了对象）：
它量的 `backend/sqlite_db.db` 是 2025-11-10 造的遗留文件、被 `.gitignore` 忽略、engine 根本不通向它；
活库是 `~/.novelai/novelai.db`（`settings.py:224`），里面 **35 张声明一张不缺**（另加 `alembic_version` = 36 张）、
31 张 0 行。"内容不住数据库"这个结论一字未变，但它现在有一条更硬的凭据：**代码声明 35 张、代码自己只读 20 张** ——
第 3 刀清的就是这 15 张（见下面那段续口）。

⚠️ **本口的两笔上下文账**（本文的主线就是这两笔）：

· **常驻段 ±0 字**：真书《吞噬星空》盘上没有待批条目（`pending_content` 四格全 0），同一份书在刀 2 之前/之后
  各渲染一次 `foundation_section` —— 都是 **1334 字符 / 3618 字节**，`counts` 逐格一致。那句「另有 N 条
  还没打标的建议」只在**真有待批条目**时出现，产地一处（`_pending_note`，三处出口都念它）。
  ⚠️ 这条**必须两侧同跑对照**：单跑一遍只得到"今天多长"，得不到"这一口有没有涨"。
· **涨在逐请求的 `tools` 数组**：`description` 合计 6600 → **7119 字**、序列化 **18500 → 19034 字符**（+534）。
  原因是作者选的是"**提前教模型**"（而不是"让它撞一次拒绝再学"）：那句 `ASSET_WRITE_NOTE` 由
  `write_file` / `edit_file` / `json_edit` 三把工具各拼一次 —— **产地一处、消费者三个**，
  判据盯着"这句话在文件里只出现一次"与"三处都拼的是它"。而 `tools` 位于整条前缀最前（§E4 立场 1）
  ⇒ **上线后前缀缓存失效一次**，重启字节稳定即恢复命中。这一口**工具总数不变（31）**，
  只多了一条**作者用的端点**（`POST /bible/entry/adoption`，agent 手上没有通往它的路，已钉封条）。

⇒ 立**契约 43**：**"判不了"不等于"判过"** —— 一条防线在"我判不了"那一支上放行之前，必须先问
**这次放行会让谁受益**；若它会抹掉"谁还没被批准"这件事的凭据，就必须拒（实测形状：`edit_file` 删掉
`"adoption": "pending"` 那一行 ⇒ 尾逗号让整份 json 失焦 ⇒ 对称版本"没判"，但下一步修好文件时就
"判过了，没问题"）。它不是契约 30 那句「读不懂 ≠ 没有」的重复：那句管**读数怎么说**，这句管**防线怎么放**。

⚠️ 本口也被自己的尺子骗了一次（**契约 37 第八次兑现**）：变异 `m-g13` 第一轮**全绿** —— 那条"子对象不算条目"
的 fixture 里 `PlotThread` 少了必填的 `type` ⇒ 整份模型读不出来 ⇒ 判据走的是"承认判不了"那一支 ⇒
**断言"放行"其实什么都没断言**。补成"这一格不在的不许进堆 **且** 真条目必须进堆"才杀掉，并把
"自证 payload 读得出来"做成 helper 铺进每条断言放行的判据（形状写进 `impact-surface.md` 复现第 17 条）。
另有一条方法论：**影子树要把判据要读的对象带全** —— 这轮 `test_release_gate.py` 在影子树里红 11 条，
全部要 `.git` / `.gitignore` / 仓内 `.venv` / eslint，那是"尺子读不到对象"，报数时必须与代码红分开写。

判据 **27 条**（`tests/test_asset_adoption.py`）+ 变异 **18 组全杀**（`/tmp/g_mutations.py`，
影子树 `/tmp/g_full` 带齐 `scripts`/`docs`/两个前端 `src`，pristine 单独一份，每组还原 + 被保护对象逐组指纹，
基线先绿 153 passed 才开工）；真仓库全量 **`2132 passed`**、ruff 对本刀 13 个文件干净、
哨兵（本轮基线 142 / 1526 / 3）变异逐组 + 落盘前后一字不差。
**契约 42 现跑执行**：`pgrep` 见 `pid 32939 / 32940` 仍在跑 ⇒ 先取本轮授权 → `kill` → 零进程 →
**16:39:34** 落盘。授权选项里那半句"**再把后端启回来**"我**没做到**，取证（逐份日志与命令行见 `impact-surface.md` §十八）：
子进程 import `app.main` 走到 `setup_logging()` 建 file sink 时 **`PermissionError: ~/.novelai/logs/app_2026-10-30.log`**，
申请沙箱外执行仍然被拦 ⇒ 收尾核对 `pgrep` 无输出、`lsof -iTCP:18888 -sTCP:LISTEN` 无监听（**没留半死进程占端口**）。
**这条要写进契约 42 的射程**：以后拿"停机窗口"授权时**不许把"替他重启"算进我能兑现的一半** ——
重启必须由作者跑 `backend/start-dev.sh`，或者他先把 `~/.novelai` 加进沙箱白名单；
在他启回之前，**新代码不在活服务上**（面板看不见 `adoption`、那条端点也还不存在），报数时不许把这说成"已生效"。
**没做（作者定）**：**2b 前端**四个面板的待批标记与采纳按钮（后端门已在、数据已带出，作者看得见却点不动 ——
这条要说在前面，别让 2a 看起来像闭环）；`read_file` 直读 `l1_index` 那条闸门（D7 的 ②）；
**D9 那句空着的话**；以及一条本口发现但**故意不修**的不对称 —— 大纲那一格的内容进上下文走
`outline_context_section`，**不过 `is_adopted`**，它与"第 2 刀大纲整格退出"是同一件事。）

**续口｜第 3 刀「死 schema」（2026-11-02）**（登记 `ARCHITECTURE.md` v2.27 / N40，回执 [docs/impact-surface.md](./impact-surface.md) §十九）：
作者一句话「**清理刚发现的垃圾schema和无用幽灵表**」。这一口**不动提示词、不动料，模型可见面三个数一字不变**
（常驻段 1334 字符 / 3618 字节、`description` 合计 7119 字、工具 31 个 —— 现跑复量，见 §3.2 那笔账不动），
但它给本文添了三条方法论，都是**我自己的尺子先错过**换来的：

· **先问 engine 指向哪个文件，再问"库里有什么"**：上一口那句"22 张表不存在"量的是 `.gitignore` 里那份遗留库
（订正见上面）。本口把**活库快照**（表清单 + 逐张行数 + 文件大小）当成被保护对象，落刀前后各取一次 ——
作者定形"不 DROP"，所以它必须一字不差（实测 36 张 / 737280 字节 / 4 张非空，前后一致）。
· **引用归因必须做到符号级**：六个 ORM 类与 json 世界圣经的 Pydantic 模型**同名**，文本 grep 会把死的数成活
（我第一版就这么数，"引用方"里一半其实是 `world_bible`）。这一条不只是施工前的功课，它成了判据本身
（`test_the_pydantic_same_names_are_not_collateral_damage`：删死的一侧，活的那六个必须还在）。
· **否定证据要有正例对照**：`git show --stat <sha> -- backend/app/models` 输出 0 行之前，先把路径过滤去掉再跑一次
（26 / 35 个文件），证明这把尺子读得到东西。契约 37 那一族**第九次**兑现的形态是：我把"代码里出现 `conflicts`
字符串"当违规，当场抓到 **57 处全是假阳**（那些是 json 那一侧的模块名）—— 判据收窄成 `Table("死表")` /
`text("…死表…")` 两个真形态，并在同一条判据里人为造两个反例验扫描器；另外专门加了一条**清单对账**
（`DEAD(15) ∪ KEPT(20)` 必须正好等于 35），因为"漏写一张死表"时另外两条封条**照样绿** —— 那正是空转的形状。

另记两件与上下文无关但会影响下一口的：① **契约 42 的边界补了一半** —— 这一口 `pgrep` 见 `pid 41882/41883`
仍在跑，但我**没要停机窗口**：落盘顺序按"每一步中间态都能 import"排（先改 `models/__init__.py`、再摘三个
re-export、最后删文件），日志实测两次热重载各自走到 `应用启动完成`、`/docs` 全程 200。**这不 generalize** ——
会执行写盘逻辑的那几刀（第 1、2 刀那种）仍要先取授权再停。② **lint 棘轮抓到我一次**：删代码顺手消掉一条
`E402` ⇒ 「台账比实际松」红 ⇒ 走唯一合法路径 `scripts/release_gate.py --update` 把台账 68 键收到 **67 键**，
而不是把那条判据放宽（这一条与本口的删除同形：**还了债就要下调上限**，否则口子允许它再长回来）。

**哨兵升级**（本口新增的保护形状）：聚合 sha 只能报"有区别"，指不出是哪一处 —— `372bf698` 那本的聚合 sha
 在文件与目录 mtime 零变化的情况下变了（`00fdd4…`→`bf4b60…`，文件数仍 142，服务日志零作品写入），归因未定，
 已把哨兵改成**逐文件 sha + mtime 清单**（内容变 / 增 / 删 三档分开，`find -type d -newermt` 管增删），
 下一口若再动就能点名。⚠️ **同形异常第二条就在本口的保护对象上**：活库 `novelai.db` 的字节 sha 也在两个读数之间
 变了一次（`a78ab18b…`→`80595d4d…`）而 **inode / size / mtime 全未变** —— 所以那一口的"落刀前后一字不差"
 只能说**表清单与逐张行数**没变，不能说整份文件没动（我第一版把前者写成了后者，已订正）。
 两处共同点一致（内容变 / mtime 不变 / 计数不变），且落盘 + 文档 + 三遍全量之后再取一次**全部零变化**
 ⇒ 更像同一个外部机制（按原时间戳落回文件的那一类），但没有抓到写入者，不落成结论。

**续口（二）｜第 3 刀那批「零读者启动件」（2026-11-02）**（登记 `ARCHITECTURE.md` v2.28 / N41，回执 [docs/impact-surface.md](./impact-surface.md) §二十）：
作者一句话「**继续清**」，射程是上一口登记的第三账（七只零读者的初始化入口 + 被它们带出来的一个函数）。
这一口同样**不动提示词、不动料**，模型可见面三个数一字不变，但它添了四条 —— 前三条都是我的尺子先错过换来的：

· **"没人用它"要配一条正向对账**：反向 grep（谁引用了它）只能证零读者，证不了"它自己还能跑"。
这一口补的是反方向：AST 收自有代码 `import` 的第三方顶层名 → 现跑 `.venv` 能不能 import → pyproject 有没有直接声明。
一趟就抓到 `dynaconf` / `playwright` / `huggingface_hub` 三处"跑就 ImportError"（`wechatpay` 有 `try/except` 兜底 ⇒
**不算死** —— 这条边界要说清，否则下一口会把带兜底的代码也判成垃圾）。有了这条，那七只的死因才从"没人调"
升级成"调了也起不来"，写进封条的注释里。
· **豁免区也要验真**（契约 37 那一族**第十次**兑现，形态是**反向变异**）：死表不许被裸 SQL 建回来那条判据，
射程里刻意排除了 `alembic/versions/**`（改历史迁移等于伪造证据）。可"排除"有两种真相 —— 真豁免，或者扫描根写漏了。
所以变异里加一条 **`m-i7`：期望不红**（把同样的 DDL 写进 `alembic/versions` 却**不该**触发判据），实测红 0 才算
那条豁免成立。**只验"该红的红"，不验"该绿的绿"，等于把扫描根的错误当成干净**。同一条律也管住了另一次：
DDL 正则 `\b(CREATE|DROP|ALTER)\s+TABLE\b` 在我人造的反例上抓不到（改 `(?:…)` 才生效）—— 反例本身也要跑通。
· **读不到被保护对象的哨兵比没有哨兵更糟**：本口变异脚本第一版把三根拼成 `REAL.parent/".novelai/…"`
（= `/Users/bq_yuan/myDocument/.novelai`），三根全不存在 ⇒ 每根读成 `(0, 'e3b0c44298')`（空串的 sha256），
"内容一字没变"于是**恒真地通过**了一次。这与本仓 v1.4 那次是同一颗坑，而这次栽在**我刚写的第二个脚本**上 ——
上一个脚本踩过并不保证第二个不踩。修法不是补一句 `assert`，是**拒绝开工的硬闸**：书两根 ≥100 / ≥1000、
`index` ≥1、活库 ≥30 张、自有 `.py` ≥300，任一条不满足就 `sys.exit(2)` 不开跑（复现第 23 条）。
· **判据的射程要跟着被删对象的家走**：那批里有一只在 `backend/scripts/` 里 `CREATE TABLE task_lists`，
而上一口的 SQL 判据只扫 `app/` ⇒ 这条如果照搬就是**契约 43**（"判不了"不等于"判过"）。射程扩到 `scripts/**` 之后
立刻吃到两次假阳：`tests/**` 里的**输入样本**（`test_file_tools_glob.py` 拿 `/Users/harrison/**` 测"路径不存在时的行为"）
与 docstring 里的叙述 ⇒ 收成 `_own_code_files()`（排除 `tests/**` 与 `alembic/versions/**`、跳过 docstring），
并把反例样本改成运行时拼接 —— **判据扫到自己写的样本，下一口就会把它当噪音放宽掉**。

另记一件会影响下一口的：本口为核 `scripts/README.md` 那句「自动执行数据库迁移」顺杆实测，结果比"文档过期"硬 ——
`start-dev.sh:113` 在当时仍在每次启动跑 `alembic upgrade head`（⚠️ 那一步已于同日的 §二十二撤掉，
撤之前它是全仓唯一的 alembic 调用点），而在**副本**上实测 `rc=1`（崩在第一个迁移的
`ColumnComment`，根因是 `alembic_version` 空 ⇒ 从 `<base>` 全量重放；那条链还有**三个 base 只有一个 head**），
`else` 分支把它打印成「可能已是最新」⇒ **每次启动静默失败**。⇒ 判"迁移能不能跑"要在副本上判（复现第 24 条：
`USER_DATA_DIR` 指过去即可整条链跟着走，绝不碰活库），而凡是启动脚本里 `if … else 可忽略` 那种分支，
都要单独跑到 rc 为止 —— **不能只看它打印了什么**。

**续口（三）｜第 3 刀第三口「文档不许指向不存在的东西」（2026-11-02）**（登记 `ARCHITECTURE.md` v2.29 / N42，
回执 [docs/impact-surface.md](./impact-surface.md) §二十一）：作者定射程「**文档 + 死链判据**」、
定豁免形态「**死链必须同行带 ⚠️ 就地声明**」。这一口同样不动提示词、不动料，模型可见面三个数一字不变，
但它给本文添了五条，其中第一条又是我的尺子（这次是**我的判断**）先错过：

· **结论形如"某集合里没有 / 全都不存在"时，必须把两侧名单都打出来求交集**：上一口我判 `check-services.sh`
是"检查不存在容器的孤儿"，凭据只是"它属于 Docker 那一族，而那族里有两只已删"。本口现跑把它的
`check_container` 五个名字与 `docker-compose.local.yml` 的 `container_name` 全列出来求差集 ⇒
**`落空的：[]`，它是活的**。这与 v1.4「取错对象」、§十九「文本 grep 归因失真」是同一族错，
只是这次错在**推论先于对账**：从"族"到"员"的那一步不能靠名字联想，要靠两个集合。五处已落文档的说法就地订正。
· **文档的谎是行为面，不是措辞面**：`backend/README.md` 说启动脚本会「启动 Docker 基础服务 / 等待服务就绪 /
初始化应用模板」，而 `start-dev.sh:83-89` 自己打印「✨ 使用嵌入式服务 (无需Docker)」「✅ 数据库: SQLite (嵌入式)」——
**同一件事有两个说法，其中一个正在被执行**；那一整节 MinIO 教的七个 `AINOVEL_MINIO_*` 键在 `app/` 里零命中、
`minio` 正在 pyproject 第 10 行「v4.11 撤出的 14 条」名单里、`find_spec` 是 `None` ⇒ 照文档配 `.env` 的人
得到的是一条永远不会生效的配置项。⇒ 判据钉的不是"措辞优雅"，是**"文档点名的东西存在吗"**。
· **判据的扫描根要先量底数，再定阈值**：`git ls-files '*.md'` 自有 **30** 个，不带排除清单地 rglob 扫到 **4791** 个
（差额几乎全是 `.gitignore` 忽略的外来项目目录）。数量正例的区间取 **25～45**：下界兜"扫描根指错 ⇒ 空转"，
上界兜"外来目录混进来 ⇒ 拿别人的产物当我们的文档判"。⚠️ 这里我差点误判一次尺子失效：
`m-j2` 第一版写成"摘掉 `dist-electron` 一项"，实测**不红** —— 现数三个口径才知道 `dist-electron` 与 `_internal`
在 `.app/…/Resources/backend/_internal/**` 那条路径上**互为兜底**（只摘任一项集合仍是 30），
**这条变异本身不成立**，换成"整张清单失效"才测到该测的东西。⇒ **造变异之前先量"这个改动到底会不会改变读数"**。
· **豁免的两头都要喂**：这条判据有一个"同行带 ⚠️ 就放行"的分支，今天仓里只有 4 条走它（launch-checklist 的
历史产地链接）—— 全部来自同一份文件、同一种句式。所以判据里专门加一条用 `tmp_path` 造五行样本的测试：
活链 / 外链 / 锚点 **不该抓**，不带注的死链 **该抓**，带 ⚠️ 的死链 **该抓到但不算违规**。
契约 37 那一族**第十一次**兑现，形态仍是反向的：**只验"该红的红"、不验"该绿的绿"，
豁免分支就等于"扫描根写漏了所以看着干净"**。变异里对应的是 `m-j6`（期望不红，实测红 0）。
· **变异脚本的保护对象必须是"变异碰不到的那一份"，并且开工先复位**：本口变异改的就是影子树里的 md，
而我第一版把**影子 md 清单**列为被保护对象 ⇒ 一落地就撞上自己的拒绝开工硬闸 `exit(3)`，
而那次提前退出**绕过了还原**，把插进影子的死链留给下一轮 → 第二次跑读成"基线 1 failed"，
白怀疑了一轮判据。修法两条：保护对象改成书三根 + 活库 + **真仓库**那份 md；`restore()` 提到基线检查之前
（脚本不能依赖上一轮是否干净退出 —— 与契约 42「上一轮的答复不跨轮有效」同形）。

另记一条判据归属的决定（免得下一口随手合并）：死链这一族**没并进** `test_module_imports.py`。
那族判据本体在 Python 的 import 系统上（怕"整包炸掉冒充 import 不上"），这族在 md 的链接语法上
（怕"扫描根没覆盖 / 正则抓不到链接"）。两类的空转形状不同，合在一起会让其中一类的正例替另一类说谎。

**续口（四）｜第 3 刀第四口「撤掉那步每次都失败的迁移」（2026-11-02）**（登记 `ARCHITECTURE.md` v2.30 / N43，
回执 [docs/impact-surface.md](./impact-surface.md) §二十二）：作者一句话「那步静默失败的 alembic 是干嘛的，
没用就撤了」。这一口是本会话里**第一次以"撤一条通路"为对象**的施工，添四条：

· **撤一个通路，该问的是"谁会因此失去东西"，不是"它有没有用"**：现跑四个方向才敢动手 ——
全仓 `alembic` 引用（唯一调用点就是 `start-dev.sh:113`）、`docker/` 里 `alembic`/`migrate`/`upgrade head`
零命中、`Dockerfile:52` 的 `CMD` 只跑 uvicorn、`build_backend.spec:46` 只是 `collect_data_files('alembic')`
（**"把包带上"不等于"跑它"** —— 这一条如果不查，撤依赖就会在下次打包时炸）。查完才知道它不是"偶尔失败的通路"，
而是**每次都被当成成功执行的假通路**：留着它的代价不是运行时间，是**下一个人以为改表结构该写迁移**。
· **验一条通路在不在，要跑那条通路本身**：我给"真通路还在"写的判据第一版是"自己开个临时库调
`Base.metadata.create_all`"，那验的是 **SQLAlchemy 能不能建表**，不是 **`app.main.setup_db()` 会不会建表**。
改成真调 `setup_db()` 再 `inspect(engine)` 对表集合之后，变异 `m-k2`（把那句包进 `if False:`）立刻显出
**文本判据不红、真跑那条红**。⚠️ 这一口撤掉的恰好是"看着在跑其实每次失败"的东西 ——
**拿一个不自证的替代品替它作证，就是把 N42 刚认过的错重犯一遍**（那次是我信了"族"的名字，这次是信了自己的替身）。
· **判据不许信"没抛异常"**：`setup_db()` 整个函数包在 `try / except Exception` 里，失败只 log 不抛。
所以"调它没炸"什么也不证明 ⇒ 必须看盘。这条与本仓既有律同源（契约 43「判不了不等于判过」的镜像：
**没报错不等于成功**），也解释了为什么 `start-dev.sh` 那步能静默失败那么久。
· **撤完，交代它的那句话也得跟着改口**：`pyproject.toml` 里那句「读者形状③：`alembic upgrade` 是迁移的命令行走法」
在撤之后立刻变成新的谎（而且它比 README 更隐蔽，因为它住在依赖声明旁边）。同一批共 6 处"仍在每次启动跑"
的现在时说法一起标注。**上一口刚为"文档指向不存在的东西"立了判据，本口要是留着这句就说明我只学会了抓别人**。
⚠️ 两条变异设计的错也记在这：`m-k1` 拿 `echo ""` 当锚，脚本里那句话出现 **18 次**（被自己的唯一性断言拒绝开工 ——
这条断言救了我两次了）；`m-k4` 第一版只抹**一个**迁移文件里的 `from alembic import op`，另外 7 个仍在读 ⇒
判据不红是**对的**，那是**变异不足**；把它记成"封条无效"就会去改一条本来正确的判据。

**2b 首口｜主线「作者点得动那一格」——四面板的待批标记与采纳按钮（2026-11-02）**（登记 `ARCHITECTURE.md` v2.31 / N44 + 新账 N45，
回执 [docs/impact-surface.md](./impact-surface.md) §二十三）：作者三条定形（射程**四面板** / 交互**列表徽标 + 行内采纳 + 详情头部** /
影子 api **立判据不删码**）。这一口是本会话里**第一次以"两个仓之间那条边"为对象**的施工，添五条：

· **读侧也要"跑那条通路本身"，而且清单要从对面那一侧现拉**：上一口那条律用在写侧（`setup_db()`），
这一口它在读侧抓到东西 —— 逐格 `建 → 打标 → clear_cache → GET 面板实际调的那条读路` 之后才发现
设定格**只有** `/api/settings/list` 不交 `adoption`，而它既不是 `模型.dict()` 也不是同名的
`/api/worldbuilding`（那只**零读者**）。路由清单从 `create_app().routes` **运行时枚举**（不 grep 装饰器
—— `include_router` 的 prefix 是运行时才拼上的），调用点清单从 `src/api/*.ts` 现抓正则；
两侧名单**打出来求交集**（本会话第三次靠这条推翻自己的默认假设：`router.py:59` 那句
"前端 world-bible.api.ts 调用这些路由"我原本当事实用，实测五组 api 只有两组有读者）。
· **判据分居两仓 ⇒ 变异必须两侧分开数**：p 组九组里 `m-p1`/`m-p2`/`m-p6`（面板少画一枚徽标、组件里自己判
`pending`、详情少一句状态）**只有前端红**，`m-p7`（后端撤掉一处投影）**只有后端红** ——
"只有一侧有尺子"的方向正是这条边最容易漏的方向。如果只报"19 组全杀"而不报哪侧红，
这条边上的空档位就看不见。
· **尺子自己要有正例（契约 37 第十三次兑现，量的正是我刚写的那把）**：`m-p4` 把 `BibleGrid`
联合里的 `foreshadowing` 拼成 `foreshadows` ⇒ 后端红 2 条而**前端不红** —— 我新写那条只断了
`Object.keys(GRID_LABEL)`（表里的键名没动），没把**类型联合**与那张表对齐。补一条"两张表必须是同一张清单"
重跑，前端当场红。⚠️ 这不是"变异没杀掉"那种判据太松，是**判据少一档**：TS 的类型联合在 node --test 里没有运行时形状，只能读源码钉。
· **否定式读数必须有正例，路径写错的哨兵比没有哨兵更坏（第三次栽在同一个表达式上）**：
两个变异脚本第一版都把被保护对象写成 `REAL.parent / ".novelai/…"`（少一层 home）⇒ 三根全不存在，
`if exists else "〈没有这本书〉"` 让基线与末次**取到同一个字符串**，于是「被保护对象漂移：无」
**恒真地通过了一整轮 n 组**。是同族第三犯（v1.4 `sqlite_db.db` 取错对象、v1.13 空文件 `(0, 'e3b0c44298')`）。
修法是两层：取基线前**逐一 assert 存在**，然后**把整轮重跑一遍** —— 回执里报的读数只取重跑那一轮，
"我已经加了 assert"不是修法，"重跑并只报重跑的数"才是。
· **"立判据不删码"落成一个可复用形状：豁免名单必须双向对账**：三条已知死通路（`world-bible.api.ts`
那组零读者影子指的三个没挂的路径）写进一份名单，判据断 `dead == KNOWN_DEAD` ——
**多一条红**（有人新接线了一条不存在的通路）、**少一条也红**（通路被修掉或删掉了，这份账就该挪）。
`m-n5`/`m-n6` 一正一反各验一头，`m-n9` 再验"注释里提到那条路径不算调用点"（认动作不认文本提及）。
⚠️ 顺带查出 N45（`settings.py` 那 9 条端点零鉴权零权益挂点，而 dev 服务绑 `0.0.0.0`）：它与本口那条边
住在同一只文件里，但**借这一口顺手补鉴权就是拿一条射程塞另一条**（要决定挂哪个权益功能名），登记等新账。

**2b 第二口｜把这台桌面后端收回本机（2026-11-02）**（登记 `ARCHITECTURE.md` v2.32 / N45 改判**部分修**，
回执 [docs/impact-surface.md](./impact-surface.md) §二十四）：起因是作者一句追问
「**你的意思是不同用户的操作现在没有隔离？**」—— 我上一口那句"同网段任何人可读写你的设定"被这一问
逼着重新现跑，量出来的形状**更大也更准**，添三条：

· **一句安全判断在被追问之前不是凭据**：原话只对了一半 —— 真正的情形是**本仓从来没有"多用户隔离"
这个功能**：登记在（`UserLocalProject`）但它是记录不是闸门（`/project/open` 用
`get_optional_current_user`，绑定失败"不影响打开"）；八只圣经/设定端点里 `user_id`/`binding` 零命中，
所以五格只是"要 token"而 `project_path` 由调用方自由填；而本该做归属的 `resource_ownership`
在第 3 刀删除前 `git grep` 全 backend **只有它自己 + 一行 re-export** ⇒ **不是这次撤出来的，是它一直断着**。
⇒ 与 §十九 那条「删读者删不到被读的对象」正好是**反面形状**：一个写了却没接线的隔离件。
还要顺手分清一件事，否则这条账会被读成"平台在漏"：网关角色只挂 `GATEWAY_ROUTERS`，圣经这几格
**只在桌面角色挂载** ⇒ 现实风险是"本机进程 / 同网段的人动当前那部书"，不是"平台上甲看得到乙的书"。
· **收一条通路与撤一条通路问同一个问题：谁因此在失去东西**（§二十二 那条律的第二次使用，
这次对象是绑址）：现跑把消费者列全 —— `backend-manager.js:52,87` 两条分支、`app/main.py:360` 入口缺省、
四处文档示例、前端两份 base_url 与三份 `env.example` 全是 `127.0.0.1`/`localhost`，
全仓 `192.168.`/`10.0.` 零命中 ⇒ 只有开发脚本两处（其一的目录现跑根本不存在）与上一口我照脚本抄进
README 的那一行听网段。**所以这口不是新增约束，是把开发脚本拉回桌面通路早就在用的做法。**
⚠️ 代码面证不了的那一半要如实留着：证伪不了"从另一台设备连本机"这种用法，这句不许写成"零影响"。
· **豁免必须自己有一条判据，而且要反向验**：这一口的豁免按**文件**分（`docker/Dockerfile` 那一处
**必须仍是 `0.0.0.0`** —— 容器独立 netns，绑本机宿主映射不到），与上一口那条按**注释行**分的豁免
是两种形状。判据写成"容器那一处必须等于 0.0.0.0"，变异 `m-q5` 把容器"统一"成 `127.0.0.1` 就当场红。
⚠️ `m-q7`（期望不红那一组）又逼出一个洞：**判据 ③ 第一版 `re.search` 扫整份 README**，会把注释里那句
"容器那条才是 `--host 0.0.0.0`"当成示例读出去 ⇒ 改成逐行扫 + 跳 `#` 行，改完**重跑全部 8 组**。
⇒ 「扫整份文件」这种粗法几乎总会把**解释**当成**动作**；而解释一旦被算成违规，下一个改代码的人就把它删掉。

**大纲那一格第一口｜只加读侧：把同一份文件的三种说法并回一个产地（2026-11-03）**（登记
`ARCHITECTURE.md` v2.34 / N47，回执 [docs/impact-surface.md](./impact-surface.md) §二十六；台账新增第 28 格）：
作者一句「**我现在没有编辑大纲和查看大纲的入口**」＋他自己的定义＋「你来决定如何维护，**先不改代码**」。
先勘察、四轮定形本体、然后按承诺只落第 1 刀（读侧）。添五条：

· **一条事实有几个解析处，就会有几种说法**——"一个事实一个产地"这条律这一口落在**解析**上而不是
   落在路径或命名上：同一份 `outline.json` 被 `storage._read_partition`（判态）、
   `builtin.outline_context_section`（自己 `json.loads` 走三层）、`GET /api/outline`（端模型那份）
   各解析一遍，于是同一次施工同时读出"12 处读不懂"、"0 字符"、"有 6 条"、"`volumes: []`"。
   ⇒ 修法不是把三处对齐，是**只留一个产地**（`outline_view.py`），三处都改问它；
   锚从 `builtin.py` 搬到 `outline_view.py` 时**既有那条判据的名单跟着搬家**（撤一个加一个、
   集合大小没变），而我在本口新写的那条弱版本（子串搜文件名）**删掉**了 ——
   一条规则两个家，改一次要红两处，早晚会只改一处。
· **故意降级要写清"它住在哪一层"，而"不许漏出去"要另立一条判据跟它配对**。`manager._load` 读不懂时
   交回空模型这件事**必须留着**（写侧那道 409 靠的是 `_loaded_from` 里没登记来源），
   但它顺着读端点漏到作者眼前就是本口那个病。⇒ **改行为即改合同**这次落在别人写的判据上：
   `test_the_panel_sees_empty_without_crashing`（原断 `served.data["volumes"] == []`，
   等于把"我们没读进来"钉成界面的合同）改名成 `test_the_degradation_stops_inside_the_manager`，
   与本口新增的端点判据**成对**——两条同时成立才是新口径，缺一条就回到老病。
   ⚠️ 只改一条的后果是两侧互相"证实"对方：一侧钉降级、一侧钉不许演空，同一次改动必然踩红其中一侧。
· **读侧不许把内容"翻译好"交出去**：投影只交盘上真有什么，**不做 schema 校验**（否则又整份演空）、
   **不重新解释**（不许替作者把 `he_wants`/`end_bet` 译成五格——原件被覆盖后没人知道少了什么）、
   认不出的键一律**逐格指名**。这条要有一条反向判据撑着：交出的每段文本必须**只由盘上原话拼成**
   （`_disk_phrases`，且判据**自己**实现一套"能念成什么话"，不 import 产地的 `_as_text`——
   尺子读被量对象的手，量出来的是手的长度）。
· **盘上不存在的外观，判据就不许造**：卷与章在那份文件里长得一样，我按"≥3 格散文"、
   再按"≥2 个并列槽"判过两次，**两次都把 12 个章行读成匿名空卡**；最后**把第二种容器判断整条删掉**，
   分组改问"这一行来自顶层哪个键"（`from_key` / `origin`）。⇒ 判不出来的时候，正确动作是
   **取消这个判断**，不是再加一条启发式；那个区别是语义的，只有作者（和下一刀的本体）能给。
· ⚠️ **三处抓到的是我自己的尺子（契约 37 第十五次），且三种形状各不相同**：
   ① **否定式断言的夹具真的非空吗**：`M08`（`has_anything` 多带一个 `or self.meta`）**当场存活** ——
      那条判据拿 `EMPTY_OUTLINE`（只有外壳键）跑，而外壳根本不进 `meta` ⇒ 断"自述不算内容"
      是断在一份 `meta` **为空**的样本上。补一份"自述填满、大纲为零"的样本才红。
   ② **封条量的是动作还是拼写**：面板那条封条第一版钉字面 `outline?.arcs`；变异把状态改名成 `view`
      再读 `.arcs` 照样绿 ⇒ 封的是拼写。改成"面板里出现 `.arcs`/`.volumes` 任一读取即红"。
      连着一条反向的：**同一条封条第一版红在面板头部那句"它以前读 `outline.arcs`"的注释上** ——
      那是事故证词不是违规，**绝不为绿灯删证词**，改成剥注释再量（`_code_only`）。
   ③ **尺子比尺子之前，参照物得先是真的**：把"整行要么全念要么不念"从**行前缀**换成**块前缀**，
      不是变异告出来的（顺序不许写成后者）——是 `/tmp/n_probe_prefix.py` 把同一个变异同时喂给
      两把尺子量的：行前缀四档预算**全放过**半行。⚠️ 而这个探针**第一版自己就是错的**：
      它拿默认预算 1200 那份当"整版"，参照物本身被切过 ⇒ 读数变成"两条尺子都抓得到"，
      差点让我留下那把弱尺子。**参照物是派生值时，它也得过一遍"它是不是真的"这一问。**

另记两条**读数级**的实话：① 我一开始把本口所有说法都标成 `2026-11-02`，现跑 `date` 与文件 mtime
都是 `2026-11-03` ⇒ 全部改口（**作者报现象那一句改成不带日期**——那一件我**没有**盘上凭据说是哪天报的，
不许为了整齐编一个日期）；② `decisions.py` 里那句"`outline.json` 才是权威的那一份"撤掉：
现跑读了两份文件自己的说法（JSON 的 `readme` 写"两份冲突时以人读版为准"、`story_outline.md:3` 写
"以这份为准，然后我会回去改 JSON"）⇒ **两份互指对方为权威**，那是一个未裁的决定，不是事实；
落点记账只回答"这次写入落在哪一格的账上"，没资格顺便裁定谁说了算。
⚠️ **同日续口（v2.36）把 ② 推翻了**：作者直接裁了 ——「**当然是json权威啊，md只是伴生产物。
md不是代码逻辑需要而是给人看的**」⇒ 那半句恢复。而这一推翻把一件事照出来：
**"两份互指对方为权威"从来不是一件"未裁"的事，它是一句模型自铸的话被两份文件各说了一遍**
（§十三 考古逐条对过 `write_file` 事件：两份 md 全部 agent 写就，作者原话里从未提过它们）。
⇒ **下次读到两份东西互相指认权威，先问"这话是谁说的"，再问"这事裁没裁"** ——
我一口气跳到了第二问，把没人说过的一句话当成了作者的悬而未决，还据此撤掉了一句本来正确的注释。

**大纲那一格第二口｜换本体 + 撤禁令：把一条三层树换成两条平列（2026-11-03）**（登记
`ARCHITECTURE.md` v2.35 / N48，回执 [docs/impact-surface.md](./impact-surface.md) §二十七；
§一 第 28 格口径重写、新增第 29 格）：作者一句话把上一口留的四个开放项全部定死
「**卷表先做两格，软上限不要，旧大纲清理丢弃，不做兼容直接使用新版本，。先不开大纲的禁令去掉**」
+ 两次当场选定（旧数据「**我先取副本再清空**」／射程「**本体 + agent 能写**」⇒ 面板仍只读）。添六条：

· **换数据结构之前先量"锚拿什么当坐标"，它决定这一刀是一个数量级还是四个**：现跑数出 `app/` 里
   outline 有 **261 处 / 36 只文件**，再逐只看每只锚**用什么当键**——十只（`ASSET_MODULES`、
   `_PARTITION_MODELS`、`CONTENT_FIELDS`、`savers`、`_CONTAINERS`、`bucket_of`、`.history` 的 stem、
   改动卡行键…）用的全是**模块名 `"outline"`**，没有一只看字段名 ⇒ 定案"沿用这一格、只换里面的形状"。
   若顺手另起一格（`events.json` + `volumes.json`），那三个**计数型封条**（能走到 `save_module` 的
   try 容器数、消费者点名集合、三表对账）全部要重算。**"搬家量"不是偷懒的理由，但它是射程的理由。**
· **撤一条通路之前先问"谁因此在失去东西"，而答案是"没有读者"时，通路和被它骗到的下一步要一起撤**：
   六条 `arcs`/`plot-points` 子路由撤之前现跑量过 —— 前端 `outlineApi` 里除 `getOutline`
   之外六只方法**全部零读者**（`OutlinePanel` 是唯一读者），于是那六只一并摘掉而不是留着指向不存在的
   路径（留在死通路名单里等于给它一张免死牌）。⚠️ 顺带查出旧形状一条**从没被任何判据抓住的半死不对称**：
   `POST /arcs` 要求 `volume_id` 指向一卷已存在的卷，而 **REST 从来没有建卷端点** ⇒ 一本
   `volumes: []` 的书只能经"整份 PUT"起笔。**这一句是撤的过程里现跑读出来的，不是事后编的解释。**
· **撤兼容层 ≠ 回到它治的那个病**：上一口那四张"任意形状都尽力读出"的认法表随本体一起撤，
   因为它们服务的**那份没人认领的形状已经不存在了**；但"读不懂 ≠ 没有"那一半原样留着，
   而且换了个更硬的做法 —— 从"能读多少读多少"换成"**逐条指名是哪一条缺哪一格**"
   （`missing_cells` 由 pydantic 的 `loc` 链翻译出来）。⚠️ 反面那种走法要写清：如果换成
   "对不上就报 `exists=True, parsable=True, 内容为空`"，那就是把本口自己刚登记的病再犯一遍。
· **两面分开是"同一份盘、两个读者、两种射程"这一族在本仓的第一个落点**：`to_api()` 作者面**全交**
   （含待打标，他正是照着这一份去批），`render_for_prompt()` agent 面**只念已采纳**并申报藏了几条。
   ⚠️ 这一族最静的一种犯法是**在这一层再判一遍**：`OutlineRow.adoption` 必须存**枚举成员或 None**，
   不能存 `"pending"` 字符串 —— `is_adopted` 用的是身份比较（`is not AdoptionState.PENDING`），
   而 `"pending" is not AdoptionState.PENDING` 为真 ⇒ 一条待打标的会被当成已采纳念给模型，
   而这个洞在任何"顺手 `==` 比一下"的写法里**完全看不见**。我是写第一版时踩了它、自审出来的，
   然后补了一条**双向**判据（`visible_to_agent == is_adopted(row)` 逐行核 + 枚举类型断言 +
   反向自核拿一枚真 pending 的行验这把尺子抓得到）。
· ⚠️ **三条变异一开始是活着的，抓的全是我的尺子（契约 37 第十六、十七、十八次）**：
   ① **夹具把要否证的那一档写全了没有**：`N04`（`in_volumes` 改成必填）不红 ——
      `test_membership_is_a_label_with_no_cap_and_no_check` 只跑 `MODEL_SHAPED`，而那份夹具
      三条事件**每条都写了 `in_volumes`**（"没定卷"写的是空列表）⇒ 我只量了"**写了空的**"，
      没量"**整格不写的**"，而作者手填与 `edit_world_bible` 之外的一切写法产出的正是后者。
   ② **计数型判据不许只跑一个取样点**：`N15`（预算切在块中间）只杀掉一半 ——
      那条申报核对判据**只跑 `budget=700`**，而那一档恰好切在一条单行事件前面（半块那种形状
      落在别的预算上）⇒ **单一取样点的计数判据等于赌那一刀正好落在这里**。改成与上一条同一组四档。
   ③ **尺子不许拿产地的现生成当独立证据 ⇒ 立契约 44**：`N23`（工具说明里撤掉大纲那整段口径）**完全不红**。
      我第一版把 `module` 那只参数的说明一起拼进被判据读的文本，而它是
      `"作者资产分区：" + " / ".join(WRITABLE_MODULES)` —— **从产地现生成、永远不会漏**。
      拿它去证明"说明里提到了这一格"，等于**自己给自己作证**：那条判据恒真，
      而它声称防住的正是"模型不知道大纲能写，于是绕去 `json_edit` 自己编键"（N34 那本坏文件的成因）。
      ⇒ 改成只量**手写那一侧**（`description` 本体），并把大纲那**五个字段名**一起纳入对账；
      而"枚举会不会漏"这件事由那句现生成自己保证，**不需要也不该再有一条判据**。
      这条与契约 21（尺子不许读被量对象的手）同族，但方向不同：21 是"别用对方的手"，
      44 是"别用**自己的现生成**当证据" —— 后者更难自查，因为它看起来 exactly 像在对账。
· ⚠️ **两处不是判据抓的、是我自己回读文件抓到的，而它们的形状更该记**：
   ① 删那六条端点时我**两次**制造垃圾 —— 一次留下 `delete_arc_REMOVED_PLACEHOLDER` 那种占位函数
      （`raise NotImplementedError` 挂在真路由上），一次删掉函数体却留下悬空的
      `logger.error(...)` + `raise` 两行。两次都是靠**把文件读回来**才发现的，
      最后改用整只重写才清干净。本仓纪律明写"不许留半个实现/半个变异"，
      **这一条我这一口犯了两遍，而且都是在"删除"这种看起来最安全的动作上**。
   ② **注释里的判据名有四处指向不存在的判据**（其中两处是我上一口自己写进去的）：
      `readiness.py` 引 `test_an_outline_shell_is_not_content`（我从没写过这条）、
      `models.py` 引 `test_the_adoption_field_is_where_the_guard_thinks_it_is`、
      `fill.py` 引 `test_the_identity_field_has_one_home`（真名是 `test_the_identity_judgement_has_exactly_one_home`），
      以及 `bible_edit_tool.py` 把"大纲那一格不在这个枚举里"**挂错对象**挂在 `_ACTIONS` 上
      （射程住在 `WRITABLE_MODULES`，而那句在作者撤禁令之后更是反的）。
      ⇒ 核对形状写进 [docs/impact-surface.md](./impact-surface.md) 复现第 36 条 ⑥：
      从被引用文件抽出 `test_*` 名字，与 `tests/**` 里 `^def test_` 的集合**求差**。
      **判据会改名，注释不会自己跟上** —— 而一句指向不存在的判据的注释比没注释更坏：
      它会让人以为那一格有闸。

**清作者盘那一步单独记**（这是本会话里第一次**替作者改他书上的字**，与前一口那次补跑对账不同级）：
先取副本 → **落盘之前**把副本的 sha256 与**当时盘上那一份**比一次（不是与"我记忆里那一份"比）→
写 → 用**产品那六条读路**逐条念回来。两个坎：
① **射程问错了要停下来问**：原计划清两份（JSON + md），落盘前我读了 `story_outline.md` 的正文
   （「三条不能破的线」「每卷只推翻读者一个认知」）才发现那是**作者口径的手稿**、
   不是那份自创 JSON 的附属品 ⇒ 停下来问，作者改定"只清 `outline.json`"。
   少问那一句，就是替他删掉 4505 个字符他要留的东西。⚠️ 我上一口把那句"两份互指对方为权威"
   记成了一条未裁的决定，却在本口**差点按自己那份计划把其中一份抹掉** —— 记过理由不等于会用理由。
② **自证也要跑对被量的对象**：第一遍我把 `.novelai` 当项目根传给读路，
   `StorageConfig.get_world_bible_dir` 于是拼出 `.novelai/.novelai/world_bible` ⇒
   六条读路里四条报"没这份文件"，而 `read_error` 因为"文件不存在是最合法的状态"回 `None` ——
   **一个假绿配四句假话**，比全线报错更难看出来。改成项目根之后读数才对（契约 37 同族）。
   ⚠️ 顺带一句更值得记的：清完盘**当场**就出现了上一口那个病的轻量版 ——
   `render_for_prompt` 对"读得懂、两条列表都空"的大纲仍然交出一个光秃秃的 `## 创作大纲`，
   而常驻段先说"内容见那一节"、翻过去什么都没有（N47 那句现场话的缩小版，
   而它此刻**真的**在作者盘上）。改成**整段不出**：那条"还没有一条内容"的话家在
   `foundation_section` 的 `empty` 那一支（那里有四格并排、有计数），不在这段里说第二遍。
   ⇒ **拿自己刚写的东西去读一遍作者的真实现场，才知道哪句话是多余的**：这次不是判据红、
   不是变异活，是我为了报读数而跑了一遍他的书。

**大纲那一格第三口｜作者裁「json 权威」+ 开画布那一刀的射程（2026-11-03）**（登记
`ARCHITECTURE.md` v2.36 / N49，回执 [docs/impact-surface.md](./impact-surface.md) §二十七 ⑧；
台账新增第 30 格，计数 31→32）：作者两条决定逐字 ——「**当然是json权威啊，md只是伴生产物。
md不是代码逻辑需要而是给人看的**」+「**展示层面我想要让其以灵活的画布或者类似可编辑的思维导图
形式展示，是用可视化形式展示我们的大纲结构。而不是用大纲适配可视化**」。本口只落第一条 + 勘察第二条。
添五条：

· **一句裁定落进代码要按"它管哪一问"切块，切错一块就会顺手放宽一条不该放宽的自律**：
这一句只裁了"**读回来以谁为准**"，没裁"**这份文件是什么**"。所以 `decisions.py` 里那句权威恢复、
常驻段明说"md 不是另一份大纲"，而 `read_manuscripts` 那三条自律（只 `stat`、不读内容、不判归属）
**一条不减** —— 恰好 `test_enumerating_manuscripts_never_reads_their_contents` 就是作者那句
「md 不是代码逻辑需要」的代码化，裁定**加强**它而不是松动它。同理 `bucket_of` 那半句
"不冒领"与新裁定**正交**：就算 md 权威，那份手稿也不许领 `outline` 桶。
⚠️ 最容易犯的读法是把"谁权威"当成"这份可以读了"——那是同一句话的两种相反落地。
· **裁定必须拿作者此刻的真实现场当夹具，而不是拿"两边都有"的和稀泥形状**：新判据那条的夹具是
`outline.json` 空形状 + 一份**有字**的 `story_outline.md` ⇒ 这正是"那句裁定非说不可"的场景
（盘上只剩伴生物时，模型极容易把伴生物读成本体）。反向断言更重要：句面里不许出现
「作者已写的设定」「作者的设定资产」「地基第五格」「这就是作者的大纲」「作者亲手写的手稿」。
· **撤一道禁令之后必须立刻读一次盘**（本口最该记住的一条）：上一口我只在文档里写"agent 能写了"
就去记账，没读盘。本口为了报常驻段代价跑了一遍他的书，才发现 agent **早已真写了** 3 条 events
+ 1 卷（全 `source=agent`、全 `pending`），而三条的 `hook`/`cause`/`in_volumes` **全空**。
两件事同时成立才拼得出实话：五格口径**被照做了**（果/递分格、零编造键），而第 29 格
（没有打标按钮）**从理论缺口变成当场卡住** —— 那三条空格正是没人能批、也没人能补的下游后果。
⇒ **禁令撤开之后长出来的东西是最强的判据材料**，不读盘就等于把一条决定写成一句宣言。
· **读到两份东西互相指认权威，先问"这话是谁说的"，再问"这事裁没裁"**：上一口我跳过了第一问，
把一句**模型自铸、从没人批准过**的话（§十三 考古：两份 md 全部 agent 写就）当成"作者的悬而未决"，
还据此撤掉了一句本来正确的注释。本口现跑回读又追出后果：那两句如今**只剩一句**
（JSON 的 `readme` 跟着旧形状一起清了），而剩的那句正与裁定相反、且住在常驻段逐字教模型
去 `read_file` 的那只文件**第一屏**上 ⇒ 记 N49，**不动那份 md**（作者才改定"这份留着"），摊给他定。
· **常驻段的每一句都要付每轮的代价，加之前先量**：`/tmp/p_probe_delta.py` 用 §十三 第 14 条那个形状
（同一份书、同一次渲染，把新那一行滤掉做对照）量出本口这一句 **+173 字符 / +370 字节 · 每轮都付**
（整段 844 → 1017 字符）。这不是估算也不是"大概半句话"——这一族账的本仓产地是实测差值。

**大纲那一格第四口｜画布：把作者那份四模块方案落在两条平列上（2026-11-03）**（登记
`ARCHITECTURE.md` v2.37 / N50，回执 [docs/impact-surface.md](./impact-surface.md) §二十八；
台账第 29、30 两格 🟥→🟦，现数 `32 = 🟦 26 + 🟥 4 + ⬛ 2`。⚠️ **编号口径**：本文把上面那口
「作者裁 json 权威」算成独立一口，故这一刀在这里是**第四口**；台账那边按"新开一节施工回执"数，
同一刀叫**第三口**（§二十八）。两处的**事实**一致，别互相引用编号。）作者这一次给的**不是需求
而是一份成形技术方案**，并先问「**你认为该方案能支持我们当前的大纲方案吗**」——评估的答法本身就
是一格方法论，添五条：

· **一份外部方案进来，先分"与我们同构的"与"默认另一种形状的"，两类要分开落地**：他那条铁律
（视图层只画 Store、操作先派发 Store）与本仓"一条事实一个家"**同构** ⇒ 一句没改；而**四条默认
"思维导图"形状**（`Tab` 新建子章节、dagre 的输入正是"节点 + 父子边"、"频繁改标题"、拖拽改父亲）
与我们这条**平队列 + 标签式归属**相反 ⇒ 照搬就是把他刚拆掉的三层树装回去。
⚠️ 最容易犯的读法是把"方案可行"读成"方案全收"：**支持一份方案的最强形式是按本体改写它**，
而不是原样实现它 —— 他那句「不是用大纲适配可视化」反过来读正好拦住这条路。
· **跨仓封条"按整只文件取文本"会造出一条永不会红的判据**（顶包）：`test_outline_canvas.py` 里
「坐标/折叠/整理排版那三条命令各自 `content: false` 且不发补丁」那条，第一版扫整只
`canvasCommands.ts` ⇒ 文件里**任何一处**有 `content: false` 就恒真，把三条视图命令全改成
`content: true` 也不会红（本口变异 `c14` 打的正是这一处）。改法是 `_function_chunk`
**按函数取段**再断言，且**那只函数不见了要 `raise` 而不是通过** —— "判据的对象不见了"
与"对象通过了"是两件事。⚠️ 同族另一头是**扫太窄**：那条动作名判据第一版用 `collection:` 正则
现跑只命中 1 次（另一半形状根本没进射程）⇒ 换成字面量集合求子集。⇒ **射程要按"这条判据实际
钉的那个命题"取段**：太宽会被同文件的字面量喂饱，太窄会只量到一个分支（与 §二十六
"封的是拼写不是动作"、§二十七 `N04`"写了空列表 ≠ 整格不写"同一族，三种形状各不同）。
· **变异存活要分三类，混成"变异失败"会同时掩盖三件事**（本口第一跑 37/40，三条各属一类）：
① **尺子有洞**（`t19`：只断"撤销后 `scale` 不变"，在"视角也压栈 + 其后还有一条折叠命令"的栈顶
顺序下**恒真** ⇒ 补 `canUndo()===false` 才是骨头）；② **我的期望开多了**（`c9`：点的第二条判据
钉的是"标签认 id 不认卷名"，与"id 能不能写"不是同一件事 ⇒ 红名单要按判据**实际钉的那个命题**列，
不能按名字听起来相关）；③ **变异本身没落地**（`t18`：锚点抄成另一只语言的原文、命中 0 次
⇒ 锚点必须正好命中 1 次，**不做出"半个变异"**）。⚠️ 先问"这组变异成不成立"再问"判据有没有洞"，
顺序反了就会去补一条本来没坏的尺子。
⚠️ **还有第四种，方向相反**：本口 **40/40 全杀之后**回读落点表，才发现「快照不抄视图态」那一句
只写在注释与文档里、**一条判据都没有** ⇒ 补判据 + 补变异 `t21`，终盘 **41/41**。
⇒ **变异名单是一份"哪些立场有尺子"的对账单**：全杀只说明"写进名单的那些"都红了，它不说明名单齐了。
补的那条还有一个坑：夹具顺序必须**先改字（抄快照）→ 再拖节点 → 才 ⌘Z**；反过来摆时快照里已经
带着新坐标，`view` 抄不抄**看不出区别** ⇒ **顺序不对的判据与没有判据等价，却长得像有**。
· **没被测过的路径不是不存在的路径**：`test_frontend_bible_routes.py` 那条逐格判据在四格时代
**从来没有一格走到过 `detail=None`**，加第五格第一次踩到就在全量里崩（`NoneType.split`）。
⇒ 加一格/去一格不只是"多一条用例"，它会**开出存量判据里从没被走过的分支**；这类崩口补一句
`continue` 时要写进注释，否则下一个读码人会以为那个 `None` 分支本来就在。
· **文本级封条的命令写法要写死到 grep 表达式那一层**（复现第 38 条 ①）：本口那三条"只有一处"
（容器 `transform`、`localStorage` 落点、画布那份格名名单）如果写成裸 `grep transform` /
`grep localStorage`，现跑分别命中 **8** 处与 **12** 处 —— 全是注释与测试名里的**提及**，
于是"只该命中一处"这条读数会把一份干净的实现告成脏的。⇒ **认动作不认文本提及**这条立场
落到文档层面同样成立：复现步骤里给的必须是**跑起来能对上读数的那条命令**，不是"大概搜一下"。

**第四口·续｜画布换成弹窗：一次改版面顺带逼出一条"恒真的判据"（2026-11-03）**（登记
`ARCHITECTURE.md` v2.38 / N51，回执 [docs/impact-surface.md](./impact-surface.md) §二十九；
台账第 30 格落点句里"主区视图"那一半作废。作者原话「**画布使用弹窗形式，这样方便用户操作**」）添四条：

· **改版面必须把旧通路一起撤掉，并立一条"只剩一条"的封条**：只加新路（弹窗）不删旧路
（`currentView` 那一档 + 旧容器文件），界面上看是"两个入口都能到同一屏"，实质是**同一屏两份实现** ——
以后改尺寸、改快捷键、改落盘时机的人只会改自己走的那一条。落法是三件一起：类型与三处签名里那一档删干净、
旧文件**删掉而不是改成薄转发**、新立 `test_the_canvas_has_exactly_one_entry_and_it_is_a_dialog`
钉住"不许再有第二种写法"（变异 `c22`/`c23`/`c24` 分别把三种"装回去"的形状各试一次）。
· **"匹配一个字样" ≠ "匹配一次接线"**（"认动作不认文本提及"这条立场的**第三种**犯法形状 ——
前两种是 §二十三 的"注释里出现过"与 §二十六 的"字面拼写 `outline?.arcs`"，这次是**类型声明里出现过**）：
新写的封条用 `assert "onOpenCanvas" in src` 钉"面板把能改的地方指出去"，而 props 的**类型声明**里
天然就有这个字样 ⇒ 把 `onClick={onOpenCanvas}` 换成 `onClick={load}` 它照样绿。
是变异 `c19`/`c24` 逼出来的（`c19` 第一跑更是**锚点命中 0 次** —— 它钉的那行代码被本口自己改版面改掉了）。
⇒ 认动作的封条要匹配**调用点那一次的形状**；另有一条关于脚本自己的律：**代码形状一变就要重核对锚点**，
不然报出来的是"变异没杀掉"，其实是"变异没落地"。
· **一次按键只有一个主人，而"拦谁"要按事件流的方向想**：Radix 弹窗在 `document` 上听 Esc，
而 React 的根容器在它下面 ⇒ 打字中那次 Esc 想只退编辑不关窗，唯一形状是处理 `blur` 那一段里
`stopPropagation()`；**反过来**，容器不许把 Radix 的 Esc 整个拦掉，否则焦点落在窗本身（刚开窗）时
那扇窗关不掉。两条方向相反的判据（`c25`/`c26`）都得在，只钉一头会留下另一头的坏实现。
⚠️ 同族一条"看不见 ≠ 没发生"：那一格文字的提交只发生在 `onBlur`，而组件卸载不补发 blur ⇒
"关窗"与"丢字"是同一件事的两面；还有那条 400ms 防抖必须在卸载那一下追写一次，
否则作者最后摆的位置静默丢掉，界面看起来"画布不记东西"。
· **报数错也留在账上**：`2258` 我第一版写成 `2261` —— 那是照"新立三条封条"**心算**的加数，
而其中两条是把断言并进**已有**判据函数（函数数没长）⇒ 现跑才对上。
**估一个读数在这一族账里等于作假**，所以错过的那一版写进 v1.23 与 N51，不悄悄改掉。

**画布那一口的两口连刀｜组件化 + 版面第三次改口成独立窗口（2026-11-03）**（登记
`ARCHITECTURE.md` v2.39 / N52 与 v2.40 / N53，回执 [docs/impact-surface.md](./impact-surface.md)
§三十 / §三十一；台账第 29 格补一句"接法换过"、第 30 格落点句**第三次**作废；
§一 计数脚本现数 `32 格 = 🟦 26 + 🟥 4 + ⬛ 2` —— 两刀都不新增格，也都不翻档。
**（同日再续 §三十二 / N54：作者当场指出那扇窗推不走，本块末尾两条即那一口的产出。）**
**（同日再再续 §三十三 / N55：作者要"以极佳的用户体验接通卡片增删改查"，本块末尾又添三条 ——
头一条是关于**怎么给"手感"这一族立判据**，后两条都是**我自己的尺子与流程**先错过换来的，与代码无关。）**
作者两条原话各开一刀：「**以antd的标准重构……后续我们可能要开源该组件，项目中以组件形式调用，
功能要和项目解耦**」与「**我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间
编辑大纲画布**」。这里添**十一条**方法论（前六条属于那两刀，第七、八条属于 §三十二 续口，
末三条属于 §三十三 续口），其中七条是关于我自己的尺子：

· **"解耦"这条只能钉边界，不能钉质量**：组件化最容易写成"我把它拆干净了"这种没法判的话。
  落法是四条边界**各钉一对方向相反的判据** —— 组件目录里零本体词 **↔** 胶水必须逐文件点名叫出
  这些词；组件里零存储 API **↔** 项目侧恰好有一只落点文件；组件里零 Tailwind/本仓类名 **↔**
  项目 `index.css` 里那段变量接法必须在；项目侧只许走公共出口 **↔** 豁免那一条必须写明理由。
  **只钉一侧的封条，扫描根写错就会"通过"**（本仓那一族假干净），所以配对钉，并在读源码的那只
  函数里带一条数量硬闸（`_canvas_sources()` 数不到 ≥20 只文件就红 —— "零本体词"在只扫到 3 只文件时
  是空对空）。⇒ 一句话换成了四对判据之后，"解耦"才第一次成为**可失败**的陈述。

· **假红与假绿同价，都会把封条磨成噪音**：本体词那一档我第一版写成"裸词也算"，于是
  `events` 撞 DOM 的 `KeyboardEvent`、`outline` 撞组件自己的名字 `OutlineCanvas`，当场两处谎。
  ⇒ 收窄那一档并把**为什么不列这两个词**写进注释；同一形状也决定了豁免必须写理由
  （`canvasViewStorage.ts` 直取 `store/viewState.ts`：`--experimental-strip-types` 既不处理 JSX 也不处理
  CSS，走出口就让整族化身测试跑不动 —— **凡"判据跑得动"依赖被读文件的形状，那个依赖就得写在判据旁边**，
  否则下一个搬目录的人会把它当成一条随机失败的测试删掉）。

· **"更大更灵活的空间"要先问它指的是哪件东西**：弹窗与全屏层都给不了的那件事是**并排**
  （遮罩底下仍是那扇写着正文的窗），不是像素数。⇒ 决定形态之前先问"另一头不行在哪"，
  并把答案写进文件头 —— 这一口四条定形之所以能全选推荐项，是因为每条都带着"反过来会怎样"。

· **跨进程那条边只能靠逐字对账，且每一处都要有产地**：三个名字（`#/outline-canvas`、
  `open-outline-canvas-window`、`openOutlineCanvasWindow`）各写一遍就会漂，而漂出来的现象统一是
  "那枚按钮按下去没反应"或"窗口开出来是编辑台外壳"，**两边都不报错**。⇒ 两头各钉一条
  （`test_the_canvas_window_lines_up_on_both_sides_of_the_bridge` + `outlineCanvasRoute.test.ts` 的对称性判据），
  并补一条"常量只有一个产地"（lib 那一头只许**转导**，不许再 `export const CANVAS_ROUTE` ——
  这条是变异 `w16` 第一跑存活之后新加的）。⚠️ 同一条规矩也管**文档与注释**：`main.js` 里那句
  "路由是 `#/outline-canvas?work=xxx`"的注释让整文件 grep 从 1 变成 2 ——
  **凡用裸 grep 复核判据，都得先问它读的是不是剥掉注释那份**，否则会把一份干净的实现告成脏的
  （本口撞到三次：路由串、`/api/project/open`、`localStorage`）。

· **变异没红，先问变异成不成立，再问尺子有没有洞**：第一跑 61/70，九组存活**四种成因**——
  ① 尺子在空转（`payload` 那条只断言自己夹具里手写的名单 ⇒ 契约 44 的**新形状**：产地从"后端"
  换成"判据脚下的 fixture"）；② 尺子认文本不认动作（`applyAdoption(` 挂在 `onClick` 上也算过 ⇒
  「认动作不认文本提及」的**第四种**犯法形状：注释里有、类型声明里有、**同一只文件别处调了一次也算有**）；
  ③ 尺子不在这次 runner 里（`t30` 的判据住 `src/lib/entryAdoption.test.ts` ⇒「单侧全绿不代表另一侧有尺子」
  多了个形状：**同一侧里分两套 runner 也一样会漏**）；④ **变异本身不成立**（`t22` 单步摘 `cloneNode`
  今天无害，所有命令都 `map` 造新对象 ⇒ 脚本新加一档 `also` 做两步变异才逼出红）。
  ⇒ 四种混成一种，就会把脚本的错算成代码的错（§二十八 里 `t19`/`c9`/`t18` 是同一课的第二遍）。

· **"形态改了"这一族，验收项要从作者那句原话里的动词倒推，不能只报"我做的是不是那个东西"**
  （同日续口，登记 `ARCHITECTURE.md` v2.41 / N54，回执 [docs/impact-surface.md](./impact-surface.md) §三十二）：
  作者一句「**画布窗口应该是独立可拖动的**」把上一口漏掉的半件事摆出来 —— 我把"独立窗口"读成了
  **窗口对象**那一半（顶层 `BrowserWindow`，现跑 `main.js` 里 `modal`／`parent`／`alwaysOnTop` 零命中，
  那一半确实成立），漏了**用法**那一半（能不能被拖走）。根因不是漏写代码，是**一个凭记忆的平台判断**：
  本应用所有窗口用 `titleBarStyle: 'hiddenInset'` 藏掉系统标题栏，而 Electron 明写"移除默认标题栏的应用
  **必须**用 `app-region` 自己声明可拖区域"⇒ 顶部那条 DOM 不是可拖区。
  ⚠️ 最该记的一笔：**同族那份实现早就摆在那儿** —— 编辑台那条带子住在 `layout/TabBar.tsx`
  （整条 `drag` + 让位 70px + 只有真控件 `no-drag`，里面还有一条注释专门写"整条 `flex-1` 别加 `no-drag`"），
  而画布窗口**不挂 `App`**（那是上一口刻意做的）⇒ 它拿不到那条带子。
  ⇒ 本仓契约 30 那条"名字只有一个产地"管的是**名字**，这一口丢的是**做法**：同族已有正确实现时，
  **先读它**，比读文档更便宜，也比凭记忆更可靠。
  ⇒ 落完一条判据钉死三件（drag 挂在头部、动作组 `no-drag`、`WindowShell` 也带这条带子），
  并把那个手抄两遍的让位数做成**对账**（两处必须同一个数、且真大于 `trafficLightPosition.x`）；
  反向六组变异（摘 drag／摘 no-drag／让位漂到 40／`WindowShell` 不带／主进程加 `modal`／加 `alwaysOnTop`）
  各杀一条。⚠️ 还有一句要说在前面：**这一条我没有实测**（没启动桌面壳 —— 作者那两个 `--reload` 正听着
  18888，我不擅自重启），所以"能不能真拖走"这一把由作者亲手验；我能给的只有官方那条平台律 + 判据 + 变异。

· **格式化会自己改掉变异锚点**：`w12` 这一跑命中 **0 次** —— 起因是 prettier 把 `write` 那只 `useCallback`
  拆成两行，而变异名单钉的是拆行前那一整行。⇒ 复现第 39 条那一课的第二遍（上一遍是"改版面把锚点改掉"，
  这一遍是"格式化工具把锚点改掉"）：**代码一格式化就得重跑锚点核对**，命中数不为 1 的组当场拦下、
  不做出"半个变异"（本口脚本自带这条硬闸）。

· **影子必须每次跑开始时重新同步**：手工 rsync 出来的影子在组件化搬完目录之后就**静默过期**了，
  而它照样能报"基线全绿"。⇒ 这是复现第 16 条"尺子读不到对象"的**第三种形状**：
  前两回是读不到（skip / 路径写错），这一回是**读得到，但读的是旧的** —— 那种读数比没有读数更坏，
  因为它看起来像证据。同一口顺手加的哨兵是"锚点必须正好命中 1 次"：`w3` 与 `t22` 各命中 2 次
  （与另一个 handler、与 `reload()` 同形）被当场拦下，**不做出"半个变异"**。

· **"接通 CRUD"这一族只能数通路，不能数按钮**（同日再续，登记 `ARCHITECTURE.md` v2.42 / N55，
  回执 [docs/impact-surface.md](./impact-surface.md) §三十三）：作者一句「**以极佳的用户体验来接通画布各卡片的增删改查**」，
  现跑核出八条缺口，其中六条是同一句话的六种说法 —— **动作发生了，而作者没看见**（不滚到可见、不进编辑、
  不取消选区、不亮那一格、按了没反应）。这类缺口天生**会重复**：每多一只入口（工具条、卡片 hover、空画布起点、
  双击空白、键盘）就多一份"滚不滚 / 进不进编辑 / 删之前要不要确认"的规矩。⇒ 判据因此不写"有没有那枚按钮"，
  写**调用点数**：`actions.appendSequence(` 全场只许 **1** 处（就在 `createSequence` 里面）、`navigate.goTo(` 只许 **3** 处
  （新建两条 + 查找跳转各一处），渲染条件认那**一段**（`{(onInsertAfter || onDelete) && (`、`{searchOpen && (`）
  而不是认"文件里出现过 `readOnly`"。⚠️ 顺手补的口径：只读那一档**两枚一枚都不递**（`SelectionBar` 那条老规矩的延伸 ——
  一排放着按不动的按钮比不放更糟），而**查找照常可用**（它不改一个字节）；撤不回来的那一类（删一卷）**要两下** ——
  此前那句话只写在 `title` 里，而 **title 不是闸**。

· **钉一个标识符存在 ≠ 钉它被用上（「认动作不认文本提及」的第五种形状）**：`s33` 那一组把
  `Math.abs(moved.x - session.origin.x) > CLICK_SLOP` 改成 `>= 0`（阈值失效），判据照样绿 —— 因为我钉的是
  `"CLICK_SLOP" in 那一段`，而**常量的声明就在那一段里**。⇒ 改钉那一处**比较式**再加**出现次数 == 3**
  （一处声明、两处使用）。同一天另一面：`t15` 报"存活"，其实是我把测试**改了名**
  （「正在打字时除了 Esc 一律不劫持」→「…除了 Esc **与那对撤销键**一律不劫持」，因为新增方向键归这一档）
  而变异名单还在等旧名字 —— 那一组**真红了**，只是红在名单没等的名字上。
  ⇒ **"该红的没红"与"红的那个没人等"是同一件事的两面**，而终盘读数只抓得到后一种 ⇒ 新写一只核对脚本
  （每个点名判据必须存在于今天两侧的判据名里）。⚠️ **核对脚本自己也会空转**：它第一版把 cwd 写成 `frontend-electron/`
  而 `TS_TARGETS` 那串路径从仓库根起 ⇒ ts 侧收到 **0** 条名字，于是把 60 个没问题的点名报成"不存在"；
  加了"收不到 >40 条就当场失败"那条硬闸，它才第一次可信 —— 与契约 44 同形，只是这次出问题的是
  **那把核对名单的尺子**。

· **两把变异跑不能共用一棵影子树**：本口我把全量那一跑起了两次（第二次没等第一次结束），
  第二次在基线那一步就红 5 条 —— 那是第一把正在改文件。⇒ 脚本那条"还原态必须先绿"当场把事故拦成读数，
  但真正被量歪的是**第一把那一跑的终盘**（它的分组结果被第二次的 `sync_shadow()` 抹过），所以那一跑的数字**不作数**、
  重跑一遍才算。⇒ 影子树是**单写者**资源，与后端那条"一本书同时只允许一个 Agent 任务"同一个理由。

**上一口**: 2026-11-03（**大纲那一格第一口：只加读侧**，见上一节）。

**删章跟上旧章名｜作者报的一次行为级现象（2026-11-02）**（登记 `ARCHITECTURE.md` v2.33 / N46，
回执 [docs/impact-surface.md](./impact-surface.md) §二十五；台账拆出第 6b 格 + 新增第 27 格）：
作者一句「**我发现我手动删除章节，让agent创建新章节，然后他沿用了上次创建的章节名称是怎么回事？**」——
这一口与前面几口不同，起点是**作者看见的一个行为**，不是一个我发现的缺口。添五条：

· **全称式说法（`*.md` / "这些都" / "全都不存在"）必须逐只点名，否则它会把半覆盖写成全覆盖**：
`_purge_derived` 的 docstring 与台账第 6 格都写着「`tracking/*.md` 是账本的渲染视图，清法是把账本
重新渲染一遍」，而四只文件里两只是、两只不是（`context.md`/`timeline.md` 是 `agent_node` 自己写的流水）。
**那句过强的话不是"大致对"，它就是这一整个现象的产地**。⇒ 量覆盖面不许读 docstring，要现测：
本口的凭据是四只文件的 **mtime 分岔**（14:34 vs 15:21），落地的判据则直接断"教模型读的每一只
都被删章那一步重写"，两侧名单各从产地现拉（能力正文 / mtime），谁都不许手抄。
· **行为级现象要先证它"只在这种条件下发生"**，否则射程会开窄：作者说的是"手删章之后"，
最省事的做法是只在删章那一步补清理。现跑 `timeline.md` 推翻了这个因果 —— 它是追加式事件日志，
那本书连着三次建新章，`chapter_00010` 复用已删 `00002` 的「清场夜」、`chapter_00011` 复用已删 `00003`
的「坠舰」，而 10-30 那次**前面并没有紧跟一次手删** ⇒ 复用不必紧跟删除，陈旧账本本身就够被捡走。
⇒ 所以射程必须同时含**写入侧**（建章重名不再静默）；只补删章那一步会把同一个 bug 再报一次。
· **声称"某集合里全都不存在"的判据，必须自己造出那个集合的成员**（契约 37 **第十四次**）：
`r10`（把重名射程扩到"读 `timeline.md` 当状态"那种错实现）**没让边界判据红** —— 那条判据当时在空转：
夹具只 `create → delete → create`，而**建章工具不写 `timeline.md`**（那是 agent 记账那一步写的），
于是两种相反的射程在一份根本不存在的文件上同绿。补上"把已删章那一行真铺进时间线"后重跑全部 13 组。
· **"变异没红"要按顺序问两件事，先问变异成不成立**：`r6`（去掉"已经标过就返回原行"那个分支）也没红，
   这次不是尺子有洞 —— 是**实现里那条防御分支本身空转**（位置那一列是整格替换，替换成同一个串天然幂等）。
   留着它的害处不是多四行，是**下一个人会以为幂等靠它**。⇒ 先问变异成不成立（与上一口 `m-j2` 同族），
   再问尺子有没有洞；两个都问完才动判据，否则会把一条本来正确的判据改松。
 · **失败路径的粒度要跟"被治的对象"同粒度，而否定式封条看不见没走过的分支**（本口第三处自抓，
   复现第 34 条）：我在新写的 `reconcile_after_delete` 里把 `timeline.md` 与 `context.md` 合进**同一个 try**
   ⇒ 一只文件写不进去会把另一只整个跳过，射程当场少一只 —— 与本口在治的病**同一个形状**，
   只是这次长在运行时而不是长在名单上。⚠️ 而 `r1`（整个对账不调）与 `r12`（跳过 context）**照红**、
   ④ 那条射程封条**照绿**：夹具里四只文件都被重写过，因为**从没走过失败那条路**。
   ⇒ 补两头各一条：**结构封条**（`ast` 数出必须正好两个 `try`，与执行顺序无关）+
   **两头行为判据**（让任一半真的抛，另一半仍要落成），再配变异 `r13`（合回一个 try）实测红 2 条。
   ⇒ 这是本仓那条「否定式读数必须有正例」的延伸：**"某条失败不会发生"这句话，
   只有真把它弄失败一次才算证据。**
另记一条**旧判据的形状错误**（本口唯一改动别人写的判据处）：`test_clock_authority::test_no_legacy_note`
docstring 钉的是"那句不带偏移的说明不许出现"，断言写的却是 `"⚠️" not in 整份文件` —— 抓的是**文案形状**。
本口新增第二句真说明（已删行）如实挂上时它当场红：**那是判据错，不是代码错**，改法是钉回它声称的那一句
并在原位写明为什么（**不是放宽** —— 放宽与订正的差别就在"它现在量的还是不是它声称的那件事"）。

**上一口**: 2026-10-30（**第 1 刀「入口」｜agent 第一次能自己写角色 / 设定 / 矛盾，而作者填过的一个字都盖不掉**

这一口同样不属"料与提示词"的主线，但它动了**能力面**，所以账记在这里：新工具
`edit_world_bible` 挂进 resident 能力 `chapter-dialogue` 的 `tools`（由 `test_capability_registry`
拦着"注册了没人认领"—— 上一口就是被这条拦住过一次，实测代价 **189 次请求调用 0 次**），
并在 `presentation.py` 登记两句措辞（**落盘了**才说"改了人物的条目"，没落盘只说"这一次没有改动落地"）。
⚠️ 静态前缀**两支 ±0 字**（复跑现量仍是 **5764 / 4660**）—— 这一口把"这是什么 / 什么时候该用"
全写在 `Tool.description` 里，一个字没进提示词层；代价涨在**逐请求的 `tools` 数组**那一侧
（定义 412 字，序列化全量 17070 → **18500 字符**），而本文 §E4 立场 1 记着 `tools` 位于整条前缀最前
⇒ **加一把工具会让前缀缓存失效一次**，重启后字节稳定即恢复命中（账在 `ARCHITECTURE.md` §3.2 第九笔）。
判据本体住服务层（`services/world_bible/fill.py`）而**不住工具层**：`json_edit` / `edit_file`
也能写这几格（有意不封），判据长在某个工具里就等于换条路绕过 —— 契约 40 那条纪律换了对象。
⇒ 立**契约 41**（agent 写作者资产这一族：**只补空格**（默认值与真值在盘上分不开 ⇒ 一律当作者填过）/
撞见作者填过的字段**整次拒绝并报出是哪几条哪几格**，不许"部分落地"/ **不许发明键**（0a 的 `allow`
只保住盘上已有的模型外键，新交上来的列外键必须当场拒并把必填清单端回去）/ **归属不许冒充**
（基线、事件、回执三处必须说同一件事实）/ 条目身份判据**只有一个产地**）。
射程、四条定形、三条保守档、24 条判据与 15 组变异的完整账在
[docs/impact-surface.md](./impact-surface.md) §十五 与 `ARCHITECTURE.md` v2.23 / N36，本文不抄一遍。
**仍未做**：这个入口在常驻段 / 能力正文**没有一句指路**（±0 是实测，不是推测 —— 见上面那笔账），
而 §E6「镜子读数」那条（登记在 `ARCHITECTURE.md` N32）"写在按需侧的指路，被走概率的上界
 就是那一页被展开的次数"是现成教训：要不要付那笔常驻字，属下一个决定（宁可不加，也不在没量之前先塞话）；
 `source=agent` 第一次同时有了生产者与读者（实测：全仓读条目 `source` 的只有"只许删 agent 自己建的"那一处），
 而作者界面那套统计是**按落点路径**分桶的（`decisions.py::BUCKETS`），agent 建的条目与作者建的同落
 「人设与设定」⇒ 已登记为 [docs/impact-surface.md](./impact-surface.md) §九 **D7**（归属判断，等作者定形）。）

**上上口**: 2026-10-29（**第 0 刀「止血」｜模型读不认识的键不再被吃掉 + 那一层的 md 进作者资产射程 + 常驻段补一句归属**

这一口不属本文的"料与提示词"主线，但它动了**每轮都付的常驻段**，所以账记在这里：
`builtin.foundation_section` 那段手稿指路补了一句「也不要默认这些是作者亲手写的：它们完全可能是
我自己往期的草稿」（带反向负例：不许反过来说"是 AI 写的，可以不管"）。
⚠️ 代价从上一口登记的 **+344 字符/轮** 涨到实测 **+422 字符/轮** —— 同一本书、同一次渲染，
把手稿临时挪走做对照跑出来的，不是估的（契约 38 那句"段里每一句陈述也要实测"这次量的是我自己那句话）。
为什么这一句必须说：上一口只写了"不替你定它算不算设定"，那挡得住"把它定成作者的设定"，
挡不住另一个方向 —— 模型把自家旧草稿读成作者的正本，再向作者转述成"你已经定过了"。
📌 同时订正上一条的标题：那句作的是"作者写在 md 里的那近三万字"，**归属与单位都错**
（那两份 md 的全部写入是 agent 的 `write_file` 事件；27009 字节 ≈ 9982 字，不是三万字）。
射程、判据与变异的完整账在 [docs/impact-surface.md](./impact-surface.md) §十四 与 `ARCHITECTURE.md` v2.22 / N35，
本文不抄一遍（一份事实两个家）。）

**再前一口**: 2026-10-29（**§E6 换轨·施工第四口｜D2 落地：让模型读得到 `world_bible/` 里那 9982 字 + 订正本文自己的一处因果**

作者上一口的定向是「先做 D2：让模型读得到那 9982 字」。而**这一口的第一件事是量分母** —— 我原本把台账第 7 格列为下一件事，去只读勘察后发现它在作者真书上**只有 1 处**（`conflicts` 那条出处 `[6]`），同一趟勘察反倒翻出两份**从未进过台账**的东西：`world_bible/story_outline.md`（12077 字节）与 `tech_base_v3.md`（14932 字节），前者第一行还写着「这份是给人读的……两份冲突时以这份为准」。实测：全仓 `app/` **零读取方**、`glob(".novelai/world_bible/*.md")` 回 `count=0`、`read_file` 同一份文件**读得到 4504 / 5476 字符全文** ⇒ **缺的不是权限，是指路**（§二「可发现性」那一格的同族病，只是这次连"存在"都没人念过）。
**落地**：`readiness.read_manuscripts()`（只枚举、只 `stat`、路径由 `WorldBibleStorage.wb_dir` 这**一个锚**经 `relative_to(root)` 推出、上界 5 份且差额如实申报）+ `builtin.foundation_section` 那段指路；**只说"它在、读得到"，不说它是什么** —— 不并入 `FOUNDATION_MODULES`、不叫"设定"也不叫"资产"（那把"第二把尺子"仍等作者书面确认）。**实测代价 +344 字符/轮**（同书同渲染、把新格塞成空值做对照跑出来的，不是估的）。判据 **8 条**（M 组）+ 变异 **10 组全杀**（`/tmp/d2_mutations.py` 跑影子副本 `/tmp/d2_work`；哨兵按契约 36/37 装好，作者真书 23 个文件 + 安装知识库 15 个逐组比对 sha256 **且盯文件个数**），全量 **`2056 passed`**，ruff 干净。⇒ 立**契约 38**（常驻枚举只许 `stat` / **一句陈述也要实测**，正反两头都钉 / 念出去的路径必须从同一个锚推导，且测试不许用同一个字面串当期望值）。
**这一口订正了本文自己写错的一处因果**：§二 那句「`.history/` 10 份基线里 6 份有真条目 ⇒ **本体被写空过**」的被动式不成立 —— 逐份读出条目数是 **2→1→0**（`characters`）与 **3→2→1→0**（`foreshadowing`），且 `_user_save` 基线里**每份少的那一条名字逐条对得上**（`季杳 / 裴照` → `季杳` → 空；三条伏笔依次是「季杳如何假死脱身」「暗红色管子的用途」「季禾被谁从名单上摘走？」），时间戳是 2026-10-22 15:51–15:52 那三分钟 ⇒ 是**作者自己在界面上一条条删的**，不是系统写的。两个后果：① §二 那张表的"成因"列已就地改口；② 这条给已关闭的 **D4** 补上实测支撑 —— 空壳不是事故，作者不需要"捞回删掉的设定"的入口。
⚠️ 本口也修了自己三处 sloppiness，形状各不相同：抽路径用 `[-1]`（会抓到"上一行"而不是"这些 bullet"）→ 改成逐 bullet 抽；`_point_channel_at` 里**直接给模块属性赋值**（会漏给后面每一条测试，同一条坑上一口刚踩过）→ 改 `monkeypatch.setattr`；以及一条 `text = foundation_section(...) if False else ""` 的**假断言**（判据恒真）→ 重写为真渲染真断言。
**仍未做**：台账第 7 格（实测分母 1 处，仍 🟥）、D5 那笔"要重提几次"的账、D4 收尾（改那两句反话 docstring）、D3/D6 未定形。另有一条 D2 **刻意留在门外**：这些手稿要不要**进**地基判断（"作者其实有大纲，只是住在 md 里"），需要那把还没确认的第二把尺子。回执在 [docs/impact-surface.md](./impact-surface.md) §十三，登记 `ARCHITECTURE.md` N34 / 本文 v2.21。）

前一日 **§E6 换轨·施工第三口｜P0-a3 残留自动清理落地 + 第二次事故：我的代码删了作者真书那份残留**

按作者定形「残留应该是系统自动清理，而不是让我手动清」把清理接上之后，`chapter_00007.json` **确实没了 —— 但不是被测试清掉的，是开发机上那个 `--reload` 后端清的**：`ProjectContext` 单例在 **import 期**就调 `_restore_last_project() → open_project()`，我把清理存盘（16:51:01）的下一秒（作者书 `l1_index/` 目录 mtime 16:51:02）它就 import 新代码并对真实作品执行了删除；全书其余文件 15:00 后零改动、回收站为空 ⇒ 排除作者手删。**内容上删得对**（第 7 章早就不在书里，也正是作者要求清的东西），**机制不可接受** —— 下一次写侧判据写错，删的就是还活着的章，而那一刻没人在看那个终端。⇒ 启动恢复路径改为 `sweep=False`（只在作者主动开书时清），并立**契约 37**。
**这条判据也订正了我上一口写错的话**：§十一 那条"③ `chapters/` 里也没有该编号的正文"**等于没写** —— `ChapterIndex.entries()` 本来就跳过"清单有、磁盘没有"的条目，现跑一次就看得见：造 ghost 之后 `chapter_problems()` 报 `ghost:[2]`、`live_l1_files` 把 `chapter_00002.json` **判成孤儿**。真判据是**「章节清单也不登记它」**：ghost 那一章作者还认着，删它的索引 = 把一次**可恢复**的文件失踪变成一次**不可恢复**的索引损失（正文放回去，剧情要重提一次 LLM 才回得来）。切分收进唯一产地 `classify_orphans`（残留 / ghost），于是 `index_status` 必须**分两句话说**（👻 残留会自动清、别 extract；🫥 ghost 仍在清单上、不会被清），侧栏计数同用这一份切分 —— 由 AST 封条钉住，配正例（变异 D7：`l1_index_store` 自己重算切分 ⇒ 封条红）。
判据 **9 条** + 变异 **11 组全杀、零存活**，全量 **`2048 passed`**（读不出册面那条**制造真故障**让 `list_chapters` 自己抛，不再 monkeypatch 塞返回值 —— 本仓第二次躲开同一个坑）。⚠️ 第三层收获：**我给事故写的哨兵自己也是恒真的** —— 变异脚本第一版把作者书路径写成不存在的 `~/Documents/NovelAI/372bf698`，`if REAL_L1.exists()` 恒假 ⇒ 基线一个真书文件都没装，11 组跑完照样报"逐字节一致"。现在：**基线为空即拒绝开工**，且变异默认跑**影子副本**（`/tmp/p0a3_work`），真仓库在有 `--reload` 进程活着时一律拒写。
**仍未做**：台账第 7 格（圣经 `origin_chapters` 读侧那句「出处章已不在书里」）、D5 那笔"要重提几次"的账、~~D2/D3/D6 未定形~~ → **D2 次日即由作者定形并落地**（§十三：只指路不判归属）、D4 收尾（改那两句反话 docstring）；另有一条本口**刻意没做**：残留被清之后，Ln 树/弧里那一章的聚合内容不跟着重排（全书逐份 `ensure_understanding` 是 N 次 LLM 聚合，不在"清残留"的射程里）。回执在 [docs/impact-surface.md](./impact-surface.md) §十二，登记 `ARCHITECTURE.md` N34 / 本文 v2.20。）

同日稍早 **§E6 换轨·施工第二口**：P0-b 派生层写入闸门落地 + 作者三条定形 + 我拿变异测试把仓库改坏了一次。

落地形状：`_refs_write_guard`（知识库只读）与新增的 `_derived_write_guard`（`.novelai/indexes/**` 只可由正文重算、`chapters.json` 是编号唯一入口）合成一个共享入口 `_write_boundary_guard`，`write_file`/`edit_file` 各调一次、`json_edit` 改为委托 —— 改造前这句话**只住在 `json_edit_tool` 里**，所以只有它拦得住（§E6 换轨 §五 实测：`edit_file` 改 L1 回 success=True 而账本角色 10→11）。判据 **7 条**（断言全部落在**盘上字节与清单实际读出的编号**上，不落在 `success` 上，另给既有那条"三个写盘点共用一句话"补了两支**措辞**封条）+ 变异 **12 组全杀、零存活**，全量 **`2039 passed`**。三处形状值得记：① 封条认**函数体里的调用**，第一次写就漏了 `AsyncFunctionDef` 而得到空集（看着像"没人调用"，实际是数错了形状）；② 「拒写不留目录」那条要**两支锚各试一次**才覆盖 `create=False`：`chapters.json` 那一支藏在 `indexes` 那一支**之后**，只试派生索引那条路径就永远跑不到它 ⇒ 不补第二次拒写，变异 C8 不会有任何判据抓得到（⚠️ 这一句是**推演**不是实跑：我在跑变异之前就把第二次拒写补上了，所以"只试一支会漏"从未被观察过一次）；③ 我第一版留了一条**永不可达的兜底**（`if indexes_dir == root: return None`），已删 —— 没跑到的分支不可证伪，它不是安全网，是一句验不了的谎。⇒ 立**契约 35**（边界类判据：一个产地、几个执行点调几次、判在副作用之前）。
⚠️ **本口最该记的一条是事故**：第一版变异脚本整文件跑，于是"撤闸门"那两组把 `test_writing_into_the_built_in_knowledge_base_is_refused` 的**攻击放给了真实的安装目录**，`app/data/writing_rules/rhythm_control.json` 被写成 `{}`，下一次收集当场解体（已在 git 里，`git show HEAD` 逐字节还原并核对）。⇒ 立**契约 36**：验"拦得住"的判据本体就是攻击，撤保护的变异不许跑它，脚本必须逐组比对被保护对象的 sha256 指纹。
**作者同日的三条定形**（原话与执行边界见 [docs/impact-surface.md](./impact-surface.md) §十一 末表）：① 「**残留应该是系统自动清理，而不是让我手动清**」⇒ 同意并新开 **P0-a3**，但判据不许是"册面没有它就删"：三条齐才删（册面确定读到 ≠ `None` + 不在册 + `chapters/` 里也无该编号正文 ⚠️ **这第三句是错的，第三口实测订正为「章节清单也不登记它」，见 §十二**），**不许静默批删**，清掉几份/哪几章要落日志与 `index_status`；② 「**text_hash 不含 H1**」⇒ D5 定形为 `body_only`，但盘上在册章的 hash 是**含 H1** 那种，换尺子 = 全书重提，**先把"实际会重提几次"这个数字算出来报给作者再动**；③ 「**D4 捞回…没有场景和入口就不要**」⇒ **关闭**，不新建入口，改删那两处做不到的 docstring 承诺（契约 29 同一条律）。
**当时仍未做**：~~P0-a3（残留自动清）~~ → **同日第三口已落地**（§十二；而我为它写的第一版判据是错的，那条订正也在 §十二）、圣经 `origin_chapters` 的读侧那句「出处章已不在书里」（台账第 7 格仍 🟥，**仍未做**）、D5 那笔重提账（**仍未做**）、D2/D3/D6 未定形。回执在 [docs/impact-surface.md](./impact-surface.md) §十一，登记 `ARCHITECTURE.md` N34 / 本文 v2.19。）

同日稍早 **§E6 换轨·施工第一口**：P0-a 读侧 + P0-a2 写侧落地：6 处 glob 收成两个产地，删章清理搬进本体，作者的书当场对。
作者定形两句：起手「**先落地新的 md 文档。方便后续根据本次已发现的问题针对性处理**」、
口径「**暂不处理，先落文档**」⇒ 台账 v1.0 先落，D1 定形为「**派生的清、资产的只标不改**」之后才开工。
**落地形状**：① 「这一章还在册吗」只住 `chapter_utils.live_chapter_ids`（`None`=读不出→**不过滤**，
空集=真的一章没有→全滤，**这两个值不许合并**），`glob("chapter_*.json")` 只住 `l1_coverage.all_l1_files`，
消费方一律经 `live_l1_files` 拿（在册, 孤儿）切分 —— 原来 6 处各数一遍；
② 账本 / 图谱 / 圣经候选 / 跨章统计四处投影只折叠在册 L1，孤儿由 `index_status` 与账本那一格
**各自当场说出来**（措辞不许与"待补的缺口"互换：对残留说"还没提取过"，模型就会去 `extract_chapter_l1`
把已删章节的剧情提回账本）；③ 两处派生缓存的键补上册面那一维；
④ 删章清理从 HTTP 端点的私有函数搬进 `ChapterStore.delete → _purge_derived`（L1 → tracking 重渲 → 排树对账，
三步互不阻断），**两条删章链合流**，`rollback_task` 那句假 docstring 已订正。
**作者真书只读复测（一个字节没写）**：账本 `computed_from_chapters` `[7,9]→[9]`、
图谱 `build_projection().chapters` `(7,9)→(9,)`、`index_status` 由「1/1 全部可用，无缺口」
改为报出 `chapter_00007` 残留。⇒ 这条是"P0-a 必须先于认知层"的凭据：只修账本不够，
**判据不留一个产地，消费方就永远对不齐**（改造前账本已过滤、图谱照旧投影出已删第 7 章的 7 个事件）。
**立契约 31–34**（枚举只留一个产地 / 派生缓存的键覆盖全部输入 / 清理住在本体且各步互不阻断 /
兜底与根治两条都不许以对方为由撤）。**判据 19 条 + 变异 14 组**（每组之间还原文件、采集失败单独报 ❌）：
杀 13 存 1 —— 存活那条是「跨章统计退回裸 glob」，因为那一处**本来就还有第二道等价的守卫**，
配套 A6b 把两道一起拆才见红 ⇒ **等价守卫是冗余，不是判据**；收成单一口的价值在"以后只有一处会漂移"。
⚠️ 两口施工各自被自己的变异抓到一次假判据，形状不同、病根相同（**没跑到的代码不可证伪**）：
① 只断"读不出册面时返回 `None`"却用 monkeypatch 直接把返回值塞成 `None` ⇒ `try/except` 一行没跑，
`return set()` 照样绿；② 只打爆清理三步里的第一步 ⇒ "第二步失败改成 `raise`"这条变异活着。
**当时仍未做**（下面这几条已被**同日第二口/第三口**处理或改口，保留原文是为了让"当时看到什么"可追溯）：
~~P0-b 派生层写入闸门~~ → **第二口已落地**（契约 35）；~~P0-a3 历史残留自动清~~ → **第三口已落地**
（契约 37，但**我上一口为它写的第 ③ 条判据是错的**，订正见 §十二）；圣经 `origin_chapters` 的读侧那句
「出处章已不在书里」（台账第 7 格仍 🟥）→ **仍未做**；~~D2–D6 未定形~~ → **D4 关闭、D5 定形为
不含 H1、历史残留定形为系统自动清**，D2/D3/D6 仍未定形；
作者书上那份 `chapter_00007.json` **当时仍在盘上** —— 读侧排除它 ≠ 清掉它，
而"全书清扫是作者的决策"这句**当日即被作者改口**：残留由系统自动清，不该让作者手动清
（而它最终被清掉的那一刻是一次事故，不是这次探测 —— 见 §十二）。
回执与逐格状态在 [docs/impact-surface.md](./impact-surface.md) §十，登记 `ARCHITECTURE.md` N34 / 本文 v2.18。）

同日更早 2026-10-28：**§E6 换轨｜作者叫停"料的去留"，改为先盘影响面 —— 台账新开一份，一行代码没动**。
用户原话：「有点失望，还是先确保，作者和 agent 对话时，能直接通过 agent 单独读设定，读矛盾，
读角色，读大纲，并且作者用户删掉章节，我们是否同步删掉或更新对应的 L1 层及更高层数据。
作者更新，删除章节，设定，矛盾，角色，大纲的影响面我们都有对应的逻辑方案吗？」
**答：没有。** 14 格里 6 格已钉住、**8 格没有方案**（6 格零处理 + 2 格「结构上就没有位置」）。
三格最硬的（全部在**作者自己的书 `372bf698` 上跑真代码**，写入那几格跑在副本上并核对原书 md5 不变）：
① **删章两条链只有一条清派生** —— HTTP 那条清 L1 也排树，撤回任务那条（`change_task.py:681-693`）
**只有一个 `store.delete`**；`delete_l1` 全仓唯一调用点住在 HTTP 端点的私有函数里，
**清理逻辑不住在本体上就必然有第二条链漏掉它**。而且**作者书上此刻就躺着标本**：
`chapters.json` 只登记 `[9]`，而 `l1_index/` 里有 `chapter_00007.json` ⇒ `read_story_state` 实跑
`computed_from_chapters = [7, 9]`、已删章 **7 条时间线事件仍折进账本**且排在"最近事件"首位，
同时 `index_status` 报「**1/1 全部可用，无缺口**」（`compute_l1_coverage` 是**正向**查，
孤儿结构上不可能进视野；`_coverage_note` 算 `live − folded` 而幽灵是 `folded − live`，**那格永远空**）。
② **五份资产的任何改动零触发**（生产侧 8 个 `schedule_auto_update` + 5 个 `ensure_understanding` 调用点里
没有一处在资产写入路径上）、`origin_chapters` **只增不减**、忽略名单的 key 是 `kind:sha1(名字)`
⇒ **作者一改条目名字，"我说过不要"当场失效**。③ **两处 docstring 的承诺是反话**：
「版本历史是反悔时唯一能捞回来的东西」，而 `POST /chapter/rollback` 第一步对已删章**直接 404**，
资产侧"写回基线"全仓**零命中**。另确证「indexes 只可由正文重算」这句话**只有一个执行者**
（`json_edit` 拦，`write_file`/`edit_file` 实测改得动、且账本立刻当真 10→11），
以及 `text_hash` 的输入有**含 H1 / 不含 H1 两种形态**（实测盘上记的是含 H1 那种）。
⚠️ **两条关于我自己的订正**（都是被读数逼出来的）：**推演会把缺口写大** —— 开工前我判"四类地基
没有读取入口"，实跑发现 `foundation` 已挂载，缺的是**可发现性**（`glob`/`grep` 实测全回
`success=True` + 0 条）；**登记之前先查这洞是否早就钉过** —— 我差点把"大纲 17997 字读不懂"
写成新缺陷，而 `test_asset_unreadable.py` 用的正是**同一份文件、同一个"12 处 ValidationError"**，
真实形状是「防线拦住了覆盖、没拦住再发生、没给出读回来」。⇒ 本轮**不立契约**：
D1–D6 六个处置口径没定形就立契约，等于替作者决策。台账落在新增的
[docs/impact-surface.md](./impact-surface.md)，登记 `ARCHITECTURE.md` N34 / 本文 v2.17。）

同日更早 2026-10-28：**§E6 第三刀·第三口·第一小口｜料的去留开工：删掉第一份零读者的料，并被自己的老封条抓了两次**。
作者三处定形：① `refs/show-dont-tell.md` **整份删除**，不与 `rules/show_dont_tell.json` 合并
（代价他看过：6 行 Tell→Show 替换表、5 种告知式分类、6 情绪身体反应速查随文件消失，
只能从 git 历史取回）；② 那两条句长阈值（打斗 3-8 字 / 日常 8-15 字）「**是当初拍的，整条去掉**」
—— 我给的推荐本来是"收进产地"，作者按当年处理「每 500 字一个钩」的同一判法否掉了；
③ 短篇那族三处副本他没选我给的任何一个形状，而是反问**要不要一个分层认知库**
（通用 → 长篇专精 → 短篇专精 → 类型专精）⇒ 这一口只做**最小后悔动作**：钉等值封条，分层另立决策。
两件现场病：**(a) 删料的那一刻就撞见自己的悬空引用** —— 常驻正文那行「电影级微观视角:
`refs/show-dont-tell.md`」当场指向不存在的文件，而全仓**只有工具名**有封条、**料路径这个指针面没人核对**
⇒ 契约 29 + 判据 T48，并补一条**反向自核**（尺子必须能抓到人造的悬空引用；只写"盘上没有悬空"
的那把尺退化成立刻全绿）。**(b) 契约 28 是本仓第一次给"一个口径一个产地"开例外** ——
三个消费者互不可见（代码算术 / 能力正文要装载 / 那份料要 `read_file`）时**允许副本**，
条件是三处等值由判据钉住 + **每侧副本当场承认自己是副本并指出执行者**（"调 `write_short_story` 取配额"）。
代价**头一回是负的**：两支各 **−51**（5815 → **5764**、4711 → **4660**），按需 `refs` 12748 → **11846**
（13 份 → 12 份），`rules` 不变；零读者从 10/16 降到 **9/15**（实测，删的那份本就在零读名单里）。
判据 T48 两条 + T49 两条；**九组变异各红一条**——但第一版**两组存活**（封条无正例、副本声明锚太松），
且脚本**没在每组之间还原文件**，导致从第二组起上一组的红被算成本组功劳，"九组全杀"里有六组是假归因
（登记 N33）。还有一条老封条抓到我：常量叫 `_PATH` 被 `test_global_paths.py` 当成进程相对路径常量 ⇒ 改名，不放宽。

同日更早 2026-10-28：**§E6 镜子读数｜自我评估在动笔轮里到底有没有发生 —— 以及它顺带推翻了第三刀·第一口记的一笔"已交付"**。
在动「料的去留」之前先插一口**零副作用**的读数：只加一张投影表，不改行为、不加提醒、常驻前缀一字未涨。
口径四条：名单**现拉自注册表** `ToolCategory.INSPECT`（我上一轮凭记忆列的镜子里那个
`consistency_check` **根本不在 30 个工具里** —— 又一次"别凭记忆列清单"）；四档并集必须==全集
（T44 核对 + 读盘时 `unclassified_tools` 再核）；**只有回执 `ok` 算照过**（报错的镜子什么也没评估）；
分母是动笔轮次。实测（`372bf698`，61 轮 / 动笔 22 轮）：稿级 `deslop_chapter` **11/22 = 50.0%**、
书级 `analyze_structure` **0/22**（全量也是 0 次）、索引基建 `extract_chapter_l1`+`index_status`
**47 次**。两条硬收获都在预料之外：
① **造料≠回看**：L1 被生产 35 次（每次一次真金白银的 LLM 调用）、被聚合读回 **0** 次 ——
第一刀那层字段的消费端至今没人走。读数把这两件事**分成两格**并在"书级 0 且基建有数"时当场点出来。
② **50% 与 0% 的差别不在肯不肯照镜子，在指路住在哪一侧**：`deslop` 的指路写在**常驻**工作流
（"续写: … → deslop_chapter → edit修复"），`analyze_structure` 的两处指路**都在按需侧**
（`rules/rhythm_control.json` 被读 2 次 + `cross-chapter-audit` 能力正文），而探针实测
**`use_capability` 61 轮只被调用 1 次**（且不是那条能力）⇒ 0 次的原因是**"指路那两页从来没展开过"**，
不是"模型无视指路"。**这直接推翻第三刀·第一口那笔记账**：那一句"回看走势就调 `analyze_structure`"写进一份
需要 `read_file` 才被看见的料里，就当成了"这条动作已交付"。⇒ 契约 26–27；判据 T44–T47 共 8 条
（该文件现 28 条），九组变异各撤一次各红一条；护栏当场兑现一次 —— 第一版脚本漏装注册表，
输出的正是"无从谈起"那一支而不是一个整齐的 0。**未做**：`use_capability` 那张账仍是手工探针
（它是装载通道的账，不属镜子这一格）；0 次只查到"住在没展开的页面上"这一层，再往下没查；
②（料的去留）所需证据已摆上桌，但逐份定去留是内容判断，不许我们替作者做。

同日更早 2026-10-27：**§E6 E 条·第一小口｜把「按需」那句也改口，并给那条门槛安上分母**。
E 条（提醒只点名 `rules/`、`refs/` 十三份十份零读者被制度化）是这三刀最贵的欠账；作者选定这一口
**只改措辞不碰机制** —— 机制改完同样无法验证（疗效仍 0 样本），而"那句是不是真话"当场能验。
两件事：① `[写作参考]` 那句「按需 read_file」**一直是零背书**（第二刀只给隔壁那句「强制」装了产地），
而它比"强制"更容易被信以为真因为它听起来无害 —— 盘上没有任何一处统计 refs 的装载，于是模型说
「已按写作参考检查过」时**没有一处能否证**。改口成：refs **系统不数**、盘上没有凭据，
真读了某份就**报出文件名**让作者去核。⚠️ 代价单独记一笔：这三行进常驻前缀，两支各 **+138 字**
（5677 → **5815**、4573 → **4711**）——**给"没人统计"说句真话，比补上那个统计更贵**。
② 那条「上线后读规则率 < 50% 再谈'由代码替它读'」的门槛**缺的不是阈值而是分母的产地**：
基线 `rules_rate` = 22.7%（5/22 轮）看着已低于 50%，可那全是提醒出现**之前**的行为，
上线后样本是 **0 轮** —— 拿基线触发它 = **拿基线当疗效**（"拿愿望当结论"的镜像面，登记 N31）。
现在门槛有了机器可读的下家：读数那行按 `first_reminder_ts` 切段，**没样本时输出"不具备评估资格"**，
`--json` 里 `reassess_triggered` 给 `None` 而不是 `False`（"不满足"与"没法判"是两件事），
有样本才给达/未达结论。契约 24–25；判据 T42（认渲染后的两支 system，另带一条对照断 `rules` 族
那句"会数"不许被顺手删）+ T43 两条（没样本必须说没资格、有样本必须翻转成结论）；
五组变异各撤一次各红一条。**机制那一半仍未做**。

同日更早 2026-10-27：**§E6 第三刀·第二口｜产地必须自足，词表与标尺的射程扩到整棵 `app/`**。
这一口收的是**上一口自己造的倒退**加顺带查出的一批漏口。**F**：上一口把「爽文每 3000 字至少 1 个
**B 档**钩子」写进产地，而 A/B/C 的定义留在 `refs/hooks-chapter.md`（实测被读 **0 次**）、
"平台线更严时以平台线为准"押的三份 `rubric-*.md` **也全是 0 次** ⇒ 那几条线**没法执行**，
比原来那句自足的「每 500 字一个钩子」更糟——指路不是免费的，它换来的自足性必须当场结算。
**G**：情绪标尺有两把，`refs/short-writing-workflow.md` 要「情绪强度（-9 ~ +9）」还写「虐≥8，爽≥7」，
而观测侧 `intensity` 是 **1-10 不带方向** ⇒ 同一个"8"两种读法。**G′**（顺尺查出的活口）：
`write_short_story` 四个 `emotion_target` 存的就是第一刀换掉的旧观测枚举（**工具每被调一次，
就把一套系统已不用的词送回模型眼前**），`refs/writing-workflow.md` 另写了一套五词清单而那份
**是被读过的**。判据为什么一直绿：`STALE` 只在三处已知产地的**局部**扫 ——
**换了词表 ≠ 清了词表**，这是「注册了 ≠ 挂载了」那条教训换了对象。作者三处定形：产地**自带**
档位定义与每章底线、平台线改成"你读它之前它对你不存在，要用先 `read_file`"、旧枚举**全换成四感**
且**数字整条去掉**。契约 21–23；判据新增 7 条 T38–T41，五组变异各撤一次**七条当场红**
（`emotion_target` 改回旧词时 T38 + T39 **一起**红：一条说"有活口"，一条说"是哪个值"）。
另两处判据是**改了形状**而不是放宽：T34′ 的原断言 `"以平台线为准" in RHYTHM` 被作者改口重写；
D3′ 的锚从"字样出现在哪些文件"升到"谁抄了判据本体"——契约 18 要求的**指路**必然让字样多出来，
按旧锚它会把这条刀想要的东西判成违规。代价全在按需侧（`rules` content 2072→**2288**、
`refs` 12037→**12748**），**常驻前缀一字未涨**（5677 / 4573）。⚠️ 又踩一次自家证词：
`hooks-chapter.md` 里那句"每 3000 字…"被 T34 当场拦下，处置照旧是**证词改成不点字面**——本仓第五次。

同日更早 2026-10-27：**§E6 第三刀·第一口｜内容层不是"重复"，是互相打脸**。第三刀原本登记的是
"料的重组"，实读 16 份料加 `rules` 全文之后**病灶换了形状**：同一件工艺要求有好几个产地，而它们给的
数**互相冲突**，还有两处指示模型去读一个**盘上不存在的读数** —— 于是这一口先收"能机器判据化的口径合一"，
**料的去留一口不动**（内容判断不许我们替作者定）。四组冲突：密度四个产地四组数（`rules` 每 **500** 字一钩 /
`refs/hooks-chapter` 爽文 **3000**·情感文 **5000** / 两份 rubric 3000·1000，最大差 **6 倍**）、
章尾禁项三个产地且**条目互不重合**（`deslop_chapter` 在真实流里被调 **22** 次（去重后；初稿的 36 未剔分叉复制），它的 label 是自己起的
⇒ 模型按一份自检说"没问题"、工具按另一份报五类）、`refs/opening-design.md` 里那一节**冒名**「黄金三章铁律」、
六个「评分维度（1-10）」**全仓只命中那份 json 自己** 加上「根据当前情绪张力值」要的 `tension_level`
**生产者早已整块删除**。作者两处定形：**3000/5000 是对的、500 是当初拍的**；张力指南**改口不删段**
（"这个数系统不给你，你自己判断" + 指出真能回看走势的是 `analyze_structure`）。三条设计选择：
**产地选被读的那一族**（数字留在没人读的料里等于没有产地）、**检测器必须是清单的子集**（不可机器检的两条
显式声明"故意不检"，宁可少检也不假装检到）、**有用的指导不许因为一处错账被顺手删掉**（四档策略留下、
六个假维度整条删 —— 这是两种东西）。契约 18–20、判据 9 条 T34–T37（`tests/test_craft_knowledge_single_source.py`），
四组变异各撤一次**五条当场红**（撤"哲理式收尾"那一次同时抓到"产地缺格"与"检测器检了清单里没有的东西"）。
代价：`rules` 三份 `content` **1603 → 2072**（+469 字全是"把副本收进产地时必须有说全"—— 这就是**单一产地的定价**，
不是回退 §5.3 那笔按需拉取的账），常驻 system 两支各 **+2**（**5677 / 4573**）。⚠️ 这一口最大的收获反而是
**一条更严重的债（登记为 E）**：`rules/` 三份全被读过（9 次）、`refs/` 十三份**十份从没被读过**（3 次）
—— 第二刀那条只读提醒治好了"强制"的谎，同时把 `refs` 的零读者状态**制度化了**。

同日更早 2026-10-27：**§E6 第二刀·补｜把 27.3% 从一次性探针变成可重算的读数**。第二刀交付时
登记的那条"没做的事"——"装载率本身没有读数下家"——补上了：`services/analytics/craft_loading.py`
把同一批原料折成投影，`scripts/report_craft_loading.py` 是它的下家（现算不落盘、读者是造系统的
人，与 §6.13 那一族同形），判据 18 条 T22–T33。三条设计选择：**存原料不存数**（所有率都是
现算属性，分母为 0 时是 `None` 不是 `0.0%`）、**配对与目录不重做**（`call_id` 配对只许走
`transcript.fold()`，跨会话读事件流复用 `decisions.session_events` —— 那条本次由私有提成公开名，
因为 `.novelai/agent/events` 在仓里已被四处各拼一遍，统计层再拼就是第五处）、
**射程不同的动笔分开数**（`create_chapter` 不过审阅闸门，实测 9 次建章 0 次停在待审）。
两条当场兑现的价值：① 用血缘头（`boundary_seq`）去重**精确复现**了那晚按动作序列手工去重的
22 轮 / 6 轮，两条独立路子对上同一个分母；② 它抓出那晚登记在册的**三格虚高** —— `read_file`
348 → **274**、`rules/` 13 → **9**、`refs/` 5 → **3**，以及闸门射程内的待审率 90% → **87%**
（§E5 那 81 待审 / 20 落盘在未去重口径下被逐格复现，虚高全在待审那一侧）。
**结论一条没变**（措辞在改变行为、闸门那条路最常走），但绝对数当时是错的，且错着就写进了
设计依据 —— 探针没有判据替它兜底，登记为 `N28`。⚠️ 疗效仍是**零样本**：`REMINDER_MARK`
在事件流里出现 0 次（那条提醒昨天才提交，之后没有真实会话跑过），读数目前只有基线价值。

同日更早 2026-10-26：**§E6 第二刀｜让「强制」与「只读」两句话各自成真**。先扫 7 份事件流
（当晚记成 9 份；`read_file` 记为 348 次、`rules/` 13 次、`refs/` 5 次 —— 这三个数第二天
按血缘头去重后订正为 **274 / 9 / 3**，见上面「第二刀·补」的订正表与 `ARCHITECTURE.md` N28；
**结论一条没变**）再动手，读数是：正文级轮次里只有
**6 / 22 = 27.3%** 在本轮读过工艺料，而读过的**6/6 全是先读后写** ⇒ 病灶不在时机在触发；
`rules/`（措辞「强制规则文件」）被读 13 次、`refs/`（措辞「按需 read_file」）只 5 次
⇒ 措辞真的在改变行为，而那一句**零背书** —— 全仓没有一处代码知道这一轮读没读过。
落地：`services/craft/loading.py` 把"本轮读过哪些料"收成**事件流的纯投影**（不新建第五份清单，
`agent_node.py` 明令禁止补回来），四条写正文出口**尾部**挂提醒（含 `_review_gate` ——
实测 90%（去重后射程内 87%）的章节写入走那条 pending 路，漏挂等于在最常动笔的路上不说话），
"这一章适用哪几份"**读盘上文件自己的 `activation.chapter_range`** 而不是在代码里另抄一份
（那是那个字段在本仓的第一个读取方；`phases`/`genres`/`min_tension` 与整个 `injection`
刻意不接，理由与重新评估的触发条件都写在 §E6 第二刀）。顺带修两处潜伏的谎：
13 份 `refs/*.md` 自述的加载路径 `data/writing_references/…` 走不通白名单（**改成真通道**，
并立判据"必须被真解析器解析到它自己"）；`file_tools.py:382` 那句「后端内置知识库（只读）」
以前只有 `json_edit` 拦得住，`write_file`/`edit_file` 写侧零拦截 —— **变异验证时当场把
`rules/rhythm_control.json` 覆盖成了 `{}`**（已恢复），所以这条不是推论。
判据 22 条（T11–T21）`tests/test_craft_loading_reminder.py`；静态 system 两支各 +87 字
（5588 → **5675**、4484 → **4571**）。
⚠️ 一条**被证伪的假说**也登记在这里：我以为那行错的自述路径是漏读的成因，实测模型从没照它读过一次。
同日更早：新增 **§E6 创作认知层**并落地第一刀，编号定义由六个改为七个。
起因是作者问"agent 自己知不知道怎么写网文"，实读加只读探针的结论是：常驻上下文里管创作的只有三行工序，
而**系统每章花钱买回的那份观察在落盘那一行被扔了** —— 提取提示词要 `emotional_engine`、
`L1ExtractionResult` 没这一格（Pydantic v2 **静默丢多余键**）、`_extract_l1_raw` 与 `atomic_unit`
两道白名单都没点它，真实作品 11 份 L1 **零覆盖**，而 `analyze_structure` 照读不误，把"从没测到"
印成"**高强度章节: 0 章**"。这是**同族第三次失效**（前有 `entities/relations` 被吞、faiss `added` 恒 0），
所以本刀修的不是那三个 bug，是给"提示词 → schema → 返回白名单 → 落盘白名单 → 读侧"这**四道手加一个下游**立一条对账判据。
同刀把作者给的口径「**情绪优先级绝对高于文笔**」落进两支共享的常驻能力正文 `[情绪优先]`
（期待感/爽感/危机感/代入感，一项都不推动 = 无效内容），并当场撞出第二处病灶：
**创作判据用的词与观测落盘用的词是两套互不相交的枚举** ⇒ 合为一套（不变量 4），
且换词表**只有旧数据零覆盖时免费**。判据 17 条（T1–T10）；封条自己写宽过两次，
两次都**升尺子层级**（AST 认 `.get` 接收者 / 认调用形状）而没有放宽判据 ——
其中一次抓到的正是**我们自己在源码注释里写的事故证词**。静态 system 两支各 +640 字
（主 4948 → 5588、子 3843 → 4484）。**这一刀没把数据灌进去**：旧 11 份不回填（`text_hash` 命中），
读侧用覆盖率当场免责；批量重提取、L3 工艺知识的装载保证、教学层全在下一刀。
上一版 2026-10-24（§E5 **落地通道** **两半全落地**。**第一半**三处文案改准 —— resident 能力
`chapter-dialogue` 正文新增 `[改动怎么落地]`、闸门回执、`_PENDING_ONLY_NOTE`，都说出"同意长在
**那一章编辑器顶部**、不在对话框里"；判据 `tests/test_pending_channel_disclosure.py` 7 条，
其中一条是本轮自己咬出来的教训（**文案念的把手名必须对得上盘上真有的控件**，逐处只有 ✓/✗ 图标、
没有文字按钮）。**第二半**把那条通道本身补上：采纳逻辑从 `POST /chapter/proposals/apply`
抽成唯一实现 `services/chapter/proposal_landing.py::land_proposal`（契约 1，端点只剩
状态→HTTP 码的翻译层），授权凭据 `services/chapter/pending_approval.py` 由**传输层在会话锁内**
快照成 `user/message` 的 metadata，零参数工具 `land_pending_proposals` 只认那份快照，
前端那枚「同时保留本章 N 处待审改动」勾选框默认关闭、一次一投；判据 `tests/test_pending_landing.py`
14 条（T1–T8）＋ disclosure 长到 **9 条**。静态 system 当时现量 **4948**（第一半 +516、第二半 +208，
 后者有相当一块是返工：第二半那枚勾选框就长在对话框里，把第一半"两个入口都在对话框之外"
 那句话当场变成了谎，而它不报任何错 —— 判据只钉得住"这句话在场"，钉不住"这句话还真"）。
 落地时订正了本规格自己的四条不准，
含**同一族失效第四次**（封条按字符串扫抓到自己的注释 ⇒ 升 AST，绝不放宽判据）。
该节 2026-10-23 立项时登记的是一条实测出来的
断链 —— 闸门射程内 90 次成功写入章节正文，**81 次（90%）停在待审**，而 agent 手上没有任何能
落地它的工具，于是作者每说一句
「确认」，模型只能烧 15–27 次工具去核盘、再把系统自己造的矛盾汇报回去；同批登记了**被这条读数
否决的原方案**（对话行为分类器），理由与数据都留在本节，别把它重新提出来。
上一节 §E4 能力面（一条垂直能力一个文件、编译进 system 前缀、`use_capability` 三级披露）
**同日落地**，并补齐了完成度总览里一直缺的 E4 行。再上一版：2026-10-09，随创作主线 v1.13 一并同步：事件域新增
`nonchapter/write`（第一个刻意沉默的业务事件），「唯一写入方」由 4 类改 5 类——工具内部的业务事实
经唯一入口 `note_nonchapter_write` 落进同一条流，归属仍由事件流自持盖章。2026-09-06 那版：
harness 侧证据在 `d347e70390` 重测：`packages/subagent/` 由 11 包
变 10 包（`tool-subagent-report` 已删除），三档实现行数改写，continuable fork 的"主动禁用"
已被上游推翻。本项目侧随 `refactor/agent-concurrency-foundation` 同步：N8 按 audit-only 收口、
事件表与完成度总览相应改写。首建于 2026-08-29，随 `dev@f6d278ae4` 之后的工作区逐条
Grep/实跑核实；同日 N1/N2 处置完成后同步了端点行号与缺口描述；同日新增「思考模式与
输出预算」一节，其中 harness 侧证据均为实地 Read 核对，非转述）
