"""L1 图数据查询工具"""

import hashlib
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


def _text_hash(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


async def extract_chapter_l1(
    chapter_id: Optional[str] = None,
    chapter_no: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """按需提取章节 L1 结构化摘要

    当 read_file 查询 chapter_NNNNN.json 返回"L1 数据不存在"时，
    调用此工具对原始章节文本执行 L1 提取（事件/实体/关系/冲突/伏笔），
    并持久化到 .novelai/indexes/l1_index/。

    Args:
        chapter_id: 规范章节标识（chapter_00055），与 chapter_no 二选一
        chapter_no: 章节编号（正整数，同一身份的另一种形态），与 chapter_id 二选一
        **kwargs: 其他参数

    Returns:
        ToolResult.data = {
            "chapter_id": "chapter_00001",
            "chapter_no": 1,
            "display_order": 1,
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

    入参不再接受 chapter_order（显示第几章）：插一章或删一章之后，同一个 order
    会指向完全不同的那一章，而模型无从察觉——它只会拿到一份"看起来成功"的摘要。
    """
    try:
        from app.services.project.project_context import project_context
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_text import count_words
        from app.services.summary.l1_index_store import L1IndexStore
        from app.core.logging_config import get_logger

        _log = get_logger(__name__)

        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法提取 L1 数据",
                error_code=ErrorCode.PROJECT_CLOSED,
            )

        # 1. 定位章节：身份的两种形态，收敛成同一个 ChapterEntry
        if chapter_id:
            chapter = chapter_utils.get_chapter_by_id(project_path, chapter_id)
            ref = chapter_id
        elif chapter_no is not None:
            chapter = chapter_utils.get_chapter(project_path, chapter_no)
            ref = f"chapter_no={chapter_no}"
        else:
            return ToolResult(
                success=False,
                error="必须提供 chapter_id（形如 chapter_00055）或 chapter_no（整数）之一",
                error_code=ErrorCode.INVALID_INPUT,
            )

        if not chapter:
            # 🔥 失败必须带错误码：裸 ToolResult(success=False) 会让 error_code 停在默认 OK，
            # 日志于是打出「工具执行失败 … code=OK」，execute_tool 也拿不到 code_hint。
            return ToolResult(
                success=False,
                error=f"章节不存在: {ref}",
                error_code=ErrorCode.NOT_FOUND,
            )

        cid = chapter.chapter_id
        order = chapter.order
        title = chapter.title
        _log.info(f"🔍 L1 按需提取: {cid} (第{order}章)")

        # 2. 读原文：一次读取，既喂给新鲜度对账，也作为提取输入
        chapter_text = chapter_utils.read_chapter(project_path, chapter.chapter_no)
        if chapter_text is None:
            return ToolResult(
                success=False,
                error=f"章节文件不可读: {chapter.path.name}",
                error_code=ErrorCode.NOT_FOUND,
            )
        word_count = count_words(chapter_text)

        # 3. 新鲜度只认 text_hash 对账 —— 与 index_status 工具、侧栏覆盖度同一口径。
        #    原先这里用 mtime 比较，覆盖度用哈希，同一章可以一边"已索引"一边"要重提"。
        store = L1IndexStore(project_path)
        existing_l1 = store.get_l1(cid)
        stale = bool(existing_l1) and store.needs_reindex(cid, _text_hash(chapter_text))
        if existing_l1 and stale:
            _log.info(f"⚠️ L1 与正文不一致: {cid}，触发重新提取")

        if existing_l1 and not stale:
            tree = existing_l1.get("tree_data", {})
            graph = existing_l1.get("graph_data", {})
            nodes = graph.get("nodes", []) if isinstance(graph, dict) else []
            events = [n for n in nodes if n.get("label") == "Event"]
            entities = [n for n in nodes if n.get("label") not in ("Event", "State")]
            _log.info(f"✅ L1 已存在且与正文一致: {cid}，直接返回摘要")
            return ToolResult(
                success=True,
                data={
                    "chapter_id": cid,
                    "chapter_no": chapter.chapter_no,
                    "display_order": order,
                    "title": title,
                    "word_count": word_count,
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

        # 5. 组装返回结果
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
            f"- 字数: {word_count}",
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
                "chapter_no": chapter.chapter_no,
                "display_order": order,
                "title": title,
                "word_count": word_count,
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
        ToolParameter(name="chapter_id", type=ParameterType.STRING,
                      description="规范章节标识（形如 chapter_00055，5 位零填充）。"
                                  "从 index_status / 章节列表 / 其它工具返回里取，不要自己拼。",
                      required=False),
        ToolParameter(name="chapter_no", type=ParameterType.INTEGER,
                      description="章节编号（正整数，与 chapter_id 同一个身份的另一种写法），"
                                  "与 chapter_id 二选一",
                      required=False),
    ],
    function=extract_chapter_l1,
)
