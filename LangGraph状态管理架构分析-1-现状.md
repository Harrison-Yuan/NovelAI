# LangGraph 状态管理架构深度分析（第1部分：现状）

## 一、当前架构概览

### 1.1 核心组件

```
┌─────────────────────────────────────────────────────────────┐
│                    LangGraph Agent 架构                      │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐      ┌──────────────┐                    │
│  │  StateGraph  │──────│ MemorySaver  │ (Checkpointer)     │
│  │  (11 nodes)  │      │  (内存存储)   │                    │
│  └──────────────┘      └──────────────┘                    │
│         │                      │                             │
│         │                      │                             │
│  ┌──────▼──────────────────────▼─────┐                     │
│  │        AgentState (3层)            │                     │
│  │  ┌─────────────────────────────┐  │                     │
│  │  │ core: 核心业务状态          │  │                     │
│  │  │  - high_level_plan          │  │                     │
│  │  │  - subagent_results         │  │                     │
│  │  │  - mode, plan_approved      │  │                     │
│  │  └─────────────────────────────┘  │                     │
│  │  ┌─────────────────────────────┐  │                     │
│  │  │ runtime: 运行时临时状态     │  │                     │
│  │  │  - intent, current_subagent │  │                     │
│  │  └─────────────────────────────┘  │                     │
│  │  ┌─────────────────────────────┐  │                     │
│  │  │ metrics: 性能指标           │  │                     │
│  │  └─────────────────────────────┘  │                     │
│  └─────────────────────────────────┘  │                     │
│                                                              │
│  ┌──────────────────────────────────┐                      │
│  │  文件持久化 (项目本地)           │                      │
│  │  .novelai/agent/sessions/        │                      │
│  │    └── session-xxx.json          │                      │
│  └──────────────────────────────────┘                      │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 状态流转流程

#### 完整的对话流程

```
用户请求 "重写201章"
    ↓
[ws_agent.py] 创建 initial_state
    ↓
[intent_router] 识别意图 → "creation"
    ↓
[planner] 生成 high_level_plan [4步骤]
    ↓
[planner] 更新状态: mode="awaiting_approval"
    ↓
[human_review_plan] 中断点 ⏸️
    ↓
[MemorySaver] 保存状态快照到内存
    {
      "core": {
        "session_id": "session-xxx",
        "high_level_plan": [4步骤],
        "mode": "awaiting_approval",
        "plan_approved": False
      }
    }
    ↓
[ws_agent.py] 推送 plan_generated 事件
    ↓
[ws_agent.py] 保存消息到文件 {plan: [4步骤]}
    ↓
返回 session_end (等待用户批准)

─────────────────────────────────────────

用户点击 "同意"
    ↓
[ws_agent.py] 检测 mode="awaiting_approval"
    ↓
[plan_approval_handler] 识别意图 → "approve"
    ↓
[plan_approval_handler] 调用 graph.aupdate_state()
    更新: plan_approved=True, mode="execution"
    ↓
[ws_agent.py] ✅ 修复后：使用已有状态继续
    initial_state = None
    existing_plan = [4步骤]
    ↓
[SSEStreamManager] 调用 graph.astream(None, ...)
    LangGraph 从 MemorySaver 恢复状态
    ↓
[executor] 开始执行计划
    ↓
[sub_lore_keeper] 执行步骤1
    ↓
[executor] 执行步骤2, 3, 4...
    ↓
[human_review_result] 中断点 ⏸️ (可选)
    ↓
[applier] 应用结果
    ↓
[output] 生成最终输出
    ↓
[ws_agent.py] 保存消息到文件
    {
      plan: [4步骤],
      subagent_logs: [...],
      content: "..."
    }
    ↓
返回 session_end
```

## 二、MemorySaver (Checkpointer) 工作机制

### 2.1 MemorySaver 是什么？

`MemorySaver` 是 LangGraph 提供的**内存检查点存储器**，用于在图执行过程中保存和恢复状态。

```python
# graph.py
compiled_graph = workflow.compile(
    checkpointer=MemorySaver(),  # 🔥 内存检查点
    interrupt_before=["human_review_plan", "human_review_result"],
    debug=True
)
```

### 2.2 工作原理

#### 状态保存时机

```python
# LangGraph 内部逻辑（简化）
class CompiledStateGraph:
    async def astream(self, initial_state, config):
        thread_id = config["configurable"]["thread_id"]
        
        # 1. 如果 initial_state 为 None，从 checkpointer 恢复
        if initial_state is None:
            state = await self.checkpointer.aget(thread_id)
        else:
            state = initial_state
        
        # 2. 执行图节点
        for node in self.nodes:
            # 执行节点
            state = await node(state)
            
            # 3. 在中断点前保存状态
            if node.name in self.interrupt_before:
                await self.checkpointer.aput(thread_id, state)
                yield state
                return  # 中断执行
            
            yield state
        
        # 4. 执行完成后保存最终状态
        await self.checkpointer.aput(thread_id, state)
```

#### 状态恢复机制

```python
# 第一次对话
await graph.astream(
    initial_state={...},  # 传入新状态
    config={"configurable": {"thread_id": "session-xxx"}}
)
# → MemorySaver 保存状态到内存: memory["session-xxx"] = state

# 第二次对话（批准后继续）
await graph.astream(
    None,  # 🔥 传入 None 表示从 checkpointer 恢复
    config={"configurable": {"thread_id": "session-xxx"}}
)
# → MemorySaver 恢复状态: state = memory["session-xxx"]
```

### 2.3 MemorySaver 的数据结构

```python
class MemorySaver:
    def __init__(self):
        self.storage: Dict[str, Any] = {}  # 内存存储
    
    async def aget(self, thread_id: str) -> Optional[StateSnapshot]:
        """获取状态快照"""
        return self.storage.get(thread_id)
    
    async def aput(self, thread_id: str, state: Any):
        """保存状态快照"""
        self.storage[thread_id] = {
            "values": state,  # 完整的 AgentState
            "next": [],       # 下一个要执行的节点
            "config": {},
            "metadata": {},
            "created_at": datetime.now(),
            "parent_config": None
        }
    
    async def alist(self, config: Dict) -> List[StateSnapshot]:
        """列出所有快照"""
        return list(self.storage.values())
```

### 2.4 状态快照示例

```json
{
  "thread_id": "session-1769324023378",
  "checkpoint": {
    "values": {
      "core": {
        "user_id": "32d5ce",
        "session_id": "session-1769324023378",
        "work_id": "",
        "user_input": "重写201章",
        "high_level_plan": [
          {
            "step_id": "1",
            "description": "查询第200章内容",
            "type": "query",
            "objective": "获取前文衔接"
          },
          {
            "step_id": "2",
            "description": "查询主要角色状态",
            "type": "query",
            "objective": "确保角色一致性"
          },
          {
            "step_id": "3",
            "description": "生成第201章内容",
            "type": "generation",
            "objective": "创作2000字章节"
          },
          {
            "step_id": "4",
            "description": "检查剧情连贯性",
            "type": "consistency",
            "objective": "验证前后文一致"
          }
        ],
        "current_step_index": 0,
        "subagent_results": [],
        "mode": "awaiting_approval",
        "plan_approved": False,
        "review_status": "pending"
      },
      "runtime": {
        "intent": "creation",
        "should_continue": True
      },
      "metrics": {
        "llm_call_count": 1
      }
    },
    "next": ["human_review_plan"],  # 下一个要执行的节点
    "config": {
      "configurable": {
        "thread_id": "session-1769324023378"
      }
    },
    "metadata": {
      "source": "update",
      "step": 3,
      "writes": {
        "planner": {
          "core": {
            "high_level_plan": [...]
          }
        }
      }
    },
    "created_at": "2026-01-25T15:25:32.123456",
    "parent_config": null
  }
}
```

## 三、当前状态管理的关键API

### 3.1 graph.aget_state()

```python
# ws_agent.py
state = await graph.aget_state(config)

# 返回 StateSnapshot
{
    "values": AgentState,  # 完整的状态
    "next": List[str],     # 下一个要执行的节点
    "config": Dict,
    "metadata": Dict,
    "created_at": datetime,
    "parent_config": Optional[Dict]
}

# 使用示例
if state and state.values.get("core", {}).get("mode") == "awaiting_approval":
    existing_plan = state.values.get("core", {}).get("high_level_plan", [])
    # 处理批准逻辑...
```

### 3.2 graph.aupdate_state()

```python
# plan_approval_handler.py
async def update_state_approved(session_id: str):
    """更新Graph状态为已批准"""
    graph = get_agent_graph()
    config = {"configurable": {"thread_id": session_id}}
    
    state = await graph.aget_state(config)
    if not state:
        logger.error(f"Session not found: {session_id}")
        return
    
    # 更新状态
    new_core = {
        **state.values["core"],
        "plan_approved": True,
        "mode": "execution"
    }
    
    new_state = {
        **state.values,
        "core": new_core
    }
    
    # 🔥 更新到 checkpointer
    await graph.aupdate_state(config, new_state)
    logger.info(f"✅ 状态已更新，plan_approved=True, mode=execution")
```

### 3.3 graph.astream()

```python
# 两种使用方式

# 方式1：传入新状态（第一次对话）
async for event in graph.astream(
    initial_state,  # 新创建的状态
    config={"configurable": {"thread_id": session_id}},
    context=AgentContext(...)
):
    # 处理事件...

# 方式2：从 checkpointer 恢复（批准后继续）
async for event in graph.astream(
    None,  # 🔥 传入 None 表示恢复
    config={"configurable": {"thread_id": session_id}},
    context=AgentContext(...)
):
    # 处理事件...
```

## 四、文件持久化机制

### 4.1 存储位置

```
项目根目录/
└── .novelai/
    └── agent/
        └── sessions/
            ├── session-1769324023378.json
            ├── session-1769325123456.json
            └── ...
```

### 4.2 文件格式

```json
{
  "session_id": "session-1769324023378",
  "created_at": "2026-01-25T14:53:47.123456",
  "updated_at": "2026-01-25T15:26:04.123456",
  "title": "重写201章",
  "messages": [
    {
      "role": "user",
      "content": "重写201章\n",
      "timestamp": "2026-01-25T14:53:47.538812"
    },
    {
      "role": "assistant",
      "content": "好的，我来为您制定重写计划...",
      "timestamp": "2026-01-25T14:53:50.123456",
      "plan": [
        {
          "step_id": "1",
          "description": "查询第200章内容",
          "type": "query",
          "objective": "获取前文衔接"
        }
      ],
      "tokens_used": 150,
      "prompt_tokens": 80,
      "completion_tokens": 70
    },
    {
      "role": "user",
      "content": "同意",
      "timestamp": "2026-01-25T15:26:01.131144"
    },
    {
      "role": "assistant",
      "content": "好的，收到您的确认！...",
      "timestamp": "2026-01-25T15:26:04.123456",
      "plan": [
        {
          "step_id": "1",
          "description": "查询第200章内容",
          "type": "query",
          "objective": "获取前文衔接"
        }
      ],
      "subagent_logs": [
        {
          "type": "start",
          "subagent_type": "lore_keeper",
          "objective": "获取前文衔接",
          "timestamp": "2026-01-25T15:26:02.123456"
        },
        {
          "type": "end",
          "subagent_type": "lore_keeper",
          "success": true,
          "summary": "已获取第200章内容",
          "timestamp": "2026-01-25T15:26:03.123456"
        }
      ],
      "tokens_used": 241,
      "prompt_tokens": 176,
      "completion_tokens": 65
    }
  ]
}
```

### 4.3 保存时机

```python
# ws_agent.py

# 1. 保存用户消息
project_context.save_chat_message(
    session_id=session_id,
    message={
        "role": "user",
        "content": user_input
    }
)

# 2. 保存AI回复（包含结构化数据）
message_data = {
    "role": "assistant",
    "content": final_output,
    "tokens_used": token_stats.total_tokens,
    "plan": structured_data["plan"],  # 🔥 计划数据
    "subagent_logs": structured_data["subagent_logs"],
    "tool_calls": structured_data["tool_calls"],
    "internal_thoughts": structured_data["internal_thoughts"]
}

project_context.save_chat_message(
    session_id=session_id,
    message=message_data
)
```

## 五、双重持久化机制

### 5.1 两种存储对比

| 特性 | MemorySaver (内存) | 文件存储 (磁盘) |
|------|-------------------|----------------|
| **存储位置** | 进程内存 | 项目本地文件 |
| **生命周期** | 进程重启后丢失 | 永久保存 |
| **访问速度** | 极快 | 较慢 |
| **存储内容** | 完整的 AgentState | 用户可见的消息 |
| **用途** | 断点续传、状态恢复 | 历史记录、前端展示 |
| **管理者** | LangGraph | project_context |

### 5.2 数据流向

```
用户输入
    ↓
┌─────────────────────────────────────┐
│  1. 创建/恢复 AgentState             │
│     (MemorySaver)                   │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  2. 执行图节点                       │
│     - planner 生成计划               │
│     - executor 执行步骤              │
│     - output 生成输出                │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  3. 保存状态快照                     │
│     (MemorySaver)                   │
│     - 在中断点前保存                 │
│     - 执行完成后保存                 │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  4. 提取结构化数据                   │
│     (ws_agent.py)                   │
│     - plan                          │
│     - subagent_logs                 │
│     - tool_calls                    │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  5. 保存到文件                       │
│     (project_context)               │
│     - .novelai/agent/sessions/      │
└─────────────────────────────────────┘
    ↓
前端展示
```

## 六、当前架构的优势

### 6.1 设计优势

1. **状态分层清晰**：
   - `core`：核心业务状态（持久化）
   - `runtime`：运行时状态（不持久化）
   - `metrics`：性能指标（可选持久化）

2. **断点续传支持**：
   - 通过 `interrupt_before` 设置中断点
   - MemorySaver 自动保存和恢复状态
   - 支持人工审核流程

3. **双重持久化**：
   - 内存：快速访问，支持断点续传
   - 文件：永久保存，支持历史查询

4. **结构化数据**：
   - 不仅保存文本内容
   - 还保存计划、执行日志、工具调用等
   - 前端可以展示丰富的交互信息

### 6.2 实现优势

1. **全局状态图**：
   ```python
   _agent_graph = None  # 全局单例
   
   def get_agent_graph():
       global _agent_graph
       if _agent_graph is None:
           _agent_graph = create_agent_graph()
       return _agent_graph
   ```
   - 避免重复创建图
   - 共享 MemorySaver 实例
   - 所有会话共享同一个图

2. **会话隔离**：
   ```python
   config = {"configurable": {"thread_id": session_id}}
   ```
   - 通过 `thread_id` 区分不同会话
   - 每个会话有独立的状态快照
   - 互不干扰

3. **异步流式执行**：
   ```python
   async for event in graph.astream(...):
       # 实时推送事件
   ```
   - 支持 SSE 实时推送
   - 用户体验流畅

