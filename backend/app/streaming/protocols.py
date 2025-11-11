"""
流式通信协议定义
"""

from typing import Any, Dict, Optional, List
from pydantic import BaseModel
from enum import Enum


class MessageType(str, Enum):
    """消息类型"""
    CHUNK = "chunk"  # 文本块
    STATUS = "status"  # 状态更新
    TOOL_CALL = "tool_call"  # 工具调用
    TOOL_RESULT = "tool_result"  # 工具结果
    EDIT = "edit"  # 编辑操作
    ERROR = "error"  # 错误
    COMPLETE = "complete"  # 完成


class StreamMessage(BaseModel):
    """流式消息基类"""
    type: MessageType
    data: Dict[str, Any] = {}
    metadata: Optional[Dict[str, Any]] = None


class ChunkMessage(StreamMessage):
    """文本块消息"""
    type: MessageType = MessageType.CHUNK
    
    @classmethod
    def create(cls, content: str, **metadata):
        return cls(
            type=MessageType.CHUNK,
            data={"content": content},
            metadata=metadata
        )


class StatusMessage(StreamMessage):
    """状态更新消息"""
    type: MessageType = MessageType.STATUS
    
    @classmethod
    def create(cls, status: str, message: str = "", **metadata):
        return cls(
            type=MessageType.STATUS,
            data={"status": status, "message": message},
            metadata=metadata
        )


class ToolCallMessage(StreamMessage):
    """工具调用消息"""
    type: MessageType = MessageType.TOOL_CALL
    
    @classmethod
    def create(cls, tool_name: str, args: Dict[str, Any], **metadata):
        return cls(
            type=MessageType.TOOL_CALL,
            data={"tool_name": tool_name, "args": args},
            metadata=metadata
        )


class ToolResultMessage(StreamMessage):
    """工具结果消息"""
    type: MessageType = MessageType.TOOL_RESULT
    
    @classmethod
    def create(cls, tool_name: str, result: Any, success: bool = True, **metadata):
        return cls(
            type=MessageType.TOOL_RESULT,
            data={
                "tool_name": tool_name,
                "result": result,
                "success": success
            },
            metadata=metadata
        )


class EditMessage(StreamMessage):
    """编辑操作消息"""
    type: MessageType = MessageType.EDIT
    
    @classmethod
    def create(cls, edit_type: str, content: str, position: Optional[Dict] = None, **metadata):
        return cls(
            type=MessageType.EDIT,
            data={
                "edit_type": edit_type,
                "content": content,
                "position": position or {}
            },
            metadata=metadata
        )


class ErrorMessage(StreamMessage):
    """错误消息"""
    type: MessageType = MessageType.ERROR
    
    @classmethod
    def create(cls, error: str, details: Optional[str] = None, **metadata):
        return cls(
            type=MessageType.ERROR,
            data={"error": error, "details": details},
            metadata=metadata
        )


class CompleteMessage(StreamMessage):
    """完成消息"""
    type: MessageType = MessageType.COMPLETE
    
    @classmethod
    def create(cls, summary: str, **metadata):
        return cls(
            type=MessageType.COMPLETE,
            data={"summary": summary},
            metadata=metadata
        )

