"""
SSE 事件统一协议定义

遵循 "统一通信协议" 原则，所有 SSE 消息必须符合此 Schema。
"""

from typing import Literal, Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== Agent 类型定义 ====================

AgentType = Literal[
    "Assistant",       # 🔥 统一身份：AI 助手（对用户）
    "Supervisor",      # 调度层（内部）
    "Ghostwriter",     # 内容创作（内部）
    "LoreKeeper",      # 知识查询（内部）
    "Architect",       # 结构设计（内部）
    "Polisher"         # 风格润色（内部）
]


# ==================== 事件类型定义（2026 最佳实践）====================

EventType = Literal[
    # 🔥 L0: 核心内容（默认展示）
    "content",         # 核心内容：章节、代码、回答（流式推送）

    # 🔥 L1: 元数据（底部折叠）
    "metadata",        # 元数据：Token 统计、耗时、文件保存等

    # 🔥 L2: 执行日志（可选展开）
    "log",             # 执行日志：调度决策、工具调用、思考过程

    # 🔥 L3: 调试信息（开发者模式）
    "debug",           # 调试信息：完整事件流、状态快照

    # 特殊事件
    "interrupt",       # ⏸️ 中断等待（需要用户输入）
    "error",           # ❌ 错误事件
    "done",            # ✅ 会话结束标记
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


# ==================== 元数据类型定义（2026 最佳实践）====================

class ContentMetadata(BaseModel):
    """核心内容元数据"""
    word_count: Optional[int] = Field(None, description="字数")
    is_streaming: bool = Field(True, description="是否流式推送")
    is_final: bool = Field(False, description="是否为最后一块")
    content_type: str = Field("text", description="内容类型：text | markdown | code")


class MetadataInfo(BaseModel):
    """元数据信息（底部显示）"""
    tokens: Optional[int] = Field(None, description="总 Token 数")
    prompt_tokens: Optional[int] = Field(None, description="输入 Token 数")
    completion_tokens: Optional[int] = Field(None, description="输出 Token 数")
    cache_hit_rate: Optional[float] = Field(None, description="缓存命中率")
    duration: Optional[float] = Field(None, description="耗时（秒）")
    file_written: Optional[str] = Field(None, description="写入的文件路径")
    chapter_id: Optional[str] = Field(None, description="章节 ID")


class LogMetadata(BaseModel):
    """执行日志元数据"""
    log_type: Literal["dispatch", "tool_call", "thought", "phase_change", "answer"] = Field(..., description="日志类型")
    internal_agent: Optional[str] = Field(None, description="内部 Agent 名称")
    tool_name: Optional[str] = Field(None, description="工具名称")
    phase: Optional[str] = Field(None, description="阶段")


class DebugMetadata(BaseModel):
    """调试信息元数据"""
    event_type: Optional[str] = Field(None, description="原始事件类型")
    node_id: Optional[str] = Field(None, description="节点 ID")
    state_snapshot: Optional[Dict[str, Any]] = Field(None, description="状态快照")


# ==================== 元数据类型定义（2026 最佳实践）====================

class ContentMetadata(BaseModel):
    """核心内容元数据"""
    word_count: Optional[int] = Field(None, description="字数")
    is_streaming: bool = Field(True, description="是否流式推送")
    is_final: bool = Field(False, description="是否为最后一块")
    content_type: str = Field("text", description="内容类型：text | markdown | code")


class MetadataInfo(BaseModel):
    """元数据信息（底部显示）"""
    tokens: Optional[int] = Field(None, description="总 Token 数")
    prompt_tokens: Optional[int] = Field(None, description="输入 Token 数")
    completion_tokens: Optional[int] = Field(None, description="输出 Token 数")
    cache_hit_rate: Optional[float] = Field(None, description="缓存命中率")
    duration: Optional[float] = Field(None, description="耗时（秒）")
    file_written: Optional[str] = Field(None, description="写入的文件路径")
    chapter_id: Optional[str] = Field(None, description="章节 ID")


class LogMetadata(BaseModel):
    """执行日志元数据"""
    log_type: Literal["dispatch", "tool_call", "thought", "phase_change", "answer"] = Field(..., description="日志类型")
    internal_agent: Optional[str] = Field(None, description="内部 Agent 名称")
    tool_name: Optional[str] = Field(None, description="工具名称")
    phase: Optional[str] = Field(None, description="阶段")


class DebugMetadata(BaseModel):
    """调试信息元数据"""
    event_type: Optional[str] = Field(None, description="原始事件类型")
    node_id: Optional[str] = Field(None, description="节点 ID")
    state_snapshot: Optional[Dict[str, Any]] = Field(None, description="状态快照")


class InterruptMetadata(BaseModel):
    """中断元数据"""
    reason: str = Field(..., description="中断原因")
    requires_input: bool = Field(True, description="是否需要用户输入")
    options: Optional[List[Dict[str, str]]] = Field(None, description="可选操作")
    """中断元数据"""
    reason: str = Field(..., description="中断原因")
    requires_input: bool = Field(True, description="是否需要用户输入")
    options: Optional[List[Dict[str, str]]] = Field(None, description="可选操作")


# ==================== 事件构建器（2026 最佳实践）====================

class SSEEventBuilder:
    """SSE 事件构建器 - 提供类型安全的事件创建方法"""
    
    @staticmethod
    def content(
        content: str,
        agent: AgentType = "Assistant",
        word_count: Optional[int] = None,
        is_streaming: bool = True,
        is_final: bool = False,
        content_type: str = "text"
    ) -> SSEEvent:
        """
        构建核心内容事件（L0：默认展示）
        
        用于推送章节、代码、回答等核心内容
        """
        metadata = ContentMetadata(
            word_count=word_count,
            is_streaming=is_streaming,
            is_final=is_final,
            content_type=content_type
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="content",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def metadata_info(
        agent: AgentType = "Assistant",
        tokens: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        cache_hit_rate: Optional[float] = None,
        duration: Optional[float] = None,
        file_written: Optional[str] = None,
        chapter_id: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None
    ) -> SSEEvent:
        """
        构建元数据事件（L1：底部折叠）
        
        用于推送 Token 统计、耗时、文件保存等信息
        """
        metadata = MetadataInfo(
            tokens=tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_rate=cache_hit_rate,
            duration=duration,
            file_written=file_written,
            chapter_id=chapter_id
        ).model_dump(exclude_none=True)
        
        # 合并额外元数据
        if extra:
            metadata.update(extra)
        
        # content 为空字符串（前端不显示）
        return SSEEvent(
            type="metadata",
            agent=agent,
            content="",
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def log(
        content: str,
        log_type: Literal["dispatch", "tool_call", "thought", "phase_change", "answer"],
        agent: AgentType = "Assistant",
        internal_agent: Optional[str] = None,
        tool_name: Optional[str] = None,
        phase: Optional[str] = None
    ) -> SSEEvent:
        """
        构建执行日志事件（L2：可选展开）
        
        用于记录调度决策、工具调用、思考过程等
        """
        metadata = LogMetadata(
            log_type=log_type,
            internal_agent=internal_agent,
            tool_name=tool_name,
            phase=phase
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="log",
            agent=agent,
            content=content,
            metadata=metadata if metadata else None
        )
    
    @staticmethod
    def debug_info(
        content: str,
        agent: AgentType = "Assistant",
        event_type: Optional[str] = None,
        node_id: Optional[str] = None,
        state_snapshot: Optional[Dict[str, Any]] = None
    ) -> SSEEvent:
        """
        构建调试信息事件（L3：开发者模式）
        
        用于记录完整事件流、状态快照等调试信息
        """
        metadata = DebugMetadata(
            event_type=event_type,
            node_id=node_id,
            state_snapshot=state_snapshot
        ).model_dump(exclude_none=True)
        
        return SSEEvent(
            type="debug",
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
    def done(
        success: bool = True,
        summary: str = "",
        agent: AgentType = "Assistant",
    ) -> SSEEvent:
        """构建会话结束事件（done）

        Args:
            success: 是否成功
            summary: 执行摘要
            agent: Agent 名称

        Returns:
            SSEEvent(type="done")
        """
        return SSEEvent(
            type="done",
            agent=agent,
            content=summary,
            metadata={"success": success, "summary": summary},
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

