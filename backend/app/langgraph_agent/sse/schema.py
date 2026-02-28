"""
SSE 事件统一协议定义

遵循 "统一通信协议" 原则，所有 SSE 消息必须符合此 Schema。
"""

from typing import Literal, Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== Agent 类型定义 ====================

AgentType = Literal[
    "Supervisor",      # 调度层
    "Ghostwriter",     # 内容创作
    "LoreKeeper",      # 知识查询
    "Architect",       # 结构设计
    "Polisher"         # 风格润色
]


# ==================== 事件类型定义 ====================

EventType = Literal[
    "status",          # 🚦 状态切换（顶部进度条）
    "thought",         # 🧠 思考日志（折叠的思考过程）
    "stream",          # 🌊 正文流（小说内容）
    "artifact",        # 📄 产物交付（大纲、人设卡等）
    "interrupt",       # ⏸️ 中断等待（需要用户输入）
    "error",           # ❌ 错误事件
    "complete"         # ✅ 任务完成
]


# ==================== SSE 事件基础模型 ====================

class SSEEvent(BaseModel):
    """
    SSE 事件统一格式
    
    所有推送到前端的事件必须符合此格式。
    """
    type: EventType = Field(..., description="事件类型")
    agent: AgentType = Field(..., description="触发事件的 Agent")
    content: str = Field(..., description="用户可读的文本内容")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="附加元数据")
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    
    class Config:
        json_schema_extra = {
            "example": {
                "type": "status",
                "agent": "Supervisor",
                "content": "正在调度任务...",
                "metadata": {
                    "progress": 25,
                    "node_id": "supervisor_node"
                },
                "timestamp": "2024-01-20T10:30:00"
            }
        }


# ==================== 元数据类型定义 ====================

class StatusMetadata(BaseModel):
    """状态事件元数据"""
    progress: Optional[int] = Field(None, ge=0, le=100, description="进度百分比")
    node_id: Optional[str] = Field(None, description="LangGraph 节点名")
    phase: Optional[str] = Field(None, description="当前阶段")
    content_type: str = Field("text", description="内容类型：text | json")


class ThoughtMetadata(BaseModel):
    """思考事件元数据"""
    node_id: Optional[str] = Field(None, description="节点名")
    step_name: Optional[str] = Field(None, description="步骤名称")
    is_streaming: bool = Field(False, description="是否为流式输出")
    tool_name: Optional[str] = Field(None, description="工具名称（如果是工具调用）")


class StreamMetadata(BaseModel):
    """流式内容元数据"""
    chunk_id: Optional[str] = Field(None, description="流式块ID")
    is_final: bool = Field(False, description="是否为最后一块")
    word_count: Optional[int] = Field(None, description="当前字数")


class ArtifactMetadata(BaseModel):
    """产物元数据"""
    artifact_type: Literal["outline", "character", "worldview", "chapter", "chapter_written", "result_ref"] = Field(..., description="产物类型")
    artifact_id: Optional[str] = Field(None, description="产物ID")
    format: Literal["json", "markdown", "text"] = Field("markdown", description="格式")


class InterruptMetadata(BaseModel):
    """中断元数据"""
    reason: str = Field(..., description="中断原因")
    requires_input: bool = Field(True, description="是否需要用户输入")
    options: Optional[List[Dict[str, str]]] = Field(None, description="可选操作")


# ==================== 事件构建器 ====================

class SSEEventBuilder:
    """SSE 事件构建器 - 提供类型安全的事件创建方法"""
    
    @staticmethod
    def status(
        agent: AgentType,
        content: str,
        progress: Optional[int] = None,
        node_id: Optional[str] = None,
        phase: Optional[str] = None,
        content_type: str = "text"
    ) -> SSEEvent:
        """构建状态事件"""
        metadata = StatusMetadata(
            progress=progress,
            node_id=node_id,
            phase=phase,
            content_type=content_type
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="status",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def thought(
        agent: AgentType,
        content: str,
        node_id: Optional[str] = None,
        step_name: Optional[str] = None,
        is_streaming: bool = False,
        tool_name: Optional[str] = None
    ) -> SSEEvent:
        """构建思考事件"""
        metadata = ThoughtMetadata(
            node_id=node_id,
            step_name=step_name,
            is_streaming=is_streaming,
            tool_name=tool_name
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="thought",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def stream(
        agent: AgentType,
        content: str,
        chunk_id: Optional[str] = None,
        is_final: bool = False,
        word_count: Optional[int] = None
    ) -> SSEEvent:
        """构建流式内容事件"""
        metadata = StreamMetadata(
            chunk_id=chunk_id,
            is_final=is_final,
            word_count=word_count
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="stream",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def artifact(
        agent: AgentType,
        content: str,
        artifact_type: Literal["outline", "character", "worldview", "chapter", "chapter_written", "result_ref"],
        artifact_id: Optional[str] = None,
        format: Literal["json", "markdown", "text"] = "markdown",
        extra_metadata: Optional[Dict[str, Any]] = None
    ) -> SSEEvent:
        """构建产物事件"""
        metadata = ArtifactMetadata(
            artifact_type=artifact_type,
            artifact_id=artifact_id,
            format=format
        ).model_dump(exclude_none=True)
        
        # 🔥 合并额外元数据（如 result_ref）
        if extra_metadata:
            metadata.update(extra_metadata)
        
        return SSEEvent(
            type="artifact",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def interrupt(
        agent: AgentType,
        content: str,
        reason: str,
        requires_input: bool = True,
        options: Optional[List[Dict[str, str]]] = None
    ) -> SSEEvent:
        """构建中断事件"""
        metadata = InterruptMetadata(
            reason=reason,
            requires_input=requires_input,
            options=options
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="interrupt",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def error(
        agent: AgentType,
        content: str,
        error_type: Optional[str] = None,
        traceback: Optional[str] = None
    ) -> SSEEvent:
        """构建错误事件"""
        metadata = {}
        if error_type:
            metadata["error_type"] = error_type
        if traceback:
            metadata["traceback"] = traceback
        
        return SSEEvent(
            type="error",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def complete(
        agent: AgentType,
        content: str,
        success: bool = True,
        summary: Optional[str] = None,
        chapter_written: Optional[Dict[str, Any]] = None
    ) -> SSEEvent:
        """构建完成事件"""
        metadata: Dict[str, Any] = {
            "success": success
        }
        if summary:
            metadata["summary"] = summary
        if chapter_written:
            metadata["chapter_written"] = chapter_written
        
        return SSEEvent(
            type="complete",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )


# ==================== 辅助函数 ====================

def format_sse_message(event: SSEEvent) -> str:
    """
    将 SSEEvent 格式化为 SSE 协议字符串
    
    Args:
        event: SSE 事件对象
        
    Returns:
        SSE 格式字符串
    """
    import json
    
    # 序列化为 JSON
    json_str = event.model_dump_json(exclude_none=True)
    
    # 格式化为 SSE 协议
    return f"event: {event.type}\ndata: {json_str}\n\n"

