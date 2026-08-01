"""
SSE 模块 — 精简推送系统

设计哲学：工具调用退化为底层事件，不打断对话流。
只保留 content / done 两种事件类型。
"""
from app.langgraph_agent.sse.schema import (
    SSEEvent,
    SSEEventBuilder,
    EventType,
    format_sse_message,
)

from app.langgraph_agent.sse.service import (
    initialize_sse_queue,
    get_sse_queue,
    reset_sse_queue,
    push_content,
    push_thought,
    push_done,
    push_error,
)

__all__ = [
    "SSEEvent",
    "SSEEventBuilder",
    "EventType",
    "format_sse_message",
    "initialize_sse_queue",
    "get_sse_queue",
    "reset_sse_queue",
    "push_content",
    "push_thought",
    "push_done",
    "push_error",
]
