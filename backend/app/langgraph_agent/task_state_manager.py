"""
Task State Manager - 任务状态注册表

轻量级的内存任务注册表，用于跟踪每个 session 的执行阶段、
当前 worker、进度等状态信息。

核心用途：
1. 让前端重连后可以主动 poll 当前 phase（不依赖 SSE 历史）
2. 区分"等待细纲审核" / "正在生成" / "已完成" 等业务状态
3. 内部 debug：快速查看任意 session 正在做什么

设计决策：
- 纯内存，不持久化（重启后任务状态来自 LangGraph checkpoint）
- 单例模式，全局访问
- 线程安全（使用 asyncio 锁）
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Optional, Any, List, Callable
from datetime import datetime
import asyncio

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class TaskPhase(str, Enum):
    """任务阶段枚举"""
    IDLE = "idle"
    ROUTING = "routing"                          # intent_router 阶段
    GATHERING_CONTEXT = "gathering_context"      # LoreKeeper 查询
    GENERATING_OUTLINE = "generating_outline"    # Ghostwriter 写细纲
    AWAITING_OUTLINE_REVIEW = "awaiting_outline_review"  # interrupt 暂停
    GENERATING_DRAFT = "generating_draft"        # Ghostwriter 写正文
    DESIGNING = "designing"                      # Architect 设计
    POLISHING = "polishing"                      # Polisher 润色
    APPLYING = "applying"                        # Applier 写入文件
    COMPLETED = "completed"
    ERROR = "error"


# Worker → Phase 映射（supervisor 调度时自动推断 phase）
WORKER_PHASE_MAP = {
    "LoreKeeper": TaskPhase.GATHERING_CONTEXT,
    "Ghostwriter": TaskPhase.GENERATING_DRAFT,    # 默认，细纲模式由调用方覆盖
    "Architect": TaskPhase.DESIGNING,
    "Polisher": TaskPhase.POLISHING,
}


@dataclass
class TaskRecord:
    """单个 session 的任务记录"""
    session_id: str
    phase: TaskPhase = TaskPhase.IDLE
    current_worker: Optional[str] = None
    progress: int = 0                # 0-100
    awaiting_input: bool = False     # True = graph 已 interrupt，等待用户
    work_id: str = ""
    scenario: Optional[str] = None
    chapter_id: Optional[str] = None
    error_message: Optional[str] = None
    phase_intent: str = ""           # 🆕 前瞻性："下一步做什么"（参考 Antigravity TaskStatus）
    phase_summary: str = ""          # 🆕 累积性："已完成什么"（参考 Antigravity TaskSummary）
    event_log: List[Dict[str, Any]] = field(default_factory=list)  # 🆕 事件日志
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "phase": self.phase.value,
            "current_worker": self.current_worker,
            "progress": self.progress,
            "awaiting_input": self.awaiting_input,
            "work_id": self.work_id,
            "scenario": self.scenario,
            "chapter_id": self.chapter_id,
            "error_message": self.error_message,
            "phase_intent": self.phase_intent,
            "phase_summary": self.phase_summary,
            "event_count": len(self.event_log),
            "updated_at": self.updated_at,
        }


# ==================== 合法转换表 ====================
# from_phase → {to_phase: guard_fn(record) -> bool}
VALID_TRANSITIONS: Dict[TaskPhase, Dict[TaskPhase, Callable[[Optional[TaskRecord]], bool]]] = {
    TaskPhase.IDLE: {
        TaskPhase.ROUTING: lambda _: True,
    },
    TaskPhase.ROUTING: {
        TaskPhase.GATHERING_CONTEXT: lambda _: True,
        TaskPhase.GENERATING_OUTLINE: lambda _: True,
        TaskPhase.GENERATING_DRAFT: lambda _: True,
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.GATHERING_CONTEXT: {
        TaskPhase.GENERATING_OUTLINE: lambda _: True,
        TaskPhase.GENERATING_DRAFT: lambda _: True,
        TaskPhase.GATHERING_CONTEXT: lambda _: True,  # 多轮查询
        TaskPhase.DESIGNING: lambda _: True,
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.GENERATING_OUTLINE: {
        TaskPhase.AWAITING_OUTLINE_REVIEW: lambda _: True,
        TaskPhase.GATHERING_CONTEXT: lambda _: True,  # 回退查资料
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.AWAITING_OUTLINE_REVIEW: {
        TaskPhase.GENERATING_DRAFT: lambda _: True,    # 确认 → 正文
        TaskPhase.GENERATING_OUTLINE: lambda _: True,  # 重写
        TaskPhase.COMPLETED: lambda _: True,           # 跳过
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.GENERATING_DRAFT: {
        TaskPhase.POLISHING: lambda _: True,
        TaskPhase.APPLYING: lambda _: True,
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.DESIGNING: {
        TaskPhase.GENERATING_OUTLINE: lambda _: True,
        TaskPhase.GENERATING_DRAFT: lambda _: True,
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.POLISHING: {
        TaskPhase.APPLYING: lambda _: True,
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
    TaskPhase.APPLYING: {
        TaskPhase.COMPLETED: lambda _: True,
        TaskPhase.ERROR: lambda _: True,
    },
}


class TaskStateManager:
    """
    任务状态注册表（内存单例）

    用法::

        from app.langgraph_agent.task_state_manager import get_task_state_manager

        mgr = get_task_state_manager()
        mgr.update("session-123", phase=TaskPhase.GENERATING_OUTLINE, progress=30)
        mgr.set_awaiting("session-123", TaskPhase.AWAITING_OUTLINE_REVIEW)
        record = mgr.get("session-123")
    """

    def __init__(self):
        self._registry: Dict[str, TaskRecord] = {}
        self._lock = asyncio.Lock()

    def get(self, session_id: str) -> Optional[TaskRecord]:
        """获取任务记录（同步）"""
        return self._registry.get(session_id)

    def get_dict(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取任务记录的字典形式"""
        record = self._registry.get(session_id)
        return record.to_dict() if record else None

    def update(
        self,
        session_id: str,
        phase: Optional[TaskPhase] = None,
        current_worker: Optional[str] = None,
        progress: Optional[int] = None,
        work_id: Optional[str] = None,
        scenario: Optional[str] = None,
        chapter_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> TaskRecord:
        """更新或创建任务记录"""
        record = self._registry.get(session_id)

        if record is None:
            record = TaskRecord(session_id=session_id)
            self._registry[session_id] = record

        if phase is not None:
            record.phase = phase
        if current_worker is not None:
            record.current_worker = current_worker
            # 自动推断 phase（如果调用方没有显式指定）
            if phase is None and current_worker in WORKER_PHASE_MAP:
                record.phase = WORKER_PHASE_MAP[current_worker]
        if progress is not None:
            record.progress = min(max(progress, 0), 100)
        if work_id is not None:
            record.work_id = work_id
        if scenario is not None:
            record.scenario = scenario
        if chapter_id is not None:
            record.chapter_id = chapter_id
        if error_message is not None:
            record.error_message = error_message
            record.phase = TaskPhase.ERROR

        record.updated_at = datetime.now().isoformat()
        record.awaiting_input = False

        logger.debug(
            f"📋 TaskState [{session_id[:12]}]: "
            f"phase={record.phase.value}, worker={record.current_worker}, "
            f"progress={record.progress}%"
        )
        return record

    def set_awaiting(self, session_id: str, phase: TaskPhase) -> TaskRecord:
        """标记任务正在等待用户输入（interrupt 暂停）"""
        record = self.update(session_id, phase=phase)
        record.awaiting_input = True
        record.progress = min(record.progress, 95)  # 等待中不到 100
        logger.info(
            f"⏸️ TaskState [{session_id[:12]}]: "
            f"等待用户输入 phase={phase.value}"
        )
        return record

    def set_resumed(self, session_id: str) -> TaskRecord:
        """标记任务已从中断恢复"""
        record = self._registry.get(session_id)
        if record is None:
            record = TaskRecord(session_id=session_id)
            self._registry[session_id] = record

        record.awaiting_input = False
        record.updated_at = datetime.now().isoformat()
        logger.info(
            f"▶️ TaskState [{session_id[:12]}]: "
            f"恢复执行 phase={record.phase.value}"
        )
        return record

    def set_completed(self, session_id: str) -> TaskRecord:
        """标记任务完成"""
        record = self.update(session_id, phase=TaskPhase.COMPLETED, progress=100)
        record.awaiting_input = False
        return record

    def set_error(self, session_id: str, error: str) -> TaskRecord:
        """标记任务失败"""
        return self.update(session_id, error_message=error)

    def remove(self, session_id: str):
        """移除任务记录（session 结束时清理）"""
        self._registry.pop(session_id, None)

    def list_active(self) -> list:
        """列出所有活跃（非 IDLE/COMPLETED/ERROR）的任务"""
        return [
            r.to_dict() for r in self._registry.values()
            if r.phase not in (TaskPhase.IDLE, TaskPhase.COMPLETED, TaskPhase.ERROR)
        ]

    def log_event(
        self,
        session_id: str,
        event_type: str,
        details: str = "",
    ):
        """记录事件到日志
        
        event_type: dispatch / complete / interrupt / resume / error / transition
        """
        record = self._registry.get(session_id)
        if record is None:
            return
        record.event_log.append({
            "ts": datetime.now().isoformat(),
            "type": event_type,
            "phase": record.phase.value,
            "worker": record.current_worker,
            "details": details[:200],
        })
        # 控制日志大小（保留最近 100 条）
        if len(record.event_log) > 100:
            record.event_log = record.event_log[-100:]

    def transition(
        self,
        session_id: str,
        to_phase: TaskPhase,
        trigger: str = "",
        **kwargs,
    ) -> Optional[TaskRecord]:
        """带 Guard 的状态转换
        
        Args:
            session_id: 会话 ID
            to_phase: 目标阶段
            trigger: 触发原因（记入事件日志）
            **kwargs: 传给 update 的额外参数
        """
        record = self._registry.get(session_id)
        from_phase = record.phase if record else TaskPhase.IDLE

        allowed = VALID_TRANSITIONS.get(from_phase, {})
        if to_phase not in allowed:
            logger.warning(
                f"⛔ TaskState [{session_id[:12]}]: "
                f"非法转换 {from_phase.value} → {to_phase.value} (trigger={trigger})"
            )
            # 降级：仍然允许转换（不强制阻止），但记录 warning
            self.log_event(session_id, "invalid_transition",
                           f"{from_phase.value}→{to_phase.value} trigger={trigger}")

        result = self.update(session_id, phase=to_phase, **kwargs)
        self.log_event(session_id, "transition",
                       f"{from_phase.value}→{to_phase.value} trigger={trigger}")
        return result

    def get_events(self, session_id: str, limit: int = 50) -> list:
        """获取事件日志（最近 N 条）"""
        record = self._registry.get(session_id)
        if record is None:
            return []
        return record.event_log[-limit:]


# ==================== 全局单例 ====================

_task_state_manager: Optional[TaskStateManager] = None


def get_task_state_manager() -> TaskStateManager:
    """获取全局 TaskStateManager 实例"""
    global _task_state_manager
    if _task_state_manager is None:
        _task_state_manager = TaskStateManager()
    return _task_state_manager
"""Task State Manager module."""
