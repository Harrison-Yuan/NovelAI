"""
SSE 模块 — 纯手动推送系统

所有事件通过 agent_node 手动推送 + AgentRuntime 透传 SSE 队列。
无 LangGraph / astream_events 依赖。
"""

from app.langgraph_agent.sse.schema import (
    SSEEvent,
    SSEEventBuilder,
    AgentType,
    EventType,
    format_sse_message,
)

from app.langgraph_agent.sse.service import (
    initialize_sse_queue,
    get_sse_queue,
    reset_sse_queue,
    push_sse_event,
    push_content,
    push_metadata,
    push_log,
    push_debug,
    push_interrupt,
    push_error,
)

__all__ = [
    "SSEEvent",
    "SSEEventBuilder",
    "AgentType",
    "EventType",
    "format_sse_message",
    "initialize_sse_queue",
    "get_sse_queue",
    "reset_sse_queue",
    "push_sse_event",
    "push_content",
    "push_metadata",
    "push_log",
    "push_debug",
    "push_interrupt",
    "push_error",
]
