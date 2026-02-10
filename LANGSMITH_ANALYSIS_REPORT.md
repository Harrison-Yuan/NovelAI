# LangSmith 执行分析报告

**分析时间**: 2026-02-10  
**运行 ID**: 019c47aa-3c80-7022-a501-5bf6bae525e4  
**用户输入**: "我想重写201章"  
**执行时长**: 378.2秒

---

## 📊 执行流程概览

```
用户输入: "我想重写201章"
    ↓
1. LoreKeeper (查询201章内容) ✅ 
   - 耗时: ~60s
   - 输出: lore_scratchpad (5000+ 字)
    ↓
2. Supervisor 决策 → Ghostwriter
    ↓
3. Ghostwriter (创作新章节) ✅
   - draft (59.5s)
   - critic (20.7s) → 评分 83
   - refine (76.6s)
   - critic (11.0s) → 评分 83
   - refine (70.2s)
   - critic (10.3s) → 评分 83
   - refine (83.1s)
   - critic (18.3s) → 评分 83
   - refine (⏳ pending - 死循环)
   - 输出: draft_scratchpad (5044 字)
    ↓
4. Supervisor 决策 → Polisher
    ↓
5. Polisher (润色文本) ✅
   - analyze_style (40.5s)
   - rewrite (87.9s)
   - safety_check (1.6s)
   - 子图内部输出: final_result (5029 字) ✅
   - 主图状态: polisher_scratchpad (0 字) ❌
    ↓
6. Supervisor 决策 → ??? 
   - 决策: "Polisher" (但实际路由到 output)
   - 应该: human_review 或 applier
    ↓
7. Output (直接输出) ❌
   - final_output: "✨ 完成啦！我们一起完成了 3 个步骤..."
   - 没有经过 applier 节点
   - 章节201未写入数据库
```

---

## 🐛 发现的问题（按严重程度排序）

### 🔥🔥🔥 问题 1: Polisher 的 `polisher_scratchpad` 未写入主图状态

**现象**:
- Polisher 子图内部执行正常
  - `safety_check` 节点输出: `final_result: 5029 字`
  - 内容预览正常，包含完整章节
- 但 `sub_polisher_node` 返回后，主图状态中:
  - `polisher_scratchpad: 0 字` ❌（应该是 5029 字）
  - `draft_scratchpad: 5044 字`（保持不变）

**影响**:
- ❌ 润色后的文本丢失
- ❌ Supervisor 看不到润色结果
- ❌ 最终输出的是初稿而不是润色稿
- ❌ 用户看到的是未润色的版本

**代码位置**: `backend/app/langgraph_agent/graph.py:456`

```python
return update_core(state,
    polisher_scratchpad=final_result,  # 🔥 写入 scratchpad
    subagent_results=subagent_results,
    worker_instruction=""
)
```

**可能原因**:
1. LangGraph 的状态合并机制问题
2. `update_core` 返回的新状态没有被正确传播
3. 子图包装器的返回值处理有问题

**修复方案**:
```python
# 方案 1: 添加详细日志追踪
logger.info(f"🔍 Polisher 子图 final_result: {len(final_result)} 字")
updated_state = update_core(state,
    polisher_scratchpad=final_result,
    subagent_results=subagent_results,
    worker_instruction=""
)
logger.info(f"🔍 更新后 polisher_scratchpad: {len(updated_state['core'].get('polisher_scratchpad', ''))} 字")
return updated_state

# 方案 2: 检查 LangGraph 的 reducer 配置
# 确保 polisher_scratchpad 字段有正确的 reducer
```

---

### 🔥🔥🔥 问题 2: 未经过 `applier` 节点，章节内容未写入数据库

**现象**:
- 执行流程: `... → Polisher → Supervisor → output → END`
- **缺失**: `human_review` 和 `applier` 节点
- 最终输出: "✨ 完成啦！我们一起完成了 3 个步骤..."

**影响**:
- ❌ 生成的章节内容没有写入数据库
- ❌ 用户看到"完成啦"的提示，但实际上章节201没有被更新
- ❌ 用户刷新页面后发现章节没有变化

**根本原因**:
- Supervisor 在 Polisher 之后直接决策为 `FINISH`（路由到 `output`）
- 没有进入 `human_review` → `applier` 流程

**应该的流程**:
```
Polisher → Supervisor → human_review → (用户确认) → applier → output
```

**或者简化流程**:
```
Polisher → Supervisor → applier → output
```

**修复方案**:
```python
# 在 Supervisor prompt 中明确规则:
"""
## ⚠️ 重要规则
- 当所有创作步骤完成后（Ghostwriter 或 Polisher 完成），必须返回 human_review
- 不要直接返回 FINISH，因为需要将结果写入数据库
- 只有在纯查询任务（只有 LoreKeeper）时才能直接 FINISH
"""

# 或者在 route_supervisor 中添加逻辑:
def route_supervisor(state: AgentState) -> str:
    runtime = state.get("runtime", {})
    core = state.get("core", {})
    decision = runtime.get("supervisor_decision", "")
    
    # 🔥 如果有 draft 或 polisher 结果，强制进入 human_review
    if decision == "FINISH":
        draft = core.get("draft_scratchpad", "")
        polished = core.get("polisher_scratchpad", "")
        if draft or polished:
            logger.info("🔄 检测到创作结果，重定向到 human_review")
            return "human_review"
    
    return WORKER_TO_NODE.get(decision, "output")
```

---

### 🔥🔥 问题 3: Supervisor 决策逻辑缺陷

**现象**:
- 第二次 Supervisor 决策（Polisher 之后）:
  - 输入状态: `polisher_scratchpad: 0 字`（因为问题1）
  - 决策: `supervisor_decision: "Polisher"`（又要调用 Polisher？）
  - 实际路由: `output`（因为 route_supervisor 的映射）

**问题分析**:
1. Supervisor 看到 `polisher_scratchpad` 为空，可能认为 Polisher 没执行
2. 但 `subagent_results` 中显示 Polisher 已成功执行
3. Supervisor 的决策和实际路由不一致

**修复方案**:
```python
# 在 Supervisor prompt 中加入 scratchpad 检查逻辑（已完成）
# 并明确完成条件:
"""
## 🤔 决策思路
1. **优先检查 Scratchpad**：看看专家已经产出了什么资料
   - 如果 Polisher 已有润色稿 → 必须返回 human_review（不是 FINISH）
   - 如果 Ghostwriter 已有初稿且用户只要求创作 → 返回 human_review
   ...
"""
```

---

### 🔥 问题 4: Ghostwriter 死循环（已修复，需验证）

**现象**:
- Ghostwriter 执行了 4 轮 refine
- 评分一直是 83 分（< 85）
- `iteration` 字段一直是 1，从未递增
- 最终因为某种原因停止（可能是超时或手动中断）

**根本原因**:
- `refine_node` 只返回 `{"draft": refined}`
- 没有递增 `iteration` 字段
- 导致 `should_refine` 永远返回 `refine`

**修复状态**: ✅ 已在 commit `338f9a9d1` 中修复

**修复内容**:
```python
# refine_node 现在正确递增 iteration
return {"draft": refined, "iteration": iteration + 1}
```

**需要验证**: 下次运行时检查 LangSmith 日志，确认 iteration 正确递增

---

### 🔥 问题 5: `final_output` 不包含实际内容

**现象**:
- Polisher 之后的 Supervisor 输出: `final_output: ""`（空）
- 最终 output 节点输出: `final_output: "✨ 完成啦！我们一起完成了 3 个步骤..."`

**问题**:
- `final_output` 应该包含实际的章节内容或指向 scratchpad
- 当前只是一个通用的完成提示
- 用户无法直接看到生成的内容

**修复方案**:
```python
# 在 output_node 中，将 scratchpad 内容写入 final_output
async def output_node(state: AgentState, runtime) -> Dict[str, Any]:
    core = state["core"]
    
    # 优先使用 polisher_scratchpad，其次 draft_scratchpad
    polished = core.get("polisher_scratchpad", "")
    draft = core.get("draft_scratchpad", "")
    lore = core.get("lore_scratchpad", "")
    
    if polished:
        content = polished
        source = "润色稿"
    elif draft:
        content = draft
        source = "初稿"
    elif lore:
        content = lore
        source = "查询结果"
    else:
        content = "任务已完成"
        source = "通用"
    
    final_output = f"## {source}\n\n{content}"
    
    return update_core(state,
        final_output=final_output,
        mode="completed"
    )
```

---

## 📋 问题总结表

| # | 问题 | 严重程度 | 影响 | 状态 |
|---|------|---------|------|------|
| 1 | `polisher_scratchpad` 未写入 | 🔥🔥🔥 | 润色结果丢失 | 待修复 |
| 2 | 未经过 `applier` 节点 | 🔥🔥🔥 | 章节未写入数据库 | 待修复 |
| 3 | Supervisor 决策逻辑缺陷 | 🔥🔥 | 跳过必要步骤 | 待修复 |
| 4 | Ghostwriter 死循环 | 🔥 | 资源浪费 | ✅ 已修复 |
| 5 | `final_output` 不包含实际内容 | 🔥 | 用户体验差 | 待修复 |

---

## 🔧 修复优先级

### 第一优先级（必须立即修复）
1. **问题 2**: 修复 Supervisor 决策逻辑，确保进入 `applier` 节点
2. **问题 1**: 调查并修复 `polisher_scratchpad` 未写入的问题

### 第二优先级（重要但不紧急）
3. **问题 5**: 改进 `final_output` 的内容展示
4. **问题 3**: 优化 Supervisor 的决策提示词

### 第三优先级（验证）
5. **问题 4**: 验证 Ghostwriter 死循环修复是否生效

---

## 🎯 下一步行动

1. **立即**: 修复问题 2（Supervisor → applier 流程）
2. **立即**: 调查问题 1（polisher_scratchpad 丢失）
3. **测试**: 运行完整流程，验证所有修复
4. **监控**: 使用 LangSmith 追踪下次执行

---

## 📝 经验教训

1. **状态传播问题难以发现**: 子图内部正常，但主图状态未更新
2. **需要端到端测试**: 不能只测试单个节点，要测试完整流程
3. **LangSmith 是关键工具**: 能够追踪每个节点的输入输出
4. **多层防护很重要**: Ghostwriter 的死循环被修复，但暴露了其他问题
5. **决策逻辑要明确**: Supervisor 的 prompt 需要更清晰的规则

---

## 🔍 调试技巧总结

1. **使用 LangSmith 追踪完整执行流程**
2. **检查每个节点的输入输出**
3. **对比子图内部状态和主图状态**
4. **查看 Supervisor 的决策历史**
5. **验证状态更新是否生效**

