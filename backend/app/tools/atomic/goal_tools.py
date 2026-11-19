"""目标工具 — 跨轮任务目标（对齐 DeepSeek Harness goal 工具）

Agent 复杂任务闭环：
1. create_goal(title, description) → 开局明确跨轮目标（自动 pause 旧目标）
2. 逐轮推进，update_goal(progress=..., note=...) 汇报进度
3. 完成 → update_goal(status="completed") 收尾

目标以 goal/change 事件形式随会话事件流持久化，跨轮/重启后 fold 恢复。
"""

from typing import Optional

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)
from app.langgraph_agent.goal import (
    create_goal as _create_goal,
    get_active_goal,
    goal_snapshot,
    goal_to_prompt,
    record_goal_change,
    GoalOp,
    GoalStatus,
)


def _event_log():
    from app.langgraph_agent.event_log import get_current_event_log

    return get_current_event_log()


# ==================== read_goal ====================

async def _read_goal_fn() -> ToolResult:
    goal = get_active_goal(_event_log())
    if goal is None:
        return ok(
            data=None,
            message="当前无进行中的目标。若本任务是复杂/多步骤任务，请先调用 create_goal 明确目标。",
        )
    return ok(data=goal.to_dict(), message=f"🎯 当前目标\n{goal_to_prompt(goal)}")


read_goal_tool = Tool(
    name="read_goal",
    description=(
        "读取当前进行中的目标（跨轮任务意图）及其进度。复杂/多步骤任务开局先 "
        "create_goal，之后每轮可 read_goal 确认目标未漂移。无进行中目标时返回提示。"
    ),
    category=ToolCategory.READ,
    parameters=[],
    function=_read_goal_fn,
)


# ==================== create_goal ====================

async def _create_goal_fn(title: str, description: str = "") -> ToolResult:
    if not title or not title.strip():
        return fail("title 为必填", ErrorCode.INVALID_INPUT)
    goal = _create_goal(_event_log(), title.strip(), (description or "").strip())
    return ok(data=goal.to_dict(), message=f"🎯 目标已创建（{goal.goal_id}）：{goal.title}")


create_goal_tool = Tool(
    name="create_goal",
    description=(
        "创建新的跨轮目标。用于复杂/多步骤任务（如'写三章大纲''重构前三章'）："
        "开局调用明确目标，使目标跨轮持续生效，避免对话中途目标漂移。"
        "已有进行中目标会自动转为暂停。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="title", type=ParameterType.STRING,
            description="目标标题（一句话，如'完成三章大纲'）", required=True,
        ),
        ToolParameter(
            name="description", type=ParameterType.STRING,
            description="目标详细说明（验收标准/关键约束）", required=False,
        ),
    ],
    function=_create_goal_fn,
)


# ==================== update_goal ====================

async def _update_goal_fn(
    progress: Optional[int] = None,
    status: Optional[str] = None,
    note: str = "",
) -> ToolResult:
    log = _event_log()
    goal = get_active_goal(log)
    if goal is None:
        return fail("当前无进行中目标，请先调用 create_goal", ErrorCode.NOT_FOUND)
    if status and status not in (
        GoalStatus.ACTIVE,
        GoalStatus.PAUSED,
        GoalStatus.COMPLETED,
        GoalStatus.BLOCKED,
    ):
        return fail(f"非法状态: {status}", ErrorCode.INVALID_INPUT)

    fields = {}
    if progress is not None:
        try:
            progress_int = int(progress)
        except (TypeError, ValueError):
            return fail("progress 必须是整数", ErrorCode.INVALID_INPUT)
        if not (0 <= progress_int <= 100):
            return fail("progress 必须在 0-100 之间", ErrorCode.INVALID_INPUT)
        fields["progress"] = progress_int
    if status:
        fields["status"] = status
    if note:
        fields["note"] = note
    if not fields:
        return fail("至少提供 progress/status/note 之一", ErrorCode.INVALID_INPUT)

    # 事件自带完整快照（改动覆盖在快照之上）：只写增量会让实时那一路折出一张
    # 没有标题的目标卡，刷新之后才有。理由见 goal.goal_snapshot。
    record_goal_change(
        log, GoalOp.UPDATE, goal.goal_id, **{**goal_snapshot(goal), **fields}
    )
    updated = get_active_goal(log)
    return ok(
        data=updated.to_dict() if updated else None,
        message=f"🎯 目标已更新\n{goal_to_prompt(updated) if updated else ''}",
    )


update_goal_tool = Tool(
    name="update_goal",
    description=(
        "更新当前进行中目标的进度/状态。progress 为 0-100 的整数；status 可选 "
        "active/paused/completed/blocked。任务完成时 status=completed 收尾；"
        "遇到阻塞时 status=blocked 并附 note 说明原因。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="progress", type=ParameterType.INTEGER,
            description="完成进度 0-100", required=False,
        ),
        ToolParameter(
            name="status", type=ParameterType.STRING,
            description="目标状态", required=False,
            enum=["active", "paused", "completed", "blocked"],
        ),
        ToolParameter(
            name="note", type=ParameterType.STRING,
            description="进度/状态备注（做了什么、遇到什么阻塞）", required=False,
        ),
    ],
    function=_update_goal_fn,
)
