"""sequential_thinking — 顺序思考工具（对齐 trae-agent sequential_thinking_tool）

将复杂推理拆解为显式、可修订、可分支的思考步骤。
适用于新书大纲、伏笔网络、多章冲突设计等复杂规划任务。

与 DeepSeek 原生 thinking（reasoning_content）的区别：
- 原生思考不可控、不落盘、不可修订
- 本工具每次调用是一个独立可审计的思考步骤，支持修订（is_revision）与分支（branch）

状态按会话隔离（contextvars，asyncio 任务隔离），不跨会话污染。
"""
import contextvars
from typing import Any, Dict, List, Optional

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType, ToolCategory,
    RiskLevel, ok, fail, ErrorCode,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ThinkingState:
    """会话级思考状态（每个 agent 任务独立）"""

    def __init__(self) -> None:
        self.thought_history: List[Dict[str, Any]] = []
        self.branches: Dict[str, List[Dict[str, Any]]] = {}


_thinking_ctx: "contextvars.ContextVar[Optional[ThinkingState]]" = contextvars.ContextVar(
    "sequential_thinking", default=None
)


def _get_state() -> ThinkingState:
    state = _thinking_ctx.get()
    if state is None:
        state = ThinkingState()
        _thinking_ctx.set(state)
    return state


def _validate(args: Dict[str, Any]) -> Dict[str, Any]:
    """校验并标准化思考数据（对齐 trae-agent _validate_thought_data）"""
    thought = args.get("thought")
    if not isinstance(thought, str) or not thought.strip():
        raise ValueError("thought 必须是字符串且不能为空")

    thought_number = args.get("thought_number")
    total_thoughts = args.get("total_thoughts", thought_number)
    next_needed = args.get("next_thought_needed", True)

    if not isinstance(thought_number, int) or thought_number < 1:
        raise ValueError("thought_number 必须是 ≥1 的整数")
    if not isinstance(total_thoughts, int) or total_thoughts < 1:
        raise ValueError("total_thoughts 必须是 ≥1 的整数")
    if not isinstance(next_needed, bool):
        raise ValueError("next_thought_needed 必须是布尔值")

    revises = args.get("revises_thought")
    if revises is not None and (not isinstance(revises, int) or revises < 1):
        raise ValueError("revises_thought 必须是 ≥1 的整数")
    branch_from = args.get("branch_from_thought")
    if branch_from is not None and (not isinstance(branch_from, int) or branch_from < 1):
        raise ValueError("branch_from_thought 必须是 ≥1 的整数")

    is_revision = args.get("is_revision")
    needs_more = args.get("needs_more_thoughts")
    return {
        "thought": thought,
        "thought_number": thought_number,
        "total_thoughts": total_thoughts,
        "next_thought_needed": bool(next_needed),
        "is_revision": bool(is_revision) if is_revision is not None else None,
        "revises_thought": revises,
        "branch_from_thought": branch_from,
        "branch_id": args.get("branch_id"),
        "needs_more_thoughts": bool(needs_more) if needs_more is not None else None,
    }


async def _thinking_fn(
    thought: str = "",
    next_thought_needed: bool = True,
    thought_number: int = 1,
    total_thoughts: int = 3,
    is_revision: bool = False,
    revises_thought: Optional[int] = None,
    branch_from_thought: Optional[int] = None,
    branch_id: str = "",
    needs_more_thoughts: bool = False,
) -> ToolResult:
    """记录一个顺序思考步骤"""
    args = {
        "thought": thought,
        "next_thought_needed": next_thought_needed,
        "thought_number": thought_number,
        "total_thoughts": total_thoughts,
        "is_revision": is_revision,
        "revises_thought": revises_thought,
        "branch_from_thought": branch_from_thought,
        "branch_id": branch_id,
        "needs_more_thoughts": needs_more_thoughts,
    }
    try:
        data = _validate(args)
    except ValueError as e:
        return fail(str(e), ErrorCode.INVALID_INPUT)

    state = _get_state()

    # 修正 total_thoughts：当前序号超过预估时自动上调
    if data["thought_number"] > data["total_thoughts"]:
        data["total_thoughts"] = data["thought_number"]

    state.thought_history.append(data)

    # 分支记录
    if data["branch_from_thought"] and data["branch_id"]:
        state.branches.setdefault(data["branch_id"], []).append(data)

    return ok(
        data={
            "thought_number": data["thought_number"],
            "total_thoughts": data["total_thoughts"],
            "next_thought_needed": data["next_thought_needed"],
            "thought_history_length": len(state.thought_history),
            "branches": list(state.branches.keys()),
        },
        message=(
            f"思考步骤 {data['thought_number']}/{data['total_thoughts']} 已记录"
            f"（本次会话累计 {len(state.thought_history)} 步）"
        ),
    )


sequential_thinking_tool = Tool(
    name="sequential_thinking",
    description=(
        "顺序思考工具：将复杂规划拆解为显式思考步骤，可修订、可分支。\n"
        "适用场景：新书大纲、伏笔网络设计、多章冲突设计、角色关系梳理等复杂任务。\n"
        "使用要点：\n"
        "1. 先给出总步数预估（total_thoughts），中途可调整（needs_more_thoughts）\n"
        "2. 思考偏离时可修订（is_revision=true + revises_thought=原步骤号）\n"
        "3. 思路分裂时可用分支（branch_from_thought + branch_id）\n"
        "4. 全部想清楚后 next_thought_needed=false，然后继续用其他工具执行\n"
        "注意：仅在复杂规划时使用；简单任务直接思考即可，无需调用本工具。"
    ),
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(name="thought", type=ParameterType.STRING,
                      description="当前的思考内容", required=True),
        ToolParameter(name="next_thought_needed", type=ParameterType.BOOLEAN,
                      description="是否还需要下一步思考（全部想清楚后为 false）", required=True),
        ToolParameter(name="thought_number", type=ParameterType.INTEGER,
                      description="当前思考步骤编号，从 1 开始", required=True),
        ToolParameter(name="total_thoughts", type=ParameterType.INTEGER,
                      description="预估总步数（可中途调整），默认等于当前编号", required=False),
        ToolParameter(name="is_revision", type=ParameterType.BOOLEAN,
                      description="是否修订之前的思考", required=False),
        ToolParameter(name="revises_thought", type=ParameterType.INTEGER,
                      description="被修订的思考步骤编号（is_revision=true 时）", required=False),
        ToolParameter(name="branch_from_thought", type=ParameterType.INTEGER,
                      description="分支起点思考编号", required=False),
        ToolParameter(name="branch_id", type=ParameterType.STRING,
                      description="分支标识（分支时用）", required=False),
        ToolParameter(name="needs_more_thoughts", type=ParameterType.BOOLEAN,
                      description="是否还需要更多思考（接近结束时意识到不足）", required=False),
    ],
    function=_thinking_fn,
)
