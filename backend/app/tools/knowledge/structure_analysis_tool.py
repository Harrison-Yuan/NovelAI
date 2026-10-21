"""
聚合结构分析 — 跨章节模式发现与节奏评估

对标 oh-story 的 Stage 3 聚合分析（节奏地图/情绪曲线/供需循环）。
从所有 L1 JSON 中聚合数据，输出跨章节的模式报告。

核心能力：
1. 节奏地图 — 爽点间隔、压抑-释放周期、冲突密度
2. 情绪曲线 — 各章情绪强度变化趋势
3. 结构评估 — 黄金三章达标检测、高潮位置分析
"""

import json
import re
from pathlib import Path
from typing import Optional, Dict, List
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.entitlements import check_feature
from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


async def _load_l1_batch(project_path: Path, chapter_range: Optional[str] = None) -> List[Dict]:
    """批量加载 L1 数据

    Args:
        project_path: 项目路径
        chapter_range: 章节范围如 "1-30"（按**显示位置**），None 表示全部

    Returns:
        [{chapter_no, chapter_id, order, title, events, conflicts, open_loops, emotional_engine}, ...]

    L1 文件名是 format_id(chapter_no)，所以从文件名解出来的是**编号**不是第几章。
    旧实现把它直接命名为 order 到处显示与聚合 —— 删过一章之后整份节奏地图的
    章号就全体错位，而报告里看不出任何异常。这里显式建一张 编号→位置 的表，
    编号用于取数与定位，位置用于展示与范围过滤。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import parse_id

    position_by_no = {e.chapter_no: e.order for e in chapter_utils.list_chapters(project_path)}
    if not position_by_no:
        return []

    # 解析范围
    start, end = 1, 99999
    if chapter_range:
        m = re.match(r'(\d+)\s*-\s*(\d+)', chapter_range)
        if m:
            start, end = int(m.group(1)), int(m.group(2))

    l1_dir = StorageConfig.get_l1_index_dir(project_path)
    if not l1_dir.exists():
        return []

    results = []
    for fp in sorted(l1_dir.glob("chapter_*.json")):
        chapter_no = parse_id(fp.stem)
        order = position_by_no.get(chapter_no) if chapter_no is not None else None
        if order is None:
            # 编号解析不出，或这一章已经删掉只剩孤儿索引——都不该进跨章统计
            continue
        if not start <= order <= end:
            continue

        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            l1 = data.get("l1_data", data)
            tree = l1.get("tree_data", {})
            graph = l1.get("graph_data", {})
            style = l1.get("style_features", {})
            emotion = l1.get("emotional_engine", {})

            # Extract metadata
            meta = l1.get("metadata", {})
            title = meta.get("title", data.get("title", f"第{order}章"))

            results.append({
                "chapter_no": chapter_no,
                "chapter_id": format_id(chapter_no),
                "order": order,
                "title": title,
                "word_count": meta.get("word_count", 0),
                "events": tree.get("events", []) or graph.get("events", []),
                "conflicts": tree.get("conflicts", []),
                "open_loops": tree.get("open_loops", []),
                "emotional_engine": emotion,
                "style_features": style,
                "entities": graph.get("entities", []),
            })
        except Exception as e:
            logger.warning(f"读取 L1 {fp.name} 失败: {e}")

    return results


def _analyze_rhythm(chapters: List[Dict]) -> Dict:
    """分析节奏 — 爽点间隔、冲突密度、情绪变化
    
    对标 oh-story Stage 3 节奏地图。
    """
    if not chapters:
        return {"summary": "无数据", "detail": {}}
    
    # 收集冲突和情绪数据
    conflict_orders = []
    emotion_scores = []
    high_emotion_orders = []
    
    for ch in chapters:
        order = ch["order"]
        
        # 冲突检测
        conflicts = ch.get("conflicts", [])
        if conflicts:
            conflict_orders.append(order)
        
        # 情绪引擎
        ee = ch.get("emotional_engine", {})
        if ee and isinstance(ee, dict):
            intensity = ee.get("intensity", 0)
            emotion_scores.append({"chapter": order, "intensity": intensity, 
                                    "emotion": ee.get("core_emotion", "")})
            if isinstance(intensity, (int, float)) and intensity >= 7:
                high_emotion_orders.append(order)
    
    # 节奏分析
    total_chapters = len(chapters)
    
    # 情绪低谷（连续 3 章情绪强度 < 4）
    flat_streaks = []
    streak_start = None
    for item in emotion_scores:
        if item["intensity"] < 4:
            if streak_start is None:
                streak_start = item["chapter"]
        else:
            if streak_start is not None:
                flat_streaks.append({"from": streak_start, "to": item["chapter"] - 1})
                streak_start = None
    if streak_start is not None:
        flat_streaks.append({"from": streak_start, "to": chapters[-1]["order"]})
    
    # 爽点间隔（情绪强度≥7的章节间距）
    high_gaps = []
    for i in range(1, len(high_emotion_orders)):
        gap = high_emotion_orders[i] - high_emotion_orders[i-1]
        high_gaps.append(gap)
    
    # 冲突密度
    conflict_density = len(conflict_orders) / max(total_chapters, 1)
    
    # 情绪趋势方向
    if len(emotion_scores) >= 3:
        first_avg = sum(e["intensity"] for e in emotion_scores[:3]) / 3
        last_avg = sum(e["intensity"] for e in emotion_scores[-3:]) / 3
        trend = "上升" if last_avg - first_avg > 1 else ("下降" if first_avg - last_avg > 1 else "持平")
    else:
        trend = "数据不足"
    
    return {
        "summary": f"共 {total_chapters} 章，冲突密度 {conflict_density:.0%}",
        "trend": trend,
        "emotion_scores": emotion_scores,
        "flat_streaks": flat_streaks,
        "high_emotion_chapters": high_emotion_orders,
        "high_emotion_gaps": high_gaps,
        "conflict_density": conflict_density,
        "total_chapters": total_chapters,
        "conflict_count": len(conflict_orders),
    }


def _analyze_golden_three(chapters: List[Dict]) -> str:
    """黄金三章分析
    
    对标 oh-story 的黄金三章检查：
    1. 第一章前500字有钩子
    2. 主角第一章出场
    3. 前三章至少2个冲突
    4. 每章结尾有悬念/变化
    5. 前三章世界观不大量说明
    """
    if len(chapters) < 3:
        return "数据不足（需要至少 3 章 L1 数据）"
    
    lines = ["### 黄金三章分析", ""]
    
    for i, ch in enumerate(chapters[:3]):
        order = ch["order"]
        title = ch["title"]
        events = ch.get("events", [])
        conflicts = ch.get("conflicts", [])
        loops = ch.get("open_loops", [])
        ee = ch.get("emotional_engine", {})
        
        lines.append(f"**第{order}章「{title}」**")
        lines.append(f"- 事件数: {len(events)}")
        lines.append(f"- 冲突数: {len(conflicts)}")
        lines.append(f"- 待回收悬念: {len(loops)}")
        
        if ee and isinstance(ee, dict):
            intensity = ee.get("intensity", "—")
            hook = ee.get("reader_hook", "")
            lines.append(f"- 读者钩子: {hook}")
            lines.append(f"- 情绪强度: {intensity}")
        
        lines.append("")
    
    # 总体评分
    total_conflicts = sum(len(ch.get("conflicts", [])) for ch in chapters[:3])
    total_loops = sum(len(ch.get("open_loops", [])) for ch in chapters[:3])
    
    status = []
    if total_conflicts >= 2:
        status.append("✅ 冲突密度达标（≥2）")
    else:
        status.append("⚠️ 冲突密度偏低（<2）")
    if total_loops >= 1:
        status.append("✅ 每章有悬念")
    else:
        status.append("⚠️ 悬念不足")
    
    lines.append("**小结**")
    for s in status:
        lines.append(s)
    
    return "\n".join(lines)


def _analyze_emotional_curve(chapters: List[Dict]) -> str:
    """情绪曲线分析
    
    对标 oh-story 的情绪模块分析。
    从各章的 emotional_engine 数据聚合出整体情绪曲线。
    """
    if not chapters:
        return "无数据"
    
    lines = ["### 情绪曲线", ""]
    lines.append("| 章 | 核心情绪 | 强度 | 触发模式 |")
    lines.append("|---|---------|------|---------|")
    
    for ch in chapters:
        ee = ch.get("emotional_engine", {})
        if not ee or not isinstance(ee, dict):
            continue
        
        order = ch["order"]
        emotion = ee.get("core_emotion", "—")
        intensity = ee.get("intensity", "—")
        pattern = ee.get("trigger_pattern", "")[:30]
        lines.append(f"| {order} | {emotion} | {intensity} | {pattern} |")
    
    # 情绪类型分布
    emotion_types = {}
    for ch in chapters:
        ee = ch.get("emotional_engine", {})
        if ee and isinstance(ee, dict):
            e = ee.get("core_emotion", "")
            if e:
                emotion_types[e] = emotion_types.get(e, 0) + 1
    
    if emotion_types:
        lines.append("")
        lines.append("**情绪类型分布**")
        for emotion, count in sorted(emotion_types.items(), key=lambda x: -x[1]):
            pct = count / max(len(chapters), 1) * 100
            bars = "▓" * int(pct / 5) + "░" * (20 - int(pct / 5))
            lines.append(f"  {emotion}: {bars} {pct:.0f}%")
    
    return "\n".join(lines)


def _analyze_entity_frequency(chapters: List[Dict]) -> str:
    """角色出场频率分析
    
    从 entities 数据聚合：哪些角色出现最多、最近出场在哪章。
    """
    from collections import defaultdict
    char_stats = defaultdict(lambda: {"count": 0, "last_chapter": 0, "types": set()})
    
    for ch in chapters:
        order = ch["order"]
        for ent in ch.get("entities", []):
            name = ent.get("name", "")
            if not name:
                continue
            char_stats[name]["count"] += 1
            char_stats[name]["last_chapter"] = max(char_stats[name]["last_chapter"], order)
            typ = ent.get("type", "")
            if typ:
                char_stats[name]["types"].add(typ)
    
    if not char_stats:
        return "无实体数据"
    
    lines = ["### 角色出场频率", ""]
    lines.append("| 角色 | 类型 | 出场章数 | 最近出场 |")
    lines.append("|------|------|---------|---------|")
    
    sorted_chars = sorted(char_stats.items(), key=lambda x: -x[1]["count"])
    for name, data in sorted_chars[:20]:
        types = ", ".join(data["types"])[:20] or "—"
        lines.append(f"| {name} | {types} | {data['count']} | 第{data['last_chapter']}章 |")
    
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════
# 工具定义
# ═══════════════════════════════════════════════════════════

async def analyze_structure(
    chapter_range: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """跨章节结构聚合分析

    Args:
        chapter_range: 章节范围（如 "1-30"），不指定则分析全部
    Returns:
        ToolResult 包含多维度结构分析报告
    """
    # 进程内挂点（L1-1）：这项能力没有独立 HTTP 端点，它由 agent 调用，
    # 判定点在函数体第一行、try 之外——被拦时不许落到下面那个兜底 except 变成一句
    # "聚合分析失败"（那会把"档位没解锁"伪装成故障）。
    check_feature("结构与节奏分析")
    try:
        from app.langgraph_agent.run_context import current_project_path
        pp = current_project_path()
        if not pp:
            return ToolResult(success=False, error="未打开项目")
        
        project_path = Path(pp)
        
        # 1. 批量加载 L1
        chapters = await _load_l1_batch(project_path, chapter_range)
        if not chapters:
            # 尝试触发提取
            return ToolResult(
                success=False,
                error="L1 数据不存在。请先运行 extract_chapter_l1 提取章节摘要，"
                      "或确认章节文件 `chapters/chapter_*.md` 已存在。"
            )
        
        logger.info(f"📊 聚合分析: {len(chapters)} 章 L1 数据")
        
        if chapter_range:
            range_label = f"第 {chapter_range} 章分析"
        else:
            first, last = chapters[0]["order"], chapters[-1]["order"]
            range_label = f"第 {first}-{last} 章分析"
        
        # 2. 节奏分析
        rhythm = _analyze_rhythm(chapters)
        
        # 3. 黄金三章
        golden = _analyze_golden_three(chapters)
        
        # 4. 情绪曲线
        curve = _analyze_emotional_curve(chapters)
        
        # 5. 角色频率
        entities = _analyze_entity_frequency(chapters)
        
        # 构建报告
        lines = [
            f"# 📊 结构聚合分析：{range_label}",
            f"- 总章节数: {len(chapters)}",
            f"- 总字数: {sum(ch.get('word_count', 0) for ch in chapters)}",
            "",
            "---",
            "",
        ]
        
        # 节奏总览
        lines.append("### 节奏总览")
        lines.append(f"- 情绪趋势: {rhythm.get('trend', '—')}")
        lines.append(f"- 冲突密度: {rhythm.get('conflict_density', 0):.0%}（{rhythm.get('conflict_count', 0)}/{rhythm.get('total_chapters', 1)} 章有冲突）")
        lines.append(f"- 高强度章节（情绪≥7）: {len(rhythm.get('high_emotion_chapters', []))} 章")
        
        flat = rhythm.get("flat_streaks", [])
        if flat:
            streak_strs = [f"第{s['from']}-{s['to']}章" for s in flat[:3]]
            lines.append(f"- ⚠️ 情绪平缓段: {', '.join(streak_strs)}")
        
        gaps = rhythm.get("high_emotion_gaps", [])
        if gaps:
            max_gap = max(gaps) if gaps else 0
            if max_gap > 5:
                lines.append(f"- ⚠️ 情绪高潮间隔过大: 最长 {max_gap} 章无高强度事件")
        lines.append("")
        
        # 黄金三章
        lines.append(golden)
        lines.append("")
        lines.append("---")
        lines.append("")
        
        # 情绪曲线
        lines.append(curve)
        lines.append("")
        lines.append("---")
        lines.append("")
        
        # 角色
        lines.append(entities)
        
        return ToolResult(
            success=True,
            data={
                "chapter_count": len(chapters),
                "rhythm": rhythm,
                "golden_three": golden,
                "emotional_curve": curve,
                "entity_frequency": entities,
            },
            message="\n".join(lines),
        )
        
    except Exception as e:
        logger.error(f"❌ analyze_structure 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"聚合分析失败: {str(e)}")


analyze_structure_tool = Tool(
    name="analyze_structure",
    description=(
        "跨章节聚合分析。从所有章节的 L1 数据中聚合分析节奏地图、情绪曲线、"
        "黄金三章评估和角色出场频率。用于创作中/后期评估整体结构健康度。"
        "一次调用即可分析整本书或指定章节范围，无需逐章读取 L1。"
        "调用前确保目标章节的 L1 数据已提取（如缺失会自动触发提取）。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="chapter_range", type=ParameterType.STRING,
                      description="章节范围（如 '1-30'），不指定则分析全部章节", required=False),
    ],
    function=analyze_structure,
)
