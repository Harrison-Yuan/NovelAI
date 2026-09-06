"""Goal 系统 — 跨轮目标（对齐 DeepSeek Harness 的 goal 设计）

目标以「事件」形式存在：每次变更追加一条 goal/change 事件到会话事件流，
当前目标 = fold 事件流派生（纯函数，无独立可变状态）。

对齐 harness packages/goal：
- fold_goals(events)：从 goal/change 事件 fold 出全部 goal（纯函数、确定性）
- record_goal_change → 事件流追加（唯一写入方）
- 单 active 约束：创建新目标时，旧的 active 目标自动置为 paused

使用方式：
    record_goal_change(event_log, "create", goal_id, title=..., description=...)
    goal = get_active_goal(event_log)   # fold 派生，无状态
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger
from app.langgraph_agent.event_log import EventType

logger = get_logger(__name__)


class GoalOp:
    """goal/change 事件操作类型"""

    CREATE = "create"
    UPDATE = "update"
    PAUSE = "pause"
    RESUME = "resume"
    COMPLETE = "complete"
    BLOCK = "block"


class GoalStatus:
    """目标状态"""

    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    BLOCKED = "blocked"


@dataclass
class Goal:
    """目标（跨轮持续生效的任务意图）

    - status: active（进行中，注入上下文）/ paused / completed / blocked
    - progress: 0-100
    - rounds_started: 已推进的工具轮次（供 LLM 评估进展）
    """

    goal_id: str
    title: str = ""
    description: str = ""
    status: str = GoalStatus.ACTIVE
    progress: int = 0
    rounds_started: int = 0
    created_at: str = ""
    updated_at: str = ""
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal_id": self.goal_id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "progress": self.progress,
            "rounds_started": self.rounds_started,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Goal":
        return cls(
            goal_id=d.get("goal_id", ""),
            title=d.get("title", ""),
            description=d.get("description", ""),
            status=d.get("status", GoalStatus.ACTIVE),
            progress=int(d.get("progress", 0) or 0),
            rounds_started=int(d.get("rounds_started", 0) or 0),
            created_at=d.get("created_at", ""),
            updated_at=d.get("updated_at", ""),
            note=d.get("note", ""),
        )


def _new_goal_id() -> str:
    import uuid

    return f"goal_{uuid.uuid4().hex[:12]}"


#: 一条 goal/change 事件应当自带的完整快照（不含 goal_id / 时间戳，那些由写入方补）
_SNAPSHOT_KEYS = ("title", "description", "status", "progress", "note", "rounds_started")


def goal_snapshot(goal: Goal) -> Dict[str, Any]:
    """把目标当前的全部可见字段摊成一份快照。

    为什么要**每条事件都带全量**而不是只带改动的那几个字段：投影是增量消费的
    （SSE 那一份 Projector 从本次运行开始折，看不见上一轮的目标卡）。只写增量时，
    "第 2 轮 update_goal(progress=50)" 在实时那一路会折出一张**没有标题**的目标卡，
    刷新之后才有 —— 正是本次重构要消灭的 P12 形状。
    事件流仍是唯一事实源，变的只是每条事件把自己说完整。
    """
    return {key: getattr(goal, key) for key in _SNAPSHOT_KEYS}


# ═══════════════════════════════════════════════════════════════════
# 写入（唯一入口：追加 goal/change 事件）
# ═══════════════════════════════════════════════════════════════════


def record_goal_change(
    event_log: Any,
    op: str,
    goal_id: str,
    **fields: Any,
) -> Optional[int]:
    """记录目标变更事件（追加到会话事件流）

    Args:
        event_log: SessionEventLog（None 时静默跳过）
        op:        GoalOp.CREATE/UPDATE/PAUSE/RESUME/COMPLETE/BLOCK
        goal_id:   目标 ID
        **fields:  目标状态快照（title/description/status/progress/note 等）

    Returns:
        事件 seq（无事件流时为 None）
    """
    if event_log is None:
        return None
    try:
        seq = event_log.record_goal_change(op, goal_id, **fields)
        _broadcast_goal_change(op, goal_id, **fields)
        return seq
    except Exception as e:
        logger.warning(f"记录目标变更失败: {e}")
        return None


def _broadcast_goal_change(op: str, goal_id: str, **fields: Any) -> None:
    """goal/change 事件广播（fire-and-forget，不影响事件流写入）

    事件流是目标的事实源（fold 派生）；广播是副作用通知（供日志/UI/策略监听）。
    """
    try:
        import asyncio

        from app.events.bus import get_event_bus

        loop = asyncio.get_running_loop()
        loop.create_task(
            get_event_bus().emit(
                "goal/change", op=op, goal_id=goal_id, **fields
            )
        )
    except RuntimeError:
        pass  # 无运行 loop（后台线程/测试）：事件流已记录，广播可跳过
    except Exception as e:  # noqa: BLE001
        logger.debug(f"goal/change 广播失败: {e}")


def create_goal(
    event_log: Any,
    title: str,
    description: str = "",
    goal_id: Optional[str] = None,
) -> Goal:
    """创建目标（若存在 active 目标则自动置为 paused，单 active 约束）"""
    gid = goal_id or _new_goal_id()
    record_goal_change(
        event_log,
        GoalOp.CREATE,
        gid,
        title=title,
        description=description,
        progress=0,
        status=GoalStatus.ACTIVE,
        note="",
        rounds_started=0,
    )
    return Goal(
        goal_id=gid,
        title=title,
        description=description,
        status=GoalStatus.ACTIVE,
    )


# ═══════════════════════════════════════════════════════════════════
# 派生（纯函数 fold，无状态）
# ═══════════════════════════════════════════════════════════════════


def apply_goal_event(goals: Dict[str, Goal], e: Dict[str, Any]) -> None:
    """把一条 goal/change 事件 fold 到 goals 映射（确定性状态演化）"""
    if e.get("type") != EventType.GOAL_CHANGE:
        return
    d = e.get("data", {}) or {}
    op = d.get("op")
    goal_id = d.get("goal_id")
    if not op or not goal_id:
        return
    now = e.get("ts", "")
    goal = goals.get(goal_id)

    if op == GoalOp.CREATE:
        if goal is None:
            # 新目标：旧的 active 目标自动置为 paused（单 active 约束）
            for g in goals.values():
                if g.status == GoalStatus.ACTIVE:
                    g.status = GoalStatus.PAUSED
            goal = Goal(
                goal_id=goal_id,
                title=d.get("title", ""),
                description=d.get("description", ""),
                status=GoalStatus.ACTIVE,
                progress=int(d.get("progress", 0) or 0),
                created_at=now,
                updated_at=now,
            )
            goals[goal_id] = goal
        else:
            goal.status = GoalStatus.ACTIVE
            if d.get("title"):
                goal.title = d["title"]
            if d.get("description"):
                goal.description = d["description"]
            goal.updated_at = now
    elif op == GoalOp.UPDATE:
        if goal is None:
            goal = Goal(goal_id=goal_id, created_at=now, updated_at=now)
            goals[goal_id] = goal
        if d.get("title"):
            goal.title = d["title"]
        if d.get("description"):
            goal.description = d["description"]
        if d.get("status"):
            goal.status = d["status"]
        if d.get("progress") is not None:
            try:
                goal.progress = max(0, min(100, int(d["progress"] or 0)))
            except (TypeError, ValueError):
                pass
        if d.get("rounds_started") is not None:
            try:
                goal.rounds_started = int(d["rounds_started"] or 0)
            except (TypeError, ValueError):
                pass
        if d.get("note"):
            goal.note = d["note"]
        goal.updated_at = now
    elif op == GoalOp.PAUSE and goal is not None:
        goal.status = GoalStatus.PAUSED
        goal.updated_at = now
    elif op == GoalOp.RESUME and goal is not None:
        goal.status = GoalStatus.ACTIVE
        goal.updated_at = now
    elif op == GoalOp.COMPLETE and goal is not None:
        goal.status = GoalStatus.COMPLETED
        goal.progress = 100
        goal.updated_at = now
    elif op == GoalOp.BLOCK and goal is not None:
        goal.status = GoalStatus.BLOCKED
        goal.updated_at = now


def fold_goals(events: List[Dict[str, Any]]) -> Dict[str, Goal]:
    """纯函数：从事件流 fold 出全部 goal（按事件顺序，结果确定）"""
    goals: Dict[str, Goal] = {}
    for e in events:
        apply_goal_event(goals, e)
    return goals


def get_active_goal(event_log: Any) -> Optional[Goal]:
    """从会话事件流派生当前 active goal（无则 None）"""
    if event_log is None:
        return None
    try:
        events = list(event_log.iter_events())
    except Exception as e:
        logger.debug(f"派生目标失败: {e}")
        return None
    for g in fold_goals(events).values():
        if g.status == GoalStatus.ACTIVE:
            return g
    return None


def get_goals(event_log: Any) -> List[Goal]:
    """从会话事件流派生全部目标（按创建序）"""
    if event_log is None:
        return []
    try:
        events = list(event_log.iter_events())
    except Exception as e:
        logger.debug(f"派生目标列表失败: {e}")
        return []
    return list(fold_goals(events).values())


# ═══════════════════════════════════════════════════════════════════
# 渲染
# ═══════════════════════════════════════════════════════════════════


def goal_to_prompt(goal: Goal) -> str:
    """将目标渲染为注入上下文的文本（供 agent_node 追加到动态上下文）"""
    lines = [f"- 目标: {goal.title or goal.goal_id}"]
    if goal.description:
        lines.append(f"- 说明: {goal.description}")
    if goal.progress > 0:
        lines.append(f"- 进度: {goal.progress}%")
    if goal.rounds_started > 0:
        lines.append(f"- 已推进轮次: {goal.rounds_started}")
    if goal.note:
        lines.append(f"- 备注: {goal.note}")
    return "\n".join(lines)
