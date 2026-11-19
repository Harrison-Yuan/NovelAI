# 会话过程投影（Transcript Projection）—— 设计文档

> **状态**：待审。本文是一次重构的规格，不是渐进改造的路线图。
> **对齐对象**：`deepseek-harness/`（证据 commit `d347e70390`）。
> **关联**：R1 事件溯源的约束定义见 [harness-alignment.md](./harness-alignment.md)；
> 缺口登记见 [`ARCHITECTURE.md` §8.2](../ARCHITECTURE.md)（本文落地后新增 N21）。

---

## 0. 结论先行

**要解决的问题**：让作者实时看到 agent「干了什么 / 接下来干什么 / 最终结论是什么」。
现状把这三件事混成了一个靠 `rfind("阶段结论")` 抓出来的散文字段，实测命中率 **33.9%**
（62 轮里 21 轮，§1.0），所以呈现必然不符合预期 —— **不是提示词没写好，是通道选错了**。

**主干设计**：拆成**四条各归其位的车道**（§4.2），模型只被授权其中一条 ——

| 车道 | 回答 | 生产方 |
|---|---|---|
| `done` | 干了什么 | **后端**从 `tool/call`+`tool/result` 合成，模型不参与叙述 ⇒ 100% 覆盖 |
| `now` | 正在干什么 | 后端派生（有 `tool/call` 无对应 `tool/result`） |
| `next` | 接下来干什么 | 模型经**既有** `update_goal` 工具结构化声明（§6.5，不新造机制） |
| `answer` | 最终结论 | 模型正文 |

支撑原则：**凡是后端已经知道的，绝不让模型转述**（§4.2）—— 转述必然造出第二套账，
而 R1 已经记了一套；两者冲突时整个面板可信度归零。

**架构方向**：采纳 harness 的纪律「UI 是事件流的可重放投影」，但把**折叠权威放在后端**
（Python 模块 `transcript.py`），这是对 harness 的唯一主动偏离（理由与代价见 §3.3）。
前端降级为「按 id 合并 + 渲染」，不再有第二份折叠逻辑。

**为什么这不是打补丁**：现状的病根不是"SSE 字段太少"，而是**过程被记录了两次、
全仓有三份折叠**（§2.1）。加字段只会让第 4 份折叠出现。本方案删除冗余表示、
把过程升格为一等事件、并只留一个折叠出口。

**两处主动不做**：不在 transcript 支持多候选答复（会污染跨轮上下文，§4.4）；
不强制模型每轮汇报 progress（会逼它编数，§6.5）。

**两条前置修正**：① 我此前把 `reasoning_steps` 整块判为"纯冗余"，**部分错了** ——
`thought` 全文在别处不存在，直接删会销毁它（§2.2）。② 我此前把 P4 归因为"并发导致错配"，
机理错了 —— 不需要并发就已经全错（§2.4）。本文以修正后的结论为准。

---

## 1. 现象清单（已逐条核实，附行号）

### 1.0 实测基线（盘上真实会话，探针跑完已删）

样本：`~/.novelai/projects/《吞噬星空》/.novelai/agent/events/*.jsonl`，4 个会话文件，
数据时间范围 2026-08-18 → 08-31，24 个 turn / 62 个工具轮 / 87 次工具调用。

| 指标 | 实测值 | 意义 |
|---|---|---|
| 【阶段结论】命中率 | **21 / 62 = 33.9%** | 三分之二的工具轮这一栏是空的，前端退化成 `→ tool_name`。**这是"设计不符合预期"的量化证据**，也是 §4.2 拆车道的直接依据 |
| 标记段长度 | 中位 58 / 最大 123 字符 | 命中时也很短，信息量有限 |
| `update_goal` 使用率 | **3 次 / 24 turn ≈ 12%** | `next` 车道存在但基本没走 —— 因为它 SSE 不推、前端不渲染，模型得不到反馈（§9 定案要接通它） |
| 每轮并行工具数分布 | `{1:43, 2:13, 3:6}` → **31% 的轮次是多工具并发** | `callId` 是真需求不是优雅性；P4 的影响面比静态阅读估的大 |
| `reasoning_chars` 非零的 `llm/response` | **0 / 79** | 该批数据**早于 thinking 模式**（同期 `usage.prompt_tokens>0` 仅 8%，与 §8.2 记录的"usage 全 0"旧缺陷吻合）。**因此 reasoning 全文体积无法从现存数据推得**，§6.3 的阈值必须实现后实测再定，不能拍 |

**基线用途**：§10 的回归验证以这三组数字为对照 —— 重构后 `next` 车道使用率必须显著高于
12%，且"干了什么"车道必须做到 **100% 覆盖**（它来自事件流，不依赖模型配合，
这正是 §4.2 那条原则的直接收益）。

### 1.1 缺陷清单

| # | 现象 | 证据 |
|---|---|---|
| P1 | 同一轮工具调用在 jsonl 里有两种表示 | `tool/call`+`tool/result`（[registry.py#L311-318](file:///Users/bq_yuan/myDocument/novel/backend/app/tools/registry.py#L311-L318)）与 `assistant/message.reasoning_steps[].actions`（[ws_agent.py#L277-280](file:///Users/bq_yuan/myDocument/novel/backend/app/api/endpoints/ws_agent.py#L277-L280)） |
| P2 | 刷新前后思维链结构不同 | 前端 `round ?? 0`（[useChatStream.ts#L66](file:///Users/bq_yuan/myDocument/novel/frontend-electron/src/hooks/useChatStream.ts#L66)）vs 落盘 `round or 1`（[ws_agent.py#L263](file:///Users/bq_yuan/myDocument/novel/backend/app/api/endpoints/ws_agent.py#L263)） |
| P3 | 系统提示顶到整条链最前 | **15 处** `push_content` 不带 round 且正文非空（agent_node.py L635/660/865/879/891/1012/1030/1220/1225/1299/1323/1406/1442/1448/1452），而 [AgentMessageCard.tsx#L27](file:///Users/bq_yuan/myDocument/novel/frontend-electron/src/components/agent/AgentMessageCard.tsx#L27) 按 round 升序排。另有 2 处 roundless 但正文为空（L420/L463 纯 actions 推送），被前端 `if (contentEvent.content)` 挡住不建卡 |
| P4 | `trajectory()` 的配对**今天是错的**（已实跑复现） | [event_log.py#L602](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L602) 与 [#L578](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L578) 都写 `next((c for s,c in sorted(...) if s < e["seq"]), {})` —— `next()` 取的是**第一个**满足条件者，即"最早的前序事件"，不是注释暗示的"最近的"，且**匹配后不消费**。实测三轮 `request/response` 交替：`RESP_2`、`RESP_3` 全部配到 `REQ_1`；两个 `tool/result` 全部认领第一个 `tool/call` 的参数 |
| P5 | 卡死/被取消的工具零痕迹 | `record_tool_call` 写在 `await tool.execute()` **之后**（registry.py L284 → L311） |
| P6 | UI 只看到工具结果第 1 行 100 字，日志里有 4000 字 | `_format_result_summary`（agent_node.py L285-293）vs `_TOOL_RESULT_MAX = 4000` |
| P7 | 工具入参白名单只有 4 键 | agent_node.py L1241-1242 / L1251-1252：`("file_path","question","query","chapter_id")`；`content`/`pattern`/`edits` 永不出后端 |
| P8 | 错误伪装成正文 | [schema.py#L148-160](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/sse/schema.py#L148-L160) `error()` 返回 `type="content"`；前端无 error 分支 |
| P9 | 取消时已流出的正文无标记、可能被丢 | 无 `interrupted` 概念；`DONE` 用插入序猜末轮（useChatStream.ts L267-276） |
| P10 | 8 个组件零 importer | `ExecutionStepsViewer` `TaskList` `ProgressBar` `FileReadIndicator` `ResultCard`/`ResultModal` `OperationHistoryPanel` `PreviewDialog` `sse.store.ts` —— `ResultCard` 依赖的 `inline_results` 后端已产出、前端从不渲染。**结果（步 8）**：除 `PreviewDialog`（提案预览在用）之外全部删除，能力搬进 `AgentTurnCard`；`inline_results` 那条链连后端一起删（`ResultMaterializer.materialize()` 零写入方，两个只读端点永远返回空） |
| P11 | 局部数据从不声明"这是局部" | summary 无 `truncated`/`total`；`_clip` 的省略标记只在日志里 |
| P12 | `logs` 实时恒空、刷新后才有值 | [useChatStream.ts](file:///Users/bq_yuan/myDocument/novel/frontend-electron/src/hooks/useChatStream.ts) 只在 L58/105/127 把 `logs` 初始化成 `[]`，从不写入；后端只在保存时折（ws_agent.py L293-299）。dev 面板 [ToolTimeline.tsx#L119-128](file:///Users/bq_yuan/myDocument/novel/frontend-electron/src/components/agent/ToolTimeline.tsx#L119-L128) 确实渲染它，但每条再截 80 字 |
| P13 | 工具**没跑起来**的五条路径整条零事件 | 埋点写在 `result = await tool.execute(...)` 之后，于是"工具不存在 / 参数校验失败 / 重复调用拦截 / 被 pre-execute 策略拒绝 / 本体抛异常"五条提前返回**一条都不产生**；`tool_runner.execute_tool` 自己在更外面又拦两道（不存在、能力包禁用），也在埋点之外。作者的 agent 反复撞墙而面板显示"这一轮什么都没干" |

**共同根因**：过程没有唯一权威表示，因此每个够得着数据的消费面各自折一份。
现在**同时存在三份折叠**：① Python 保存期（`ws_agent.py` 的 `collected_events`）
② TS 实时期（`useChatStream.handleSSEEvent`）③ Python 分析期（`event_log.trajectory()`）。
P2/P3/P9/P12 都是必然结果，与谁写错无关 —— 三份代码不可能长期一致。

---

## 2. 根因分析

### 2.1 同一份文件里，过程被写了两次

```
events/{session}.jsonl
├─ tool/call     {name, arguments 全量}                       ← registry 边执行边写
├─ tool/result   {name, success, result≤4000, duration_ms, error}
├─ step/start|end {round}
├─ llm/request · llm/response
│
└─ assistant/message {content, metadata, logs,
                      reasoning_steps:[{round, thought, reply, conclusion,
                                        actions:[{name, summary≤100}]}]}   ← ws_agent 结束时折一遍
```

[record_chat_message](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L224-L233)
用 `**extra` 无约束地把任意键塞进事件 `data`，这就是第 2 份表示能进同一个文件的机制原因。

### 2.2 但 `reasoning_steps` 不是纯冗余（修正我此前的判断）

逐字段核对"这份数据在别处是否还存在"：

| 字段 | 别处有吗 | 结论 |
|---|---|---|
| `actions[].name/summary` | 有，且更好：`tool/call`+`tool/result` 有全量参数、4000 字结果、`duration_ms`、`success`、`error` | **真冗余，且是劣化副本** → 删 |
| `conclusion` | 半有：`llm/response.content` 存了该轮 content（含阶段结论），但**裁剪到 2000 字**（`_LLM_REQUEST_MSG_MAX`） | 需扩事件，不能只靠删 |
| `reply`（该轮可见正文） | 半有：同样落在 `llm/response.content`，同样裁剪 | 同上 |
| `thought`（推理全文） | **没有！** [event_log.py#L276-281](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L276-L281) 明确只记 `reasoning_chars` 长度不记全文，理由写在注释里："全文落进事件流会让 jsonl 每轮膨胀数万字符" | **`reasoning_steps.thought` 是思考全文唯一的持久副本** → 直接删等于销毁它 |

所以真实的处置是两件事，不是一件：
1. **删劣化副本**（`actions`）；
2. **把放错地方的唯一权威升格为一等事件**（`thought` / 每轮 `reply`）。

第 2 件是本方案里最重的一块，也是"不能打补丁"的具体理由：它必须新增持久事件类型，
并回答体积问题（§6.3）。

### 2.3 为什么这个洞至今没爆：只有人会看到错的

模型侧**已经是单一真相**：跨轮上下文走
[conversation_history()](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L477-L479)
从日志派生（[runtime.py#L121](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/runtime.py#L121)）。
双真相只存在于**展示侧**。所以模型看到的永远是对的，错的只呈现给人 —— 缺反馈回路，
因此能长期潜伏。这也说明修复不会触碰模型上下文，风险面比看起来小。

### 2.4 P4 今天无害，而这正是它最危险的地方

实跑确认 `trajectory()` 的配对错位只体现在 `llm_interactions[].input_messages` /
`tools_available` 两个字段上，而 `analyze_trajectory.py` **只读 `it["response"]`**
（来自 response 事件本身，正确），从不读 `input_messages`。所以：

- **Token 统计、工具步骤、最终结果 —— 都是对的**，脚本输出看起来完全正常；
- 唯一错的那两个字段**零消费者**，于是没有任何人会看到异常。

一个已经错了但因为没有读者而永不报错的函数，是本仓反复出现的同一类问题
（对比 `ARCHITECTURE.md` §8.2 的 N14：KuzuDB 的表"全为 0"却每次 init 报 ✅；
N8 的 `approval_required` 声明了零读取方）。

**它直接改变本文一处决策**：§7.2 原打算把 `trajectory()` "改写成 transcript 的薄适配"。
不能这么做 —— 把带错误配对的实现当基座，等于把 P4 移植进新权威，而且新权威一旦
真的被 UI 消费 `input_messages`，错配就从"无人看见"变成"用户看见"。
改为：**`transcript.py` 全新实现配对（靠 `callId`，见 §6.2），`trajectory()` 保留原状并
在其 docstring 里就地标注 P4**，等 `analyze_trajectory.py` 切到 transcript 后整函数删除。

顺带记一条反例纪律：`next(gen)` 配 `sorted()` + `< seq` 这个写法在本仓属于**已知陷阱**，
新增投影一律用 `callId` 显式配对或 `bisect` 取前驱，不得再用该句式。

> **实现时的更正（步 4 之后）。** 上面"trajectory 今天无害"的判断在 `tool/call` 移到
> 派发时刻之后**不再成立**：那份私有配对的前提是"call 与 result 一前一后紧挨着进流"，
> 而并发把前提拿掉了 —— 于是 `agent_steps[].tool_calls[].arguments` 从"偶尔错"变成
> "同轮多工具必错"，而 `analyze_trajectory.py` 的 `print_timeline` **确实读这一格**。
> 所以"不动它"这条决定作废，改成**不让它自己配对**：`agent_steps` 直接取
> `fold_session()` 的 done 车道（配对回到只有一份），`llm_interactions` 那半
> 因为投影不消费 `llm/request`，只能留在这里，改为"一条 response 认领它之前
> 最近一条尚未被认领的 request"（原写法取的是**最早**那条，第 2、3 次调用配的都是
> 第 1 次的消息链）。两句 `next(... sorted(...) if s < seq)` 从此在全仓消失，
> 并由 `test_trajectory_does_not_pair_tools_itself` 封住"别再自己扫 tool 事件"。
> 见 §10.13。

---

## 3. 与 harness 的对照

### 3.1 全盘接收

| 概念 | harness 位置 | 收它的理由 |
|---|---|---|
| 事件即传输：只转 `SessionEvent` 本体 + 一种瞬态 text delta | `conversation.zh.md:11,45` | 这是消灭双真相的**机制**，不是纪律。历史和实时供同一批数据，就只可能有一份折叠 |
| `callId` 铸造一次、贯穿 provider→日志→投影→DOM | `llm/types.ts:91-98`、`core/session/src/types.ts:319`、`records.ts:160-166` | P4 已经在并发下错配，不只是不优雅 |
| 状态派生不存字段：`running` = 缺 result 臂；耗时 = `time - callTime` | `chat-nodes.ts:118-129`、`StatsLine.tsx:58-60` | 少一个会漂移的字段 |
| 过程/答复一等边界 `TurnProcessSpec` | `contract/turn-process.ts`、`assistant-content.ts:9-14` | 我们现在靠"最后一条有 reply 的轮"猜答复，猜错就顶掉正文（P9） |
| `interrupted: true` + 合成 seq 冻结前缀 | `core/session/src/types.ts:294-297`、`assistant.ts:211-224` | 已流出的正文是用户资产 |
| `truncated` + `total` 强制随局部数据出现 | `presentation.ts:224-253` | UI 永不把局部画成全部 |
| 工具自声明呈现、`presentationMeta` 落盘一次 | `core/tools/src/index.ts:204-211` | 给模型的 `render` 是有损文本；卡片不该回头解析文本 |
| 折叠永不抛错；坏数据折成**可见的禁用行** | `projection.ts:139-156`、note `:117-126` | 我们 `except JSONDecodeError: continue`（event_log.py L450-451）是**静默隐去**。用户必须能区分"没有"和"坏了" |
| 哨兵值必须 JSON 可序列化（用 `null` 不用 `undefined`） | `projection-types.ts:58-63` | 真实 bug 类；我们 `exclude_none=True` 已踩在同一坑边上 |

### 3.2 明确不接收

| 不接收 | 它在防什么，我们为什么没有 |
|---|---|
| Remote / packed `follow`+`page` / `attemptId` / `rebaseline` / `abandonment` | 跨网络、服务端权威、客户端落后导致的竞态。我们同进程、本地回环、无版本偏斜 |
| Cordis 插件 + Slots 四分享 props + 动态半包加载 | 第三方扩展 GUI。我们无此需求 |
| `ProjectionDefinition` 的 host `StateMap` / client `wire` 双层受众表 | 防"内部状态误入 API 载荷"，服务于多消费平台。我们投影输出即 UI 输入，只有一层 |
| 列表取值三级阶梯 + projection cache + session-query corpus | "一次列表扫 N 个 child 整日志"的成本。我们单用户本地会话数很小 |
| 三件套 i18n 文档与文案门禁 | 中文单语言产品 |
| **并发子 agent 的交互答案**：每 child 独立会话 + 页头懒加载 ARIA 树 | 见 §4.1 —— 这是我们比它判断得更准的地方 |
| per-file 100% 覆盖门、keyless 快照、Playwright golden aria | 内容工具的迭代速度税负 |

### 3.3 装配位置：本文对 harness 的唯一主动偏离

harness 把 node 装配放在**客户端**（`packages/client/ui-conversation` + `ui-chat`），
Host 只投影横切聚合值。我们反道而行。

**选后端的理由**：我们只有一个 Electron 前端，没有"多端共享后端"这回事。放后端白拿三件事——
① `trajectory()`、调试面板、将来的 subagent 聚合读全部复用同一份；
② **投影可被 pytest 覆盖**，而现在的 TS reducer 是 0 覆盖，P2/P3 这类错位正是漏在那个空档里；
③ 前端 reducer 归零后，"刷新前后不一致"从"需要纪律维持"变成"结构上不可能"。

**为什么不选另一边（客户端，严格照搬 harness）**：那要求我们同时自建投影契约测试 +
双端类型码生成，才能保证 Python 写日志与 TS 读日志不漂移。为一个前端付这个成本不划算，
而 harness 付它是因为它确实有 CLI/Web/第三方多个消费面。

**代价（诚实记录）**：客户端失去本地二次组装自由度（虚拟化分桶、局部重排都要后端配合）；
投影逻辑跑在请求路径上，需要增量折叠而非每次全量重折（§7.3）。

---

## 4. 我们比 harness 判断得更准的地方，以及一处主动不做

### 4.1 过程可见取向：默认展开"依据"，而非收纳"日志"

harness 默认把过程折成一条 `N 次工具调用 · M 条消息 · K 个 subagent`
（`TurnProcessNodeView.tsx:13-40`）。这对 coding 对——中间步骤是噪声，产物即时可验证。

但 [harness-alignment.md 否决理由 1](./harness-alignment.md) 是我们自己写下的洞察：
*网文创作时中间步骤（读了哪段、为什么这么处理）**就是一致性依据***。作者看 AI 改稿，
真正要审的是"它凭什么这么写"。所以我们的默认视图应是**依据可见、可追责、可回查**，
而不是"收纳起来别烦我"。

具体差别落成三条呈现规则：
- 工具节点的**摘要**默认可见（不是只在 dev 模式），因为它就是"读了哪段"；
- 「干了什么 / 正在干什么 / 接下来干什么 / 结论」拆成**四条独立车道**（§4.2），
   不合并成一句模型散文；
- 写作类工具（`write_file`/`edit_file`/`create_chapter`）节点必须直连**可 diff 的差异入口**，
  这是创作场景的刚需，而 harness 的 `DiffCallView` 是为代码文件设计的，形态不同。

### 4.2 四车道模型（本方案的呈现主干）

作者的原始诉求是"实时看到 agent 干了什么、接下来干什么、最终结论是什么"。
成熟实现里这是**四条不同机制**，模型只被授权其中一条：

| 车道 | 回答 | 数据来源 | 生产方 |
|---|---|---|---|
| **done** | 干了什么 | `tool/call`+`tool/result` 按 `callId` 配对 | **后端**，模型不参与叙述 |
| **now** | 正在干什么 | 有 `tool/call` 无对应 `tool/result` ⇒ running；reasoning 末行跟随 | 后端派生 |
| **next** | 接下来干什么 | `goal/change{title, progress, status, note}` | 模型经 `update_goal` **结构化声明** |
| **answer** | 最终结论 | 排除 reasoning 与 tool-call 后的正文（harness `hasAssistantReplyContent`） | 模型正文 |

**核心原则：凡是后端已经知道的，绝不让模型转述。**
R1 已经替我们记了一套账；让模型再讲一遍等于手工制造第二套真相 —— 正是 §2 诊断出的
病根在提示词层的复现。具体危害：模型说"已读取 chapter_00005（3730字）"而
`tool/result.success=false` 时，用户看见两个互相矛盾的事实，面板可信度归零。

模型只剩一件后端不知道的事：**它接下来打算干什么**。所以 `next` 是唯一该问模型的
车道，而且必须用结构化工具问（可更新、可核对），不能在过渡散文里即兴写一句
—— 散文不可核对、不进上下文、不能被修订（下一步变了，上一句还挂着）。

### 4.3 领域语言：`presentation` 映射，这是"看懂"的真正瓶颈

现状 UI 输出 `→ read_file chapter_00005_雨夜.md` 是**工具语言**；作者要读的是
**作品语言**：「读了第5章《雨夜》」。借 harness `ToolCallKind`
（`presentation.ts:15` `read|edit|delete|move|search|execute|fetch|other`）把 27 个工具
归成 5-6 种动作意图，每个工具自己声明一句面向作品的描述：

| kind | 本项目工具 | 作者看到的 |
|---|---|---|
| `read` | `read_file` `read_story_state` `read_chapter_version_diff` | 读了第5章《雨夜》／读了角色状态 |
| `search` | `glob` `grep` `search_chapters` | 在全书找了「星纹」，命中 3 章 |
| `edit` | `write_file` `edit_file` `json_edit` `create_chapter` | 改了第5章第3段（可 diff） |
| `fetch` | `web_fetch` `scan_market` | 取了站外资料 |
| `check` | `deslop_chapter` `index_status` `structure_analysis` | 自检了第5章水位 |
| `plan` | `create_goal` `update_goal` | → 汇入 `next` 车道，不进 `done` |

`presentation` 缺省时降级为通用卡（对齐 harness `GenericToolCard` fallback）。
**按 category 分档优先补 `edit` 类** —— 作者最该看清的就是"改了哪里"。

### 4.4 一处主动不做：不在 transcript 里支持多候选答复

曾考虑把 `answer_anchor_seq` 扩成 `answer_anchors[]`（并行多角色时一个 turn 出 N 份稿）。
**否决，因为它牺牲核心能力**：

跨轮上下文走 [conversation_history()](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/event_log.py#L477-L479)
只取 `role`/`content`。一个 turn 若携带 N 份候选答复，模型下一轮会把 N 份备选稿读成
"我依次写过的历史" —— **直接污染一致性依据**，正是 harness-alignment 否决理由 1 的失效形态。

而且候选机制早已存在，在**提案层**：`ChapterProposalStore.list_pending(chapter_no)`
天然 N 份、带**逐处可适用性判据**（`hunk_is_applicable`：拿这一处 `{old,new,after}` 在
**当前正文**上单独试一遍，定位不上即失效——不存在"整章指纹/baseline_hash 漂移检测"这个字段，
它存在过且用法是错的，理由记在 `chapter_proposal.py` 模块开头）、带采纳/放弃/可编辑、带
`count_pending_by_chapter`。[pending_review_note](file:///Users/bq_yuan/myDocument/novel/backend/app/services/chapter/chapter_proposal.py)
存在的目的**就是**防"模型看不见待审稿而重提同一处改动"—— 而 `answer_anchors[]`
会亲手造成那个失效。

**定案**：候选归提案层（已存在、已用户可见），transcript 只画 **1 份叙述 + N 个提案引用**。
在错层重复建设，收益为零、实害确定。

### 4.5 进度：我们有真实分母，harness 没有

harness 明说"无步数上限，因此没有步数进度条"，唯一百分比是上下文占用
（`context-occupancy.ts:15-25`）。这是它的**缺失**而非优越 —— 网文创作有天然分母：

| 分母 | 来源 |
|---|---|
| 已写字数 / 目标字数 | 章节文件 + goal |
| 本章大纲节点完成度 | outline |
| 伏笔回收清单进度 | foreshadowing |
| 一致性检查通过率 | quality checks |

这些是**任务级**进度，与 harness 的 turn 级计数正交。投影必须同时供
`turnProcess.counts`（过程规模）与 `progress`（任务分母），后者缺数据时**如实缺席**，
绝不用轮次伪造成百分比。

**一处与 §4.2 的冲突必须现在定清**：`goal.progress`（0-100）是**模型自报**的数字，
不可信，也不该直接当进度条画 —— 那违反"后端已知的不让模型转述"：字数、章节数、
大纲节点数后端都能自己算。定案：

| 进度来源 | 谁生产 | 用法 |
|---|---|---|
| 后端可核对分母（已写字数/目标字数、大纲节点、伏笔清单） | 后端读文件算 | **进度条唯一合法来源** |
| `goal.progress` | 模型自报 | 只在模型无可核对分母时作为**自述文本**展示，不画成百分比进度条 |
| `goal.status = blocked` + `note` | 模型声明 | 直接画成"遇阻"状态与原因 —— 这是模型的合法陈述（后端确实不知道它卡在哪） |

即 `next` 车道里**状态与原因听模型，数字听后端**。

---

## 5. 目标架构

```
┌ L0 唯一事实源  events/{session}.jsonl（子运行各自一条，见 §8）
│               过程只有一种表示：一等事件。无 message 内嵌副块。
│
├ L1 唯一折叠权威 backend/app/langgraph_agent/transcript.py
│               fold(events, since=None) → TranscriptDelta | Transcript
│               · 纯函数、永不抛错、坏数据 → diagnostic 节点
│               · turn / step 坐标；callId 配对；状态派生；耗时现算
│               · progress 聚合（§4.2）
│
├ L2 传输（同一批对象，两个来源）
│   实时  SSE: {event:{seq,ts,type,data}} | {delta:{kind:text|reasoning, ...}}
│   回放  GET /sessions/{id}/transcript?since_seq=N → {events[]} + 聚合值
│   ★ 两者字段完全同构；前端 fold 入口只有一个
│
└ L3 呈现 客户端 nodes: Map<nodeId, Node>，按 seq 合并（幂等）
          四车道：DoneLane(ToolCard·callId·presentation) │ NowLane(running+reasoning末行)
                  NextLane(GoalCard) │ Answer(正文)  + NoticeRow
          ★ 零折叠逻辑：不算 round、不猜 lastReply、不拆 called_tools、不解析模型散文
```

`conversation()` 只读 `user/message`/`assistant/message`（`event_log.py`
的派生视图那一段），新增的过程事件类型天然不进模型上下文。这是本方案不触碰模型行为的结构保证。

> **v1.6 补一句**：这条保证被撤回功能用了两次，方向相反。作废一轮的对话**没有**新增
> 一类要进上下文的事件，而是给这份视图加了一个**并列的读者**：
> `conversation()`（展示侧，原样）与 `context_messages()`（模型侧，按 `turn_spans()`
> 的 seq 区间剔掉被撤的那几轮）。判据仍只有"哪两类事件算一条对话"这一条，收在
> `_chat_events()` 一处；两侧差的只有"剔不剔"，而那是**读者**的属性。
> 见 `data-sources.md` §六「同一份流的两个读者」。

---

## 6. 事件字典（目标）

### 6.1 保留原样
`session/created` `session/title` `session/end-seed` `turn/start` `turn/end`
`user/message` `assistant/message` `llm/request`

（`step/start` / `step/end` 原在此列，步 9 起整条删除：新写入方早已不存在，
而唯一读它们的历史会话也已按作者要求删干净 ⇒ 零读者。见 §10.17。）

`goal/change` **不在此列** —— 它从"记一笔"升级为 `next` 车道主干，见 §6.5。

### 6.2 扩字段

| 事件 | 新增 | 说明 |
|---|---|---|
| `tool/call` | `call_id`、`turn`、`step` | `arguments` 从"仅标量"放宽为全量 JSON（P7 解）。~~`started_at`~~ **不加**：`tool/call` 现在就是派发时刻的记录，封套里的 `ts` 即开始时间，再存一份是第二个真相 |
| `tool/result` | `call_id`、`truncated`、`total_chars`、`error_code`、`synthesized` | 配对靠 `call_id` 不靠位置（P4 解）；`truncated/total_chars` 是**强制申报**（UI 不得把局部画成全部）；`synthesized=True` 标记崩溃修复补写的 closer，投影据此画 `lost` 而非 `failed` |
| `llm/response` | `reasoning_ref`、`content_ref` | 见 §6.3，**未实现** |
| `turn/end` | `reason`（`completed\|failed\|auto_stopped\|aborted`）、`aborted_by`（`user\|parent\|guard`） | 现 `status` 三态保留，取消原因新增；**未实现** |
| `turn/start` | `turn` | 用户轮序号（= 文件中 turn/start 的条数），投影按它归轮 |

**轮次坐标不从调用点穿参数。** 原设计让 `turn`/`step` 沿
`agent_node → tool_runner → registry.execute` 一路带下来，实现时否掉了：这三层
谁都不生产这两个数，穿过去等于把"事件流自己知道的"变成"调用方转述的"，转述就有
第二套账。改成 `SessionEventLog` 自持坐标（`record_turn_start` 递增 turn、
`set_round` 设当前工具轮，值与推给前端的 `round` 同一个数），`record_tool_*` 缺省时
自己盖章。**唯一必须穿的是 `call_id`** —— 它由模型铸造，除模型之外没人知道。
`registry.execute` 因此只多一个 `call_id` 形参。

### 6.3 新增事件类型

```
assistant/attempt  {turn, step, text?, reasoning?, reasoning_ref?, text_truncated,
                                          reasoning_truncated, total_*_chars}
                                          ← 每轮一次；承载现在只活在 reasoning_steps 块里的
                                             thought / reply 全文（§2.2 的"升格"）✅ 已实现
                                          ref 外置**决定不做**（§10.12 实测：reasoning
                                          全文在真实会话里只占 2.1%，为它加一层间接不值）
notice        {turn, step, kind, text}    ← ✅ 已实现。系统提示一等事件，取代 15 处
                                          roundless push_content（P2/P3 解：不再被塞进 round 容器）
                                          kind ∈ budget | overflow | handoff | limit
                                               | quality | style | failure | info
                                          text 上限 500 字符（超了就不是提示而是正文，不该走这条道）
subagent/spawn  {turn, step, call_id, child_session_id, delegation_depth}
                                          ← ✅ 步 6。"这次工具调用派生了一条子会话"。
                                          形状特殊：它**不产生节点**，只按 call_id 往已有
                                          那一格挂 `delegation` 指针（挂不上报诊断）。
                                          刻意不带子的结局/步数/账 —— 见 §8 的三处差别。
turn/voided     {turn, reason}            ← ✅ v1.6（R7 第三层）。作者把某一轮**作废**了
                                          （今天唯一产地是「整体撤回这次任务」）。
                                          它与上面四种不同：**不改这一轮的任何内容**，
                                          只改"哪些轮次还该进入模型的上下文"。
                                          投影据此给那一格补 `voided=true`（画成已撤回、
                                          一个字不藏），`context_messages()` 据它按 seq
                                          区间剔除。指向不存在轮号时不造空轮，
                                          报 `void_without_a_turn` 诊断。
nonchapter/write {turn, step, path, tool, operation, baseline}
                                          ← ✅ v1.13。AI 改了一个**非章节的记账文件**
                                          （设定 / 大纲 / 账本 / 追踪；章节正文不走这条道）。
                                          v1.13–v5.3 期间它**刻意登记在 `_SILENT_EVENTS`**：
                                          投影不画节点，作者界面一格都不显示——那是"先记不拦"
                                          （§6.6 R5）的形状，播报与否要等真实流量说话。
                                          ✅ v5.4 起它有显式分支（不再是全沉默事件），
                                          但**仍不画节点**：一次任务改七八个记账文件是常态，
                                          逐条铺成流水账会把对话冲走。它只喂给本轮一个数
                                          `counts["asset_writes"]`——只数**作者资产**
                                          （大纲/人物/矛盾/伏笔/设定；射程判据唯一住在
                                          `world_bible/assets.py`，投影是消费方不是第二把尺子），
                                          读者是界面那张「作者资产改动卡」的出现判据（零请求）。
                                          为什么只数作者资产：账本几乎每轮都写，都算会让每张卡
                                          都出现、又多数是空的——空卡教会人"这格不用看"。
                                          字段里没有分类："这是人设还是索引"是派生量，
                                          判据唯一在 `services/analytics/decisions.py::bucket_of`。
                                          `baseline`（✅ v5.3）是**坐标不是内容**：改前那一份
                                          落在 `world_bible/.history/` 的哪个文件里，产地是
                                          `services/world_bible/assets.py` 那道防线；空串 = 没有
                                          改前可看（不是资产 / 新建），而"该有却没有"这一格对
                                          **写侧**不存在——基线存不下时那次覆盖在落盘前就被中止了。
                                          ⚠️ 但**读侧**还有第三种下落（v5.4 只读终验在真实作品上
                                          数到 8/8 条）：刀 1 之前落的事件**整个没有这个键**。
                                          它不等于"新建"，消费方（改动卡）据此单列一档 `unrecorded`，
                                          两侧对账封条钉住取值集合（`app/services/world_bible/changes.py`）。
                                          diff 不进事件：它是两份快照的派生值，谁要展示谁现算
                                          （读者是刀 2 的交付卡，今天还没有读者）。
```

**kind 记"这件事是什么"，不记"听起来多严重"**（写实现时把设计初稿的
`info|warn|error|finding` 换掉了）：语气能从主题派生（`failure→红`、
`budget/limit→黄`、`quality→灰斜体`），主题不能从语气反推。存成 `warn` 之后
就永远不知道它 warn 的是成本还是轮次，前端也就没法给"成本熔断"配已花费金额、
给"撞到上限"配「继续」按钮 —— 那些正是这四类提示各自唯一该有的出口。
语气映射放在前端（`NOTICE_TONE`），因为它是纯呈现，不是事实。

**`notice` 的实现要点：`push_notice` 一次调用同时做两件事** —— 写进事件流 + 推给前端。
顺序不能反、更不能只做一件：只做后者就是 P12（实时看得见、刷新就没了），
只做前者就是"作者当场看不见"。这两件事在同一个函数里发生，
比"靠 ws_agent 折叠时补一份"少一个可能失配的环节。

顺带修掉 P8：`push_error` 以前构造 `type="content"` + `is_final=True`，
错误因此与正文同形，前端无从分辨；现在它走 `notice(kind="error")`。
`SSEEventBuilder.error` 一并删除 —— 留着它，下一个错误场景就会顺手用回去。

`agent_node` 里"不许再有 roundless 且正文非空的 `push_content`"由
`tests/test_notice_lane.py::test_agent_node_has_no_roundless_content_push`
用 AST 扫源码守住（不是数行数）。这条防的是"后来者把系统话术补回正文通道"。

**曾设计过 `tool/start`，本轮删掉 —— 记录理由以免被"补回来"。**

它当时的目的是"派发前留痕，卡死的工具不至于零痕迹"。但把
[record_tool_call 移到 `await tool.execute()` 之前](file:///Users/bq_yuan/myDocument/novel/backend/app/tools/registry.py#L284-L311)
（P5 的正解）之后，`tool/call` 本身就是派发时刻的记录，于是：

| 需要的状态 | 派生判据 | 需要 `tool/start` 吗 |
|---|---|---|
| running | 有 `tool/call`、无对应 `tool/result` | 否 |
| lost（派发后未完成） | 同上，且 `turn/end` 已落或 repair 已合成 closer | 否 |

保留它就是**让同一次工具调用在日志里出现两条事件** —— 而"过程被记录两次、形态不同"
正是本文 §2.1 要消灭的病根。用新增事件去修一个用"移动一行代码"就能修的问题，
方向本身就是错的。顺带这也让 §3.1「状态派生不存字段」这条自定的纪律真正成立：
之前那版是嘴上接收、手上违反。

**体积策略**（这是本方案唯一新增的持久数据）：
`reasoning` / `text` 全文**默认内联**进 `assistant/attempt`；单字段超阈值
（建议 8 KB，与工具 spill 的 20000 字符阈值分开）时改写 `*_ref` 指向
`.novelai/agent/blobs/{sha}.txt`，事件里留 `{ref, bytes, truncated:false}`。
—— **复用既有 spill 机制的形态，不新发明第二套引用。**

体积账（必须算清，否则这是对 §2.2 那条正确顾虑的倒退）：
thinking 模式单轮 reasoning 可达数万字符，80 轮最坏情况数 MB/会话。
对照现状：`reasoning_steps` 块本来就把同等信息存在同一个文件里，
**所以"内联 + 超阈值外置"不比现状膨胀，只是把它从副块搬到正位。**
真正新增的持久数据只有 `notice`（每条几十字节）。
`tool/call` 从"结果出来后补记"改为"派发时记"，**净增零字节**。

### 6.4 删除

`assistant/message` 的 `reasoning_steps`、`logs` 两个副块（前者的 `thought`/`reply` 迁到
`assistant/attempt`、`actions` 迁到 `tool/*`、系统提示迁到 `notice`；后者与 `thought` 事件
完全重复，且实时路径从不填充、只有刷新后才出现——P12 是"三份折叠"的又一处必然结果）。
`record_chat_message(**extra)` 改为**显式白名单签名** —— 无约束的 `**extra` 是 P1
得以发生的机制原因，关掉它才算根治。

**整条【阶段结论】链路一并删除**（它被 §4.2 的 `done` + `next` 两条车道取代）：

| 位置 | 删什么 |
|---|---|
| [agent_node.py#L488-L506](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/nodes/agent_node.py#L488-L506) | `_extract_phase_conclusion()` 整个函数 —— `rfind("阶段结论")` 是在解析模型散文，违反 §4.2 原则 |
| agent_node.py L1095-1099 / L1267 | `round_conclusion` 的提取与推送 |
| [sse/schema.py#L51-L55](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/sse/schema.py#L51-L55) | `conclusion` 字段 |
| sse/service.py L84/L102 | `push_content(conclusion=...)` 形参 |
| [ws_agent.py#L281-L284](file:///Users/bq_yuan/myDocument/novel/backend/app/api/endpoints/ws_agent.py#L281-L284) | `if conclusion and not step.get("conclusion")` —— "仅取首个非空值"会**静默丢弃同轮后续结论**，是隐藏缺陷 |
| [agent_system.json#L33](file:///Users/bq_yuan/myDocument/novel/backend/app/prompt_registry/prompts/agent/agent_system.json#L33) | 那整段格式约定（含示例），换成一句"进度由系统展示，不必自述；决定下一步时用 `update_goal`" |

**省下的预算是实收益**：本项目已记录"思考与正文共享 completion 预算"
（[test_agent_failure_path.py](file:///Users/bq_yuan/myDocument/novel/backend/tests/test_agent_failure_path.py) 与截断粘性规则都以此为前提）。
让模型每轮额外写一句 58-123 字的自述，是在抢作者正文的预算 —— 而它 66% 的情况下并没写。

**注意别一起删掉的东西**：`test_agent_failure_path.py` L163-187 那条用例借 `【阶段结论】探测一轮`
作为脚本内容触发失败反思分支 —— 它断言的是**消息链尾不能留 assistant**（DeepSeek 视作预填轮次
→ 400），与阶段结论无关。删链路时把该用例的脚本文本换成任意非空正文即可，**断言原样保留**。

### 6.5 `next` 车道：接通既有 goal 机制，不新造

**这是本方案里成本最低、收益最直接的一块**，因为写入侧已经完备：

- 事件 `goal/change{op, goal_id, title, description, status, progress, note}`
  —— [record_goal_change](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/goal.py#L104-L126) 已带全字段快照；
- `op ∈ CREATE/UPDATE/PAUSE/RESUME/COMPLETE/BLOCK`，`status ∈ active/paused/completed/blocked`；
- **单 active 约束已实现**（`create_goal` 自动把旧 active 置 paused，goal.py L161）
  —— 这一条正好保证了“下一步”永远只有一个，车道不会分叉；
- 派生已有 `fold_goals(events)`；
- 甚至 [_broadcast_goal_change](file:///Users/bq_yuan/myDocument/novel/backend/app/langgraph_agent/goal.py#L133-L152)
  已经在 EventBus 上发了 `goal/change`，**只是零监听器**（见 harness-alignment 事件表）。

所以缺的**只有出流那一段**，三处即可接通：
1. 投影读 `goal/change` 折出 `GoalCard{title, status, note, updated_seq}`（`blocked`+`note` 直说原因，见 §4.5 定案）；
2. SSE 把 `goal/change` 事件本体推出去（§5 的“事件即传输”顺路覆盖，无需新事件类型）；
3. 前端渲染在 `next` 车道（原 `TaskList.tsx` 的处境见 P10 —— 它在等这份数据）。

**为什么这比【阶段结论】对**：`update_goal` 是显式工具调用，模型说了就落事件、可核对、
可被下一次 `update_goal` **修订**（散文不行，下一步变了上一句还挂着）。
而它今天只有 12% 使用率的原因几乎可以确定是**模型看不到自己没汇报** —— 没有反馈闭环，
提示词里的约定就没有代价。接通出流是使用率的上游条件，不是下游结果。

若接通后实测使用率仍低，再考虑提示词强化或轮次触发点提示；**不采用“每轮强制填
progress 参数”** —— 那会让模型为一个进度条编数，重蹈 §4.2 那条原则的覆辙。

---

## 7. 投影输出类型

```python
@dataclass(frozen=True)
class ToolNode:
    call_id: str; name: str; turn: int; step: int
    kind: Literal["read","search","edit","fetch","check","plan","other"]  # §4.3 领域语言
    headline: str                     # 面向作品的一句话："读了第5章《雨夜》"
    args: dict                        # 全量
    state: Literal["running","ok","error","lost"]   # lost = 有 start 无 result
    started_at: str; duration_ms: float | None      # 现算，不存
    result: str | None; result_ref: str | None
    truncated: bool; total_bytes: int | None
    error: str | None
    presentation: dict | None         # 工具自声明的 presentationMeta（含 locations）
    proposal_refs: tuple[str, ...] = ()   # edit 类命中提案层时挂提案 id（§4.4：候选在此）
    sub_calls: tuple["ToolNode", ...] = () # 预留：将来子运行的委派调用

@dataclass(frozen=True)
class GoalCard:                        # next 车道（§6.5）
    goal_id: str; title: str
    status: Literal["active","paused","completed","blocked"]
    note: str | None                  # blocked 时的原因 —— 模型的合法陈述
    self_reported_progress: int | None # ★ 只作自述文本，不当进度条（§4.5 定案）
    updated_seq: int

@dataclass(frozen=True)
class NoticeNode:                      # 系统提示（取代 roundless push_content）
    turn: int | None; step: int | None
    kind: Literal["budget","overflow","handoff","quality","limit","failure"]
    text: str

@dataclass(frozen=True)
class TurnProcess:
    turn: int
    answer_anchor_seq: int | None   # 判定：最后一个「无 tool-call 的 settled assistant」
    foldable: bool
    counts: dict                    # {tool_calls, notices, reasoning_chars}  ★刻意不含委派数
    inline_reasoning: bool

@dataclass(frozen=True)
class TranscriptDelta:
    upsert: tuple[Node, ...]        # nodeId 幂等合并
    remove: tuple[str, ...]         # 瞬态前缀被终稿替换
    turn_process: TurnProcess | None
    progress: dict | None           # §4.2，缺数据即 None，不伪造
    diagnostics: tuple[dict, ...]   # 坏行 / 未配对 / 未知事件类型
    unclaimed_user_messages: tuple[dict, ...]  # 「这句话没有任何一轮接住」——它不在
                                    # diagnostics 里（§7.1 第 5 条：两笔账，两个判据）
```

### 7.1 五个必须显式的设计点

1. **`state:"lost"`**：有 `tool/call` 无对应 `tool/result`，且 `turn/end` 已落（或 repair
   已合成 closer）→ 画成"派发后未完成"，对齐 harness「坏数据可见但不导航」。
   这同时解决 P5 的语义空洞 —— 前提是 `tool/call` 已移到 `await` **之前**（§6.3）。
2. **`counts` 刻意排除委派数**（harness `turn-process.ts:183-190` 同规则）：
   子运行是独立 transcript，把它塞进父的工具计数会**用父的进度冒充总进度**。
   这正是我们并行多角色场景里最容易犯的错。
3. **`diagnostics` 是输出的一等字段**，不是日志。前端必须能画出"这里少一条"，
   否则重放正确性无法被用户发现。
4. **悬着的 `user/message` 由「带盖章轮号的 `failure` notice」认领**（2026-10-22 落地，
   来龙去脉见 launch-checklist 文首 v5.0 段）。
   轮在 `turn/start` **之前**就死掉时（盘上实测到的产地：`desktop` 角色缺
   `AINOVEL_GATEWAY_URL`，2026-10-14 seq 1210/1211 相隔 1.1 秒），那句话没有任何轮次会读到 ——
   它只能以 `unattached_user_message` 挂在全局诊断上，几天后弹回作者面前。系统当时**已经给了
   下场**，只是那个回答不长成轮次的形状，于是投影认不出它是回答。
   （`unattached_user_message` 这条 kind 已在 v5.2 撤掉 —— 见第 5 条。这条规则里"认领成功后
   不再重复报同一件事"那一半没变，只是不再报的那一笔换了去处。）
   认领 = 把话挂进它死掉的那一轮并标 `status="failed"`，同时清掉悬句（不清就是时间线与全局
   通知双表达 —— 两个判据不许抢同一件事）。
   边界两条，都朝保守侧：① **只认 `failure`** —— `info` 不是下场，真回答随后就到，提前认领
   等于把话从回答者手里偷走；② **只认事件自带 `turn` 盖章的** —— 坐标缺失时 `turn` 回退成
   "当前轮"，拿别人的轮次认领悬句就是把话钉错地方。
   钉住它的四条测试（`tests/test_transcript_projection.py`）：
   `test_a_failure_notice_answers_its_own_user_message`（认领成立 + 诊断零条 + 悬句零条）、
   `test_an_info_notice_does_not_claim_a_pending_message` 与
   `test_a_failure_notice_without_a_stamped_turn_does_not_guess`（两条边界各自**不许过头认领**：
   话不进去，但仍然原样交出去 —— v5.2 起断言写在 `unclaimed_user_messages` 上）、
   `test_the_real_reinstall_sequence_from_disk`（盘上 1210–1214 整段：turn 25 `failed`
   挂着那句话、turn 26 `completed`、诊断零条）。

5. **"没有任何一轮接住的话"是一等输出，不是 `diagnostics` 的一行**（2026-10-22 落地，
   来龙去脉见 launch-checklist 文首 v5.2 段）。
   第 3 条要求的"少一条必须画得出来"管的是**过程记录缺格**：那种账作者只能知道、无法行动，
   所以它留在诊断条里（第 4 条把能行动的那一半拿走之后，剩下的全是这一类）。
   而"我有一句话没人接住"是另一件事：**接收人、现场、时效三件齐**（作者原地就能重发）。
   把它写成一行 `unattached_user_message` 的代价实测过三样：
   ① `detail` 为了塞进那一行被裁到 80 字，拿去重发就是**悄悄丢字**；
   ② 那一行的 `seq` 用的是"当前这条事件"或"折叠走到哪儿"，于是 #1210 那句被报成 #1212，
      作者照着号去找会找到另一件事；
   ③ 它和能行动的东西挤在同一条横幅里，那横幅的音量对所有条目都一样。
   现在的形状：`{seq, ts, text}` —— **原文不裁**、**坐标是那句话自己的**，
   界面把它列在时间线之后并刻意**不声称位置**（每格带自己的号与时间），给一个
   「放回输入框」的出口，不给警报色。
   合并规则上它与 diagnostics 同一条：**只追加，不覆盖**，且必须在 `turn=None`
   那次早退之前并入（前后端两份翻译同一条，`test_the_frontend_merge_is_a_translation_not_a_second_design`
   里两份只追加的账都对账）。
   撤掉的判据不许留空转：`test_subagent_spawn.py` 里原先那句
   `assert "unattached_user_message" not in kinds` 改成了查 `unclaimed_user_messages == ()` ——
   留着按 kind 找的那句，它永远为真，等于什么都没查。

### 7.2 与现状的替换关系

| 现在 | 之后 |
|---|---|
| `useChatStream.handleSSEEvent` 三分支 | 客户端 `merge(delta)`，无判断 |
| `toChatMessage` 字段映射 | 删除；历史走同一 fold 入口 |
| `ws_agent.py` 的 `collected_events` 全套 | 删除（折叠归 transcript.py） |
| `AgentMessageCard` 的 `sortedSteps` + `lastReplyIdx` | 删除；后端给 `answer_anchor_seq` |
| `event_log.trajectory()` | **工具步骤那半改为投影的薄适配**（`agent_steps` 取 `fold_session()`，见 §2.4 更正）；LLM 请求/响应那半留在原处但改成顺序认领。它仍不是新权威的基座，也不给 UI 用 |

### 7.3 增量折叠

`fold(events, since_seq)` 必须支持从上次水位续折，不能每帧全量重读 jsonl
—— 这是把装配放后端换来的真实成本。要求：`SessionEventLog` 维护
`(seq → fold_state)` 快照点（每 N 事件落一次），冷启动读最近快照 + 续折。
**快照是缓存不是事实源**，删掉必须能仅凭 jsonl 完全重算（对齐 R1）。

> **§10.12 实测之后：这一节整体暂缓实现。** 最长一条真实会话（1.2 MiB / 223 条事件）
> 冷启动全量重放 3.1 ms；而实时那条路本来就不重折 —— `Projector` 是增量的，
> 补丁在事件落地时顺手产出。剩下的只有"打开一个老会话"这一下，3 ms 不值得
> 引入一层可失效的缓存。等它真成为瓶颈时再做，届时的硬要求仍是上面那句：
> 快照可删，事实源唯一。

---

## 8. 与 subagent 的衔接（本方案的前瞻性验收）

> **落地后的更正（步 5 / 步 6）**：下面第二、四条是设计阶段的设想，实现时两处都改了形。
> 差异记在原文旁边，不要按设想版去读代码。

Stage 0 已定的血缘契约是「子独立 jsonl + 父侧聚合读」。本架构里它**不需要新概念**：

- 子运行 = 另一条 `events/{child_session}.jsonl`，同一套事件字典 ✅（`subagent.py`）；
- ~~父侧 `subagent/start` 工具调用产生一个 `ToolNode{name:"spawn_XXX", sub_calls:...}`，
  其 `presentation` 里带 `{child_session_id, mode, state, counts}`~~
  → **实际形态**：`spawn_subagent` 就是普通的一次工具调用（`tool/call` + `tool/result`，
  running/ok/error 全按 §6.3 派生）。委派本身是**新增的一等事件** `subagent/spawn`
  （第 4 类"控制面"事件，不产生节点，只往已有那一格上挂东西），
  父侧那一格因此带一个 **委派指针** `delegation = {child_session_id, delegation_depth}`，
  投影按 `call_id` 把它归到发起它的那一格的 `ToolNode.delegation` 上。
  三处与设想的差别都是有理由的：
  **没有 `sub_calls`**（子的节点不复制进父的流 —— 那是第二份折叠，且子还没跑完时
  父侧那份必然是旧的）；**指针里没有 `counts`**（子的步数与账活在子自己的投影里，
  展开时读那一份，抄过来就有两处会各说一遍）；
  **指针里也没有 `state`**（步 6 定案：子的结局由子自己的 `turn/end` 说话，
  父侧那一格的成败由 `tool/result` 说话，再加第三份必然不同步）。
  `mode`（one-shot / continuable）同样没进事件流：本次只实现 one-shot，
  给一个恒等于常量的字段是零读者的装饰。
- **载体为什么最终落在独立事件上**（步 6，实现过一次才看清）：步 5 曾把指针骑在
  `tool/result` 上，代价是指针的到达时间 = 子跑完的时刻。而"这一格下面有一整条
  过程可看"恰恰在那之前的整段时间里最有用（子写的是一整章，最长可达分钟级），
  那段时间作者只看到一个跳动的点。换成 `subagent/spawn` 后指针在**派发那一刻**就在。
  为此工具本体需要看得见自己这次调用的凭据 —— `registry` 暴露一个
  `current_call_id` 上下文变量（并发下各 Task 独立，见 §10.7 的化身）。
- **子的进度借父那条流出流**（步 7）：子不在任何 HTTP 请求里，它自己那份 SSE 队列
  **没有读者**，patch 推进去就是丢进黑洞。所以 `run_subagent_once` 在父的上下文里
  取到父的队列，用 `AgentRunContext(relay_queue=…)` 让子的出流寄到那一条上 ——
  谁的流有人在读就借谁的走。**借道不改归属**：每一帧仍盖着发它的那次运行的
  `session_id`（由 `sse.service` 盖章，不由调用方转述），前端按帧分开装，
  委派那一格里就地画子正在做的那几格。轮号是每条会话各自从 1 计的，
  不分桶就是把子的第 3 轮长到父的第 3 轮上。
- 聚合读 = 对 child session 调同一个 `fold()` ✅（`GET /sessions/{child}/transcript`，
  前端那一格的"看它的全过程"就是跳过去）；
- ~~投影只需把子节点画成 `aborted_by:"parent"`~~ → **实际**：取消级联由已成树的
  `cancellation_manager` 负责（无需投影配合），子的结局从子自己的 `turn/end` 派生。
  父侧那一格则永远是 `ok`/`error`/`lost` —— 那是"这次调用返回了什么"，
  与"子里面发生了什么"是两件事，不该混在一格里。

**反向验证（本方案的关键测试）**：若在实现时发现"必须给前端加一个特殊分支才能显示子运行"，
即说明 `Transcript` 类型选错了。子运行的 transcript 与父的必须是同一个类型 ——
这比任何 UI 设计都更能证明架构选对了。
→ **验过了，结论成立，但要按字面读**：`AgentTurnCard` 里没有任何 `if (是子运行)` 的分支，
子那一格与父那一格走的是**同一个** `TurnBody`（同一套行组件、同一条渲染路径）；
多的只有两样 —— 那一格上一个可选字段（指针），和"按帧的 `session_id` 分开装"这条路由。
后者是步 7 借道带来的，而它恰恰是"同一类型"能成立的前提：两套过程共用一套形状，
差别只在**装在哪**，不在**怎么画**。要是这里长出了第二套节点渲染，就是类型选错了。
子的流喂给同一个 `fold_session()` 折出同一个 `Transcript`
（`test_lineage.py::test_the_child_stream_folds_with_the_same_projector`、
`test_subagent_tool.py::test_successful_delegation_puts_a_pointer_on_the_cell`）；
步 6 换载体时前端一行逻辑都没动（只有那个可选字段少了一格 `state`）。

呈现层按 §4.1 走**并列比较 + 可 diff**（多角色产物要同屏看），不采用 harness 的树导航；
而"同屏比较 N 份稿"这件事落在**提案层**扩展，不在 transcript 里造答复锚点（§4.4）。
父侧 transcript 只画一个引用节点：~~`ToolNode{name:"spawn_*", sub_calls:[...], state:...}`~~
→ `ToolNode{name:"spawn_subagent", delegation:{...}}`。

---

## 9. 重构范围（一次做完）

| 动作 | 明细 |
|---|---|
| **建** | `langgraph_agent/transcript.py`（投影权威）；`callId` 铸造（agent_node 的 `tc_id` 下沉进 `registry.execute()`）；**`record_tool_call` 移到 `await` 之前**（P5，且这是 `running`/`lost` 能派生的前提）；`assistant/attempt` / `notice` 两类事件；`/sessions/{id}/transcript` 端点；spill `*_ref` 读写；`presentation()` 工具自声明（§4.3 分档，优先 `edit` 类） |
| **改** | `record_chat_message` 收为显式白名单签名；`conversation()` 不动；SSE 载荷改为事件本体 + delta（含 `goal/change`，§6.5）；15 处 roundless `push_content` 改 `push_notice`；`_format_result_summary` 改供 `truncated/total`；`agent_system.json` 那整段格式约定换成"进度由系统展示 + 下一步用 `update_goal`"（§6.4） |
| **删** | `assistant/message` 的 `reasoning_steps`+`logs`；**整条【阶段结论】链路**（`_extract_phase_conclusion` / `round_conclusion` / `conclusion` 字段 / `push_content(conclusion=)` / ws_agent 的"仅取首个非空值"，逐项清单见 §6.4）；`ws_agent.py` 的 `collected_events` 折叠；`sse/schema.py` 的 `EventType=content\|thought\|done`；`toChatMessage`；前端 `handleSSEEvent`；`sse.store.ts`（整文件，它本就没接完）；`useChatStream` 里 `is_final` 忽略逻辑 |
| **激活** | ~~`ExecutionStepsViewer`~~ ~~`TaskList`~~ ~~`ResultCard`→`inline_results`~~ ~~`FileReadIndicator`~~ ~~`ProgressBar`~~ —— 规格原设想"把这五个死组件接活"，落地时改成**删掉它们、能力搬进 `AgentTurnCard`**（步 8）：`done` 车道 = `ToolRow` 列表、`next` 车道 = `GoalRow`、`notice` = `NoticeRow`、读了哪些位置 = `node.locations` 那排 chip。`ResultCard`/`inline_results` 与 `ProgressBar` 的"可核对分母"**没有复活**：前者那条结果链后端零写入方（`ResultMaterializer.materialize()` 没人调，见 §10.16），后者需要一个还没有的进度权威 |
| **不动** | 模型上下文构建路径（§2.3 的结构保证 + §4.4 依赖它成立）；R1 写入方；`goal/change` 写入侧（§6.5：字段与单 active 约束已完备，只接出流）；`trajectory()` 的消费脚本 `analyze_trajectory.py`（§2.4 更正后 `trajectory()` 只改了配对来源，脚本一行未动） |

**不做向后兼容垫片**：本地 jsonl 无跨版本消费者，历史会话可弃。
规格原设想"旧会话读到时折成 `diagnostics:"legacy_format"` 并如实显示"，
**步 9 把这条也一并删了** —— 历史会话已按作者要求清空，那层兼容代码从此零读者；
而它并不是被动的"如实显示"，它是一条会**主动猜错**的路径（见 §10.6 改判）。

### 9.1 实现进度（随做随记，含对规格的偏离）

| 步 | 内容 | 状态 |
|---|---|---|
| 1 | `tool/call` 移到派发时刻 + `execute()` 收口埋点（P5/P13）；`call_id` 贯穿 `agent_node → tool_runner → registry`；轮次坐标由事件流自持 | ✅ |
| 2 | `notice` 一等事件 + `push_notice`（落盘与出流在同一次调用里）替掉 15 处 roundless `push_content`；`push_error` 改走 notice(kind=error)（P3/P8） | ✅ |
| 3 | `presentation` 领域语言（27 个工具全覆盖 + 漏登记必红）；`assistant/attempt` 事件 + `record_attempt`；**`transcript.py` 投影权威**（`fold` / 节点类型 / diagnostics）；`GET /sessions/{id}/transcript`；**整条【阶段结论】链路删除**（含提示词那段格式约定） | ✅ |
| 4a | **写入方收回**：`assistant/message` 由 `agent_node` 收尾时写（含 token 记账），`record_chat_message` 收为显式白名单；**删 `ws_agent.collected_events` 全套**（含 `reasoning_steps` / `logs` 落盘与手算记账）；投影补 `user_text`，`/transcript` 从此是 UI 的单一数据源；取消轮补 `interrupted` 第四态 | ✅ |
| 4b-1 | **投影出流**：`transcript.py` 长出 `Projector`（`feed` 一条事件 → 一份 `TurnPatch`），`fold()` 退成它的一次性用法；投影挂在 `SessionEventLog.append` 之后（`install_projection_sink`）——"进了事实源"与"出了流"是同一个动作；SSE 新增 `process` 帧；轮次坐标由事件流盖章（`_coordinates()`），`push_*` 的签名里不再有 `round`/`step`/`turn`；删 `called_tools` 整条搬运链 | ✅ |
| 4b-2 | **前端 merge-only**：`lib/transcriptStore.ts`（后端 `merge_patch` 那三条规则的翻译）+ `types/transcript.types.ts`（wire 形状镜像）；`useChatStream` 重写为"只并 patch、只写 `turn.live`"；`AgentTurnCard` 按节点到达顺序渲染四条车道；历史改读 `GET /sessions/{id}/transcript`；删 `handleSSEEvent` 那 380 行、`toChatMessage`、`AgentMessageCard`/`ThoughtBlock`/`ToolTimeline`、`sse.store.ts`、`getChatHistory` 的前端消费、`notice` 帧、`stats` 帧 | ✅ |
| 4b-3 | `user/message` 接进实时投影（装钩后把末尾那几句走**同一条** `_sink` 喂进去），撤掉前端本地回声；`Projector.feed` 外面加一层保证"分支返回 None 时诊断照样出流" | ✅ |
| 4c | **补 §10 的三个洞**（一次只读审计翻出来的）：并发派发→`fold` 的联合断言（含 lost）、wire 形状跨语言对账替 golden、`trajectory()` 的配对改道投影（顺手修掉本重构自己引入的错配） | ✅ 见 §10.13 |
| 5-前1 | §8 的**前置 1（lineage header）**：血缘头补 `delegation_depth` 并收成唯一产地、深度闸 `MAX_DELEGATION_DEPTH`、三条拒绝（成环/超深/目标已存在）不留半截文件、`fork()` 不再复制父自己的头；这条链子第一次有测试（12 条） | ✅ |
| 5-前2 | §8 的**前置 2（结算通道）**：`settle_child_run` 把子的用量并进父会话（成本熔断因此看得见子），并的是花掉的量、不并上下文基线，取走+并账同锁；`run_subagent_once`（one-shot 子运行入口：独立 session、独立 RunContext、结论取子的投影、三种结局、任何出口都结算） | ✅ |
| 5 | **`spawn_subagent` 工具 + 父侧引用节点**：委派就是普通的一次工具调用（`tool/call` + `tool/result` 那一对不变），结果事件多带一个**委派指针**，经 registry → 事件流 → `ToolNode.delegation` → 前端镜像逐层按字段走（不解析散文），前端那一格多一个"看它的全过程"跳转 | ✅ 见 §8 更正（指针载体随后换掉了，见下一行） |
| 6 | **派发即指针**：指针从 `tool/result` 搬到新增的一等事件 `subagent/spawn` 上，投影按 `call_id` 归格（挂不上就报 `unattached_delegation`，不静默丢）；为此 `registry` 暴露 `current_call_id` 上下文变量；指针缩成两格（删掉 `state` —— 子的结局只在子自己的 `turn/end` 说一次）；措辞不再预告成败；补两条封条（新增事件类型必须让投影表态 / 工具本体看得见自己的凭据）。**前置修复**：`open_session_event_log` 从此不对"还有活写入方"的会话跑崩溃修复（读一条活会话曾会把它那一轮关掉），前端的视图也据此把"在跑的那条流"与"在看的那会话"分成两个坐标 —— 展开看子的实时投影走的正是这条读路径 | ✅ 见 §10.14 |
| 7 | **子的进度借父那条流出流**：`AgentRunContext(relay_queue=…)` 让子那份没人读的队列寄到父的 SSE 上；每一帧由 `sse.service.wire_session_id()` 盖上"我是哪条会话"（`push_content`/`push_thought` 那个全仓没人传的 `session_id` 形参删掉）；前端按帧的归属分开装（轮号每条会话各自从 1 计），委派那一格里就地画子正在做的那几格 —— 复用同一个 `TurnBody`，没有第二套节点渲染 | ✅ 见 §10.15 |
| 8 | **零读者清理 + 可维护性收口**（本文 §2 那些病灶的"剩余利息"）：代码侧 77 个文件改动、整删 48 个（后端 29 / 前端 19，`+496 / −10395` 行）、`chat.store.ts` 从 448 行收到 55 行、四份 `window.electronAPI` 声明收成一份镜像 `preload.js`、SSE 客户端那条不可达的 EventSource 分支删掉、`record_step`/`step/*` 这类"只读常量"与真正的死代码区分开、顺手修四处真 bug | ✅ 见 §10.16 |
| 9 | **删掉为历史会话留的那一层**：盘上 4 条改造前的会话按作者要求清空 ⇒ `legacy_format` 诊断、`legacy_pairing` 标记、"按到达顺序 + 同名猜配"那条旁路、`record_step` 与 `step/*` 常量全部变成零读者，一起删；`call_id` 从"可缺省"改成**必填**（缺它就不该写得出一条事件）；顺带修掉"新会话必 404"并**把会话号的两个产地收成一个**（见 §10.17） | ✅ 见 §10.17 |

**步 4b 相对规格的五处偏离**（都是把流接起来之后才看见的）：

1. **投影挂在落地点之后，不挂在 `push_*` 上**。规格 §5 只说"SSE 推投影节点"，没说挂钩位置。
   挂在各个 `push_*` 调用点上，等于要求每个产生事件的人**另外记得**推一份给前端 ——
   忘一处就是 P12，而这类遗忘是静默的、没人会去补测试。挂在 `append` 之后，
   "写进事实源"与"出流"就是同一个动作，结构上做不成只做一半。
2. **`notice` 帧整个删掉**（规格 §6.3 只说它是一等事件，没要求删帧）。
   4b-1 过渡期里同一条提示有两种上线形态：notice 帧 + 投影里的 `NoticeNode`。
   两种形态时前端必须挑一种画，而"挑哪种画"本身就是第二份折叠。
   `push_notice` 现在只落盘（`test_push_notice_lands_once_in_the_stream_and_once_on_the_wire`）。
   代价：没有事件流就没有出流 —— 这种丢失必须是**响的**（`logger.warning`），
   见 `test_notice_without_an_event_stream_reaches_nobody_and_says_so`。
3. **`stats` 帧删掉，记账改走 `patch.metadata`**。它原来骑在一帧"正文为空、只带 stats 的
   content 事件"上 —— 空正文的正文事件是反类型，而反类型会被前端当成最终回复再存一遍。
   这本账本来就长在 `assistant/message` 那条消息上（4a 起 `agent_node` 就是这么写的），
   让它跟着消息进事件流，出流就是顺手的事。传输层于是重新变回"不记账"：
   `build_turn_metadata` 的调用点从两处变回一处。
4. **`user/message` 靠"种子"进实时流**（4b-3 关闭，做法与规格设想的不同）。
   这句话是本次运行里唯一一件发生在"本 run 的事件流绑定"之前的事：传输层在拿到会话锁
   之后立刻写它（记录的是"这句话到达过"，写入方本该是传输层），而运行上下文在它之后才建立。
   缺的从来不是数据，是**喂给投影的时机**。两种 tempting 的修法都被否掉：
   挪写入点会把归属改错（4a 的封条就是为此写的），前端自己补一份回声则直接长成第二份折叠
   —— 4b-2 曾短暂用过本地回声，4b-3 把它删了，并在 `transcriptStore.ts` 的封条里
   禁掉了 `echo` 这个名字，防止它作为一种"兜底"长回来。
   现在的做法：`install_projection_sink` 装钩后，把事件流**末尾连续**的那几条
   `user/message` 交给同一条 `_sink` 喂一遍。要点是"同一条路"：
   变异验证里有一条专门测"种子绕过 `_sink` 自己 `feed` 并丢掉返回值" ——
   那条写法眼下看不出差别，但它折出来的诊断会静默消失，而消失的方式正是"测试全绿、线上少一条"。
   同时 `Projector.feed` 外面套了一层：分支返回 `None`（这格没变）时，它顺手记下的诊断
   仍要成一份补丁出去。"没产生可见变化"和"没变化但发现事件流缺一格"是两件事。
5. **收尾多一次 `hydrate`**。DONE 之后前端重读一遍全量投影。投影是事件流的纯函数，
   所以这次对账是免费的正确性：实时那条路任何一格没对上，收尾就把它摆平。
   它同时是 §10.1 那条等值测试在**生产路径上**的兑现 —— 测试只能证明代码对，这一笔证明这一次运行对。

**新增的三道封条**（4b-2，都过了变异验证）：

- `test_the_frontend_merge_is_a_translation_not_a_second_design`：前端的合并只允许并
  `patch_scalar_fields()` 那一组字段，且 `applyPatch` 里不许出现排序/`findIndex`/
  `lastReply`/`called_tools`/`thinkingSteps` 这类推导句式。
  双路等值测的是 Python 里那份参考合并，前端少翻译一个字段时它是绿的、线上照样丢数据 ——
  这条补的就是那个缝（变异 M15：把 `transcriptStore.ts` 里 `metadata` 那一行删掉，会红）。
- `test_goal_card_keeps_its_title_through_a_progress_only_update` +
  `test_goal_update_event_carries_a_full_snapshot`：目标卡是覆盖式的一格，
  只带增量的事件会让"第 2 轮报进度"实时折出一张**没名字**的卡。
  修法是写入方每条 `goal/change` 都自带快照（`goal_snapshot`），投影再做缺字段兜底。
  快照是一次复制，所以同一笔测试里还对了两次账：事件里那份 == `fold_goals` 折出的那份。
- `test_transport_failure_arrives_as_a_diagnostic_not_as_an_answer`：ws_agent 自己抛出来的
  错走 `diagnostics`（`kind=stream_aborted`，`turn=None`），不再包成 `content(is_final=True)`。
  说话人是传输层，说的是"这条流断了"，不是"助手答了一句 ❌…"。

**变异验证（4b-2）**：15 条，全杀。第一轮有 2 条存活 —— M5/M6（合并规则、累计状态出口
各自丢掉 `metadata`）。原因不是断言写错，而是**双路等值那两条样本事件里根本没带 metadata**：
把记账补进 `_tool_events()` 之后 M6 立刻被杀；M5 的锚点则因为合并清单被抽成
`patch_scalar_fields()`（为了和前端对账，见上）而并进了新的 M14，同样被杀。
为此新增 M13–M16 四条：其中 M13 第一次写成"往事件里塞一个假 note"——那不构成漂移，
事件流本就是事实源，写了就自洽；换成"目标新增字段而 `_SNAPSHOT_KEYS` 漏了"才是真形状。

**变异验证（4b-3）**：6 条，全杀。第一轮（种子写成"直接 `feed` 并丢返回值"的版本）
有 2 条存活 —— N2（把历史上每句话都喂一遍）与 N4（`feed` 那层 wrapper 拆掉），
存活的原因都是**诊断被静默丢掉而不是丢错了地方**：那正是最难看见的一种错。
修法是把种子改回走同一条 `_sink`（于是"多出"与"掉队"都变成线上可观察的差异），
并把 N4 的断言写在 `feed(b)` 的返回值上而不是 flush 之后 —— 靠 flush 兜底也能
把诊断送出去，但那是第二条路，而"要有人记得在收尾补一次"正是本次拆掉的东西。

**步 4a 相对规格的三处自行决定**（都是动手时才看清的）：

1. **答案不是 `final_output`**。规格 §7.2 定义答案锚点为"最后一个无 tool-call 的
   settled assistant"，而 `final_output` 是**累计视图** —— 每轮的过渡语（"我先看一眼
   原文"）也在里面。直接拿它当 `assistant/message`，作者会把同一句话读两遍：
   正文区一次、过程区一次（过渡语已经有 `assistant/attempt` 这条车道）。
   因此 `agent_node` 新增 `answer_text`，规则是"凡正文尘埃落定成一条 assistant
   消息的地方就赋值，最后写入者即答案"，并由
   `test_answer_lane_is_not_a_transcription_of_the_tool_events` 钉住。
2. **`turn/end.final_output` 与 `assistant/message.content` 允许不同**。前者是审计视图
   （累计），后者是交付视图（本轮那段答案）。这不是"第二套账" —— 它们回答的是两个问题，
   且都由同一次收尾、同一批变量算出。失败轮两者刻意相同（那轮没交付别的东西）。
3. **投影开始读 `user/message`**。规格把 `/history` 与 `/transcript` 分工成
   "对话事实源 / 过程投影"，实现 4a 时发现那是错的：一个界面同时吃两份接口，
   迟早长出两套渲染口径（P2 就是这么来的）。改成 `TurnProcess.user_text` 取
   `user/message` **原文**（不是 `turn/start.user_input` 那份 500 字摘要），
   `/transcript` 成为 UI 唯一数据源；`/history` 退回它剩下的职责 —— 跨轮上下文。

**成本口径也合并了**（顺路，因为记账归属本来就要定）：
`unhit_input_tokens = max(cache_miss, prompt - cache_hit)` 从 ws_agent 的手算搬进
`SessionTokenStats`，于是"面板显示的成本"与"成本熔断依据的成本"是同一个函数；
`tokens_saved` 从手算的"= cache_hit"改成数据类口径（命中按 1 折计费 → 省 9 成）。
漏报 `cache_miss` 时按 0 记等于把最贵的一档记成免费，这条由
`test_unreported_cache_miss_is_not_billed_as_free` 用"与如实上报同价"钉住
（先前那版断言 `cost_rmb() > 0` 是空断言 —— 变异验证里它活了下来，已改）。

**步 4a 留下的空窗（4b 关闭）**：`notice` / `assistant/attempt` 已经落盘且被投影读出，
但历史 UI 还在读 `/history` —— 那里已不再产 `reasoning_steps`，所以**刷新后暂时只剩
正文，看不见过程**。实时那条路（SSE content/thought/notice）未变。
这是"切换"必然经过的中间态，不是回归。

**步 3 相对规格的一处偏离**：`presentation` 落在**一张中心表**
（[app/tools/presentation.py](../backend/app/tools/presentation.py)）而不是 27 个工具各自实现方法。
三条理由：措辞必须并排看才一致（"读了/改了/找了/自检了"这套动词散到 27 个文件一定长成三种说法）；
它是纯函数（只吃 args + 结果，不碰磁盘），能脱开运行环境单测；
而"集中表会漏登记新工具"这个唯一失效方式，由
`test_every_registered_tool_has_a_presentation` 变成会红的东西 —— 比"每人自觉在自己的文件里加"更强，
因为分散写的漏登记是**静默**降级成通用卡，没人会知道。

**`kind` 记主题不记语气**（notice 与 presentation 两处同一条规则）：
语气能从主题派生，主题不能从语气反推。

**步 2 留下的一个已知空窗**（**步 4 关闭**）：notice 现在只进事件流，不再被
`ws_agent.collected_events` 折进 `reasoning_steps`，所以**刷新后的历史暂时看不到
系统提示**。这不算回归 —— 以前它们被折进第 1 轮正文开头，那正是 P3 这个 bug
本身，"看得见但顺序是反的"不值得当兼容包袱背着。步 4 让历史改读 `/transcript`，
刷新前后才可能是同一份东西。

同一条空窗也适用于 `assistant/attempt`：它已经在写，但历史回放还没读它
（`reasoning_steps` 仍在写、仍是 UI 的数据来源）。**步 4 是切换，不是新增**，
所以中间这几笔提交里 UI 的过程展示走的是旧通路 —— 分支未到可运行状态。

**步 1 相对规格的两处偏离**（都是实现时才看见的）：

1. **两道前置拦截从 `tool_runner` 下沉进 `registry._run_pipeline`**。规格只说"埋点
   收口到 execute()"，但"工具不存在"和"能力包禁用"这两道闸当时立在 `execute()`
   **之外**，收口收不全 —— 它们仍是零事件出口。不收进来，§10.9 那条
   "`done` 节点数 == `tool/result` 事件数"的恒等式对这两条路径永远不成立。
2. **崩溃修复从"补最后一条"改成"补每一条"**。规格 §6.3 说 `lost` 靠
   "未配对 call + repair 已合成 closer"派生，却没注意旧 `repair_interrupted_events`
   用 `pending_tool: Optional[str]` 只记最后一个。派发时埋点之后，"三条 call 只回来
   两条"是并发下的常态，只补一条会让另两条**永远**显示"执行中"。
   同时补写的 closer 加 `synthesized=True`：投影要区分"工具真失败了"和
   "结果未知"，而让 UI 去认 `TOOL_OUTCOME_UNKNOWN` 文案等于把结论退回散文解析。

---

## 10. 验证策略

重构必须有能证明"只剩一份真相"的测试，光看渲染不算。

1. **双路等值（核心）**：同一次运行，「实时 SSE 增量合并」与「事后全量重放」
   得到的 `Transcript` **逐字段相等**。这条测试是本次重构的验收定义 ——
   它一红就说明又裂出了第二份折叠。
2. **投影契约**：对真实作品跑一次完整 turn，`Transcript` 快照落 golden 文件；
   任何字段变化都必须显式更新 golden。
   → **改用跨语言形状对账**（`test_the_wire_shape_is_the_frontend_type_mirror`），不落 json
   值快照：理由与它盯的是哪道缝，见 §10.13。
3. **断言承重**（本仓规矩）：删掉 `callId` 配对改回按位置 → P4 相关测试必须红；
   把 `record_tool_call` 移回 `await` **之后** → `running` 与 `state:"lost"` 两条都必须红
   （这正是 §6.3 那个"不新增事件、只移动一行"的设计能守住的方式）；
   `notice` 改回 roundless content → P3 红。
   → 三个方向的变异都验过了，见 §10.13。
4. **并发真测**：同轮 `asyncio.gather` 塞 3 个不同耗时工具，断言 3 个 `ToolNode`
   的参数/结果**配对正确**（这是现状必然错的场景，必须先红后绿）。
   → 已做，且提到 `ToolNode` 层：见 §10.13。
5. **体积实测**：真实长会话开 thinking 模式跑完，量 `jsonl` 字节与冷启动
   `fold()` 耗时；超阈值走 ref 的路径必须实测命中一次，不能只在代码里存在。
   → **已量，见 §10.12**：fold 最快到不需要缓存，ref 外置与 §7.3 快照均决定暂缓；
   体积大头也不是 reasoning（2.1%），而是 `llm/request` 与已删除的过程副本。
6. **legacy 可见性**：读一条改造前的旧会话，断言 UI 拿到 `diagnostics` 而非空白或异常。
   → **做过，随后整个删掉了（见 §10.6 改判 / §10.17）**。当时的化身确实是绿的：
   `legacy_format` 一条 + 每格 `legacy_pairing`。改判不是因为验收没达成，
   是因为达成之后看清了它达成的东西：一段**会猜错而看不出来**的路径。
   现在的形状是"缺凭据 ⇒ 当场记 `missing_call_id` + 那一格配不上结果"，
   而"缺凭据"本身已经被类型挡在写入侧外面（`call_id` 必填）。
7. **subagent 前瞻性**：用两条手工 jsonl（父+子）断言同一个 `fold()` 出两个
   同型 `Transcript`，父侧引用节点可解析到子 id —— §8 反向验证的自动化版本。
   → **已完成，而且比设想更强**：两侧都不是手工事件。
   父侧那一格由真工具经真 `registry.execute` 落盘再折（
   `test_subagent_tool.py::test_successful_delegation_puts_a_pointer_on_the_cell`
   断言 `node.delegation.child_session_id` 可解析，
   `test_pointer_is_there_before_the_child_finishes` 断言指针在**子还没跑完**时就已在）；
   子侧同型可折见 `test_lineage.py::test_the_child_stream_folds_with_the_same_projector`；
   "前端不许为子运行加分支"是靠 §10.2 那条跨语言形状对账 + `delegation` 只有指针这一事实
   共同守住的（见 §8 的落地更正）。
8. **配对负例**（P4 的防线，必须先红后绿）：手工排布 3 组 `request/response` 交替 +
   2 组 `call/result` 交叠，断言 `RESP_n` 配 `REQ_n`、`result_n` 配 `call_n`。
   这条同时是 §2.4 那条"反例纪律"的可执行化身 —— 没有它，`next()+sorted()+<seq`
   会在下一次写投影时被抄袭回来。
   → **已做，见 §10.13**：`call/result` 那半落在投影（`test_tools_pair_by_call_id_not_by_position`
   + §10.13 那条联合断言）；`request/response` 那半的读者不是投影（它不消费
   `llm/request`），唯一做这种配对的地方是 `event_log.trajectory()` —— 负例于是钉在那儿。
9. **车道覆盖率**（§4.2 原则的量化验收）：对任意一条含工具调用的会话，`done` 车道
   节点数必须 **== `tool/result` 事件数**，恒等式不依赖模型配合。这条就是 33.9% 那个
   数字的解药 —— 它把"模型有没有汇报"从正确性的前置条件里彻底移除。
10. **模型-事实冲突不可能出现**：构造一条 `tool/result.success=false`，断言 transcript
    的 `done` 车道画的是失败，且系统中**没有任何路径**能让模型散文覆盖它。
11. **基线对照**（用 §1.0 的真实数字）：重构后跑同类任务，断言 ① `done` 覆盖 100%
    ② `next` 车道使用率显著高于 12% ③ 提示词里那段格式约定的 token 确实省掉了
    （量 `llm/request` 的 system 段长度变化）。**这三条是"用户能看懂了"的可验证化身**，
    不能只靠肉眼看 UI。

### 10.12 实测结果（4b 完成后第一次量，探针跑完已删）

样本是盘上真实存在的 4 个会话事件流（`~/.novelai/projects/*/.novelai/agent/events/*.jsonl`），
其中 3 个是改造前写的（没有 `call_id`、没有 `assistant/attempt`），1 个是改造中途的混合流。

> ⚠️ **这 4 个样本已在步 9 按作者要求删除，本节数字不可重跑。**
> 留着它们当时的意义正是"这些结论是量出来的不是猜出来的"；现在它们是历史证据。
> 想复现要先自己攒会话 —— 别把下面这些数字当成随时可核对的东西。

**§10.5 体积 —— 结论：不需要 ref 外置，阈值不拍脑袋定了。**

| 会话 | 字节 | 事件 | 轮 | done 格 | 冷启动 `fold()` |
|---|---|---|---|---|---|
| session-1787801589493 | 1216 KiB | 223 | 9 | 48 | 3.1 ms |
| session_debug_conclusion | 725 KiB | 173 | 11 | 25 | 2.0 ms |
| session-1787036842429 | 488 KiB | 97 | 6 | 19 | 1.6 ms |
| session_debug_sse_… | 20 KiB | 15 | 1 | 2 | 0.3 ms |

最长的一条会话全量重放 **3.1 毫秒**。§11 里"reasoning 全文持久化撑爆 jsonl / 拖慢 fold"
那条风险，实测下来量级差得太远 —— 折叠不需要缓存层，也不需要 §7.3 设想的事件级快照。

字节到底花在哪（按字符量占比，同一批文件）：
`llm/request` 62%、`assistant/message` 21%、`llm/response` 6%、`tool/result` 4.4%、
`tool/call` 2.9%、`assistant/attempt`（含 reasoning 全文）**2.1%**。
两个反直觉的地方：
1. **不是 reasoning**。推理全文持久化只占 2.1%，§6.3 为它设计的外置 ref 是多余的复杂度。
2. 占头两名的东西里，第二名那一截正是 4a 删掉的东西 —— 单条最长的事件是 61 KiB 的
   `assistant/message`，键为 `content,logs,metadata,reasoning_steps`：一份正文拖着两份
   过程副本。**"过程被写两次"在磁盘上就是看得见的**，这是本次重构最硬的一条证据。
   剩下第一名 `llm/request` 是模型可见消息链的快照，属于另一件事（调试用），本次不动，
   但它现在是唯一的体积大头，值得在下一轮考虑采样或裁剪。

**§10.6 legacy 可见性 —— 原结论「如实显示，不假装能还原」，步 9 改判为「整条删除」。**

原来做的事：改造前的会话（事件里没有 `call_id`）读到时，按到达顺序 + 同名配成一格，
整条流只报一次 `legacy_format` 诊断，那一格带 `legacy_pairing` 标记，界面写"旧格式"。
当时给的道理是"同名并发救不回来，但标记得留在界面上 —— 看不出来是猜的比猜错了更坏"。

改判的理由不是"历史会话没了所以可以删"（那只是允许删，不是应该删），是这条：

**它不是一段被动的兼容代码，它是一段会主动出错的路径。** 一旦流上有格没有凭据，
它就会把某条结果**指派**给某一格，而指派对了和指派错了在界面上长得一模一样 ——
差别只在事实归属错了人。删掉之后剩下的形状是"这一格停在 running，那条结果另立一格
并记 `unpaired_result`"：**看不出谁是谁的两个东西，不该被合成一个看起来完整的东西。**
这与 §2.4 拆掉 `trajectory()` 那套 `next()+sorted()+<seq` 配对是同一个判断，
只是这次落到的是刚写完的自己身上。

顺带把病根往上推了一层：`record_tool_call`/`record_tool_result` 的 `call_id`
从 `Optional[str] = None` 改成**必填**。它以前是可选的，所以"忘了传"不会报错，
只会让投影退回猜配 —— 那是把一个类型层面的不可能性，降级成了运行时的一段旁路逻辑。
现在忘传在调用那一刻就 `TypeError`（而 `registry.execute` 本来就保证每条 call 有号，
缺省自己造一个，见 §10.17）。

`step/start` / `step/end` 与 `record_step` 同批删除：它们留下的唯一理由是
"老会话的 jsonl 里有，常量拿掉会折成满屏假告警"。老会话清空之后，这个理由消失，
于是它们和步 8 删掉的那 48 个文件是同一类东西。（步 8 把它们判成"刻意留着"，
判据当时是对的 —— 变的不是判据，是盘上还有没有老会话。）

**§10.9 车道覆盖 —— 恒等式在全部 4 个真实会话上成立**：`done` 格数 == `tool/result`
事件数（19/19、48/48、25/25、2/2）。这条不依赖模型汇报任何东西，正是 33.9% 那个数字的解药。
（那 4 个样本已随步 9 删除，同上；恒等式本身现在有化身守着 ——
`test_session_serialization.py` 与投影那批测试都在数同一件事。）

**§10.11 基线对照 —— 未做。** 它要"跑一次同类任务"（真实 LLM 调用），量三件事：
`done` 覆盖 100%、`next` 车道使用率显著高于 12%、提示词那段格式约定的 token 确实省了。
前两项需要一次真实运行，本机没有可用的历史样本可比 —— 记为待办而不是给个编的数字。

### 10.13 补上的三个缺口（审计问"每条验收有没有可执行化身"，答案是三处没有）

一次只读审计（对着 §10 逐条找测试）翻出三个"文档里写了、代码里没有化身"的洞。
补完之后各自的变异全杀，记在这里以免下一个人以为 golden 还得再补。

**一、§10.3 的 lost 半边与 §10.4 的并发配对缺一层联合断言。**
两边的测试各绿各的，中间是空的：事件层只验 jsonl 里 `call_id` 成对（投影怎么折它不管），
投影层的事件又是手写的（写入方把埋点挪到哪它都不知道）。补
`test_concurrent_dispatch_folds_into_the_right_cells` —— 真 `asyncio.gather` 跑三个不同耗时
工具，外加一条**只派发不返回**的（`create_task` 后取消，模拟卡死），落盘后 `fold_session()`，
断言四格按**派发**顺序排、`args`/`result` 各归各的 `call_id`、卡死那格 `state == "lost"`、
`args` 原样可见（含嵌套与 6000 字长文本）、且**没有任何诊断陪跑**（lost 是派生出来的
正常状态，不是异常）。变异 5 条全杀：

| 变异 | 结果 |
|---|---|
| `_record_call` 挪回 `await` 之后（卡死的调用零痕迹） | 杀 |
| `tool/call` 事件丢 `call_id` | 杀 |
| `tool/result` 事件丢 `call_id` | 杀 |
| `turn/end` 不把 `running` 翻成 `lost` | 杀 |
| `args` 只留标量（旧实现的过滤器复活） | 杀 |

**二、§10.2 的 golden 快照：换成跨语言形状对账，不落 json 值快照。**
值快照在这份数据上会退化成噪音 —— 事件里带着 `ts` / `seq` / `duration_ms`，每次跑都不一样，
只能靠 `--update-golden` 消音，而一个需要经常"更新以通过"的基线不配叫验收。
契约真正会坏的地方是**字段名**：后端把 `headline` 改名，前端读到的是永久的 `undefined`，
而两侧的类型检查互相看不见对方（`tsc` 不知道后端发什么，pytest 不知道前端读什么）。
所以 `test_the_wire_shape_is_the_frontend_type_mirror` 把 9 个上线结构
（四种节点 + `TurnPatch` / `TurnView` / `TranscriptResponse` / `ProjectionDiagnostic` / `TurnMetadata`）
的字段集合与 `transcript.types.ts` 那份镜像逐字对账，唯一豁免是 `TurnView.live`
（它只活在浏览器内存里，从来不上线）。变异 5 条全杀，其中一条专门**改前端**
（镜像里凭空多一个字段），用来证明这个测试不是空转：如果正则一个字段都没解析出来，
后端加字段也不会红。

**三、§10.8 的 `request/response` 负例落地在 `trajectory()`，并顺手改掉一处本重构引入的真 bug。**
投影不消费 `llm/request`，所以那句"配 `RESP_n` 与 `REQ_n`"在投影里没有对应物 ——
但全仓确实有一处在做这种配对，就是 `event_log.trajectory()`，而且它两份都是错的：
`llm_interactions` 用 `next(r for s, r in sorted(...) if s < seq)` 取的是**最早**那条 request
（第 2、3 次调用配的都是第 1 次的消息链），`agent_steps` 用同一句式取"最近一条在前的 call"
—— 后半句在 §2.4 里被判定为"今天无害"，而那个判定**被本重构自己的改动否证了**：
`tool/call` 移到派发时刻 + 并发之后，它变成"同轮多工具必错配"，而 `analyze_trajectory.py`
的 `print_timeline` 确实读这一格。处理方式见 §2.4 的更正块：工具那半改为取投影（配对只有一份），
request 那半改成顺序认领（含"两条 request 中间没有 response"的重试形态）。
封条 `test_trajectory_does_not_pair_tools_itself` 禁止 `trajectory()` 再出现
`TOOL_CALL` / `TOOL_RESULT` / 那两个私有索引变量，变异 5 条全杀。

审计里剩下的两项**没有落成代码**，是明确的待办而非纸面悬案：§10.7 / §8 的 subagent
同型折叠（实现与测试双缺，`transcript.py` 里连字段都还没有），以及 §10.11 基线对照
（需要一次真实 LLM 运行，见 §10.12 末段）。

**（后续更正）** 前一项已在 §10.14 落地，这里保留原文是为了记下"当时确实没有"；
后一项仍未做。

### 10.14 委派指针换载体：从"子跑完才有"到"派发那一刻就有"

§10.7 首次落地（步 5）时，委派指针骑在 `tool/result` 上。功能是对的，体验上有一整段空窗：
父侧那一格从派发到子收尾之间（写一整章 = 分钟级）只有一个跳动的点，
作者不知道下面有一整条过程可看，而那条过程此刻正在写。
换载体之后（步 6）指针出自独立的 `subagent/spawn` 事件，在 `tool/call` 与 `tool/result`
**之间**落盘，展开就能读到子的实时投影（同一个 `/transcript` 端点）。

三处顺带的收敛，都是"一种事实只允许一种形态"的旧账：

1. **指针从三格缩成两格**：删掉 `state`。子的结局由子自己的 `turn/end` 说，
   父侧那一格的成败由 `tool/result` 说（`node.state` + `error_code`），
   第三份必然与那两处不同步 —— 而且它只能在子跑完时才存在，正好是这次要修的那段空窗。
2. **措辞不再预告成败**：`_spawn_subagent` 只说"另派了一个助手去做：「…」"。
   原来那份"—— 做完了"要从结果里读 `state`，于是呈现层为一格可选字段多养了一张映射表。
3. **工具返回值不再带 `data`**：指针只有一个来源之后，结果里再放一份就是第二个通道。

支撑它的是 `registry` 暴露的 `current_call_id` 上下文变量：委派要在**自己这一格**上挂指针，
就得认得自己这次调用的凭据。用 contextvar 而不是实例属性，是因为同轮的多个工具
由 `asyncio.gather` 并发且 `await` 会交错 —— contextvar 在每个 `Task` 里是独立副本。
不经 `registry.execute` 的直调拿不到凭据，此时**响而不丢**：事件照样写，
投影报 `unattached_delegation`。

新增两条封条：
`test_every_event_type_is_recognised_by_the_projection`（加一类事件必须让投影表态，
否则只有读会话的人看得见漏接）与
`test_tool_body_sees_its_own_call_id_and_not_its_neighbours`（并发调用各看各的凭据，
调用结束必须复原）。`_rich_events()` 里加进一条 spawn 事件，
于是"增量 = 全量"那条双路等值也覆盖了这种**只改已有那一格**的形状。

**顺带挖出并修掉一个更大的既有缺陷：读一条活会话会把它关掉。**
`open_session_event_log()` 打开时跑崩溃修复，而修复的判据是"末事件不是 `turn/end`" ——
一个**还在写**的轮次的末事件天然不是。于是 `/transcript` 每被读一次，就往事实源里
合成一条 `turn/end(interrupted)` 加上"每个在跑的工具一条 `lost` 结果"，
而那些结论没一件发生过，这条流之后还要被同一个运行继续写下去（撤不回来）。
运行中的会话被读是常态：页面在跑着的时候刷新、切走再切回、以及这次的"轮询子的投影"。
修法是给修复加判据 `has_live_writer(session_id)` —— 取消树里持有令牌 = 一次运行活着，
这是仓库里已经有的那份事实，不需要新加"谁在写"的登记表；
不用"文件 mtime 够不够新"那种猜法，一次模型调用可以安静几十秒而它正在跑。
（限同一进程内：桌面端单后端进程，成立。）

前端的"跟着刷"因此才安全，同时补了一处**必须**的隔离：一份视图只装一条实时流，
跳去看子之后父那条流还在推帧，把它们并到子的投影上就是"别人的第 3 轮长在我的第 3 轮上"。
`useChatStream` 因此把"哪条流在跑"与"屏幕上在看谁"拆成两个坐标，
不属于眼前这份的补丁丢掉（事实源仍在被写满，切回去是重读一次全量折叠），
`isStreaming` 也随之改成"**屏幕上这条**在跑"。
副作用（重拉章节列表 / 待审面板）不受影响 —— 它们是磁盘的派生视图，与在看谁无关。

变异 14 条全杀：

| 变异 | 结果 |
|---|---|
| 派发事件不带 `call_id`（那一格永远挂不上指针） | 杀 |
| 指针按位置归格（`b.nodes[-1]`，并发委派必串） | 杀 |
| 挂不上的指针静默丢掉（不报诊断） | 杀 |
| `registry` 没把凭据交给工具本体（set 成 None） | 杀 |
| 指针写到子的流里而不是父的流 | 杀 |
| 指针延后到子跑完才写（回到旧空窗） | 杀 |
| `DELEGATION_POINTER_FIELDS` 申报里加回 `state` | 杀 |
| 取指针时把 `state` 抄进来 | 杀 |
| 工具返回值里再带一份指针（两个通道说同一件事） | 杀 |
| 措辞里加回"—— 做完了" | 杀 |
| 加了事件类型却忘了接进投影 | 杀 |
| 折叠分支在，但那一格没标进 patch（实时看不见指针） | 杀 |
| 去掉"有活写入方"判据（读一次就把还在跑的轮关掉） | 杀 |
| 该判据写反（崩溃修复从此永不生效） | 杀 |

仍未做的两件事（不是纸面悬案，是明确的下一步）：子的进度当时靠前端**跳过去轮询**看到
（步 7 换成就地借道出流，见 §10.15，那套轮询随即删掉）；§10.11 基线实跑（需要一次真实 LLM 调用）。

### 10.15 子的进度借父那条流出流（同屏看）

步 6 之后，"看子在做什么"只剩一条路：跳到子那条会话去，隔几秒重读一次它的投影。
这条路能走通全靠上一步那个"读活会话不再关掉它"的修复，但它有两处不对：
一是**离开父**（父那一格与子的过程不在同一屏，多角色并行时更没法比），
二是**轮询**（一份快照停在几秒前，与"它已经做完了"在界面上长得一模一样）。

改成借道：子的出流寄到父那条队列上。三件事撑起它——

1. `AgentRunContext(relay_queue=…)`：只换读者，不换任何东西的所有权。
   子照旧自己装投影钩、自己折、自己收尾。
2. **每一帧盖上它属于哪条会话**：`wire_session_id()` 从运行上下文取，
   `_push`（预览帧）与 `_push_patch`（投影帧）共用这一个来源。
   顺带删掉 `push_content` / `push_thought` 上那个 `session_id` 形参 ——
   全仓没有一个调用点传过它，一个恒为 None 的字段就是装饰；
   现在它有了读者，而读者要的是事实，所以改由运行盖章而不是调用方转述
   （与 `_coordinates()` 那条"坐标不许从调用点穿参数"是同一个理由）。
3. 前端按**帧**分桶：轮号是每条会话各自从 1 开始计的，一条连接上现在流着两套过程，
   并到一起就是"子的第 3 轮长在父的第 3 轮上"。桶里装的仍是同一个
   `TranscriptState`、同一个 `applyPatch` —— 子没有第二套形状。

委派那一格里就地画子正在做的那几格，用的是抽出来的 `TurnBody`（父那一格走的就是它）。
§8 那条反向验证因此仍然成立：前端没有"子运行节点"这种类型，也没有为它写第二套渲染 ——
它只知道"这一格上有个指针，指针指向的那条会话的过程在另一个桶里"。
子的 `state === 'running'` 那一格会自己转圈，所以"在不在跑"也是数据，不是新标志。

两处如实记录：

- **这一半没有自动化测试**。仓库里没有前端测试设施（`tsc --noEmit` 之外什么都没有），
  所以分桶与就地渲染只由类型检查 + 那条 wire 封条（`DelegationPointer` 两侧同名字段）
  与后端的帧归属封条夹住。后端侧的契约是有化身的：
  `test_projection_out.py::test_a_childs_progress_rides_the_parents_stream` 与
  `test_two_children_do_not_blend_into_one_another`（真并发两个子，按 `session_id`
  分完再断言"两个子的正文各只出现在自己的那批帧里"）。
- **归属串了不会报错**：这正是那两条测试写成"逐家比对文本只在自己的帧里出现"而不是
  "帧数对得上"的原因 —— 串了的形状看上去完全正常。

变异 6 条全杀（`/tmp/mut_relay.py`）。其中 R1/R2/R3 是同一条接缝（"子没借道"）在
三个不同位置的断点，只算一条接缝、三处埋点：

| 变异 | 结果 |
|---|---|
| R1 `relay_queue` 传了但被忽略（子仍有自己的黑洞队列） | 杀 |
| R2 子运行没借道（调用点漏传） | 杀 |
| R3 借道时把父的队列换成 None | 杀 |
| R4 预览帧不盖归属（子的逐字预览画进父那一格） | 杀 |
| R5 投影帧不盖归属 | 杀 |
| R6 子运行顶着父的会话 id 出流（两家过程混成一谈） | 杀 |

### 10.16 零读者清理：删掉之后凭什么不会长回来

步 1–7 把"过程"这一件事收成了唯一权威，但仓里还留着大片**从投影重构之前就没人读**的代码。
这一节的判据只有一条：**一个 importer 都没有，就是没有** —— 而"有没有"必须按
`import` 形态数，不能按同名文本数（`rg -F "ProgressBar"` 会把 `IndexProgressBar` 算成引用，
`utils/api.py` 会被满仓的 `app.api.*` 误判成活着）。逐个符号复核之后：

**删了什么**（代码侧 77 个文件改动、整删 48 个，后端 29 / 前端 19；`+496 / −10395` 行，不含文档）

- 后端整模块：`artifacts`、`streaming/`（连同 WebSocket 通道）、`services/{preview,verification,
  email,minio,conflict_system,deepseek}_service`、`schemas/deepseek`、`init_deepseek_templates.py`
  + `start-dev.sh` 那步"启动时灌模板"（一条孤岛：脚本灌 `prompt_templates` 表，只有这个
  service 会读，而这个 service 零 importer）、`services/{outline,task}`、
  `utils/{api,paragraph_formatter,word_counter,recaptcha}`、`core/log_utils`、
  `middlewares/response_formatter`、`novel_services/schemas`、`sse/{README.md,frontend-example.ts}`、
  两个 migrate 脚本。
- **结果卡片链整条**：`result_materializer.py` + `endpoints/agent_results.py` +
  `StorageConfig.get_agent_results_dir`。它的死法值得单列：唯一写入方 `materialize()`
  零调用 ⇒ 两个只读端点**永远**返回 404 / 空列表，而且 GET 本身会顺手把空目录建出来。
  这与 §十一 里那条"整章 faiss 索引永远是空的"是同一个病灶，只是换了个房间。
- 后端符号：`events_of_type` / `conversation_history` / `token_stats` / `tool_calls`
  （四个派生视图，零读者或与现役实现重复 —— 跨轮上下文由 `conversation()` 现做收窄，
  记账的唯一上线形态是 `turn.metadata`，工具配对在 `transcript` 那一份里）；
  `SessionTokenStats.{reset, reasoning_ratio, content_tokens}`（`content_tokens` 是
  一个存下来的派生量）；`initialize_sse_queue` / `reset_sse_queue`（队列绑定的**唯一**
  入口收成 `set_sse_queue(q) -> 外层那一份`，`AgentRunContext` 也不再 import
  `_current_sse_queue` 这个私有名 —— 它此前伸手进了别的模块的下划线变量）。
- 前端：16 个零 importer 文件（P10 名单 + 结果卡片那三个 + `api/websocket.ts` +
  `stores/ui.store.ts` 等）+ `types/chat.types.ts`（随 `chat.store` 收窄变成零读者）+
  两个孤儿 css；`chat.store.ts` 从 448 行到 55 行，只剩"在看哪条会话 / 输入框 / 模型选择"
  —— **消息这个概念在前端已经没有本地归属了**，留着那份 store 就是留着"消息可以存在前端"
  这个假选项；`api/sse.client.ts` 删掉那条被 `connect` 整体覆盖、永远不可达的 EventSource
  分支（它的注释还写着"支持 7 种标准事件类型"，而 `EventType` 只有 4 种）。

**顺手修掉的四处真 bug**（都是"零读者"暴露出来的，不是猜的）

1. `TokenTracker.end_session` 生产零调用，而 `ws_agent` 每轮都 `start_session`
   ⇒ 进程级单例 dict 每聊一轮多一条永不回收的记录（子运行有 `settle_child_session`
   会 pop 自己那条，父的没人管）。现在在同一轮的 `finally` 里关账。
2. `record_llm_request` 一直有 `model` 形参，唯一调用点从没传 ⇒ `llm/request.model`
   恒为空串，"这段上下文发给了哪个模型"在事实源里问不出来。
3. `runtime.run()` 收尾那帧 `push_done` 推进的是**已经 break、再无读者**的队列
   ⇒ 它一句都没发出去过，前端真正收到的 DONE 一直产自传输层。删掉，结束只有一个产地。
   顺带一条前端侧的同类修复：旧 `SSEClient.disconnect()` 关的是那个从未建立过的
   EventSource，fetch 的 reader 没人中止 —— 点"取消"之后旧流还在往投影上并事件。
   现在 `disconnect()` 真的 abort 那条流。
4. `record_notice` 超阈值是**静默裁断**：一条 800 字的系统提示落进事件流时会变成
   500 字加省略标记，谁也不知道少了 300 字。notice 走的是"我们自己写的固定话术"这条路，
   超了 `_NOTICE_MAX = 500` 的语义是**这条提示已经不再是提示、而是正文**，
   该知道的是写文案的人，不是在一格 UI 上看见"这句话本来就这么短"的作者。
   现在裁断当场 `logger.warning`。
   这里刻意**不**学 `record_attempt` 那样把 `text_truncated` 一路送到 UI：那是要给
   一个今天零发生的场景先铺一条零读者的上线通道 —— 正是本节在删的那类东西。
   "裁"与"喊"两半各有化身（变异 C8「只裁不喊」、C9「只喊不裁」各杀一次），
   所以这不是"凭感觉选一种"，是两端都被钉住、不许偷偷换回去。

**刻意留着三样**（它们看起来像死代码，但不是）

- ~~`record_step` 与 `EventType.STEP_START/STEP_END` 常量~~ —— **步 9 已删**。
  当时留它的理由是"老会话的 jsonl 里有 step 事件，拿掉常量就会满屏假告警"，
  那个理由是活的；变的是前提：老会话按作者要求清空了。
- `DELEGATION_POINTER_FIELDS`：生产代码不读它，它是**跨语言对账封条**的锚点
  （后端元组 ↔ 前端 `DelegationPointer`，见 §10.13）。
- `transcript.py` 的 `merge_patch` / `new_state` / `state_to_transcript` / `patch_scalar_fields`：
  双路等值的参考实现，实时那条路与复核那次就靠它们对得上。

**没有当清理项顺手做的**（如实记录）

- `prompt_templates` 那张表还在：删表要 migration，属跨端竖切。
- `app/models/task_list.py` + 它的 alembic 迁移：表已建、代码零读写，同样要 migration。
- `TurnView.counts` 后端每轮算、前端零渲染：与上面两个"待产品决策"的字段（`GoalOp` 的
  四个只读不写的 op）一起，属于"要么接出 UI 要么删"的选择题，不是"没人读所以删"。
- `llm/request` 占单条会话文件约 62% 体积：它已经按 `_LLM_REQUEST_MSG_MAX` 逐条裁剪，
  再压就是要动"模型可见即已记录"这条 R1 约束，不在清理范围内。

**化身与变异**（探针跑完即删）

| 验收 | 可执行化身 |
|---|---|
| 删掉的模块不许被 import 回来 | `test_module_imports.py::test_no_dangling_reference_to_zero_reader_modules`（23 个模块名 + `StorageConfig` 上没有 `get_agent_results_dir`） |
| 那本账开了就得关 | `test_session_serialization.py::test_token_accounting_is_reclaimed_after_the_turn` |
| 一轮只有一帧 DONE | `test_session_serialization.py::test_exactly_one_done_frame_per_turn` |
| 第二个产地不许回来 | `::test_runtime_does_not_emit_its_own_done`（判据取"模块里没有这个符号"，注释里允许留 `push_done` 这个名字讲原因） |
| 请求要说是哪个模型 | `test_event_log.py::test_client_layer_recording` 里那条 `data["model"] == "deepseek-v4-flash"` |
| 队列绑定只有一个入口 | `test_sse_queue.py::test_per_run_queue_isolation` + `test_run_context.py::test_nested_run_context_restores_outer_bindings` |
| notice 超长要裁、裁了要喊 | `test_notice_lane.py::test_an_overlong_notice_shouts_instead_of_looking_short` |

变异 9 条全杀（`/tmp/mut_cleanup.py` / `mut_cleanup2.py` / `mut_notice.py`）：

| 变异 | 结果 |
|---|---|
| C1 调用点不传 model | 杀 |
| C2 关掉 `end_session`（回到泄漏） | 杀 |
| C3 运行侧重新 import `push_done` | 杀 |
| C4 传输层发两帧 DONE | 杀 |
| C5 `set_sse_queue` 只返回外层不绑定 | 杀 |
| C6 退出时清成 None 而非恢复外层 | 杀（由 `test_run_context.py` 抓到；投影出流那批测试**抓不到** —— 覆盖不均，如实记下） |
| C7 私有名 `get_sse_queue` 被改名（消费者即断） | 杀 |
| C8 notice 只裁不喊（回到静默裁断） | 杀 |
| C9 notice 只喊不裁（超长正文原样入库） | 杀 |

一个踩过的坑值得单独记：**删包只删文件、留下空目录，Python 会把它当 namespace package
照样 import 成功** —— 上面的封条第一次就是这么放过了 `app.streaming`。
空目录 git 不跟踪，所以它只在你这台机器上红。

前端这一半仍然**只有 `tsc --noEmit` 与类型镜像护着**（仓库无前端测试设施，与 §10.15 同一处
如实记录）：`chat.store.ts` 收窄、`sse.client.ts` 重写、`window.electronAPI` 收成一份声明，
改坏了只能靠类型检查与手跑界面发现。`skipLibCheck` 开着，两份 `interface Window`
里的同名不同型属性**不会报错** —— 那四份 `electronAPI` 声明就是这么各说各话活下来的。

### 10.17 步 9：删掉历史会话那一层，以及顺出来的两件事

作者的要求是"历史会话都删掉，不做兼容"。删完之后有两条不是"少几行"的收获，
所以单独记一节。

**一、兼容层不是被动的，它是会出错的。** 见 §10.6 改判。落地形状：

| 删掉 | 换上什么 |
|---|---|
| `Projector._adopt_legacy_call`（按到达顺序 + 同名猜配） | 只认 `call_id`；缺凭据 ⇒ 记 `missing_call_id`，那一格停在 running，结果另立一格 |
| `Projector._note_legacy_format` + `legacy_format` 诊断 | 同上（每条缺凭据的事件各记一次 —— 它不再是"整条流都是旧格式"这一件史，而是"这一条事件是坏的"这一件事实） |
| `ToolNode.legacy_pairing` + 前端类型镜像 + "旧格式"那枚 chip | 无（字段整个消失；跨语言形状对账那条封条会盯住两侧同步） |
| `record_step` / `EventType.STEP_START/STEP_END` / `_SILENT_EVENTS` 里的条目 / 事件时间线里那两个标签 | 无。缺一个类型不再"由 default 分支兜着"，而是走 `unknown_event_type` —— 现在它真的不会出现了 |
| 崩溃修复里"没有 call_id 就按名字配最早那条"的旁路 | 只认 `call_id`。留着它的后果是它可以把**错的那条**判成已配对，那一格从此永远不再被修 |
| `record_tool_call/record_tool_result` 的 `call_id: Optional[str] = None` | `call_id: str` 必填（result 侧收成关键字参数） |

**二、会话号有两个产地，而其中一个是猜的。** 起因是一条用户可见的故障：新建会话提示
`会话不存在: session-1788742448804`。查下去的形状是——

- 前端 `createSession()` 自己 `session-${Date.now()}` 造号（它不知道后端有没有这个文件，
  却把"这是后端的主键"这件事替后端决定了）；
- `ChatPanel` 那个"切会话就读投影"的 effect 对任何号都一样处理，于是刚造出来的号
  立刻 `GET /transcript` ⇒ 文件不存在 ⇒ 404 ⇒ axios 拦截器 `case 404: toast.error(...)`；
- 后端 `/chat` 自己也有一条兜底发号 `session_{uid}_{timestamp()}`。**两个产地、两种格式**，
  而前端那一格式的毫秒粒度在"两个窗口同毫秒各开一条会话"时会让两条对话写进同一个 jsonl。

收口：**号由后端发**（`event_log.new_session_id`，µs 时间戳，全仓唯一产地），
"新对话"在前端表达成 `currentSessionId = null`，第一帧带回真号时由 `useChatStream`
采纳并通知外围。`GET /transcript` 对不存在的会话**仍然 404** —— 这不是把端点改成
"查不到就折一份空的给你"：那样会把打错的号、删掉的会话、从没写过的号全画成
"这是一条干净的对话"，而"没有过程"与"没有这条会话"是两件事。

**三、顺手把两个客户端可控字符串的口子挡了。** `session_id` 直接拼成
`events/{session_id}.jsonl`，而校验此前只写在 `ws_agent_sessions.py` 里，
`/chat` 那条同样拿客户端给的号拼路径的入口**没有调用它**。现在判据住在
`event_log.is_valid_session_id`（谁把 id 变成路径，谁负责校验），
`open_session_event_log` 一律挡，端点把它翻译成 400。
判据要求以字母数字或下划线开头 —— 光有 `[\w.\-]{1,128}` 时 `..` 是能过的。

**化身**

| 验收 | 可执行化身 |
|---|---|
| 缺凭据要喊、不许猜 | `test_transcript_projection.py::test_a_call_without_credentials_shouts_instead_of_being_guessed` |
| 配对只认 call_id | `::test_pairing_uses_call_id_and_nothing_else`（故意排成"看起来该配上"：同名、紧邻、顺序顺） |
| 号是后端发的、且带得回来 | `test_session_serialization.py::test_a_brand_new_session_gets_its_number_from_the_server`（含续用同一条、非法号 400） |
| 不存在的会话仍是 404 | `::test_transcript_of_an_unknown_session_is_404_and_not_empty_200` |
| 忘传 call_id 写不出事件 | `test_event_log.py::test_credentials_are_not_optional_on_tool_events` |
| 号不能当路径用 | `::test_session_id_cannot_escape_the_events_dir` |
| 发号不许撞 | `::test_new_session_ids_do_not_collide`（2000 次全不同，且每个都过自己的白名单） |
| 兼容层不许长回来 | `test_module_imports.py::test_session_back_compat_layer_stays_gone`（含"前端镜像里也不许再提 `legacy_pairing`/`legacy_format`"） |
| 前端不许自己造号 | `::test_session_id_has_exactly_one_minter_in_the_frontend`（扫 `src/**/*.tsx?`，注释行豁免） |

变异 8 条全杀（`/tmp/mut_compat.py` / `mut_minter.py`）：M1 `/chat` 去掉校验、
M2 后端不发号、M3 结束帧不盖号、M4 路径拼接处去掉白名单、M5 `call_id` 回到可缺省、
M6 缺凭据不喊、M7 猜配旁路回来、M8 前端重新自己造号。

一处仍要如实记下：`/chat` 的号是**后端**发的，但采纳链路（`send` 传空号 → 收帧 →
写回 store → 阻止那个读投影的 effect 在流中途去 GET）只由 `tsc` 与变异夹着，
没有前端测试设施。手跑一遍"新对话 → 发第一句"才算真的验过。

### 10.1 本文写作过程中的三次自我纠正（记录以免被后来者当作既定事实重犯）

| 原判断 | 实跑结果 | 修正 |
|---|---|---|
| "`reasoning_steps` 是纯冗余，删掉即可" | 错。`thought` 全文在别处**不存在**（`llm/response` 只存 `reasoning_chars`） | 拆成两件事：删劣化副本 `actions`，把 `thought`/`reply` **升格**为 `assistant/attempt`（§2.2） |
| "无 callId 导致并发下**已经**错配" | 现象对、机理错。真实原因是 `next()` 取最早而非最近、且不消费；因此**不需要并发就已经错**，并发只是让它更显眼 | P4 改写为实测结论（§2.4），并因此否决了"复用 trajectory 当基座" |
| "多候选答复值得加，因为用户想要并行多角色" | 查清后否决。它牺牲跨轮上下文纯净度，且提案层已全额提供同一能力 | 改为 §4.4「主动不做」，transcript 只画叙述 + 提案引用 |

前两条是**读代码读不出来、跑一次才知道**的差别；第三条是**先想清楚"牺牲了什么"
才否掉的** —— 用户的诉求真实，但满足它的层选错了。本文其余断言同样按此标准：
凡给行号者皆实地 Read 过，凡"实测"字样者皆有探针复现（跑完即删）。

---

## 11. 风险（原两处「未决」已在 §11.1 定案）

| 风险 | 应对 |
|---|---|
| reasoning 全文持久化让 jsonl 膨胀，桌面端磁盘与 fold 耗时都受影响 | **已实测否证**（§10.12）：reasoning 占 2.1%，最长会话 fold 3.1 ms。ref 外置与折叠快照都暂缓；真出现瓶颈再做，硬要求是快照可删、事实源唯一 |
| 投影在后端 = 每次 UI 刷新都可能触发折叠 | §7.3 增量 + 只在事件到达时推 delta（不轮询重算）。实测：实时那条路从不重折，只有"打开老会话"量一次全量 |
| 前端拿到"结构变了"的 SSE 会整块白屏 | L3 的合并必须未知节点类型**降级为 diagnostics 可见**，不抛错（对齐 §3.1 第 8 条） |
| `presentation()` 要给 27 个工具补，工作量被低估 | 允许缺省为 `GenericToolNode`；按 §4.3 分档，优先补 `edit` 类（作者最该看清"改了哪里"） |

### 11.1 两个曾标"未决"的，现已决

**① `conclusion` 该不该是模型原文 —— 决：整条删除，改为四车道（§4.2 / §6.4）。**

给这个问题定案时先做了实测，结果本身就否掉了原设计：盘上 62 个工具轮里只有
**21 轮（33.9%）** 真的写了【阶段结论】。也就是说三分之二的时间里，这一栏靠
`→ tool_name` 兜底 —— 用户看到的"不符合预期"不是错觉，是 66% 的缺失率。

更深一层：这个字段**问错了对象**。它要求模型复述"查了什么、得到什么"，而后端从
`tool/call`/`tool/result` 知道得更准（含 `success:false` 的情况）。模型与事实冲突时，
面板可信度归零。所以定案不是"怎么把散文解析得更稳"，而是
**把这一栏拆成两条各归其位的车道**：`done` 完全由后端从事件流合成（100% 覆盖、
不依赖模型配合），`next` 用 `update_goal` 结构化声明（可修订、可核对）。
详见 §4.2 原则与 §6.4 删除清单。

**② 一份 turn 是否可能有多个候选答复 —— 决：不在 transcript 层支持（§4.4）。**

按"是否牺牲核心能力"评审，结论是**会**：跨轮上下文走 `conversation_history()` 只取
`role`/`content`，一个 turn 携带 N 份候选答复会让模型把备选稿读成"我依次写过的历史"，
直接污染一致性依据。而候选语义提案层已全额提供（`list_pending` 天然 N 份、
逐处可适用性判据、采纳/放弃/可编辑），`pending_review_note` 的存在目的就是防
"模型看不见待审稿而重提同一处改动"—— 加 `answer_anchors[]` 恰好会造成那个失效。

**定案：1 份叙述 + N 个提案引用。** 若将来确有"同屏比较 N 份完整候选稿"的产品需求，
它应作为提案层的能力（多提案 + 并排 diff 视图）扩展，而不是 transcript 的答复锚点。

---

**文档版本**：v1.2 / 2026-10-09。v1.0 立规格；v1.1 依实测（§1.0）补四车道模型（§4.2）、
领域语言映射（§4.3）、否决多候选答复（§4.4）、进度来源定案（§4.5）、goal 车道接通方案
（§6.5）、【阶段结论】链路删除清单（§6.4），并将 §11 两项未决定案。
v1.2 只补两处"代码早已在用、事件表没跟上"的登记：`notice` 的主题清单漏了 `style`
（v1.12 起在播报），以及新增的 `nonchapter/write`——它是**第一个刻意沉默的业务事件**，
投影不画节点，理由与读者见 creation-scenarios §6.13。
§1 现象、§1.0 实测与 §2.2 字段核对均基于 `refactor/agent-concurrency-foundation@709c02a54`；
harness 侧证据基于 `d347e70390`。
