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

#: agent 能做的四种动作。**只有这四种**：没有改名、没有"直接改作者填过的值"
#: （作者定形，缘由与判据住 `fill.py`，那才是唯一产地）。
#:
#: ⚠️ 这一行原来挂着一句"大纲那一格不在这个枚举里（先不开大纲）" —— 那句话既挂错了对象
#: （射程住在 `WRITABLE_MODULES`，不在动作名单里），也在 2026-11-03 被作者本人推翻
#: （「先不开大纲的禁令去掉」）。两句都是假的注释比没注释更坏，所以这里改说这一行自己的事实。
#:
#: `propose` 是 v1.28 加的那一条：它**不是**"允许 agent 改作者填过的值"的松口，
#: 而是把"想改"与"改了"分成两个时刻 —— 提的时候盘上还是作者那一版，作者点头才算数。
_ACTIONS = ("create", "fill", "propose", "delete")

_HINT = (
    "\n（`fill` 只补空格这条判据不许绕：想改作者已经填过的字段，改用 action=propose "
    "提一条待采纳的改法 —— 作者采纳之前条目内容一个字都没变，他不采纳就等于没提过。）"
)


def _current_project_path():
    from app.langgraph_agent.run_context import current_project_path

    return current_project_path()


def _current_attribution():
    """这一次调用属于「哪条会话的第几轮」。拿不到就是 (None, None)，不折成 0/1。

    改法要带这把坐标，是因为作者迟早要问"这一轮提的那几条一起算不算数"
    （`docs/creation-scenarios.md` §6.9 里"设定撤回"缺的就是它）。归属的口径**只有一处**：
    `run_context.current_attribution`，这里只是读，不搬运、不自己数轮。
    """
    from app.langgraph_agent.run_context import current_attribution

    return current_attribution()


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
    """在作者资产上做一次条目级写入（新建 / 只补空 / 提一条待采纳的改法 / 删 agent 自己建的）。

    Args:
        module: `WRITABLE_MODULES` 里的一格（2026-11-03 起含 outline，五格）
            （大纲那一格 2026-11-03 也进来了：四类条目 `events` / `edges` / `groups` / `threads`，
              必须点名 collection，判据与其余四格同一套，没有另开一条口）
        action: create 新建条目 / fill 只补这一条里空的字段 /
            propose 对作者**已经填过**的格子提一条待采纳的改法（当场不改条目内容）/
            delete 删 agent 自己建的条目
        entries: 对象数组。create 给完整条目；fill 与 propose 给身份字段（name 或 title）
            加要补 / 要改的字段（propose 另可带一句 `note` 向作者解释为什么）；
            delete 给身份字段即可
        collection: 条目落在哪一类（worldbuilding 必填：concepts / power_systems / ...）
    """
    from app.services.world_bible.manager import WorldBibleManager
    from app.services.summary.storage_config import StorageConfig

    project_path = _current_project_path()
    if not project_path:
        return fail("未打开项目，无法读写作者资产", ErrorCode.PROJECT_CLOSED)
    if module not in WRITABLE_MODULES:
        # ⚠️ 这句回执里**不许再列"大纲没入口"**（2026-11-03 那条禁令由作者撤掉了）。
        # 可写清单必须从 `WRITABLE_MODULES` 现拉：在这里手抄一遍格名，下一次加一格就会
        # 让这句实话变成谎话，而模型会照它说"这一格系统不让我写"。
        return fail(
            f"未知的作者资产分区: {module}。可写：" + "、".join(
                f"{m}（{ASSET_LABELS[m]}）" for m in WRITABLE_MODULES),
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
        report = apply_entry_edit(wb, module, picked, action, rows,
                                  attribution=_current_attribution())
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
              "proposed": [[who, paths] for who, paths in report.proposed],
              "missing": report.missing},
        message=f"✅ {label}：{report.summary()}",
    )


edit_world_bible_tool = Tool(
    name="edit_world_bible",
    description=(
        "在**作者资产**（角色 characters / 矛盾 conflicts / 伏笔 foreshadowing / "
        "设定 worldbuilding / 大纲 outline）上做一次条目级写入：新建条目、补空格、"
        "对作者填过的格子提一条待采纳的改法、删掉 agent 自己建过的条目。"
        "这是改这几格的**唯一**正道：不要再用 write_file / json_edit 直接改那几个 JSON —— "
        "它们不认识 schema，你编出来的键系统读不回来，作者看到的就是一份读不懂的文件。\n"
        "四种动作各管一件事：`create` 新建（自带 pending，作者采纳之前**你自己读不到它**）；"
        "`fill` 只往**空着的位置**补内容（写下去就落进条目）；`propose` 对作者**已经填过**的格子"
        "提一条改法（**当场不生效**：条目的字一个没变，你下一次读到的还是作者那一版，"
        "作者点头才替换、他不做声就等于没提过）；`delete` 只删 agent 自己建过的条目。\n"
        "铁律没变：`fill` 改不动作者填过的格子，这个工具会整次拒绝并告诉你是哪几个字段 —— "
        "那种字段请改用 `propose`。改名这条路不存在（身份是面板与出处记录的 key）。\n"
        "propose 的 entries 每一项 = 身份字段 + 要改的格子 + 一句 `note`（给作者看为什么），"
        "同一条再次 propose 会**整份替换**上一次那条，不是往里追加。\n"
        "大纲那一格有**四类**条目，必须点名 collection：`events`（一场戏）、`edges`（因果边）、"
        "`groups`（分组/卷）、`threads`（线）。一条事件 = 「写」加七样，各说一件事、不许合并："
        "`happen` 写（这一场戏实际发生什么，**必填**）/ `conflict_shape` 冲突形态 / "
        "`choice_cost` 选择代价 / `info_gap` 信息差 / `hook_in` 进钩（读者凭什么被勾进来）/ "
        "`hook_out` 出钩（读者凭什么往下翻）/ `emotion_beat` 情绪落点 / "
        "`setting_check` 设定校验 / `foreshadow` 伏笔标记。"
        "另有一格 `label` = 卡片名（作者自己起的短标题，可给可不给；空着时画布上就显示 id）。"
        "事件的归属是标签：`groups` 填分组 id、`threads` 填线 id，**都可以多个或留空**。"
        "边那一格是 `from_id`→`to_id` 的因果（`main: true` = 主线边，读者读的顺序），"
        "分组用 `name` 认身份（`goal` 是这一卷/阶段要达成的目标），"
        "线也用 `name` 认身份（人物弧线/核心矛盾/伏笔，作者自己起名）。\n"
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
            description="create 新建 / fill 只补空字段 / propose 对作者填过的格子提一条待采纳的"
                        "改法（当场不生效）/ delete 删 agent 自己建的条目",
            required=True, enum=list(_ACTIONS),
        ),
        ToolParameter(
            name="entries", type=ParameterType.ARRAY,
            description="要写的条目数组。fill 至少要带身份字段（characters/conflicts/volumes 用 name，"
                        "foreshadowing 用 title，大纲的 events 用 id）；create 要带齐该条目的必填字段"
                        "（不给你会把必填字段清单报回来）",
            required=True,
        ),
        ToolParameter(
            name="collection", type=ParameterType.STRING,
            description="条目落在哪一类；worldbuilding（concepts / power_systems / locations / "
                        "organizations）与 outline（events / edges / groups / threads）有两类以上、必填，"
                        "其余三区只有一类、可留空",
            required=False,
        ),
    ],
    function=_edit_world_bible_fn,
)
