"""
续写上下文获取工具

优化分工：
- World Bible: 全局设定（文风/伏笔/冲突）
- L1 摘要: 近期剧情（章节摘要/事件）
- 原文尾部: 文字衔接
"""

from typing import Optional, List
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.novel_services.data.l1_reader import L1IndexReader
from app.novel_services.query.chapter_query import ChapterQueryService
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_continuation_context",
    description="获取续写所需的完整上下文。包含前 N 章的 L1 摘要和最近原文，用于保持续写的连贯性。",
    category="context",
    parameters=[
        {
            "name": "current_chapter",
            "type": "integer",
            "description": "当前要续写的章节序号",
            "required": True
        },
        {
            "name": "summary_count",
            "type": "integer",
            "description": "获取前几章的 L1 摘要（默认 5）",
            "required": False
        },
        {
            "name": "tail_chars",
            "type": "integer",
            "description": "获取前一章最后多少字符（默认 500）",
            "required": False
        },
        {
            "name": "include_events",
            "type": "boolean",
            "description": "是否包含关键事件",
            "required": False
        }
    ]
)
async def get_continuation_context_tool(
    current_chapter: int,
    summary_count: int = 5,
    tail_chars: int = 500,
    include_events: bool = True,
    **kwargs
) -> ToolResult:
    """获取续写所需的完整上下文（使用 NovelContextService 直读 L1/Ln）"""

    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="请先打开一个作品项目")

        from pathlib import Path
        from app.services.summary.novel_context_service import NovelContextService
        from app.novel_services.query.chapter_query import ChapterQueryService

        project_path = project_context.get_project_path()
        logger.info(f"📚 获取续写上下文: 章节={current_chapter}, 摘要数={summary_count}")

        if current_chapter is None:
            return ToolResult(success=False, error="请提供当前章节序号 (current_chapter)")

        ctx_service = NovelContextService(Path(project_path))
        chapter_service = ChapterQueryService(str(project_path))

        context_parts = []
        data = {"chapter_summaries": [], "events": [], "tail_content": ""}

        # 1. 从 L1 直读前 N 章精确上下文（替代旧的手动 l1_reader 循环）
        chapters = await ctx_service.get_recent_chapters(
            n=summary_count, before_chapter=current_chapter
        )

        if chapters:
            start_ord = chapters[0].order
            end_ord = chapters[-1].order
            context_parts.append(f"## 前文摘要（第{start_ord}-{end_ord}章）\n")
            for ch in chapters:
                summary_text = ch.summary[:300] if len(ch.summary) > 300 else ch.summary
                context_parts.append(f"**第{ch.order}章《{ch.title}》**：{summary_text}")
                if include_events and ch.key_events:
                    for evt in ch.key_events[:2]:
                        context_parts.append(f"  - {evt[:80]}")
                data["chapter_summaries"].append({
                    "order": ch.order,
                    "title": ch.title,
                    "summary": ch.summary,
                    "has_l1": True,
                })
                data["events"].extend(ch.key_events)
        else:
            # 降级：无 L1 时读原文标题
            start_chapter = max(1, current_chapter - summary_count)
            context_parts.append(f"## 前文摘要（第{start_chapter}-{current_chapter-1}章）\n")
            for order in range(start_chapter, current_chapter):
                chapter_info = await chapter_service.get_chapter_by_order(order)
                if chapter_info:
                    content = chapter_info.get("content", "")
                    preview = content[:200] if content else "（无内容）"
                    context_parts.append(f"**第{order}章**：{preview}...")
                    data["chapter_summaries"].append({
                        "order": order, "title": chapter_info.get("title", ""),
                        "summary": preview, "has_l1": False,
                    })

        # 2. 获取前一章最后 N 字符（文字衔接）
        prev_order = current_chapter - 1
        prev_chapter = await chapter_service.get_chapter_by_order(prev_order)
        if prev_chapter:
            content = prev_chapter.get("content", "")
            tail = content[-tail_chars:] if len(content) > tail_chars else content
            context_parts.append(f"\n## 前文衔接（最后 {len(tail)} 字）\n")
            context_parts.append(f"...{tail}")
            data["tail_content"] = tail

        # 3. 语义检索（LnVectorIndex，替代旧 WorldBibleVectorizer）
        from app.services.summary.ln_vector_index import LnCollection
        query_text = data["tail_content"][:500] or " ".join(
            [ch.summary[:50] for ch in chapters[-1:]]
        )
        semantic_results = []
        if query_text:
            semantic_results = await ctx_service.search_semantic(
                query_text, top_k=8,
                collections=LnCollection.CONTINUATION_FAST
            )
            if semantic_results:
                context_parts.append("\n## 相关设定（语义检索）\n")
                for r in semantic_results[:5]:
                    context_parts.append(f"- [{r.collection}] {r.text[:100]}")
                logger.info(f"  ✅ 语义检索到 {len(semantic_results)} 条")

        # 组装结果
        context_text = "\n".join(context_parts)
        logger.info(
            f"✅ 续写上下文: {len(data['chapter_summaries'])} 章摘要, "
            f"{len(semantic_results)} 条语义检索, {len(context_text)} 字符"
        )

        return ToolResult(
            success=True,
            data=data,
            message=f"📚 获取到续写上下文（{len(data['chapter_summaries'])} 章 L1 摘要 + 衔接 + {len(semantic_results)} 条语义检索）",
            extractable_values={
                "CONTINUATION_CONTEXT": context_text,
                "PREV_CHAPTER_ORDER": prev_order,
            },
        )

    except Exception as e:
        logger.error(f"❌ 获取续写上下文失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"获取续写上下文失败: {str(e)}")




@tool(
    name="get_chapter_tail",
    description="获取指定章节的最后 N 个字符，用于续写时的文字衔接。",
    category="context",
    parameters=[
        {
            "name": "chapter_order",
            "type": "integer",
            "description": "章节序号",
            "required": True
        },
        {
            "name": "chars",
            "type": "integer",
            "description": "获取最后多少字符（默认 500）",
            "required": False
        }
    ]
)
async def get_chapter_tail_tool(
    chapter_order: int,
    chars: int = 500,
    **kwargs
) -> ToolResult:
    """获取章节最后 N 个字符"""
    
    try:
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="请先打开一个作品项目"
            )
        
        project_path = project_context.get_project_path()
        chapter_service = ChapterQueryService(str(project_path))
        
        chapter_info = await chapter_service.get_chapter_by_order(chapter_order)
        if not chapter_info:
            return ToolResult(
                success=False,
                error=f"找不到第 {chapter_order} 章"
            )
        
        content = chapter_info.get("content", "")
        tail = content[-chars:] if len(content) > chars else content
        
        return ToolResult(
            success=True,
            data={
                "chapter_order": chapter_order,
                "title": chapter_info.get("title", ""),
                "tail_content": tail,
                "char_count": len(tail)
            },
            message=f"📖 获取第 {chapter_order} 章最后 {len(tail)} 字符",
            extractable_values={
                "CHAPTER_TAIL": tail
            }
        )
    
    except Exception as e:
        logger.error(f"❌ 获取章节尾部失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节尾部失败: {str(e)}"
        )


# 工具元数据
TOOL_METADATA = {
    "get_continuation_context": {
        "name": "get_continuation_context",
        "display_name": "获取续写上下文",
        "description": "一站式获取续写所需上下文（L1摘要 + 前文衔接）",
        "category": "续写上下文层",
        "examples": ["获取续写第201章的上下文"]
    },
    "get_chapter_tail": {
        "name": "get_chapter_tail",
        "display_name": "获取章节尾部",
        "description": "获取指定章节最后N字符用于文字衔接",
        "category": "续写上下文层",
        "examples": ["获取第200章最后500字"]
    }
}


# ==================== 统一写作上下文入口 ====================

@tool(
    name="get_writing_context",
    description="统一写作上下文工具：获取续写所需的全部上下文。通过 mode 参数选择内容类型",
    category="context"
)
async def get_writing_context_tool(
    mode: str = "all",
    current_chapter: Optional[int] = None,
    summary_count: int = 5,
    tail_chars: int = 500,
    include_events: bool = True,
    include_world_bible: bool = True,
    **kwargs
) -> ToolResult:
    """统一写作上下文工具
    
    整合 get_continuation_context 和 get_world_bible_context 的功能。
    
    Args:
        mode: 获取模式
            - "all" - 获取全部（续写上下文 + World Bible）
            - "continuation" - 仅续写上下文（L1摘要 + 前文衔接）
            - "worldbible" - 仅 World Bible（文风/人物/伏笔/冲突）
        current_chapter: 当前要续写的章节序号（continuation/all 模式需要）
        summary_count: 获取前几章的 L1 摘要（默认 5）
        tail_chars: 获取前一章最后多少字符（默认 500）
        include_events: 是否包含关键事件
        include_world_bible: 是否包含 World Bible 信息（mode=all 时）
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    mode = mode.lower().strip()
    
    if mode == "continuation":
        if current_chapter is None:
            return ToolResult(success=False, error="续写模式需要提供 current_chapter 参数")
        return await get_continuation_context_tool(
            current_chapter=current_chapter,
            summary_count=summary_count,
            tail_chars=tail_chars,
            include_events=include_events,
            **kwargs
        )
    
    elif mode == "worldbible":
        from app.novel_services.agent.worldbible_tools import get_world_bible_context_tool
        return await get_world_bible_context_tool(**kwargs)
    
    elif mode == "all":
        if current_chapter is None:
            return ToolResult(success=False, error="全部模式需要提供 current_chapter 参数")
        
        # 同时获取续写上下文和 World Bible
        continuation_result = await get_continuation_context_tool(
            current_chapter=current_chapter,
            summary_count=summary_count,
            tail_chars=tail_chars,
            include_events=include_events,
            **kwargs
        )
        
        if not continuation_result.success:
            return continuation_result
        
        # 获取 World Bible 上下文
        worldbible_result = None
        if include_world_bible:
            try:
                from app.novel_services.agent.worldbible_tools import get_world_bible_context_tool
                worldbible_result = await get_world_bible_context_tool(
                    include_style=True,
                    include_characters=True,
                    include_hooks=True,
                    include_conflicts=True,
                    max_characters=5,
                    **kwargs
                )
            except Exception as e:
                logger.warning(f"获取 World Bible 失败（不影响主流程）: {e}")
        
        # 合并结果
        combined_message = continuation_result.message or ""
        combined_data = continuation_result.data or {}
        
        if worldbible_result and worldbible_result.success:
            combined_message += "\n\n" + "=" * 40 + "\n\n"
            combined_message += worldbible_result.message or ""
            combined_data["world_bible"] = worldbible_result.data
        
        # 构建 extractable_values
        ext_values = continuation_result.extractable_values or {}
        if worldbible_result and worldbible_result.extractable_values:
            ext_values.update(worldbible_result.extractable_values)
        
        return ToolResult(
            success=True,
            data=combined_data,
            message=combined_message,
            extractable_values=ext_values
        )
    
    else:
        return ToolResult(
            success=False,
            error=f"未知模式: {mode}。支持的模式: all, continuation, worldbible"
        )
