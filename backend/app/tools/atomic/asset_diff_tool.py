"""作者资产版本差异读取工具 — 刀 2 的模型侧车道

作者问「你把大纲改成什么样了」，模型手上只有那份文件、没有坐标。这个工具让它取到
**真实的逐行差异**而不是凭记忆复述 —— 与章侧的 `read_chapter_version_diff` 同族，
而且共用同一个取数口（`WorldBibleStorage.baseline_diff`）：界面那张改动卡读它，
这里也读它，两份答案不可能长出不一致。

数据源唯一：差异**从不落盘**，是「基线那一份 ↔ 现在这一份」现算出来的
（`app/tools/diff.py` 是全仓唯一的 diff 算法）。
"""
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)
from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES

#: 「没有可比的那一版」有四种不同的事实，各说一句各的话。
#: 把它们并成一句「没有变化」，等于替 AI 向作者保证「这一版什么都没改」——
#: 而那恰恰是这一格要回答的问题本身（L0-8：作者看不见非章节改动）。
#:
#: ⚠️ `no_baselines` 那句**只说机制之内的事**：基线是刀 1 才开始落的，作者书里那些
#: 更早的改动本来就没有档（v5.4 只读终验：真实作品 8/8 条资产写入都早于这套机制）。
#: 说成"它从没被改过"就是一句盘上数据反得了的谎，而模型是照这句话向作者转述的。
_REASON_TEXTS = {
    "no_baselines": (
        "这份资产在这套留档机制里没有基线：自机制启用以来没人整份盖写过它。"
        "更早的改动本来不留档，所以这不等于「它从来没被改过」。"
        "若作者问的是刚才那一次：机制启用后被盖写的文件必然留下基线，"
        "一份都没有说明那一次并没有落盘（改动防线会中止没有退路的覆盖）。"
    ),
    "baseline_missing": (
        "指定那一版基线已经读不回来了（每份资产只保留最近 10 份基线，更早的被淘汰）。"
        "据实说这一版的历史已不在盘上，不要改口成没有改动。"
    ),
    "current_missing": "改前的基线还在，但作品里这份资产本体不在盘上了（被外部删除或移走）。",
    "unchanged": "这一版与现在这份一字不差（重复保存产生的空版本），没有可展示的改动。",
}


async def _read_asset_version_diff_fn(
    module: str = "",
    baseline: str = "",
) -> ToolResult:
    """读取某份作者资产「某一版 ↔ 现在这一版」的 unified diff。

    Args:
        module: 作者资产的落点名 —— 五个结构化分区给模块名（outline / characters /
            conflicts / foreshadowing / worldbuilding），**手稿给文件名**（如
            `story_outline.md`）。射程判据的产地是 `world_bible/assets.py`，这里不另判一遍。
        baseline: 基线文件名（改动卡与事件流里那个 `baseline`）；留空 = 最近落下的那一版
    """
    from app.services.world_bible.assets import (
        ASSET_MODULES, asset_label, target_from_name,
    )
    from app.services.world_bible.storage import WorldBibleStorage

    project_path = _current_project_path()
    if not project_path:
        return fail("未打开项目，无法读取作者资产的历史差异", ErrorCode.PROJECT_CLOSED)
    target = target_from_name(module or "")
    if target is None:
        # 报出可用值：否则模型只能猜，猜错就又是一次无效调用（章侧同一条理由）
        return fail(
            f"未知的作者资产: {module}。可用："
            + "、".join(f"{m}（{ASSET_LABELS[m]}）" for m in ASSET_MODULES)
            + "，或 `world_bible/` 下的手稿文件名（如 story_outline.md）",
            ErrorCode.NOT_FOUND,
        )

    result = WorldBibleStorage(project_path).baseline_diff(target, name=baseline or None)
    label = asset_label(target)
    reason = result.get("reason")
    if reason:
        return ok(
            data=result,
            message=f"ℹ️ {label}：{_REASON_TEXTS.get(reason, reason)}",
        )

    diff = result.get("diff", "")
    stats = result.get("stats", {})
    # 过长时截断预览，避免撑爆上下文；完整差异仍在 data 里（章侧同一条分寸）
    preview = diff if len(diff) <= 4000 else diff[:4000] + "\n…（差异过长已截断，完整差异在 data）"
    return ok(
        data=result,
        message=(
            f"📝 {label} 相对改动前那一版（{result.get('baseline')}）的差异，"
            f"+{stats.get('added', 0)} / −{stats.get('removed', 0)} 行：\n{preview}"
        ),
    )


def _current_project_path():
    """工具层拿项目路径的唯一姿势（与 `chapter_diff_tool` 一致：不认识 HTTP，也不自己开项目）。"""
    from app.langgraph_agent.run_context import current_project_path

    return current_project_path()


read_asset_version_diff_tool = Tool(
    name="read_asset_version_diff",
    description=(
        "读取某份作者资产（大纲 outline / 角色 characters / 矛盾 conflicts / "
        "伏笔 foreshadowing / 设定 worldbuilding）「改动之前那一版」与现在这一版的"
        "逐行差异（unified diff）。作者问「你改了什么」「改回了什么」「上一版什么样」时"
        "用这个工具取真答案，不要凭对话记忆复述——记忆里没有那些字段。\n"
        "框架在每次 AI 覆盖这些文件之前都会先把当时那一份存成基线，所以「本轮动手之前那一版」"
        "通常就读得到；baseline 留空表示最近落下的那一版，指定改动卡/事件流里给的文件名可以看更早的一版。\n"
        "reason 非空表示这一格没有可展示的差异，几种「没有」是不同事实（这套机制里没有基线 / "
        "那一版已被淘汰（每份只留最近 10 版）/ 本体不在盘上了 / 两版一字不差），据实说明即可。"
    ),
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="module", type=ParameterType.STRING,
            description="作者资产模块：outline / characters / conflicts / foreshadowing / worldbuilding",
            required=True,
            enum=list(ASSET_MODULES),
        ),
        ToolParameter(
            name="baseline", type=ParameterType.STRING,
            description="基线文件名（形如 outline_20261022_101010_123456_agent_write.json）；"
                        "留空 = 最近落下的那一版",
            required=False,
        ),
    ],
    function=_read_asset_version_diff_fn,
)
