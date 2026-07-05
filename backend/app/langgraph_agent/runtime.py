"""
AgentRuntime — 替代 LangGraph StateGraph + astream_events

架构：
- agent_node 是一个纯 async 函数，返回 dict 或 PauseSignal
- Runtime 负责：创建状态 → 循环执行 agent_node → 处理暂停 → 流式输出
- Checkpointer 负责：持久化 + 恢复
- SSE 队列负责：流式推送（agent_node 内部自行 push，Runtime 只透传队列内容）
"""

from __future__ import annotations

import json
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
    """暂停信号 — agent_node 遇到 ask_user 时返回此信号

    Runtime 检测到此信号后：
    1. 将当前状态保存到 Checkpointer (status=paused)
    2. 推送 interrupt 事件到 SSE
    3. 等待用户通过 resume() 恢复
    """
    question: str = ""
    content: str = ""
    options: List[str] = field(default_factory=list)
    session_id: str = ""
    state: Dict[str, Any] = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════
# AgentRuntime — 核心运行时
# ═══════════════════════════════════════════════════════════

class AgentRuntime:
    """Agent 运行时

    替代 LangGraph StateGraph + astream_events 的全部职责。
    """

    def __init__(self, project_path: Optional[Path] = None):
        self.checkpointer: Optional[SqliteCheckpointer] = None
        self._sse_queue = initialize_sse_queue()
        self._pending_pause: Dict[str, PauseSignal] = {}  # session_id → PauseSignal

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
        """执行 Agent（流式输出）

        替代 LangGraph 的 astream_events。
        内部：
        1. 创建/恢复状态
        2. 循环调用 agent_node
        3. 处理 PauseSignal（ask_user 暂停）
        4. 透传 SSE 队列内容
        """
        # 1. 检查是否有暂停待恢复
        state = None
        if self.checkpointer:
            state = await self.checkpointer.load(session_id)

        if state and state.get("_status") == "paused":
            # 从暂停恢复：注入用户响应
            logger.info(f"🔄 恢复会话: {session_id}")
            user_responses = state.get("_pending_responses", [])
            user_responses.append(user_input)
            state["core"]["user_responses"] = user_responses
            state["_status"] = "running"
        else:
            # 新建会话
            from app.langgraph_agent.state import NovelContext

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

        # 注入 session_id（确保 runtime 能识别）
        state["core"]["session_id"] = session_id
        state.setdefault("_pending_responses", [])

        # 2. 执行 agent_node 循环
        try:
            while True:
                result = await agent_node(state, None)

                # 检查是否暂停
                if isinstance(result, PauseSignal):
                    result.session_id = session_id
                    self._pending_pause[session_id] = result

                    # 保存暂停状态
                    if self.checkpointer:
                        result.state["_status"] = "paused"
                        result.state["_pending_responses"] = []
                        await self.checkpointer.mark_paused(session_id, result.state)

                    # 推送 interrupt 事件
                    from app.langgraph_agent.sse.schema import SSEEventBuilder
                    interrupt_event = SSEEventBuilder.interrupt(
                        reason=result.question,
                        content=result.content,
                        options=result.options,
                    )
                    sse_msg = format_sse_message(interrupt_event)
                    await self._sse_queue.put(sse_msg)

                    # 发送 done 信号
                    done_event = SSEEventBuilder.done(
                        success=True,
                        summary=f"等待用户输入: {result.question[:100]}",
                    )
                    await self._sse_queue.put(format_sse_message(done_event))
                    break

                # 正常完成
                if isinstance(result, dict):
                    final_output = result.get("core", {}).get("final_output", "")
                    if self.checkpointer:
                        await self.checkpointer.mark_completed(session_id, result)

                    # 发送完成事件
                    from app.langgraph_agent.sse.schema import SSEEventBuilder
                    done_event = SSEEventBuilder.done(
                        success=True,
                        summary=f"Agent 完成 ({len(final_output)} 字)",
                    )
                    await self._sse_queue.put(format_sse_message(done_event))
                    break

                # 其他返回（理论上不会发生）
                break

            # 3. 透传 SSE 队列
            while True:
                try:
                    sse_msg = await asyncio.wait_for(
                        self._sse_queue.get(), timeout=0.5
                    )
                    if sse_msg is None:
                        break
                    yield sse_msg
                except asyncio.TimeoutError:
                    if self._sse_queue.empty():
                        break
                    continue

        except Exception as e:
            logger.error(f"❌ Agent 执行失败: {e}", exc_info=True)
            yield format_sse_message(
                SSEEventBuilder.error(
                    agent="Assistant",
                    content=f"执行失败: {str(e)}",
                    error_type=type(e).__name__,
                )
            )
        finally:
            self._cleanup_session(session_id)

    async def resume(self, session_id: str, user_response: str) -> bool:
        """恢复暂停的会话

        由 API 端点调用（POST /api/agent/resume）。

        Args:
            session_id: 会话 ID
            user_response: 用户回复

        Returns:
            是否成功恢复
        """
        pause = self._pending_pause.get(session_id)
        if pause is None:
            logger.warning(f"没有待恢复的会话: {session_id}")
            return False

        # 将用户响应注入状态
        pause.state["_pending_responses"].append(user_response)
        pause.state["_status"] = "running"

        # 保存恢复后的状态
        if self.checkpointer:
            await self.checkpointer.save(session_id, pause.state, status="running")

        self._cleanup_session(session_id)
        return True

    def _cleanup_session(self, session_id: str) -> None:
        self._pending_pause.pop(session_id, None)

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
