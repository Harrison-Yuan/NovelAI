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
from app.tools.base import ToolResult, ToolCategory
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def _scan_existing_chapters(project_path: Path) -> List[Dict[str, Any]]:
    """扫描项目中的已有章节文件"""
    chapters = []
    chapters_dir = project_path / "chapters"
    if not chapters_dir.exists():
        return chapters
    
    import re
    for f in sorted(chapters_dir.glob("chapter_*.md")):
        match = re.search(r'chapter_0*(\d+)', f.stem)
        if not match:
            continue
        order = int(match.group(1))
        content = f.read_text(encoding="utf-8")
        title_line = content.strip().split('\n')[0] if content.strip() else ""
        title = title_line.lstrip('#').strip() if title_line.startswith('#') else f.stem
        
        chapters.append({
            "order": order,
            "chapter_id": f.stem,
            "title": title,
            "file_path": str(f.relative_to(project_path)),
            "word_count": len(content.strip()),
        })
    
    return chapters


async def _read_l1_data(project_path: Path, chapter_order: int) -> Optional[Dict]:
    """读取章节的 L1 结构化数据"""
    from app.novel_services.data.l1_reader import L1IndexReader
    reader = L1IndexReader(project_path)
    data = reader.read_l1_by_order(chapter_order)
    if data:
        l1 = data.get("l1_data", data)
        return l1
    return None


async def _build_character_snapshot(project_path: Path, all_l1_data: List[Dict]) -> str:
    """从所有 L1 数据重建角色状态"""
    from collections import defaultdict
    chars: Dict[str, Dict] = defaultdict(lambda: {"mentions": 0, "events": [], "latest_chapter": 0})
    
    for ch_data in all_l1_data:
        ch_order = ch_data.get("chapter_order", 0)
        tree = ch_data.get("tree_data", {})
        events = tree.get("events", [])
        for ev in events:
            participants = ev.get("participants", [])
            for p in participants:
                chars[p]["mentions"] += 1
                chars[p]["events"].append(ev.get("summary", "")[:60])
                chars[p]["latest_chapter"] = max(chars[p]["latest_chapter"], ch_order)
        
        # graph entities
        graph = ch_data.get("graph_data", {})
        entities = graph.get("entities", [])
        for ent in entities:
            name = ent.get("name", "")
            if name and name not in chars:
                chars[name]["mentions"] += 1
                chars[name]["type"] = ent.get("type", "")
                chars[name]["latest_chapter"] = ch_order
    
    lines = ["# 角色状态追踪（逆向导入）\n"]
    lines.append(f"> 从 {len(all_l1_data)} 章 L1 数据中重建\n")
    
    # Sort by mention count
    sorted_chars = sorted(chars.items(), key=lambda x: x[1]["mentions"], reverse=True)
    for name, data in sorted_chars[:15]:  # top 15
        lines.append(f"## {name}")
        lines.append(f"- 出场次数: {data['mentions']}")
        if data.get("type"):
            lines.append(f"- 类型: {data['type']}")
        lines.append(f"- 最近出场: 第{data['latest_chapter']}章")
        if data["events"]:
            lines.append(f"- 关键事件: {data['events'][-1]}")
        lines.append("")
    
    # Write to file
    from app.langgraph_agent.tracking_state import get_tracker
    tracker = get_tracker(project_path)
    content = "\n".join(lines)
    tracker.character_state_file.write_text(content, encoding="utf-8")
    return f"{len(sorted_chars[:15])} 个角色已记录"


async def _build_foreshadowing(project_path: Path, all_l1_data: List[Dict]) -> str:
    """从所有 L1 数据重建伏笔追踪"""
    foreshadows = []
    for ch_data in all_l1_data:
        ch_order = ch_data.get("chapter_order", 0)
        tree = ch_data.get("tree_data", {})
        open_loops = tree.get("open_loops", [])
        for loop in open_loops:
            foreshadows.append({
                "content": loop.get("desc", ""),
                "chapter": ch_order,
                "status": loop.get("status", "active"),
            })
    
    lines = ["# 伏笔追踪（逆向导入）\n"]
    lines.append(f"> 从 {len(all_l1_data)} 章 L1 数据中重建，共 {len(foreshadows)} 个伏笔\n\n")
    lines.append("| 伏笔内容 | 埋设章节 | 状态 | 回收章节 |")
    lines.append("|---------|---------|------|---------|")
    
    for fv in foreshadows:
        status_icon = "🔴" if fv["status"] == "active" else "🟢"
        lines.append(f"| {fv['content'][:60]} | 第{fv['chapter']}章 | {status_icon} {fv['status']} | — |")
    
    from app.langgraph_agent.tracking_state import get_tracker
    tracker = get_tracker(project_path)
    tracker.foreshadowing_file.write_text("\n".join(lines), encoding="utf-8")
    return f"{len(foreshadows)} 个伏笔已记录"


async def _build_timeline(project_path: Path, chapters: List[Dict], all_l1_data: List[Dict]) -> str:
    """从所有 L1 数据重建时间线"""
    lines = ["# 时间线（逆向导入）\n"]
    lines.append("| 章节 | 标题 | 字数 | 核心事件 |")
    lines.append("|------|------|------|---------|")
    
    for ch in chapters:
        order = ch["order"]
        # Find matching L1 data
        l1 = next((d for d in all_l1_data if d.get("chapter_order") == order), None)
        core_event = ""
        if l1:
            events = l1.get("tree_data", {}).get("events", [])
            if events:
                core_event = events[0].get("summary", "")[:50]
        
        lines.append(f"| 第{order}章 | {ch['title']} | {ch['word_count']} | {core_event} |")
    
    from app.langgraph_agent.tracking_state import get_tracker
    tracker = get_tracker(project_path)
    tracker.timeline_file.write_text("\n".join(lines), encoding="utf-8")
    return f"{len(chapters)} 章已记录"


@tool(
    name="reverse_import",
    description=(
        "逆向导入已有小说。扫描所有已有章节文件，重建角色状态、伏笔追踪、时间线等追踪文件。"
        "用于作者已有半成品小说，需要Agent理解现有内容后从下一章续写。"
        "调用后Agent将获得所有章节的结构化理解，可以无缝继续创作。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        {"name": "chapter_range", "type": "string",
         "description": "章节范围（如 '1-30'），不指定则扫描全部章节", "required": False},
    ],
)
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
        from app.services.project.project_context import project_context
        pp = project_context.get_project_path()
        if not pp:
            return ToolResult(success=False, error="未打开项目")
        
        project_path = Path(pp)
        
        # Step 1: 扫描已有章节
        chapters = await _scan_existing_chapters(project_path)
        if not chapters:
            return ToolResult(success=False, error="项目中无章节文件（chapters/chapter_*.md）")
        
        # Filter by range if specified
        if chapter_range and chapter_range != "all":
            try:
                parts = chapter_range.split("-")
                start, end = int(parts[0]), int(parts[1])
                chapters = [c for c in chapters if start <= c["order"] <= end]
            except (ValueError, IndexError):
                pass
        
        logger.info(f"🔍 逆向导入: 扫描到 {len(chapters)} 章")
        
        # Step 2: 读取所有 L1 数据，缺失的触发提取
        all_l1 = []
        missing = []
        for ch in chapters:
            l1 = await _read_l1_data(project_path, ch["order"])
            if l1:
                l1["chapter_order"] = ch["order"]
                all_l1.append(l1)
            else:
                missing.append(ch["order"])
        
        # Trigger extraction for missing chapters
        if missing:
            logger.info(f"📝 触发 L1 提取: {len(missing)} 章缺失 ({missing[:5]}...)")
            from app.tools.knowledge.l1_tools import extract_chapter_l1_fn
            for order in missing:
                try:
                    await extract_chapter_l1_fn(chapter_order=order)
                except Exception as e:
                    logger.warning(f"提取第{order}章 L1 失败: {e}")
            
            # Re-read
            all_l1 = []
            for ch in chapters:
                l1 = await _read_l1_data(project_path, ch["order"])
                if l1:
                    l1["chapter_order"] = ch["order"]
                    all_l1.append(l1)
        
        if not all_l1:
            return ToolResult(success=False, error="所有章节的 L1 数据均不可用，请先运行 extract_chapter_l1")
        
        # Step 3: 重建角色状态
        char_result = await _build_character_snapshot(project_path, all_l1)
        
        # Step 4: 重建伏笔
        fore_result = await _build_foreshadowing(project_path, all_l1)
        
        # Step 5: 重建时间线
        time_result = await _build_timeline(project_path, chapters, all_l1)
        
        # Step 6: 更新上下文
        last_ch = chapters[-1]
        from app.langgraph_agent.tracking_state import get_tracker
        tracker = get_tracker(project_path)
        tracker.update_context(
            chapter_title=last_ch["title"],
            chapter_file=last_ch["file_path"],
            summary=f"已导入 {len(chapters)} 章（第1-第{last_ch['order']}章），共 {sum(c['word_count'] for c in chapters)} 字",
            recent_ops="逆向导入完成",
        )
        
        lines = [
            f"## ✅ 逆向导入完成",
            f"- 扫描章节: {len(chapters)} 章（第1-第{last_ch['order']}章）",
            f"- 总字数: {sum(c['word_count'] for c in chapters)}",
            f"- 角色重建: {char_result}",
            f"- 伏笔重建: {fore_result}",
            f"- 时间线重建: {time_result}",
            f"- 已 L1 索引: {len(all_l1)}/{len(chapters)} 章",
            "",
            f"Agent 现在可以从「.novelai/tracking/context.md」读取当前进度，从第{last_ch['order']+1}章开始续写。",
            f"需要角色状态时参考「.novelai/tracking/character_state.md」，需要伏笔时参考「.novelai/tracking/foreshadowing.md」。",
        ]
        
        return ToolResult(
            success=True,
            data={
                "total_chapters": len(chapters),
                "total_words": sum(c['word_count'] for c in chapters),
                "l1_count": len(all_l1),
                "range": f"第1-第{last_ch['order']}章",
                "next_chapter": last_ch["order"] + 1,
            },
            message="\n".join(lines),
        )
        
    except Exception as e:
        logger.error(f"❌ reverse_import 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"逆向导入失败: {str(e)}")
