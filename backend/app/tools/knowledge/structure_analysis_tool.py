"""
聚合结构分析 — 跨章节模式发现与节奏评估

对标 oh-story 的 Stage 3 聚合分析（节奏地图/情绪曲线/供需循环）。
从所有 L1 JSON 中聚合数据，输出跨章节的模式报告。

核心能力：
1. 节奏地图 — 爽点间隔、压抑-释放周期、冲突密度
2. 情绪曲线 — 各章情绪强度变化趋势（数据源：L1 的 `emotional_engine`，见 §E6）
3. 结构评估 — 开篇三章的冲突/悬念密度、角色出场频率

⚠️ 本节各读数都受"L1 里到底有没有那一格"支配：**没测到不许印成测到 0**（§E6 不变量 2），
所以每一节都带覆盖率申报。"黄金三章"这个名字不在这里 —— 它的判据只住在
`rules/golden_three_chapters.json`（单一产地，契约 5）。
"""

import json
import re
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.entitlements import check_feature
from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id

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
    from app.services.summary.l1_coverage import live_l1_files

    position_by_no = {e.chapter_no: e.order for e in chapter_utils.list_chapters(project_path)}
    if not position_by_no:
        return []

    # 解析范围
    start, end = 1, 99999
    if chapter_range:
        m = re.match(r'(\d+)\s*-\s*(\d+)', chapter_range)
        if m:
            start, end = int(m.group(1)), int(m.group(2))

    # 枚举经 `live_l1_files`（单一口）：已删章节留下的孤儿索引不该进跨章统计，
    # 而这条判据不许这里再算一遍 —— 改造前六处各算一次就有六个答案（P0-a）。
    files, _orphans = live_l1_files(project_path)

    results = []
    for fp in files:
        chapter_no = parse_id(fp.stem)
        order = position_by_no.get(chapter_no) if chapter_no is not None else None
        if order is None:
            # 编号解析不出（文件名不是规范 chapter_NNNNN）—— 不该进跨章统计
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


def _emotion_coverage(chapters: List[Dict]) -> Tuple[int, int]:
    """有多少章真的带着 `emotional_engine`。

    §E6 的不变量 2：**"没测到"与"测到 0"是两件事**。这一层曾被提取链上的三道白名单吞掉
    （提示词要它、schema 不认它、两份落盘白名单没点它），而本工具的"高强度章节（情绪≥7）: 0 章"
    把那件**从没发生过的观察**印成了一条关于这本书的统计 —— 模型会照着它对作者说"你的书很平"。
    """
    total = len(chapters)
    have = sum(
        1 for ch in chapters
        if isinstance(ch.get("emotional_engine"), dict) and ch.get("emotional_engine")
    )
    return have, total


def _coverage_phrase(have: int, total: int) -> str:
    """把覆盖率念成一句作者能懂、模型不会误读的话。"""
    if total == 0:
        return "没有可用的 L1 章节"
    if have == 0:
        return f"这一层 {total} 章**全都没有数据**（提取时没落盘，不代表「这本书没有情绪设计」）"
    if have < total:
        return f"只有 {have}/{total} 章带着这一层，下面的数字按这 {have} 章算"
    return f"{have}/{total} 章都有数据"


def _analyze_rhythm(chapters: List[Dict]) -> Dict:
    """分析节奏 — 爽点间隔、冲突密度、情绪变化

    冲突一侧的数据源是 L1 的 `tree_data.conflicts`（一直在落盘），情绪一侧是 `emotional_engine`
    （§E6：提示词一直在要，落盘链上三道白名单都没点它）。两者覆盖率不同，所以**分开申报**：
    "这本书 0 个高强度章节"与"这一层没有数据"是两句话，这里只许说后一句当后一句成立。
    """
    if not chapters:
        return {"summary": "无数据", "detail": {}}

    have, total = _emotion_coverage(chapters)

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
        ee = ch.get("emotional_engine")
        if isinstance(ee, dict) and ee:
            intensity = ee.get("intensity")
            # 判不准时 schema 给的是 None；**不许**把 None 当 0 用 ——
            # 那样这一章会被算进"情绪平缓段"，等于系统替作者编了一次"这几章很平"。
            if isinstance(intensity, (int, float)):
                emotion_scores.append({"chapter": order, "intensity": intensity,
                                        "emotion": ee.get("core_emotion") or "—"})
                if intensity >= 7:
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
    if have == 0:
        trend = f"没有数据 —— {total} 章都不带 `emotional_engine`（这一层没落盘，不代表情绪持平）"
    elif len(emotion_scores) >= 3:
        first_avg = sum(e["intensity"] for e in emotion_scores[:3]) / 3
        last_avg = sum(e["intensity"] for e in emotion_scores[-3:]) / 3
        trend = "上升" if last_avg - first_avg > 1 else ("下降" if first_avg - last_avg > 1 else "持平")
    else:
        trend = f"带数据的章不足 3 章（{len(emotion_scores)}/{total}），算不出趋势"
    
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
        "emotion_coverage": {"have": have, "total": total},
    }


def _analyze_opening_density(chapters: List[Dict]) -> str:
    """开篇三章的**冲突与悬念计数**。

    ⚠️ 这里刻意不叫"黄金三章"（§E6 契约 5：一个名字一个产地）——
    `rules/golden_three_chapters.json` 才是那条铁律的唯一产地。下面这两条只数得出
    **冲突条数与悬念条数**，铁律要的触点、性格锚点、爽点爆发它一条都判不了；
    要按铁律走就得 `read_file` 那份规则，而不是把这份计数当成那次体检。
    （旧版这里叫什么、宣称过哪几条从未实现的检查，事故记录在
    `docs/harness-alignment.md` §E6 与 `tests/test_l1_extraction_contract.py` ——
    刻意不抄进源码：抄进来之后，"未实现的宣称不许回来"那条判据就会抓到自己的证词。）
    """
    if len(chapters) < 3:
        return "数据不足（需要至少 3 章 L1 数据）"
    
    lines = ["### 开篇三章密度（冲突与悬念计数，不是黄金三章铁律）", ""]

    have, total = _emotion_coverage(chapters[:3])
    
    for i, ch in enumerate(chapters[:3]):
        order = ch["order"]
        title = ch["title"]
        events = ch.get("events", [])
        conflicts = ch.get("conflicts", [])
        loops = ch.get("open_loops", [])
        ee = ch.get("emotional_engine")
        ee = ee if isinstance(ee, dict) else {}
        
        lines.append(f"**第{order}章「{title}」**")
        lines.append(f"- 事件数: {len(events)}")
        lines.append(f"- 冲突数: {len(conflicts)}")
        lines.append(f"- 待回收悬念: {len(loops)}")
        if have:
            # 只有这一层真落了盘才念它；强度判不准是 None，念"未测到"而不是"-"当数值
            intensity = ee.get("intensity")
            lines.append(f"- 读者钩子: {ee.get('reader_hook') or '这一章没测到'}")
            lines.append(
                f"- 情绪强度: {intensity if isinstance(intensity, (int, float)) else '这一章没测到'}"
            )
        
        lines.append("")
    
    # 总体评分
    total_conflicts = sum(len(ch.get("conflicts", [])) for ch in chapters[:3])
    total_loops = sum(len(ch.get("open_loops", [])) for ch in chapters[:3])
    
    status = []
    if total_conflicts >= 2:
        status.append("✅ 前三章冲突条数达标（≥2）")
    else:
        status.append("⚠️ 前三章冲突条数偏低（<2）")
    if total_loops >= 1:
        status.append("✅ 前三章有登记的待回收悬念")
    else:
        status.append("⚠️ 前三章没有登记待回收悬念")
    if have == 0:
        status.append(
            "ℹ️ 读者钩子与情绪强度：这三章都没有数据（`emotional_engine` 没落盘），"
            "所以这里**不能**判断开篇有没有钩子 —— 要按铁律判，读 rules/golden_three_chapters.json"
        )
    elif have < 3:
        status.append(f"ℹ️ 读者钩子/情绪强度只有 {have}/3 章有数据，下面这两条按这 {have} 章念")
    
    lines.append("**小结**")
    for s in status:
        lines.append(s)
    
    return "\n".join(lines)


def _analyze_emotional_curve(chapters: List[Dict]) -> str:
    """情绪曲线：逐章的核心情绪 / 强度 / 触发模式 + 情绪类型分布。

    数据源只有一个 —— L1 的 `emotional_engine`（§E6）。这一层曾被提取链上的三道白名单
    一路吞到盘外，所以这里**必须先报覆盖率**：一张只有表头的空表会被模型读成
    "这本书情绪没有起伏"，而真相是"系统从没测过"。两句话给作者的行动完全不同。
    """
    if not chapters:
        return "无数据"

    have, total = _emotion_coverage(chapters)
    lines = ["### 情绪曲线", "", f"- 数据覆盖：{_coverage_phrase(have, total)}"]
    if have == 0:
        lines += [
            "",
            "这一层没有逐章数据，**下面不给曲线、不给分布、不给结论**。",
            "要补：对目标章节调 `extract_chapter_l1`（正文改过会自动重提取）。",
        ]
        return "\n".join(lines)

    lines += ["", "| 章 | 核心情绪 | 强度 | 触发模式 |", "|---|---------|------|---------|"]
    
    for ch in chapters:
        ee = ch.get("emotional_engine")
        if not isinstance(ee, dict) or not ee:
            continue
        
        order = ch["order"]
        # 判不准的项念"未测到"，不许拿一个默认值冒充一次观察
        emotion = ee.get("core_emotion") or "未测到"
        intensity = ee.get("intensity")
        pattern = (ee.get("trigger_pattern") or "未测到")[:30]
        lines.append(
            f"| {order} | {emotion} | "
            f"{intensity if isinstance(intensity, (int, float)) else '未测到'} | {pattern} |"
        )
    
    # 情绪类型分布
    emotion_types = {}
    for ch in chapters:
        ee = ch.get("emotional_engine")
        if isinstance(ee, dict) and ee:
            e = ee.get("core_emotion")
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
    # 键名写清楚是**章位**（order）不是身份号：整张表里流过的只有 `ch["order"]`，
    # 而"最近出场"是要念给模型听的第几章 —— 叫 `last_chapter` 会让下一个读代码的人
    # 以为它和账本/LN 里那个 `last_chapter`（身份号）是同一个东西。
    char_stats = defaultdict(lambda: {"count": 0, "last_order": 0, "types": set()})
    
    for ch in chapters:
        order = ch["order"]
        for ent in ch.get("entities", []):
            name = ent.get("name", "")
            if not name:
                continue
            char_stats[name]["count"] += 1
            char_stats[name]["last_order"] = max(char_stats[name]["last_order"], order)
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
        lines.append(f"| {name} | {types} | {data['count']} | 第{data['last_order']}章 |")
    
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
            # 这一格**不代为提取**（§E6 契约 6）：一次提取 = 一次 LLM 调用，
            # 花的是作者的 key 与额度，必须由作者或模型显式发起。
            # 契约只看调用形状：这里没有提取调用，就是不代为提取。
            return ToolResult(
                success=False,
                error="这些章节还没有 L1 索引，本工具不会替你自动提取（一次提取=一次 LLM 调用）。"
                      "请先对目标章节调 extract_chapter_l1；若章节文件本身也不存在，"
                      "确认 `chapters/chapter_*.md` 的路径再说。"
            )
        
        logger.info(f"📊 聚合分析: {len(chapters)} 章 L1 数据")
        
        if chapter_range:
            range_label = f"第 {chapter_range} 章分析"
        else:
            first_order, last_order = chapters[0]["order"], chapters[-1]["order"]
            range_label = f"第 {first_order}-{last_order} 章分析"
        
        # 2. 节奏分析
        rhythm = _analyze_rhythm(chapters)
        
        # 3. 开篇三章密度
        opening = _analyze_opening_density(chapters)
        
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
        
        # 节奏总览：情绪那一侧必须先问覆盖率（§E6 不变量 2：没测到不许印成测到 0）
        cov = rhythm.get("emotion_coverage") or {}
        have = cov.get("have", 0)
        total_em = cov.get("total", len(chapters))
        lines.append("### 节奏总览")
        lines.append(f"- 情绪趋势: {rhythm.get('trend', '—')}")
        lines.append(f"- 冲突密度: {rhythm.get('conflict_density', 0):.0%}（{rhythm.get('conflict_count', 0)}/{rhythm.get('total_chapters', 1)} 章有冲突）")
        if have == 0:
            lines.append(f"- 高强度章节数 / 爽点间隔: {_coverage_phrase(have, total_em)}，这两项**没有数字**")
        else:
            lines.append(
                f"- 高强度章节（情绪≥7）: {len(rhythm.get('high_emotion_chapters', []))} 章"
                f"（{_coverage_phrase(have, total_em)}）"
            )
        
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
        
        # 开篇三章密度
        lines.append(opening)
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
                "opening_density": opening,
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
        "跨章节聚合分析：节奏地图（冲突密度、爽点间隔、情绪平缓段）、情绪曲线"
        "（各章核心情绪/强度/读者钩子）、开篇三章的冲突与悬念计数、角色出场频率。"
        "一次调用覆盖整本书或指定 chapter_range，不必逐章 read_file 读 L1。"
        "⚠️ 两件事它**做不到**，别说也做不出来："
        "①**不会替你提取** —— 目标章节没有 L1 时它直接报错，需要你显式调 "
        "extract_chapter_l1（一次提取=一次 LLM 调用，花的是作者的额度）；"
        "②**不判「黄金三章铁律」** —— 那条判据只住在 rules/golden_three_chapters.json，"
        "要它就得 read_file 去读；这里给的只是能数的条数。"
        "情绪那一层若没落盘，报告会直说「没有数据」，不会把一个空值报成 0 章。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="chapter_range", type=ParameterType.STRING,
                      description="章节范围（如 '1-30'），不指定则分析全部章节", required=False),
    ],
    function=analyze_structure,
)
