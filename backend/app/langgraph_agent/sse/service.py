"""
SSE 推送服务 — per-run 队列版

设计哲学：
  工具调用退化为底层事件，不打断对话流。
  只有 content / done 两种事件类型推送到前端。
  - content: 统一内容流，工具调用信息内嵌在 called_tools / actions 字段中
  - done: 会话结束标记

注意：不要在对话中间插入 log、metadata 等独立事件类型。
所有信息要么作为 content 文本自然呈现，要么作为 called_tools/actions 内嵌字段。

🔥 并发安全（架构债修复）：队列不再使用全局单例，而是 per-run 队列，
通过 contextvars 绑定到当前 Agent 运行上下文：
- runtime.run() 调用 initialize_sse_queue() 创建本 run 队列并绑定 contextvar
- agent_node 内部 push_content/push_thought 通过 contextvar 取到本 run 队列
- 多会话并发各自持有独立队列，杜绝跨会话串扰
- 保留 initialize_sse_queue/get_sse_queue/reset_sse_queue API 兼容
"""

import asyncio
import contextvars
from typing import Optional, Dict, Any, List
from app.langgraph_agent.sse.schema import SSEEvent, SSEEventBuilder, format_sse_message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== per-run SSE 队列（contextvar 绑定） ====================

_current_sse_queue: "contextvars.ContextVar[Optional[asyncio.Queue]]" = contextvars.ContextVar(
    "sse_queue", default=None
)


def initialize_sse_queue() -> asyncio.Queue:
    """创建当前 run 的 SSE 队列并绑定到 contextvar

    每次调用创建全新队列——多会话并发各自隔离。
    """
    queue: asyncio.Queue = asyncio.Queue()
    _current_sse_queue.set(queue)
    logger.debug("✅ 本 run SSE 队列已创建并绑定")
    return queue


def get_sse_queue() -> Optional[asyncio.Queue]:
    """获取当前 run 的 SSE 队列（contextvar）"""
    return _current_sse_queue.get()


def reset_sse_queue():
    """重置当前 run 的 SSE 队列绑定（run 结束后清理 contextvar）"""
    _current_sse_queue.set(None)
    logger.debug("🔄 本 run SSE 队列已解除绑定")


# ==================== 推送核心 ====================

async def _push(event: SSEEvent):
    """推送事件到当前 run 队列（contextvar 隔离，跨会话安全）"""
    queue = _current_sse_queue.get()
    if queue is None:
        logger.warning("⚠️ 无绑定 SSE 队列（当前 run 未初始化），事件被丢弃")
        return
    try:
        sse_msg = format_sse_message(event)
        await queue.put(sse_msg)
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
    round: Optional[int] = None,
    conclusion: Optional[str] = None,
):
    """
    推送正文内容流。

    最终回复文本（用户可见）通过此函数推送。
    工具调用信息通过 called_tools 内嵌，前端不主动展示但可用于触发副作用。
    conclusion 为该轮阶段性结论（查了什么 → 结果 → 进展 → 下一步），
    由 LLM 在 tool_calls 消息的 content 中输出，后端透传给前端展示。
    """
    event = SSEEventBuilder.content(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        called_tools=called_tools,
        actions=actions,
        session_id=session_id,
        round=round,
        conclusion=conclusion,
    )
    await _push(event)


async def push_thought(
    content: str,
    is_streaming: bool = True,
    is_final: bool = False,
    session_id: Optional[str] = None,
    round: Optional[int] = None,
):
    """
    推送模型推理过程（独立通道，不混入正文）。

    对齐 Anthropic thinking block / DeepSeek reasoning_content 最佳实践：
    推理与回复在协议层分离，前端按事件类型渲染（思考折叠展示）。
    round 标记 tool loop 轮次，前端据此按轮组织思考卡片。
    """
    event = SSEEventBuilder.thought(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        session_id=session_id,
        round=round,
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
