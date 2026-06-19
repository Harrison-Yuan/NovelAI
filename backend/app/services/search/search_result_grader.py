"""
搜索结果分级标注 — 三段分级（借鉴 AI_NovelGenerator）

对向量搜索/实体搜索命中的章节结果按时间距离标注使用建议：

- 距离 ≤ 2 章 → ⚠️ 近期内容，避免直接引用（易导致自我重复）
- 距离 3-5 章 → 🔄 可参考但需改写 30% 以上
- 距离 > 5 章 → ✅ 可自由引用核心设定

设计意图：防止 Agent 在续写时照抄最近章节，同时保留远期内容的合法引用价值。
"""

from typing import List, Dict, Optional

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
    current_chapter_order: int,
) -> List[Dict]:
    """对搜索结果按时间距离标注使用建议
    
    Args:
        results: 搜索结果列表，每项需包含 chapter_order 或 chapter_num 字段
        current_chapter_order: 当前正在操作/查看的章节序号（如 201）
        
    Returns:
        带 grade 字段的结果列表
    """
    if not results or current_chapter_order <= 0:
        return results
    
    for r in results:
        chap_order = _extract_chapter_order(r)
        if chap_order is None:
            r["grade"] = Grade.OK
            r["grade_label"] = ""
            continue
        
        distance = current_chapter_order - chap_order
        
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


def _extract_chapter_order(result: Dict) -> Optional[int]:
    """从结果中提取章节序号"""
    order = result.get("chapter_order") or result.get("chapter_num")
    if order is None:
        # 尝试从 chapter_id 中解析: "chapter_00201" → 201
        cid = result.get("chapter_id", "")
        import re
        m = re.search(r'(\d+)', str(cid))
        if m:
            order = int(m.group(1))
    try:
        return int(order) if order is not None else None
    except (ValueError, TypeError):
        return None
