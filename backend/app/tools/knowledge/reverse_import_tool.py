"""
逆向导入引擎 — 将已有小说还原为可续写工程

对标 oh-story-claudecode 的 /story-import skill。
核心流程：
1. 扫描所有已有章节
2. 对缺失 L1 的章节触发 extract_chapter_l1
3. 从 L1 数据中重建：角色状态 / 伏笔 / 时间线 / 大纲 / 文风
4. 输出完整的追踪文件，Agent 可从下一章直接续写
"""

import json
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, List
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def _scan_existing_chapters(project_path: Path) -> List[Dict[str, Any]]:
    """扫描项目中的已有章节

    直接吃章节索引：这里以前自己 glob + 正则从文件名抠序号 + 手工切第一行当标题
    + len(content) 当字数，四件事全都与系统其余部分口径不一致（文件名现在带标题
    投影，按老正则会把 chapter_00035_开局 的编号读错）。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import count_words

    return [
        {
            "chapter_no": e.chapter_no,
            "chapter_id": e.chapter_id,
            "order": e.order,
            "title": e.title,
            "word_count": count_words(chapter_utils.read_chapter(project_path, e.chapter_no) or ""),
        }
        for e in chapter_utils.list_chapters(project_path)
    ]


async def _read_l1_data(project_path: Path, chapter_id: str) -> Optional[Dict]:
    """读取章节的 L1 结构化数据（按身份取）"""
    from app.novel_services.data.l1_reader import L1IndexReader
    reader = L1IndexReader(project_path)
    data = reader.read_l1(chapter_id)
    if data:
        return data.get("l1_data", data)
    return None


async def _build_story_state(project_path: Path, all_l1_data: List[Dict]) -> str:
    """把这一批 L1 折算成账本，并渲染追踪文件

    账本是 L1 的投影，不需要"并入"：L1 写完了，`compute_state` 现算就是对的
    （见 ``novel_services/data/story_state.py`` 文件头）。这里只剩两件事 ——
    算一次拿计数、渲染那几个作者会直接看的 md。

    以前它逐章 `merge_updates`，于是"重跑一次逆向导入"会把整条时间线记两遍
    （timeline 是无条件 append）。投影版重跑多少次都是同一本账。
    """
    from app.novel_services.data.story_state import (
        fold_updates, updates_from_l1, get_state, to_chapter_no,
    )
    from app.services.character_state_service import CharacterStateService

    units = []
    for ch_data in all_l1_data:
        chapter_no = to_chapter_no(ch_data.get("chapter_no"))
        if chapter_no is None:
            continue
        units.append((chapter_no, updates_from_l1(ch_data)))

    state = fold_updates(units)
    CharacterStateService(project_path).render_from_state(get_state(project_path))
    return (
        f"账本由 {len(state['computed_from_chapters'])} 章索引现算："
        f"{len(state['characters'])} 角色 / {len(state['timeline'])} 事件 / "
        f"{len(state['foreshadowing'])} 伏笔，并已渲染追踪文件"
    )


async def _build_timeline(project_path: Path, chapters: List[Dict], all_l1_data: List[Dict]) -> str:
    """从所有 L1 数据重建时间线

    表头与 tracking_state._TIMELINE_TEMPLATE 同构（第一列是不可变标识，第二列才是
    第几章）：这份文件会被回注给模型当"写到哪了"读，只写"第N章"的话，删过章的
    书里模型根本对不回是哪一章。
    """
    lines = ["# 时间线（逆向导入）\n"]
    lines.append("| 章节 | 位置 | 标题 | 字数 | 核心事件 |")
    lines.append("|------|------|------|------|---------|")

    by_no = {d["chapter_no"]: d for d in all_l1_data}
    for ch in chapters:
        l1 = by_no.get(ch["chapter_no"])
        core_event = ""
        if l1:
            events = l1.get("tree_data", {}).get("events", [])
            if events:
                core_event = events[0].get("summary", "")[:50]

        lines.append(
            f"| {ch['chapter_id']} | 第{ch['order']}章 | {ch['title']} | "
            f"{ch['word_count']} | {core_event} |"
        )

    from app.langgraph_agent.tracking_state import get_tracker
    tracker = get_tracker(project_path)
    tracker.timeline_file.write_text("\n".join(lines), encoding="utf-8")
    return f"{len(chapters)} 章已记录"


async def reverse_import(
    chapter_range: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """逆向导入已有小说为可续写工程

    Args:
        chapter_range: 可选，指定章节范围（如 "1-20" 或 "all"）
    Returns:
        ToolResult 包含重建的追踪数据摘要
    """
    try:
        from app.langgraph_agent.run_context import current_project_path
        pp = current_project_path()
        if not pp:
            return ToolResult(success=False, error="未打开项目")
        
        project_path = Path(pp)
        
        # Step 1: 扫描已有章节
        chapters = await _scan_existing_chapters(project_path)
        if not chapters:
            return ToolResult(success=False, error="项目中无章节文件（chapters/chapter_*.md）")
        
        # 章节范围按"第几章"（显示位置）给，内部按编号取数
        if chapter_range and chapter_range != "all":
            try:
                parts = chapter_range.split("-")
                start, end = int(parts[0]), int(parts[1])
                chapters = [c for c in chapters if start <= c["order"] <= end]
            except (ValueError, IndexError):
                logger.warning(f"chapter_range 格式无法解析，按全部章节导入: {chapter_range!r}")
        
        logger.info(f"🔍 逆向导入: 扫描到 {len(chapters)} 章")
        
        # Step 2: 读取所有 L1 数据，缺失的触发提取
        all_l1 = []
        missing = []
        for ch in chapters:
            l1 = await _read_l1_data(project_path, ch["chapter_id"])
            if l1:
                l1["chapter_no"] = ch["chapter_no"]
                all_l1.append(l1)
            else:
                missing.append(ch)
        
        # Trigger extraction for missing chapters
        if missing:
            logger.info(f"📝 触发 L1 提取: {len(missing)} 章缺失 "
                        f"({[m['chapter_id'] for m in missing][:5]}...)")
            from app.tools.knowledge.l1_tools import extract_chapter_l1
            for ch in missing:
                try:
                    await extract_chapter_l1(chapter_id=ch["chapter_id"])
                except Exception as e:
                    logger.warning(f"提取 {ch['chapter_id']} L1 失败: {e}")
            
            # Re-read
            all_l1 = []
            for ch in chapters:
                l1 = await _read_l1_data(project_path, ch["chapter_id"])
                if l1:
                    l1["chapter_no"] = ch["chapter_no"]
                    all_l1.append(l1)
        
        if not all_l1:
            return ToolResult(success=False, error="所有章节的 L1 数据均不可用，请先运行 extract_chapter_l1")
        
        # Step 3: 从 L1 批量组装账本并渲染追踪文件（角色/伏笔单一事实源）
        state_result = await _build_story_state(project_path, all_l1)
        
        # Step 4: 重建时间线（写作日志）
        time_result = await _build_timeline(project_path, chapters, all_l1)
        
        # Step 5: 更新上下文
        last_ch = chapters[-1]
        from app.novel_services import chapter_utils
        from app.langgraph_agent.tracking_state import get_tracker

        tracker = get_tracker(project_path)
        tracker.update_context(
            chapter_no=last_ch["chapter_no"],
            summary=(
                f"已导入 {len(chapters)} 章（写到 {last_ch['chapter_id']}），"
                f"共 {sum(c['word_count'] for c in chapters)} 字"
            ),
            recent_ops="逆向导入完成",
        )

        # 下一章给的是"下一个可领的编号"，不是"最后一章的显示位置 + 1"：
        # 断号书里 order+1 既不是编号也不是有效身份，模型会照着它去拼一个不存在的 chapter_000NN。
        from app.services.chapter.chapter_identity import format_id

        next_no = chapter_utils.next_chapter_no(project_path)
        next_id = format_id(next_no)

        lines = [
            f"## ✅ 逆向导入完成",
            f"- 扫描章节: {len(chapters)} 章（最后一章 {last_ch['chapter_id']}）",
            f"- 总字数: {sum(c['word_count'] for c in chapters)}",
            f"- 账本重建: {state_result}",
            f"- 时间线重建: {time_result}",
            f"- 已 L1 索引: {len(all_l1)}/{len(chapters)} 章",
            "",
            f"Agent 现在可以从「.novelai/tracking/context.md」读取当前进度，下一章的章节标识是 {next_id}。",
            f"需要角色状态时参考「.novelai/tracking/character_state.md」，需要伏笔时参考「.novelai/tracking/foreshadowing.md」。",
        ]

        return ToolResult(
            success=True,
            data={
                "total_chapters": len(chapters),
                "total_words": sum(c['word_count'] for c in chapters),
                "l1_count": len(all_l1),
                "last_chapter_id": last_ch["chapter_id"],
                "next_chapter_id": next_id,
            },
            message="\n".join(lines),
        )
        
    except Exception as e:
        logger.error(f"❌ reverse_import 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"逆向导入失败: {str(e)}")


reverse_import_tool = Tool(
    name="reverse_import",
    description=(
        "逆向导入已有小说。扫描所有已有章节文件，重建角色状态、伏笔追踪、时间线等追踪文件。"
        "用于作者已有半成品小说，需要Agent理解现有内容后从下一章续写。"
        "调用后Agent将获得所有章节的结构化理解，可以无缝继续创作。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="chapter_range", type=ParameterType.STRING,
                      description="章节范围（如 '1-30'），不指定则扫描全部章节", required=False),
    ],
    function=reverse_import,
)
