"""
上下文加载器 - 统一入口加载会话历史和压缩摘要

这是会话历史的**唯一入口**，所有下游节点都从 state 获取上下文。
"""

from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from datetime import datetime
from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


@dataclass
class ContextData:
    """统一的上下文数据结构"""
    # 最近的对话消息（用于意图分析和输出生成）
    recent_messages: List[Dict[str, Any]] = field(default_factory=list)
    # 早期对话的压缩摘要（如果有）
    compressed_summary: Optional[str] = None
    # 加载时间戳
    loaded_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "recent_messages": self.recent_messages,
            "compressed_summary": self.compressed_summary,
            "history_file_path": None,  # 保持兼容性
            "loaded_at": self.loaded_at
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContextData":
        """从字典创建"""
        return cls(
            recent_messages=data.get("recent_messages", []),
            compressed_summary=data.get("compressed_summary"),
            loaded_at=data.get("loaded_at", datetime.now().isoformat())
        )


async def load_session_context(session_id: str, max_messages: int = 10) -> ContextData:
    """
    统一加载会话上下文（历史消息 + 压缩摘要）
    
    Args:
        session_id: 会话ID
        max_messages: 最大消息数量（不包括摘要）
        
    Returns:
        ContextData: 统一的上下文数据
    """
    logger.info(f"📂 加载会话上下文: session_id={session_id}")
    
    try:
        # 从项目本地文件加载历史（统一格式：.novelai/agent/sessions/{session_id}.json）
        history_data = project_context.get_chat_history(session_id)
        all_messages = history_data.get("messages", [])
        
        # 分离摘要和普通消息
        summary_messages = [msg for msg in all_messages if msg.get("role") == "summary"]
        regular_messages = [msg for msg in all_messages if msg.get("role") != "summary"]
        
        # 提取压缩摘要（取最新的一个）
        compressed_summary = None
        if summary_messages:
            latest_summary = summary_messages[-1]
            compressed_summary = latest_summary.get("content", "")
            logger.info(f"📝 找到压缩摘要: {len(compressed_summary)} 字符")
        
        # 获取最近的消息
        recent_messages = regular_messages[-max_messages:] if regular_messages else []
        
        logger.info(f"✅ 上下文加载完成: {len(recent_messages)} 条消息, 有摘要={bool(compressed_summary)}")
        
        return ContextData(
            recent_messages=recent_messages,
            compressed_summary=compressed_summary
        )
        
    except Exception as e:
        logger.error(f"❌ 加载上下文失败: {e}")
        return ContextData()


def get_intent_context(context_data: ContextData, max_rounds: int = 3) -> str:
    """
    获取用于意图分析的上下文（精简版）
    
    Args:
        context_data: 上下文数据
        max_rounds: 最大轮次（1轮 = 1问1答 = 2条消息）
        
    Returns:
        str: 格式化的上下文文本
    """
    messages = context_data.recent_messages[-(max_rounds * 2):]
    
    if not messages:
        return "(无历史)"
    
    lines = []
    for msg in messages:
        role = "用户" if msg.get("role") == "user" else "助手"
        content = msg.get("content", "")[:150]  # 限制长度
        lines.append(f"  - {role}: {content}")
    
    return "\n".join(lines)


def get_output_context(context_data: ContextData) -> tuple[str, List[Dict[str, Any]]]:
    """
    获取用于输出生成的上下文
    
    Args:
        context_data: 上下文数据
        
    Returns:
        (compressed_summary, recent_messages): 压缩摘要和最近消息
    """
    return context_data.compressed_summary, context_data.recent_messages

