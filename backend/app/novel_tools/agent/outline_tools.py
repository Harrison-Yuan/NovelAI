"""大纲相关 Agent 工具"""

from typing import Optional
from sqlalchemy.orm import Session
from app.novel_tools.query.outline_query import OutlineQueryService
from app.models import User
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_work_outlines",
    description="获取指定作品的所有大纲列表"
)
async def get_work_outlines(
    work_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取作品大纲列表（Agent工具接口）
    
    Args:
        work_id: 作品ID
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"📋 获取作品大纲列表: work_id={work_id}")
        
        service = OutlineQueryService(user.id)
        result = service.get_work_outlines(db, work_id)
        
        if not result:
            return ToolResult(
                success=True,
                data=[],
                message=f"作品 {work_id} 暂无大纲"
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"成功获取 {len(result)} 个大纲"
        )
    
    except Exception as e:
        logger.error(f"❌ 获取作品大纲列表失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲列表失败"
        )


@tool(
    name="get_all_outlines",
    description="获取用户所有大纲列表（包括系统模板和用户自建大纲）"
)
async def get_all_outlines(
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取用户所有大纲（Agent工具接口）
    
    Args:
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"📋 获取所有大纲")
        
        service = OutlineQueryService(user.id)
        result = service.get_all_outlines(db)
        
        if not result:
            return ToolResult(
                success=True,
                data=[],
                message="暂无大纲"
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"成功获取 {len(result)} 个大纲"
        )
    
    except Exception as e:
        logger.error(f"❌ 获取所有大纲失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="获取所有大纲失败"
        )


@tool(
    name="get_outline_detail",
    description="获取单个大纲的完整详情，包括所有章节信息"
)
async def get_outline_detail(
    outline_id: str = None,
    title: str = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲详情（Agent工具接口）
    
    Args:
        outline_id: 大纲ID（与title二选一）
        title: 大纲标题（与outline_id二选一，支持模糊匹配）
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        service = OutlineQueryService(user.id)
        
        # 如果提供了标题，先通过标题查找
        if title and not outline_id:
            logger.info(f"📋 通过标题查询大纲: title={title}")
            result = service.get_outline_by_title(db, title)
            
            if not result:
                return ToolResult(
                    success=False,
                    error=f"未找到标题包含'{title}'的大纲",
                    message=f"未找到标题包含'{title}'的大纲。您可能需要先创建或导入这个大纲。"
                )
            
            if result.get("multiple"):
                # 多个匹配
                return ToolResult(
                    success=False,
                    error=f"找到多个匹配的大纲，请指定更精确的标题",
                    data=result,
                    message=f"找到 {result['count']} 个匹配的大纲，请指定更精确的标题"
                )
            
            # 唯一匹配，result 已经是详情
            outline_detail = result
        else:
            if not outline_id:
                return ToolResult(
                    success=False,
                    error="必须提供 outline_id 或 title 参数",
                    message="必须提供大纲ID或标题"
                )
            
            logger.info(f"📋 获取大纲详情: outline_id={outline_id}")
            outline_detail = service.get_outline_detail(db, outline_id)
        
        if not outline_detail:
            return ToolResult(
                success=False,
                error="大纲不存在或无权限访问",
                message=f"未找到大纲 ID: {outline_id}"
            )
        
        chapter_count = len(outline_detail.get("structure", {}).get("chapters", []))
        
        return ToolResult(
            success=True,
            data=outline_detail,
            message=f"成功获取大纲详情，包含 {chapter_count} 个章节"
        )
    
    except Exception as e:
        logger.error(f"❌ 获取大纲详情失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲详情失败"
        )


@tool(
    name="search_outline_chapters",
    description="在大纲中搜索章节"
)
async def search_outline_chapters(
    outline_id: str,
    keyword: Optional[str] = None,
    start_chapter: Optional[int] = None,
    end_chapter: Optional[int] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """搜索大纲章节（Agent工具接口）
    
    Args:
        outline_id: 大纲ID
        keyword: 搜索关键词（可选）
        start_chapter: 起始章节号（可选）
        end_chapter: 结束章节号（可选）
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"🔍 搜索大纲章节: outline_id={outline_id}, keyword={keyword}")
        
        # 构建章节范围
        chapter_range = None
        if start_chapter is not None and end_chapter is not None:
            chapter_range = (start_chapter, end_chapter)
        
        service = OutlineQueryService(user.id)
        result = service.search_outline_chapters(db, outline_id, keyword, chapter_range)
        
        if not result:
            search_desc = []
            if keyword:
                search_desc.append(f"关键词'{keyword}'")
            if chapter_range:
                search_desc.append(f"章节范围{chapter_range[0]}-{chapter_range[1]}")
            
            message = f"未找到匹配的章节"
            if search_desc:
                message += f"（{', '.join(search_desc)}）"
            
            return ToolResult(
                success=True,
                data=[],
                message=message
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"找到 {len(result)} 个匹配的章节"
        )
    
    except Exception as e:
        logger.error(f"❌ 搜索大纲章节失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="搜索大纲章节失败"
        )


@tool(
    name="get_outline_templates",
    description="获取系统模板库中的大纲模板列表"
)
async def get_outline_templates(
    category: str = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲模板列表（Agent工具接口）
    
    Args:
        category: 模板分类（可选）
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"📚 获取大纲模板: category={category}")
        
        service = OutlineQueryService(user.id)
        templates = service.get_outline_templates(db, category)
        
        message = service.format_template_list_message(templates)
        
        return ToolResult(
            success=True,
            data=templates,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 获取大纲模板失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲模板失败"
        )


@tool(
    name="get_outline_template_detail",
    description="获取大纲模板库中某个模板的详细信息"
)
async def get_outline_template_detail(
    template_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲模板详情（Agent工具接口）
    
    Args:
        template_id: 模板ID
        db: 数据库会话
        user: 当前用户
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"📚 获取模板详情: template_id={template_id}")
        
        service = OutlineQueryService(user.id)
        template_detail = service.get_template_detail(db, template_id)
        
        if not template_detail:
            return ToolResult(
                success=False,
                error="模板不存在",
                message=f"未找到ID为 {template_id} 的模板"
            )
        
        return ToolResult(
            success=True,
            data=template_detail,
            message=f"成功获取模板详情: {template_detail['name']}"
        )
    
    except Exception as e:
        logger.error(f"❌ 获取模板详情失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message="获取模板详情失败"
        )
