# 🤔 Supervisor + SOP 架构评估

## 📋 Gemini 的建议

**核心思路**：Supervisor + SOP (Standard Operating Procedure)
- **Supervisor**：动态路由和决策
- **SOP**：标准操作流程（针对不同场景的固定流程）

---

## 🎯 什么是 SOP？

### SOP (Standard Operating Procedure) 定义

**传统定义**：标准操作程序，企业管理中的固定流程文档

**在 AI Agent 中的含义**：
- 针对特定场景的**最佳实践流程**
- 以**文档/配置**形式存在
- Supervisor 参考 SOP 做决策

### 示例：续写章节的 SOP

```yaml
# continuation_sop.yaml
name: 续写章节标准流程
scenario: continuation
version: 1.0

steps:
  - step: 1
    name: 生成细纲
    worker: Ghostwriter
    params:
      content_type: outline
      context_needs:
        - novel_outline
        - latest_chapter_tail
        - continuation_context
    
  - step: 2
    name: 一致性校验
    worker: LoreKeeper
    params:
      scenario: consistency_check
    conditions:
      - outline_scratchpad is not empty
      - is_new_chapter == false
    
  - step: 3
    name: 生成正文
    worker: Ghostwriter
    params:
      content_type: draft
    conditions:
      - outline_approved == true
    
  - step: 4
    name: 写入文件
    worker: IDEEditor
    conditions:
      - draft_scratchpad is not empty
```

---

## 🔍 Supervisor + SOP vs 你当前的架构

### 方案对比

| 维度 | 当前架构 | Supervisor + SOP | 显式工作流 |
|------|---------|-----------------|-----------|
| **决策方式** | LLM 动态决策 | LLM + SOP 引导 | 固定流程 |
| **灵活性** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **可预测性** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **维护成本** | 低 | 中 | 高 |
| **LLM 调用** | 多 | 中 | 少 |
| **最佳实践沉淀** | Prompt | SOP 文档 | 工作流配置 |

---

## 💡 Supervisor + SOP 的核心思想

### 架构图

```
用户输入 → Scenario Detector → 加载对应 SOP
                                    ↓
                            Supervisor (参考 SOP)
                                    ↓
                        LLM 决策（SOP 作为指导）
                                    ↓
                            调度 Worker 执行
                                    ↓
                        检查 SOP 的下一步建议
                                    ↓
                        继续决策或完成任务
```

### 关键点

1. **SOP 不是强制流程**
   - SOP 是"建议"，不是"命令"
   - Supervisor 可以根据实际情况偏离 SOP
   - 保留 LLM 的动态决策能力

2. **SOP 作为 Prompt 的一部分**
   ```python
   system_prompt = f"""
   你是 Supervisor，负责调度专家团队。
   
   当前场景：{scenario}
   
   参考 SOP（标准操作流程）：
   {sop_content}
   
   ⚠️ 注意：SOP 是建议，不是强制。
   你可以根据实际情况灵活调整。
   
   当前状态：{current_state}
   已完成步骤：{completed_steps}
   
   请决策下一步。
   """
   ```

3. **SOP 帮助 LLM 做更好的决策**
   - 提供最佳实践参考
   - 减少 LLM 的"探索"成本
   - 提高决策质量

---

## 🎯 Supervisor + SOP vs 显式工作流

### 核心区别

| 特性 | Supervisor + SOP | 显式工作流 |
|------|-----------------|-----------|
| **执行方式** | LLM 参考 SOP 决策 | 代码执行固定流程 |
| **偏离能力** | ✅ 可以偏离 SOP | ❌ 无法偏离流程 |
| **适应性** | ✅ 根据状态调整 | ❌ 固定步骤 |
| **复杂度** | 低（SOP 是文档） | 高（需要流程引擎） |

### 示例：用户中途改变需求

**场景**：
```
用户: "写第10章"
系统: 开始执行续写流程...
用户: "等等，我想先查一下第9章的内容"
```

#### 显式工作流的处理
```python
# ❌ 无法中途切换
workflow = ContinuationWorkflow()
workflow.execute()  # 必须完成当前流程

# 用户的新需求被阻塞
```

#### Supervisor + SOP 的处理
```python
# ✅ 灵活响应
supervisor_prompt = f"""
参考 SOP：续写流程建议先生成细纲...

但用户现在说："{user_input}"

请决策：是继续 SOP 流程，还是响应用户新需求？
"""

# LLM 决策：暂停 SOP，先响应查询
decision = SupervisorDecision(
    next_worker="LoreKeeper",
    instruction="查询第9章内容",
    reasoning="用户需求优先，暂停 SOP 流程"
)
```

---

## 🚀 Supervisor + SOP 的实现方案

### 方案1：轻量级 SOP（推荐 ⭐）

**核心思想**：SOP 作为 Prompt 的一部分，不改变架构

#### 实现

```python
# sop_library.py
SOP_LIBRARY = {
    "continuation": """
    ## 📋 续写章节标准流程 (SOP)
    
    **推荐步骤**：
    1. 生成细纲（Ghostwriter, content_type="outline"）
       - context_needs: novel_outline, latest_chapter_tail, continuation_context
    
    2. 一致性校验（LoreKeeper, scenario="consistency_check"）
       - 仅对已有章节执行
       - 新章节跳过此步骤
    
    3. 生成正文（Ghostwriter, content_type="draft"）
       - 前置条件：outline_approved == true
    
    4. 写入文件（IDEEditor）
    
    **注意**：
    - 这是建议流程，你可以根据实际情况调整
    - 如果用户中途改变需求，优先响应用户
    - 如果某步骤失败，可以跳过或换个思路
    """,
    
    "rewrite": """
    ## 📋 重写章节标准流程 (SOP)
    
    **推荐步骤**：
    1. 加载上下文（LoreKeeper）
       - context_needs: novel_outline, current_chapter_l1, prev_chapters_l1
    
    2. 生成新内容（Ghostwriter, content_type="draft"）
    
    3. 可选润色（Polisher）
    
    4. 写入文件（IDEEditor）
    """,
    
    # ... 其他场景的 SOP
}

# supervisor_node.py
async def supervisor_node(state: AgentState):
    scenario = detect_scenario(state)
    
    # 🔥 加载对应的 SOP
    sop = SOP_LIBRARY.get(scenario, "")
    
    # 🔥 将 SOP 注入 Prompt
    system_prompt = f"""
    你是 Supervisor，负责调度专家团队。
    
    当前场景：{scenario}
    
    {sop}
    
    当前状态：{current_state}
    已完成步骤：{completed_steps}
    
    请参考 SOP，决策下一步。
    """
    
    # LLM 决策
    decision = await llm.ainvoke(system_prompt)
    return decision
```

**优势**：
- ✅ 实现简单（只需添加 SOP 文档）
- ✅ 保留 LLM 的动态决策能力
- ✅ 无需改变现有架构
- ✅ 易于维护和更新

**劣势**：
- ⚠️ SOP 只是"建议"，LLM 可能不遵守
- ⚠️ 无法强制执行流程

---

### 方案2：SOP + 检查点（中等复杂度）

**核心思想**：SOP 定义检查点，Supervisor 在检查点验证状态

#### 实现

```python
# sop_with_checkpoints.py
class SOPCheckpoint:
    """SOP 检查点"""
    name: str
    required_conditions: List[str]  # 必须满足的条件
    recommended_next: str           # 推荐的下一步

SOP_WITH_CHECKPOINTS = {
    "continuation": [
        SOPCheckpoint(
            name="outline_generated",
            required_conditions=["outline_scratchpad is not empty"],
            recommended_next="LoreKeeper (consistency_check)"
        ),
        SOPCheckpoint(
            name="outline_approved",
            required_conditions=["outline_approved == true"],
            recommended_next="Ghostwriter (draft)"
        ),
        SOPCheckpoint(
            name="draft_generated",
            required_conditions=["draft_scratchpad is not empty"],
            recommended_next="IDEEditor (write_file)"
        ),
    ]
}

# supervisor_node.py
async def supervisor_node(state: AgentState):
    scenario = detect_scenario(state)
    checkpoints = SOP_WITH_CHECKPOINTS.get(scenario, [])
    
    # 🔥 检查当前处于哪个检查点
    current_checkpoint = None
    for cp in checkpoints:
        if all(eval_condition(state, cond) for cond in cp.required_conditions):
            current_checkpoint = cp
            break
    
    # 🔥 如果在检查点，提供推荐
    if current_checkpoint:
        hint = f"根据 SOP，推荐下一步：{current_checkpoint.recommended_next}"
    else:
        hint = "当前不在 SOP 检查点，请自由决策"
    
    # 🔥 将提示注入 Prompt
    system_prompt = f"""
    {hint}
    
    请决策下一步。
    """
    
    decision = await llm.ainvoke(system_prompt)
    return decision
```

**优势**：
- ✅ 在关键点提供强提示
- ✅ 保留灵活性
- ✅ 可以验证流程完整性

**劣势**：
- ⚠️ 需要定义检查点逻辑
- ⚠️ 增加一定复杂度

---

### 方案3：SOP + 决策缓存（最优方案 ⭐⭐⭐）

**核心思想**：结合 SOP 和决策缓存，在确定性阶段跳过 LLM

#### 实现

```python
# sop_with_cache.py
class SOPStep:
    """SOP 步骤"""
    name: str
    worker: str
    params: Dict
    conditions: List[str]
    is_deterministic: bool  # 🔥 是否是确定性步骤

SOP_STEPS = {
    "continuation": [
        SOPStep(
            name="生成细纲",
            worker="Ghostwriter",
            params={"content_type": "outline"},
            conditions=[],
            is_deterministic=True  # 🔥 第一步总是生成细纲
        ),
        SOPStep(
            name="一致性校验",
            worker="LoreKeeper",
            params={"scenario": "consistency_check"},
            conditions=["outline_scratchpad is not empty", "not is_new_chapter"],
            is_deterministic=True  # 🔥 细纲后必然校验
        ),
        SOPStep(
            name="生成正文",
            worker="Ghostwriter",
            params={"content_type": "draft"},
            conditions=["outline_approved == true"],
            is_deterministic=True  # 🔥 校验通过后必然写正文
        ),
        SOPStep(
            name="写入文件",
            worker="IDEEditor",
            params={},
            conditions=["draft_scratchpad is not empty"],
            is_deterministic=True  # 🔥 正文后必然写文件
        ),
    ]
}

# supervisor_node.py
async def supervisor_node(state: AgentState):
    scenario = detect_scenario(state)
    sop_steps = SOP_STEPS.get(scenario, [])
    
    # 🔥 查找当前应该执行的 SOP 步骤
    for step in sop_steps:
        # 检查条件是否满足
        if all(eval_condition(state, cond) for cond in step.conditions):
            # 🔥 如果是确定性步骤，直接返回（跳过 LLM）
            if step.is_deterministic:
                logger.info(f"✅ SOP 确定性步骤：{step.name} → {step.worker}")
                return SupervisorDecision(
                    next_worker=step.worker,
                    instruction=f"执行 SOP 步骤：{step.name}",
                    reasoning=f"SOP 确定性步骤，跳过 LLM",
                    **step.params
                )
    
    # 🔥 如果不在 SOP 流程中，调用 LLM 决策
    logger.info("⚠️ 不在 SOP 流程中，调用 LLM 决策")
    return await llm_decide(state)
```

**优势**：
- ✅ 确定性步骤跳过 LLM（减少 50-70% LLM 调用）
- ✅ 保留灵活性（非确定性步骤仍用 LLM）
- ✅ 性能最优
- ✅ 可预测性高

**劣势**：
- ⚠️ 需要标记确定性步骤
- ⚠️ 需要条件判断逻辑

---

## 📊 三种方案对比

| 方案 | 复杂度 | 灵活性 | 性能 | LLM 调用 | 推荐度 |
|------|--------|--------|------|---------|--------|
| 轻量级 SOP | 低 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | 多 | ⭐⭐⭐⭐ |
| SOP + 检查点 | 中 | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | 中 | ⭐⭐⭐⭐ |
| **SOP + 决策缓存** | **中** | **⭐⭐⭐⭐** | **⭐⭐⭐⭐⭐** | **少** | **⭐⭐⭐⭐⭐** |

---

## 🎯 我的建议

### ✅ 推荐：采用 Supervisor + SOP（方案3：SOP + 决策缓存）

#### 理由

1. **兼顾灵活性和性能**
   - 确定性步骤跳过 LLM（性能提升 50-70%）
   - 非确定性步骤仍用 LLM（保留灵活性）

2. **符合 LangGraph 理念**
   - 不是固定工作流，而是"智能引导"
   - Supervisor 仍然是决策中心
   - SOP 是"助手"，不是"老板"

3. **易于实现和维护**
   - 基于现有架构，只需添加 SOP 定义
   - SOP 以代码形式存在，易于版本控制
   - 无需引入复杂的工作流引擎

4. **最佳实践沉淀**
   - SOP 文档化最佳实践
   - 新场景只需添加 SOP 定义
   - 团队协作更容易

#### 与显式工作流的区别

| 特性 | Supervisor + SOP | 显式工作流 |
|------|-----------------|-----------|
| **决策权** | Supervisor（LLM） | 工作流引擎（代码） |
| **偏离能力** | ✅ 可以偏离 SOP | ❌ 无法偏离流程 |
| **复杂度** | 中（SOP 定义） | 高（流程引擎 + 配置） |
| **架构层数** | 3 层 | 5 层 |

---

## 🚀 实施计划

### Phase 1: 定义 SOP（Week 1）

```python
# backend/app/langgraph_agent/sop/
├── __init__.py
├── base.py              # SOP 基类
├── library.py           # SOP 库
└── steps/
    ├── continuation.py  # 续写 SOP
    ├── rewrite.py       # 重写 SOP
    ├── outline.py       # 大纲 SOP
    └── query.py         # 查询 SOP
```

#### 任务清单
- [ ] 创建 SOP 目录结构
- [ ] 定义 `SOPStep` 数据结构
- [ ] 编写 4 个核心场景的 SOP
- [ ] 标记确定性步骤

### Phase 2: 集成到 Supervisor（Week 2）

```python
# supervisor_node.py
async def supervisor_node(state: AgentState):
    scenario = detect_scenario(state)
    
    # 🔥 尝试匹配 SOP 步骤
    sop_decision = try_sop_step(state, scenario)
    if sop_decision:
        return sop_decision  # 确定性步骤，直接返回
    
    # 🔥 否则调用 LLM（带 SOP 提示）
    sop_hint = get_sop_hint(scenario)
    return await llm_decide(state, sop_hint)
```

#### 任务清单
- [ ] 实现 `try_sop_step()` 函数
- [ ] 实现条件判断逻辑
- [ ] 集成到 Supervisor
- [ ] 添加日志和监控

### Phase 3: 测试和优化（Week 3）

- [ ] 单元测试（每个 SOP）
- [ ] 集成测试（端到端）
- [ ] 性能测试（LLM 调用次数）
- [ ] A/B 测试（对比旧架构）

---

## 📈 预期收益

### 性能提升

| 指标 | 当前架构 | Supervisor + SOP | 提升 |
|------|---------|-----------------|------|
| LLM 调用次数 | 6 次/任务 | 2-3 次/任务 | ⬇️ 50-70% |
| 响应时间 | 30s | 20-25s | ⬇️ 20-30% |
| Token 消耗 | 100% | 40-50% | ⬇️ 50-60% |

### 质量提升

- ✅ 决策更一致（遵循最佳实践）
- ✅ 错误更少（确定性步骤不会出错）
- ✅ 可预测性更高（用户知道会发生什么）

### 开发效率提升

- ✅ 新场景只需添加 SOP 定义
- ✅ 最佳实践文档化
- ✅ 团队协作更容易

---

## 🎓 总结

### Gemini 的建议很好！

**Supervisor + SOP 是一个优秀的折中方案**：
- ✅ 保留 LangGraph 的动态性
- ✅ 沉淀最佳实践（SOP）
- ✅ 提升性能（决策缓存）
- ✅ 易于实现和维护

### 与显式工作流的区别

| 特性 | Supervisor + SOP | 显式工作流 |
|------|-----------------|-----------|
| **本质** | LLM + 引导 | 固定流程 |
| **灵活性** | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **性能** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **复杂度** | 中 | 高 |
| **推荐度** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ |

### 最终建议

**采用 Supervisor + SOP（方案3：SOP + 决策缓存）**

**实施步骤**：
1. Week 1: 定义 4 个核心场景的 SOP
2. Week 2: 集成到 Supervisor
3. Week 3: 测试和优化

**预期收益**：
- 性能提升 20-30%
- LLM 调用减少 50-70%
- 保留 100% 灵活性

---

**需要我帮你开始实施吗？比如先定义续写场景的 SOP？**
