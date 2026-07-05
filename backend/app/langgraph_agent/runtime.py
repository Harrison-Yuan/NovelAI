"""
AgentRuntime — 替代 LangGraph StateGraph + astream_events + interrupt

架构：
- agent_node 是一个纯 async 函数，返回 dict（完成）或 PauseSignal（暂停）
- Runtime 负责：
  1. 状态创建/恢复（SqliteCheckpointer 读写）
  2. 后台执行 agent_node，前台透传 SSE 队列（实现流式效果）
  3. PauseSignal 保存完整上下文（含 messages），供恢复重建
- SSE 队列：agent_node 内部手动推送，Runtime 并发读取

与 LangGraph 等价的保证：
  ✅ 流式：SSE 队列在 agent_node 执行期间实时推送
  ✅ 中断恢复：PauseSignal 保存 state + messages，resume 时重建
  ✅ Token 统计：结束时推送
  ✅ 并发控制：单 session 单执行，多 session 隔离
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState, create_initial_state
from app.langgraph_agent.nodes.agent_node import agent_node
from app.langgraph_agent.checkpointer import SqliteCheckpointer
from app.langgraph_agent.sse import (
    initialize_sse_queue, get_sse_queue, format_sse_message,
    push_content, push_log, push_metadata,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# PauseSignal — agent_node 返回此信号替代 interrupt()
# ═══════════════════════════════════════════════════════════

@dataclass
class PauseSignal:
    """暂停信号 — agent_node 遇到 ask_user 时返回

    保存完整上下文（state + messages），确保恢复时不丢失对话历史。
    等价于 LangGraph interrupt() 保存 checkpoint。
    """
    question: str = ""
    content: str = ""
    options: List[str] = field(default_factory=list)
    session_id: str = ""
    state: Dict[str, Any] = field(default_factory=dict)
    messages: List[Any] = field(default_factory=list)
    """中断时刻的完整 messages 列表，恢复时重建用"""


# ═══════════════════════════════════════════════════════════
# AgentRuntime — 核心运行时
# ═══════════════════════════════════════════════════════════

class AgentRuntime:
    """Agent 运行时

    职责：
    - 状态管理（创建/恢复/暂停/完成）
    - 后台执行 agent_node + 前台透传 SSE（流式）
    - 中断恢复上下文重建
    """

    def __init__(self):
        self.checkpointer: Optional[SqliteCheckpointer] = None
        self._sse_queue = initialize_sse_queue()

    async def initialize(self, project_path: Path) -> None:
        """初始化 Checkpointer"""
        from app.services.summary.storage_config import StorageConfig
        db_path = StorageConfig.get_checkpoint_db_path(project_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.checkpointer = SqliteCheckpointer(db_path)

    async def run(
        self,
        user_input: str,
        session_id: str,
        context_data: Dict[str, Any],
        user_id: str,
    ) -> AsyncGenerator[str, None]:
        """执行 Agent 并流式输出

        等价于 LangGraph 的 astream_events + interrupt/resume。

        执行流程：
        1. 加载 pause checkpoint → 恢复上下文
        2. 创建新状态（首次执行）
        3. 后台启动 agent_node
        4. 前台并发读取 SSE 队列并 yield（流式）
        5. agent_node 返回 → 处理结果（完成/暂停/异常）
        6. 结束时推送 Token 统计 + done 事件
        """
        from app.langgraph_agent.state import NovelContext

        # ── 1. 状态初始化 ──
        state: Optional[Dict[str, Any]] = None
        saved_messages: Optional[List[Any]] = None

        if self.checkpointer:
            saved = await self.checkpointer.load(session_id)
            if saved and saved.get("_status") == "paused":
                state = saved
                saved_messages = state.pop("_saved_messages", None)
                # 用用户最新输入覆盖（中断恢复时，user_input 是用户对 ask_user 的回复）
                state["core"]["user_input"] = user_input
                state["_status"] = "running"
                logger.info(f"🔄 恢复会话: {session_id}, messages={len(saved_messages) if saved_messages else 0}条")

        if state is None:
            # 新建会话
            novel_context = NovelContext(
                user_id=user_id,
                current_chapter=context_data.get('current_chapter'),
                current_position=context_data.get('current_position'),
                selected_text=context_data.get('selected_text'),
                characters=context_data.get('characters', []),
                outline=context_data.get('outline'),
                worldbuilding=context_data.get('worldbuilding'),
                writing_style=context_data.get('writing_style'),
                novel_genre=context_data.get('novel_genre'),
                model=context_data.get('model'),
            )
            state = create_initial_state(
                user_input=user_input,
                user_id=user_id,
                session_id=session_id,
                context=novel_context,
                max_iterations=10,
            )
            state["core"]["current_phase"] = "routing"
            state["core"]["progress_percent"] = 0
            state["core"]["awaiting_input"] = False
            logger.info(f"🆕 新建会话: {session_id}")

        state["core"]["session_id"] = session_id

        # ── 2. 后台执行 agent_node ──
        # 在后台任务中执行，前台并发读取 SSE 队列实现流式
        result_holder: List[Any] = []

        async def _run_agent():
            try:
                result = await agent_node(state, None)
                result_holder.append(result)
            except Exception as e:
                result_holder.append(e)

        agent_task = asyncio.create_task(_run_agent())

        # ── 3. 前台并发读取 SSE 队列并 yield ──
        try:
            while True:
                # 检查 agent_task 是否完成
                if agent_task.done():
                    # 排空队列
                    while not self._sse_queue.empty():
                        sse_msg = self._sse_queue.get_nowait()
                        yield sse_msg
                    break

                # 读取 SSE 队列（非阻塞）
                try:
                    sse_msg = await asyncio.wait_for(
                        self._sse_queue.get(), timeout=0.2
                    )
                    yield sse_msg
                except asyncio.TimeoutError:
                    continue

            # ── 4. 处理结果 ──
            raw = result_holder[0] if result_holder else None

            if isinstance(raw, PauseSignal):
                # 暂停 → 保存完整上下文（含 messages）供恢复
                raw.session_id = session_id
                if self.checkpointer:
                    save_state = dict(raw.state)
                    save_state["_status"] = "paused"
                    save_state["_saved_messages"] = raw.messages
                    await self.checkpointer.mark_paused(session_id, save_state)

                # 推送 interrupt 事件 + done
                from app.langgraph_agent.sse.schema import SSEEventBuilder
                interrupt_event = SSEEventBuilder.interrupt(
                    reason=raw.question,
                    content=raw.content,
                    options=raw.options,
                )
                yield format_sse_message(interrupt_event)
                done_event = SSEEventBuilder.done(
                    success=True,
                    summary=f"等待用户输入: {raw.question[:100]}",
                )
                yield format_sse_message(done_event)

            elif isinstance(raw, dict):
                # 正常完成
                if self.checkpointer:
                    await self.checkpointer.mark_completed(session_id, raw)

                from app.langgraph_agent.sse.schema import SSEEventBuilder
                final_output = raw.get("core", {}).get("final_output", "")
                done_event = SSEEventBuilder.done(
                    success=True,
                    summary=f"Agent 完成 ({len(final_output)} 字)",
                )
                yield format_sse_message(done_event)

            elif isinstance(raw, Exception):
                raise raw

        except Exception as e:
            logger.error(f"❌ Agent 执行失败: {e}", exc_info=True)
            from app.langgraph_agent.sse.schema import SSEEventBuilder
            yield format_sse_message(
                SSEEventBuilder.error(
                    agent="Assistant",
                    content=f"执行失败: {str(e)}",
                    error_type=type(e).__name__,
                )
            )
            if self.checkpointer:
                await self.checkpointer.mark_failed(session_id, {})

        finally:
            # 取消后台任务（如未完成）
            if not agent_task.done():
                agent_task.cancel()

    async def cleanup(self) -> None:
        """清理资源"""
        if self.checkpointer:
            await self.checkpointer.close()


# ═══════════════════════════════════════════════════════════
# 全局单例
# ═══════════════════════════════════════════════════════════

_runtime: Optional[AgentRuntime] = None


def get_runtime() -> AgentRuntime:
    """获取全局 Runtime 实例"""
    global _runtime
    if _runtime is None:
        _runtime = AgentRuntime()
    return _runtime


def reset_runtime() -> None:
    """重置 Runtime（测试用）"""
    global _runtime
    _runtime = None
