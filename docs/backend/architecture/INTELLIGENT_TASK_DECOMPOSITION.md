# 智能任务拆分框架 - 最佳实践

## 概述

基于 ReAct、Chain-of-Thought 和 Task Decomposition 等 AI Agent 设计模式，构建通用的智能任务拆分框架。

## 核心原则

### 1. SMART 原则

每个子任务必须满足：
- **S**pecific（具体）：明确的输入和输出
- **M**easurable（可衡量）：可以判断成功或失败
- **A**chievable（可实现）：单个工具调用可完成
- **R**elevant（相关）：与用户目标直接相关
- **T**ime-bound（有时限）：有明确的执行顺序

### 2. 依赖关系原则

```
任务拆分必须考虑：
1. 数据依赖：后续任务需要前置任务的输出
2. 时序依赖：必须按特定顺序执行
3. 条件依赖：根据前置任务结果决定是否执行
```

### 3. 原子性原则

```
每个子任务应该：
- 只做一件事
- 可以独立执行
- 失败后可以重试
- 不影响其他任务
```

---

## 任务拆分模式

### 模式 1：顺序执行（Sequential）

**适用场景**：任务之间有明确的依赖关系

**示例**：
```
用户："创建一个新作品，添加3个卷，每个卷5个章节"

拆分：
Task 1: create_work(title="新作品")
  ↓ 依赖：需要 work_id
Task 2: create_volume(work_id, title="第一卷")
  ↓ 依赖：需要 volume_id
Task 3: create_chapter(work_id, volume_id, title="第一章")
Task 4: create_chapter(work_id, volume_id, title="第二章")
...
```

**关键点**：
- 前置任务的输出是后续任务的输入
- 必须严格按顺序执行
- 适合有明确依赖链的场景

---

### 模式 2：并行执行（Parallel）

**适用场景**：任务之间相互独立

**示例**：
```
用户："分析第1、2、3章的写作风格"

拆分：
Task 1: get_chapter_tree()  # 获取章节ID
  ↓
Task 2: analyze_style(chapter_id="ch_001")  ┐
Task 3: analyze_style(chapter_id="ch_002")  ├─ 并行执行
Task 4: analyze_style(chapter_id="ch_003")  ┘
  ↓
Task 5: summarize_analysis()  # 汇总结果
```

**关键点**：
- 任务之间无依赖
- 可以同时执行
- 提高执行效率
- 需要最后汇总结果

---

### 模式 3：条件分支（Conditional）

**适用场景**：根据前置任务结果决定后续任务

**示例**：
```
用户："检查第一章是否有内容，如果没有就生成"

拆分：
Task 1: get_chapter_content(chapter_id="ch_001")
  ↓
  判断：content.length > 0?
  ├─ Yes → Task 2: analyze_content()
  └─ No  → Task 3: generate_content()
```

**关键点**：
- 需要条件判断逻辑
- 不同分支执行不同任务
- 适合"如果...那么..."的场景

---

### 模式 4：迭代执行（Iterative）

**适用场景**：对列表中的每个元素执行相同操作

**示例**：
```
用户："为所有章节生成内容"

拆分：
Task 1: get_chapter_tree()  # 获取章节列表
  ↓
  for each chapter in chapters:
    Task N: generate_content(chapter_id)
```

**关键点**：
- 先获取列表
- 为每个元素创建独立任务
- 任务模板相同，参数不同
- **本次需求就是这个模式**

---

### 模式 5：分层执行（Hierarchical）

**适用场景**：复杂任务需要多层拆解

**示例**：
```
用户："完善整部小说"

拆分：
Level 1: 整体规划
  Task 1: analyze_work_structure()
  
Level 2: 卷级处理
  for each volume:
    Task N: improve_volume_outline()
    
Level 3: 章节级处理
  for each chapter in volume:
    Task M: generate_chapter_content()
    Task M+1: review_chapter_quality()
```

**关键点**：
- 多层嵌套拆解
- 每层有不同的粒度
- 适合大型复杂任务

---

### 模式 6：管道执行（Pipeline）

**适用场景**：数据需要经过多个处理阶段

**示例**：
```
用户："生成一章内容并优化"

拆分：
Task 1: generate_draft(chapter_id)
  ↓ 输出：draft_content
Task 2: improve_style(content=draft_content)
  ↓ 输出：improved_content
Task 3: check_grammar(content=improved_content)
  ↓ 输出：final_content
Task 4: save_content(content=final_content)
```

**关键点**：
- 数据流式传递
- 每个阶段处理一个方面
- 适合多步骤处理场景

---

## 智能拆分算法

### 算法框架

```python
def intelligent_task_decomposition(user_request, context):
    """
    智能任务拆分算法
    
    步骤：
    1. 意图识别：理解用户想做什么
    2. 资源分析：需要哪些数据和工具
    3. 依赖分析：任务之间的依赖关系
    4. 模式匹配：选择合适的拆分模式
    5. 任务生成：生成具体的任务列表
    6. 优化调整：优化任务顺序和参数
    """
    
    # 1. 意图识别
    intent = analyze_intent(user_request)
    
    # 2. 资源分析
    required_data = identify_required_data(intent)
    available_tools = get_available_tools()
    
    # 3. 依赖分析
    dependencies = analyze_dependencies(required_data, available_tools)
    
    # 4. 模式匹配
    pattern = match_decomposition_pattern(intent, dependencies)
    
    # 5. 任务生成
    tasks = generate_tasks(pattern, required_data, available_tools)
    
    # 6. 优化调整
    optimized_tasks = optimize_tasks(tasks, dependencies)
    
    return optimized_tasks
```

### 关键决策点

#### 决策 1：是否需要拆分？

```python
def should_decompose(user_request):
    """
    判断是否需要拆分任务
    """
    # 简单对话 → 不拆分
    if is_simple_chat(user_request):
        return False
    
    # 单一操作 → 不拆分
    if is_single_operation(user_request):
        return False
    
    # 批量操作 → 拆分
    if contains_batch_keywords(user_request):
        return True
    
    # 复杂操作 → 拆分
    if requires_multiple_tools(user_request):
        return True
    
    return False
```

#### 决策 2：选择哪种模式？

```python
def select_pattern(user_request, intent):
    """
    选择合适的拆分模式
    """
    # 批量操作 → 迭代模式
    if "所有" in user_request or "批量" in user_request:
        return "iterative"
    
    # 条件判断 → 条件模式
    if "如果" in user_request or "检查" in user_request:
        return "conditional"
    
    # 多步骤 → 顺序模式
    if "然后" in user_request or "接着" in user_request:
        return "sequential"
    
    # 独立任务 → 并行模式
    if "同时" in user_request or "分别" in user_request:
        return "parallel"
    
    # 默认 → 顺序模式
    return "sequential"
```

#### 决策 3：任务粒度如何？

```python
def determine_granularity(user_request, data_size):
    """
    决定任务拆分粒度
    """
    # 小数据量（< 10）→ 细粒度（每个元素一个任务）
    if data_size < 10:
        return "fine"
    
    # 中数据量（10-100）→ 中粒度（批次处理）
    if data_size < 100:
        return "medium"
    
    # 大数据量（> 100）→ 粗粒度（分组处理）
    return "coarse"
```

---

## 实际应用示例

### 示例 1：创建作品结构

**用户输入**：
```
创建一部玄幻小说，包含5个卷，每个卷10个章节
```

**智能拆分**：
```json
{
  "pattern": "hierarchical",
  "tasks": [
    {
      "task_id": "1",
      "description": "创建作品",
      "tool_name": "create_work",
      "tool_args": {
        "title": "玄幻小说",
        "genre": "玄幻"
      },
      "reasoning": "首先创建作品，获取 work_id"
    },
    {
      "task_id": "2",
      "description": "批量创建卷和章节",
      "tool_name": "create_volumes_and_chapters",
      "tool_args": {
        "volumes": [
          {
            "title": "第一卷",
            "chapters": [
              {"title": "第一章"},
              {"title": "第二章"},
              // ... 10个章节
            ]
          }
          // ... 5个卷
        ]
      },
      "reasoning": "使用批量工具一次性创建所有卷和章节，提高效率"
    }
  ]
}
```

**关键决策**：
- ✅ 使用批量工具而不是循环创建（效率优先）
- ✅ 两步完成而不是多步（简化流程）

---

### 示例 2：内容生成与优化

**用户输入**：
```
为第一章生成内容，然后检查质量，如果不好就重新生成
```

**智能拆分**：
```json
{
  "pattern": "conditional_pipeline",
  "tasks": [
    {
      "task_id": "1",
      "description": "获取章节信息",
      "tool_name": "get_chapter_tree",
      "reasoning": "需要获取章节ID"
    },
    {
      "task_id": "2",
      "description": "生成初稿",
      "tool_name": "generate_chapter_content",
      "tool_args": {
        "chapter_id": "从task1获取",
        "target_word_count": 2000
      },
      "reasoning": "生成第一版内容"
    },
    {
      "task_id": "3",
      "description": "评估内容质量",
      "tool_name": "evaluate_content_quality",
      "tool_args": {
        "chapter_id": "从task1获取"
      },
      "reasoning": "检查内容质量，决定是否需要重新生成"
    },
    {
      "task_id": "4",
      "description": "条件：如果质量低于80分，重新生成",
      "tool_name": "generate_chapter_content",
      "tool_args": {
        "chapter_id": "从task1获取",
        "target_word_count": 2000,
        "improve_based_on": "task3的反馈"
      },
      "condition": "task3.score < 80",
      "reasoning": "质量不达标时重新生成"
    }
  ]
}
```

**关键决策**：
- ✅ 使用条件分支（根据质量评分决定是否重新生成）
- ✅ 管道式处理（生成 → 评估 → 改进）

---

### 示例 3：批量内容生成（本次需求）

**用户输入**：
```
为所有章节生成2000字内容
```

**智能拆分**：
```json
{
  "pattern": "iterative",
  "tasks": [
    {
      "task_id": "1",
      "description": "获取所有章节",
      "tool_name": "get_chapter_tree",
      "reasoning": "需要获取所有章节的ID列表"
    },
    {
      "task_id": "2",
      "description": "为第1章生成内容",
      "tool_name": "generate_chapter_content",
      "tool_args": {
        "chapter_id": "从task1获取",
        "target_word_count": 2000
      },
      "reasoning": "按顺序为第一章生成内容"
    },
    {
      "task_id": "3",
      "description": "为第2章生成内容",
      "tool_name": "generate_chapter_content",
      "tool_args": {
        "chapter_id": "从task1获取",
        "target_word_count": 2000
      },
      "reasoning": "继续为第二章生成内容"
    }
    // ... 为每个章节创建一个任务
  ]
}
```

**关键决策**：
- ✅ 迭代模式（每个章节一个任务）
- ✅ 顺序执行（保证前端实时更新）
- ✅ 细粒度拆分（每个章节独立）

---

### 示例 4：复杂分析任务

**用户输入**：
```
分析这部小说的人物关系，生成关系图谱
```

**智能拆分**：
```json
{
  "pattern": "hierarchical_parallel",
  "tasks": [
    {
      "task_id": "1",
      "description": "获取所有章节内容",
      "tool_name": "get_all_chapters_content",
      "reasoning": "需要分析所有章节的内容"
    },
    {
      "task_id": "2",
      "description": "提取第1-10章的人物",
      "tool_name": "extract_characters",
      "tool_args": {
        "chapter_range": "1-10"
      },
      "reasoning": "分批提取人物，避免单次处理过多内容"
    },
    {
      "task_id": "3",
      "description": "提取第11-20章的人物",
      "tool_name": "extract_characters",
      "tool_args": {
        "chapter_range": "11-20"
      },
      "reasoning": "继续提取人物"
    },
    {
      "task_id": "4",
      "description": "分析人物关系",
      "tool_name": "analyze_relationships",
      "tool_args": {
        "characters": "从task2和task3合并"
      },
      "reasoning": "分析所有人物之间的关系"
    },
    {
      "task_id": "5",
      "description": "生成关系图谱",
      "tool_name": "generate_relationship_graph",
      "tool_args": {
        "relationships": "从task4获取"
      },
      "reasoning": "可视化人物关系"
    }
  ]
}
```

**关键决策**：
- ✅ 分层处理（提取 → 分析 → 可视化）
- ✅ 分批处理（避免单次处理过多内容）
- ✅ 数据合并（多个提取任务的结果合并）

---

## 最佳实践总结

### 1. 任务拆分原则

| 原则 | 说明 | 示例 |
|------|------|------|
| **单一职责** | 每个任务只做一件事 | ✅ `get_chapter_tree` ❌ `get_and_analyze_chapters` |
| **明确输入输出** | 清楚的参数和返回值 | ✅ `chapter_id` → `content` |
| **可独立执行** | 不依赖全局状态 | ✅ 传递参数 ❌ 读取全局变量 |
| **可重试** | 失败后可以重新执行 | ✅ 幂等操作 ❌ 累加操作 |
| **有意义的粒度** | 不要过度拆分或过度合并 | ✅ 每章一个任务 ❌ 每段一个任务 |

### 2. 依赖管理

```python
# ✅ 好的依赖管理
Task 1: get_data() → returns {id: "123"}
Task 2: process_data(id="123") → uses Task 1 output

# ❌ 坏的依赖管理
Task 1: set_global_id("123")
Task 2: process_data() → reads global variable
```

### 3. 错误处理

```python
# ✅ 好的错误处理
Task 1: try_operation()
  - 成功 → 继续 Task 2
  - 失败 → 重试或跳过，不影响其他任务

# ❌ 坏的错误处理
Task 1: operation()
  - 失败 → 整个流程中断
```

### 4. 性能优化

| 场景 | 优化策略 |
|------|----------|
| **独立任务** | 并行执行 |
| **大量相似任务** | 批量处理 |
| **可选任务** | 条件执行 |
| **重复任务** | 缓存结果 |

---

## 实现建议

### 1. 提示词工程

```python
system_prompt = """
你是一个任务规划专家。根据用户请求，智能拆分任务。

**拆分原则**：
1. 识别任务模式（顺序/并行/迭代/条件/分层/管道）
2. 确定任务粒度（细/中/粗）
3. 分析依赖关系（数据/时序/条件）
4. 优化执行顺序（减少等待/提高效率）

**拆分模式**：
- 顺序：A → B → C（有依赖）
- 并行：A + B + C（无依赖）
- 迭代：for each X: do A(X)（批量操作）
- 条件：if A then B else C（条件分支）
- 分层：Level1 → Level2 → Level3（多层嵌套）
- 管道：A → B → C（数据流）

**示例**：
用户："为所有章节生成内容"
模式：迭代
拆分：
1. get_chapter_tree() → 获取章节列表
2. for each chapter: generate_content(chapter_id)

用户："创建作品并添加卷"
模式：顺序
拆分：
1. create_work() → 获取 work_id
2. create_volume(work_id) → 使用 work_id

请规划任务并返回 JSON。
"""
```

### 2. 动态调整

```python
async def dynamic_task_adjustment(state):
    """
    根据执行结果动态调整任务
    """
    current_task = state["tasks"][state["current_task_index"]]
    result = state["tool_results"][-1]
    
    # 如果获取到了列表，为每个元素创建任务
    if current_task["tool_name"] == "get_chapter_tree":
        chapters = result["data"]["chapters"]
        new_tasks = []
        for chapter in chapters:
            new_tasks.append({
                "tool_name": "generate_content",
                "tool_args": {"chapter_id": chapter["id"]}
            })
        # 插入新任务
        state["tasks"].extend(new_tasks)
    
    return state
```

### 3. 任务优先级

```python
def prioritize_tasks(tasks):
    """
    为任务分配优先级
    """
    for task in tasks:
        # 数据获取任务 → 高优先级
        if task["tool_name"] in ["get_chapter_tree", "get_data"]:
            task["priority"] = "high"
        
        # 内容生成任务 → 中优先级
        elif task["tool_name"] in ["generate_content"]:
            task["priority"] = "medium"
        
        # 分析任务 → 低优先级
        else:
            task["priority"] = "low"
    
    return sorted(tasks, key=lambda x: x["priority"], reverse=True)
```

---

## 参考资源

### 学术论文
1. **ReAct**: Reasoning and Acting in Language Models (Yao et al., 2022)
2. **Chain-of-Thought**: Chain-of-Thought Prompting Elicits Reasoning (Wei et al., 2022)
3. **Task Decomposition**: Least-to-Most Prompting (Zhou et al., 2022)

### 开源项目
1. **LangChain**: Task decomposition patterns
2. **AutoGPT**: Autonomous task planning
3. **BabyAGI**: Task prioritization and execution

### 设计模式
1. **Command Pattern**: 任务封装
2. **Chain of Responsibility**: 任务链
3. **Strategy Pattern**: 拆分策略选择

---

## 总结

### 核心要点

1. **模式识别**：根据用户请求选择合适的拆分模式
2. **粒度控制**：平衡任务数量和执行效率
3. **依赖管理**：明确任务之间的依赖关系
4. **动态调整**：根据执行结果动态生成任务
5. **错误隔离**：单个任务失败不影响整体

### 实施步骤

1. ✅ 更新提示词（添加拆分模式说明）
2. ✅ 实现动态任务生成（根据数据动态创建任务）
3. ✅ 添加任务优先级（优化执行顺序）
4. ✅ 完善错误处理（重试和跳过机制）
5. ✅ 性能优化（并行和批量处理）

---

**文档版本**: v1.0.0  
**最后更新**: 2025-11-21  
**参考标准**: ReAct, Chain-of-Thought, Task Decomposition
