"""故事状态账本工具 — 长篇一致性引擎的读接口

只有一个工具：``read_story_state``。

以前这里还有个 ``update_story_state``，让 Agent 在写完一章后"主动记账"。
**它已被删除，不要加回来。** 账本是 L1 的投影（见 ``novel_services/data/story_state.py``
文件头那条不变量），派生数据被第二个写入方直接写，下一次重算就把作者的修改抹掉 ——
这正是"同一份事实存两处、中间没有对账"的老病，与图谱当年另存一份 KuzuDB 同一种。

模型想改的如果是**设定**，那该走世界圣经（那里是事实源，且派生条目不许写入）；
如果是**这一章发生了什么**，它写进正文就够了：正文落盘 → L1 重提 → 账本现算即对。
两条路都不需要"记账"这个动作。
"""

from typing import Any, Dict

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType, ToolCategory,
    ErrorCode, ok, fail,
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
    """读取故事状态账本（L1 的投影，现算）

    Args:
        limit: 时间线事件返回上限
    """
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

    try:
        state = story_state.get_state(project_path)
        # 时间线太长时截断。get_state 给的是副本，改嵌套字段前要先拷一层，
        # 否则改的是缓存里那份 —— 那又是一处"第二份真相"
        if limit and limit > 0:
            state = dict(state)
            state["timeline"] = list(state["timeline"])[-limit:]

        # 投影只看得见已有 L1 的章节：缺口必须自己说出口，
        # 不能让模型把"账里没有"读成"书里没有"
        gap_note = _coverage_note(project_path, state)

        summary = _state_summary(state, project_path)
        return ok(
            data=state,
            message=f"📒 故事状态账本已读取（由 L1 现算）\n{summary}{gap_note}",
        )
    except Exception as e:
        logger.error(f"读取账本失败: {e}")
        return fail(f"读取账本失败: {e}")


def _coverage_note(project_path, state: Dict[str, Any]) -> str:
    """账本与正文之间的**两个方向**的差 —— 两个都是缺口，各说一句各的话。

    以前这一格只有 `live - folded` 一个方向（"正文已有、没进账"），
    于是另一个方向 `folded - live`（盘上有索引、书里没这一章）结构上不可能被报出来，
    而它恰好是删章没清 L1 时唯一的事实来源。作者真书上的活标本：`index_status` 报
    「1/1 全部可用，无缺口」的同时，账本里挂着已删第 7 章的 7 条事件
    （`docs/impact-surface.md` §三）。
    """
    lines: list[str] = []

    try:
        from app.novel_services import chapter_utils

        live = {ch.chapter_no for ch in chapter_utils.list_chapters(project_path)}
    except Exception:  # noqa: BLE001
        live = set()
    folded = {c for c in (state.get("computed_from_chapters") or []) if isinstance(c, int)}

    if live:
        # 只报"这一章还在书里、却没进账"的：那一章是还没提取，不是没有内容
        missing = sorted(live - folded)
        if missing:
            shown = "、".join(str(c) for c in missing[:10])
            more = f" 等 {len(missing)} 章" if len(missing) > 10 else ""
            lines.append(
                f"\n⚠️ 账本里没有这些章的编号：{shown}{more}。"
                "多半是还没提取过（不是没有内容），先用 index_status 看缺口、"
                "按需 extract_chapter_l1 补齐，再据此判断剧情。"
            )

    orphans = [c for c in (state.get("orphan_l1_chapters") or []) if isinstance(c, int)]
    if orphans:
        from app.services.chapter.chapter_identity import format_id

        shown = "、".join(format_id(c) for c in orphans[:10])
        more = f" 等 {len(orphans)} 个" if len(orphans) > 10 else ""
        lines.append(
            f"\n👻 盘上这些章还有索引，但书里已经没有这一章了：{shown}{more}。"
            "它们的剧情**已经被排除在本账之外**（不是这一章没写，是它被删了没清干净）。"
            "据此判断剧情时不要把它们当事实；要对作者说明就说「索引残留」，"
            "不要说「这本书里没有这些情节」——那些情节是写过又删掉的。"
        )
    return "".join(lines)


read_story_state_tool = Tool(
    name="read_story_state",
    description=(
        "读取作品的故事状态账本：角色/地点/物品/势力现状、时间线事件、未回收伏笔。"
        "在创作新章节前调用，确保新内容与已有设定、伏笔不矛盾。"
        "账本由章节索引（L1）现算，不是另一份存储 —— 正文写进盘、索引跟上，账本就是对的，"
        "没有也不需要「记账」这一步。返回 JSON 数据 + 可读摘要。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="时间线事件返回上限，默认 500", required=False),
    ],
    function=_read_story_state_fn,
)
