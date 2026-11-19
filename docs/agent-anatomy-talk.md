# 拆解一个会动用户文件的 Agent —— 从产品切入，讲零件与踩坑

> 这份文档是**给同事做内部分享用的讲稿包**，也是可以直接投喂给 PPT 生成模型的素材。
> 默认 40 分钟 / 18 页，含一张 20 分钟压缩版。
>
> 全部事故引文逐字摘自本仓代码注释与 `ARCHITECTURE.md`，出处写在每条后面。
> 引用纪律沿用本仓那条：**行号会漂，以符号为准**——页面里写类名/函数名，不写行号。

---

## 〇、这场分享要守住的一条线

**风险**：从产品切入，讲三页就变成"我做了一个能写小说的 Agent"的功能巡展。

**守线机制**：每一页强制四段式，缺一段不许上片。

| 段 | 写什么 | 硬约束 |
|---|---|---|
| ① 产品现象 | 用户在界面上看到的一句话 | 只许一句，不展开功能 |
| ② 背后零件 | 模块 / 判据 / 数据结构 | **必须出现类名或函数名** |
| ③ 不做会怎样 | 本仓注释原文记录的真实事故 | 必须是**发生过的**，不许假想 |
| ④ 你带走的规矩 | 一句可迁移的祈使句 | **不许含本项目专名** |

**三条红线自检**（做 PPT 的模型也要遵守，放在首页与末页各一次）：

1. 某页删掉所有代码符号后仍然成立 → 它是功能介绍，重写。
2. ③ 那段事故如果"只是可能发生" → 删掉，去仓库里换一句真发生过的。
3. 一页只讲一个零件对一条事故。同时讲两个，同事记住的还是 0 个。

**听众该带走的东西**（不是"你做了什么"）：
一个 Agent 要分成**五层**才敢让它动用户的文件，外加**两个跨层专题**。每层缺一次，都会以一种"界面看起来完全正常"的方式发生。

---

## 一、骨架：五层 + 两个跨层专题

| 层 | 它回答的问题 | 本仓实现（符号名） | 不做会怎样（一句话） |
|---|---|---|---|
| **L1 事实源层** | Agent 干过什么，谁说了算？ | `event_log.SessionEventLog`（append-only JSONL）→ `transcript.Projector/fold_session` → `transcriptStore.applyPatch` | 同一份"过程"被折叠三遍，三份代码必然不一致——**与谁写错无关** |
| **L2 循环层** | 它什么时候停？ | `agent_node` 的 `for round in range(MAX_TOOL_ROUNDS)` + `task_done` + `COST_BUDGET_RMB` 熔断 + 截断分诊 + 取消树 | 步数上限不是控制器：20 轮"根本不叫安全网，它是常态出口" |
| **L3 上下文层** | 它这一轮眼前有什么？ | `PromptRegistry` + `providers/builtin` 注入段 + `message_compactor` 三阶（交接 / L1 滑出 / L2 蒸馏）+ `craft/loading` 装载账本 + `summary/understanding.Coverage` + `world_bible/readiness` | 提示词里那句"强制"从来没人背书：实测只有 27.3% 的动笔轮真读过规则 |
| **L4 工具与副作用层** | 它的手伸到哪里、要不要拦？ | `tools/loader` + `ToolRegistry._run_pipeline` + `tool_runner` + `bound_tool_result` + `sanitize_messages_for_api` + `file_tools._chapter_write_gate` / `_punctuation_only_guard` + `world_bible/assets` 三道防线 | "工具当场回报写入成功"，3299 字静默丢了两天 |
| **L5 归属层** | 这一下算谁改的？ | `chapter/chapter_proposal` 改动账本 + rejection ledger + `analytics/decisions` 作者决策台账 + `change_task` 整轮撤回 + `notice` | 作者拒 → AI 再提 → 作者再拒；或把作者的点击记到另一个运行头上 |
| **专题 A 并发与运行环境** | 同时跑两个会怎样？ | N20 五处"状态挂错粒度"、`AgentRunContext` 捕获-恢复、会话锁、`resolve_wire_config` 的三方分工 | 子运行在另一本书上干活，却读到用户刚切换过去的那本 |
| **专题 B 可验证性** | 你凭什么说它是对的？ | `scripts/release_gate.py` 十三步 + lint 台账棘轮 + AST 封条 + 每条判据配变异测试 + 九次跨机器真跑 + `suite_tail` | 一台机器上永远绿的判据，等于没有那条判据 |

---

## 二、逐页讲稿（18 页）

### P1 封面

- 标题：**一个会动用户文件的 Agent，分成几层才够安全**
- 副标题：从小说 IDE 的产品面拆到零件，以及每一条零件是怎么被打脸打出来的
- 底部一行：全场 18 页，每页四段式：现象 / 零件 / 事故 / 规矩

### P2 冷开场——这个名字里没有的东西

- 现象：包叫 `backend/app/langgraph_agent/`。
- 零件：里面**没有 LangGraph**。`ARCHITECTURE.md`：「三条都已被证伪并删除，`grep -rn "from langgraph" app` 零命中，`pyproject.toml` 里既没有 `langgraph` 也没有 `langchain`」；「至于图本身：只剩 `START → agent_node → END` 的直线，`StateGraph` 提供不了任何分支价值，最后连图对象都不构建了」。
- 事故：三个假设（Checkpoint 持久化 / SSE 流式协议 / 图编排）全部被实测推翻，代价是一整层抽象消失，退化成一个 for 循环。
- 规矩：**框架名不是架构。先证明"分支价值"存在，再决定要不要图。**
- 讲法：这一页把全场基调定下来——后面每一页都在回答"那零件到底是什么"。

### P3 全场地图

- 用第一节的表；建议做成一张分层图（图 1）。
- 讲法：只讲三句话——五层各自回答什么问题；专题 A/B 跨所有层；「今天不讲产品，讲这五层缺一次会怎样」。

### P4 L1 事实源层：现象与零件

- 现象：作者刷新页面，"AI 刚才干了什么"的过程面板一个字没少。
- 零件：`event_log.SessionEventLog`（唯一事实源，落 `{作品}/.novelai/agent/events/{session_id}.jsonl`）→ `transcript.Projector / fold_session`（唯一折叠处）→ `sse/service.install_projection_sink` → 前端 `transcriptStore.applyPatch`（**只做合并，不做折叠**）；DONE 之后前端再 `GET /sessions/{id}/transcript` 复核。
- 关键设计：预览与事实分离——SSE 的 `content/thought` 是逐字预览**不是事实**，事实是随后落地的 `assistant/attempt`、`assistant/message`。
- 规矩：视图必须是事实源的纯函数，所以"读完流再对一次账"是免费的正确性。

### P5 L1 事实源层：事故与规矩

- 事故一（原文，`transcript.py` 模块头）：「过程一旦被折叠两次，就必然不一致。此前同时存在三份折叠 —— Python 保存期（ws_agent 的 collected_events）、TS 实时期（useChatStream.handleSSEEvent）、Python 分析期（event_log.trajectory）。**三份代码不可能长期一致，P2/P3/P9/P12 全是它的必然结果，与谁写错无关。**本模块是第四份，也是最后一份。」
- 事故二：`tool/call` 必须记在**派发之前**——「若在结果出来之后才记，卡死的工具就零痕迹」，于是 `running`（有 call 无 result）与 `lost`（同上且 turn 已收尾）都能从事件流派生，不需要另设事件。
- 事故三：配对只认 `call_id`。「按下标配对是**必然**错的，不是偶尔错」（同轮多工具是 `asyncio.gather` 并发）。还有一条按名字兜底的旁路被删：「留着它的代价不是"多几行"，是它可以把**错的那条 call 判成已配对，于是这一格永远不再被修好**。」
- 规矩（可整片引用 `transcript.py` 的三条纪律）：① 纯函数、永不抛错，坏行折成 diagnostics 且不静默丢；② **状态靠派生，不存字段**；③ 折叠只认事件流派生的坐标，不猜、不数数组下标。
- 补充规矩：未知就是未知——「running / lost 的成败是**未知**，不是 False：把卡死的调用记成"失败"等于**替作者下结论**。」

### P6 L2 循环层：现象与零件

- 现象：一句"把第三章重写"，它连续读四章旧文、动三次笔，然后自己收尾。
- 零件与出口：主出口两根——`task_done` 被显式调用、无 tool_calls 且有实质正文；安全网一根——80 轮 `for-else` 兜底总结；熔断两根——成本（`COST_BUDGET_RMB=3.0`，到 80% 先注入收尾指令）、空转与输出截断分诊；取消——协作式 break（不是抛 CancelledError），`turn_status` 四态 `interrupted > truncated > failed > completed`（粘性优先级）。
- 规矩：**出口要分主次**。写代码时把"步数上限"当出口，等于把正常任务当异常。

### P7 L2 循环层：事故与规矩

- 事故一（原文，`agent_node.py` 的 `MAX_TOOL_ROUNDS` 注释）：「为什么从 20 抬到 80……**但 20 根本不叫安全网，它是常态出口**：一次都没读原文、没做跨章核对的整章创作能在 20 轮里塞下，而"读三章旧文再动笔"的正常流程立刻就撞墙。收口交给下面两根更准的闸（成本熔断 + 上下文压缩阈值），它们才分得清"这任务真需要这么多步"和"这循环跑偏了"。」
- 事故二（成本口径算错方向，同文件）：「原先的口径是 prompt_tokens + completion_tokens，而 prompt_tokens 里绝大部分是**缓存命中**——DeepSeek 命中 0.02 元/M、未命中 1.0 元/M，差 50 倍……**旧口径在惩罚最便宜的那件事**：一次 20 轮、每轮 150K 上下文（80% 命中）的重活实际花费约 0.77 元，却会在第 4 轮就撞掉 500K 的帽（此时真实花费不到一毛）。」
- 事故三（兜底自己也会坏，同文件）：「原先 `max_tokens=2000` + `reasoning_effort=max` 是主循环同一 bug 的第二现场：思考与正文共享预算，2000 往往连思考都不够填，**兜底本身就会截成空输出**」；另有一处「200 的预算在 thinking 默认 enabled 下会被 `reasoning_content` 吃满 → content 空 → 历史静默丢失」。
- 事故四（闸看着存在其实从不落下，`message_compactor.py`）：「以前还要求"轮数 ≥ 15"，而它挂在 `MAX_TOOL_ROUNDS=20` 的帽下 —— 意味着**交接实际从来没有触发过**……留着那条只会让这道闸**看着存在、其实从不落下**。」
- 规矩：**思考与正文不要共享预算**；成本要用钱计而不是 token 计；**每个阈值都要检查它可达**——不可达的闸是装饰，还会骗过下一个读代码的人。
- 另一条（硬停的代价）：两道熔断「都**只是注入提示、不中断循环**……硬停会把已经烧掉的钱和已经写了一半的正文一起作废」。

### P8 L3 上下文层：现象与零件

- 现象：作者问"你还记得我第一章埋的那个伏笔吗？"；面板上那句"⏳ 已理解 0/3 章"。
- 零件：
  - 注入：`PromptRegistry` + `providers/builtin.py` 的注册段（`current_time` 必须排首位且只能待在 user turn / `foundation` / `story_so_far` / `recent_summaries` / `character_state` / `outline_context` / `index_coverage` / `quality_debt` / `style_baseline`）；**清单不在代码里写死**，由 `prompts/capabilities/*.json` 的 `context_sections` 声明。
  - 压缩：`message_compactor` 三阶——交接（token_ratio ≥ 0.85，**只看压力不看轮数**）、L1 滑出（≥ 0.80，逐字额度 = 窗口×0.16，切点只落轮次边界）、L2 蒸馏（Flash 模型压成"进度状态"）；溢出恢复 `compact_after_overflow` 只在 provider 明确回 400 超长时触发。
  - 记账：`estimate_messages_tokens_hybrid`（用上一次响应 `prompt_tokens` 的权威值 + 新增估算），配套 `_reset_api_baseline`。
- 事故一（注册 ≠ 挂载）：「`quality_debt` 曾注册在 BUILTIN_SECTIONS 里却没被任何地方挂上：每章的审计照跑、债照记，**模型一个字都没收到**。**注册 ≠ 挂载**——产地与挂载地各写一遍，漏一遍就静默一次。」
- 事故二（反向：挂了没有生产者）：7 个叙事追踪字段整块删除，理由是「它们会造假……**一句永远不存在数据来源、却永远以事实口吻出现在上下文里的话**」。「'注册 ≠ 挂载'有两种坏法：挂上没人写的段，和写了没人挂的段。判据是同一个：**一段注入必须有一个真的生产者**。」
- 事故三（承诺了一节却是空的）：大纲段「那本书盘上有 6 卷大纲，但它没有 `arcs` 这一层 ⇒ 这里**渲染 0 字符**；而同一份文件在另一处被判成"有 6 条"，紧挨着还写着「内容见「创作大纲」那一节，这里不重复」 ⇒ **模型先被承诺有一节，翻到那一节是空的**。」
- 事故四（缓存与预算）：「L2 状态是动态内容，**绝不能写进 system 消息**——否则每次压缩后 system 前缀变化，DeepSeek 前缀缓存全部 miss，每次请求全量计价」；「阈值从 50% 抬到 80% 的理由很直接——**0.5 等于把一百万的窗口当五十万用**」；能力级工具裁剪被否：「`tools` 序列化后位于最前，**动它就等于废掉其后全部缓存**——而命中价是未命中价的 1/50」。
- 规矩：**每一段注入都要有真的生产者和真的读者**；动态内容不进可缓存前缀；预算算术要拿"缓存命中价"换算成钱。

### P9 L3 上下文层：那条"强制"——全场最值钱的一页

- 现象：作者听到 AI 说"已按写作规则检查过"。
- 零件：`services/craft/loading.py` 装载账本（从事件流现折"本轮读没读过 `rules/`"）+ `file_tools._craft_loading_reminder`（写正文回执尾部追加提醒）。
- 事故（原文，`craft/loading.py` 模块头，逐字）：
  - 常驻提示写着：`[写作规则] 强制规则文件，创作/修改对应场景时 read_file 加载。`
  - 「它自称「强制」，而**全仓没有任何一处代码知道这一轮读没读过** `rules/` —— 所以那句话从来没有背书。实测（7 份会话事件流、`read_file` 血缘去重后 274 次）：做了正文级写入的轮次里，只有 **6 / 22 = 27.3%** 在本轮读过任何工艺料；读过的那些轮**全部是先读后写** ⇒ 病灶不在「读得太晚」，在「根本没想起来读」；措辞同源的 `[写作规则] 强制…` 被读 **13 次**，而 `[写作参考] 按需 read_file…` 只被读 **5 次** ⇒ 「强制」这个词真的在改变行为 —— 正因如此，它不成真时伤害最大：模型会以为自己按规则写过，作者听到的就是「已按写作规则检查」。」
  - 提醒文案本身：「读不读由你定，这不是拦截；但**没读过就别在回答里说「已按写作规则检查过」**，那句话说的是你没有的东西。」
- 三条设计（可直接做要点）：① 状态不新建，从事件流现折（**不存在第二份事实**）；② 口径是「本轮」不是「本会话」（读过的正文会被 L1 滑出与 L2 压缩掉）；③「哪几份规则适用」不自己编，去读 `rules/*.json` 的 `activation.chapter_range`——那是那个字段的**第一个生产者**（此前全仓零读取方）。
- 规矩：**提示词里每一句承诺，都要有一个能重算的账本兜着**；另一侧同样硬：**没有源头的字段不许接**（接它等于复活一个没有源头的数据）。
- 讲法：这页是"产品是壳"的最佳注脚——界面上是一句话，壳里是"没人知道有没有发生过"。

### P10 L4 工具层：现象与零件

- 现象：模型能搜、能读、能改，一轮里并发跑好几个工具。
- 零件：30 个工具（实测口径两条，互相印证：`auto_load_tools()` 返回 30；按目录清点 `atomic` 20 / `knowledge` 8 / `web` 2）；唯一注册路径 `tools/loader.auto_load_tools()`；`ToolRegistry._run_pipeline`：NOT_FOUND → skill 禁用 → 参数校验 → `loop_guard`（同签名 ≥3 次拦截，只读工具豁免）→ pre-execute 瀑布 → 工具本体 → post-execute 瀑布 → executed 广播；`ToolResult` 带类型化错误码 + `grade` 数据可信度 + `message`(给模型读) + `data`(结构化)；`to_schema()` 里 OBJECT 参数强制 `additionalProperties: False`；消息链合法性由 `sanitize_messages_for_api` 三遍扫描兜住。
- ⚠️ **两套口径别混**（讲这页时最容易翻车，也是好素材）：目录（`atomic` / `knowledge` / `web`）是**代码住在哪**；`ToolCategory` 是**这一只手动不手动**，实测 READ 12 / MUTATE 8 / INSPECT 6 / SEARCH 2 / RUN 1 / INTERACT 1。闸门、`loop_guard` 的只读豁免、写侧三道防线认的都是后者——**"它在目录里属于 atomic" 对安全判断一个字都不说**。
- 结果三级裁剪（这张表很值得单独做半页）：

| 层 | 位置 | 预算 | 性质 |
|---|---|---|---|
| 渲染 | `tool_runner` | `content > 8000` 才对称截断（带申报） | 可恢复（分页续读） |
| 入历史 | `message_compactor.bound_tool_result` | 20000 字，`read_file` 豁免 | **溢出落盘**，回执给可续读路径 |
| 事件流存储 | `event_log.record_tool_result` | 4000 字 | 带 `truncated` / `total_chars` 强制申报 |
| UI 展示 | `transcript._RESULT_INLINE_MAX` | 600 字 | 刻意小于存储上限，并申报 |

- 溢出回执文案（原文）：「本次输出全文已存到 `{路径}`，用 `read_file(file_path=…, offset=…, limit=…)` 续读。这是工具输出缓存，不是作品内容，检索不会命中它。」
- 规矩：**每一层裁剪都要申报自己裁了多少**；被截断的不许长得像完整的。落盘缓存必须声明"检索不会命中它"，否则模型会把自己的缓存当作品反复读。

### P11 L4 写侧闸门：AI 的手伸到作者的文件（配 图 3）

- 零件：`file_tools._chapter_write_gate`（三条规则各堵一类静默失效）、`_punctuation_only_guard`、`world_bible/assets` 三道防线 + 唯一写入口 `WorldBibleStorage.save_module`；纪律「判在副作用之前」（本仓叫契约 35：一个产地、几个执行点、判在副作用之前）。
- 事故一（原文，`_chapter_write_gate`）：「曾经真实发生的是它为'排在第 1 章之前的序章'写了 `chapters/chapter_00000.md` —— 索引按 glob 抓到这个文件却解析不出编号（编号从 1 起），于是它既不在列表、也不在检索/L1/图谱里，**而工具当场回报"写入成功"。内容 3299 字，静默丢了两天。**」
- 事故二（孪生文件，同文件注释）：「模型猜裸名 `edit_file chapters/chapter_00002.md` 报"文件不存在"，glob 学到真名之后却又改用 `write_file` 写裸名 —— write 不要求文件先存在，于是闸门放行，凭空多出第二个文件……两份里被读到的是哪份**全靠文件名排序**（`.` 恰好排在 `_` 前面 ⇒ **赢的永远是手写那份**）。」
- 事故三（编排层替工具猜副作用，`agent_node._chapter_write_effect`）：「旧写法是 `chapter_no_from_path(tool_args["file_path"])`，而 `create_chapter` 压根没有 file_path 参数——反推得 None，于是"通知前端重拉列表"和"质量审计"整块静默跳过。结果是 **AI 回报"章节已生成"、盘上数据全对，作者却刷新半天也看不见**……这类"编排层替工具猜它改了什么"的**猜错没有任何一处会发现**。」
- 事故四（不分对象的护栏 = 假警报）：「护栏原先不分工具地一律校验，于是**每一次局部改写都会注入一条假的"⚠️ 缺少 # 标题，请立即用 edit_file 修正"——模型真照着补，就把第二个 H1 插进了段落中间**。」
- 事故五（异常被咽掉那一层就是产床，`tools/loader._frozen_names`）：「冻结产物里 `Path(__file__).parent` 这个目录**不存在**……原实现直接 `FileNotFoundError`，而**这个异常被上层 try/except 咽掉，于是发布包"启动成功"却一个工具都没注册**……**读不到就抛**：宁可启动失败，也不让一个没有工具的写作 Agent 照常应答、只是每个落盘动作都 silently 失败。」
- 规矩：**副作用由工具自己申报**，不许上层反推；**判据判在副作用之前**——被拒的那次写入连基线都不该留（「留一份基线等于在 `.history` 里记一笔"AI 改过这一格"，而它一个字都没改」）；**吞掉异常的那一层就是 bug 的产床**。

### P12 L4 作者资产三道防线（一页讲完"为什么不互相替代"）

| 防线 | 零件 | 管什么 | 原文 |
|---|---|---|---|
| 一（覆盖前落基线） | `file_tools._asset_baseline_before_overwrite` + `BaselineUnavailable` | 覆盖了也能复原 | 「**存不下就抛**：调用方必须中止那次覆盖。一份没有基线的作者资产被 AI 整份盖掉…」（`world_bible/assets.py`）；「于是"有备份"这件事在失败的时候与成功的时候长得一模一样」（`world_bible/storage.py`）；清理按文件名而非 `st_mtime`（`copy2` 会带来源 mtime，「刚落的基线排在最旧、被删掉，而覆盖照样成功」） |
| 二（陈旧副本不许整份盖回） | `WorldBibleStorage.fingerprint`（size + `st_mtime_ns`）→ `AuthorAssetOutOfDate` → 409 | 覆盖根本不发生 | 文案「你手上这一份是旧的，这次保存没有执行，请刷新后重做」 |
| 三（读不懂的那份不许被换掉） | `AuthorAssetUnreadable` + `_read_partition` | 静默覆盖 = 毁灭 | 「**读不懂与没有是两件事**」 |
| 补（采纳态不许 agent 自填） | `fill.SYSTEM_FIELDS`、`outline_edit._reject_system_fields`、`assets.adoption_flip_reason` | 第二个家 | 「agent 只要写 `"adoption":"approved"` 当场变作者已采纳，而作者根本还不知道」 |

- 规矩：**两道各管一件事，不互相替代**（`docs/launch-checklist.md` 原文：「**两道各管一件事，不互相替代**：基线管"覆盖了也能复原"，409 管"覆盖根本不发生"」）；可达性封条要跟着加——「新开一条能整份盖写作者资产的路而忘了把 409 原样透传，测试当场红」。

### P13 L5 归属层：一次语义翻转（本场最有争议的一页）

- 现象：AI 改正文**直接生效**，编辑器里逐处「收下 / 退回」。
- 零件：`chapter/chapter_proposal`（改动账本 + 反向 hunk）、`proposal_landing`（退回唯一实现，三端点共用）、`change_task`（整轮撤回）。
- 事故（原文，`chapter_proposal` 模块头）：旧语义是**写入被推迟**——「推迟写入这条路有一个无法回避的代价：**AI 看不见自己刚改的东西**。`read_file` 读的是磁盘，而磁盘被扣在原文上……于是同一轮内"改开头 → 按新开头改结尾"必然断链，它只能拿原文重写整章，每重写一次多挂一份互斥记录，攒到 `MAX_PENDING_PER_CHAPTER=20` 时 `create` 直接抛错、工具当场失败」；「把"先批后生效"扩展到所有章，得到的是一个会失忆、会自相矛盾、会死锁的 agent，和一个同一章挂着 12 份互斥稿子的审阅界面——比作者原先抱怨的"看不见改动"更糟。」
- 翻完之后：「作者要的从来是「但凡改动必然让我知道改了什么」，不是「必须我先点头才准生效」。这两件事在旧语义里被绑成了一件，拆开就是现在这套：**落盘保证 AI 不失忆，记账保证作者不遗漏，退回保证作者随时能否决。**」
- 规矩：**"让作者知情"与"由作者批准"是两件事，绑成一件会同时毁掉两者**；派生数据被直接写 = 下一次重算把作者改的东西抹掉（`story_state` 那三条理由同律）。

### P14 L5 台账、撤回与归属

- 零件：rejection ledger（`prop_` / `rej_` 前缀，每章限量）；`analytics/decisions`（四类原料全在既有事实源，**零新增存储、只读**）；`change_task` 撤回三层 = 正文 + 账目 + 对话作废；归属 `current_attribution`。
- 事故一：「作者拒、AI 再提、作者再拒——这就是 R3。留一份 `rej_` 记录是唯一能对称补上的办法。」
- 事故二：「一次失败的写入留下一条'AI 改过设定'，**比什么都不记更糟**——护栏将来会依据一条根本没发生的变化去拦人。」（⇒ 埋点时机必须是**落盘成功之后**）
- 事故三（归属记错人）：「不要在采纳提案的 HTTP 端点里调它：那一刻不在任何轮次之内……或更糟——**撞上另一个正在跑的 Agent 的轮次，把作者的点击记到别人头上**。」
- 事故四（两份实现漂开）：「两份实现里改了一份另一份没改，结果就是同一个动作点按钮成功、走另一条路半写。」（规矩：**绝不半成功报成功**）
- 事故五（撤回的语义）：「**撤回的代价从来不该是别人失忆**」；以及"有人正在写时绝不修复"——「给它补一条 closer 等于**往事实源里写一件没发生过的结论**」。
- 规矩：拒绝要有记忆；归属必须在副作用发生的同一上下文里确定；**派生层只可重算、不可直写**。

### P15 专题 A：并发——五处状态挂错粒度（N20）

- 钩子：分支 `refactor/agent-concurrency-foundation` 对应 `ARCHITECTURE.md` 的 N20——「五处进程级/实例级可变状态**挂错粒度**，使"同进程并发两个 Agent 运行"从原理上不可能成立」。

| 病灶 | 症状（原文要点） | 现在的解 |
|---|---|---|
| 流式结果挂在按模型名缓存复用的 Provider 实例上 | 「同模型的两次并发流式调用会互相覆盖，后开始的那次读到前一次的响应。**这个缺陷不依赖任何新架构就能触发**」 | `StreamResult` 每轮新建，由调用方持有 |
| 压缩池是模块级单变量 | 「并发运行的两个 turn 会互相把对方的缓冲清掉」 | `CompactorState` 挂进 `AgentRunContext` |
| `__aexit__` 把 contextvar 置 `None` | 「退出时一律置 None 会让子运行的退出把父运行的绑定一起清掉，父的后续轮次读到 None 且不报错」 | `__aenter__` 捕获外层、`__aexit__` 逐条恢复 |
| 作品路径在工具/提示词层现读全局单例 | 「全局单例只表示『界面上开着哪本书』，不表示『这次执行在哪本书上工作』……**子运行在另一本书上工作，却读到用户刚切换过去的那本**」 | `current_project_path()` 成为读与写两侧唯一路径权威 |
| 取消注册表一会话一个 task 且不认父子 | 「第二个注册者会顶掉第一个……父取消时它成为无人管辖的孤儿」；不级联则「父的连接断了、子还在后台一轮轮生成——**那既花用户的钱，又往用户的作品目录里写东西，而且没有任何界面能再取消它**」 | 取消注册表成树 + 一会话多 task |

- 另两处补齐：POST /chat 的会话临界区（「此前这把锁只管着 DELETE 与 fork，**最该串行化的写入路径反而裸奔**」）；notices 的分消费者游标（「共用一份游标时，**谁先读谁就替所有人『看过』了**」）。
- 顺带一条 session_id 的教训（`clock.unique_stamp` 的由来）：「`%f` 那 6 位**不是分辨率，是格式**……那台机器的 `datetime.now()` 只有系统 tick（≈15.6 ms）的粒度，2000 次发号只落在 200 个不同的串上……**撞号 = 两个窗口的对话写进同一个 `{session_id}.jsonl`，两条过程交错成一谈而作者看不见**」。
- 规矩：**每次运行必须自带状态**；嵌套资源退出是"恢复外层"不是"清空"；取消要是一棵树；**身份号不能只信墙上钟**。

### P16 专题 B：可验证性——凭什么说它是对的

- 零件：门禁 `scripts/release_gate.py` 十三步（红则**一个包都不产出**，且**不留 skip 开关**——「有开关的门禁在内测期一定被用来赶工，而它的价值恰恰只在赶工的时候」）；lint 台账棘轮（只减不增，键形状是 `文件|规则` 而不是总数，防"修一条 + 引入一条"混过去）；封条用 AST 认动作、**不许文本扫**；**每条判据配变异测试**（故意改坏必须红）。
- 读数本身的三次演化（这条最适合讲"工程纪律也是产品零件"）：
  1. 「最后三行是三个**计数器**（skipped / todo / duration_ms），连"哪一条挂了"都不说」→ `suite_tail` 改成点名；
  2. 「`×N` 说数量、原文说性质、**名字说位置**——缺了名字那一维，下一轮就还是"改一条、再跑一轮"」→ 每组列全测试名；
  3. 「`skipped` 不是 `passed`：读数里不许把"没验"洗成"已验"」→ 判不了也要点名并带理由。
- 跨机九次真跑换到的律（可直接引原文）：
  - 「**本机执行不到的东西，必须把另一台机器的形状搬进本机判一次**」（`PureWindowsPath` / `system=` / `locate=` / 粗钟夹具四种种法）；
  - 「**误报的下一步一定是放宽判据**，所以宁可从窄处起」；
  - 「**先怀疑尺子，再改代码**」——「最贵的不是那次假红，是它引来的修法：对着假红放宽判据或 `--update`，就是把棘轮掏空」；
  - 「**慢到没人跑的判据等于没有那条判据**」；
  - 「**没人扫的射程等于没有那条判据**」；
  - 「**扫描面为空不算通过**」；
  - 「**诊断可以失败，故障处理不行**」（`agent_node` 里那句 traceback 事故）。
- 规矩：**一条从没被打红过的判据，你不知道它在守什么**；绿不等于验过，"判不了"必须自己说出口。

### P17 收束图：一次对话走完七层

- 用 图 2（时序图）。讲法：沿一条请求走一遍，每跳一层报一句"它这一跳缺了会怎样"。

### P18 收尾：一张踩坑地图 + 一句话

- 用 图 4（象限图）：横轴 = 发现代价（本机可见 → 只有另一台机器看得见），纵轴 = 用户代价（吵 → 静默错误）。**左上/右上越靠右上越贵**：静默且本机照不出。
- 结尾**不放**"总结与展望"，放这一句：

> **这些坑没有一个是"不知道"造成的，全都是"没被读过"造成的**——所以最后一层不是框架，是可验证性。

- 附全场公理（每句都出自仓内注释，可作末页小字）：
  1. 一个事实一个产地，并且产地自己说清它是谁；
  2. 注册 ≠ 挂载；挂载 ≠ 有生产者；
  3. 凡后端已知的，绝不让模型（或任何一层）转述；
  4. 多提醒是错得轻的那一边；宁可少承诺，不说没发生过的事；
  5. 诊断可以失败，故障处理不行。

---

## 三、四张架构图（Mermaid，可直接渲染）

### 图 1｜分层架构（主图，P3）

```mermaid
flowchart TB
  U["产品面：编辑器 / 过程面板 / 待采纳 / 版本历史 / 大纲画布 / 设定面板"]
  subgraph L5["L5 归属层 —— 这一下算谁改的"]
    P1["chapter_proposal 改动账本"]; P2["rejection ledger"]; P3["decisions 作者决策台账"]; P4["change_task 整轮撤回"]
  end
  subgraph L4["L4 工具与副作用层 —— 它的手伸到哪里"]
    T1["ToolRegistry 瀑布管道"]; T2["结果三级裁剪 + 溢出落盘"]; T3["sanitize_messages_for_api"]; T4["写侧闸门：编号 / 标点 / 资产三道防线"]
  end
  subgraph L3["L3 上下文层 —— 这一轮眼前有什么"]
    C1["PromptRegistry 注入段"]; C2["message_compactor 三阶"]; C3["craft 装载账本"]; C4["理解闸门 / 就绪度"]
  end
  subgraph L2["L2 循环层 —— 它什么时候停"]
    R1["agent_node for-round"]; R2["task_done 显式完成"]; R3["成本熔断 + 截断分诊"]; R4["取消树"]
  end
  subgraph L1["L1 事实源层 —— 谁说了算"]
    E1[("SessionEventLog append-only JSONL")]; E2["transcript.Projector 折叠"]; E3["前端只做合并"]
  end
  U --> L2; L2 --> L3; L3 --> L4; L4 --> L5; L5 --> L1; L1 -.->|投影| U
  A["专题 A 并发与运行环境：一次运行一份状态 / contextvar 捕获-恢复 / 会话锁"] -.-> L2
  A -.-> L4
  A -.-> L5
  B["专题 B 可验证性：门禁十三步 / 台账棘轮 / AST 封条 / 变异测试 / 九次跨机真跑"] -.-> L1
  B -.-> L2
  B -.-> L3
```

**版式**：五层竖排，越靠事实源颜色越深；两个专题用虚线框放右侧，跨层连线。**每层标题只写"它回答的问题"**，零件名用小字——让人记住分层而不是记住类名。

### 图 2｜一次对话的时序（P17）

```mermaid
sequenceDiagram
  participant FE as 前端
  participant SSE as ws_agent 传输层
  participant RT as AgentRuntime
  participant AN as agent_node 循环
  participant TL as ToolRegistry
  participant EL as SessionEventLog
  FE->>SSE: POST /chat（session_id 可省略）
  SSE->>SSE: 取会话锁 · 写 user/message
  SSE->>RT: 建取消令牌 · 起后台 task
  RT->>AN: for round in range(MAX_TOOL_ROUNDS)
  AN->>AN: 理解闸门 · 组装 system + 注入段 · 按压力压缩
  AN->>EL: llm/request
  loop 流式
    AN-->>FE: content / thought 逐字预览（不是事实）
  end
  AN->>TL: 同轮多工具并发执行（tool/call 记在派发之前）
  TL->>EL: tool/call → tool/result
  AN->>AN: 写侧闸门（编号 / 标点 / 资产三道防线）→ 溢出落盘 → 注入反思
  AN->>EL: assistant/attempt → assistant/message → turn/end(status)
  EL-->>FE: 投影 patch（每帧带自己的 session_id）
  FE->>SSE: DONE 后再 GET /transcript 复核一次
```

**版式**：横向 7 泳道；把"逐字预览（不是事实）"与"投影 patch"两条线用不同线型（预览虚线、事实实线）——这是本页要传达的对比。

### 图 3｜写侧闸门决策流（P11）

```mermaid
flowchart LR
  Q["模型发起 write / edit / json_edit"] --> A{"章号或文件名能从事实源反推吗？"}
  A -->|否| R1["拒：不许凭空长出第二个文件"]
  A -->|是| B{"只换标点？"}
  B -->|是| R2["拒：整次只改标点不该记账"]
  B -->|否| C{"落在作者资产上？"}
  C -->|是| D["基线先落盘 —— 存不下就中止"]
  D --> E{"指纹对得上？（副本是否陈旧）"}
  E -->|否| R3["409：你手上这份是旧的，这次没执行"]
  E -->|是| F{"现有内容读得懂吗？"}
  F -->|否| R4["拒：读不懂的那一份不许被换掉"]
  F -->|是| G["save_module 唯一写入口"]
  C -->|否| G
  G --> H["记账：已生效未处置 + 归属绑定到这一轮"]
  H --> I["投影：面板逐处 收下 / 退回 · 整轮撤回"]
  R1 --> J["被拒的这次写：连基线都不留"]
  R2 --> J
  R3 --> J
  R4 --> J
```

**版式**：主干左→右，四道拒绝向下分叉，最后汇进同一句"被拒的不留痕"。右下角放那句对比：「两道各管一件事，不互相替代：基线管"覆盖了也能复原"，409 管"覆盖根本不发生"」（出处 `docs/launch-checklist.md`）。

### 图 4｜踩坑地图（P18）

```mermaid
quadrantChart
  title 横轴=发现代价（本机可见 → 只有另一台机器看得见），纵轴=用户代价（吵 → 静默错误）
  quadrant-1 "最贵：静默且本机照不出"
  quadrant-2 "吵，但用户看得见"
  quadrant-3 "便宜：当场崩"
  quadrant-4 "静默但代价小"
  "发布包启动成功却一个工具都没注册": [0.9, 0.95]
  "序章写成 chapter_00000：3299 字丢两天": [0.85, 0.9]
  "已按写作规则检查，其实没读过": [0.7, 0.85]
  "注入段注册了却没挂载": [0.3, 0.75]
  "过程被折叠三遍": [0.25, 0.6]
  "session_id 用 %f 当身份号": [0.95, 0.7]
  "诊断代码把故障处理打断": [0.2, 0.9]
```

---

## 四、投喂给 PPT 模型的指令（复制这段）

```
角色：技术布道演讲的 PPT 撰稿人。
素材：本文件（docs/agent-anatomy-talk.md）是本项目真实代码事实的讲稿包。
任务：18 页，40 分钟，听众是要自己做 Agent 的工程师。允许裁剪到 20 分钟（保留 L1、L4、专题 B 各 2 页 + 图 1、图 4）。

每页结构强制四段式：
  ① 现象（1 句，界面/用户视角，不展开功能）
  ② 零件（模块·类·函数名 + 一句话职责）
  ③ 不做会怎样（引用本文件的事故原文，用引号框出，并标注符号出处）
  ④ 你带走的规矩（一句祈使句，不得含本项目专名）

硬性禁令：
- 禁止新增任何素材里没有的案例、数字、类比；数字必须逐字照抄（如 27.3%、3299 字、MAX_TOOL_ROUNDS=80、COST_BUDGET_RMB=3.0）。
- 禁止把任何一页写成"我们支持了 X 功能"而缺少 ② 与 ③。
- 禁止出现词：赋能、一站式、行业领先、用户体验提升、核心亮点、闭环抓手。
- 页面中不写行号（本项目纪律：行号会漂，以符号为准）。
- 图 1～图 4 各占一页，Mermaid 的节点语义不许改动，只许调排版与字号。

版式：分层图用同一色系五档深浅，专题用虚线；事故原文统一放页面下三分之一并加粗引号；④ 规矩放右下角单行。
末页：只放图 4 + 那句"这些坑没有一个是'不知道'造成的，全都是'没被读过'造成的"，不要写"总结与展望"。
```

---

## 五、事实附录（上台前自查）

**引文出处一览**（均为逐字摘录；核对方式 = 打开该符号的 docstring）：

| 说法 | 出处 |
|---|---|
| 包名里没有 LangGraph；图退化成直线 | `ARCHITECTURE.md`（langgraph 三条被证伪的假设）；`langgraph_agent/runtime.py` 模块头 |
| 三份折叠必然不一致、纯函数永不抛错、状态派生不存字段、按下标配对必然错 | `langgraph_agent/transcript.py` 模块头三条纪律 |
| `tool/call` 记在派发之前；配对只认 `call_id` | `langgraph_agent/event_log.py`；`docs/transcript-projection.md` §2.4 |
| 20 → 80 的理由；成本口径"惩罚最便宜的那件事"；思考与正文共享预算 | `langgraph_agent/nodes/agent_node.py` 的 `MAX_TOOL_ROUNDS` / `COST_BUDGET_RMB` / 截断分诊注释 |
| 交接阈值"看着存在、其实从不落下"；0.5 等于把百万窗口当五十万用；L2 不许进 system | `langgraph_agent/message_compactor.py` |
| 27.3% 那组数；"强制"与"按需"的 13 / 5；"没读过就别这么说"；口径是本轮 | `services/craft/loading.py` 模块头；`tools/atomic/file_tools.py` 的 `_craft_loading_reminder` |
| 序章 3299 字；孪生文件全靠文件名排序；三条规则各堵一类静默失效 | `tools/atomic/file_tools.py` 的 `_chapter_write_gate` |
| 发布包启动成功却零工具注册；读不到就抛 | `tools/loader.py` 的 `_frozen_names` |
| 编排层猜副作用导致"作者刷新半天看不见"；H1 护栏不分工具造成假警报 | `langgraph_agent/nodes/agent_node.py` 的 `_chapter_write_effect` / H1 护栏注释 |
| 语义翻转的全部理由；落盘/记账/退回三分 | `services/chapter/chapter_proposal.py` 模块头 |
| 三道防线各管一件事；被拒的写入连基线都不留 | `tools/atomic/file_tools.py`（`_asset_baseline_before_overwrite`、`AdoptionRejected`）、`services/world_bible/storage.py`（`fingerprint`、`save_module`、`AuthorAssetUnreadable`）、`services/world_bible/assets.py` |
| N20 五处挂错粒度及其余两处补齐 | `ARCHITECTURE.md` 的 N20 行；`langgraph_agent/run_context.py`、`cancellation_manager.py`、`llm/base.py`、`llm/factory.py`、`sse/service.py`、`notices.py`、`api/endpoints/ws_agent.py` |
| `%f` 是格式不是分辨率；撞号 = 两条对话写进同一个 jsonl | `core/clock.py` 的 `unique_stamp`；`langgraph_agent/event_log.py` 的 `new_session_id` |
| 门禁十三步、不留 skip 开关、台账棘轮键形状 | `scripts/release_gate.py` 的 `main()` 与各 `*_gaps`；`docs/launch-checklist.md` L0-4 一节 |
| 读数的三段演化（计数器 → 点名 → 名字 → skipped≠passed） | `scripts/release_gate.py` 的 `suite_tail` / `_failure_name` / `_NAMED_*` 常量 |
| 七条跨机律（搬另一台形状 / 误报下一步放宽 / 先怀疑尺子 / 慢到没人跑 / 没人扫 / 扫描面空 / 诊断可失败） | `docs/launch-checklist.md` 第六～九次真跑四节；`scripts/release_gate.py` 各判据 docstring |

**已知的引用陷阱**（讲之前顺手复核）：

1. 工具数量与台账条数都是**会变**的读数——上台前重跑，别用文档里的旧数。本次（2026-11-17）两条独立测法与读数：
   - `auto_load_tools()` 返回 **30**（这是运行时真正注册上的数量，也是"注册机制有没有坏"的那个数）；
   - 按目录清点头脑对象：`atomic` 20 / `knowledge` 8 / `web` 2 = 30；
   - 按 `ToolCategory` 分布：READ 12 / MUTATE 8 / INSPECT 6 / SEARCH 2 / RUN 1 / INTERACT 1。
   ⚠️ 三个口径互相印证但**含义不同**，别在页面上混用（`ARCHITECTURE.md` 里那句"core 20"是目录口径的旧措辞，目录实际叫 `atomic`）。
   台账数：`scripts/lint_baseline.json`，本次实测 **171**（棘轮只减不增，所以它只会更小）。
2. `craft/loading.py` 里"13 / 5"与"9 / 3"是**去重口径不同**造成的两次读数，讲的时候要么都用去重值要么都注明口径。
3. `docs/launch-checklist.md` 正文有若干"就地批注"与已删除文件的引用（例如大纲画布的旧组件名）。画布现在的产地是 `frontend-electron/src/OutlineCanvasWindow.tsx` + `components/outline/canvasViewStorage.ts`。
4. **本文引文的核验状态**：上面附录表里的引文与数字，已于 2026-11-17 逐字 `grep` 过一遍（含 27.3%、3299 字、`MAX_TOOL_ROUNDS=80`、`COST_BUDGET_RMB=3.0`、三级裁剪 8000/20000/4000/600、N20 五处、工具 30 的三个口径、台账 171）。
   核验方式是"按符号定位再读原句"，所以**下次代码改动后请重新核**——尤其两件事：① 若 `chapter_proposal` 的语义再翻一次面，P13 整页要重写；② 若 `docs/transcript-projection.md` 的 P 编号（P2/P3/P8/P9/P12/P13/P4）被合并或重排，P5 那句「P2/P3/P9/P12 全是它的必然结果」就指不到东西了。
   还有一条**元层面的**：本文件自己的红线（③ 必须是发生过的）同样适用于它——如果哪天某条事故被返工成"从未发生"（例如整块代码删除），请**删掉那一页**而不是留着当故事讲。

5. 包名 `langgraph_agent` 一定会有人追问"那你们为什么还留着这个名字"——诚实答案是历史包袱 + 改名成本，而仓内已明确记录它不含 LangGraph。**别回避这一问**：可以借它收到公理 1（名字要能说自己是谁），这比假装早有预判诚实得多，也更符合全场"讲踩坑不讲功劳"的调子。

---

## 六、20 分钟压缩版

保留：P2（冷开场）→ P3（地图）→ P5（L1 三份折叠）→ P9（craft 那条"强制"）→ P11 + 图 3（写侧闸门，讲 3 条事故）→ P13（语义翻转）→ P16（可验证性）→ P18（图 4 + 收尾句）。

砍掉的页用一句话带过：L2 只留"步数不是控制器，钱和上下文压力才是"；L5 台账只留"拒绝要有记忆，归属要在副作用当时定"；专题 A 只留"每次运行自带状态"。

---

## 附：这份材料自己的红线

这份文档也按同一把尺子写：如果某页能删掉所有符号名还讲得通，那它就是产品介绍，应当删掉。
同事听完如果只记住一句话，希望是这句：**先想清楚"这一层缺了会以什么症状出现"，再决定要不要那个框架。**
