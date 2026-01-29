# LangGraph Checkpoint 完整方案 - 存档与读档时机

## 🎯 核心答案

### Q1: Checkpointer 是自动维护还是手动维护？

**答案：完全自动维护！** ✅

LangGraph 会在以下时机**自动保存** Checkpoint：
1. 每个节点执行完毕后
2. 到达 `interrupt_before` 指定的节点前
3. Graph 执行完毕后

**你不需要手动调用任何保存方法！**

### Q2: 存档时机是什么？

**自动存档时机**：

```python
# 编译 Graph
compiled_graph = workflow.compile(
    checkpointer=AsyncSqliteSaver.from_conn_string("checkpoints.db"),
    interrupt_before=["human_review_plan", "task_review", "human_review_result"],
    debug=True
)

# 执行 Graph
async for event in graph.astream(initial_state, config=config):
    # 每个节点执行后，LangGraph 自动保存 Checkpoint
    # 你不需要做任何事情！
    pass
```

**详细时机**：

```
执行流程：
├─ Intent Router 节点
│   └─ 💾 自动保存 Checkpoint #1
├─ Planner 节点
│   └─ 💾 自动保存 Checkpoint #2
├─ 到达 human_review_plan 节点（interrupt_before）
│   └─ 💾 自动保存 Checkpoint #3
│   └─ ⏸️ Graph 暂停
├─ 用户批准后继续
├─ Executor 节点
│   └─ 💾 自动保存 Checkpoint #4
├─ Subagent 节点
│   └─ 💾 自动保存 Checkpoint #5
└─ Output 节点
    └─ 💾 自动保存 Checkpoint #6
    └─ ✅ Graph 完成
```

### Q3: 读档时机是什么？

**读档时机：调用 `graph.astream()` 时**

```python
config = {"configurable": {"thread_id": "session_123"}}

# 情况1：传入 initial_state（不读档，新游戏）
await graph.astream(initial_state, config=config)
# ❌ 不会读取 Checkpoint
# ❌ 会覆盖已有的 Checkpoint
# ✅ 适用于：开始新对话

# 情况2：不传 initial_state（读档，继续游戏）
await graph.astream(None, config=config)
# ✅ 自动读取最新的 Checkpoint
# ✅ 从上次暂停的位置继续执行
# ✅ 适用于：继续未完成的对话
```

## 📋 完整方案

### 方案架构

```
用户发起对话
    ↓
检查是否有未完成的 Checkpoint
    ↓
    ├─ 有 Checkpoint → 判断用户意图
    │   ├─ "继续" → 读档继续执行
    │   ├─ "进度" → 返回进度信息
    │   ├─ "取消" → 清除 Checkpoint
    │   └─ 新任务 → 询问是否打断
    │
    └─ 无 Checkpoint → 创建新对话
```

### 实施代码

```python
# backend/app/api/endpoints/ws_agent.py

async def sse_event_generator(
    user_input: str,
    user_id: str,
    session_id: str,
    context_data: Dict[str, Any],
    db: Session
) -> AsyncGenerator[str, None]:
    """SSE 事件生成器 - 支持 Checkpoint 恢复"""
    
    # 1. 获取 Graph 和配置
    graph = get_agent_graph()
    config = {"configurable": {"thread_id": session_id}, "recursion_limit": 100}
    
    # 2. 🔥 检查是否有未完成的 Checkpoint
    state = await graph.aget_state(config)
    
    should_resume = False  # 是否恢复执行
    should_create_new = False  # 是否创建新对话
    
    # 3. 判断 Checkpoint 状态
    if state and state.next:  # 🔥 有未完成的 Checkpoint
        logger.info(f"📋 检测到未完成的 Checkpoint")
        logger.info(f"   next_nodes: {state.next}")
        logger.info(f"   mode: {state.values.get('core', {}).get('mode')}")
        
        mode = state.values.get("core", {}).get("mode", "")
        current_step_index = state.values.get("core", {}).get("current_step_index", 0)
        plan = state.values.get("core", {}).get("high_level_plan", [])
        
        # 🔥 情况1：等待计划审批
        if mode == "awaiting_approval":
            logger.info("📋 状态：等待计划审批")
            
            result = await handle_plan_approval(
                user_input=user_input,
                state=state,
                session_id=session_id,
                db=db
            )
            
            if result["action"] == "approve":
                # 用户批准，恢复执行
                yield sse_event("content", content="✅ 收到，正在按计划执行...\n\n")
                should_resume = True
            
            elif result["action"] == "replan":
                # 用户要求修改，推送新计划
                yield sse_event("content", content="📝 已调整计划，请查看：\n\n")
                yield sse_event("plan_generated", plan=result["new_plan"], requires_approval=True)
                yield sse_event("session_end", reason="awaiting_approval")
                return
            
            elif result["action"] == "reject":
                # 用户拒绝，清除 Checkpoint
                logger.info("❌ 用户拒绝计划，清除 Checkpoint")
                # 🔥 清除方法：创建新对话会自动覆盖
                yield sse_event("content", content="❌ 已取消计划。")
                yield sse_event("session_end", reason="user_rejected")
                return
        
        # 🔥 情况2：等待任务审核
        elif mode == "awaiting_task_review":
            logger.info("📋 状态：等待任务审核")
            
            from app.langgraph_agent.task_review_handler import handle_task_review
            
            result = await handle_task_review(
                user_input=user_input,
                state=state,
                session_id=session_id,
                db=db
            )
            
            if result["action"] in ["continue", "skip", "adjust"]:
                yield sse_event("content", content=f"✅ {result['message']}\n\n")
                should_resume = True
            
            elif result["action"] == "terminate":
                yield sse_event("content", content="🛑 已终止执行。")
                yield sse_event("session_end", reason="user_terminated")
                return
        
        # 🔥 情况3：正在执行中（关键！）
        elif mode == "executing":
            logger.info(f"📋 状态：正在执行中 (步骤 {current_step_index}/{len(plan)})")
            
            # 使用意图分类器判断用户意图
            from app.langgraph_agent.intent_classifier import classify_user_intent
            intent = classify_user_intent(user_input)
            
            if intent == "continue":
                # 用户要求继续执行
                logger.info("✅ 用户意图：继续执行")
                yield sse_event("content", content="✅ 继续执行...\n\n")
                should_resume = True
            
            elif intent == "status":
                # 用户询问进度
                logger.info("📊 用户意图：询问进度")
                
                progress_msg = f"📊 **当前进度**\n\n"
                progress_msg += f"- 总步骤：{len(plan)}\n"
                progress_msg += f"- 已完成：{current_step_index}\n"
                progress_msg += f"- 进度：{int(current_step_index / len(plan) * 100)}%\n\n"
                
                if current_step_index < len(plan):
                    current_step = plan[current_step_index]
                    progress_msg += f"**正在执行：**\n{current_step.get('description', '')}\n\n"
                
                progress_msg += "💡 输入 '继续' 可继续执行任务"
                
                yield sse_event("content", content=progress_msg)
                yield sse_event("session_end", reason="status_query")
                return
            
            elif intent == "cancel":
                # 用户取消任务
                logger.info("🛑 用户意图：取消任务")
                
                # 🔥 更新状态为 cancelled
                await graph.aupdate_state(config, {
                    "core": {
                        **state.values.get("core", {}),
                        "mode": "cancelled"
                    }
                })
                
                yield sse_event("content", content="❌ 已取消当前任务。")
                yield sse_event("session_end", reason="user_cancelled")
                return
            
            elif intent == "new_task":
                # 用户提出新任务
                logger.info("🆕 用户意图：新任务")
                
                # 询问用户是否打断当前任务
                yield sse_event("content", content=(
                    "⚠️ **当前有任务正在执行中**\n\n"
                    f"进度：{current_step_index}/{len(plan)} 步骤\n\n"
                    "**请选择：**\n"
                    "1. 输入 '继续' 完成当前任务\n"
                    "2. 输入 '取消' 放弃当前任务并开始新任务\n\n"
                    "💡 提示：取消后当前进度将丢失"
                ))
                yield sse_event("session_end", reason="awaiting_user_choice")
                return
        
        # 🔥 情况4：任务已完成
        elif mode == "completed":
            logger.info("✅ 状态：任务已完成，开始新对话")
            should_create_new = True
        
        # 🔥 情况5：任务已取消
        elif mode == "cancelled":
            logger.info("❌ 状态：任务已取消，开始新对话")
            should_create_new = True
        
        # 🔥 情况6：未知状态
        else:
            logger.warning(f"⚠️ 未知状态：{mode}，默认恢复执行")
            should_resume = True
    
    else:
        # 🔥 没有未完成的 Checkpoint，开始新对话
        logger.info("🆕 没有未完成的 Checkpoint，开始新对话")
        should_create_new = True
    
    # 4. 🔥 执行 Graph
    if should_resume:
        # ✅ 恢复执行（读档）
        logger.info("🔄 恢复执行现有 Checkpoint")
        logger.info("   ⚠️ 不传 initial_state，从 Checkpoint 恢复")
        
        # 🔥 关键：不传 initial_state
        async for event in graph.astream(None, config=config):
            yield process_event(event)
    
    elif should_create_new:
        # ✅ 创建新对话（新游戏）
        logger.info("🆕 创建新对话")
        logger.info("   ⚠️ 传入 initial_state，覆盖旧 Checkpoint")
        
        # 加载历史上下文
        from app.langgraph_agent.context_loader import load_session_context
        session_context = await load_session_context(session_id, max_messages=10)
        
        # 构建小说上下文
        novel_context = NovelContext(
            work_id=context_data.get('work_id', ''),
            user_id=user_id,
            # ... 其他字段
        )
        
        # 创建初始状态
        initial_state = create_initial_state(
            user_input=user_input,
            user_id=user_id,
            session_id=session_id,
            context=novel_context,
            max_iterations=10
        )
        initial_state["core"]["context_data"] = session_context.to_dict()
        
        # 🔥 关键：传入 initial_state
        async for event in graph.astream(initial_state, config=config):
            yield process_event(event)
    
    else:
        # 不应该到达这里
        logger.error("❌ 逻辑错误：should_resume 和 should_create_new 都为 False")
        yield sse_event("error", error="内部错误")
        return
```

## 🎯 最佳实践

### 1. Checkpoint 管理策略

```python
# ✅ 推荐：让 LangGraph 自动管理
# 你只需要：
# 1. 初始化 checkpointer
# 2. 判断何时读档、何时新建
# 3. 不需要手动保存或删除

checkpointer = AsyncSqliteSaver.from_conn_string("checkpoints.db")
graph = workflow.compile(checkpointer=checkpointer)
```

### 2. 读档判断逻辑

```python
# ✅ 标准流程
state = await graph.aget_state(config)

if state and state.next:  # 有未完成的 Checkpoint
    # 根据 mode 和用户意图决定
    if should_resume:
        await graph.astream(None, config=config)  # 读档
    else:
        # 返回提示或询问用户
        ...
else:  # 没有 Checkpoint
    await graph.astream(initial_state, config=config)  # 新建
```

### 3. 清除 Checkpoint 的方法

```python
# 方法1：创建新对话（推荐）
# 传入 initial_state 会自动覆盖旧 Checkpoint
await graph.astream(initial_state, config=config)

# 方法2：手动删除（不推荐，除非特殊需求）
# 直接操作 SQLite 数据库
# DELETE FROM checkpoints WHERE thread_id = 'session_123'
```

### 4. 多会话隔离

```python
# ✅ 使用不同的 thread_id 隔离不同会话
config_session1 = {"configurable": {"thread_id": "session_123"}}
config_session2 = {"configurable": {"thread_id": "session_456"}}

# 互不干扰
await graph.astream(state1, config=config_session1)
await graph.astream(state2, config=config_session2)
```

### 5. Checkpoint 生命周期

```python
# Checkpoint 会一直保存在 SQLite 中，直到：
# 1. 被新的 initial_state 覆盖
# 2. 手动删除数据库文件
# 3. 手动清理过期数据

# ✅ 推荐：定期清理过期 Checkpoint
async def cleanup_old_checkpoints(days=30):
    """清理 N 天前的 Checkpoint"""
    # DELETE FROM checkpoints 
    # WHERE created_at < datetime('now', '-30 days')
    pass
```

## 📊 完整流程图

```
用户发起对话
    ↓
graph.aget_state(config)  # 检查 Checkpoint
    ↓
    ├─ state.next 不为空（有未完成的 Checkpoint）
    │   ↓
    │   检查 mode
    │   ├─ awaiting_approval → 处理审批 → 恢复执行
    │   ├─ awaiting_task_review → 处理审核 → 恢复执行
    │   ├─ executing → 判断意图
    │   │   ├─ continue → 恢复执行
    │   │   ├─ status → 返回进度
    │   │   ├─ cancel → 取消任务
    │   │   └─ new_task → 询问用户
    │   ├─ completed → 创建新对话
    │   └─ cancelled → 创建新对话
    │
    └─ state.next 为空（没有 Checkpoint）
        ↓
        创建新对话
```

## 🔍 调试技巧

### 1. 查看当前 Checkpoint

```python
state = await graph.aget_state(config)

print(f"Next nodes: {state.next}")
print(f"Mode: {state.values.get('core', {}).get('mode')}")
print(f"Step: {state.values.get('core', {}).get('current_step_index')}")
print(f"Plan: {state.values.get('core', {}).get('high_level_plan')}")
```

### 2. 查看 Checkpoint 历史

```python
# 获取所有 Checkpoint
checkpoints = await graph.aget_state_history(config)

for checkpoint in checkpoints:
    print(f"Checkpoint ID: {checkpoint.config['configurable']['checkpoint_id']}")
    print(f"Created at: {checkpoint.metadata.get('created_at')}")
    print(f"Next nodes: {checkpoint.next}")
```

### 3. 回滚到指定 Checkpoint

```python
# 获取历史 Checkpoint
checkpoints = await graph.aget_state_history(config)

# 选择要回滚的 Checkpoint
target_checkpoint = checkpoints[2]  # 第3个 Checkpoint

# 回滚
config_with_checkpoint = {
    "configurable": {
        "thread_id": session_id,
        "checkpoint_id": target_checkpoint.config['configurable']['checkpoint_id']
    }
}

# 从该 Checkpoint 继续执行
await graph.astream(None, config=config_with_checkpoint)
```

## 📝 总结

### Checkpoint 是自动维护的！

- ✅ **自动保存**：每个节点执行后自动保存
- ✅ **自动读取**：调用 `astream(None, config)` 时自动读取
- ✅ **自动覆盖**：调用 `astream(initial_state, config)` 时自动覆盖
- ❌ **不需要手动保存**：LangGraph 全自动处理

### 你只需要做两件事：

1. **初始化 checkpointer**（一次性）
   ```python
   checkpointer = AsyncSqliteSaver.from_conn_string("checkpoints.db")
   graph = workflow.compile(checkpointer=checkpointer)
   ```

2. **判断何时读档、何时新建**（每次对话）
   ```python
   state = await graph.aget_state(config)
   
   if state and state.next and should_resume:
       await graph.astream(None, config=config)  # 读档
   else:
       await graph.astream(initial_state, config=config)  # 新建
   ```

### 关键原则：

- 🔥 **有 Checkpoint 且用户要继续** → 不传 `initial_state`（读档）
- 🔥 **没有 Checkpoint 或用户要新建** → 传 `initial_state`（新游戏）
- 🔥 **永远不要手动操作 Checkpoint**（除非特殊需求）

就这么简单！🎮

