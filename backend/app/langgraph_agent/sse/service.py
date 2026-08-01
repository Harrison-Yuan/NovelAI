"""
SSE 推送服务 — 精简版

设计哲学：
  工具调用退化为底层事件，不打断对话流。
  只有 content / done 两种事件类型推送到前端。
  - content: 统一内容流，工具调用信息内嵌在 called_tools / actions 字段中
  - done: 会话结束标记

注意：不要在对话中间插入 log、metadata 等独立事件类型。
所有信息要么作为 content 文本自然呈现，要么作为 called_tools/actions 内嵌字段。
"""

import asyncio
from typing import Optional, Dict, Any, List
from app.langgraph_agent.sse.schema import SSEEvent, SSEEventBuilder, format_sse_message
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


# ==================== 推送核心 ====================

async def _push(event: SSEEvent):
    """推送事件到队列"""
    global _sse_queue
    if _sse_queue is None:
        return
    try:
        sse_msg = format_sse_message(event)
        await _sse_queue.put(sse_msg)
    except Exception as e:
        logger.error(f"❌ 推送 SSE 事件失败: {e}")


# ==================== 统一推送函数 ====================

async def push_content(
    content: str,
    is_streaming: bool = True,
    is_final: bool = False,
    called_tools: Optional[List[Dict[str, Any]]] = None,
    actions: Optional[List[Dict[str, str]]] = None,
    session_id: Optional[str] = None,
):
    """
    推送正文内容流。
    
    最终回复文本（用户可见）通过此函数推送。
    工具调用信息通过 called_tools 内嵌，前端不主动展示但可用于触发副作用。
    """
    event = SSEEventBuilder.content(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        called_tools=called_tools,
        actions=actions,
        session_id=session_id,
    )
    await _push(event)


async def push_thought(
    content: str,
    is_streaming: bool = True,
    is_final: bool = False,
    session_id: Optional[str] = None,
):
    """
    推送模型推理过程（独立通道，不混入正文）。

    对齐 Anthropic thinking block / DeepSeek reasoning_content 最佳实践：
    推理与回复在协议层分离，前端按事件类型渲染（思考折叠展示）。
    """
    event = SSEEventBuilder.thought(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        session_id=session_id,
    )
    await _push(event)


async def push_done(session_id: Optional[str] = None):
    """推送会话结束标记"""
    event = SSEEventBuilder.done(session_id=session_id)
    await _push(event)


async def push_error(
    content: str,
    session_id: Optional[str] = None,
):
    """推送错误（用 content 类型 + is_final=True 表示）"""
    event = SSEEventBuilder.error(content=content, session_id=session_id)
    await _push(event)
