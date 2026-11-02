"""作者资产的**条目级写入口** —— agent 改角色 / 矛盾 / 伏笔 / 设定的唯一一条路。

为什么要有这个工具（不是"再加一个领域工具"那么轻）：
第 0 刀之前，agent 手上只有 `write_file` / `edit_file` / `json_edit` 三条通用路子，
它们不认识 schema ⇒ 模型只能**自己编一套 JSON 形状**，编完自己读不回来。
`ARCHITECTURE.md` N34 记的正是这一格的后果：`he_wants` / `reveal_ladder` 这些键
全仓只命中一份测试的 fixture，而作者书上那份大纲因此 12 处读不懂。
这个工具把 schema 端给模型，并把作者定形的「只补空格」装在同一条路上。

⚠️ 判据不住这里。"什么算空、哪一格能补、谁能删"全部住
`services/world_bible/fill.py`（唯一产地，契约 40）—— 这一层只做参数形状、
落盘通路、事件埋点，和把结果说回人话。

三道防线一条都不自己实现：落盘走 `WorldBible.save_module`，于是
**读不懂 409**、**陈旧副本 409**、**覆盖前落基线**（origin 报 agent，不冒充作者点保存）
全都自动生效；埋点走 `note_nonchapter_write`，于是作者界面那张改动卡看得见这一次。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.core.logging_config import get_logger
from app.services.world_bible.assets import ASSET_LABELS, ORIGIN_AGENT_WRITE
from app.services.world_bible.fill import (
    WRITABLE_MODULES, EntryEditError, apply_entry_edit, entry_collections,
)
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)

logger = get_logger(__name__)

#: 大纲那一格**不在**这个枚举里（作者定形：卷只作为作者维护的概念、代码不维护，
#: 而 `Outline.volumes` 与三层树要整格退出）。先给要拆的形状开写入口 = 把它固化。
_ACTIONS = ("create", "fill", "delete")

_HINT = (
    "\n（只补空格这条判据不许绕：想改作者填过的字段，请把这些字段从这次调用里去掉，"
    "并告诉作者哪几格他已经填过、需要他自己改。）"
)


def _current_project_path():
    from app.langgraph_agent.run_context import current_project_path

    return current_project_path()


def _coerce_entries(entries: Any) -> List[Dict[str, Any]]:
    """参数形状收口。模型经常把数组写成 JSON 字符串 —— 那不该变成一次失败调用。"""
    if isinstance(entries, str):
        text = entries.strip()
        if not text:
            return []
        try:
            entries = json.loads(text)
        except json.JSONDecodeError as e:
            raise EntryEditError(f"entries 不是合法的 JSON：{e}") from e
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        raise EntryEditError(f"entries 必须是对象数组，收到 {type(entries).__name__}")
    return entries


def _resolve_collection(module: str, collection: str) -> str:
    """只有一格时替它点名；有多格必须它自己说清往哪放。"""
    names = sorted(entry_collections(module))
    if collection:
        return collection
    if len(names) == 1:
        return names[0]
    raise EntryEditError(
        f"{ASSET_LABELS.get(module, module)} 里有好几类条目，请指定 collection：" + "、".join(names)
    )


async def _edit_world_bible_fn(
    module: str = "",
    action: str = "",
    entries: Any = None,
    collection: str = "",
) -> ToolResult:
    """在作者资产上做一次条目级写入（只新建、只补空、只删 agent 自己建的）。

    Args:
        module: characters / conflicts / foreshadowing / worldbuilding 四选一
            （**大纲不在这个入口里**，形状正等作者定形后整格重做）
        action: create 新建条目 / fill 只补这一条里空的字段 / delete 删 agent 自己建过的条目
        entries: 对象数组。create 给完整条目；fill 给身份字段（name 或 title）加要补的字段；
            delete 给身份字段即可
        collection: 条目落在哪一类（worldbuilding 必填：concepts / power_systems / ...）
    """
    from app.services.world_bible.manager import WorldBibleManager
    from app.services.summary.storage_config import StorageConfig

    project_path = _current_project_path()
    if not project_path:
        return fail("未打开项目，无法读写作者资产", ErrorCode.PROJECT_CLOSED)
    if module not in WRITABLE_MODULES:
        return fail(
            f"未知的作者资产分区: {module}。可写：" + "、".join(
                f"{m}（{ASSET_LABELS[m]}）" for m in WRITABLE_MODULES)
            + "；大纲（outline）这一格目前没有 agent 写入口，需要作者先定它的形状",
            ErrorCode.NOT_FOUND,
        )
    if action not in _ACTIONS:
        return fail(f"未知的 action: {action}。可用：{' / '.join(_ACTIONS)}",
                    ErrorCode.INVALID_INPUT)
    label = ASSET_LABELS[module]
    try:
        rows = _coerce_entries(entries)
        picked = _resolve_collection(module, collection)
        if not rows:
            return fail("entries 是空的：这一次没有任何要写的条目", ErrorCode.INVALID_INPUT)
        wb = WorldBibleManager.get_instance(project_path)
        report = apply_entry_edit(wb, module, picked, action, rows)
    except EntryEditError as e:
        # 形状与身份的问题都在这里收口：报错必须把 schema 端回去，否则模型只能再猜一次
        return fail(f"{label} 这一次没写：{e}", ErrorCode.INVALID_INPUT)

    reason = report.rejection_reason()
    if reason:
        return fail(f"{label}：{reason}{_HINT}", ErrorCode.CONFLICT)

    if not report.touched:
        # 没动盘就不能报"已写入"：`missing` 那一档（找不到条目 / 没有空格可补）
        # 与"写成功了"在模型耳朵里长得一样，转述给作者就是一句假话。
        return ok(data={"summary": report.summary(), "written": False},
                  message=f"ℹ️ {label}：{report.summary()}")

    target = StorageConfig.get_world_bible_dir(project_path, create=False) / f"{module}.json"
    baseline = ""
    try:
        # 三道防线都在这一步里（读不懂 409 / 陈旧副本 409 / 落基线）。
        # ⚠️ 这里**不 catch** 那两种拒绝：`AuthorAssetOutOfDate` 与 `unreadable_refusal`
        # 冒到端点才有那句"先刷新再重做"的实话，吞掉就等于把作者的资产盖在一份过期副本上。
        baseline = wb.save_module(module, origin=ORIGIN_AGENT_WRITE) or ""
    except Exception as e:
        from app.core.exceptions import AuthorAssetOutOfDate, AuthorAssetUnreadable

        if isinstance(e, (AuthorAssetOutOfDate, AuthorAssetUnreadable)):
            raise
        logger.error(f"作者资产条目写入失败: {e}", exc_info=True)
        return fail(f"{label} 写入失败：{e}", ErrorCode.INTERNAL)

    from app.langgraph_agent.event_log import note_nonchapter_write

    # 坐标必须一起埋：不带 baseline，改动卡会把这次说成「本轮新建」（见 save_module 那段）
    note_nonchapter_write(project_path, target, "edit_world_bible", baseline=baseline)

    return ok(
        data={"summary": report.summary(), "written": True,
              "new_entries": report.created, "removed": report.deleted,
              "filled": [[who, paths] for who, paths in report.filled],
              "missing": report.missing},
        message=f"✅ {label}：{report.summary()}",
    )


edit_world_bible_tool = Tool(
    name="edit_world_bible",
    description=(
        "在**作者资产**（角色 characters / 矛盾 conflicts / 伏笔 foreshadowing / "
        "设定 worldbuilding）上新建条目、补空格、删掉 agent 自己建过的条目。"
        "这是改这几格的**唯一**正道：不要再用 write_file / json_edit 直接改那几个 JSON —— "
        "它们不认识 schema，你编出来的键系统读不回来，作者看到的就是一份读不懂的文件。\n"
        "铁律：作者填过的字段**一个字都不能改**，这个工具会整次拒绝并告诉你是哪几个字段；"
        "你只能新建条目、只能往**空着的位置**补内容。想改作者写的东西，把要改什么告诉作者，"
        "由他在面板上动手。改名与删作者建的条目这条路不存在。\n"
        "大纲（outline）这一格不在这个工具里：卷的概念代码不再维护，那一格正等重新定形状。"
        "作者问「你刚才改了什么」用 read_asset_version_diff 取真答案，别凭记忆复述。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(
            name="module", type=ParameterType.STRING,
            description="作者资产分区：" + " / ".join(WRITABLE_MODULES),
            required=True, enum=list(WRITABLE_MODULES),
        ),
        ToolParameter(
            name="action", type=ParameterType.STRING,
            description="create 新建 / fill 只补空字段 / delete 删 agent 自己建的条目",
            required=True, enum=list(_ACTIONS),
        ),
        ToolParameter(
            name="entries", type=ParameterType.ARRAY,
            description="要写的条目数组。fill 至少要带身份字段（characters/conflicts 用 name，"
                        "foreshadowing 用 title）；create 要带齐该条目的必填字段（不给你会把"
                        "必填字段清单报回来）",
            required=True,
        ),
        ToolParameter(
            name="collection", type=ParameterType.STRING,
            description="条目落在哪一类；worldbuilding 必填（如 concepts / power_systems / "
                        "locations / organizations），其余三区只有一类、可留空",
            required=False,
        ),
    ],
    function=_edit_world_bible_fn,
)
