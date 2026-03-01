"""
SSE 模块 - 统一的 Server-Sent Events 推送系统（2026 最佳实践）

基于 LangGraph 的 astream_events API，实现分层可观测性。

核心原则：
1. 统一通信协议：所有事件遵循 SSEEvent schema
2. 分层信息披露：L0 核心内容 / L1 元数据 / L2 日志 / L3 调试
3. Show, Don't Tell：展示结果，不描述过程
4. 异步处理：基于 asyncio.Queue 的并发架构

使用示例：

```python
from app.langgraph_agent.sse import (
    create_sse_stream,
    push_content,
    push_metadata,
    push_log
)

# FastAPI 路由中使用
@app.get("/stream")
async def stream_endpoint():
    return StreamingResponse(
        create_sse_stream(graph, initial_state, context, config),
        media_type="text/event-stream"
    )

# 节点内部手动推送
async def my_node(state):
    # L0: 核心内容（默认展示）
    await push_content("章节内容...")
    
    # L1: 元数据（底部折叠）
    await push_metadata(tokens=2847, duration=12.3)
    
    # L2: 执行日志（可选展开）
    await push_log("调度 Ghostwriter", log_type="dispatch")
    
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
    # 新版 API（2026 最佳实践）
    push_content,
    push_metadata,
    push_log,
    push_debug,
    # 特殊事件
    push_interrupt,
    push_error,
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
    
    # Push Functions（2026 最佳实践）
    "push_sse_event",
    "push_content",      # L0: 核心内容
    "push_metadata",     # L1: 元数据
    "push_log",          # L2: 执行日志
    "push_debug",        # L3: 调试信息
    "push_interrupt",    # 特殊事件
    "push_error",        # 特殊事件
]
