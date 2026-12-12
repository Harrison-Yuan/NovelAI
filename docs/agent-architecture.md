# Agent 架构总图与分层明细

> 这份文档是**从代码现拉的**，不是从记忆或旧文档整理出来的。三条纪律：
> ① 每条断言后面都跟产地（`相对路径:行号`，行号以盘上现状为准）；
> ② 所有**数字**是本机实跑得到的（复现命令见文末附录），不是静态 grep 估的；
> ③ 读不到、没确证的东西单独列在 §9，不混进正文当事实。
>
> 用途：给同事讲 Agent 时的骨架图；也是给 PPT/图表模型的输入源。想配套看"每层不做会怎样"，
> 读 [`docs/agent-anatomy-talk.md`](./agent-anatomy-talk.md)（那份是讲稿，这份是底图）。

---

## 0. 先破一个名字坑

包名叫 `backend/app/langgraph_agent/`，**但仓里没有 LangGraph**：
[`runtime.py:2`](../backend/app/langgraph_agent/runtime.py) 模块头自述「AgentRuntime — 替代 LangGraph StateGraph +
astream_events + interrupt」，而 `backend/pyproject.toml` 与 `uv.lock` 里都没有 langgraph 依赖（扫描零命中）。

后果不是"名字不好听"：节点、边、路由、checkpoint 这些**图语义在这里全是手写代码**
（`SqliteCheckpointer` 已退役 — [`runtime.py:23-25`]）。所以看下面每张图时，"边"就是**函数调用**，
"路由"就是 **if**，"状态持久化"就是**事件流重放**。谁要是按 LangGraph 的心智模型来改这套代码，
会去找那张其实不存在的图。

---

## 1. 五层一图（总图）

```mermaid
flowchart TB
  subgraph L5["L5 进程与对外面"]
    ROLE["ROLE 角色闸<br/>desktop/backend/gateway"]
    API["FastAPI 路由面<br/>api_router 挂 24 只"]
  end

  subgraph L4["L4 归属与呈现（可重放投影）"]
    EV[("会话事件流 jsonl<br/>18 类事件 · 唯一事实源")]
    PRJ["transcript.Projector<br/>fold = 纯函数"]
    SSE["SSE 四车道帧<br/>process / content / thought / done"]
    NT[("notices.jsonl<br/>+ 分消费者游标")]
  end

  subgraph L3["L3 工具与副作用"]
    REG["tools/registry<br/>唯一执行口 + 唯一埋点口"]
    GATE["闸门族：路径边界 / 章节身份 / 标点 /<br/>采纳态 / 基线 / 循环守卫 / 能力包"]
    TOOL["30 只工具<br/>read12 mutate8 inspect6 search2 run1 interact1"]
  end

  subgraph L2["L2 上下文装配"]
    PR["prompt_registry<br/>6 份资产 · 11 个上下文段"]
    CAP["能力目录 L1/L2/L3<br/>三级披露"]
    CMP["message_compactor<br/>L1 滑出 / L2 压缩 / 交接 / 溢出"]
  end

  subgraph L1["L1 循环与会话地基"]
    RT["AgentRuntime.run<br/>后台跑 agent + 前台透传 SSE"]
    AN["agent_node<br/>手写 for 循环 上限 80 轮"]
    RC["AgentRunContext<br/>一次运行一份 · contextvar 捕获再恢复"]
    CXL["CancellationManager<br/>取消树 · 一会话多 task"]
  end

  subgraph L0["L0 事实源（作品盘上）"]
    WB[("world_bible 五份作者资产")]
    CH[("chapters.md + chapters.json 册面")]
    IDX[("indexes L1 / LN 派生可重建")]
    CFG[(".novelai/config/project.json 作品身份")]
  end

  API --> RT --> AN
  ROLE -.->|装载面| TOOL
  AN -->|每轮头| CMP
  AN -->|system 静态| PR
  PR --> CAP
  AN -->|tool_calls 并行 gather| REG
  REG --> GATE --> TOOL
  TOOL -->|读写| L0
  GATE -->|拒/降级| AN
  AN -->|assistant/message turn/end| EV
  REG -->|tool/call tool/result| EV
  TOOL -->|goal/change capability/change nonchapter/write| EV
  EV -->|落地即回调 sink| PRJ --> SSE --> API
  EV -->|context_messages 重放| RT
  L0 -->|providers 现读| PR
  NT -.->|下一轮注入| AN
  L0 -->|watch 2s 轮询| NT
  RC -.->|绑定 event_log / 队列 / 压缩态 / 守卫| AN
  CXL -.->|协作旗标 + task.cancel| AN
```

一句读法：**右边一圈是"说过什么"（事实源），左边一圈是"接下来该说什么"（装配），
中间一层是"做了什么、能不能做"（工具与闸门），最外是"谁有资格问"（角色与路由）。**

---

## 2. 逐层明细

### L1 循环与会话地基 —— 一层只干一件事：让"一轮"有始有终

| 模块 | 职责 | 产地 |
|---|---|---|
| `runtime.py` | 后台 task 跑 `agent_node`，前台 `while True` 消费 per-run SSE 队列 | `runtime.py:57` / `:152` / `:156-172` |
| `nodes/agent_node.py` | 主循环本体（唯一"节点"），一个 80 轮上限的 `for` | `agent_node.py:744` / `:892` |
| `run_context.py` | 一次运行的组件容器 + contextvar **先捕获外层再绑定、退出时逐条恢复**（嵌套委派成立的前提） | `run_context.py:105-266` / `:201-215` / `:247-263` |
| `cancellation_manager.py` | 取消注册表：**树**（父子令牌）、一会话可挂多个 Task | `cancellation_manager.py:36-42` / `:44-74` / `:107-138` |
| `state.py` | `AgentState = ephemeral / core / metrics` 三段 | `state.py:166-179` |

三条容易被误读的事实：

1. **状态不是记忆**。`agent_node` 返回的那份 `update_core(...)` 其实没人拿它当结论：
   runtime 只在它是异常时才动它（`runtime.py:142-150` 收进 `result_holder`、`:179-181` 只 `raise`，
   而 `:175-178` 原话是"正常完成时本层什么都不做：答案与本轮记账由 `agent_node` 写进事件流"）；
   子运行同样丢掉它，结论改读子的投影（`subagent.py:247-253` 原话「结论取自子的投影（唯一权威），
   不读 agent_node 的返回 dict」）。跨轮上下文唯一走事件流重放 — `runtime.py:115` → `event_log.py:1076-1106`。
2. **状态里有一批"只初始化、无生命周期"的字段**：`iteration`、`phase_intent` 全仓再无读写点，
   `awaiting_input` 只有 `runtime.py:111` 一处写，`ephemeral`/`metrics` 两块无下标读者
   （`state.py:230/238`、`:107-141`）。叙事追踪那 7 个字段已经整块删过一轮，理由留在
   `state.py:91-104` —— 那一族曾经教模型去读**没人写的东西**。
3. **终止条件有 7 种，而"预算用完"不在其中**：成本触顶只注入一次收尾指令然后
   `continue`（`agent_node.py:923-942`、`:921-922` 注释原话"两道都只是注入提示、不中断循环"）。
   真会停的是：`task_done`(`:1109`→`:1141`)、纯文本回答(`:1456-1459`)、取消(`:988/:1011/:1193`)、
   轮数耗尽(for-else `:1460`)、空转超限(`:1429-1441`)、截断超限(`:1404-1416`)、LLM 失败(`:1102-1103`)。

### L2 上下文装配 —— system 逐字静态，一切变化进 user turn

| 件 | 唯一产地 | 关键设计 |
|---|---|---|
| Prompt 资产（**6 份**：`agent.system` v3 + 5 只 capability） | `prompt_registry/registry.py:39/110`（扫 `prompts/**/*.json`，不是硬编码注册表） | frontmatter + 空行 + Jinja2 正文；**缺那个空行整份资产作废**（`registry.py:142-155`） |
| `agent.system` 渲染变量 | `agent_node.py:265-269` → `registry.py:356-364` | 实际只喂 `delegated` 旗标 + 能力目录/正文，**刻意不声明 `context_policy`**（`prompts/agent/agent_system.json:5-7`）：system 必须逐字静态才能命中 DeepSeek 前缀缓存 |
| 上下文段（**12 段**，见 §3 表） | `prompt_registry/providers/__init__.py:25-44`；挂载清单是**算出来的**：`registry.mounted_context_sections(active)`（`registry.py:200-222`，注释点名它就是为了堵"注册了没人挂"） | 谁挂哪几段由 capability frontmatter 的 `context_sections` 声明（`chapter-dialogue.json:19-23`） |
| 能力目录预算 | `capabilities.py:74-77`（`CATALOG_WINDOW_RATIO = 0.01` = 窗口的 1%）、`:69-72`（单条 trigger 帽 250 字） | 超预算**直接抛**，不是裁掉 |
| 工具说明 | `Tool.description` 一处，经 `tool_schemas.py:14-45` 随 `tools` 数组递达，签名含 Skill 启用集以保证前缀字节稳定 | 纪律原文在 `capabilities.py:24-26`：system 里只留"什么时候走哪条能力"，**不再抄一份工具清单** |
| 压缩四阶 | `message_compactor.py:410`（三阶）/`:601-645`（溢出后强制压缩） | L2 状态与交接文本**只活在 contextvar，不落盘**（`:358-403`）；唯一落盘的压缩副产物是工具全文溢出文件 |

### L3 工具与副作用 —— 一个执行口，一串闸门，两类通道

| 事实 | 数字/位置 | 一句话 |
|---|---|---|
| 工具总数 **30**（本机 `auto_load_tools()` 实跑 = 注册表 30） | `tools/loader.py:117-179` | 分类：read **12** / mutate **8** / inspect **6** / search **2** / run **1** / interact **1** |
| 只读豁免重复守卫的判据 | `loop_guard.py:36-56`（`:56` 是判据行） | `category ∈ {READ, INSPECT, SEARCH}` **且** `risk_level == LOW` 双条同时成立 → 20 只豁免、10 只进闸 |
| 声明了 `approval_required` 的只有 **1** 只：`web_fetch` | `web_tools.py:198` | 而它的语义是**审计放行**：记一条 `logger.warning` 就过（`registry.py:110-115`），`registry.py:98-100` 自陈"真停下来等人确认"的 SSE 往返通道尚未落地 |
| 风险声明：1 只 HIGH（`spawn_subagent`）+ 5 只 MEDIUM（`write_file`/`edit_file`/`json_edit`/`edit_world_bible`/`submit_job`） | `base.py:205` 默认 LOW | **写盘能力不在字段里，在各工具自己的落盘代码里**（没有 `is_write` 布尔位） |
| 埋点收口 | `registry.py:281`（`tool/call` 派发**前**）、`:297`（`tool/result` 唯一出口） | `registry.py:424-427` 明令**不要在 `_run_pipeline` 里补埋点**（历史上重复埋点导致"卡死的调用零痕迹"） |
| 两套通道不许混 | 进程内 EventBus `events/bus.py:11-20` vs 会话事件流 `event_log.py` | `tools/post-execute` 与 `tools/executed` **今天零注册方/零监听器**（见 §9） |
| 结果收口 | `message_compactor.py:754-806`、`TOOL_RESULT_INLINE_CHARS = 20000`（`:661`） | 全文溢到 `.novelai/tool_outputs/`（保留 40 份 `:669`、单份上限 2MB `:671`）；`read_file` **一律不溢**（`:665`，否则造出 `read → spill → read` 循环） |

### L4 归属与呈现 —— UI 是事件流的可重放投影

| 件 | 事实 | 产地 |
|---|---|---|
| 事件类型 **18 种**（本机实读数） | `session/created`、`session/end-seed`、`session/title`、`turn/start`、`turn/end`、`turn/voided`、`user/message`、`assistant/message`、`assistant/attempt`、`llm/request`、`llm/response`、`tool/call`、`tool/result`、`goal/change`、`capability/change`、`notice`、`subagent/spawn`、`nonchapter/write` | `event_log.py:58-101` |
| 谁是产生者谁写自己那类 | `user/message`=传输层、`assistant/message`=`agent_node`、`llm/*`=LLM 层、`tool/*`=注册表 | `event_log.py:9-16` |
| 实时与回放**同一条折叠** | 写盘后回调 sink → `Projector.feed` → `process` 帧；`GET /transcript` 用同一个 `fold` | `event_log.py:329-351` → `sse/service.py:233-286` → `transcript.py:999-1014` |
| 帧只有四类 | `process`（三条车道的节点增量）/ `content`、`thought`（**预览不是事实**，落地时同 node_id 覆盖）/ `done` | `sse/schema.py:25-30`、`:8-10` |
| 立身原则 | 「凡后端已知的绝不让模型（或任何一层）转述」 | 原文 `sse/schema.py:37-39`；落地三处：`transcript.py:73-75/494-503`、`push_notice` 走一等事件 `event_log.py:85-88`、错误不伪装成正文 `sse/service.py:289-298` |
| 崩溃修复只合成两类 closer | 未配对 `tool/call` 补 `synthesized=True` 的失败 result；未闭合轮补 `turn/end(interrupted)`；**只在没有活写入方时**（判据来自取消树，不用 mtime 猜） | `event_log.py:902-975` / `:1340-1355` |
| 撤回不是删除 | `turn/voided` 是 append-only 新事实："让模型忘掉那一轮的内容，让作者记得它存在过" | `event_log.py:63-71`、`context_messages()` 与 `conversation()` 两个视图 `:1047-1106` |
| 两套 notices 不是一回事 | `notices.jsonl` 给**模型**（项目级、带分消费者游标），`notice` 事件给**作者**（会话流一等事件） | 原文点名 `event_log.py:85-88`；游标 `notices.py:140-161` |

### L5 进程与对外面 —— 四个互斥面在一处收口

角色由 `AINOVEL_ROLE` 决定（默认 desktop，非法值**抛错不静默退回** — `core/settings.py:188-203`）：

| 面 | desktop/backend | gateway |
|---|---|---|
| 路由 | 全量 `api_router@/api`（`main.py:145-156`；**24 只** `include_router` 见 `api/router.py:25-79`）+ 设备授权页 | **白名单**：今天只有 `inference@/inference`（循环挂载在 `router.py:98-117`） |
| 工具 | `auto_load_tools()` 装 30 只，装不上**直接打断启动**（`main.py:309-312`） | **一个都不装**（`main.py:159-165/326-327`） |
| 凭据 | 只读用户 BYOK，缺则 `MissingModelKey`（`core/model_config.py`） | 读平台厂商 key（`llm_config.resolve_wire_config` 一处分支，`llm_config.py:26-53`） |
| 鉴权 | 开发态"存在即信任"可用 | gateway + development **拒绝启动**（`main.py:168-177`：那进程持平台 key） |

启动期还有一条能力面对账：提示词声明的工具 ↔ 注册表装载的工具，**幽灵与孤儿都拦启动**
（`capabilities.py:179-213`，调用点 `main.py:319-325` 不套 try）。它存在的理由是实测：189 条请求里
129 条带某工具、实际调用 0 次（`capabilities.py:28-36`）。

---

## 3. 上下文装配的字节顺序（喂给模型的那一份）

```mermaid
flowchart LR
  S["system<br/>逐字静态：agent.system v3<br/>+ 能力目录 L1"] --> H["history 标签"] --> HH["跨轮历史<br/>事件流重放 + 摘要前插"]
  HH --> DC["## 当前上下文<br/>12 段动态"]
  DC --> A["你最近一次回复锚点<br/>截 1200 字"]
  A --> U["🔴 当前指令"]
```

产地：`app/llm/prompt_cache_utils.py:30`（`build_messages_for_deepseek`）、`:95`（`## 当前上下文`）、
`:117`（`## 你最近一次回复`锚点）；组装入口 `agent_node.py:827-834`。

11 个段各自问谁（**段是算出来的，不是手写清单**）：

| 段 | 来源 | 读的事实源 |
|---|---|---|
| `current_time` | `providers/builtin.py:246-274` | `core/clock.py`（注释明写"每轮都在变 ⇒ 绝不进 system"） |
| `chapter_context` | `builtin.py:277-308` | `chapter_utils.list_chapters()` |
| `story_so_far` | `builtin.py:432-479` | LN 分层摘要树 `LnIndexStore`（树没建好 ⇒ 整段静默缺席，不演成"没有剧情"） |
| `character_state` | `builtin.py:311-383` | **账本投影** `story_state.get_state()` ∩ 最近 2 章 L1 的 Person 节点 |
| `recent_summaries` | `builtin.py:482-534` | L1 索引（截 600 字并**如实报"全文取 extract_chapter_l1"**） |
| `outline_context` | `builtin.py:537-567` | **只问 `outline_view`**（`:539-553` 记着旧写法自己 `json.loads` 三层树、对 6 卷书渲染出 0 字符的事故） |
| `current_context` | `builtin.py:570-604` | `state.core.novel_context.current_chapter` → 章正文 |
| `quality_debt` | `builtin.py:607-624` | `services/quality/debt.py:113` 按**现稿**重算 |
| `style_baseline` | `builtin.py:627-645` | `services/style/baseline.py:347` |
| `index_coverage` | `builtin.py:648-705` | `l1_coverage` + `understanding.get_coverage`（无缺口零 token） |
| `foundation` | `builtin.py:84-243` | `world_bible/readiness.read_foundations`（四态 `absent/unreadable/empty/filled`） |

另有三处注入**不在 `agent_node.py`**，看图时容易漏：

- **craft 装载提醒**挂在写正文的工具回执尾部：`file_tools.py:635-660` → `services/craft/loading.py:198-233`
  （只数 `rules/` 那 **3** 份，`refs/` 那 **12** 份**系统不数**并被如实告知 —
  `prompts/capabilities/chapter-dialogue.json:83-96`；界不出"本轮"就**闭嘴**：`loading.py:216-219`）。
- **拒绝账 / 未处置改动**挂在"读这一章"的结果后面：`file_tools.py:1025-1028` →
  `chapter_proposal.py:975-1002` 与 `:1036-1076`。
- **📌 notices**（作者退回改动的 `op="rejected"` 是它唯一现役生产者之一）：`agent_node.py:171-189` → `notices.py:111/140/164`。

---

## 4. 一次工具调用要穿过的管线（副作用闸门）

```mermaid
flowchart TB
  A["模型给 tool_calls"] --> B["同轮 asyncio.gather 并行派发<br/>call_id 用模型铸的那枚"]
  B --> C["registry.execute"]
  C --> D1["埋 tool/call（真跑之前）"]
  D1 --> D2{"参数解析成 dict?"}
  D2 -->|否| X1["fail INVALID_INPUT<br/>call/result 照记"]
  D2 -->|是| D3{"找得到工具?"}
  D3 -->|否| X2["fail NOT_FOUND + 贴可用清单"]
  D3 -->|是| D4{"能力包启用?"}
  D4 -->|否| X3["fail PERMISSION_DENIED"]
  D4 -->|是| D5{"参数校验"}
  D5 -->|不过| X4["fail INVALID_INPUT + 实际收到的参数"]
  D5 -->|过| D6{"重复守卫<br/>同签名第 3 次"}
  D6 -->|命中且非只读| X5["fail CONFLICT"]
  D6 -->|放行| D7["pre-execute 钩子<br/>审批策略 = 审计放行"]
  D7 --> D8{"写盘闸门族<br/>见下表"}
  D8 -->|拒| X6["AdoptionRejected / BaselineUnavailable /<br/>PunctuationOnlyRefusal / 身份闸门"]
  D8 -->|过| E["工具本体：先留底再落盘"]
  E --> F["写后记账：同批改动挂账 + 章节登记 + L1 刷新"]
  F --> G["post-execute 瀑布（今天零注册方）"]
  G --> H["埋 tool/result（唯一出口）"]
  H --> I["bound_tool_result：inline 20000 字内<br/>超了溢到 tool_outputs 并给续读路径"]
  I --> J["回执进消息链 + ⚠️reflection 若失败"]
```

写盘闸门族（**顺序即防线**，全部在任何副作用之前）：

| 闸门 | 拦什么 | 拦下时对模型/作者说什么 | 产地 |
|---|---|---|---|
| 路径越界 | 落在项目目录外 | `ValueError → INVALID_INPUT` | `file_tools.py:460-475` |
| 写边界（三支） | ①`refs/rules` 只读 ②派生层/身份表 ③作者地基五份 JSON | 每支各点名**替代动作**（如"走条目级 `edit_world_bible` + `action=propose`"） | `file_tools.py:482-517/568-583`，入口 `:608-633` |
| 章节身份 | 名字像章却认不出编号 / 凭空写未登记编号 / 给已登记编号另开第二个文件 | 三条 ValueError 各堵一类静默失效，都指下一步 | `file_tools.py:67-126`，调用 `:1162`/`:1536` |
| 标点 | 整次改动只是在换标点形状 | 交给编辑器里那个确定性动作；判在**留底之前**（不多出快照） | `file_tools.py:259-296` |
| 采纳态 | agent 经通用写盘口把未打标条目写成已采纳 | `AdoptionRejected("未改动 …")`；三个口子共用一条判据 | `file_tools.py:204-224` |
| 基线不可用 | 覆盖前那一份存不下来 | "作者的原稿只有一次，不能在没有退路时被整份盖掉" | `file_tools.py:173-201` |
| 循环守卫 / 能力包 | 同签名第 3 次 / 被禁能力包 | `CONFLICT` / `PERMISSION_DENIED` | `registry.py:379-390` / `:359-369` |

关键取舍（2026-11-10 翻过一次面，别按旧注释理解）：**正文写入当场落盘**，
写后记改动账供作者逐处"收下/退回原文"，而不是先憋着不落盘（`file_tools.py:340-393`、
测试 `test_chapter_review_gate.py:1-18`）；且**记账失败绝不推翻已经成功的写入**（`file_tools.py:368-370/392-393`）。

---

## 5. 事件流 → 投影 → 界面（一条路径，两个端点）

```mermaid
flowchart LR
  subgraph W["谁往流里写"]
    W1["传输层 user/message"]
    W2["agent_node assistant/message · turn/end"]
    W3["registry tool/call · tool/result"]
    W4["llm/base llm/request · llm/response"]
    W5["工具本体 goal/change · capability/change · nonchapter/write · subagent/spawn"]
  end
  W1 & W2 & W3 & W4 & W5 --> J[("session_id.jsonl<br/>append-only")]
  J -->|每条落地即回调| P["Projector.feed<br/>纯函数 · 不抛错 · 状态派生"]
  P --> Q["per-run 队列<br/>TurnPatch"]
  Q --> R["runtime 前台 yield"] --> SSE["SSE: process / content / thought / done"]
  J -->|全量 fold| T["GET /transcript<br/>同一套字段清单"]
  T -.->|双路等值是对账对象| SSE
  J -->|context_messages 剔作废轮| U["下一轮的模型上下文"]
  J -->|conversation 不剔| V["作者看的历史"]
```

三条纪律（`transcript.py:12-26`）：折叠是**纯函数**、状态是**派生量不落字段**、
配对**只认 `call_id`**（"按名字配最早那条"的旁路已删 — `event_log.py:948-952`）。
配对失败的三种下落都留痕、宁缺勿猜：`missing_call_id`、`duplicate_call_id`、`unpaired_result`
（`transcript.py:411-482`）。

---

## 6. 并发与粒度（同一进程两个运行会不会打架）

| 粒度 | 有什么 | 为什么在这一层 |
|---|---|---|
| 进程级单例 | AgentRuntime `runtime.py:204-212`、CancellationManager `cancellation_manager.py:266-280`、ToolRegistry `registry.py:447-455`、TokenTracker `token_tracker.py:134-149`、会话锁表 `api/locks.py:33-34`、Schema 缓存 `tool_schemas.py:50` | 与"哪一次运行"无关的东西才许在这层 |
| 一次运行 | `AgentRunContext`：事件日志、循环守卫、SSE 队列、压缩态（`run_context.py:127-138`，懒建 `:142-178`） | N20 那一刀就是把 5 处东西从进程级挪到这层（`ARCHITECTURE.md` 的 N20 行） |
| contextvar | `_current_run_context`、`_current_event_log`、`_guard_ctx`、`_current_sse_queue`、`_current_compactor_state`、`_current_session_id`、`_current_call_id` | 并发 Task 各看自己那一格；**必须"捕获外层再恢复"**（`run_context.py:201-215/247-263`），否则子运行退出会把父的绑置成 `None` |
| turn-local | `MessageStore` 每次新建（`agent_node.py:855`、`message_store.py:13`）、各种计数器（`agent_node.py:770-781/869-875`） | 不许跨轮活 |

取消有**两条通道，语义不同**（`ARCHITECTURE` 里 N20 的收尾）：
应用层协作旗标（`agent_node.py:988/1011-1022/1193-1199`，会保住已流出的半段正文、
状态记 `interrupted` 而不是 `completed`）与传输层硬停（`task.cancel()` + `runtime.py:193-196`）。

会话临界区：一把 per-session `asyncio.Lock` 罩住"写 user → 跑 agent → 写 assistant"整段
（`ws_agent.py:196-204`，释放在 `:309-310`；user 消息**刻意在拿到锁之后**才落库，避免假顺序）。

---

## 7. 盘上落点地图（谁写、谁读、是不是事实源）

```
{作品根}/.novelai/
├── config/project.json        作品身份与元数据      事实源 · 新鲜度比字节不比 mtime（project_context.py:32-38/530-548）
├── agent/
│   ├── events/{session}.jsonl 会话事件流            唯一事实源 · 写口会跑崩溃修复，只读口不修（event_log.py:1451-1516）
│   ├── notices.jsonl           给模型的项目变化      事实源（append-only）
│   ├── notices_cursor.json     分消费者水位          派生
│   ├── jobs/*.json             后台任务状态          派生
│   └── skills.json             能力包启用集          配置（执行侧门禁 registry.py:359-369）
├── tool_outputs/               超长工具结果全文      派生缓存（40 份 / 2MB 上限）
├── indexes/l1_index/*.json     章级 L1 + 账本区块    派生可重建（写侧防线拒编辑 file_tools.py:541/613）
├── indexes/ln_index/           分层摘要树            派生可重建
├── world_bible/*.json          五份作者资产          事实源（射程判据唯一产地 assets.py:118）
├── world_bible/.history/       覆盖前基线            事实源的一部分
├── chapter_versions/           章节版本快照          事实源（diff 是派生量不落盘）
├── chapters.json               册面（顺序与标题）    事实源，可由磁盘对账重建
├── proposals/                  未生效改动 + 拒台账   唯一承载
└── tracking/*.md               agent 自己的四份流水  派生状态文件（删章只标注不删行）
```

权威收口两条：
- **路径**：`StorageConfig` 是 `.novelai/` 内所有定位器的唯一产地，且"每个 getter 必须有消费者"
  是它自己的封条（`storage_config.py:6-16`，v4.0 撤掉七个"只在文档里存在过"的落点）；
- **当前作品**：`run_context.current_project_path()` —— **运行内取运行、运行外取全局**
  （`run_context.py:53-68`）。写错目录无法事后纠正，所以消息落点不认"界面上开着哪本书"。

⚠️ 但**"只剩一处"还没做到**：`…/agent/events` 今天仍有四处手工拼法
（`ws_agent_sessions.py:43-48/267-268`、`project_context.py:439`、`decisions.py:326`），
产地注释 `event_log.py:1396-1410` 自己登记了这笔账。这条留给后续，别当成已收口。

---

## 8. 帽与阈值总表（改之前先读它管的到底是什么）

| 常量 | 值 | 产地 | 它真正拦的 |
|---|---|---|---|
| `MAX_TOOL_ROUNDS` | 80 | `agent_node.py:45` | 一轮里的工具轮数；耗尽走 for-else 兜底总结（`:1460`） |
| `COST_BUDGET_RMB` / `COST_WARN_RATIO` | 3.0 / 0.8 | `agent_node.py:58-59` | **只注入提示，不中断**（`:921-922`） |
| `NO_PROGRESS_LIMIT` / `TRUNCATION_RETRY_LIMIT` / `MAX_OVERFLOW_RECOVERIES` | 2 / 2 / 1 | `agent_node.py:81/92/77` | 空转、连续截断、溢出恢复次数 |
| `DUPLICATE_CALL_THRESHOLD` | 3 | `loop_guard.py:27` | 同签名第三次"重复应用同一改动" |
| `L1_TOKEN_RATIO` / `HANDOFF_TOKEN_RATIO` / `COMPRESSED_STATE_MAX_CHARS` | 0.8 / 0.85 / 800 | `message_compactor.py:37-41` | 交接**只看压力不看轮数**（`:469-472` 记着旧条件让它从未触发） |
| `TOOL_RESULT_INLINE_CHARS` | 20000 | `message_compactor.py:661` | inline 预算（旧常量 4000 从未生效，理由 `:652-660`） |
| `AGENT_MAX_OUTPUT_TOKENS` | 64000（取 `min(64K, 模型上限)`） | `token_budget.py:34-39` | 单轮输出帽 |
| `MAX_DELEGATION_DEPTH` | 3 | `event_log.py:111` | 委派深度闸（成环/超深抛错） |
| `CATALOG_WINDOW_RATIO` / `TRIGGER_MAX_CHARS` | 0.01 / 250 | `capabilities.py:77/69-72` | 能力目录占窗口 1%，超预算**抛**不裁 |
| 会话锁 | per-session | `api/locks.py:33-34` | 一轮的读写临界区 |
| LLM 超时 | `min(max_tokens/1000*20, 600)` s | `llm/deepseek.py:320-321` | **主循环没有整体 wall-clock 超时**（`runtime.py:166-172` 那个 0.2 只是队列轮询） |
| 委派时间闸 | 600 s | `subagent.py:37/216-220` | 超时就 cancel 并记 `timeout` |

---

## 9. 已知缺口与"我没能确证"清单（这一节不许删）

图上每个格子都有产地，但这几处是**代码事实清楚的空白**，讲架构时应当一起讲：

1. **审批不是真拦**。`approval_required` 只有一个读取方，行为是 warning 放行
   （`registry.py:110-115`）；缺的是 SSE→确认→回执那条往返通道（`registry.py:98-100` 自陈）。
   → 任何"高风险动作会弹确认"的图注都是**假的**，包括画错了的产品承诺。
2. **`ToolCategory` 的 docstring 说它"控制并发与审批策略"**（`base.py:33`），但 `langgraph_agent/`
   下 grep `ToolCategory.` **零命中** —— 今天 category 的真实执行者只有循环守卫的豁免判据
   （`loop_guard.py:56`）与注册表分类索引（`registry.py:211-215`）。**并发并不按 category 分派。**
3. **`tools/post-execute`（waterfall）与 `tools/executed`（emit）零注册方/零监听器**
   （`registry.py:169-185/429-434`、`bus.py:8` 注释里的"watch/notice 预留"未兑现）。
4. **`context_policy` 这套机制没有现役消费者**：`prompts/` 全目录里唯一提到它的地方是
   `agent_system.json:7` 的一句散文，因此 `dropped_sections` 那条"如实报出丢弃段"的路径**今天走不到**
   （`registry.py:331-338`）。
5. **L1 能力目录不过滤"能力包已禁用"**（`capabilities.py:52-57`）：`tools` 数组会裁，
   目录里那句"用到：xxx"不跟着裁。今天因为 `skills.py` 没有界面入口而是死路。
6. **`skills.py:121-135` 类型标注是 `Set[str]` 却有两处 `return None`**，而 `None` 在下游表示"全启用"。
   运行时后果我没有验证（这是静态事实，不是推测出来的 bug）。
7. **`scan_market`、`reverse_import` 的落盘没有走通用写盘闸门**（`scan_market_tool.py:346-347`、
   `reverse_import_tool.py:110` 是直接 `write_text`）。准确说法是"我没找到闸门调用"，不是"我证明它没有"。
8. **作者决策分析（`compute_author_decisions`）在运行期没有消费者**，只有脚本与测试
   —— 若你以为"作者决策表"被注入 prompt，它没有；进上下文的现役通道只有 notices 那一条。
9. **大纲 `outline.json` 上并存两条读路**（`outline_view.read_outline_view` 直接 `json.loads`；
   `readiness.read_foundations` 经 pydantic 模型）。两者对 `parsable=False` 的表达不一致
   （一个报 `missing_cells`，一个报 `unreadable`），**我没有逐项比对**。
10. **交接（handoff）在真实流量里有没有触发过，没有运行时凭据**；
    `history`/`transcript` 名义只读却可能触发崩溃修复合成事件（走的是写口 `open_session_event_log`）。
11. 前端四车道消费细节（`transcriptStore.ts`）与 DB 遗留 ORM 表（`models/__init__.py` 的
    `Outline/Volume/Chapter/WorkWorldBuilding`）与文件态的权威关系，本轮**未追**。

---

## 附录：这些数字怎么复现

```bash
cd backend && USER_DATA_DIR=/tmp/probe-arch .venv/bin/python - <<'PY'
from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry
import collections
auto_load_tools()
t = get_tool_registry().list_tools()
print(len(t), collections.Counter(x.category.value for x in t))
print([x.name for x in t if x.approval_required])
from app.langgraph_agent import event_log as el
print(len([v for k, v in vars(el.EventType).items() if isinstance(v, str) and "/" in v]))
from app.prompt_registry import get_prompt_registry
from app.prompt_registry.providers import BUILTIN_SECTIONS
print(len(get_prompt_registry().list_assets()), len(BUILTIN_SECTIONS))
PY
```

本机读数（2026-11-17）：工具 30（read 12 / mutate 8 / inspect 6 / search 2 / run 1 / interact 1）、
`approval_required` = `[web_fetch]`、事件类型 18、prompt 资产 6、上下文段 11、`rules/` 3 份、`refs/` 12 份。

> 注意：这些数**会变**，而且它们不是判据。真正钉着"注册表 ↔ 呈现表 ↔ 能力面"三张名单不漂开的是
> `tests/test_tool_presentation.py:22-32` 与 `capabilities.py:179-213`（启动期对账，幽灵/孤儿都拦）。
