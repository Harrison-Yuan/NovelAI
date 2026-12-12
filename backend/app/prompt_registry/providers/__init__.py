"""上下文段提供者 - 从 state 中提取各类上下文信息

每个提供者是一个纯函数，接收 AgentState 返回格式化的字符串。
异常时返回空字符串，不中断整体渲染流程。
"""

from app.prompt_registry.providers.builtin import (
    current_time_section,
    chapter_context_section,
    character_state_section,
    foundation_section,
    story_so_far_section,
    recent_summaries_section,
    outline_context_section,
    current_context_section,
    rejection_ledger_section,
    quality_debt_section,
    style_baseline_section,
    index_coverage_section,
)

# 所有内置上下文段的注册列表
# 格式: [(section_id, builder_fn), ...]
# 顺序即为渲染时的注入顺序
BUILTIN_SECTIONS: list[tuple[str, callable]] = [
    # 时刻排第一：它是读后面所有段的公共坐标系（"最近三章""上次改的那段"都要靠它定位），
    # 而它是唯一**每轮必变**的一段 —— 正因如此它绝不能漏进 system 前缀（见该段注释）。
    ("current_time", current_time_section),
    ("chapter_context", chapter_context_section),
    ("story_so_far", story_so_far_section),
    ("character_state", character_state_section),
    ("recent_summaries", recent_summaries_section),
    ("outline_context", outline_context_section),
    ("current_context", current_context_section),
    # 退回台账是"现稿投影"那一族的第三条（另两条是 quality_debt / style_baseline）：
    # 作者把那段整个重写掉，这笔账就自动作废，所以不需要 TTL、不需要谁销账。
    ("rejection_ledger", rejection_ledger_section),
    ("quality_debt", quality_debt_section),
    ("style_baseline", style_baseline_section),
    ("index_coverage", index_coverage_section),
    # 地基现状排在最后：它讲的是"盘上有什么/缺什么"，与上面那些"写到哪了"是两类事实，
    # 放末尾不影响前缀缓存命中的那一段（system 静态、这几段在 user turn）。
    ("foundation", foundation_section),
]


def build_context_sections(
    state: dict,
    required_sections: list[str] | None = None,
    optional_sections: list[str] | None = None,
) -> tuple[str, dict[str, str], list[str]]:
    """聚合上下文段

    Args:
        state: AgentState 字典
        required_sections: 必须注入的 section_id 列表（无数据时标记警告）
        optional_sections: 可选注入的 section_id 列表（无数据时静默跳过）

    Returns:
        (合并后的上下文文本, {section_id: 文本}, 被跳过的 section_id 列表)
    """
    if required_sections is None:
        required_sections = []
    if optional_sections is None:
        optional_sections = []

    section_map = {sid: fn for sid, fn in BUILTIN_SECTIONS}
    active_ids = set(required_sections + optional_sections)
    result: dict[str, str] = {}
    dropped: list[str] = []

    for section_id in BUILTIN_SECTIONS:
        sid = section_id[0]
        fn = section_id[1]
        if sid not in active_ids:
            continue

        try:
            text = fn(state)
            if text:
                result[sid] = text
            else:
                if sid in required_sections:
                    dropped.append(sid)
                # optional 的静默跳过
        except Exception:
            if sid in required_sections:
                dropped.append(sid)

    # 按注册顺序拼接
    ordered_texts = [result[sid] for sid, _ in BUILTIN_SECTIONS if sid in result]
    merged = "\n".join(ordered_texts)
    return merged, result, dropped
