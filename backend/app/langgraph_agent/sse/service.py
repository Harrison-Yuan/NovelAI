"""
SSE 推送服务 — 纯手动推送

所有事件通过 agent_node 手动推送（push_content / push_log / push_metadata）。
无 LangGraph 依赖。不再使用 astream_events / SSEEventMapper / SSEStreamService。
"""

import asyncio
from typing import Optional, AsyncGenerator, Dict, Any, Literal
from app.langgraph_agent.sse.schema import (
    SSEEvent, SSEEventBuilder, AgentType, format_sse_message
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 全局 SSE 队列 ====================

_sse_queue: Optional[asyncio.Queue] = None


def initialize_sse_queue() -> asyncio.Queue:
    """初始化 SSE 队列"""
    global _sse_queue
    _sse_queue = asyncio.Queue()
    logger.info("✅ SSE 队列已初始化")
    return _sse_queue


def get_sse_queue() -> Optional[asyncio.Queue]:
    """获取当前 SSE 队列"""
    return _sse_queue


def reset_sse_queue():
    """重置 SSE 队列"""
    global _sse_queue
    _sse_queue = None
    logger.info("🔄 SSE 队列已重置")


# ==================== 手动推送函数 ====================

async def push_sse_event(event: SSEEvent):
    """
    推送 SSE 事件到队列
    
    Args:
        event: SSE 事件对象
    """
    global _sse_queue
    
    if _sse_queue is None:
        logger.warning("⚠️ SSE 队列未初始化，跳过事件推送")
        return
    
    try:
        sse_msg = format_sse_message(event)
        await _sse_queue.put(sse_msg)
        logger.debug(f"📤 [SSE] 推送事件: {event.type} from {event.agent}")
    except Exception as e:
        logger.error(f"❌ 推送 SSE 事件失败: {e}")


# ==================== 新版推送函数（2026 最佳实践）====================

async def push_content(
    content: str,
    agent: AgentType = "Assistant",
    word_count: Optional[int] = None,
    is_streaming: bool = True,
    is_final: bool = False,
    content_type: str = "text"
):
    """
    推送核心内容（L0：默认展示）
    
    用于推送章节、代码、回答等核心内容
    
    Args:
        content: 内容文本
        agent: Agent 名称（默认 "Assistant"）
        word_count: 字数
        is_streaming: 是否流式推送
        is_final: 是否为最后一块
        content_type: 内容类型
    """
    event = SSEEventBuilder.content(
        content=content,
        agent=agent,
        word_count=word_count,
        is_streaming=is_streaming,
        is_final=is_final,
        content_type=content_type
    )
    await push_sse_event(event)


async def push_metadata(
    agent: AgentType = "Assistant",
    tokens: Optional[int] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    cache_hit_rate: Optional[float] = None,
    duration: Optional[float] = None,
    file_written: Optional[str] = None,
    chapter_id: Optional[str] = None,
    **extra
):
    """
    推送元数据（L1：底部折叠）
    
    用于推送 Token 统计、耗时、文件保存等信息
    
    Args:
        agent: Agent 名称
        tokens: 总 Token 数
        prompt_tokens: 输入 Token 数
        completion_tokens: 输出 Token 数
        cache_hit_rate: 缓存命中率
        duration: 耗时（秒）
        file_written: 写入的文件路径
        chapter_id: 章节 ID
        **extra: 额外的元数据
    """
    event = SSEEventBuilder.metadata_info(
        agent=agent,
        tokens=tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cache_hit_rate=cache_hit_rate,
        duration=duration,
        file_written=file_written,
        chapter_id=chapter_id,
        extra=extra if extra else None
    )
    await push_sse_event(event)


async def push_log(
    content: str,
    log_type: Literal["dispatch", "tool_call", "thought", "phase_change"],
    agent: AgentType = "Assistant",
    internal_agent: Optional[str] = None,
    tool_name: Optional[str] = None,
    phase: Optional[str] = None
):
    """
    推送执行日志（L2：可选展开）
    
    用于记录调度决策、工具调用、思考过程等
    
    Args:
        content: 日志内容
        log_type: 日志类型
        agent: Agent 名称
        internal_agent: 内部 Agent 名称
        tool_name: 工具名称
        phase: 阶段
    """
    event = SSEEventBuilder.log(
        content=content,
        log_type=log_type,
        agent=agent,
        internal_agent=internal_agent,
        tool_name=tool_name,
        phase=phase
    )
    await push_sse_event(event)


async def push_debug(
    content: str,
    agent: AgentType = "Assistant",
    event_type: Optional[str] = None,
    node_id: Optional[str] = None,
    state_snapshot: Optional[Dict[str, Any]] = None
):
    """
    推送调试信息（L3：开发者模式）
    
    用于记录完整事件流、状态快照等调试信息
    
    Args:
        content: 调试信息
        agent: Agent 名称
        event_type: 原始事件类型
        node_id: 节点 ID
        state_snapshot: 状态快照
    """
    event = SSEEventBuilder.debug_info(
        content=content,
        agent=agent,
        event_type=event_type,
        node_id=node_id,
        state_snapshot=state_snapshot
    )
    await push_sse_event(event)


# ==================== 特殊事件推送函数 ====================

async def push_interrupt(
    agent: AgentType,
    content: str,
    reason: str,
    requires_input: bool = True,
    options: Optional[list] = None
):
    """推送中断事件"""
    event = SSEEventBuilder.interrupt(
        agent=agent,
        content=content,
        reason=reason,
        requires_input=requires_input,
        options=options
    )
    await push_sse_event(event)


async def push_error(
    agent: AgentType,
    content: str,
    error_type: Optional[str] = None,
    traceback: Optional[str] = None
):
    """推送错误事件"""
    event = SSEEventBuilder.error(
        agent=agent,
        content=content,
        error_type=error_type,
        traceback=traceback
    )
    await push_sse_event(event)


# SSE 流不再使用 SSEStreamService / create_sse_stream / astream_events。
# 所有事件通过 agent_node 手动推送 + AgentRuntime.run() 透传 SSE 队列。

