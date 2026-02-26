"""
SSE 模块 - 统一的 Server-Sent Events 推送系统

基于 LangGraph 的 astream_events API，实现分层可观测性。

核心原则：
1. 统一通信协议：所有事件遵循 SSEEvent schema
2. 事件映射规则：智能过滤和转换底层事件
3. 噪声过滤：只推送用户可理解的业务事件
4. 异步处理：基于 asyncio.Queue 的并发架构

使用示例：

```python
from app.langgraph_agent.sse import create_sse_stream, push_status, push_thought

# FastAPI 路由中使用
@app.get("/stream")
async def stream_endpoint():
    return StreamingResponse(
        create_sse_stream(graph, initial_state, context, config),
        media_type="text/event-stream"
    )

# 节点内部手动推送
async def my_node(state):
    await push_status("Ghostwriter", "开始创作...", progress=50)
    await push_thought("Ghostwriter", "正在构思情节...")
    return state
```
"""

from app.langgraph_agent.sse.schema import (
    SSEEvent,
    SSEEventBuilder,
    AgentType,
    EventType,
    format_sse_message,
)

from app.langgraph_agent.sse.event_mapper import (
    SSEEventMapper,
    stream_sse_events,
)

from app.langgraph_agent.sse.service import (
    SSEStreamService,
    create_sse_stream,
    initialize_sse_queue,
    get_sse_queue,
    reset_sse_queue,
    push_sse_event,
    push_status,
    push_status_json,
    push_thought,
    push_stream,
    push_artifact,
    push_interrupt,
    push_error,
    push_complete,
)

__all__ = [
    # Schema
    "SSEEvent",
    "SSEEventBuilder",
    "AgentType",
    "EventType",
    "format_sse_message",
    
    # Event Mapper
    "SSEEventMapper",
    "stream_sse_events",
    
    # Service
    "SSEStreamService",
    "create_sse_stream",
    "initialize_sse_queue",
    "get_sse_queue",
    "reset_sse_queue",
    
    # Push Functions
    "push_sse_event",
    "push_status",
    "push_status_json",
    "push_thought",
    "push_stream",
    "push_artifact",
    "push_interrupt",
    "push_error",
    "push_complete",
]

