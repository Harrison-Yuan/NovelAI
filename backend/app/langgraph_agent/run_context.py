"""AgentRunContext — 会话级运行上下文（统一生命周期）

对齐 DeepSeek Harness 的 Context 抽象：一次 Agent 执行 = 一个 RunContext，
统一注册/释放会话级 contextvar，根治手动置 None 泄漏：

| 组件 | contextvar | 读取方 |
|---|---|---|
| event_log   | get_current_event_log | LLM 客户端层 / 工具注册表 |
| loop_guard  | get_current_guard     | 工具注册表（重复调用检测） |
| token_session| get_current_session  | LLM 统一后处理（token 记账） |
| sse_queue   | get_sse_queue         | push_content / push_thought 等 |

生命周期：`async with AgentRunContext(...)` 进入时绑定全部 contextvar，
退出时统一清理——Agent 的任意出口（正常/异常/取消）都不会泄漏。

对齐 dsh 的价值：
- 单一访问点：get_run_context() 一次拿全会话级组件
- 为 subagent / 权限策略 / 沙箱等能力提供统一挂载点
- 纯重构，无行为变更（消息构建、缓存优化均不受影响）
"""
from __future__ import annotations

import asyncio
import contextvars
from pathlib import Path
from typing import Any, Optional

from app.core.logging_config import get_logger
from app.tools.loop_guard import LoopGuardState

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# contextvar 注册（RunContext 是当前会话的唯一入口）
# ═══════════════════════════════════════════════════════════

_current_run_context: "contextvars.ContextVar[Optional['AgentRunContext']]" = contextvars.ContextVar(
    "agent_run_context", default=None
)


def get_run_context() -> Optional["AgentRunContext"]:
    """获取当前 Agent 运行上下文（未在 Agent 执行中时返回 None）"""
    return _current_run_context.get()


# ═══════════════════════════════════════════════════════════
# AgentRunContext
# ═══════════════════════════════════════════════════════════

class AgentRunContext:
    """会话级运行上下文（统一生命周期管理）

    用法：
        async with AgentRunContext(session_id="s1") as ctx:
            ctx.event_log.record_turn_start(...)
            # agent_node / LLM / 工具层通过 contextvar 自动访问
    """

    def __init__(self, session_id: str, project_path: Optional[Path] = None, user_id: Optional[int] = None):
        self.session_id = session_id
        self.project_path = project_path
        self.user_id = user_id
        self._event_log = None
        self._loop_guard = None
        self._sse_queue = None

    # ── 组件访问 ──

    @property
    def event_log(self):
        """会话事件流（唯一事实源）"""
        if self._event_log is None:
            from app.langgraph_agent.event_log import open_session_event_log
            if self.project_path:
                try:
                    self._event_log = open_session_event_log(self.project_path, self.session_id)
                except Exception as e:
                    logger.debug(f"事件流创建失败: {e}")
            if self._event_log is None:
                # 无项目时用内存临时文件，保证不崩溃（Agent 执行仍可记录）
                import tempfile
                tmp = Path(tempfile.mkdtemp(prefix="runctx_"))
                self._event_log = open_session_event_log(tmp, self.session_id)
        return self._event_log

    @property
    def loop_guard(self) -> LoopGuardState:
        """循环守卫（重复工具调用检测）"""
        if self._loop_guard is None:
            self._loop_guard = LoopGuardState()
        return self._loop_guard

    @property
    def sse_queue(self) -> "asyncio.Queue":
        """per-run 流式队列"""
        if self._sse_queue is None:
            self._sse_queue = asyncio.Queue()
        return self._sse_queue

    # ── 生命周期 ──

    async def __aenter__(self) -> "AgentRunContext":
        """进入：绑定全部会话级 contextvar"""
        # 注册 RunContext 自身（供 get_run_context() 访问）
        _current_run_context.set(self)

        # 绑定各组件 contextvar（现有读取点无需改动）
        from app.langgraph_agent.event_log import set_current_event_log
        from app.tools.loop_guard import set_current_guard
        from app.langgraph_agent.sse.service import (
            _current_sse_queue as _sse_ctx_var,
        )
        from app.llm.token_tracker import set_current_session

        set_current_event_log(self.event_log)
        set_current_guard(self.loop_guard)
        _sse_ctx_var.set(self.sse_queue)
        set_current_session(self.session_id)

        logger.debug(f"🟢 RunContext 进入: session={self.session_id}")
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """退出：统一清理全部 contextvar（正常/异常/取消均走此路径）"""
        from app.langgraph_agent.event_log import set_current_event_log
        from app.tools.loop_guard import set_current_guard
        from app.langgraph_agent.sse.service import (
            _current_sse_queue as _sse_ctx_var,
        )
        from app.llm.token_tracker import clear_current_session

        set_current_event_log(None)
        set_current_guard(None)
        _sse_ctx_var.set(None)
        clear_current_session()
        _current_run_context.set(None)

        logger.debug(f"🔴 RunContext 退出: session={self.session_id}")
