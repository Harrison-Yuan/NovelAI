"""`use_capability` —— 把一条垂直能力的 L2 说明书取进上下文。

E4 那一节的「按需装配」半边在这里落地。三级渐进披露到此为止都通了：

| 级 | 内容 | 进上下文的方式 |
|---|---|---|
| L1 | 名称 + 触发条件 | 常驻 system 的 `[能力目录]`（编译产出） |
| L2 | 能力正文 | **本工具**：本轮经工具结果递，后续轮经动态上下文续 |
| L3 | `refs/*.md`、`rules/*.json` | 正文点名时 `read_file` |

三件事值得写明白，因为它们是这个文件存在的理由：

**一、为什么不删掉这条工具、让模型自己 `read_file` 正文。**
正文住在 prompt_registry 的资产文件里，不在作品目录里，`read_file` 的白名单
（`file_tools.REFS_DIRS`）够不着它 —— 那条通道是给写作参考用的。更要紧的是：
`read_file` 读到的内容不会在下一轮还在，而这个状态**必须**跨轮活着。

**二、为什么激活状态写事件流而不是内存字典。**
和 goal 同一个理由：工具轮的中间消息不进跨轮历史（`_build_conversation_history`
把它们折成一行 `⚙️ 工具 X: 摘要`），所以下一轮的模型手上什么都没有。不接手的后果
不是"它忘了读过一段话"，而是**它悄悄换回长篇的调子继续写短篇** —— 作者看到的现象
是"写着写着不对了"，而这是本次改造要消灭的那类失效。

**三、为什么有一个 `release`。**
没有卸下，开着的那几条会一路挂在上下文尾部直到会话结束。作者说"先不管榜单，
回到第 12 章"时，`market-scan` 的说明书还在模型眼前，那就是 persona bleed。
一个 bool 参数换掉整类串味，划算。

刻意**不**做的：不缓存渲染结果之外的任何状态、不自动激活（模型自己调，命中判据是
system 里那条 L1 目录）、不在这里裁工具数组（理由见 `capabilities.compile_capabilities`）。
"""
from typing import Optional

from app.prompt_registry import get_prompt_registry
from app.prompt_registry.capabilities import fold_active_capabilities
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 一次激活最多带进上下文的正文字数。超了如实告诉模型"被截了、去哪读全文"，
#: 而不是静默掐掉：说明书的后半段往往正是最容易踩错的那部分。
BODY_MAX_CHARS = 6_000


def _active_capability_ids() -> list:
    """从当前运行的事件流折出已激活的能力（拿不到事件流时视为无）。"""
    try:
        from app.langgraph_agent.event_log import get_current_event_log

        log = get_current_event_log()
        if log is None:
            return []
        return fold_active_capabilities(list(log.iter_events()))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"读取能力激活态失败（按未激活处理）: {e}")
        return []


async def _use_capability_fn(
    capability_id: str, release: Optional[bool] = False
) -> ToolResult:
    """装载/卸下某条能力的 L2 说明书。

    失败路径全部返回 `ToolResult` 而不是抛：写错 id 是这一轮的一次事实，
    模型需要看见"没有这条能力，有这几条"，异常冒泡则连着整轮一起翻掉。
    """
    from app.langgraph_agent.event_log import get_current_event_log

    cid = (capability_id or "").strip()
    registry = get_prompt_registry()
    known = registry.known_capability_ids()

    if not cid:
        return fail(
            f"capability_id 不能为空。可选：{', '.join(known)}",
            ErrorCode.INVALID_INPUT,
        )
    if cid not in known:
        # 把正确清单原样回给它，而不是只说"不存在"：这条能力目录本来就是编译出来的，
        # 模型照着它抄错时，最省的一招是当场看见自己抄错了哪一位。
        return fail(
            f"没有这条能力：{cid}。可用的能力：{', '.join(known)}",
            ErrorCode.NOT_FOUND,
        )

    # resident 能力的正文已经在 system 里（每轮都在）。再发一遍就是同一句话两个位置，
    # 而模型对"这两份是不是有区别"是会花注意力去猜的。
    if cid in registry.resident_capability_ids():
        return ok(
            message=(
                f"{cid} 是常驻能力，它的说明本来就在每一轮的系统提示里，无需装载。"
                "直接按它干活即可。"
            ),
            data={"capability_id": cid, "resident": True},
        )

    log = get_current_event_log()

    if release:
        if log is not None:
            log.record_capability_change("release", cid)
        return ok(
            message=(
                f"已卸下 {cid} 的说明：从下一轮起不再注入它的正文。"
                "（本轮此前的那条工具结果里仍然带着它 —— 事实源不删已发生的事。）"
            ),
            data={"capability_id": cid, "released": True},
        )

    if cid in _active_capability_ids():
        return ok(
            message=(
                f"{cid} 已经是激活状态，正文由系统在每一轮的「## 当前上下文」里续给你，"
                "不必重复装载。"
            ),
            data={"capability_id": cid, "already_active": True},
        )

    body = registry.render_capability_body(cid)
    if not body:
        # 空正文不是"这条能力没说明书"，是资产文件坏了。据实说，别让模型以为
        # 存在一条什么都不要求它做的能力。
        return fail(
            f"{cid} 的正文渲染出来是空的：请检查 prompts/capabilities 里那条资产。",
            ErrorCode.INTERNAL,
        )

    if log is not None:
        log.record_capability_change("activate", cid)

    total = len(body)
    clipped = total > BODY_MAX_CHARS
    message = body[:BODY_MAX_CHARS]
    if clipped:
        message += (
            f"\n\n（正文共 {total} 字，此处只到 {BODY_MAX_CHARS} 字。"
            "剩下的部分按已有内容继续做即可，不要猜它写了什么；"
            "确实需要后半段时，直说一句需要，由作者确认后再想办法。）"
        )

    logger.info(f"🧬 装载能力正文: {cid}（{total} 字{'，已截断' if clipped else ''}）")
    return ok(
        message=message,
        data={"capability_id": cid, "chars": total, "truncated": clipped},
    )


use_capability_tool = Tool(
    name="use_capability",
    description=(
        "取进一条垂直能力的完整说明书（该能力的流程、结构判据、自检清单），"
        "装载后它在后续每一轮都继续生效。什么时候用：系统提示的「[能力目录]」里"
        "某一条对上了当前任务 —— 例如作者要写短篇、要看榜单、要跨章核对一致性、"
        "要导入半成品 —— 就在动手之前先装载它，别照目录那一行凭感觉做。"
        "目录里没列的能力说明已经常驻，不需要装载。"
        "换题材/换任务时用 use_capability(capability_id, release=true) 卸下当前那份，"
        "否则旧说明书会一直占着上下文并把调子带偏。"
    ),
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="capability_id", type=ParameterType.STRING, required=True,
            description="能力 id，必须逐字取自系统提示的「[能力目录]」（如 short-story）",
        ),
        ToolParameter(
            name="release", type=ParameterType.BOOLEAN, required=False,
            description="true = 卸下这份说明（换任务时用）；缺省/false = 装载",
        ),
    ],
    function=_use_capability_fn,
)
