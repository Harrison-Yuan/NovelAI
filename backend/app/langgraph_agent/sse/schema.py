"""
SSE 事件统一协议定义 — 精简版

设计哲学：工具调用退化为底层数据事件，用户和模型始终处于单线程流畅对话中。
只保留 content / done / error 三种事件类型，所有工具调用、元数据作为 content 事件的内嵌字段。
"""

from typing import Dict, Any, List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== 事件类型定义 ====================

EventType = Literal[
    "content",         # 统一内容流（含工具调用信息、元数据等内嵌字段）
    "done",            # ✅ 会话结束标记
]


# ==================== SSE 事件基础模型 ====================

class SSEEvent(BaseModel):
    type: EventType
    content: str = Field(..., description="用户看到的文本内容（流式追加）")
    is_streaming: bool = Field(True, description="是否正在流式推送")
    is_final: bool = Field(False, description="是否为最后一块")

    # 🔽 内嵌的底层操作信息（前端不主动展示，仅用于触发副作用）
    called_tools: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="本轮执行的工具列表（内嵌，不展示）"
    )
    actions: Optional[List[Dict[str, str]]] = Field(
        default=None, description="需要触发的副作用（如刷新章节列表），action.type ∈ [chapter_saved, ...]"
    )

    # 🔽 会话级 Token 统计（流结束时推送，前端用于展示消耗）
    stats: Optional[Dict[str, Any]] = Field(
        default=None, description="会话级 token 统计：{tokens, prompt_tokens, completion_tokens, cache_hit_rate, tokens_saved}"
    )

    # 会话元数据
    session_id: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())

    class Config:
        json_schema_extra = {
            "example": {
                "type": "content",
                "content": "好的，我已经完成了第五章的修改...",
                "is_streaming": True,
                "is_final": False,
                "called_tools": [
                    {"tool": "read_file", "target": "chapters/chapter_005.md"},
                    {"tool": "write_file", "target": "chapters/chapter_005.md", "word_count": 1234}
                ],
                "actions": [{"type": "chapter_saved", "chapter_id": "chapter_005"}],
                "session_id": "session_123",
                "timestamp": "2024-01-20T10:30:00"
            }
        }


# ==================== 事件构建器 ====================

class SSEEventBuilder:
    """SSE 事件构建器"""

    @staticmethod
    def content(
        content: str,
        is_streaming: bool = True,
        is_final: bool = False,
        called_tools: Optional[List[Dict[str, Any]]] = None,
        actions: Optional[List[Dict[str, str]]] = None,
        stats: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """构建统一内容事件"""
        return SSEEvent(
            type="content",
            content=content,
            is_streaming=is_streaming,
            is_final=is_final,
            called_tools=called_tools or None,
            actions=actions or None,
            stats=stats or None,
            session_id=session_id,
        )

    @staticmethod
    def done(
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """构建会话结束事件"""
        return SSEEvent(
            type="done",
            content="",
            is_streaming=False,
            is_final=True,
            session_id=session_id,
        )

    @staticmethod
    def error(
        content: str,
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """构建错误事件（仍用 content 类型，但标记为 final）"""
        return SSEEvent(
            type="content",
            content=f"\n\n❌ {content}\n\n",
            is_streaming=False,
            is_final=True,
            session_id=session_id,
        )


# ==================== 辅助函数 ====================

def format_sse_message(event: SSEEvent) -> str:
    """将 SSEEvent 格式化为 SSE 协议字符串"""
    import json
    json_str = event.model_dump_json(exclude_none=True)
    return f"event: {event.type}\ndata: {json_str}\n\n"
