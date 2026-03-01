"""
Task State Manager - 任务状态只读视图

🔥 重构：从内存注册表改造为 Checkpoint 只读视图

核心变化：
1. 不再维护独立的内存状态（避免数据不同步）
2. 所有状态从 AgentState.core 读取（唯一真相源）
3. update/set_* 方法改为直接更新 checkpoint
4. get 方法从 checkpoint 读取最新状态

设计原则：
- AgentState.core 是唯一真相源
- TaskStateManager 只是便捷的读取接口
- 状态更新通过 LangGraph 节点完成
- 前端 poll 时从 checkpoint 获取最新状态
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
    "LoreKeeper": "gathering_context",
    "Ghostwriter": "generating_draft",    # 默认，细纲模式由调用方覆盖
    "Architect": "designing",
    "Polisher": "polishing",
}


@dataclass
class TaskRecord:
    """单个 session 的任务记录（从 checkpoint 读取）"""
    session_id: str
    phase: TaskPhase = TaskPhase.IDLE
    current_worker: Optional[str] = None
    progress: int = 0                # 0-100
    awaiting_input: bool = False     # True = graph 已 interrupt，等待用户
    phase_intent: str = ""           # 前瞻性："下一步做什么"
    phase_summary: str = ""          # 累积性："已完成什么"
    scenario: Optional[str] = None   # 场景类型
    chapter_id: Optional[str] = None # 当前章节ID
    error_message: str = ""          # 错误信息
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "phase": self.phase.value,
            "current_worker": self.current_worker,
            "progress": self.progress,
            "awaiting_input": self.awaiting_input,
            "scenario": self.scenario,
            "chapter_id": self.chapter_id,
            "error_message": self.error_message,
            "phase_intent": self.phase_intent,
            "phase_summary": self.phase_summary,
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
    任务状态只读视图（从 Checkpoint 读取）

    🔥 重构：不再维护独立的内存状态
    - get(): 从 checkpoint 读取 AgentState.core
    - update(): 通过 LangGraph 节点更新 checkpoint
    - 前端 poll 时获取最新状态

    用法::

        from app.langgraph_agent.task_state_manager import get_task_state_manager

        mgr = get_task_state_manager()
        record = await mgr.get("session-123")  # 从 checkpoint 读取
        await mgr.update("session-123", phase=TaskPhase.GENERATING_OUTLINE, progress=30)
    """

    def __init__(self):
        self._lock = asyncio.Lock()

    async def _get_checkpoint_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """从 checkpoint 读取最新状态"""
        try:
            from app.langgraph_agent.graph import get_checkpointer
            checkpointer = await get_checkpointer()
            
            # 构造 thread_id
            config = {"configurable": {"thread_id": session_id}}
            
            # 获取最新 checkpoint
            checkpoint_tuple = await checkpointer.aget_tuple(config)
            if checkpoint_tuple is None:
                return None
            
            checkpoint = checkpoint_tuple.checkpoint
            if checkpoint is None or "channel_values" not in checkpoint:
                return None
            
            # 提取 AgentState
            channel_values = checkpoint["channel_values"]
            return channel_values.get("core")
        except Exception as e:
            logger.error(f"❌ 读取 checkpoint 失败 [{session_id[:12]}]: {e}")
            return None

    async def get(self, session_id: str) -> Optional[TaskRecord]:
        """从 checkpoint 获取任务记录"""
        core = await self._get_checkpoint_state(session_id)
        if core is None:
            return None
        
        # 从 core 构造 TaskRecord
        phase_str = core.get("current_phase", "idle")
        try:
            phase = TaskPhase(phase_str)
        except ValueError:
            phase = TaskPhase.IDLE
        
        return TaskRecord(
            session_id=session_id,
            phase=phase,
            current_worker=core.get("current_worker"),
            progress=core.get("progress_percent", 0),
            awaiting_input=core.get("awaiting_input", False),
            phase_intent=core.get("phase_intent", ""),
            phase_summary=core.get("phase_summary", ""),
            scenario=core.get("scenario"),
            chapter_id=core.get("chapter_id"),
            error_message=core.get("error", ""),
            updated_at=datetime.now().isoformat(),
        )

    async def get_dict(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取任务记录的字典形式"""
        record = await self.get(session_id)
        return record.to_dict() if record else None

    async def update(
        self,
        session_id: str,
        phase: Optional[TaskPhase] = None,
        current_worker: Optional[str] = None,
        progress: Optional[int] = None,
        scenario: Optional[str] = None,
        chapter_id: Optional[str] = None,
        error_message: Optional[str] = None,
        phase_intent: Optional[str] = None,
        phase_summary: Optional[str] = None,
    ) -> TaskRecord:
        """
        更新任务状态（通过 checkpoint）
        
        注意：这个方法会直接修改 checkpoint，应该只在 LangGraph 节点内部调用
        外部调用应该通过 graph.update_state() 或在节点中返回更新
        """
        async with self._lock:
            try:
                from app.langgraph_agent.graph import get_checkpointer
                checkpointer = await get_checkpointer()
                
                config = {"configurable": {"thread_id": session_id}}
                
                # 读取当前状态
                checkpoint_tuple = await checkpointer.aget_tuple(config)
                if checkpoint_tuple is None:
                    logger.warning(f"⚠️ Checkpoint 不存在 [{session_id[:12]}]，无法更新")
                    # 返回默认记录
                    return TaskRecord(session_id=session_id)
                
                checkpoint = checkpoint_tuple.checkpoint
                channel_values = checkpoint.get("channel_values", {})
                core = channel_values.get("core", {})
                
                # 更新字段
                if phase is not None:
                    core["current_phase"] = phase.value
                if current_worker is not None:
                    core["current_worker"] = current_worker
                    # 自动推断 phase（如果调用方没有显式指定）
                    if phase is None and current_worker in WORKER_PHASE_MAP:
                        core["current_phase"] = WORKER_PHASE_MAP[current_worker]
                if progress is not None:
                    core["progress_percent"] = min(max(progress, 0), 100)
                if scenario is not None:
                    core["scenario"] = scenario
                if chapter_id is not None:
                    core["chapter_id"] = chapter_id
                if error_message is not None:
                    core["error"] = error_message
                    core["current_phase"] = TaskPhase.ERROR.value
                if phase_intent is not None:
                    core["phase_intent"] = phase_intent
                if phase_summary is not None:
                    core["phase_summary"] = phase_summary
                
                core["awaiting_input"] = False
                
                # 写回 checkpoint
                channel_values["core"] = core
                checkpoint["channel_values"] = channel_values
                
                # 保存 checkpoint
                await checkpointer.aput(
                    config,
                    checkpoint,
                    {"source": "update", "step": -1, "writes": {}},
                    checkpoint_tuple.checkpoint_id
                )
                
                logger.debug(
                    f"📋 TaskState 更新 [{session_id[:12]}]: "
                    f"phase={core.get('current_phase')}, worker={core.get('current_worker')}, "
                    f"progress={core.get('progress_percent')}%"
                )
                
                # 返回更新后的记录
                return await self.get(session_id)
            except Exception as e:
                logger.error(f"❌ 更新 checkpoint 失败 [{session_id[:12]}]: {e}", exc_info=True)
                return TaskRecord(session_id=session_id)

    async def set_awaiting(self, session_id: str, phase: TaskPhase) -> TaskRecord:
        """标记任务正在等待用户输入（interrupt 暂停）"""
        async with self._lock:
            try:
                from app.langgraph_agent.graph import get_checkpointer
                checkpointer = await get_checkpointer()
                
                config = {"configurable": {"thread_id": session_id}}
                checkpoint_tuple = await checkpointer.aget_tuple(config)
                if checkpoint_tuple is None:
                    return TaskRecord(session_id=session_id)
                
                checkpoint = checkpoint_tuple.checkpoint
                channel_values = checkpoint.get("channel_values", {})
                core = channel_values.get("core", {})
                
                core["current_phase"] = phase.value
                core["awaiting_input"] = True
                core["progress_percent"] = min(core.get("progress_percent", 0), 95)
                
                channel_values["core"] = core
                checkpoint["channel_values"] = channel_values
                
                await checkpointer.aput(
                    config,
                    checkpoint,
                    {"source": "update", "step": -1, "writes": {}},
                    checkpoint_tuple.checkpoint_id
                )
                
                logger.info(
                    f"⏸️ TaskState 等待输入 [{session_id[:12]}]: phase={phase.value}"
                )
                
                return await self.get(session_id)
            except Exception as e:
                logger.error(f"❌ set_awaiting 失败: {e}", exc_info=True)
                return TaskRecord(session_id=session_id)

    async def set_resumed(self, session_id: str) -> TaskRecord:
        """标记任务已从中断恢复"""
        async with self._lock:
            try:
                from app.langgraph_agent.graph import get_checkpointer
                checkpointer = await get_checkpointer()
                
                config = {"configurable": {"thread_id": session_id}}
                checkpoint_tuple = await checkpointer.aget_tuple(config)
                if checkpoint_tuple is None:
                    return TaskRecord(session_id=session_id)
                
                checkpoint = checkpoint_tuple.checkpoint
                channel_values = checkpoint.get("channel_values", {})
                core = channel_values.get("core", {})
                
                core["awaiting_input"] = False
                
                channel_values["core"] = core
                checkpoint["channel_values"] = channel_values
                
                await checkpointer.aput(
                    config,
                    checkpoint,
                    {"source": "update", "step": -1, "writes": {}},
                    checkpoint_tuple.checkpoint_id
                )
                
                logger.info(
                    f"▶️ TaskState 恢复执行 [{session_id[:12]}]: phase={core.get('current_phase')}"
                )
                
                return await self.get(session_id)
            except Exception as e:
                logger.error(f"❌ set_resumed 失败: {e}", exc_info=True)
                return TaskRecord(session_id=session_id)

    async def set_completed(self, session_id: str) -> TaskRecord:
        """标记任务完成"""
        return await self.update(session_id, phase=TaskPhase.COMPLETED, progress=100)

    async def set_error(self, session_id: str, error: str) -> TaskRecord:
        """标记任务失败"""
        return await self.update(session_id, error_message=error)

    async def list_active(self) -> list:
        """
        列出所有活跃任务
        
        注意：这个方法需要遍历所有 checkpoint，性能较差
        建议只在管理后台使用
        """
        # TODO: 实现遍历所有 checkpoint 的逻辑
        logger.warning("⚠️ list_active() 暂未实现（需要遍历所有 checkpoint）")
        return []


# ==================== 全局单例 ====================

_task_state_manager: Optional[TaskStateManager] = None


def get_task_state_manager() -> TaskStateManager:
    """获取全局 TaskStateManager 实例"""
    global _task_state_manager
    if _task_state_manager is None:
        _task_state_manager = TaskStateManager()
    return _task_state_manager
"""Task State Manager module."""
