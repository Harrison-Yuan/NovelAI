"""章节相关 Agent 工具"""

from typing import Optional
from app.novel_tools.query.chapter_query import ChapterQueryService
from app.novel_tools.query.chapter_management import ChapterManagementService
from app.services.project.project_context import project_context
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_chapter_summary",
    description="获取章节摘要。用于了解某一章的主要内容概述"
)
async def get_chapter_summary(
    chapter_order: Optional[int] = None,
    chapter_id: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """获取章节摘要（Agent工具接口）
    
    简化后的工具，只返回章节摘要信息，不再返回实体/事件/关系
    （这些数据通过 query_graph 获取更合适）
    
    Args:
        chapter_order: 章节顺序（1-based）
        chapter_id: 章节ID
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        # 1. 参数验证
        if not chapter_order and not chapter_id:
            return ToolResult(
                success=False,
                error="必须提供 chapter_order 或 chapter_id 参数"
            )
        
        # 2. 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="当前没有打开任何项目，请先打开一个项目"
            )
        
        # 3. 获取项目信息
        project_path = project_context.get_project_path()
        work_name = project_context.get_work_name() or "未知作品"
        work_id = project_context.get_work_id() or ""
        
        # 4. 确定章节ID
        if not chapter_id:
            if isinstance(chapter_order, str):
                try:
                    order_num = int(chapter_order)
                except ValueError:
                    chapter_id = f"chapter_{chapter_order}"
                else:
                    chapter_id = f"chapter_{order_num:05d}"
            else:
                chapter_id = f"chapter_{chapter_order:05d}"
        
        logger.info(f"� 获取章节摘要: {chapter_id}")
        
        # 5. 调用 query 层获取摘要
        query_service = ChapterQueryService(project_path)
        result = query_service.get_chapter_summary(
            chapter_id=chapter_id,
            work_name=work_name,
            work_id=work_id
        )
        
        # 6. 格式化输出（简化版，只包含摘要）
        source = result.get("source", "unknown")
        title = result.get("title", "未知章节")
        summary = result.get("detailed_summary") or result.get("content_preview", "")
        word_count = result.get("word_count", 0)
        
        message = f"""## 📖 {title}

**字数**: {word_count} 字
**数据来源**: {source}

### 内容摘要
{summary}
"""
        
        logger.info(f"📂 数据来源: {source}")
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except FileNotFoundError as e:
        logger.error(f"❌ 章节文件不存在: {e}")
        return ToolResult(
            success=False,
            error=f"章节文件不存在: {str(e)}"
        )
    
    except Exception as e:
        logger.error(f"❌ 获取章节摘要失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节摘要失败: {str(e)}"
        )


@tool(
    name="get_chapter_tree",
    description="获取作品的完整章节树结构"
)
async def get_chapter_tree(work_id: Optional[str] = None, **kwargs) -> ToolResult:
    """获取章节树结构（Agent工具接口）"""
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="项目未打开")
        
        config = project_context.get_config()
        work_id = config.get("work_id")
        work_name = config.get("work_name")
        volumes = config.get("volumes", [])
        
        project_path = project_context.get_project_path()
        management_service = ChapterManagementService(project_path)
        
        tree = management_service.get_chapter_tree(work_id, work_name, volumes)
        
        # 格式化输出
        message = f"📚 作品：{work_name}\n"
        message += f"📖 共 {tree['total_volumes']} 个卷，{tree['total_chapters']} 个章节\n\n"
        
        for vol in tree["volumes"]:
            vol_order = vol.get('order', vol.get('volume_order', '?'))
            message += f"卷 {vol_order}: {vol['title']} ({vol['chapter_count']} 章)\n"
            for ch in vol["chapters"][:10]:
                status = "✓" if ch.get("has_content") else "○"
                message += f"  {status} 第 {ch.get('order', '?')} 章: {ch.get('title', '未知')} ({ch.get('word_count', 0)} 字)\n"
            if len(vol["chapters"]) > 10:
                message += f"  ... 还有 {len(vol['chapters']) - 10} 章\n"
        
        return ToolResult(
            success=True,
            data=tree,
            message=message,
            extractable_values={
                "LAST_CHAPTER_ORDER": tree["total_chapters"],
                "TOTAL_CHAPTERS": tree["total_chapters"],
                "CHAPTER_ORDER": tree["total_chapters"],  # 添加这个
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
    
    except Exception as e:
        logger.error(f"获取章节树失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"获取章节树失败: {str(e)}")


@tool(
    name="get_chapter_content",
    description="获取指定章节的完整内容"
)
async def get_chapter_content(
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """获取章节内容（Agent工具接口）"""
    # 调用 get_chapter_summary
    return await get_chapter_summary(
        chapter_order=chapter_order,
        chapter_id=chapter_id,
        **kwargs
    )


@tool(
    name="create_chapter",
    description="创建新章节"
)
async def create_chapter(title: str, content: str = "", **kwargs) -> ToolResult:
    """创建章节（Agent工具接口）

    使用 write_chapter_to_disk 统一写入 + SSE 通知，与 IDEEditor 共享同一底层。
    """
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="项目未打开")

        from app.services.chapter.chapter_registry import get_chapter_registry
        from app.langgraph_agent.subagents.ide_editor.utils import write_chapter_to_disk

        project_path = project_context.get_project_path()

        # 分配序号 + 生成 chapter_id
        registry = get_chapter_registry()
        next_order = registry.get_total_chapters() + 1
        chapter_id = f"chapter_{next_order:05d}"

        result = await write_chapter_to_disk(
            chapter_id=chapter_id,
            content=content,
            project_path=project_path,
            chapter_title=title,
            push_sse=True,  # 工具调用直接推送 SSE
        )

        if not result["success"]:
            return ToolResult(success=False, error=result["error"])

        message = f"✅ 成功创建章节\n- 标题: {title}\n- 序号: 第 {next_order} 章\n- 字数: {result['word_count']} 字"
        return ToolResult(
            success=True,
            data={"chapter_id": chapter_id, "title": title, "order": next_order, "word_count": result["word_count"]},
            message=message,
            extractable_values={"CHAPTER_ID": chapter_id, "CHAPTER_ORDER": next_order, "CHAPTER_TITLE": title}
        )

    except Exception as e:
        logger.error(f"创建章节失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"创建章节失败: {str(e)}")


@tool(
    name="update_chapter_content",
    description="更新章节内容"
)
async def update_chapter_content(
    chapter_id: str,
    content: str,
    mode: str = "replace",
    **kwargs
) -> ToolResult:
    """更新章节内容（Agent工具接口）

    使用 write_chapter_to_disk 统一写入 + SSE 通知，与 IDEEditor 共享同一底层。
    注意：mode="append" 时需先读取原内容再拼接（write_chapter_to_disk 仅支持 replace）。
    """
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="项目未打开")

        from app.langgraph_agent.subagents.ide_editor.utils import write_chapter_to_disk

        project_path = project_context.get_project_path()

        # append 模式：先读取原内容
        final_content = content
        if mode == "append":
            from app.novel_tools.data.chapter_reader import ChapterFileReader
            reader = ChapterFileReader()
            existing = reader.read_chapter(project_path, chapter_id) or ""
            final_content = existing + "\n\n" + content

        result = await write_chapter_to_disk(
            chapter_id=chapter_id,
            content=final_content,
            project_path=project_path,
            push_sse=True,  # 工具调用直接推送 SSE
        )

        if not result["success"]:
            return ToolResult(success=False, error=result["error"])

        message = f"✅ 已更新章节\n- 当前字数: {result['word_count']} 字\n- 模式: {mode}"
        return ToolResult(
            success=True,
            data={"chapter_id": chapter_id, "word_count": result["word_count"], "mode": mode},
            message=message,
            extractable_values={"CHAPTER_ID": chapter_id, "WORD_COUNT": result["word_count"]}
        )

    except Exception as e:
        logger.error(f"更新章节失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"更新章节失败: {str(e)}")



@tool(
    name="delete_chapter",
    description="删除指定章节"
)
async def delete_chapter(chapter_id: str, **kwargs) -> ToolResult:
    """删除章节（Agent工具接口）"""
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="项目未打开")
        
        project_path = project_context.get_project_path()
        management_service = ChapterManagementService(project_path)
        
        result = management_service.delete_chapter(chapter_id)
        
        message = f"✅ 已删除章节: {result['title']}"
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"删除章节失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"删除章节失败: {str(e)}")


@tool(
    name="move_chapter",
    description="移动章节到新位置"
)
async def move_chapter(chapter_id: str, new_order: int, **kwargs) -> ToolResult:
    """移动章节（Agent工具接口）"""
    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="项目未打开")
        
        project_path = project_context.get_project_path()
        management_service = ChapterManagementService(project_path)
        
        result = management_service.move_chapter(chapter_id, new_order)
        
        message = f"✅ 已移动章节\n"
        message += f"- 标题: {result['title']}\n"
        message += f"- 新位置: 第 {result['new_order']} 章"
        
        return ToolResult(
            success=True,
            data=result,
            message=message,
            extractable_values={
                "CHAPTER_ID": result["new_chapter_id"],
                "CHAPTER_ORDER": result["new_order"]
            }
        )
    
    except Exception as e:
        logger.error(f"移动章节失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"移动章节失败: {str(e)}")


def _format_chapter_detail(
    result: dict,
    include_content: bool = True,
    include_entities: bool = True,
    include_events: bool = True,
    include_relations: bool = True
) -> str:
    """格式化章节详情输出
    
    Args:
        result: 查询结果
        include_content: 是否包含内容
        include_entities: 是否包含实体
        include_events: 是否包含事件
        include_relations: 是否包含关系
        
    Returns:
        格式化的Markdown文本
    """
    output_lines = []
    
    # 标题
    title = result.get("title", "未知章节")
    output_lines.append(f"# {title}")
    output_lines.append("")
    
    # 基本信息
    output_lines.append("## 📖 基本信息")
    output_lines.append("")
    output_lines.append(f"- **作品**: {result.get('work_name', '未知')}")
    output_lines.append(f"- **章节ID**: {result.get('chapter_id', '未知')}")
    output_lines.append(f"- **章节顺序**: 第 {result.get('chapter_num', '?')} 章")
    output_lines.append(f"- **字数**: {result.get('word_count', 0):,} 字")
    output_lines.append(f"- **数据来源**: {result.get('source', 'unknown')}")
    output_lines.append("")
    
    # 内容摘要
    if include_content:
        source = result.get("source")
        
        if source == "l1_index":
            # L1索引数据
            output_lines.append("## 📝 内容摘要")
            output_lines.append("")
            
            one_line = result.get("one_line_summary")
            if one_line:
                output_lines.append(f"**一句话摘要**: {one_line}")
                output_lines.append("")
            
            detailed = result.get("detailed_summary")
            if detailed:
                output_lines.append(f"**详细摘要**:")
                output_lines.append(detailed)
                output_lines.append("")
            
        
        elif source == "raw_file":
            # 原文摘要
            output_lines.append("## 📝 原文摘要")
            output_lines.append("")
            output_lines.append(f"**注意**: {result.get('note', '')}")
            output_lines.append("")
            content_preview = result.get("content_preview", "")
            if content_preview:
                output_lines.append(content_preview)
                output_lines.append("")
    
    # 实体信息（仅L1索引）
    if include_entities and result.get("source") == "l1_index":
        entities = result.get("entities", [])
        if entities:
            output_lines.append("## 👥 涉及实体")
            output_lines.append("")
            for i, entity in enumerate(entities[:10], 1):  # 最多显示10个
                name = entity.get("name", "")
                entity_type = entity.get("type", "")
                output_lines.append(f"**{i}. {name}** ({entity_type})")
            output_lines.append("")
    
    # 事件信息（仅L1索引）
    if include_events and result.get("source") == "l1_index":
        events = result.get("events", [])
        if events:
            output_lines.append("## 📅 主要事件")
            output_lines.append("")
            for i, event in enumerate(events[:5], 1):  # 最多显示5个
                output_lines.append(f"**{i}. {event}**")
            output_lines.append("")
    
    # 关系信息（仅L1索引）
    if include_relations and result.get("source") == "l1_index":
        relations = result.get("relations", [])
        if relations:
            output_lines.append("## 🔗 人物关系")
            output_lines.append("")
            for i, rel in enumerate(relations[:5], 1):  # 最多显示5个
                source = rel.get("source", "")
                target = rel.get("target", "")
                relation_type = rel.get("relation_type", "")
                output_lines.append(f"**{i}. {source} → {target}** ({relation_type})")
            output_lines.append("")
    
    return "\n".join(output_lines)


# ==================== 统一章节工具入口 ====================

@tool(
    name="get_chapter",
    description="统一章节获取工具：获取章节内容、详情或尾部。通过 mode 参数选择获取方式"
)
async def get_chapter(
    chapter_order: Optional[int] = None,
    chapter_id: Optional[str] = None,
    mode: str = "summary",
    tail_chars: int = 500,
    **kwargs
) -> ToolResult:
    """统一章节获取工具
    
    通过 mode 参数选择获取方式，委托给对应的专用工具。
    
    Args:
        chapter_order: 章节顺序（1-based）
        chapter_id: 章节ID
        mode: 获取模式
            - "summary" - 获取章节摘要（默认）
            - "tail" - 获取尾部内容（用于续写衔接）
            - "tree" - 获取章节树结构
        tail_chars: 尾部字符数（仅 tail 模式）
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    mode = mode.lower().strip()
    
    if mode == "summary":
        return await get_chapter_summary(
            chapter_order=chapter_order,
            chapter_id=chapter_id,
            **kwargs
        )
    
    elif mode == "tail":
        # 需要导入 context_tools
        from app.novel_tools.agent.context_tools import get_chapter_tail_tool
        return await get_chapter_tail_tool(
            chapter_order=chapter_order,
            chars=tail_chars,
            **kwargs
        )
    
    elif mode == "tree":
        # 获取章节树结构
        return await get_chapter_tree(**kwargs)
    
    else:
        return ToolResult(
            success=False,
            error=f"未知的获取模式: {mode}。支持的模式: summary, tail, tree"
        )


@tool(
    name="edit_chapter",
    description="统一章节编辑工具：创建、更新、删除或移动章节。通过 action 参数选择操作"
)
async def edit_chapter(
    action: str,
    chapter_id: Optional[str] = None,
    title: Optional[str] = None,
    content: str = "",
    new_order: Optional[int] = None,
    mode: str = "replace",
    **kwargs
) -> ToolResult:
    """统一章节编辑工具
    
    通过 action 参数选择操作，委托给对应的专用工具。
    
    Args:
        action: 操作类型
            - "create" - 创建新章节
            - "update" - 更新章节内容
            - "delete" - 删除章节
            - "move" - 移动章节位置
        chapter_id: 章节ID（update/delete/move 需要）
        title: 章节标题（create 需要）
        content: 章节内容（create/update 需要）
        new_order: 新位置（move 需要）
        mode: 更新模式（update 时使用）- replace/append
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    action = action.lower().strip()
    
    if action == "create":
        if not title:
            return ToolResult(success=False, error="创建章节需要提供 title 参数")
        return await create_chapter(title=title, content=content, **kwargs)
    
    elif action == "update":
        if not chapter_id:
            return ToolResult(success=False, error="更新章节需要提供 chapter_id 参数")
        return await update_chapter_content(
            chapter_id=chapter_id, 
            content=content, 
            mode=mode, 
            **kwargs
        )
    
    elif action == "delete":
        if not chapter_id:
            return ToolResult(success=False, error="删除章节需要提供 chapter_id 参数")
        return await delete_chapter(chapter_id=chapter_id, **kwargs)
    
    elif action == "move":
        if not chapter_id or new_order is None:
            return ToolResult(success=False, error="移动章节需要提供 chapter_id 和 new_order 参数")
        return await move_chapter(chapter_id=chapter_id, new_order=new_order, **kwargs)
    
    elif action == "generate":
        # 生成章节内容
        from app.novel_tools.agent.generation_tools import generate_chapter_content_local_tool
        return await generate_chapter_content_local_tool(
            chapter_order=kwargs.get("chapter_order"),
            prompt=content or kwargs.get("prompt", ""),
            **kwargs
        )
    
    else:
        return ToolResult(
            success=False,
            error=f"未知的操作类型: {action}。支持的操作: create, update, delete, move, generate"
        )
