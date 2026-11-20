"""短篇**类型规格**工具 — 只算确定性的一小块。

v2 之前它叫"触发短篇写作流程"，实际是**一份约 40 行的 markdown 说明书**：
单曲线结构、该读哪四份参考、自检清单，全都作为工具返回值吐给模型。那带来三个
已经付过账的问题：

1. 它是能力的 L2 说明书的第二份副本 —— 第一份在 `prompts/capabilities/short-story.json`
   （v2 起）。副本必然漂，而漂了的说明书会让模型按上一版结构写这一版要求的稿。
2. "触发流程"这个说法名不副实：本函数一次模型都不调、不渲染任何 prompt，
   它只是拼字符串。把它读成流程入口的模型会以为调用它之后短篇就开始写了。
3. `category` 标成 INSPECT 却自称流程入口，于是它既不受执行侧的 RUN 语义约束，
   也不像一个查询工具。

现在它只做**算得准、记不住**的那件事：类型 → 情绪目标 / 结尾基调，
以及给定字数 → 五段各自该写多少字。结构与自检清单归能力正文（按需装载），
细则归 `refs/short-writing-workflow.md`（L3，正文点名时才读）。

顺带修一个真实在跑的错：`STORY_TYPE_GUIDE` 的键是 `abuse/revenge/suspense/romance`，
而暴露给模型的参数说明曾经写"（如 知乎盐言/番茄短篇/普通短篇）"—— 照那句填的
`story_type` 永远查不中表，函数每次都退化成"请先确认类型"。类型清单现在写进
`enum`，填错在参数层就被拒，而不是一路走完再回一句空话。
"""

from typing import Optional

from app.core.logging_config import get_logger
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ToolCategory, RiskLevel,
    ParameterType, ok, fail, ErrorCode,
)

logger = get_logger(__name__)

#: `emotion_target` 的取值**就是观测侧 `core_emotion` 的四感**（唯一产地是能力正文
#: `[情绪优先]` 那一节，逐字对账见 `EmotionalEngine`）。这里此前存的是改造前那套旧枚举
#: —— 与四感一字不同，于是**工具每被调一次，就送一套系统已经不用的词回到模型眼前**：
#: 模型照着它对作者说话，系统按另一套词量曲线（§E6 不变量 4 的同族，只是长在 tools/ 里，
#: 而那条封条当时只扫三处已知产地，所以它一直绿 —— 判据 T38/T40 现在把射程扩到全仓）。
#:
#: `ending_tone` 以前带阈值（"≥8""≥7"），而**盘上没有一把这样的尺**：能给"结尾该多强"
#: 打分的只有作者自己，系统记的 `intensity` 是 1-10 的**强度**、不带极性，"虐 8"这种写法
#: 在两把尺下含义相反。所以这里只说落在哪一种体验上，**不说几分**。
STORY_TYPE_GUIDE = {
    "abuse": {"label": "虐文/追妻火葬场", "emotion_target": "危机感", "ending_tone": "不甘（不和解、不替读者解释）"},
    "revenge": {"label": "爽文/复仇/打脸", "emotion_target": "爽感", "ending_tone": "兑现（压到底再放开）"},
    "suspense": {"label": "悬疑/惊悚", "emotion_target": "期待感", "ending_tone": "反转揭露"},
    "romance": {"label": "甜宠/日常", "emotion_target": "代入感", "ending_tone": "暖意"},
}

#: 单曲线五段的配比（%）。与能力正文里那一条是同一份判据的**算术**部分，
#: 改动时必须同步 —— 所以这里只留配比，各段"写什么"一律不重复。
SINGLE_CURVE_RATIO = (
    ("引入", 20),
    ("铺垫", 30),
    ("转折", 30),
    ("引爆", 15),
    ("收束", 5),
)

#: 未指定目标字数时按短篇惯例给的范围（字数配额段用中值算）
DEFAULT_WORD_RANGE = (5000, 20000)


def _word_quota(total_words: int) -> list:
    """按配比切字数。收束至少 100 字，其余按余量分配后取整。"""
    quota = []
    for name, ratio in SINGLE_CURVE_RATIO:
        quota.append({"stage": name, "words": max(100, int(total_words * ratio / 100))})
    return quota


async def write_short_story(
    story_type: Optional[str] = None,
    word_count_target: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """给出本次短篇的类型规格与逐段字数配额。

    Args:
        story_type: abuse / revenge / suspense / romance 之一
        word_count_target: 目标字数（缺省按 5000-20000 的中值给配额）
    Returns:
        ToolResult：规格表 + 逐段字数。**不含**结构说明与自检清单（那在能力正文里）
    """
    key = (story_type or "").strip().lower()
    guide = STORY_TYPE_GUIDE.get(key)
    if guide is None:
        return fail(
            "story_type 必须是 abuse / revenge / suspense / romance 之一"
            f"（收到的是 {story_type!r}）。",
            ErrorCode.INVALID_INPUT,
        )

    low, high = DEFAULT_WORD_RANGE
    total = int(word_count_target) if word_count_target else (low + high) // 2
    if total <= 0:
        return fail(f"word_count_target 必须是正整数（收到 {word_count_target!r}）",
                    ErrorCode.INVALID_INPUT)

    lines = [
        f"类型: {guide['label']}（{key}）",
        f"情绪目标: {guide['emotion_target']}",
        f"结尾基调: {guide['ending_tone']}",
        f"目标字数: {total}" + ("" if word_count_target else "（未指定，按短篇惯例中值）"),
        "逐段字数配额（单曲线 20/30/30/15/5）:",
    ]
    quota = _word_quota(total)
    for item in quota:
        lines.append(f"  - {item['stage']}: 约 {item['words']} 字")
    lines.append("结构与自检清单在已装载的短篇说明里；细则见 refs/short-writing-workflow.md。")

    return ok(
        data={
            "story_type": key,
            "word_count_target": total,
            "structure": "single_curve",
            "stage_quota": quota,
        },
        message="\n".join(lines),
    )


write_short_story_tool = Tool(
    name="write_short_story",
    description=(
        "取本次短篇的**类型规格与逐段字数配额**：给定类型（abuse 虐/revenge 爽/"
        "suspense 悬疑/romance 甜）与目标字数，返回情绪目标、结尾基线和五段各写多少字。"
        "这是算数，不是流程入口 —— 短篇的结构判据与自检清单在能力正文里，"
        "先用 use_capability(capability_id='short-story') 装载它，再来这里取配额；"
        "只调本工具不会开始写短篇。"
    ),
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="story_type", type=ParameterType.STRING, required=True,
            enum=["abuse", "revenge", "suspense", "romance"],
            description="短篇类型：abuse=虐文/追妻火葬场，revenge=爽文/复仇打脸，"
                        "suspense=悬疑惊悚，romance=甜宠日常",
        ),
        ToolParameter(
            name="word_count_target", type=ParameterType.INTEGER, required=False,
            description="目标字数（正整数）。不传则按 5000-20000 的中值分配五段",
        ),
    ],
    function=write_short_story,
)
