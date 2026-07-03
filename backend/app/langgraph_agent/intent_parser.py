"""
Intent Parser — 用户意图结构化解析

在工具循环开始前，通过一次轻量 LLM 调用将用户自然语言输入
解析为结构化意图（StructuredIntent），用于指导：
- 动态上下文段加载（context_needs 驱动智能加载）
- 工具选择倾向（task_type 决定首选工具集）
- 质量审计基线（预期 tone/task_type 作为对比锚点）

2026 最佳实践：
1. 单次轻量 LLM 调用（<200 tokens），结构化 JSON 输出
2. 降级容错：LLM 失败 → 启发式规则降级
3. 零穿透：简单查询跳过 LLM 调用（关键字匹配猜意图）
"""

import json
import re
from typing import Optional, Dict, Any

from app.core.logging_config import get_logger
from app.prompt_registry.types import (
    StructuredIntent,
    TaskType,
    ComplexityLevel,
    ContextNeed,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# 启发式规则映射（零成本降级路径）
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


def _heuristic_parse(user_input: str, total_chapters: int = 0) -> StructuredIntent:
    """启发式规则降级解析（零 LLM 成本）

    当 LLM 不可用/超时/置信度过低时，用关键字匹配推测意图。
    适用于简单查询（"第50章讲了什么"），对复杂任务保守返回 medium。
    """
    text = user_input.lower()

    # 判断任务类型（按关键词匹配度加权）
    # 策略：最长关键词优先，同长时命中关键词数量多者优先
    task_type: TaskType = "general_chat"
    best_score = 0
    # 按 task_type 分组计算总匹配长度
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
        confidence=0.3,  # 启发式降级标记低置信度
    )


# ═══════════════════════════════════════════════════════════
# LLM 意图解析（主路径）
# ═══════════════════════════════════════════════════════════

async def _llm_parse(
    user_input: str,
    total_chapters: int,
    last_chapter_title: str,
    llm_provider=None,
) -> Optional[StructuredIntent]:
    """用 LLM 解析用户意图为结构化输出

    使用 Prompt Registry 的 agent.intent_parse 模板。
    失败时返回 None，由上层走启发式降级。
    """
    if llm_provider is None:
        return None

    try:
        from app.prompt_registry import get_prompt_registry
        from app.llm.base import Message

        registry = get_prompt_registry()
        asset = registry.get("agent.intent_parse")
        if not asset:
            logger.warning("agent.intent_parse 未注册，走降级路径")
            return None

        # 构建 prompt
        from app.prompt_registry.renderer import render_jinja_template
        from app.prompt_registry.types import TemplateContext

        ctx = TemplateContext(extra={
            "user_input": user_input,
            "total_chapters": str(total_chapters),
            "last_chapter_title": last_chapter_title,
        })
        prompt = render_jinja_template(asset.template, ctx)

        # 调用 LLM（单次，100 tokens 足矣）
        response = await llm_provider.chat(
            messages=[Message(role="user", content=prompt)],
            max_tokens=200,
            temperature=0.1,  # 低温度保证结构化输出稳定
        )

        raw = response.content.strip()
        # 提取 JSON（兼容 LLM 输出前后有多余文字）
        if "{" in raw:
            raw = raw[raw.index("{"):]
        if raw.endswith("}"):
            pass
        elif "}" in raw:
            raw = raw[:raw.rindex("}") + 1]
        else:
            logger.warning(f"Intent Parser 输出非 JSON: {raw[:100]}")
            return None

        data = json.loads(raw)

        # 验证必要字段
        task_type = data.get("task_type", "general_chat")
        if task_type not in _TASK_KEYWORDS and task_type != "general_chat":
            logger.warning(f"未知 task_type: {task_type}，降级")
            return None

        return StructuredIntent(
            task_type=task_type,
            target_chapter=data.get("target_chapter"),
            complexity=data.get("complexity", "medium"),
            tone=data.get("tone", ""),
            context_needs=data.get("context_needs", []),
            summary=data.get("summary", user_input[:100]),
            warnings=data.get("warnings", []),
            confidence=data.get("confidence", 0.5),
        )

    except json.JSONDecodeError as e:
        logger.warning(f"Intent Parser JSON 解析失败: {e}")
        return None
    except Exception as e:
        logger.warning(f"Intent Parser LLM 调用失败: {e}")
        return None


# ═══════════════════════════════════════════════════════════
# 统一入口
# ═══════════════════════════════════════════════════════════

async def parse_intent(
    user_input: str,
    state: Dict[str, Any],
    llm_provider=None,
) -> StructuredIntent:
    """解析用户意图

    路径：
    1. 简单查询（"第50章讲了什么"）→ 启发式降级（零 LLM 成本）
    2. 复杂任务 → LLM 解析（200 tokens）
    3. LLM 失败 → 启发式降级

    Args:
        user_input: 用户输入
        state: AgentState 字典（用于获取章节状态）
        llm_provider: LLM 提供商（可选，无则走全降级）

    Returns:
        StructuredIntent
    """
    # 获取作品状态
    total_chapters = 0
    last_chapter_title = ""
    try:
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        from app.services.project.project_context import project_context

        pp = project_context.get_project_path()
        if pp:
            total_chapters = get_total_chapters(pp)
            if total_chapters > 0:
                meta = get_chapter_metadata_fresh(pp, total_chapters)
                last_chapter_title = meta.get("title") or f"第{total_chapters}章"
    except Exception:
        pass

    # 简单查询 → 直接走启发式降级（零 LLM 成本）
    is_simple = (
        len(user_input) < 80
        and user_input.startswith(("第", "查", "找"))
        and not any(kw in user_input for kw in ["写", "重写", "续写", "润色", "分析"])
    )
    if is_simple:
        intent = _heuristic_parse(user_input, total_chapters)
        intent.confidence = 0.4
        logger.info(f"🧠 Intent(heuristic): {intent.task_type}, conf={intent.confidence:.2f}")
        return intent

    # 复杂任务 → LLM 解析
    intent = await _llm_parse(user_input, total_chapters, last_chapter_title, llm_provider)

    # LLM 失败或置信度过低 → 降级
    if intent is None or intent.confidence < 0.3:
        fallback = _heuristic_parse(user_input, total_chapters)
        if intent:
            fallback.warnings.append(f"LLM 置信度低({intent.confidence:.2f})，使用启发式降级")
        source = "llm" if intent else "heuristic(fallback)"
        logger.info(f"🧠 Intent({source}): {fallback.task_type}, conf={fallback.confidence:.2f}")
        return fallback

    logger.info(f"🧠 Intent(llm): {intent.task_type}, conf={intent.confidence:.2f}, needs={intent.context_needs}")
    return intent
