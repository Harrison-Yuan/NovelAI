"""L1 图数据查询工具"""

from typing import Optional
from pathlib import Path
from app.services.project.project_context import project_context
from app.tools.base import (
    Tool,
    ToolParameter,
    ToolResult,
    ToolCategory,
    ParameterType,
    ErrorCode,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _l1_is_stale(project_path, chapter_id: str, chapter_info: dict) -> bool:
    """mtime 新鲜度检查：章节文件比 L1 索引新 → 索引过期，需重新提取

    磁盘是真源（对标 Cursor/Claude Code 实践）：
    章节被 write_file/edit_file 修改后，L1 索引不会自动失效，
    此处通过 mtime 对比零成本判断是否需要重新提取。
    """
    try:
        from pathlib import Path
        from app.services.summary.l1_index_store import L1IndexStore

        # 章节文件路径（优先 registry 的 file_path，降级为 chapters/ 目录）
        chapter_path = Path(project_path) / chapter_info.get("file_path", "")
        if not chapter_path.exists():
            chapter_path = Path(project_path) / "chapters" / f"{chapter_id}.md"
        if not chapter_path.exists():
            return False  # 章节文件不存在，无法判断

        # L1 索引文件路径
        store = L1IndexStore(project_path)
        l1_path = store._get_chapter_file(chapter_id)
        if not l1_path.exists():
            return False  # L1 不存在，走正常提取路径

        return chapter_path.stat().st_mtime > l1_path.stat().st_mtime
    except Exception:
        return False  # 检查失败时保守返回 False（不阻塞已有 L1 的返回）


async def extract_chapter_l1(
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """按需提取章节 L1 结构化摘要

    当 read_file 查询 chapter_NNNNN.json 返回"L1 数据不存在"时，
    调用此工具对原始章节文本执行 L1 提取（事件/实体/关系/冲突/伏笔），
    并持久化到 .novelai/indexes/l1_index/。

    Args:
        chapter_id: 章节 ID（如 chapter_00001），与 chapter_order 二选一
        chapter_order: 章节序号（如 1, 201），与 chapter_id 二选一，优先 chapter_order
        **kwargs: 其他参数

    Returns:
        ToolResult.data = {
            "chapter_id": "chapter_00001",
            "chapter_order": 1,
            "title": "第一章标题",
            "word_count": 3000,
            "event_count": 8,
            "entity_count": 5,
            "conflict_count": 2,
            "open_loop_count": 1,
            "detailed_summary": "剧情流程摘要...",
            "conflicts": [{"name": "...", "type": "..."}],
            "newly_extracted": true  # 是否本次新提取
        }
    """
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import (
            get_chapter_by_order, get_total_chapters, clear_cache
        )
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.summary.storage_config import StorageConfig
        from app.novel_services.data.chapter_reader import ChapterFileReader
        from app.core.logging_config import get_logger

        _log = get_logger(__name__)

        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法提取 L1 数据",
                error_code=ErrorCode.PROJECT_CLOSED,
            )

        # 1. 解析章节信息
        chapter_info = None
        if chapter_order is not None:
            chapter_info = get_chapter_by_order(project_path, chapter_order)
        elif chapter_id:
            from app.novel_services.chapter_utils import get_chapter_by_id
            chapter_info = get_chapter_by_id(project_path, chapter_id)

        if not chapter_info:
            ref = f"order={chapter_order}" if chapter_order else f"id={chapter_id}"
            # 🔥 失败必须带错误码：裸 ToolResult(success=False) 会让 error_code 停在默认 OK，
            # 日志于是打出「工具执行失败 … code=OK」，execute_tool 也拿不到 code_hint。
            return ToolResult(
                success=False,
                error=f"章节不存在: {ref}",
                error_code=ErrorCode.NOT_FOUND,
            )

        cid = chapter_info["chapter_id"]
        order = chapter_info.get("order", 0)
        title = chapter_info.get("title", f"第{order}章")
        _log.info(f"🔍 L1 按需提取: {cid} (order={order})")

        # 2. 检查是否已有 L1（含 mtime 新鲜度校验）
        store = L1IndexStore(project_path)
        existing_l1 = store.get_l1(cid)

        if existing_l1 and not _l1_is_stale(project_path, cid, chapter_info):
            tree = existing_l1.get("tree_data", {})
            graph = existing_l1.get("graph_data", {})
            nodes = graph.get("nodes", []) if isinstance(graph, dict) else []
            events = [n for n in nodes if n.get("label") == "Event"]
            entities = [n for n in nodes if n.get("label") not in ("Event", "State")]
            _log.info(f"✅ L1 已存在且新鲜: {cid}，直接返回摘要")
            return ToolResult(
                success=True,
                data={
                    "chapter_id": cid,
                    "chapter_order": order,
                    "title": title,
                    "word_count": existing_l1.get("metadata", {}).get("word_count", 0),
                    "event_count": len(events),
                    "entity_count": len(entities),
                    "conflict_count": len(tree.get("conflicts", [])),
                    "open_loop_count": len(tree.get("open_loops", [])),
                    "detailed_summary": tree.get("detailed_summary", ""),
                    "conflicts": tree.get("conflicts", [])[:5],
                    "newly_extracted": False,
                },
                message=(
                    f"## L1 已存在：第{order}章「{title}」\n"
                    f"- 事件: {len(events)} 条\n"
                    f"- 详细摘要: {tree.get('detailed_summary', '（无）')[:200]}\n"
                    f"- 冲突数: {len(tree.get('conflicts', []))}\n"
                    f"- 伏笔数: {len(tree.get('open_loops', []))}"
                )
            )

        # 3. 读取章节原文（L1 不存在或已过期 → 重新提取）
        if existing_l1:
            _log.info(f"⚠️ L1 已过期（章节比索引新）: {cid}，触发重新提取")
        chapter_text = ChapterFileReader.read_chapter(project_path, cid)
        if not chapter_text:
            return ToolResult(success=False, error=f"章节文件不存在: {cid}")

        _log.info(f"📖 读取章节原文: {cid}, {len(chapter_text)} 字符")

        # 4. 执行 L1 提取
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

        extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
        atomic_unit = await extractor.extract_chapter_l1(
            chapter_id=cid,
            chapter_text=chapter_text,
            chapter_title=title,
            chapter_order=order,
        )

        # 5. 清理缓存（确保下次查询能读取到新 L1）
        clear_cache(project_path)

        # 6. 组装返回结果
        tree = atomic_unit.get("tree_data", {})
        graph = atomic_unit.get("graph_data", {})
        nodes = graph.get("nodes", []) if isinstance(graph, dict) else []
        events = [n for n in nodes if n.get("label") == "Event"]
        entities = [n for n in nodes if n.get("label") not in ("Event", "State")]
        conflicts = tree.get("conflicts", [])
        open_loops = tree.get("open_loops", [])
        summary = tree.get("detailed_summary", "")
        tokens_used = atomic_unit.get("tokens_used", 0)

        _log.info(
            f"✅ L1 提取完成: {cid} "
            f"(events={len(events)}, entities={len(entities)}, "
            f"conflicts={len(conflicts)}, loops={len(open_loops)}, "
            f"tokens={tokens_used})"
        )

        # 构建消息摘要
        msg_lines = [
            f"## ✅ L1 提取完成：第{order}章「{title}」",
            f"- 字数: {len(chapter_text)}",
            f"- 事件: {len(events)} 条",
            f"- 实体: {len(entities)} 个",
            f"- 冲突: {len(conflicts)} 条",
            f"- 伏笔: {len(open_loops)} 条",
            f"- LLM 消耗: {tokens_used} tokens",
            "",
            f"### 详细摘要",
            summary[:400] if summary else "（无）",
        ]
        if conflicts:
            msg_lines.append("\n### 活跃冲突")
            for c in conflicts[:3]:
                msg_lines.append(f"- {c.get('name', c.get('desc', '未知'))}: {c.get('status', '')}")

        return ToolResult(
            success=True,
            data={
                "chapter_id": cid,
                "chapter_order": order,
                "title": title,
                "word_count": len(chapter_text),
                "event_count": len(events),
                "entity_count": len(entities),
                "conflict_count": len(conflicts),
                "open_loop_count": len(open_loops),
                "detailed_summary": summary,
                "conflicts": conflicts[:5],
                "tokens_used": tokens_used,
                "newly_extracted": True,
            },
            message="\n".join(msg_lines)
        )

    except Exception as e:
        logger.error(f"❌ L1 按需提取失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"L1 提取失败: {str(e)}")


extract_chapter_l1_tool = Tool(
    name="extract_chapter_l1",
    description="提取/补全章节的 L1 结构化摘要。当章节缺少 L1 数据时使用此工具进行按需提取。",
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="chapter_order", type=ParameterType.INTEGER,
                      description="章节序号（如 55），与 chapter_id 二选一，优先使用", required=False),
        ToolParameter(name="chapter_id", type=ParameterType.STRING,
                      description="章节 ID（如 chapter_00055），与 chapter_order 二选一", required=False),
    ],
    function=extract_chapter_l1,
)
