# 🔧 Worker 节点场景适配指南

## 📋 概述

所有 Worker 子图的状态（`states.py`）已经包含 `scenario` 字段，现在需要在各个 Worker 的执行逻辑中根据场景类型调整策略。

---

## ✅ 当前状态

### 1. 状态定义（已完成）
所有子图状态都已包含 `scenario` 字段：
- ✅ `LoreKeeperState.scenario`
- ✅ `ArchitectState.scenario`
- ✅ `GhostwriterState.scenario`
- ✅ `PolisherState.scenario`
- ✅ `IDEEditorState` (不需要 scenario)

### 2. Supervisor 传递（已完成）
- ✅ Supervisor 识别 12 个场景
- ✅ 通过 `runtime.scenario` 传递给 Worker
- ✅ Worker 子图从 state 获取 scenario

---

## 🎯 Worker 适配策略

### 策略 1：渐进式适配（推荐）

**原则**：Worker 当前逻辑保持不变，逐步添加场景特定优化

**实施**：
1. Worker 继续按现有逻辑执行
2. 在关键决策点检查 `scenario` 字段
3. 根据场景类型微调策略（可选）

**优势**：
- ✅ 不破坏现有功能
- ✅ 可以逐步优化
- ✅ 向后兼容

---

### 策略 2：场景驱动（未来优化）

**原则**：Worker 根据场景类型选择不同的执行策略

**实施**：
```python
async def worker_node(state: WorkerState):
    scenario = state.get("scenario")
    
    if scenario == "unblock":
        return await unblock_strategy(state)
    elif scenario == "expand":
        return await expand_strategy(state)
    else:
        return await default_strategy(state)
```

**优势**：
- ✅ 场景特定优化
- ✅ 更精准的策略选择
- ✅ 更好的用户体验

---

## 📝 各 Worker 适配建议

### 1. Ghostwriter（内容创作专家）

#### 支持的场景
- `unblock`（卡文破局）
- `expand`（细节扩写）
- `outline`（大纲沙盘）
- `marketing`（运营物料）

#### 当前状态
- ✅ 已支持 `content_type` 参数（outline/draft/polish）
- ✅ 可以通过 `content_type` 区分细纲和正文
- ⏳ 未使用 `scenario` 字段

#### 适配建议（可选）

**方案 A：保持现状**
- Ghostwriter 继续使用 `content_type` 参数
- `scenario` 字段仅用于日志和监控
- 不需要修改代码

**方案 B：场景优化（未来）**
```python
async def draft_node(state: GhostwriterState):
    scenario = state.get("scenario")
    content_type = state.get("content_type", "draft")
    
    # 根据场景调整 prompt
    if scenario == "unblock":
        # 卡文破局：提供多个方案
        system_prompt = UNBLOCK_PROMPT.format(...)
    elif scenario == "expand":
        # 细节扩写：五感丰满
        system_prompt = EXPAND_PROMPT.format(...)
    elif scenario == "outline":
        # 大纲沙盘：结构化规划
        system_prompt = OUTLINE_PROMPT.format(...)
    else:
        # 默认逻辑
        system_prompt = DRAFT_SYSTEM_PROMPT.format(...)
```

---

### 2. LoreKeeper（知识管理专家）

#### 支持的场景
- `knowledge`（知识外脑）- 统一处理所有查询
- `debug`（逻辑排查）- 一致性检查
- `reader`（读者视角）- 毒点预警

#### 当前状态
- ✅ ReAct 模式，自动规划查询步骤
- ⏳ 未使用 `scenario` 字段

#### 适配建议

**方案 A：保持现状**
- LoreKeeper 继续使用 ReAct 模式
- 自动规划查询步骤，无需场景区分

**方案 B：场景优化（推荐）**
```python
async def plan_node(state: LoreKeeperState):
    scenario = state.get("scenario")
    instruction = state.get("instruction")
    
    # 根据场景调整查询策略
    if scenario == "knowledge":
        # 知识外脑：快速查询
        query_plan = await plan_knowledge_query(instruction)
    
    elif scenario == "debug":
        # 逻辑排查：全面检查
        query_plan = await plan_consistency_check(instruction)
    
    elif scenario == "reader":
        # 读者视角：模拟试读
        query_plan = await plan_reader_simulation(instruction)
    
    else:
        # 默认逻辑
        query_plan = await plan_default_query(instruction)
    
    return {"query_plan": query_plan}
```

**具体实现**：

```python
async def plan_knowledge_query(instruction: str) -> List[Dict]:
    """知识外脑：快速查询"""
    return [
        {
            "step": 1,
            "action": "query_graph",
            "params": {"query": instruction},
            "description": "查询知识图谱"
        }
    ]

async def plan_consistency_check(instruction: str) -> List[Dict]:
    """逻辑排查：全面检查"""
    return [
        {
            "step": 1,
            "action": "query_graph",
            "params": {"query_type": "timeline"},
            "description": "检查时间线"
        },
        {
            "step": 2,
            "action": "query_graph",
            "params": {"query_type": "entities"},
            "description": "检查角色状态"
        },
        {
            "step": 3,
            "action": "query_graph",
            "params": {"query_type": "conflicts"},
            "description": "检查矛盾冲突"
        }
    ]

async def plan_reader_simulation(instruction: str) -> List[Dict]:
    """读者视角：模拟试读"""
    return [
        {
            "step": 1,
            "action": "get_chapter",
            "params": {"mode": "full"},
            "description": "获取章节全文"
        },
        {
            "step": 2,
            "action": "analyze_reader_experience",
            "params": {"reader_type": "all"},
            "description": "模拟不同读者试读"
        }
    ]
```

---

### 3. Architect（结构设计专家）

#### 支持的场景
- `worldbuilding`（世界观演算）
- `character`（角色图谱）
- `outline`（大纲沙盘）

#### 当前状态
- ✅ Linear Chain 模式（analyze → design → output）
- ⏳ 未使用 `scenario` 字段

#### 适配建议

**方案 A：保持现状**
- Architect 继续使用 Linear Chain 模式
- 通用的分析和设计流程

**方案 B：场景优化（推荐）**
```python
async def design_node(state: ArchitectState):
    scenario = state.get("scenario")
    instruction = state.get("instruction")
    analysis = state.get("analysis", "")
    
    # 根据场景选择设计策略
    if scenario == "worldbuilding":
        # 世界观演算：力量体系、经济系统
        system_prompt = WORLDBUILDING_PROMPT.format(
            instruction=instruction,
            analysis=analysis
        )
    
    elif scenario == "character":
        # 角色图谱：MBTI、关系网
        system_prompt = CHARACTER_PROMPT.format(
            instruction=instruction,
            analysis=analysis
        )
    
    elif scenario == "outline":
        # 大纲沙盘：卷章纲、What-if 测试
        system_prompt = OUTLINE_PROMPT.format(
            instruction=instruction,
            analysis=analysis
        )
    
    else:
        # 默认逻辑
        system_prompt = DESIGN_SYSTEM_PROMPT.format(
            instruction=instruction,
            analysis=analysis
        )
    
    # 调用 LLM
    llm = get_llm_provider(state.get("novel_context", {}).get("model", "deepseek"))
    response = await llm.chat([
        Message(role="system", content=system_prompt),
        Message(role="user", content="请开始设计")
    ])
    
    return {"final_result": response.content}
```

---

### 4. Polisher（风格润色专家）

#### 支持的场景
- `polish`（文风润色）
- `proofread`（校对排版）

#### 当前状态
- ✅ Linear Chain 模式（analyze_style → rewrite → safety_check → output）
- ⏳ 未使用 `scenario` 字段

#### 适配建议

**方案 A：保持现状**
- Polisher 继续使用 Linear Chain 模式
- 通用的润色流程

**方案 B：场景优化（推荐）**
```python
async def rewrite_node(state: PolisherState):
    scenario = state.get("scenario")
    original_text = state.get("original_text", "")
    style_analysis = state.get("style_analysis", "")
    
    # 根据场景选择润色策略
    if scenario == "polish":
        # 文风润色：消除口水话，统一文风
        system_prompt = POLISH_PROMPT.format(
            original_text=original_text,
            style_analysis=style_analysis
        )
    
    elif scenario == "proofread":
        # 校对排版：错别字、标点、违禁词
        system_prompt = PROOFREAD_PROMPT.format(
            original_text=original_text
        )
    
    else:
        # 默认逻辑
        system_prompt = REWRITE_SYSTEM_PROMPT.format(
            original_text=original_text,
            style_analysis=style_analysis
        )
    
    # 调用 LLM
    llm = get_llm_provider(state.get("novel_context", {}).get("model", "deepseek"))
    response = await llm.chat([
        Message(role="system", content=system_prompt),
        Message(role="user", content="请开始润色")
    ])
    
    return {"polished_text": response.content}
```

---

### 5. IDEEditor（文件操作专家）

#### 支持的场景
- 无需场景区分（纯文件操作）

#### 当前状态
- ✅ Pure Python 执行层
- ✅ 不需要 `scenario` 字段

#### 适配建议
- 无需修改

---

## 🚀 实施优先级

### 阶段 1：保持现状（当前）
- ✅ Supervisor 识别 12 个场景
- ✅ 场景信息传递给 Worker
- ✅ Worker 继续按现有逻辑执行
- ✅ 场景信息用于日志和监控

**优势**：
- 不破坏现有功能
- 快速上线
- 逐步优化

---

### 阶段 2：场景优化（未来）
- ⏳ LoreKeeper 根据场景调整查询策略
- ⏳ Architect 根据场景选择设计模板
- ⏳ Polisher 根据场景选择润色策略
- ⏳ Ghostwriter 根据场景调整创作风格

**优势**：
- 场景特定优化
- 更精准的策略选择
- 更好的用户体验

---

## 📊 场景使用统计（建议）

### 添加场景统计
```python
# 在每个 Worker 节点中添加
from app.langgraph_agent.task_state_manager import get_task_state_manager

async def worker_node(state: WorkerState):
    scenario = state.get("scenario")
    
    # 记录场景使用
    task_mgr = get_task_state_manager()
    task_mgr.log_event(
        session_id,
        "scenario_used",
        f"Worker: {worker_name}, Scenario: {scenario}"
    )
    
    # 执行逻辑
    ...
```

### 统计分析
- 哪些场景最常用？
- 哪些场景成功率最高？
- 哪些场景需要优化？

---

## 🎓 总结

### 当前状态
- ✅ 所有状态定义已包含 `scenario` 字段
- ✅ Supervisor 正确识别和传递场景
- ✅ Worker 可以获取场景信息

### 推荐方案
- **阶段 1**：保持现状，场景信息用于日志和监控
- **阶段 2**：根据使用数据，逐步优化高频场景

### 实施建议
1. 先上线阶段 1，确保系统稳定
2. 收集场景使用数据
3. 根据数据优化高频场景
4. 逐步完善场景特定策略

**Worker 节点无需立即修改，可以渐进式优化！** ✅
