# NovelAI — AI 网文创作引擎：深度架构解析

**一句话定义**：面向商业化网文写作的 LangGraph Agent 系统，用一个 LLM + 8 个原子工具，解决「AI 辅助写小说」这个场景中上下文记忆、Token 成本、写作质量、模型不可靠性四个核心工程难题。

---

## 第一章：核心架构 — 为什么是「单核 Agent + 原子工具」？

### 1.1 从 v2 到 v3：一次架构上的减法

v2 架构（已废弃）采用了当时主流的 Supervisor + Subagents 星形拓扑：

```
START → intent_router → Supervisor → LoreKeeper / Ghostwriter / Architect / Polisher / IDE Editor → END
（11 个节点，~40 个工具）
```

这带来了三个无法解决的问题：
1. **每个 Subagent 需要独立的 System Prompt + State Schema** — 修改一条写作规则要改 5 个地方的 Prompt，且任意 Agent 的 Prompt 更新都会破坏 DeepSeek 的**前缀缓存**（Prompt Caching），导致后续请求全部缓存 miss，成本翻 10 倍。
2. **意图路由是硬编码的假智能** — Router 根据关键词决定调用哪个 Subagent，但在"润色第三章"和"重写第三章"之间，真实语义差异不足以让 Router 做正确判断，经常路由错。
3. **上下文在多 Agent 间割裂** — 每个 Subagent 只能看到 Supervisor 过滤后的上下文摘要，Ghostwriter 看不到 LoreKeeper 刚查到的角色设定，除非显式通过 State 传递。

v3 架构的解法——**不给 LLM 预设路径，给它工具让它自己走**：

```
START → agent_node (LLM + 8 原子工具循环，最多 20 轮) → END
（2 个节点，8 个工具）
```

**为什么 2 个节点就够了**？因为工具调用循环的本质就是选择 → 执行 → 观察 → 再选择的自然循环。LLM 在一个循环里自己决定用什么工具、按什么顺序——不需要 Supervisor 帮它决定。这就像 Cursor/Claude Code 的架构：不给 LLM 预设 Agent 分工，只给文件读写搜索执行四个能力，LLM 自己会编排。

### 1.2 8 个原子工具的选取原则

对标 Cursor 的原子化工具设计，每个工具只做一件事，做到极致：

| 工具 | 职责 | 为什么需要 |
|------|------|-----------|
| `read_file` | 读文件（自动解析 L1 JSON → 可读摘要） | 最频繁的操作，不能每次都问 LLM 要什么 |
| `write_file` | 全量覆盖写入（原子写入+自动备份） | 安全第一，写坏文件能恢复 |
| `edit_file` | 精准文本替换（old_string→new_string） | 润色/修正时比全量写省吨 token |
| `glob` | 文件列表查询 | 不知道精确路径时用 |
| `grep` | 文件内容搜索 | 全局查找特定文本 |
| `search` | 语义搜索（FAISS） | 查找"主角金手指的能力"这类语义查询 |
| `extract_chapter_l1` | 按需提取章节结构化摘要 | 核心数据飞轮的触发点 |
| `ask_user` | 请求用户确认（LangGraph interrupt） | 人机协作的刹车 |

**8 个工具覆盖了所有场景**。看看一次典型创作任务的工具使用路径：

```
轮 1: read_file(L1_202) + read_file(L1_203) + read_file(chapter_202.md, tail)
         ↓ 并行发出（asyncio.gather），3 个操作一轮完成
轮 2: write_file(chapter_203.md) + extract_chapter_l1(203)
         ↓ 写后立即提取，写入+入索引一轮完成
轮 3: ask_user(确认章节效果)
```

这就是最短路径原则的落地。

---

## 第二章：上下文记忆的工程解法（核心难点）

AI 写网文和 AI 写代码的最大区别：**代码每行是独立的，网文的每一章依赖前 50 章的角色关系和伏笔**。这意味着上下文管理的难度不在工具循环内部（每轮几 K tokens），而在**跨会话、跨章节的长期记忆**。

### 2.1 三阶流水线（L1 工作台 → L2 压缩 → 交接）

这是我们对标 Cursor/Claude Code 2026 标准的上下文预算管理方案。

**第一阶：L1 工作台**

保留最近 4 轮完整的 tool_call + tool_result 消息对。超出 4 轮的最旧轮次被"滑出"——不是丢弃，而是进入 L2 压缩缓冲池。

配置在 `message_compactor.py` 第 30 行：
```python
L1_KEEP_ROUNDS = 4           # L1 工作台保留最近 N 轮
L2_EVICT_BUFFER_MIN = 2      # 累积 N 个被驱逐轮次后触发 L2 压缩
```

**第二阶：L2 压缩池**

当被驱逐的轮次累积到 2 轮时，调用一次 Flash LLM 将它们蒸馏为短摘要。这是**成本控制的精髓**——Flash 模型每 token 的价格是 Pro 模型的 1/10，而摘要任务恰好不需要 Pro 的推理能力。

```
输入：round_3 的 "grep('张三')→找到 5 处→read_file(L1_203)→摘要..."
输出：≈ 为了确认张三上一章的结局，查阅了第 203 章 L1，发现他已经离开宗门
压缩比 ≈ 20:1（~800 tokens → ~40 tokens）
```

压缩比如此大的原因是工具调用过程的**元信息**（工具名、参数、调用顺序）对后续推理几乎无用，唯一有价值的是**最终获取到的信息**。

**第三阶：交接（Handoff）**

当总 tokens 超过上下文窗口的 85%（硬上限 128K）且轮次 ≥ 15 时，触发交接协议：

1. Flash LLM 将当前消息列表蒸馏为「交接协议」（包含任务目标、已完成进度、关键发现、下一步）
2. 清空消息列表，只保留 System Prompt + 交接协议
3. 新实例从交接协议恢复执行

```python
HANDOFF_TOKEN_RATIO = 0.85    # 触发交接的 token 比例
HANDOFF_ROUND_THRESHOLD = 15  # 触发交接的轮次阈值
```

**关键细节**：DeepSeek V4 的 `context_length` 配置为 1,000,000，但实际超过 128K 后模型质量显著衰减。我们做了硬上限：

```python
context_length = min(llm_config.get_context_length(model), 128_000)
```

如果不用这个上限，0.85 × 1,000,000 = 850K token 才触发交接，实际上交接机制永远不会触达。

### 2.2 任务锚点：防注意力漂移的三层保障

"续写第 202 章"——5 轮后 LLM 在读第 206 章的 L1。这不是 bug，是 LLM 的注意力漂移，是 Lost in the Middle 的典型表现。

我们的解法是三层锚点，每隔 4 轮主动把 LLM 拉回原始任务：

```
第 4 轮: 注入 → 🎯 你的当前任务：重写第 202 章，改善文笔和节奏
第 8 轮: 注入 → 🎯 你的当前任务：重写第 202 章，改善文笔和节奏
第 12 轮: 注入 → 🎯 你的当前任务：重写第 202 章，改善文笔和节奏
```

每条锚点 ~30 tokens，成本极低，但能有效防止漂移。

锚点触发时机：
- **每 4 轮工具调用后**（周期性，覆盖长链路）
- **ask_user 中断返回后**（LLM 上下文已被 interrupt 重置）
- **交接后**（新实例从协议恢复，需要重新锚定）

### 2.3 三层消息优先级

解决「LLM 分不清历史记录和当前指令」的问题。我们通过消息排序和显式标记建立了三级优先级：

```
第 1 优先级（最后一条，离 LLM 决策最近）：
  🔴 当前指令（最高优先级）：续写第 203 章

第 2 优先级（紧邻当前指令之上）：
  [任务锚点]: 🎯 你的当前任务：续写第 203 章
  [系统提示]: 数据优先级、路径格式、使用规范

第 3 优先级（历史段，边界隔离）：
  <历史对话>
  <工具调用记录>
```

实现细节：`build_messages_for_deepseek` 确保 `user_input` 永远是 messages 数组的最后一条，锚点消息紧邻其上，历史段通过 `## ` 边界线与当前指令段分隔。

---

## 第三章：Token 成本控制的工程细节

### 3.1 DeepSeek 前缀缓存是核心经济基础

DeepSeek V4 的**自动前缀缓存**是整个系统 token 成本控制的基石。原理：LLM API 会缓存请求的前缀，下一次相同前缀的请求只需要计算增量部分的成本。

**命中前的缓存命中后成本 = 首次的 10%**。

我们以此设计了消息结构：

```
请求 N:   System Prompt (静态) + Dynamic Context + User Input + History
          ↑ 命中缓存区域           ↑ 未命中区域（小）
请求 N+1: System Prompt (静态) + Dynamic Context + User Input + History + Tool Results
          ↑ 命中缓存区域                        ↑ 未命中区域（新增部分）
```

关键约束：**System Prompt 必须是纯静态的**。任何动态内容（如当前章节号）都不能放在 System Prompt 里，否则会破坏前缀匹配。

我们把 Dynamic Context 放在 User Turn 中（每个请求都会变化），System Prompt 保持完全不变。

### 3.2 System Prompt 压缩：69% 的优化

这是实操中回报率最高的优化。System Prompt 是每个请求的开销，压缩它等于压缩所有请求。

旧版（2961 字符，~1737 tokens）：

```
**冗余分析**：4 个章节说同一件事
- 「最短路径原则」 → 写了 5 条规则
- 「🚨 硬性约束」 → 写了 4 条规则，和上面重复
- 「反例（不可接受）」 → 写了 3 个错误示例
- 「⚠️ 重要规则」 → 写了 5 条，和上面重复
```

新版（933 字符，~581 tokens）：

```
[最短路径] 核心指标是轮次数,不是工具调用数。
- 同一层数据一轮读完
- 不确定文件直接读,不先 glob 确认
- extract 后禁止 read_file
- write_file + extract_chapter_l1 同一轮
```

**压缩策略**：
- 4 个冗余节合并为 1 个 [最短路径] 节
- 工具表从 8 行表格 + 3 行选择指南 → 8 行精简列表（inline 参数 + 所有约束）
- 数据层级从 4 行 table → 1 行文字
- 移除所有无信息量的装饰（emoji、表格格式、反例示例）

**保留全部关键约束**：5 位零填充、edit 唯一匹配、extract 后禁止 read_file、标题格式。

### 3.3 工具结果摘要：大文本的头尾保留

`read_file` 读取章节全文件时，一次返回 ~3000 字的完整内容。在多轮循环中，这些内容不断被传递，造成严重的 token 膨胀。

优化：在 `_execute_tool` 中，对超过 3000 字符的工具结果，保留头尾各 1500 字符，中间替换为省略标记：

```python
if clen > 3000:
    head = content[:1500]
    tail = content[-1500:]
    lines.append(f"{head}\n\n... [中间省略 {clen - 3000} 字符] ...\n\n{tail}")
```

原理：LLM 对文本的理解能力在开头和结尾最强（和人类的阅读模式一致）。中间段落保留不保留，对 LLM 的后续决策几乎没有影响。

### 3.4 write_file vs edit_file 的选择

这是对 Token 开销影响最直接的设计决策之一。

- `write_file`：全量覆盖，一次写入 3000 字的章节，每次花费 3000 tokens
- `edit_file`：精准替换，只改写一段对话或润色一个段落，花费 50-200 tokens

两种场景的选择原则写入 System Prompt：
- 全文创建/全量替换 → `write_file`
- 局部修改/润色 → `edit_file`

一个实际案例：润色第 203 章第三段的对话，用 `write_file` 要重写整章（3000 tokens），用 `edit_file` 只需替换 3 行文本（~80 tokens），节省 97% 的输出 tokens。

---

## 第四章：模型不可靠性的工程补偿

### 4.1 虚构 Tool Call XML 恢复

DeepSeek V4 有一个让人头疼的**非标准行为**——它有时不通过标准 SSE `tool_calls` delta 字段返回工具调用，而是把工具调用以 XML 格式**直接写入文本 content 流**：

```
模型收到的：
  messages = [system, user("续写第203章")]

模型返回的标准格式（期望）：
  delta: { tool_calls: [{function: {name: "read_file", arguments: '{"path":"..."}'}}] }

模型实际返回的（偶尔）：
  content: "好的，让我查看第203章的原文。\n<tool_calls><invoke name=\"read_file\"><parameter name=\"file_path\" string=\"true\">chapters/chapter_00203.md</parameter></invoke></tool_calls>"
```

这是 DeepSeek 的一个 known issue——和 OpenAI/Claude 不同，DeepSeek 在 function calling 模式下有时会退化为在 content 中写 XML 来"假扮"工具调用。

**我们的恢复方案**：在 `deepseek.py` 的 `stream_chat_with_tools` 中，在将响应返回给业务层之前：

```python
# step 1: 检查是否从 structured tool_calls 收到了调用
if not parsed_tool_calls and accumulated_content:
    # step 2: 如果没有，从 content 中提取虚构 XML 调用
    fake_calls = extract_fake_tool_calls(accumulated_content)
    if fake_calls:
        # step 3: 转为标准的 ToolCall 对象
        parsed_tool_calls = [ToolCall(...) for fc in fake_calls]

# step 4: 从 content 中移除 XML 标签（净化输出）
accumulated_content = clean_response(accumulated_content)
```

`extract_fake_tool_calls` 使用两个正则表达式：
- `_FAKE_TC_PATTERN` — 匹配 `<invoke name="xxx">...<parameter ...>...</invoke>` 结构
- `_PARAM_PATTERN` — 提取每个 parameter 的 name 和 value

**为什么不在 agent_node 层处理**？因为 agent_node 收到的已经是 `response.tool_calls`，如果不在 deepseek.py 层拦截，虚构调用会丢失，agent_node 以为 LLM 只是说了"好的，让我查看……"而没有做任何操作。

### 4.2 响应净化层

除了虚构 XML，DeepSeek 有时还会输出：
- 推理思考标签 `<thinking>...</thinking>`（即使是 V4 非 R1 版本）
- 无意义开头词 "好的，"、"收到，"

`response_cleaner.py` 中的 `clean()` 函数在 deepseek.py 层统一移除这些污染：

```python
_CLEANUP_PATTERNS = [
    # 1. 虚构的 tool_call 块
    (re.compile(r'<tool_calls>.*?</tool_calls>', re.DOTALL), ''),
    (re.compile(r'<\s*invoke\s+name\s*=\s*"[^"]*"\s*>.*?<\s*/\s*invoke\s*>', re.DOTALL), ''),
    # 2. 推理思考标签
    (re.compile(r'<\|begin_of_thought\|>.*?<\|end_of_thought\|>', re.DOTALL), ''),
    (re.compile(r'<thinking>.*?</thinking>', re.DOTALL), ''),
    # 3. 无意义开头
    (re.compile(r'^(ok|好的|收到|明白了)[,.]?\s*', re.IGNORECASE | re.MULTILINE), ''),
]
```

### 4.3 轮次预算感知与优雅降级

让 LLM 知道「你只有 20 轮」比在 20 轮时强行截断要有效得多。

**System Prompt 中提前告知轮次预算**：
```
[预算] 共 20 轮。简单查询 1-3 轮,创作 8-15 轮,复杂 15-20 轮。
```

**轮次倒计时提醒**：剩余 ≤3 轮时推入警告，LLM 看到提醒后会主动停止收集信息，开始产出成果：

```python
remaining = MAX_TOOL_ROUNDS - round_num
if remaining <= 3:
    await push_log(f"⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。", log_type="thought")
```

**20 轮耗尽时的优雅降级**（替代粗暴截断）：

==旧行为==
```
tools=[] → LLM 看到没有工具可选，困惑 → 强制总结 → "处理超时，请重新描述您的需求"
```

==新行为==
```
仍保留 tool_schemas，但引导 LLM 输出两部分：
1. ✅ 已完成的内容（如"第 202 章已写入 chapters/chapter_00202.md"）
2. ❓ 未完成的步骤（如"第 203 章的大纲已生成，但正文未生成"）
3. 💬 用 ask_user 询问用户是否继续 → 允许用户在下一轮继续
```

**为什么保留工具不关**：因为 LLM 在最后一条消息中可能已经发出了多次工具调用，如果全部拒绝，它无法完成"已完成内容"的总结。保留工具中的 `ask_user` 可以优雅地让用户决定下一步。

---

## 第五章：写作规则引擎 — 网文创作 Know-How 的代码化

### 5.1 为什么需要规则引擎

通用 AI 在写作网文时有几个共性问题：
- 第 1-3 章用写回忆录的方式开篇，不会用"触点→压抑→爽点"的三段式
- 用大量抽象词描述情绪（"他感到悲伤"），违反 Show Don't Tell
- 每章张力值恒定，没有波浪式推进
- 先抑后扬原则不成立——压抑期太短或太长

这些问题不是模型能力不够，是模型不知道网文有这个要求。通用训练的 LLM 知道"好文章应该怎么写"，但不知道"好网文应该怎么写"。

### 5.2 架构设计

```
writing_rules/
├── 001_golden_three_chapters.json    # 阶段: prose, 章节: 1-3, 张力: 0
├── 002_show_dont_tell.json           # 阶段: all,     章节: all,  张力: 1-10
├── 003_emotional_rhythm.json         # 阶段: all,     章节: all,  张力: 3-10
└── ...
```

每个 JSON 文件定义了这条规则的**激活条件**和**注入文本**：

```json
{
  "rule_id": "001",
  "name": "黄金三章铁律",
  "trigger": {
    "phases": ["prose", "execution_loop"],
    "chapter_range": [1, 3],
    "genres": [],
    "tension_level_range": null
  },
  "content": "第 1-3 章（黄金三章）必须遵循触点→压抑→爽点的三段式结构..."
}
```

激活条件是通过多维过滤矩阵实现的：phase（创作阶段）、chapter_range、genre（作品类型）、tension_level。只有在所有维度都匹配时，规则才被注入 System Prompt。

### 5.3 为什么这个设计比在 System Prompt 里硬编码好

**可维护性**：新增一条写作规则只需要新建一个 JSON 文件，不需要改代码。

**条件激活**：如果所有规则都常驻 System Prompt，黄金三章在第 200 章也会被注入，浪费 token 且可能误导模型。规则引擎只在第 1-3 章激活它。

**前缀缓存友好**：相同阶段、相同章节的规则激活结果相同 → 规则文本进入前缀缓存 → 成本接近 0。

---

## 第六章：数据飞轮 — L1 结构化提取

### 6.1 问题

原始章节是纯文本（`chapters/chapter_00203.md`），LLM 要读完整章才能理解剧情。但小说有几百章，每章 3000 字，全量读不可行。

### 6.2 L1 的结构

每次 `extract_chapter_l1` 调用，一次 LLM 调用，返回结构化摘要：

```
atomic_unit = {
  "tree_data": {           # 索引树层（适合 LLM 快速阅读）
    "detailed_summary": "300 字剧情流程摘要",
    "events": [{"summary": "主角在密室中发现传承", "participants": ["张三"]}, ...],
    "conflicts": [{"type": "外部冲突", "desc": "宗门追杀"}],
    "open_loops": [{"desc": "金种子的秘密未揭示", "status": "active"}]
  },
  "graph_data": {          # 知识图谱层（适合图数据库）
    "entities": [{"name": "张三", "type": "人物", "description": "..."}],
    "relations": [{"source": "张三", "target": "李四", "type": "师徒"}]
  },
  "chunk_map": {           # 原文层（定位精确位置）
    "chunks": [{"offset": 0, "text": "..."}]
  }
}
```

**核心优势**：LLM 读一次 L1 JSON 就能获得对整章的语义理解，不需要读 3000 字原文。

### 6.3 Write-last 语义

L1 提取不是一个无副作用的查询——它会写入文件系统。如果多个后处理步骤中的一个失败，已经写入的数据会造成不一致。

我们用 Python 的 try-except-finally 模式实现 Write-last：

1. 执行 L1 提取（调用 LLM）
2. 并行执行 5 个后处理步骤：Ln 向量化、L1 实体向量化、角色状态更新、KuzuDB 写入、WB 风格提取
3. 所有步骤都成功后，才将 L1 写入 `l1_index/chapter_NNNNN.json`
4. 任何步骤失败，L1 JSON 不落盘，工具返回错误

### 6.4 按需提取的触发器

Agent 的 `extract_chapter_l1` 工具是数据飞轮的触发点。Agent 通过 `read_file` 发现 L1 JSON 不存在时，会自动调用 `extract` 生成。

这个工具返回的 `detailed_summary` 就是章节摘要——**不需要再 `read_file(L1)` 来确认结果**。

---

## 第七章：选型决策与设计思考

### 7.1 为什么是 LangGraph 而不是直接调用 API

我们真正需要的不是 LangGraph 的图执行功能（我们的图只有 2 个节点），而是：
- **`interrupt()`**：`ask_user` 暂停等待用户确认的能力。纯 API 调用不支持这一点——你需要手动维护暂停/恢复的状态机。
- **Checkpoint 持久化**：会话中断后恢复上下文的能力。
- **SSE 流式协议**：LangGraph 的 SSE 支持减少了我们实现实时通信的工程量。

### 7.2 为什么不是 LangChain Agent

LangChain 的 AgentExecutor 是一个过度的封装——它悄悄处理了太多事情（记忆、回溯、工具选择策略），这些行为的细节不透明，出了问题很难调试。

我们选择了**手动实现工具循环**——`for round in range(20): stream = llm.stream_chat_with_tools(...)` ——每一行代码都是可控的。

### 7.3 为什么工具数量停留在 8 个

不是「我们只做了 8 个工具」，是「8 个工具已经是完整的语义基元」。

新增第 9 个工具意味着：LLM 需要在每次决策时多评估一个选项，System Prompt 多一行描述，tool Schema 多一段 JSON。

每个额外工具都会**增加 LLM 的选择成本**（metadata 开销增加了，但能力的边际收益递减）。7 个原子工具 + 1 个人机协作工具是当前找到的最优规模。

---

## 第八章：遗留问题和改善方向

| 问题 | 原因 | 改善方向 |
|------|------|---------|
| 工具 Schema 每次请求都发送 | DeepSeek 要求 tools 参数重复发送 | 依赖前缀缓存消解成本，但第一个请求的 Schema token 无法避免 |
| L1 提取是 LLM 调用 | 章节结构化提取需要 NLU 能力 | 随着 VLM 发展，可能可以用专门的摘要模型替代通用 LLM |
| 交接后上下文信息可能丢失 | Flash LLM 的蒸馏压缩比 ~20:1 | 可考虑在交接时保留完整的 L1 索引引用路径（而非摘要文本） |
| 15 轮 + 85% token 才触发交接 | 80-120K token 范围内的对话质量未测试底线 | 可动态调整交接阈值 |

---

## 附录：关键代码索引

| 文件 | 职责 |
|------|------|
| `nodes/agent_node.py` | Agent 主循环：工具选择、执行、锚点、自审 |
| `message_compactor.py` | L1 滑出、L2 压缩、移交机制 |
| `context_assembler.py` | 动态上下文的 8 个段组装 |
| `writing_rule_engine.py` | 写作规则的条件激活 |
| `deepseek.py` | LLM 流式调用、虚构 tool_call 恢复、前缀缓存 |
| `response_cleaner.py` | 响应净化（虚构 XML、思考标签、无意义开头） |
| `token_tracker.py` | Token 消费追踪（含 reasoning 细分） |
| `file_tools.py` | read/write/edit/glob/grep 5 个原子工具 |
| `l1_tools.py` | extract_chapter_l1 按需提取工具 |

---

**最后更新**: 2026-06-20
