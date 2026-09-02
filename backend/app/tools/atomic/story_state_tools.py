"""故事状态账本工具 — 长篇一致性引擎的"账本"接口

Agent 创作闭环：
1. read_story_state   → 创作新内容前读取账本（角色/地点/伏笔现状，保证不矛盾）
2. update_story_state → 每章完成后主动记账（提交本章实体变化/事件/伏笔）
章节写入后系统也会自动记账（见 story_state.auto_update_from_chapter）。
"""

from typing import Any, Dict, Optional

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType, ToolCategory,
    RiskLevel, ErrorCode, ok, fail,
)
from app.tools.atomic.file_tools import _get_project_path
from app.novel_services.data import story_state
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _state_summary(state: Dict[str, Any], project_path) -> str:
    """账本人类可读摘要（供 LLM 快速判断）"""
    lines = [f"当前章节: {story_state.chapter_label(project_path, state.get('last_chapter'))}"]
    for key, label in [
        ("characters", "角色"),
        ("locations", "地点"),
        ("items", "物品"),
        ("organizations", "势力"),
    ]:
        items = state.get(key, [])
        if items:
            names = "、".join(e["name"] for e in items[:30])
            lines.append(f"{label}({len(items)}): {names}")
        else:
            lines.append(f"{label}: (无)")
    open_fs = [
        f for f in state.get("foreshadowing", []) if f.get("status") != "resolved"
    ]
    if open_fs:
        lines.append(f"未回收伏笔({len(open_fs)}): " + "；".join(f["description"] for f in open_fs[:10]))
    events = state.get("timeline", [])
    if events:
        lines.append("最近事件:")
        for ev in events[-5:]:
            where = story_state.chapter_label(project_path, ev.get("chapter"))
            lines.append(f"  • [{where}] {ev['summary']}")
    return "\n".join(lines)


# ==================== read_story_state ====================

async def _read_story_state_fn(limit: int = 500) -> ToolResult:
    """读取故事状态账本

    Args:
        limit: 时间线事件返回上限
    """
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

    try:
        state = story_state.load_state(project_path)
        # 时间线太长时截断
        if limit and limit > 0:
            state = dict(state)
            state["timeline"] = state["timeline"][-limit:]

        summary = _state_summary(state, project_path)
        return ok(
            data=state,
            message=f"📒 故事状态账本已读取\n{summary}",
        )
    except Exception as e:
        logger.error(f"读取账本失败: {e}")
        return fail(f"读取账本失败: {e}")


read_story_state_tool = Tool(
    name="read_story_state",
    description=(
        "读取作品的故事状态账本：角色/地点/物品/势力现状、时间线事件、未回收伏笔。"
        "在创作新章节前调用，确保新内容与已有设定、伏笔不矛盾。"
        "返回 JSON 数据 + 可读摘要。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="时间线事件返回上限，默认 500", required=False),
    ],
    function=_read_story_state_fn,
)


# ==================== update_story_state ====================

async def _update_story_state_fn(updates: Optional[Dict[str, Any]] = None) -> ToolResult:
    """提交一章的状态变化并合并进账本

    Args:
        updates: {
            "chapter_no": 本章不可变编号（可省略，省略时记到账本记录的最新章节上）,
            "characters": [{"name","aliases","status","action":"new|update|remove"}],
            "locations":  [{"name","status","action"}],
            "items":      [{"name","status","action"}],
            "organizations": [{"name","status","action"}],
            "events":     [{"summary","entities":[...]}],
            "foreshadowing": [{"description","status":"planted|open|resolved"}],
        }
    """
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

    if not updates:
        return fail("updates 参数为必需（提交本章提取的状态变化）", ErrorCode.INVALID_INPUT)

    # 章节编号：优先取 updates.chapter_no，否则用账本最后章节。
    # 这里不收文件名也不收"第N章"这类自由文本——那正是账本里长出第二种章节身份的方式。
    chapter_no = story_state.to_chapter_no(updates.pop("chapter_no", None))
    if chapter_no is None:
        chapter_no = story_state.to_chapter_no(
            story_state.load_state(project_path).get("last_chapter")
        )
    if chapter_no is None:
        return fail(
            "updates.chapter_no 必填：账本还没有任何章节记录，无法推断这批变化属于哪一章",
            ErrorCode.INVALID_INPUT,
        )

    try:
        stats = story_state.merge_updates(project_path, chapter_no, updates)
        msg = (
            f"📒 账本已更新（{story_state.chapter_label(project_path, chapter_no)}）: "
            f"新增 {stats['added']} · 更新 {stats['updated']} · 删除 {stats['removed']} · "
            f"事件 {stats['events']} · 伏笔 {stats['foreshadowing']}"
        )
        if sum(stats.values()) == 0:
            msg += "\n   未检测到变化。若本章确无新事实，这是正常的；"
        return ok(data=stats, message=msg)
    except Exception as e:
        logger.error(f"合并账本失败: {e}")
        return fail(f"合并账本失败: {e}")


update_story_state_tool = Tool(
    name="update_story_state",
    description=(
        "提交本章的故事状态变化并合并进账本（自动记账之外，Agent 主动记账的通道）。"
        "在本章写作完成后调用：提交本提出场角色及其状态变化、新地点/物品/势力、"
        "关键事件、新埋设或回收的伏笔。实体按 name 去重（存在则更新状态，不存在则新增）。"
        "events 每项须带一句话 summary；foreshadowing 的 planted 会新增记录，"
        "resolved 会匹配已埋设的伏笔并标记回收。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(
            name="updates", type=ParameterType.OBJECT,
            description=(
                "状态变化对象: "
                "{chapter_no:int, characters:[{name,aliases,status,action}], locations:[{name,status,action}], "
                "items:[{name,status,action}], organizations:[{name,status,action}], "
                "events:[{summary,entities}], foreshadowing:[{description,status}]}"
                "。chapter_no 是章节的不可变编号（read_chapters/章节列表里的 chapter_no），"
                "不是文件名，也不是「第几章」的显示位置；省略则记到账本当前章节上。"
            ),
            required=True,
        ),
    ],
    function=_update_story_state_fn,
)
