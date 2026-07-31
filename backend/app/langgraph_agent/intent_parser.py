"""
Intent Parser — 用户意图结构化解析（轻量启发式版）

2026 最佳实践：主 LLM 自己理解对话，不需要前置 LLM 意图识别。
本模块仅保留零成本的启发式规则，用于指导：
- 模型选择倾向（task_type 决定 Pro/Flash 模型）
- 动态上下文段加载（context_needs 驱动智能加载）

移除 LLM 路径的原因：
- 每轮额外 200 tokens + 延迟，收益有限
- 孤立看单条消息，容易误分类 follow-up，破坏对话流
- 主 LLM 已有完整历史，自身理解能力足够
"""

import re
from typing import Dict, Any, Optional

from app.core.logging_config import get_logger
from app.prompt_registry.types import (
    StructuredIntent,
    TaskType,
    ComplexityLevel,
    ContextNeed,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# 启发式规则映射（零成本）
# ═══════════════════════════════════════════════════════════

_TASK_KEYWORDS: Dict[TaskType, list[str]] = {
    "chapter_continue": ["续写", "继续写", "往下写", "接下去", "然后呢", "继续", "下文"],
    "chapter_write": ["写章", "写第", "新建", "新章节", "新章", "生成章"],
    "chapter_rewrite": ["重写第", "重写", "大修", "改版", "推翻"],
    "chapter_edit": ["润色", "修一下", "改一下", "优化", "修修", "改改"],
    "chapter_review": ["审", "评价", "看看写得", "质量", "检查"],
    "structure_analyze": ["结构", "节奏", "分析", "评估"],
    "character_query": ["角色", "人物", "谁是", "关系", "主角", "配角", "反派"],
    "plot_query": ["剧情", "事件", "伏笔", "线索", "怎么回事"],
    "knowledge_query": ["搜索一下", "搜索", "找", "查一下", "有哪些章"],
    "market_scan": ["扫榜", "市场", "流行", "热门", "趋势"],
    "short_story": ["短篇", "短文", "短故事"],
    "reverse_import": ["导入", "逆向"],
}

# 预计算：按关键词长度降序排列（长关键词优先匹配，防止"续写"被"写"匹配）
_TASK_KEYWORDS_SORTED: list[tuple[int, str, TaskType]] = sorted(
    [(len(kw), kw, ttype) for ttype, kws in _TASK_KEYWORDS.items() for kw in kws],
    key=lambda x: x[0],
    reverse=True,
)

_CONTEXT_NEED_KEYWORDS: dict[ContextNeed, list[str]] = {
    "character_state": ["角色", "人物", "关系"],
    "plot_phase": ["剧情", "节奏", "压抑", "高潮", "张力"],
    "outline_context": ["大纲", "规划", "结构", "主线", "下一步"],
    "recent_summaries": ["续写", "写第", "接", "最近"],
    "worldbuilding": ["世界观", "设定", "世界"],
    "quality_debt": ["问题", "之前", "质量", "修"],
    "writing_rules": ["写法", "技巧", "参考"],
}

_COMPLEXITY_KEYWORDS: dict[ComplexityLevel, list[str]] = {
    "trivial": ["是什么", "谁是", "多少"],
    "simple": ["查", "找", "读"],
    "complex": ["续写", "重写", "写章"],
    "very_complex": ["结构", "分析", "批量", "多个"],
}


def parse_intent(
    user_input: str,
    state: Dict[str, Any],
    llm_provider=None,
) -> StructuredIntent:
    """解析用户意图（纯启发式，零 LLM 调用）

    路径：
    1. 关键字匹配任务类型（长关键词优先）
    2. 提取目标章节 / 复杂度 / 风格基调
    3. 创作类任务自动加载章节上下文

    Args:
        user_input: 用户输入
        state: AgentState 字典（用于获取章节状态）
        llm_provider: 保留参数（兼容旧签名），不再使用

    Returns:
        StructuredIntent
    """
    # 获取作品状态
    total_chapters = 0
    try:
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.project.project_context import project_context

        pp = project_context.get_project_path()
        if pp:
            total_chapters = get_total_chapters(pp)
    except Exception:
        pass

    intent = _heuristic_parse(user_input, total_chapters)
    logger.info(f"🧠 Intent(heuristic): {intent.task_type}, conf={intent.confidence:.2f}, needs={intent.context_needs}")
    return intent


def _heuristic_parse(user_input: str, total_chapters: int = 0) -> StructuredIntent:
    """启发式规则解析意图（零 LLM 成本）

    适用于所有消息类型。对复杂任务保守返回 medium。
    """
    text = user_input.lower()

    # 判断任务类型（按关键词匹配度加权）
    # 策略：最长关键词优先，同长时命中关键词数量多者优先
    task_type: TaskType = "general_chat"
    task_scores: dict[str, int] = {}
    for _len, kw, ttype in _TASK_KEYWORDS_SORTED:
        if kw in text:
            # 同 task_type 累加（多次命中不同类型关键词时，分数累加）
            task_scores[ttype] = task_scores.get(ttype, 0) + _len
    if task_scores:
        task_type = max(task_scores, key=task_scores.get)

    # 提取目标章节
    target_chapter: Optional[int] = None
    chapter_match = re.search(r"第\s*(\d+)\s*章", text)
    if chapter_match:
        target_chapter = int(chapter_match.group(1))

    # 分析复杂度
    complexity: ComplexityLevel = "medium"
    for clevel, keywords in _COMPLEXITY_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            complexity = clevel
            break

    # 提取上下文需求
    context_needs: list[ContextNeed] = []
    if task_type in ("chapter_write", "chapter_rewrite", "chapter_edit", "chapter_continue"):
        context_needs.append("chapter_latest")
        context_needs.append("recent_summaries")
        context_needs.append("writing_rules")
    for need, keywords in _CONTEXT_NEED_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            if need not in context_needs:
                context_needs.append(need)

    # 获取风格基调
    tone = ""
    tone_keywords = {
        "反击": ["反击", "逆袭", "反杀"],
        "压抑": ["压抑", "憋屈", "隐忍"],
        "爽": ["爽", "痛快"],
        "温情": ["温情", "温馨", "治愈"],
        "悬疑": ["悬疑", "悬念", "解谜"],
    }
    for t, kws in tone_keywords.items():
        if any(kw in text for kw in kws):
            tone = t
            break

    # 预检警告
    warnings: list[str] = []
    if total_chapters > 0 and task_type == "chapter_write" and target_chapter and target_chapter > total_chapters + 1:
        warnings.append(f"章节跳跃: 当前{total_chapters}章，目标{target_chapter}章，中间有{target_chapter - total_chapters - 1}章空档")
    if character_match := re.search(r"[，,]\s*(\S+)\s*呢\s*[？?]", text):
        warnings.append(f"可能涉及角色「{character_match.group(1)}」的状态查询")

    return StructuredIntent(
        task_type=task_type,
        target_chapter=target_chapter,
        complexity=complexity,
        tone=tone,
        context_needs=context_needs,
        summary=user_input[:100],
        warnings=warnings,
        confidence=0.6,  # 启发式固定中等置信度
    )
