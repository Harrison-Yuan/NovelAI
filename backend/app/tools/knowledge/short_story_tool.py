"""
短篇入口工具 — 触发短篇写作流程

对标 oh-story-claudecode 的 /story-short-write skill。
与长篇写作分离，因为短篇的节奏/结构/反转逻辑完全不同。

核心功能：
1. 确认短篇类型（虐文/爽文/悬疑/日常）
2. 加载短篇特有的节奏和对话参考
3. 引导 Agent 按单曲线结构写作
"""

from typing import Optional, Dict, Any
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.logging_config import get_logger

logger = get_logger(__name__)

STORY_TYPE_GUIDE = {
    "abuse": {"label": "虐文/追妻火葬场", "emotion_target": "意难平", "ending_tone": "虐≥8"},
    "revenge": {"label": "爽文/复仇/打脸", "emotion_target": "爽感释放", "ending_tone": "爽≥7"},
    "suspense": {"label": "悬疑/惊悚", "emotion_target": "紧张+好奇", "ending_tone": "反转揭露"},
    "romance": {"label": "甜宠/日常", "emotion_target": "治愈满足", "ending_tone": "甜≥6"},
}


async def write_short_story(
    story_type: Optional[str] = None,
    word_count_target: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """短篇写作入口

    Args:
        story_type: 短篇类型（abuse/revenge/suspense/romance）
        word_count_target: 目标字数
    Returns:
        ToolResult 包含短篇写作框架和参考
    """
    try:
        guide = STORY_TYPE_GUIDE.get(story_type or "", {})

        lines = [
            "## ✍️ 短篇写作框架",
            "",
            "### 📋 第一步：确认短篇类型",
        ]
        if guide:
            lines.append(f"- 类型: {guide['label']}")
            lines.append(f"- 情绪目标: {guide['emotion_target']}")
            lines.append(f"- 结尾情绪强度: {guide['ending_tone']}")
        else:
            lines.append("请先确认类型：虐文(abuse) / 爽文(revenge) / 悬疑(suspense) / 甜宠(romance)")

        lines.extend([
            f"- 目标字数: {word_count_target or '5000-20000字（短篇）'}",
            "",
            "### 📖 第二步：加载短篇写作参考",
            "用 read_file 加载以下参考文档：",
            "- `refs/short-writing-workflow.md` — 短篇结构/节奏要求",
            "- `refs/reversal-toolkit.md` — 反转设计（认知反转为核心）",
            "- `refs/hooks-paragraph.md` — 段落级钩子（短篇更依赖微钩子）",
            "- `refs/dialogue-mastery.md` — 对话技巧（短篇对话密度更高）",
            "",
            "### 🏗️ 第三步：按单曲线结构执行",
            (
                "引入(20%) → 铺垫(30%) → 转折(30%) → 引爆(15%) → 收束(5%)"
            ),
            "- 引入：展示初始平衡状态（不正常的正常）",
            "- 铺垫：逐步加压，每300字至少1个小冲突",
            "- 转折：认知反转——让读者重新理解前面的一切",
            "- 引爆：情绪峰值（所有线索在此聚拢）",
            "- 收束：情绪落点（动作/对话/画面，禁止总结）",
            "",
            "### ✅ 第四步：自检",
            "- [ ] 每300字有小冲突？",
            "- [ ] 虐点间隔≤30%？",
            "- [ ] 最大爽点/转折在70-85%？",
            "- [ ] 结尾有情绪落点（不是总结）？",
            "- [ ] 用 deslop_chapter 做 AI 味自检？",
            "",
            "---",
            "**进入短篇模式**：请加载参考文档后，按单曲线结构开始创作。",
            "节奏密集，反转一次就够了，结尾要有明确的情绪落点。",
        ])

        return ToolResult(
            success=True,
            data={
                "story_type": story_type,
                "word_count_target": word_count_target,
                "structure": "single_curve",
            },
            message="\n".join(lines),
        )

    except Exception as e:
        logger.error(f"❌ write_short_story 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"短篇写作入口错误: {str(e)}")


write_short_story_tool = Tool(
    name="write_short_story",
    description=(
        "触发短篇写作流程。帮助作者写几百到两万字的短篇（知乎盐言/番茄短篇）。"
        "用于短篇场景，与长篇写作工具分离。"
        "引导Agent按短篇特有的单曲线结构、密集节奏、情绪标记系统进行创作。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="story_type", type=ParameterType.STRING,
                      description="短篇类型（如 知乎盐言/番茄短篇/普通短篇）", required=False),
        ToolParameter(name="word_count_target", type=ParameterType.INTEGER,
                      description="目标字数", required=False),
    ],
    function=write_short_story,
)
