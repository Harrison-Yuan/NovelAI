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
    
    elif mode == "characters":
        # 🔥 直读 World Bible characters.json（用户手动设定的角色档案）
        try:
            from pathlib import Path as _Path
            from app.services.world_bible.storage import WorldBibleStorage
            project_path = project_context.get_project_path()
            if not project_path:
                return ToolResult(success=False, error="项目未打开")

            storage = WorldBibleStorage(_Path(project_path))
            characters_data = storage.load_characters()
            chars = characters_data.characters

            if not chars:
                return ToolResult(
                    success=True,
                    data="（World Bible 暂无角色档案，请先在角色管理中创建角色）",
                    message="World Bible 暂无角色档案",
                )

            lines = [f"## 角色档案（World Bible，共 {len(chars)} 个）"]
            for char in chars:
                lines.append(f"\n### {char.name}")
                if char.description:
                    lines.append(f"- 简介：{char.description}")
                if char.appearance:
                    lines.append(f"- 外貌：{char.appearance}")
                if char.personality and char.personality.description:
                    lines.append(f"- 性格：{char.personality.description}")
                if char.personality and char.personality.traits:
                    lines.append(f"- 性格特征：{'、'.join(char.personality.traits)}")
                if char.background and char.background.summary:
                    lines.append(f"- 背景：{char.background.summary}")
                if char.relationship:
                    lines.append(f"- 与主角关系：{char.relationship}")
                if char.basic_info:
                    bi = char.basic_info
                    info_parts = []
                    if bi.age: info_parts.append(f"年龄:{bi.age}")
                    if bi.gender: info_parts.append(f"性别:{bi.gender}")
                    if bi.occupation: info_parts.append(f"职业:{bi.occupation}")
                    if info_parts:
                        lines.append(f"- 基本信息：{'，'.join(info_parts)}")
                if char.current_state:
                    cs = char.current_state
                    if cs.power_level:
                        lines.append(f"- 当前实力：{cs.power_level}")
                    if cs.location:
                        lines.append(f"- 所在地：{cs.location}")
                if char.aliases:
                    lines.append(f"- 别名：{'、'.join(char.aliases)}")
                if char.other:
                    lines.append(f"- 其他：{char.other}")

            result_text = "\n".join(lines)
            logger.info(f"✅ World Bible 角色档案已加载: {len(chars)} 个角色，{len(result_text)} 字符")
            return ToolResult(
                success=True,
                data=result_text,
                message=f"📚 World Bible 角色档案：{len(chars)} 个角色",
                extractable_values={"WORLD_BIBLE_CHARACTERS": result_text},
            )
        except Exception as e:
            logger.error(f"❌ 读取 World Bible 角色档案失败: {e}", exc_info=True)
            return ToolResult(success=False, error=f"读取角色档案失败: {str(e)}")

    elif mode == "worldbuilding":
        # 🔥 直读 World Bible worldbuilding.json（力量体系/地点/组织/概念）
        try:
            from pathlib import Path as _Path
            from app.services.world_bible.storage import WorldBibleStorage
            project_path = project_context.get_project_path()
            if not project_path:
                return ToolResult(success=False, error="项目未打开")

            storage = WorldBibleStorage(_Path(project_path))
            wb = storage.load_worldbuilding()

            lines = ["## 世界设定（World Bible）"]
            has_data = False

            if wb.power_systems:
                lines.append(f"\n### ⚡ 力量体系（{len(wb.power_systems)} 个）")
                for ps in wb.power_systems:
                    lines.append(f"\n**{ps.name}**（{ps.type}）")
                    if ps.levels:
                        level_names = " → ".join(lv.name for lv in ps.levels[:8])
                        lines.append(f"- 等级：{level_names}")
                has_data = True

            if wb.locations:
                lines.append(f"\n### 📍 重要地点（{len(wb.locations)} 个）")
                for loc in wb.locations[:10]:
                    desc = f"：{loc.description[:60]}" if loc.description else ""
                    lines.append(f"- **{loc.name}**（{loc.type}）{desc}")
                has_data = True

            if wb.organizations:
                lines.append(f"\n### 🏛️ 势力/组织（{len(wb.organizations)} 个）")
                for org in wb.organizations[:10]:
                    desc = f"：{org.description[:60]}" if org.description else ""
                    leader = f"，领导：{org.leader}" if org.leader else ""
                    lines.append(f"- **{org.name}**（{org.type}）{desc}{leader}")
                has_data = True

            if wb.concepts:
                lines.append(f"\n### 💡 核心概念（{len(wb.concepts)} 个）")
                for con in wb.concepts[:8]:
                    desc = f"：{con.description[:80]}" if con.description else ""
                    lines.append(f"- **{con.name}**（{con.category}）{desc}")
                has_data = True

            if not has_data:
                return ToolResult(
                    success=True,
                    data="（World Bible 暂无世界设定，请先在世界观管理中创建设定）",
                    message="World Bible 暂无世界设定",
                )

            result_text = "\n".join(lines)
            logger.info(f"✅ World Bible 世界设定已加载: {len(result_text)} 字符")
            return ToolResult(
                success=True,
                data=result_text,
                message=f"🌍 World Bible 世界设定已加载",
                extractable_values={"WORLD_BIBLE_WORLDBUILDING": result_text},
            )
        except Exception as e:
            logger.error(f"❌ 读取 World Bible 世界设定失败: {e}", exc_info=True)
            return ToolResult(success=False, error=f"读取世界设定失败: {str(e)}")

    else:
        return ToolResult(
            success=False,
            error=f"未知模式: {mode}。支持的模式: all, continuation, worldbible, characters, worldbuilding"
        )


# ==================== 章节内容读取工具（prefiller 专用）====================

@tool(
    name="get_chapter",
    description=(
        "读取章节内容。支持两种定位方式：\n"
        "1) chapter_hint='last'/'latest'/'first'  — 相对定位，无需知道章节号\n"
        "2) chapter_order=204 — 精确指定章节号\n"
        "mode: full=全文 / summary=L1摘要 / tail=最后N字（续写衔接）"
    ),
    category="context",
    parameters=[
        {
            "name": "chapter_hint",
            "type": "string",
            "description": "相对章节引用的自然语言提示。'last' 或 'latest'=最后一章，'first'=第一章。（与 chapter_order 二选一）",
            "required": False
        },
        {
            "name": "chapter_order",
            "type": "integer",
            "description": "精确章节序号（如 204）。与 chapter_hint 二选一，后者优先。",
            "required": False
        },
        {
            "name": "mode",
            "type": "string",
            "description": "读取模式：full=返回完整正文（重写用）；summary=返回L1摘要（前文参考）；tail=返回最后500字（续写衔接）",
            "required": False
        },
        {
            "name": "tail_chars",
            "type": "integer",
            "description": "tail 模式下返回的字符数（默认 600）",
            "required": False
        }
    ]
)
async def get_chapter_tool(
    chapter_hint: str = "",
    chapter_order: int = 0,
    mode: str = "full",
    tail_chars: int = 600,
    **kwargs
) -> ToolResult:
    """
    统一章节内容读取工具

    支持两种定位方式：
    - chapter_hint="last"/"latest" → 自动解析为最后一章
    - chapter_hint="first" → 第一章
    - chapter_order=204 → 直接指定章节号
    """
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="请先打开一个作品项目")

        from pathlib import Path
        from app.novel_services.data.chapter_reader import ChapterFileReader
        from app.novel_services import chapter_utils

        project_path = project_context.get_project_path()

        # 🔥 章节定位：chapter_hint 优先（LLM 无需翻译自然语言→数字）
        if chapter_hint:
            hint = chapter_hint.strip().lower()
            from app.services.chapter.chapter_registry import get_chapter_registry
            registry = get_chapter_registry()

            if hint in ("last", "latest"):
                last_ch = registry.get_last_chapter()
                if not last_ch:
                    return ToolResult(success=False, error="项目中暂无章节")
                chapter_order = last_ch.get("order", 0)
            elif hint == "first":
                all_chapters = registry.get_all_chapters(sort_by="order")
                if not all_chapters:
                    return ToolResult(success=False, error="项目中暂无章节")
                chapter_order = all_chapters[0].get("order", 0)
            else:
                return ToolResult(
                    success=False,
                    error=f"不支持的 chapter_hint：{chapter_hint}。支持：'last'/'latest'/'first'"
                )

        if not chapter_order:
            return ToolResult(
                success=False,
                error="必须提供 chapter_hint 或 chapter_order 参数"
            )

        chapter_order = int(chapter_order)

        # 通过 Registry 获取章节元数据
        chapter_info = chapter_utils.get_chapter_by_order(Path(project_path), chapter_order)
        if not chapter_info:
            return ToolResult(
                success=False,
                error=f"章节不存在：第 {chapter_order} 章（可能尚未创建或 Registry 未更新）"
            )

        chapter_id = chapter_info.get("chapter_id", f"chapter_{chapter_order:05d}")
        file_reader = ChapterFileReader()
        raw_content = file_reader.read_chapter(Path(project_path), chapter_id)

        if not raw_content:
            return ToolResult(
                success=False,
                error=f"第 {chapter_order} 章文件为空或不存在：{chapter_id}"
            )

        title = file_reader.extract_title(raw_content) or chapter_info.get("title", "")

        # ---- full 模式：返回完整正文（重写任务的锚点）----
        if mode == "full":
            label = f"📄 第{chapter_order}章全文（{chapter_id}）"
            text = f"## {label}\n\n**标题**：{title}\n**字数**：{len(raw_content)} 字\n\n{raw_content}"
            logger.info(f"✅ [get_chapter/full] {chapter_id}，{len(raw_content)} 字")
            return ToolResult(
                success=True,
                data=text,
                message=label,
                extractable_values={"CHAPTER_FULL": raw_content}
            )

        # ---- tail 模式：返回最后 N 字（续写衔接）----
        elif mode == "tail":
            tail = raw_content[-tail_chars:] if len(raw_content) > tail_chars else raw_content
            label = f"📝 第{chapter_order}章尾部（最后{len(tail)}字）"
            text = f"## {label}\n\n{tail}"
            logger.info(f"✅ [get_chapter/tail] {chapter_id}，取最后 {len(tail)} 字")
            return ToolResult(
                success=True,
                data=text,
                message=label,
                extractable_values={"CHAPTER_TAIL": tail}
            )

        # ---- summary 模式：L1摘要优先，降级原文前800字 ----
        elif mode == "summary":
            # 尝试读取 L1 摘要
            l1_path = chapter_utils.get_l1_index_path(Path(project_path), chapter_order)
            summary_text = ""
            if l1_path and l1_path.exists():
                try:
                    import json as _json
                    l1_data = _json.loads(l1_path.read_text(encoding="utf-8"))
                    summary_text = (
                        l1_data.get("tree_data", {}).get("detailed_summary")
                        or l1_data.get("summary", "")
                    )
                except Exception:
                    pass

            if not summary_text:
                # 降级：使用原文前 800 字作为摘要
                preview = raw_content[:800] + ("..." if len(raw_content) > 800 else "")
                summary_text = f"（L1摘要不存在，降级显示原文片段）\n{preview}"

            label = f"📚 第{chapter_order}章摘要（{chapter_id}）"
            text = f"## {label}\n\n**标题**：{title}\n\n{summary_text}"
            logger.info(f"✅ [get_chapter/summary] {chapter_id}，{len(summary_text)} 字")
            return ToolResult(
                success=True,
                data=text,
                message=label,
                extractable_values={"CHAPTER_SUMMARY": summary_text}
            )

        else:
            return ToolResult(
                success=False,
                error=f"未知 mode：{mode}。支持 full / summary / tail"
            )

    except Exception as e:
        logger.error(f"❌ get_chapter 工具异常: {e}", exc_info=True)
        return ToolResult(success=False, error=f"读取章节失败: {str(e)}")


# ==================== 章节树概览工具（LoreKeeper 章节定位专用）====================

@tool(
    name="get_chapter_tree",
    description=(
        "获取所有章节的概览（序号 + 标题 + 字数 + L1索引状态）。"
        '用于回答"最后一章讲了什么""前面三章是什么""哪些章有L1摘要"等需要章节定位的问题。'
        "不需要任何参数，直接返回完整章节列表。"
        "典型用法：先调用此工具获取章节总数和最后一章序号，再调 get_chapter 查具体内容。"
    ),
    category="context",
)
async def get_chapter_tree_tool(**kwargs) -> ToolResult:
    """章节树概览——将 ChapterRegistry 暴露给 LLM 进行章节定位

    解决"最后一章""倒数第三章"等自然语言章节定位需求。
    ChapterRegistry 底层早已实现 get_all_chapters/get_last_chapter，
    但之前没有任何工具把这份数据暴露给 LLM。
    """
    try:
        from pathlib import Path
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.chapter.chapter_registry import get_chapter_registry

        project_path_obj = project_context.get_project_path()
        if not project_path_obj:
            return ToolResult(success=False, error="请先打开项目")

        total = get_total_chapters(project_path_obj)
        if total == 0:
            return ToolResult(
                success=True,
                data={"total": 0, "last_chapter": None, "chapters": []},
                message="项目中暂无章节",
            )

        registry = get_chapter_registry()
        all_chapters = registry.get_all_chapters(sort_by="order")

        chapters_summary = []
        for ch in all_chapters:
            chapters_summary.append({
                "order": ch.get("order"),
                "title": ch.get("title", "(无标题)"),
                "word_count": ch.get("word_count", 0),
                "has_l1_index": ch.get("has_l1_index", False),
            })

        last = all_chapters[-1] if all_chapters else {}
        last_info = {
            "order": last.get("order"),
            "title": last.get("title", ""),
            "word_count": last.get("word_count", 0),
        } if last else None

        l1_count = sum(1 for c in all_chapters if c.get("has_l1_index"))

        message = (
            f"📚 共 {total} 章。"
            f"最后一章：第{last_info['order']}章 {last_info['title']}（{last_info['word_count']}字）。"
            f"有L1摘要：{l1_count}/{total}章。"
        )

        return ToolResult(
            success=True,
            data={
                "total": total,
                "last_chapter": last_info,
                "chapters": chapters_summary,
            },
            message=message,
            extractable_values={
                "TOTAL_CHAPTERS": total,
                "LAST_CHAPTER_ORDER": last_info.get("order") if last_info else 0,
            },
        )
    except Exception as e:
        logger.error(f"❌ get_chapter_tree 工具异常: {e}", exc_info=True)
        return ToolResult(success=False, error=f"读取章节列表失败: {str(e)}")
