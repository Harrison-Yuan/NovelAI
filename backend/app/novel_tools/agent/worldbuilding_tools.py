"""世界观相关 Agent 工具"""

from typing import Optional
from sqlalchemy.orm import Session
from app.novel_tools.query.worldbuilding_search import WorldbuildingSearchService
from app.models import User
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="search_worldbuilding",
    description="搜索世界观设定，基于语义搜索找到相关的世界观内容"
)
async def search_worldbuilding(
    work_id: str,
    query: str,
    limit: int = 5,
    score_threshold: float = 0.7,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """搜索世界观设定（Agent工具接口）
    
    Args:
        work_id: 作品ID
        query: 搜索查询
        limit: 返回结果数量限制，默认5
        score_threshold: 相似度阈值，默认0.7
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
        
        logger.info(f"🔍 搜索世界观设定: query={query}")
        
        # 初始化服务
        search_service = WorldbuildingSearchService(work_id, user.id)
        
        # 执行搜索
        result = await search_service.search_worldbuilding(
            query=query,
            limit=limit,
            score_threshold=score_threshold
        )
        
        # 检查是否有错误
        if "error" in result:
            return ToolResult(
                success=False,
                error=result["error"]
            )
        
        # 格式化输出
        message = search_service.format_search_results(result)
        
        # 记录数据来源
        source = result.get("source", "unknown")
        logger.info(f"📂 数据来源: {source}")
        logger.info(f"✅ 找到 {result.get('total', 0)} 个相关设定")
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 搜索世界观设定失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )


@tool(
    name="get_worldbuilding_summary",
    description="获取世界观设定摘要，查看作品的世界观设定概况"
)
async def get_worldbuilding_summary(
    work_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取世界观设定摘要（Agent工具接口）
    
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
        
        logger.info(f"📋 获取世界观摘要: work_id={work_id}")
        
        # 初始化服务
        search_service = WorldbuildingSearchService(work_id, user.id)
        
        # 获取摘要
        result = search_service.get_worldbuilding_summary(db)
        
        # 格式化输出
        message = search_service.format_summary_results(result)
        
        # 记录数据来源
        source = result.get("source", "unknown")
        logger.info(f"📂 数据来源: {source}")
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 获取世界观摘要失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取摘要失败: {str(e)}"
        )
