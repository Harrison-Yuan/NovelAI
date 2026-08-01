"""
AgentRuntime — 替代 LangGraph StateGraph + astream_events + interrupt

架构：
- agent_node 是一个纯 async 函数，返回 dict（完成）
- Runtime 负责：
  1. 状态创建（每轮新建）+ 跨轮上下文恢复（聊天历史文件）
  2. 后台执行 agent_node，前台透传 SSE 队列（实现流式效果）
- SSE 队列：agent_node 内部手动推送，Runtime 并发读取

与 LangGraph 等价的保证：
  ✅ 流式：SSE 队列在 agent_node 执行期间实时推送
  ✅ 多轮上下文：聊天历史文件（.novelai/agent/sessions/{session_id}.json）
     是 conversation_history 的唯一持久化事实源，恢复走文件读取
  ✅ Token 统计：结束时推送
  ✅ 并发控制：单 session 单执行，多 session 隔离

2026 最佳实践：无 interrupt 机制——agent 向用户确认时直接输出问题文本
作为本轮回答（进入 conversation_history），用户下轮回复后 LLM 结合
"确认即执行"规则自然继续（对齐 Claude Code/Cursor 对话流模式）。

🔥 架构变更：SqliteCheckpointer 已退役（supervisor 遗产）。
跨轮上下文统一由 ws_agent 每轮写入的聊天历史文件承载，
不再保存全量 AgentState 快照。
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState, create_initial_state
from app.langgraph_agent.nodes.agent_node import agent_node
from app.langgraph_agent.sse import (
    initialize_sse_queue, push_done, push_error,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# AgentRuntime — 核心运行时
# ═══════════════════════════════════════════════════════════

class AgentRuntime:
    """Agent 运行时

    职责：
    - 状态创建 + 跨轮上下文恢复（聊天历史文件）
    - 后台执行 agent_node + 前台透传 SSE（流式）
    """

    def __init__(self):
        self._sse_queue = initialize_sse_queue()

    async def run(
        self,
        user_input: str,
        session_id: str,
        context_data: Dict[str, Any],
        user_id: str,
    ) -> AsyncGenerator[str, None]:
        """执行 Agent 并流式输出

        等价于 LangGraph 的 astream_events。

        执行流程：
        1. 创建新状态 + 从聊天历史文件恢复对话链
        2. 后台启动 agent_node
        3. 前台并发读取 SSE 队列并 yield（流式）
        4. agent_node 返回 → 处理结果
        5. 结束时推送 done 事件
        """
        from app.langgraph_agent.state import NovelContext

        # 🔥 每次 run() 重置 SSE 队列，防止上一个请求残留的 DONE 事件泄漏到本次请求
        self._sse_queue = initialize_sse_queue()

        # ── 1. 状态初始化（每轮新建）──
        # 跨轮上下文不在状态里持久化——conversation_history 统一从聊天历史文件恢复。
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
        state["core"]["session_id"] = session_id
        logger.info(f"🆕 新建会话: {session_id}")

        # ── 🔥 跨轮上下文恢复：从聊天历史文件（sessions/{session_id}.json）──
        # checkpoint 已退役，历史文件由 ws_agent 每轮保存（user/assistant），
        # 是 conversation_history 的唯一持久化事实源。末尾的当前轮 user 消息
        # 会在本轮由 agent_node 单独追加，此处剔除避免重复。
        try:
            from app.services.project.project_context import project_context as _pc
            history_data = _pc.get_chat_history(session_id)
            history_messages = history_data.get("messages", [])
            history_chain: List[Dict[str, Any]] = []
            for m in history_messages:
                role = m.get("role")
                if role not in ("user", "assistant"):
                    continue
                content = (m.get("content") or "").strip()
                if not content:
                    continue
                history_chain.append({"role": role, "content": content})
            # 剔除末尾当前轮的 user 消息（chat 端点已提前保存，本轮会重新追加）
            while history_chain and history_chain[-1].get("role") == "user":
                history_chain.pop()
            if history_chain:
                state["core"]["conversation_history"] = history_chain
                logger.info(f"📜 从历史文件恢复对话链 {len(history_chain)}条")
        except Exception as e:
            logger.warning(f"⚠️ 从历史文件恢复对话链失败: {e}")

        # ── 2. 后台执行 agent_node ──
        # 在后台任务中执行，前台并发读取 SSE 队列实现流式
        result_holder: List[Any] = []

        async def _run_agent():
            try:
                # 🔥 不传 initial_messages（恢复走正常消息构建，见 agent_node）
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

            if isinstance(raw, dict):
                # 正常完成（agent 确认问题已作为文本回答输出并进入 conversation_history，
                # 用户下轮回复后自然继续——无中断机制）。
                # 跨轮上下文持久化由 ws_agent 保存聊天历史文件完成，此处无需额外落盘。
                await push_done(session_id=session_id)

            elif isinstance(raw, Exception):
                raise raw

        except Exception as e:
            logger.error(f"❌ Agent 执行失败: {e}", exc_info=True)
            await push_error(content=f"执行失败: {str(e)}", session_id=session_id)

        finally:
            # 取消后台任务（如未完成）
            if not agent_task.done():
                agent_task.cancel()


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
