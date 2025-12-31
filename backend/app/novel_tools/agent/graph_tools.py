"""图查询工具"""

from typing import Optional, List
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger
from app.novel_tools.query.graph_query import GraphQueryService
from app.services.knowledge_graph.kuzu_utils import kuzu_db_exists
from app.services.project.project_context import project_context
from app.novel_tools.data.l1_reader import L1IndexReader

logger = get_logger(__name__)


@tool(
    name="query_entities",
    description="查询实体（人物、地点、物品）"
)
async def query_entities(
    entity_type: Optional[str] = None,
    entity_name: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询实体（Agent工具接口）
    
    Args:
        entity_type: 实体类型（Person/Location/Item）
        entity_name: 实体名称（模糊匹配）
        chapter_id: 章节ID（暂未使用）
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        # 🔥 类型映射：将用户友好的类型映射为 L1 数据中的实际类型
        TYPE_MAPPING = {
            "character": "Person",
            "人物": "Person",
            "角色": "Person",
            "item": "Item",
            "物品": "Item",
            "concept": "Concept",
            "概念": "Concept",
            "location": "Location",
            "地点": "Location"
        }
        
        # 应用类型映射
        if entity_type and entity_type.lower() in TYPE_MAPPING:
            original_type = entity_type
            entity_type = TYPE_MAPPING[entity_type.lower()]
            logger.info(f"🔄 类型映射: '{original_type}' → '{entity_type}'")
        
        logger.info(f"🔍 查询实体: type={entity_type}, name={entity_name}")
        
        # 步骤 1：检查 Kuzu 数据库是否存在
        
        has_kuzu = await kuzu_db_exists()
        
        if has_kuzu:
            # 步骤 2：尝试从 Kuzu 查询
            logger.info("📊 从 Kuzu 数据库查询")
            
            graph_service = GraphQueryService()
            if await graph_service.initialize():
                result = await graph_service.query_entities(entity_type, entity_name, limit)
                
                if result.get("entities"):
                    # 查询成功
                    message = graph_service.format_entity_results(result, entity_type)
                    
                    # 提取章节信息
                    extractable_values = {}
                    entities = result["entities"]
                    if entities:
                        first_entity = entities[0]
                        if "first_chapter" in first_entity:
                            extractable_values["CHAPTER_ORDER"] = first_entity["first_chapter"]
                            extractable_values["CHAPTER_ID"] = first_entity.get("first_chapter_id", first_entity["first_chapter"])
                        extractable_values["ENTITY_NAMES"] = [e.get("name") for e in entities if e.get("name")]
                    
                    return ToolResult(
                        success=True,
                        data=result,
                        message=message,
                        extractable_values=extractable_values
                    )
        
        # 步骤 3：降级到 L1 查询
        logger.warning("⚠️ Kuzu 数据库不存在或无结果，降级到 L1 查询")
        
        
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法查询实体"
            )
        
        l1_reader = L1IndexReader(project_path)
        l1_results = await l1_reader.query_all_entities(entity_name, entity_type, limit)
        
        if not l1_results:
            return ToolResult(
                success=False,
                error=f"未找到实体 '{entity_name}'，请检查名称是否正确或先提取 L1 数据"
            )
        
        # 🔥 获取第一个实体的完整图数据（关系、事件等）
        first_entity_name = l1_results[0].get("name")
        chapter_ids = list(set([r.get("chapter_id") for r in l1_results if r.get("chapter_id")]))
        
        logger.info(f"📊 获取实体图数据: {first_entity_name}, 章节: {len(chapter_ids)}")
        graph_data = await l1_reader.get_entity_graph_data(first_entity_name, chapter_ids)
        
        # 格式化结果（包含图数据）
        message = _format_l1_entity_results(l1_results, entity_name)
        
        # 添加图数据摘要到消息
        if graph_data["relations"] or graph_data["events"]:
            message += f"\n\n**关联数据**：\n"
            if graph_data["relations"]:
                message += f"- {len(graph_data['relations'])} 个关系\n"
            if graph_data["events"]:
                message += f"- {len(graph_data['events'])} 个相关事件\n"
        
        # 提取章节信息
        extractable_values = {}
        if l1_results:
            first_result = l1_results[0]
            extractable_values["CHAPTER_ORDER"] = first_result.get("chapter_id")
            extractable_values["CHAPTER_ID"] = first_result.get("chapter_id")
            extractable_values["ENTITY_NAMES"] = [r.get("name") for r in l1_results if r.get("name")]
        
        return ToolResult(
            success=True,
            data={
                "entities": l1_results,
                "graph_data": graph_data,
                "source": "L1"
            },
            message=message,
            extractable_values=extractable_values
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
    person_name: Optional[str] = None,
    relationship_type: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询人物关系（Agent工具接口）
    
    Args:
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
        graph_service = GraphQueryService()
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
    event_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    chapter_range: Optional[int] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询事件（Agent工具接口）
    
    Args:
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
        graph_service = GraphQueryService()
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
    conflict_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """查询矛盾/冲突（Agent工具接口）
    
    Args:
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
        graph_service = GraphQueryService()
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


def _format_l1_entity_results(results: List[dict], entity_name: str) -> str:
    """格式化 L1 实体查询结果
    
    Args:
        results: L1 查询结果列表
        entity_name: 查询的实体名称
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    output_lines.append(f"# 实体查询结果：{entity_name}")
    output_lines.append(f"**数据来源**：L1 章节级数据")
    output_lines.append(f"**找到 {len(results)} 个匹配结果**")
    output_lines.append("")
    
    for i, entity in enumerate(results[:10], 1):  # 最多显示 10 个
        chapter_id = entity.get("chapter_id", "未知")
        name = entity.get("name", "未知")
        entity_type = entity.get("type", "未知")
        description = entity.get("description", "")
        
        output_lines.append(f"## {i}. {name}（{entity_type}）")
        output_lines.append(f"**章节**：{chapter_id}")
        if description:
            output_lines.append(f"**描述**：{description[:100]}...")
        output_lines.append("")
    
    if len(results) > 10:
        output_lines.append(f"... 还有 {len(results) - 10} 个结果未显示")
    
    return "\n".join(output_lines)

