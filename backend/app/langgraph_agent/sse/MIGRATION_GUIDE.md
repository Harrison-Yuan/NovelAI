"""
SSE 重构迁移指南

本文档说明如何从旧的 SSE 系统迁移到新的统一架构。

## 🎯 重构目标

1. **统一协议**：所有事件遵循 SSEEvent schema
2. **自动映射**：基于 astream_events 自动推送事件
3. **智能过滤**：只推送用户可理解的业务事件
4. **类型安全**：使用 Pydantic 模型确保类型正确

## 📋 迁移步骤

### 1. 更新 FastAPI 路由

**旧代码** (backend/app/api/endpoints/ws_agent.py):
```python
from app.langgraph_agent.sse_stream import SSEStreamManager
from app.langgraph_agent.sse_helper import set_sse_queue

@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    sse_queue = asyncio.Queue()
    content_queue = asyncio.Queue()
    set_sse_queue(sse_queue)
    
    manager = SSEStreamManager()
    await manager.start(graph, initial_state, context, config, sse_queue, content_queue)
    
    return StreamingResponse(
        manager.stream(),
        media_type="text/event-stream"
    )
```

**新代码**:
```python
from app.langgraph_agent.sse import create_sse_stream

@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    # 🔥 一行代码搞定！
    return StreamingResponse(
        create_sse_stream(graph, initial_state, context, config),
        media_type="text/event-stream"
    )
```

### 2. 更新节点内部推送

**旧代码** (backend/app/langgraph_agent/nodes/supervisor_node.py):
```python
from app.langgraph_agent.sse_helper import push_status, push_content

async def supervisor_node(state):
    await push_status("analyzing", "正在分析任务...")
    await push_content("开始执行...")
    return state
```

**新代码**:
```python
from app.langgraph_agent.sse import push_status, push_thought

async def supervisor_node(state):
    # 🔥 使用统一的 API，指定 agent 类型
    await push_status("Supervisor", "正在分析任务...", phase="analyzing")
    await push_thought("Supervisor", "开始执行...")
    return state
```

### 3. 更新 Sub-agent 推送

**旧代码** (backend/app/langgraph_agent/subagents/ghostwriter/nodes.py):
```python
from app.langgraph_agent.sse_helper import push_internal_thought

async def draft_node(state):
    await push_internal_thought("ghostwriter", "drafting", "正在创作初稿...")
    # ... 生成内容
    return {"draft": draft}
```

**新代码**:
```python
from app.langgraph_agent.sse import push_thought, push_stream

async def draft_node(state):
    # 🔥 思考过程
    await push_thought("Ghostwriter", "正在创作初稿...", step_name="Draft")
    
    # 🔥 流式内容（如果需要）
    for chunk in generate_content_stream():
        await push_stream("Ghostwriter", chunk)
    
    return {"draft": draft}
```

### 4. 更新产物推送

**旧代码**:
```python
# 没有统一的产物推送机制
```

**新代码**:
```python
from app.langgraph_agent.sse import push_artifact

async def architect_node(state):
    # ... 生成大纲
    
    # 🔥 推送大纲产物
    await push_artifact(
        agent="Architect",
        content=outline_markdown,
        artifact_type="outline",
        artifact_id="chapter_001_outline",
        format="markdown"
    )
    
    return {"outline": outline_markdown}
```

### 5. 更新中断处理

**旧代码**:
```python
from app.langgraph_agent.sse_helper import push_result_review_request

async def human_review_node(state):
    await push_result_review_request(
        total_steps=5,
        success_count=4,
        subagent_results=results,
        preview=preview_text
    )
    return state
```

**新代码**:
```python
from app.langgraph_agent.sse import push_interrupt

async def human_review_node(state):
    # 🔥 统一的中断事件
    await push_interrupt(
        agent="Supervisor",
        content="请审核执行结果",
        reason="需要用户确认",
        requires_input=True,
        options=[
            {"id": "approve", "label": "批准"},
            {"id": "reject", "label": "拒绝"}
        ]
    )
    return state
```

## 🔄 API 对照表

| 旧 API | 新 API | 说明 |
|--------|--------|------|
| `push_status(phase, message)` | `push_status(agent, content, phase=phase)` | 需要指定 agent |
| `push_content(delta)` | `push_stream(agent, content)` | 改名为 stream |
| `push_internal_thought(subagent, type, content)` | `push_thought(agent, content, step_name=type)` | 统一为 thought |
| `push_subagent_start(type, objective, step_id)` | 自动推送（基于 astream_events） | 不需要手动调用 |
| `push_subagent_end(type, success, summary)` | 自动推送（基于 astream_events） | 不需要手动调用 |
| `push_result_review_request(...)` | `push_interrupt(agent, content, reason, options)` | 统一为 interrupt |
| `push_task_complete(success, summary)` | `push_complete(agent, content, success, summary)` | 统一为 complete |

## 🗑️ 废弃的 API

以下 API 已废弃，不再需要手动调用（由 astream_events 自动处理）：

- `push_subagent_start()` - 自动检测节点启动
- `push_subagent_end()` - 自动检测节点完成
- `push_tool_start()` - 自动检测工具调用
- `push_tool_result()` - 自动检测工具结果
- `push_planning()` - 改用 push_thought
- `push_progress()` - 改用 push_status(progress=xx)

## 📦 需要删除的文件

迁移完成后，可以删除以下旧文件：

- `backend/app/langgraph_agent/sse_helper.py` - 旧的推送函数
- `backend/app/langgraph_agent/sse_stream.py` - 旧的流管理器

## ✅ 迁移检查清单

- [ ] 更新所有 FastAPI 路由，使用 `create_sse_stream()`
- [ ] 更新 Supervisor 节点，使用新的 `push_status()` 和 `push_thought()`
- [ ] 更新所有 Sub-agent 节点，指定正确的 agent 类型
- [ ] 更新产物推送，使用 `push_artifact()`
- [ ] 更新中断处理，使用 `push_interrupt()`
- [ ] 删除旧的 SSE 文件
- [ ] 测试所有事件类型是否正常推送
- [ ] 验证前端能正确解析新的事件格式

## 🎨 前端适配

前端需要更新事件监听逻辑：

**旧代码**:
```typescript
eventSource.addEventListener('status', (e) => {
  const data = JSON.parse(e.data);
  // data.phase, data.message
});

eventSource.addEventListener('content', (e) => {
  const data = JSON.parse(e.data);
  // data.delta
});
```

**新代码**:
```typescript
// 🔥 统一的事件格式
interface SSEEvent {
  type: "status" | "thought" | "stream" | "artifact" | "interrupt" | "error" | "complete";
  agent: "Supervisor" | "Ghostwriter" | "LoreKeeper" | "Architect" | "Polisher";
  content: string;
  metadata?: {
    progress?: number;
    phase?: string;
    chunk_id?: string;
    artifact_type?: string;
    // ...
  };
  timestamp: string;
}

// 监听所有事件类型
['status', 'thought', 'stream', 'artifact', 'interrupt', 'error', 'complete'].forEach(type => {
  eventSource.addEventListener(type, (e) => {
    const event: SSEEvent = JSON.parse(e.data);
    
    switch (event.type) {
      case 'status':
        updateProgressBar(event.metadata?.progress);
        updatePhase(event.content);
        break;
      
      case 'thought':
        addThinkingStep(event.agent, event.content);
        break;
      
      case 'stream':
        appendContent(event.content);
        break;
      
      case 'artifact':
        renderArtifact(event.metadata?.artifact_type, event.content);
        break;
      
      case 'interrupt':
        showReviewDialog(event.content, event.metadata?.options);
        break;
      
      case 'complete':
        showCompletionMessage(event.content);
        break;
    }
  });
});
```

## 🚀 优势总结

新架构的优势：

1. **自动化**：大部分事件由 astream_events 自动推送，减少手动代码
2. **类型安全**：使用 Pydantic 模型，编译时检查类型错误
3. **统一协议**：前后端使用相同的事件格式，易于维护
4. **智能过滤**：自动过滤 Supervisor 的 JSON 路由决策
5. **可扩展**：易于添加新的事件类型和 agent

## 📞 问题反馈

如有迁移问题，请联系开发团队。
"""

