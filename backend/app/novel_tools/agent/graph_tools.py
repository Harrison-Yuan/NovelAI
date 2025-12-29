"""图查询相关 Agent 工具"""

from typing import Optional
from app.novel_tools.query.graph_query import GraphQueryService
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="query_entities",
    description="查询实体（人物、地点、物品）"
)
async def query_entities(
    work_id: str,
    entity_type: Optional[str] = None,
    entity_name: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询实体（Agent工具接口）
    
    Args:
        work_id: 作品ID
        entity_type: 实体类型（Person/Location/Item）
        entity_name: 实体名称（模糊匹配）
        chapter_id: 章节ID（暂未使用）
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        logger.info(f"🔍 查询实体: type={entity_type}, name={entity_name}")
        
        # 初始化服务
        graph_service = GraphQueryService(work_id)
        if not await graph_service.initialize():
            return ToolResult(
                success=False,
                error="初始化图数据库失败"
            )
        
        # 查询实体
        result = await graph_service.query_entities(entity_type, entity_name, limit)
        
        # 格式化输出
        message = graph_service.format_entity_results(result, entity_type)
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 查询实体失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )


@tool(
    name="query_relationships",
    description="查询人物关系"
)
async def query_relationships(
    work_id: str,
    person_name: Optional[str] = None,
    relationship_type: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询人物关系（Agent工具接口）
    
    Args:
        work_id: 作品ID
        person_name: 人物名称
        relationship_type: 关系类型
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        logger.info(f"🔍 查询关系: person={person_name}, type={relationship_type}")
        
        # 初始化服务
        graph_service = GraphQueryService(work_id)
        if not await graph_service.initialize():
            return ToolResult(
                success=False,
                error="初始化图数据库失败"
            )
        
        # 查询关系
        result = await graph_service.query_relationships(person_name, relationship_type, limit)
        
        # 格式化输出
        message = graph_service.format_relationship_results(result)
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 查询关系失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )


@tool(
    name="query_events",
    description="查询事件"
)
async def query_events(
    work_id: str,
    event_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    chapter_range: Optional[int] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询事件（Agent工具接口）
    
    Args:
        work_id: 作品ID
        event_type: 事件类型
        participant: 参与者名称
        chapter_id: 章节ID
        chapter_range: 查询前N章的事件
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        logger.info(f"🔍 查询事件: type={event_type}, participant={participant}, chapter_range={chapter_range}")
        
        # 初始化服务
        graph_service = GraphQueryService(work_id)
        if not await graph_service.initialize():
            return ToolResult(
                success=False,
                error="初始化图数据库失败"
            )
        
        # 查询事件
        result = await graph_service.query_events(
            event_type=event_type,
            participant=participant,
            chapter_id=chapter_id,
            chapter_range=chapter_range,
            limit=limit
        )
        
        # 格式化输出
        message = graph_service.format_event_results(result)
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 查询事件失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )


@tool(
    name="query_conflicts",
    description="查询矛盾/冲突"
)
async def query_conflicts(
    work_id: str,
    conflict_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询矛盾/冲突（Agent工具接口）
    
    Args:
        work_id: 作品ID
        conflict_type: 矛盾类型
        participant: 参与者名称
        chapter_id: 章节ID
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        logger.info(f"🔍 查询矛盾: type={conflict_type}, participant={participant}")
        
        # 初始化服务
        graph_service = GraphQueryService(work_id)
        if not await graph_service.initialize():
            return ToolResult(
                success=False,
                error="初始化图数据库失败"
            )
        
        # 查询矛盾
        result = await graph_service.query_conflicts(
            conflict_type=conflict_type,
            participant=participant,
            chapter_id=chapter_id,
            limit=limit
        )
        
        # 格式化输出
        message = graph_service.format_conflict_results(result)
        
        return ToolResult(
            success=True,
            data=result,
            message=message
        )
    
    except Exception as e:
        logger.error(f"❌ 查询矛盾失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )
