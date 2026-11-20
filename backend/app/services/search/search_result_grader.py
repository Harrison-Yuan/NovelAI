"""
搜索结果分级标注 — 三段分级（借鉴 AI_NovelGenerator）

对向量搜索/实体搜索命中的章节结果按时间距离标注使用建议：

- 距离 ≤ 2 章 → ⚠️ 近期内容，避免直接引用（易导致自我重复）
- 距离 3-5 章 → 🔄 可参考但需改写 30% 以上
- 距离 > 5 章 → ✅ 可自由引用核心设定

设计意图：防止 Agent 在续写时照抄最近章节，同时保留远期内容的合法引用价值。
"""

from typing import List, Dict

# ─── 分级标签 ───

class Grade:
    WARN = "warn"        # ≤2 章：近期内容，避免直接引用
    REWRITE = "rewrite"  # 3-5 章：可参考但需改写
    OK = "ok"            # >5 章：可自由引用

_GRADE_LABELS = {
    Grade.WARN: "⚠️ 近期内容，避免直接引用原文，使用摘要或改写 60% 以上",
    Grade.REWRITE: "🔄 可参考但需改写 30% 以上，禁止原文照搬",
    Grade.OK: "✅ 可自由引用核心设定、人物、情节",
}


def grade_search_results(
    results: List[Dict],
    current_order: int,
) -> List[Dict]:
    """对搜索结果按时间距离标注使用建议

    Args:
        results: 搜索结果列表，每项需带 order 字段（读取位置）。
                 没有 order 的条目原样返回、不标注——分级刻意不再"猜"章节位置：
                 过去它会用正则从 chapter_id 里抠数字，而那里的数字是不可变编号，
                 删过章的书写到第 180 章时编号可能是 240，距离算错方向。
        current_order: 当前正在创作/查看的章节的读取位置（1-based）

    Returns:
        带 grade 字段的结果列表
    """
    if not results or current_order <= 0:
        return results

    for r in results:
        chap_order = r.get("order")
        if not isinstance(chap_order, int) or isinstance(chap_order, bool):
            r["grade"] = Grade.OK
            r["grade_label"] = ""
            continue

        distance = current_order - chap_order

        if distance <= 2:
            r["grade"] = Grade.WARN
            r["grade_label"] = _GRADE_LABELS[Grade.WARN]
        elif distance <= 5:
            r["grade"] = Grade.REWRITE
            r["grade_label"] = _GRADE_LABELS[Grade.REWRITE]
        else:
            r["grade"] = Grade.OK
            r["grade_label"] = ""

    return results


def grade_label_for_distance(distance: int) -> str:
    """根据距离返回对应的使用建议标签"""
    if distance <= 2:
        return _GRADE_LABELS[Grade.WARN]
    elif distance <= 5:
        return _GRADE_LABELS[Grade.REWRITE]
    return ""
