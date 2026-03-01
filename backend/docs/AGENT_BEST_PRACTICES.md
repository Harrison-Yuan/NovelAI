# Agent 开发最佳实践

## 🚫 禁止使用关键词匹配进行意图识别

### 问题根源

关键词匹配（`re.search`、`if "关键词" in text`）在 Agent 系统中极其不可靠：

1. **语言多样性**：用户可以用无数种方式表达同一意图
   - "写细纲" vs "生成章节梗概" vs "规划剧情" → 同一意图，不同表达
   - "继续写正文" vs "按照细纲扩写" → 关键词匹配会误判

2. **上下文依赖**：同样的词在不同阶段含义不同
   - 细纲阶段："写细纲" → 生成细纲
   - 正文阶段："按细纲写正文" → 生成正文（指令中也包含"细纲"）

3. **维护噩梦**：每次添加新表达方式都要修改正则
   - 用户说"帮我梳理一下剧情" → 没匹配到"细纲"关键词 → 系统误判

4. **多语言问题**：中英文混用、方言、口语化表达
   - "outline" vs "细纲" vs "大纲" vs "梗概"

### ✅ 正确做法：结构化决策

#### 方案1：使用显式的类型字段（推荐）

**原理**：让 LLM 在决策时输出结构化的类型标识，而不是依赖文本解析。

```python
# ❌ 错误：关键词匹配
instruction = state.get("instruction", "")
is_outline_mode = bool(re.search(r'(撰写|生成|写|创建|规划)(.*?)细纲', instruction))

# ✅ 正确：结构化字段
content_type = state.get("content_type", "draft")  # outline/draft/polish
is_outline_mode = (content_type == "outline")
```

**实现步骤**：

1. 在决策层（Supervisor）的结构化输出中添加类型字段：
```python
class SupervisorDecision(BaseModel):
    next_worker: str
    instruction: str
    content_type: Optional[Literal["outline", "draft", "polish"]] = None
```

2. 在 Function Calling 工具定义中声明：
```python
"content_type": {
    "type": "string",
    "enum": ["outline", "draft", "polish"],
    "description": "内容类型：outline=细纲，draft=正文，polish=润色稿"
}
```

3. 传递给执行层：
```python
subgraph_input = {
    "content_type": decision.content_type,
    # ...
}
```

4. 执行层直接使用：
```python
content_type = state.get("content_type", "draft")
if content_type == "outline":
    # 使用细纲 prompt
else:
    # 使用正文 prompt
```

#### 方案2：使用 Scenario 机制

**原理**：将任务类型作为场景标识，在调度时明确指定。

```python
# ✅ 使用 scenario 区分任务类型
scenario = state.get("scenario")  # "outline_design" / "draft_writing" / "polish"

if scenario == "outline_design":
    # 细纲模式
elif scenario == "draft_writing":
    # 正文模式
```

**优势**：
- 场景类型由 Supervisor 的 LLM 决策，理解上下文
- 可扩展：新增场景类型不需要修改正则
- 语义清晰：`scenario="outline_design"` 比 `if "细纲" in text` 更明确

#### 方案3：使用独立的 Subagent

**原理**：不同任务类型使用不同的专家，从架构上隔离。

```python
# ✅ 架构隔离
- OutlineDesigner: 专门生成细纲
- Ghostwriter: 专门生成正文
- Polisher: 专门润色

# Supervisor 决策时直接选择对应的 Worker
if 需要细纲:
    next_worker = "OutlineDesigner"
else:
    next_worker = "Ghostwriter"
```

**适用场景**：
- 任务差异很大（prompt、工具、流程完全不同）
- 需要独立的状态管理
- 需要不同的 Reflection 策略

### 📋 迁移检查清单

在代码中搜索以下模式，全部替换为结构化决策：

```bash
# 搜索关键词匹配
rg "re\.search.*instruction" backend/
rg "if.*in.*instruction" backend/
rg "关键词|keyword" backend/

# 搜索需要重构的地方
rg "细纲|正文|续写|重写|查询|润色" backend/ --type py
```

**需要修复的典型模式**：

1. ❌ `if "细纲" in instruction:`
2. ❌ `re.search(r'(撰写|生成|写)(.*?)细纲', instruction)`
3. ❌ `if any(keyword in text for keyword in ["细纲", "大纲", "梗概"]):`

**替换为**：

1. ✅ `if state.get("content_type") == "outline":`
2. ✅ `if state.get("scenario") == "outline_design":`
3. ✅ `if decision.next_worker == "OutlineDesigner":`

---

## 🎯 其他最佳实践

### 1. 意图分类器的正确使用

**场景**：用户交互层（continue/approve/reject/cancel）

**原则**：
- ✅ 简单指令（"继续"、"好的"、"取消"）可以用关键词快速匹配
- ✅ 模糊输入必须使用 LLM 判断（考虑上下文）
- ❌ 不要用关键词匹配复杂的任务意图（"写细纲" vs "写正文"）

**示例**：
```python
# ✅ 正确：简单指令用关键词
if user_input.strip() in ["继续", "好的", "ok", "yes"]:
    return "continue"

# ✅ 正确：复杂意图用 LLM
if len(user_input) > 10:
    return classify_with_llm(user_input, context)

# ❌ 错误：用关键词判断任务类型
if "细纲" in user_input:
    task_type = "outline"  # 不可靠！
```

### 2. 章节号提取的正确做法

**问题**：`re.search(r'(\d{1,4})章', user_input)` 不可靠

**原因**：
- 用户可能说"第203章"、"203章"、"chapter 203"、"chapter_00203"
- 可能有多个章节号（"从201章到203章"）
- 可能是相对引用（"上一章"、"最新章节"）

**✅ 正确做法**：

1. **优先使用结构化输入**（前端传递）：
```python
# 前端明确传递章节信息
chapter_meta = {
    "chapter_id": "chapter_00203",
    "chapter_order": 203
}
```

2. **使用 LLM 提取**（自然语言输入）：
```python
# 让 LLM 理解用户意图并输出结构化信息
class TaskAnalysis(BaseModel):
    task_type: str
    chapter_order: Optional[int] = None
    chapter_id: Optional[str] = None

# LLM 输出：{"task_type": "rewrite", "chapter_order": 203}
```

3. **正则作为最后的降级方案**（仅用于简单场景）：
```python
# 仅在明确的数字章节号时使用
if not chapter_id:
    match = re.search(r'^第?(\d{1,4})章$', user_input.strip())
    if match:
        chapter_order = int(match.group(1))
```

### 3. 字数要求提取

**✅ 正确做法**：

```python
# 方案1：结构化字段（推荐）
target_word_count = state.get("target_word_count", 3000)

# 方案2：LLM 提取（自然语言输入）
class WritingRequirements(BaseModel):
    word_count: int = 3000
    style: str = "default"

# 方案3：正则降级（仅用于明确的数字）
match = re.search(r'(\d+)\s*字', instruction)
if match:
    target_word_count = int(match.group(1))
```

---

## 📊 决策流程图

```
用户输入
    ↓
前端是否提供结构化数据？
    ↓ 是
    使用结构化字段 ✅
    ↓ 否
    ↓
是否是简单指令（继续/取消）？
    ↓ 是
    关键词快速匹配 ✅
    ↓ 否
    ↓
使用 LLM 理解意图并输出结构化决策 ✅
    ↓
传递结构化字段到执行层
    ↓
执行层直接使用字段，不做文本解析 ✅
```

---

## 🔧 重构工具

### 自动检测脚本

```bash
#!/bin/bash
# 检测项目中的关键词匹配反模式

echo "🔍 检测关键词匹配反模式..."

# 1. 检测正则匹配
echo "\n❌ 发现正则匹配："
rg "re\.search.*instruction|re\.match.*instruction" backend/ -A 2

# 2. 检测字符串包含判断
echo "\n❌ 发现字符串包含判断："
rg "if.*['\"]细纲|if.*['\"]正文|if.*['\"]续写" backend/ -A 2

# 3. 检测关键词列表
echo "\n❌ 发现关键词列表："
rg "keywords.*=.*\[|patterns.*=.*\[" backend/ -A 5

echo "\n✅ 检测完成！请使用结构化决策替换以上模式。"
```

### 重构模板

```python
# ========== 重构前 ==========
instruction = state.get("instruction", "")
is_outline_mode = bool(re.search(r'(撰写|生成|写)(.*?)细纲', instruction))
if is_outline_mode:
    prompt = OUTLINE_PROMPT
else:
    prompt = DRAFT_PROMPT

# ========== 重构后 ==========
content_type = state.get("content_type", "draft")
if content_type == "outline":
    prompt = OUTLINE_PROMPT
elif content_type == "draft":
    prompt = DRAFT_PROMPT
elif content_type == "polish":
    prompt = POLISH_PROMPT
```

---

## 📚 参考案例

### 案例1：细纲 vs 正文区分

**问题**：使用 `re.search(r'细纲', instruction)` 判断模式

**解决方案**：
1. 在 `SupervisorDecision` 中添加 `content_type` 字段
2. Supervisor 的 LLM 根据任务阶段输出 `content_type: "outline"` 或 `"draft"`
3. Ghostwriter 子图直接使用 `content_type` 选择 prompt

**提交**：`feat: 使用 content_type 字段区分细纲/正文，移除不可靠的关键词匹配`

### 案例2：意图分类器

**保留场景**：简单的用户交互指令（"继续"、"取消"、"好的"）

**原因**：
- 这些是明确的、单一的、无歧义的指令
- 关键词匹配速度快，无需 LLM 开销
- 作为快速路径（fast path），LLM 作为智能路径（slow path）

**限制**：
- 仅用于用户交互层，不用于任务类型判断
- 必须提供 LLM 降级路径处理模糊输入

---

## ✅ 总结

**核心原则**：
1. **结构化优于文本解析**：让 LLM 输出结构化字段，而不是解析自然语言
2. **显式优于隐式**：`content_type="outline"` 比 `if "细纲" in text` 更清晰
3. **上下文优于关键词**：LLM 理解上下文，关键词匹配只看字面
4. **类型安全优于字符串匹配**：使用 Enum、Literal 类型，编译时检查

**禁止模式**：
- ❌ 使用正则匹配任务类型（细纲/正文/续写/重写）
- ❌ 使用 `if "关键词" in instruction` 判断意图
- ❌ 维护大量的关键词列表和正则模式

**推荐模式**：
- ✅ 使用结构化字段（`content_type`、`scenario`、`task_type`）
- ✅ 使用 Function Calling 强制 LLM 输出结构化决策
- ✅ 使用 Pydantic 模型定义清晰的数据结构
- ✅ 简单指令可以用关键词快速匹配（仅限用户交互层）

