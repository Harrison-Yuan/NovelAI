"""
SSE 模块 —— UI 是事件流的可重放投影

车道：`process` 推投影节点（干了什么/正在干什么/接下来干什么），
`content` / `thought` 推逐字预览（落地后被同一个 node 覆盖），`done` 收尾。
前端只做"按 node_id 合并 + 渲染"，不折第二份过程。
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
    install_projection_sink,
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
    "install_projection_sink",
    "push_content",
    "push_notice",
    "push_thought",
    "push_done",
    "push_error",
]
