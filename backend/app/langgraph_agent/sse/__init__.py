"""
SSE 模块 — 精简推送系统

设计哲学：说话人分车道。content 是模型在回答，thought 是模型在想，
notice 是系统在说话，done 是收尾标记。四者各走各的通道，
前端按类型渲染，不做文本反解。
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
    push_notice,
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
    "push_notice",
    "push_thought",
    "push_done",
    "push_error",
]
