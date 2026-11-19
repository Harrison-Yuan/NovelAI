# Agent 行为规则

> 版本：v3.2
> 更新时间：2026-08-29
> 对应实现：`app/langgraph_agent/nodes/agent_node.py`、`app/tools/`
> 本文写 **Agent 运行时的行为约定**；开发者写代码的分层与契约见 [`backend-guardrails.md`](./backend-guardrails.md)。

## 核心原则

1. **数据来自工具**：所有关于作品的事实必须来自工具返回值，绝不编造。
2. **项目隔离**：只能操作本次运行所属的项目，路径一律由 `run_context.current_project_path()` 提供。
3. **最短路径**：核心指标是**轮次数**，不是工具调用数。同层数据一轮并行读完。
4. **显式收尾**：任务完成由 LLM 调用 `task_done` 结束，不靠轮次耗尽兜底。

---

## 🔒 项目隔离规则

### 强制约束

- ✅ 所有工具都基于 `run_context.current_project_path()` 解析路径
- ✅ 相对路径以项目根为基准，禁止绝对路径穿越
- ❌ 禁止访问其他项目的数据
- ❌ 禁止在未打开项目时执行文件类操作

### 技术实现

**路径权威是"本次运行"，不是"界面上开着哪本书"。** `project_context` 的全局单例只表示
用户当前打开了哪个作品；一次 Agent 执行可能在另一个作品上工作（将来的子运行、并行产出
多角色），两者必须分开。`current_project_path()` 的优先级：

1. 在 `AgentRunContext` 内 → 取该运行的 `project_path`（**包括显式的 `None`**：运行声明
   "不属于任何作品"时绝不回落，否则无作品的运行会把对话塞进界面上开着的那本书）
2. 不在运行内（HTTP 端点等）→ 回落到 `project_context.get_project_path()`

工具自己仍包一层 `_get_project_path()` 做判空与收敛：

```python
project_path = _get_project_path()          # 内部走 current_project_path()
if not project_path:
    return ToolResult(success=False, error="未打开任何作品项目")

resolved = _resolve_safe_path(project_path, file_path)   # 越界（../ 穿越）抛错
```

同一条规则覆盖三层：**读**（工具、提示词上下文段）、**写**（`save_chat_message` 落事件流、
产物 materialize）。写侧尤其要紧——事件流 append-only，落错目录等于永久写进别的书里。

`ok` / `fail` / `not_found` / `empty_result` 是 `app/tools/base.py` 提供的便捷构造函数，
新代码优先使用它们而不是手写 `ToolResult(...)` 字面量。注意 `fail` 的第二个位置参数名是 `code`。

> 已知不一致：`ErrorCode.PROJECT_CLOSED` 已在枚举中定义，但 `file_tools.py` 的项目守卫
> 目前仍返回裸 `ToolResult(success=False, error=...)`，未带 `error_code`。新增工具时请带上。

### refs/ 与 rules/ 只读白名单

后端内置知识库不进入作品目录，通过路径前缀白名单暴露给 Agent（`file_tools.REFS_DIRS`）：

| 前缀 | 实际目录 | 内容 |
|------|---------|------|
| `refs/` | `app/langgraph_agent/data/writing_references/` | 写作方法论 Markdown |
| `rules/` | `app/data/writing_rules/` | 写作规则 JSON |

解析时会 `resolve()` 后校验是否越界，越界一律拒绝。

### 无项目时的回复

```
💡 请先打开一个作品项目，我才能帮助您进行创作。

您可以：
1. 在左侧选择一个已有的作品
2. 创建一个新的作品项目
```

### 跨项目请求的回复

```
抱歉，我只能访问当前打开的项目「{当前项目名}」的内容。
如需查看其他项目，请先在左侧切换到该项目。
```

---

## ⚙️ 执行模型与安全网

当前架构是**单核工具循环**：无 intent_router、无 Supervisor、无 Worker 子图。
LLM 在同一个循环里自主决定调用哪个工具、按什么顺序调用。

> **否决已重启（2026-09-07）。** 本项目曾实现 Supervisor + Worker 并主动删除，删除理由
> （上下文割裂、路由开销、决策不透明）与完整论证见
> [`harness-alignment.md`](./harness-alignment.md) §「决策：不引入 subagent」。该节的
> 「重新评估的触发条件」被"并行产出多个角色（各带 persona）+ 工作进程隔离"命中，
> 于是按**该节自己规定的形态**开工：**只做 one-shot spawn，明确不做 continuable**，
> 且先完成两个前置（lineage header ✅ / 结算通道 ✅）。
> 新增能力仍然要先走那条判断，别把这次重启当成"以后想加就加"。
> 当时遗留的零调用方脚手架（`permissions.py`、`CoreState.subagent_results` 等）已一并删除，
> 子运行走的是「独立 session + 独立 events jsonl」，**不是**子图。

```
用户输入 → agent_node: for round in range(MAX_TOOL_ROUNDS)
                             ├─ LLM 流式 + tool_calls
                             ├─ 并行执行工具（asyncio.gather）
                             ├─ 结果回填 messages
                             └─ task_done / 无工具调用 → 退出
```

### 循环退出条件（分层）

| 机制 | 阈值 | 定义位置 | 说明 |
|------|------|---------|------|
| 正常出口 | — | `task_done` 工具 | 主出口，LLM 显式声明完成 |
| 成本熔断 | 会话花费 ≥ ¥3.0（80% 处先给一次软提醒） | `agent_node.COST_BUDGET_RMB` / `COST_WARN_RATIO` | **按人民币计，不再按累计 token**：旧口径把缓存命中按未命中的 50 倍计价，最先封杀的恰是最便宜的活动。两档都只注入提示、不中断循环 |
| 截断防护 | 本次任务内累计第 3 次 `finish_reason=length` 的空输出 | `agent_node.TRUNCATION_RETRY_LIMIT` | 输出预算耗尽，与空转分账；每次撞顶都置粘性 `turn_truncated` |
| 空转防护 | 本次任务内累计第 3 次无工具且无输出（前 2 次注入引导语） | `agent_node.NO_PROGRESS_LIMIT` | 无进展检测，优先于轮次上限；任一工具成功即归零 |
| 轮次上限 | 80 轮 | `agent_node.MAX_TOOL_ROUNDS` | 纯安全网，非主出口；触发即置 `auto_stopped`。对齐 harness：其 tool loop 无任何步数上限（`while (true)` + 数据驱动退出），我们因桌面端花用户 API key 才保留一根 |
| 重复调用防护 | 同名同参连续 3 次 | `tools/loop_guard.DUPLICATE_CALL_THRESHOLD` | 死循环检测；**只读工具豁免**（`repeats_are_harmless`）—— `index_status()` 零参数、签名恒定，按旧判据会在同一会话第 3 次起永久不可用 |
| 上下文溢出恢复 | provider 回 400「超出窗口」→ 强制压缩后重发，最多 1 次 | `agent_node.MAX_OVERFLOW_RECOVERIES` + `message_compactor.compact_after_overflow` | 唯一一类可自愈的 provider 失败。不看阈值、逐字保留额度按 0 给、只留「头部 + 最新一轮」；压不动返回 `False` 交回原错误，绝不原地撞第二次。前提是 `ContextOverflowError` 能把"超长"和"参数非法/内容审查"分开 |
| 取消 | 用户点击停止 | `langgraph_agent/cancellation_manager.py` | 轮间检查。取消是**成树的**：`create_token(session_id, parent_session_id)` 建父子边，`cancel()` 沿 `descendants()` 自顶向下连坐（子不牵连父）；一个 session 可挂多个 task，task 靠 done-callback 自动摘除 |

### `turn/end.status` 三态（粘性）

优先级 `truncated > failed > completed`，一旦降级不再升回：

| 状态 | 含义 | 触发 |
|------|------|------|
| `truncated` | 任一轮撞到输出上限，正文或工具调用被截，结果不可视为完整 | `finish_reason == "length"`（主循环与兜底总结都算） |
| `failed` | 分层退出被真正触发 | 空转超限 / 截断超限 / 轮次安全网 |
| `completed` | 走主出口 | `task_done` 或正常最终回答 |

此前恒记 `completed`，被空转防护误杀的 turn 在事件流里与成功无差别（`trajectory()` 的
`success` 也因此只有 True/False 两种可信值，其它状态映射为 `None`）。

### 输出预算与思考强度

单一宽预算，**不按轮分档、不自动升降档**：

| 项 | 值 | 定义位置 |
|----|-----|---------|
| Agent 单轮 `max_tokens` | `min(64_000, 模型 max_output_tokens)` | `token_budget.get_agent_max_output_tokens()` |
| `reasoning_effort` | 固定 `high`（DeepSeek 与 harness 的默认档） | `agent_node` 主循环调用 |
| 兜底总结 | 同上预算 + `low` | `agent_node` 轮次耗尽分支 |

理由：DeepSeek 按**实际生成**的 token 计费，`max_tokens` 只是上限声明，不预扣、不排队、
不影响并发配额——压小它不省一分钱，只会让共享同一份额度的思考与正文一起被截断。
预算宽到不构成约束之后，截断就只剩"如实上报"这一件事要做，不需要恢复策略。

### 上下文压缩

三阶流水线在 `langgraph_agent/message_compactor.py`：
L1 工作台保留最近轮次的完整 tool_call/result → 滑出轮次交 Flash 模型压缩为 L2 摘要
→ 超阈值触发交接（handoff）。详见 `ARCHITECTURE.md` 第二章。

---

## 📊 权限与风险分级

每个 `Tool` 携带三个元数据字段（`app/tools/base.py`）：

- `category`：`read` / `inspect` / `mutate` / `run` / `interact` / `search`
- `risk_level`：`low` / `medium` / `high`
- `approval_required`：为真时执行前会经过 pre-execute 策略并留下审计行（当前口径是
  **审计放行**，不中断询问用户；改成硬拦截只需让 `registry.audit_approval_declarations`
  返回 fail）
- `skill`：能力包归属（`core` / `knowledge` / `web`），由 loader 按目录标注

`mutate` 类工具中 `write_file`、`edit_file`、`json_edit`、`update_story_state`、`submit_job`
默认 `risk_level=medium`；`create_chapter`、`create_goal`、`update_goal` 显式声明为 `low`
（建一章不覆盖任何已有内容，编号是单调新发的）。

> 历史上的 `app/tools/permissions.py`（`WorkerRole` 工具白名单）是 Supervisor 架构残留，
> 长期零 importer，已随多子图遗产一并删除。工具可见性现在的唯一事实源是
> 能力包开关（`tools/skills.py` + `.novelai/agent/skills.json`），不存在第二套白名单。

---

## 边界约束

### 可以做 ✅

- 读写当前项目的本地文件（章节、大纲、索引、设定）
- 使用 L1/Ln 索引与故事状态账本
- 调用注册表内的工具，同一轮内并行组合多个工具
- 语义检索、知识图谱查询
- 提交后台任务（`submit_job` / `query_job`）

### 不能做 ❌

- 编造数据、假装成功、猜测字段
- 使用描述性占位符（如 `chapter_[需要从xxx提取]`）
- 硬编码项目路径
- 绕过 `current_project_path()`（及 `_resolve_safe_path` 的收敛）直接访问文件系统
- 修改后端核心代码（Agent 只操作作品数据，不操作系统）

---

## 失败处理规范

### 工具返回失败时

1. ✅ 明确告知用户查询/写入失败
2. ✅ 引用工具返回的 `error` 与 `error_code` 说明原因
3. ✅ 给出下一步（换路径查询、先提取索引、简化需求）
4. ❌ 绝对不编造答案
5. ❌ 绝对不假装成功

### 数据缺失时

先区分「不存在」与「未提取」：

- L1 索引不存在 → 调 `extract_chapter_l1` 生成，**不要**再用 `read_file` 复读结果
- 章节文件不存在 → 用 `glob` 确认命名，向用户确认章号
- 故事状态无该实体 → 如实说明账本未记录，不要凭印象补全

**严格禁止**编造角色名称、情节内容、章节标题。

### 正确回答示例

❌ 「第一章『序章：命运的齿轮』讲述了主角罗峰在地球上的冒险……」（编造标题与内容）

✅ 「读取第 1 章的 L1 索引失败：该章节尚未提取索引。
   我可以现在提取（`extract_chapter_l1`），或直接读取原文。您希望哪种？」

---

## 人机确认

当前架构**不使用** `interrupt()`。需要用户确认时，LLM 直接把问题作为本轮回答输出
（进入对话历史），用户下一轮回复后结合"确认即执行"规则自然继续——
对齐 Claude Code / Cursor 的对话流模式。

---

## 📚 相关文档

- [`ARCHITECTURE.md`](../ARCHITECTURE.md) - 整体架构
- [`backend-guardrails.md`](./backend-guardrails.md) - 后端架构守护栏（分层、ToolResult 契约、工具注册）
- [`data-sources.md`](./data-sources.md) - 数据来源与落盘路径
- [`harness-alignment.md`](./harness-alignment.md) - R1/R2/R3/E3 与 harness 对齐
