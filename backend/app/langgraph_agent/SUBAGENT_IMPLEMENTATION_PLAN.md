# 🎯 Subagent 实施计划

## 📋 当前状态分析

### 问题确认
通过 LangSmith 日志分析，发现所有 Subagent 都是 TODO 占位符实现：
- **Architect**: 返回空的 `chapter_outlines` 和 `beat_sheet`
- **Ghostwriter**: 返回占位符 `"初稿文本..."`
- **Polisher**: 返回空的 `polished_text`

### 架构现状
- ✅ Supervisor 决策逻辑完整（能正确调度 Workers）
- ✅ LoreKeeper 基本可用（能查询数据，但有工具调用 bug）
- ❌ Architect、Ghostwriter、Polisher 未实现

---

## 🎭 Subagent 职责定义

### 1️⃣ **LoreKeeper（知识管家）**
**定位**：系统的"图书管理员"

**核心职责**：
1. **查询章节信息**
   - 章节摘要、标题、字数
   - 章节详细内容
   - 章节结构（L1/L2/L3 层级）

2. **查询实体关系**
   - 角色信息（性格、关系、出场记录）
   - 事件信息（时间线、因果关系）
   - 设定信息（世界观、规则、冲突）

3. **语义搜索**
   - 根据描述查找相关章节
   - 查找类似情节
   - 查找角色出场记录

**输入示例**：
```
"查询第201章的内容，包括章节标题、主要情节、角色出场情况"
```

**输出示例**：
```json
{
  "objective": "查询第201章...",
  "plan": {
    "tools": ["get_chapter", "query_graph"],
    "query_sequence": [...]
  },
  "query_results": [
    {
      "tool": "get_chapter",
      "result": {
        "title": "第201章",
        "summary": "罗峰在江南市...",
        "word_count": 895
      }
    }
  ]
}
```

**当前状态**：✅ 基本可用（需修复 `query_graph` 参数传递 bug）

---

### 2️⃣ **Architect（结构设计师）**
**定位**：系统的"建筑师"

**核心职责**：
1. **章节结构设计**
   - 分析用户需求（重写/续写/新建）
   - 设计章节结构（开头-发展-高潮-结尾）
   - 规划情节节奏（快/慢/转折）

2. **情节点规划**
   - 提取关键情节点（Beat Sheet）
   - 设计冲突和转折
   - 确保前后连贯

3. **节奏分析**
   - 分析当前章节节奏
   - 提出优化建议
   - 避免拖沓或过快

**输入示例**：
```
"基于第201章的原内容，设计一个重写方案。请分析原章节的结构、情节和问题，
然后提出新的章节结构设计、情节安排和重写重点。"
```

**输出示例**：
```json
{
  "chapter_structure": {
    "opening": "罗峰结束战斗，与徐欣对话",
    "development": "得知全球怪兽活动加剧，决心变强",
    "climax": "接到神秘故人通讯",
    "ending": "带着疑惑赴约，神秘人暗示考验开始"
  },
  "beat_sheet": [
    {
      "beat_id": 1,
      "description": "战斗结束，罗峰疲惫但兴奋",
      "emotion": "兴奋、疲惫",
      "purpose": "展示成长"
    },
    {
      "beat_id": 2,
      "description": "徐欣告知全球危机",
      "emotion": "震惊、担忧",
      "purpose": "引入外部压力"
    },
    {
      "beat_id": 3,
      "description": "神秘通讯到来",
      "emotion": "疑惑、警惕",
      "purpose": "制造悬念"
    }
  ],
  "pacing_analysis": {
    "current_pace": "moderate",
    "recommendation": "在第2个情节点加快节奏，增强紧迫感",
    "estimated_word_count": 800-1000
  },
  "rewrite_focus": [
    "强化罗峰的内心挣扎",
    "增加徐欣对话的情感张力",
    "神秘人的身份暗示要更隐晦"
  ]
}
```

**当前状态**：❌ 未实现（返回空数据）

---

### 3️⃣ **Ghostwriter（内容生成器）**
**定位**：系统的"写手"

**核心职责**：
1. **生成章节内容**
   - 根据 Architect 的结构设计生成正文
   - 保持文风一致性
   - 包含对话、描写、情节推进

2. **自我审视（Critic Loop）**
   - 检查是否覆盖所有情节点
   - 检查逻辑是否连贯
   - 检查人物是否 OOC（Out of Character）

3. **迭代优化**
   - 根据自我审视结果修改
   - 最多迭代 3 次
   - 评分 > 90 分才输出

**输入示例**：
```
"请根据Architect设计的章节细纲和节奏分析，重写第201章。你需要：
1. 基于Architect提供的结构设计
2. 参考LoreKeeper查询到的原第201章内容
3. 创作全新的第201章正文内容
4. 确保符合小说的整体风格和人物设定"
```

**输出示例**：
```json
{
  "draft_text": "江南市的废墟中，罗峰收起战刀，长长地吐出一口气...\n\n（完整的章节内容，800-1000字）",
  "final_score": 92,
  "iterations": 2,
  "critic_feedback": [
    {
      "iteration": 1,
      "score": 85,
      "issues": ["对话略显生硬", "情感描写不够细腻"],
      "improvements": ["优化对话自然度", "增加内心独白"]
    },
    {
      "iteration": 2,
      "score": 92,
      "issues": [],
      "improvements": []
    }
  ]
}
```

**当前状态**：❌ 未实现（返回占位符 `"初稿文本..."`）

---

### 4️⃣ **Polisher（润色师）**
**定位**：系统的"美工"

**核心职责**：
1. **风格分析**
   - 检测形容词重复
   - 检测句式单调
   - 检测词汇陈旧

2. **文本润色**
   - 优化句式结构
   - 替换重复词汇
   - 增强文学性

3. **安全检查**
   - 确保关键信息不丢失
   - 确保剧情一致
   - 确保人物对话保留

**输入示例**：
```
"请对Ghostwriter生成的第201章重写内容进行润色优化。重点关注：
1. 语言流畅性和文学性
2. 情节节奏的把握
3. 人物对话的自然度
4. 情感描写的细腻程度
5. 整体风格的统一性"
```

**输出示例**：
```json
{
  "polished_text": "江南市的废墟中，罗峰缓缓收起战刀，胸口剧烈起伏...\n\n（润色后的完整内容）",
  "style_analysis": {
    "issues": [
      "第3段中'美丽'出现3次，建议替换",
      "第5段句式过于简单，缺乏变化"
    ],
    "improvements": [
      "使用'绚丽'、'璀璨'替换重复的'美丽'",
      "增加长短句结合，提升节奏感"
    ]
  },
  "safety_check": {
    "safe": true,
    "missing_info": [],
    "recommendation": "可以使用"
  },
  "changes_summary": {
    "word_count_before": 895,
    "word_count_after": 912,
    "major_changes": [
      "优化了第2段的对话自然度",
      "增强了第4段的情感描写",
      "调整了第6段的句式结构"
    ]
  }
}
```

**当前状态**：❌ 未实现（返回空的 `polished_text`）

---

## 🚀 实施计划

### 阶段 1：修复 LoreKeeper（1-2 小时）
**目标**：让 LoreKeeper 完全可用

**任务**：
1. ✅ 修复 `query_graph` 工具的参数传递 bug
2. ✅ 测试所有查询场景
3. ✅ 优化错误处理

**验收标准**：
- 能成功查询章节信息
- 能成功查询实体关系
- 工具调用无报错

---

### 阶段 2：实现 Architect（4-6 小时）
**目标**：让 Architect 能生成真实的章节设计

**任务**：
1. **设计 Prompt 模板**
   - 分析用户需求的 Prompt
   - 生成章节结构的 Prompt
   - 规划情节点的 Prompt

2. **实现核心逻辑**
   ```python
   async def execute(self, objective: str, context: Dict[str, Any]) -> SubagentResult:
       # 1. 分析用户需求和原章节信息
       analysis = await self._analyze_requirements(objective, context)
       
       # 2. 设计章节结构
       structure = await self._design_structure(analysis)
       
       # 3. 规划情节点
       beat_sheet = await self._plan_beats(structure)
       
       # 4. 分析节奏
       pacing = await self._analyze_pacing(beat_sheet)
       
       return SubagentResult(
           success=True,
           result={
               "chapter_structure": structure,
               "beat_sheet": beat_sheet,
               "pacing_analysis": pacing
           }
       )
   ```

3. **集成 LLM 调用**
   - 使用 `get_llm_provider()` 获取 LLM
   - 设计合适的 system prompt
   - 解析 LLM 输出为结构化数据

**验收标准**：
- 能根据用户需求生成章节结构
- 能生成 3-5 个关键情节点
- 能给出节奏分析和建议

---

### 阶段 3：实现 Ghostwriter（6-8 小时）
**目标**：让 Ghostwriter 能生成真实的章节内容

**任务**：
1. **实现 Draft Node**
   ```python
   async def _draft_node(self, outline: str, context: Dict[str, Any]) -> str:
       # 1. 构建生成 Prompt
       prompt = self._build_draft_prompt(outline, context)
       
       # 2. 调用 LLM 生成初稿
       llm = get_llm_provider()
       draft = await llm.chat(prompt)
       
       return draft
   ```

2. **实现 Critic Node**
   ```python
   async def _critic_node(self, draft: str, outline: str) -> Dict[str, Any]:
       # 1. 构建审视 Prompt
       prompt = self._build_critic_prompt(draft, outline)
       
       # 2. 调用 LLM 评分
       llm = get_llm_provider()
       result = await llm.chat_with_tools(prompt, tools=[score_tool])
       
       return {
           "score": result["score"],
           "issues": result["issues"]
       }
   ```

3. **实现 Refine Node**
   ```python
   async def _refine_node(self, draft: str, issues: list) -> str:
       # 1. 构建修改 Prompt
       prompt = self._build_refine_prompt(draft, issues)
       
       # 2. 调用 LLM 修改
       llm = get_llm_provider()
       refined = await llm.chat(prompt)
       
       return refined
   ```

4. **实现迭代循环**
   - 最多迭代 3 次
   - 评分 > 90 分提前退出
   - 记录每次迭代的反馈

**验收标准**：
- 能生成 800-1000 字的章节内容
- 内容符合情节点要求
- 文风基本一致
- 有自我审视和优化过程

---

### 阶段 4：实现 Polisher（4-6 小时）
**目标**：让 Polisher 能真实润色文本

**任务**：
1. **实现 Style Analysis Node**
   ```python
   async def _style_analysis_node(self, text: str) -> Dict[str, Any]:
       # 1. 构建分析 Prompt
       prompt = self._build_analysis_prompt(text)
       
       # 2. 调用 LLM 分析
       llm = get_llm_provider()
       analysis = await llm.chat_with_tools(prompt, tools=[analysis_tool])
       
       return analysis
   ```

2. **实现 Rewrite Node**
   ```python
   async def _rewrite_node(self, text: str, instruction: str, analysis: Dict) -> str:
       # 1. 构建润色 Prompt
       prompt = self._build_rewrite_prompt(text, instruction, analysis)
       
       # 2. 调用 LLM 润色
       llm = get_llm_provider()
       polished = await llm.chat(prompt)
       
       return polished
   ```

3. **实现 Safety Check Node**
   ```python
   async def _safety_check_node(self, original: str, polished: str) -> Dict:
       # 1. 构建对比 Prompt
       prompt = self._build_safety_prompt(original, polished)
       
       # 2. 调用 LLM 检查
       llm = get_llm_provider()
       check = await llm.chat_with_tools(prompt, tools=[check_tool])
       
       return check
   ```

**验收标准**：
- 能检测出风格问题
- 能优化句式和词汇
- 能确保关键信息不丢失
- 润色后文本更流畅

---

### 阶段 5：端到端测试（2-4 小时）
**目标**：验证完整流程

**测试场景**：
1. **场景 1：重写章节**
   - 输入："我想重写第201章"
   - 预期：LoreKeeper → Architect → Ghostwriter → Polisher → 输出完整章节

2. **场景 2：续写章节**
   - 输入："续写第202章"
   - 预期：LoreKeeper → Architect → Ghostwriter → Polisher → 输出新章节

3. **场景 3：润色文本**
   - 输入："润色选中的文本"
   - 预期：Polisher → 输出润色后的文本

**验收标准**：
- 所有场景都能正常执行
- 生成的内容质量可接受
- 无报错和异常

---

## 📊 工作量估算

| 阶段 | 任务 | 预计时间 | 优先级 |
|------|------|----------|--------|
| 阶段 1 | 修复 LoreKeeper | 1-2 小时 | P0 |
| 阶段 2 | 实现 Architect | 4-6 小时 | P0 |
| 阶段 3 | 实现 Ghostwriter | 6-8 小时 | P0 |
| 阶段 4 | 实现 Polisher | 4-6 小时 | P1 |
| 阶段 5 | 端到端测试 | 2-4 小时 | P0 |
| **总计** | | **17-26 小时** | |

**建议排期**：
- **第 1 天**：阶段 1 + 阶段 2（修复 LoreKeeper + 实现 Architect）
- **第 2 天**：阶段 3（实现 Ghostwriter）
- **第 3 天**：阶段 4 + 阶段 5（实现 Polisher + 测试）

---

## 🎯 关键设计决策

### 1. LLM 调用策略
**选择**：使用现有的 `get_llm_provider()` 统一接口

**理由**：
- ✅ 已有的抽象层，支持多种 LLM
- ✅ 统一的错误处理和重试机制
- ✅ 统一的 Token 统计

### 2. Prompt 设计原则
**原则**：
1. **明确角色**：告诉 LLM 它是什么（Architect/Ghostwriter/Polisher）
2. **明确任务**：告诉 LLM 要做什么
3. **提供上下文**：给 LLM 足够的信息
4. **约束输出**：要求 LLM 返回结构化数据（JSON）

### 3. 错误处理策略
**策略**：
1. **LLM 调用失败**：重试 3 次，失败后返回降级结果
2. **输出解析失败**：尝试修复 JSON，失败后返回错误
3. **内容质量不达标**：记录日志，但仍然返回结果

### 4. 性能优化
**优化点**：
1. **并行调用**：LoreKeeper 的多个查询可以并行
2. **缓存结果**：相同的查询结果可以缓存
3. **流式输出**：Ghostwriter 生成内容时可以流式推送

---

## 🔍 风险和挑战

### 风险 1：LLM 输出不稳定
**描述**：LLM 可能不按要求返回结构化数据

**缓解措施**：
1. 使用 `chat_with_tools` 强制结构化输出
2. 添加输出验证和修复逻辑
3. 提供清晰的输出示例

### 风险 2：生成内容质量不高
**描述**：生成的章节内容可能不符合预期

**缓解措施**：
1. 实现 Critic Loop 自我审视
2. 提供更多上下文信息（文风、前文等）
3. 允许用户反馈和重新生成

### 风险 3：性能问题
**描述**：多次 LLM 调用可能导致响应慢

**缓解措施**：
1. 使用流式输出，提升用户体验
2. 优化 Prompt，减少 Token 消耗
3. 考虑使用更快的模型（如 DeepSeek）

---

## ✅ 验收标准

### 功能验收
- ✅ 能完整执行"重写章节"流程
- ✅ 能生成真实的章节内容（非占位符）
- ✅ 生成的内容符合基本质量要求
- ✅ 所有 Subagent 都有真实的 LLM 调用

### 质量验收
- ✅ 生成的章节内容 800-1000 字
- ✅ 内容符合情节点要求
- ✅ 文风基本一致
- ✅ 无明显逻辑错误

### 性能验收
- ✅ 完整流程在 60 秒内完成
- ✅ 有流式输出，用户体验良好
- ✅ Token 消耗在合理范围（< 10k tokens）

---

## 📝 总结

### 当前问题
所有 Worker Subagent（Architect、Ghostwriter、Polisher）都是 TODO 占位符，没有真实实现。

### 解决方案
分 5 个阶段逐步实现：
1. 修复 LoreKeeper
2. 实现 Architect（结构设计）
3. 实现 Ghostwriter（内容生成）
4. 实现 Polisher（润色优化）
5. 端到端测试

### 预计工作量
17-26 小时，建议 3 天完成。

### 关键成功因素
1. **Prompt 设计**：决定生成质量
2. **错误处理**：确保系统稳定
3. **用户体验**：流式输出 + 实时反馈

---

**准备好开始实施了吗？我建议从阶段 1（修复 LoreKeeper）开始！** 🚀

