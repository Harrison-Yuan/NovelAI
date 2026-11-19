"""
扫榜引擎 — 市场趋势分析与选题决策

对标 oh-story-claudecode 的 /story-long-scan + /story-short-scan。
不做 CDP 爬虫（维护成本高），用 WebSearch 搜索 + 结构化整理替代。

核心流程（对标 oh-story 扫榜脚本）：
1. WebSearch 收集榜单数据（替代 fanqie-rank-scraper.js / qidian-rank-scraper.js）
2. 从搜索结果中提取结构化信息（替代 buildBookListJS + fetchDetails）
3. 整理为结构化市场分析报告（对标 scan-output-format.md）
4. 输出选题决策（对标 topic-decision.md）
"""

import re
from typing import Optional, Dict, List
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ToolCategory, ParameterType, RiskLevel,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════
# 搜索查询（按平台）
# ═══════════════════════════════════════════════════

PLATFORM_SEARCH_QUERIES = {
    "qidian": "起点中文网 2026 热门小说 排行榜 畅销 月票",
    "fanqie": "番茄小说 2026 热门 畅销 排行榜 在读人数",
    "jjwxc": "晋江文学城 2026 热门 畅销 排行榜 积分",
    "zhihu": "知乎盐选 2026 热门短篇 排行 盐言",
    "general": "2026 中国网络小说 热门题材 市场趋势",
}


# ═══════════════════════════════════════════════════
# 结构化提取（对标脚本的 extractBookList / fetchDetails）
# ═══════════════════════════════════════════════════

def _parse_book_entries(text: str) -> List[Dict[str, str]]:
    """从搜索结果中提取作品信息
    
    对标 oh-story 脚本的 extractBookList + normalizeMobileBook。
    不做浏览器 eval，而是从文本中正则提取。
    
    Args:
        text: WebSearch 返回的文本内容
        
    Returns:
        [{"title": "...", "author": "...", "genre": "...", "reads": "...", "form": "连载中"}]
    """
    books = []
    
    # 模式1: 编号列表 + 书名 + 作者格式
    # "1.《书名》- 作者名 · 题材 · 状态"
    pattern1 = re.compile(
        r'(?:^|\n)\s*(?:\d+[.、]|#\s*)\s*[《「]([^》」]+)[》」]\s*[-—–·]+\s*([^·\n]+?)(?:·([^·\n]+))?(?:·([^·\n]+))?',
        re.MULTILINE
    )
    for m in pattern1.finditer(text):
        title = m.group(1).strip()
        author = m.group(2).strip().rstrip('·-— ')
        genre = m.group(3).strip().rstrip('·-— ') if m.group(3) else ""
        status = m.group(4).strip() if m.group(4) else ""
        if title and len(title) > 1:
            books.append({
                "title": title,
                "author": author,
                "genre": genre,
                "status": status or "未知",
                "reads": "",
                "rank": len(books) + 1,
            })
    
    # 模式2: 搜索摘要中的书名信息
    pattern2 = re.compile(
        r'[《「]([^》」]{2,30})[》」]\s*(?:作者[：:]?\s*([^\s，,]{1,12}))?',
        re.MULTILINE
    )
    if not books:  # pattern1 未命中时才用 pattern2
        for m in pattern2.finditer(text):
            title = m.group(1).strip()
            author = m.group(2).strip() if m.group(2) else "未知"
            books.append({
                "title": title,
                "author": author,
                "genre": "",
                "status": "未知",
                "reads": "",
                "rank": len(books) + 1,
            })
    
    # 去重
    seen = set()
    unique = []
    for b in books:
        key = b["title"][:10]
        if key not in seen:
            seen.add(key)
            unique.append(b)
    
    return unique[:30]


def _extract_reads(text: str) -> str:
    """提取阅读量/热度（对标 fmtReads / fmtWords）"""
    # "在读 12.5万" / "阅读 100万+" / "收藏 50万"
    patterns = [
        r'在读\s*(\d+\.?\d*\s*[万亿]?)',
        r'阅读\s*(\d+\.?\d*\s*[万亿]?)',
        r'收藏\s*(\d+\.?\d*\s*[万亿]?)',
        r'热度\s*(\d+\.?\d*\s*[万亿]?)',
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            return m.group(0)
    return ""


def _extract_trends(text: str) -> List[Dict[str, str]]:
    """从搜索结果中提取题材趋势"""
    genres = {}
    genre_patterns = [
        (r'(\S{2,4})\s*(?:热度|排行|排名)\s*[：:]*\s*(\d+)', "rank"),
        (r'(\S{2,4})\s*[（(]\s*(上升|热门|稳定|下降|饱和)\s*[）)]', "trend"),
        (r'(\S{2,4})\s*题材\s*[：:]*\s*(\S+)', "label"),
    ]
    
    for pattern, field in genre_patterns:
        for m in re.finditer(pattern, text):
            genre = m.group(1)
            value = m.group(2)
            if genre not in genres:
                genres[genre] = {"name": genre, "count": 0}
            if field == "rank":
                genres[genre]["count"] += 1
            elif field == "trend":
                genres[genre]["trend"] = value
            elif field == "label":
                genres[genre]["label"] = value
    
    return list(genres.values())[:15]


def _format_reads(count_str: str) -> str:
    """格式化阅读量（对标脚本 fmtReads）"""
    if not count_str:
        return "未知"
    m = re.match(r'(\d+\.?\d*)\s*([万亿]?)', count_str.replace(",", ""))
    if not m:
        return count_str[:10]
    num = float(m.group(1))
    unit = m.group(2)
    if unit == "亿":
        num *= 1e4
    elif unit == "" and num > 10000:
        num = num / 1e4
        unit = "万"
    return f"{num:.1f}{unit}" if unit else str(int(num))


# ═══════════════════════════════════════════════════
# 构建报告（对标 scan-output-format.md）
# ═══════════════════════════════════════════════════

def _build_scan_report(
    books: List[Dict], 
    genres: List[Dict],
    platform: str,
    genre_hint: str
) -> str:
    """构建扫榜报告
    
    格式对标 oh-story 的 scan-output-format.md：
    - 来源 + 抓取时间 + 条目数
    - 每本书的标题/作者/题材/状态/简介
    - 市场趋势分析
    """
    from app.core.clock import file_stamp, now

    platform_names = {
        "qidian": "起点中文网", "fanqie": "番茄小说",
        "jjwxc": "晋江文学城", "zhihu": "知乎盐选",
    }
    platform_name = platform_names.get(platform, platform or "综合")
    # 抓取时间走唯一产地（`app/core.clock`）并**带偏移**。这里原先是裸的
    # `datetime.now().strftime("%Y-%m-%d %H:%M")` —— 一份不带口径的时刻，而这一行的用途
    # 恰恰是让作者判断"这榜是今天的还是缓存的"。作者问「几点啦」那次，他拿到的矛盾缓存页
    # 就是这类判断的下游：时刻说不清自己是谁，就没法用来比较新旧。
    stamp = file_stamp()
    date_compact = now().strftime("%Y%m%d")
    
    lines = [
        f"# {platform_name} · 市场扫描",
        "",
        "- 抓取方式：WebSearch",
        f"- 抓取时间：{stamp}",
        f"- 条目数：{len(books)}",
        f"- 搜索方向：{genre_hint or '综合'}",
        "",
        "---",
        "",
    ]
    
    # ── 榜单作品 ──
    if books:
        lines.append("## 📚 热门作品")
        lines.append("")
        for b in books[:15]:
            lines.append(f"### #{b['rank']} {b['title']}")
            meta = [b["author"]]
            if b["genre"]:
                meta.append(b["genre"])
            meta.append(b["status"])
            lines.append(f"*{' · '.join(meta)}*")
            if b["reads"]:
                lines.append(f"**热度：** {b['reads']}")
            lines.append("")
    
    # ── 市场趋势 ──
    if genres:
        lines.append("## 📊 题材趋势")
        lines.append("")
        lines.append("| 题材 | 出现频率 | 趋势 | 建议 |")
        lines.append("|------|---------|------|------|")
        for g in genres[:10]:
            count = g.get("count", "—")
            trend = g.get("trend", "—")
            g_name = g.get("name", g_name if (g_name := g.get("name")) else "?")
            suggestion = {
                "上升": "✅ 推荐", "热门": "⚠️ 竞争大",
                "稳定": "✅ 可做", "下降": "❌ 避坑",
                "饱和": "❌ 避坑",
            }.get(trend, "—")
            lines.append(f"| {g_name} | {count} | {trend} | {suggestion} |")
        lines.append("")
    
    # ── 选题建议 ──
    top_genres = [g for g in genres if g.get("trend") in ("上升", "稳定")]
    lines.append("## 🎯 选题建议")
    lines.append("")
    
    if top_genres:
        lines.append("### 推荐方向")
        for i, g in enumerate(top_genres[:3], 1):
            g_name = g.get("name", f"题材{i}")
            lines.append(f"{i}. **{g_name}** — 趋势{g.get('trend', '稳定')}，竞争适中")
    else:
        lines.append("请基于上方榜单数据，结合个人优势选择题材方向。")
    
    lines.append("")
    lines.append("### 避坑提醒")
    lines.append("- 注意区分「真热门」和「刷榜作品」：高阅读量+高互动率才是真实热度")
    lines.append("- 饱和题材慎入：如果榜单前20有超过一半是同一题材，新人很难出彩")
    lines.append("- 搜索数据有时效性：榜单数据来自 WebSearch，建议定期复查")
    
    # ── 原始数据（供 LLM 进一步分析）─
    lines.append("")
    lines.append("---")
    lines.append(f"*报告生成：{stamp} · 来源：WebSearch · 建议保存为 `扫榜_{date_compact}.md`*")
    
    return "\n".join(lines)


# ═══════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════

async def scan_market(
    search_results: Optional[str] = None,
    target_platform: Optional[str] = None,
    genre_hint: Optional[str] = None,
    output_file: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """市场趋势扫榜分析

    Args:
        search_results: WebSearch 返回的原始文本（可选，不传则返回搜索框架）
        target_platform: 目标平台（qidian/fanqie/jjwxc/zhihu）
        genre_hint: 题材方向提示（如"都市""玄幻""甜宠"）
        output_file: 可选，报告输出路径（如"扫榜_20260626.md"）
    Returns:
        ToolResult 包含结构化市场分析报告
    """
    try:
        # ── 无搜索结果 → 只把该搜的关键词给回去 ──
        # 这里曾经返回一份"搜索指引"教程（第一步做什么、第二步做什么、怎么再调我）。
        # 那属于能力的 L2 说明书，产地是 `prompts/capabilities/market-scan.json`，
        # 由 `use_capability` 装载 —— 工具复述一遍就是第二份副本，两份会各说各话。
        # 缺参数时该给的只有参数：缺什么、建议用什么词去搜。
        if not search_results:
            queries = []
            if target_platform:
                queries.append(PLATFORM_SEARCH_QUERIES.get(target_platform, target_platform))
            else:
                queries.append(PLATFORM_SEARCH_QUERIES["general"])
                queries.append(PLATFORM_SEARCH_QUERIES.get("fanqie", ""))
            if genre_hint:
                queries.append(f"{genre_hint} 2026 网络小说 热门 市场趋势")
            queries = [q for q in queries[:3] if q]

            query_list = "\n".join(f'  {i + 1}. "{q}"' for i, q in enumerate(queries))
            return ToolResult(
                success=True,
                data={"queries": queries, "phase": "search_needed"},
                message=(
                    "缺 search_results：本工具只解析文本、不联网。\n"
                    "先用 web_search 搜这几条，再把搜索结果原文整段传回来：\n"
                    f"{query_list}"
                ),
            )

        # ── 有搜索结果 → 提取结构化数据 ──
        logger.info(f"📊 开始分析搜索结果: {len(search_results)} 字符, platform={target_platform}")

        # Step 1: 提取作品条目（对标脚本 extractBookList）
        books = _parse_book_entries(search_results)
        
        # Step 2: 补充阅读量（对标脚本 fetchDetails）
        for book in books:
            if not book.get("reads"):
                # 在原始文本中搜索这个书名附近的阅读量
                title = book["title"]
                idx = search_results.find(title)
                if idx >= 0:
                    context = search_results[max(0, idx-50):idx+len(title)+100]
                    book["reads"] = _format_reads(_extract_reads(context))
        
        # Step 3: 提取题材趋势（对标 topic-decision.md）
        genres = _extract_trends(search_results)
        
        # Step 4: 构建报告（对标 scan-output-format.md）
        report = _build_scan_report(books, genres, target_platform or "", genre_hint or "")
        
        # Step 5: 可选保存到文件
        if output_file:
            try:
                from pathlib import Path
                from app.langgraph_agent.run_context import current_project_path
                pp = current_project_path()
                if pp:
                    fp = Path(pp) / output_file
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_text(report, encoding="utf-8")
                    logger.info(f"📊 扫榜报告已保存: {output_file}")
            except Exception as e:
                logger.warning(f"⚠️ 扫榜报告保存失败: {e}")

        return ToolResult(
            success=True,
            data={
                "platform": target_platform,
                "book_count": len(books),
                "genre_count": len(genres),
                "output_file": output_file,
            },
            message=report,
        )

    except Exception as e:
        logger.error(f"❌ scan_market 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"扫榜失败: {str(e)}")


scan_market_tool = Tool(
    name="scan_market",
    description=(
        "**解析**已抓到的榜单文本，提取热门作品/题材趋势并生成选题决策报告。"
        "本工具自己不联网 —— 搜索结果必须由你先用 web_search 取到、再整段传进来；"
        "缺 search_results 时它只会把该搜的关键词回给你，不会给出任何市场结论。"
        "两步流程（先搜后整理）与产出要求见能力 market-scan 的说明，"
        "用 use_capability(capability_id='market-scan') 装载。"
    ),
    category=ToolCategory.INSPECT,
    # ⚠️ 刻意留 LOW，不是漏标。判据见 `tools/loop_guard.py:56`：
    # 「category ∈ READ 类 **且** risk_level == LOW」才算无害、才允许同轮并发。
    # 标成 MEDIUM 不会触发任何审批（`approval_required` 是另一个字段），
    # 却会把它从并发集里踢出去 —— 而它落盘只发生在模型自选 output_file 时，
    # 是偶发路径。拿一条常见路径的并发去换一条偶发路径的标注整齐，不是好买卖。
    # 对照：每次都写正文的那几个工具（write_file / edit_file）标的就是 MEDIUM。
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(name="search_results", type=ParameterType.STRING,
                      description="web_search 返回的原始文本。不传则只回该搜哪些关键词",
                      required=False),
        ToolParameter(name="target_platform", type=ParameterType.STRING,
                      description="目标平台（qidian/fanqie/jjwxc/zhihu）", required=False),
        ToolParameter(name="genre_hint", type=ParameterType.STRING,
                      description="题材提示", required=False),
        ToolParameter(name="output_file", type=ParameterType.STRING,
                      description="可选，报告输出路径（如'扫榜_20260626.md'）", required=False),
    ],
    function=scan_market,
)
