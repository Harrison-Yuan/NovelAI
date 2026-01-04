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
    
    策略：L1优先 + 图数据库补充
    
    搜索范围：
    1. entities/nodes - 直接实体定义
    2. events.participants - 事件参与者
    3. conflicts.participants - 冲突参与者
    4. relations - 关系中的source/target
    5. summaries - 章节摘要中提及
    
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
        
        # 🔥 参数别名处理：支持 name 作为 entity_name 的别名
        if entity_name is None and kwargs.get("name"):
            entity_name = kwargs.get("name")
        
        logger.info(f"🔍 查询实体: type={entity_type}, name={entity_name}")
        
        # 检查项目是否打开
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法查询实体"
            )
        
        # 步骤1: 从 L1 查询（优先）
        l1_reader = L1IndexReader(project_path)
        l1_results = await l1_reader.query_all_entities(entity_name, entity_type, limit)
        
        # 步骤2: 尝试从图数据库补充
        graph_results = []
        has_kuzu = await kuzu_db_exists()
        
        if has_kuzu:
            try:
                graph_service = GraphQueryService()
                if await graph_service.initialize():
                    result = await graph_service.query_entities(entity_type, entity_name, limit)
                    graph_results = result.get("entities", [])
                    # 标记数据来源
                    for e in graph_results:
                        e["data_source"] = "Graph"
            except Exception as e:
                logger.warning(f"图数据库查询失败，已使用L1数据: {e}")
        
        # 步骤3: 合并结果（去重）
        combined = l1_results.copy()
        seen_keys = set()
        
        for r in l1_results:
            key = f"{r.get('name', '')}_{r.get('chapter_id', '')}"
            seen_keys.add(key)
        
        for r in graph_results:
            key = f"{r.get('name', '')}_{r.get('first_chapter', '')}"
            if key not in seen_keys:
                combined.append(r)
                seen_keys.add(key)
        
        if not combined:
            return ToolResult(
                success=True,
                data={"entities": [], "source": "L1+Graph"},
                metadata={"message": f"未找到名为 '{entity_name}' 的实体。请检查名称是否正确或先提取 L1 数据。"}
            )
        
        # 获取第一个实体的图数据（关系、事件等）
        first_entity_name = combined[0].get("name")
        chapter_ids = list(set([r.get("chapter_id") for r in combined if r.get("chapter_id")]))
        
        logger.info(f"📊 获取实体图数据: {first_entity_name}, 章节: {len(chapter_ids)}")
        graph_data = await l1_reader.get_entity_graph_data(first_entity_name, chapter_ids[:10])
        
        # 获取作品名称
        config = project_context.get_config()
        work_name = config.get("work_name", "未知作品")
        
        # 格式化结果
        message = _format_l1_entity_results(combined[:limit], entity_name, graph_data, work_name)
        
        # 提取章节信息
        extractable_values = {}
        if combined:
            first_result = combined[0]
            extractable_values["CHAPTER_ORDER"] = first_result.get("chapter_id")
            extractable_values["CHAPTER_ID"] = first_result.get("chapter_id")
            extractable_values["ENTITY_NAMES"] = [r.get("name") for r in combined if r.get("name")]
        
        return ToolResult(
            success=True,
            data={
                "entities": combined[:limit],
                "graph_data": graph_data,
                "source": "L1+Graph"
            },
            metadata={"message": message},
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
    
    策略：L1优先 + 图数据库补充
    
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
        
        # 检查项目是否打开
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法查询关系"
            )
        
        # 步骤1: 从 L1 查询（优先）
        l1_reader = L1IndexReader(project_path)
        l1_results = await l1_reader.query_all_relationships(person_name, relationship_type, limit)
        
        # 步骤2: 尝试从图数据库补充
        graph_results = []
        has_kuzu = await kuzu_db_exists()
        
        if has_kuzu:
            try:
                graph_service = GraphQueryService()
                if await graph_service.initialize():
                    result = await graph_service.query_relationships(person_name, relationship_type, limit)
                    graph_results = result.get("relationships", [])
                    # 标记数据来源
                    for r in graph_results:
                        r["data_source"] = "Graph"
            except Exception as e:
                logger.warning(f"图数据库查询失败，已使用L1数据: {e}")
        
        # 步骤3: 合并结果（去重）
        combined = l1_results.copy()
        seen_keys = set()
        
        for r in l1_results:
            key = f"{r.get('source', '')}_{r.get('target', '')}_{r.get('type', '')}"
            seen_keys.add(key)
        
        for r in graph_results:
            key = f"{r.get('source', '')}_{r.get('target', '')}_{r.get('type', '')}"
            if key not in seen_keys:
                combined.append(r)
                seen_keys.add(key)
        
        if not combined:
            return ToolResult(
                success=True,
                data={"relationships": [], "source": "L1+Graph"},
                metadata={"message": f"未找到与 '{person_name}' 相关的关系记录。请检查名称是否正确。"}
            )
        
        # 格式化输出
        message = _format_relationship_results(combined, person_name)
        
        return ToolResult(
            success=True,
            data={"relationships": combined[:limit], "source": "L1+Graph"},
            metadata={"message": message}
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
    
    策略：L1优先 + 图数据库补充
    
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
        
        # 检查项目是否打开
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法查询事件"
            )
        
        # 步骤1: 从 L1 查询（优先）
        l1_reader = L1IndexReader(project_path)
        l1_results = await l1_reader.query_all_events(participant, event_type, chapter_range, limit)
        
        # 步骤2: 尝试从图数据库补充
        graph_results = []
        has_kuzu = await kuzu_db_exists()
        
        if has_kuzu:
            try:
                graph_service = GraphQueryService()
                if await graph_service.initialize():
                    result = await graph_service.query_events(
                        event_type=event_type,
                        participant=participant,
                        chapter_id=chapter_id,
                        chapter_range=chapter_range,
                        limit=limit
                    )
                    graph_results = result.get("events", [])
                    # 标记数据来源
                    for e in graph_results:
                        e["data_source"] = "Graph"
            except Exception as e:
                logger.warning(f"图数据库查询失败，已使用L1数据: {e}")
        
        # 步骤3: 合并结果（去重）
        combined = l1_results.copy()
        seen_keys = set()
        
        for e in l1_results:
            key = f"{e.get('id', '')}_{e.get('summary', '')[:20]}"
            seen_keys.add(key)
        
        for e in graph_results:
            key = f"{e.get('id', '')}_{e.get('summary', '')[:20]}"
            if key not in seen_keys:
                combined.append(e)
                seen_keys.add(key)
        
        if not combined:
            return ToolResult(
                success=True,
                data={"events": [], "source": "L1+Graph"},
                metadata={"message": f"未找到与 '{participant}' 相关的事件记录。请检查名称是否正确。"}
            )
        
        # 格式化输出
        message = _format_event_results(combined, participant)
        
        return ToolResult(
            success=True,
            data={"events": combined[:limit], "source": "L1+Graph"},
            metadata={"message": message}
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
            metadata={"message": message}
        )
    
    except Exception as e:
        logger.error(f"❌ 查询矛盾失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )


def _format_l1_entity_results(results: List[dict], entity_name: str, graph_data: dict = None, work_name: str = "未知作品") -> str:
    """格式化 L1 实体查询结果（包含图数据和作品名称）
    
    Args:
        results: L1 查询结果列表
        entity_name: 查询的实体名称
        graph_data: 图数据（关系、事件等）
        work_name: 作品名称
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    # 🔥 首先显示作品名称
    output_lines.append(f"# 实体查询结果：{entity_name}")
    output_lines.append(f"**作品**：{work_name}")  # 添加作品信息
    output_lines.append(f"**数据来源**：L1 章节级数据")
    output_lines.append(f"**找到 {len(results)} 个匹配结果**")
    output_lines.append("")
    
    # 显示第一个实体的详细信息
    if results:
        first_entity = results[0]
        chapter_id = first_entity.get("chapter_id", "未知")
        name = first_entity.get("name", "未知")
        entity_type = first_entity.get("type", "未知")
        description = first_entity.get("description", "")
        importance = first_entity.get("importance", "")
        
        output_lines.append(f"## 实体详情")
        output_lines.append(f"**名称**：{name}")
        output_lines.append(f"**类型**：{entity_type}")
        output_lines.append(f"**首次出现**：{chapter_id}")
        if importance:
            output_lines.append(f"**重要性**：{importance}")
        if description:
            output_lines.append(f"**描述**：{description}")
        output_lines.append("")
    
    # 显示图数据（关系和事件）
    if graph_data:
        relations = graph_data.get("relations", [])
        events = graph_data.get("events", [])
        
        # 显示关系
        if relations:
            output_lines.append(f"## 关联关系（{len(relations)} 个）")
            for i, rel in enumerate(relations[:5], 1):  # 最多显示5个
                rel_type = rel.get("type", "未知")
                target = rel.get("target", "未知")
                description = rel.get("description", "")
                chapter_id = rel.get("chapter_id", "")
                
                output_lines.append(f"### {i}. {rel_type} → {target}")
                if chapter_id:
                    output_lines.append(f"**章节**：{chapter_id}")
                if description:
                    output_lines.append(f"**说明**：{description}")
                output_lines.append("")
            
            if len(relations) > 5:
                output_lines.append(f"... 还有 {len(relations) - 5} 个关系未显示")
                output_lines.append("")
        
        # 显示事件（包含完整关联实体信息）
        if events:
            output_lines.append(f"## 相关事件（{len(events)} 个）")
            for i, event in enumerate(events[:5], 1):  # 最多显示5个
                event_id = event.get("id", "")
                event_type = event.get("type", "未知")
                summary = event.get("summary", event.get("description", ""))
                chapter_id = event.get("chapter_id", "")
                
                # 🔥 获取事件关联的实体（兼容新旧格式）
                entities = event.get("entities", {})
                persons = entities.get("persons", event.get("participants", []))
                location = entities.get("location", "")
                time_indicator = entities.get("time", "")
                items = entities.get("items", [])
                
                output_lines.append(f"### {i}. {summary}")
                if chapter_id:
                    output_lines.append(f"**章节**：{chapter_id}")
                if persons:
                    output_lines.append(f"**参与者**：{', '.join(persons)}")
                if location:
                    output_lines.append(f"**地点**：{location}")
                if time_indicator:
                    output_lines.append(f"**时间**：{time_indicator}")
                if items:
                    output_lines.append(f"**道具**：{', '.join(items)}")
                output_lines.append("")
            
            if len(events) > 5:
                output_lines.append(f"... 还有 {len(events) - 5} 个事件未显示")
                output_lines.append("")
    
    # 如果有多个匹配结果，显示其他出现位置
    if len(results) > 1:
        output_lines.append(f"## 其他出现位置（{len(results) - 1} 处）")
        for i, entity in enumerate(results[1:6], 2):  # 显示2-6个
            chapter_id = entity.get("chapter_id", "未知")
            description = entity.get("description", "")
            output_lines.append(f"- **章节 {chapter_id}**：{description[:50] if description else '无描述'}...")
        
        if len(results) > 6:
            output_lines.append(f"- ... 还有 {len(results) - 6} 处未显示")
        output_lines.append("")
    
    return "\n".join(output_lines)


def _format_relationship_results(results: List[dict], person_name: str) -> str:
    """格式化关系查询结果
    
    Args:
        results: 关系列表
        person_name: 查询的人物名称
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    output_lines.append(f"# 关系查询结果：{person_name or '全部'}")
    output_lines.append(f"**找到 {len(results)} 个关系**")
    output_lines.append("")
    
    for i, rel in enumerate(results[:10], 1):
        source = rel.get("source", "未知")
        target = rel.get("target", "未知")
        rel_type = rel.get("type", "未知关系")
        description = rel.get("description", "")
        chapter_id = rel.get("chapter_id", "")
        data_source = rel.get("data_source", "L1")
        
        output_lines.append(f"### {i}. {source} —[{rel_type}]→ {target}")
        if chapter_id:
            output_lines.append(f"**章节**：{chapter_id}")
        if description:
            output_lines.append(f"**描述**：{description}")
        output_lines.append(f"**数据来源**：{data_source}")
        output_lines.append("")
    
    if len(results) > 10:
        output_lines.append(f"... 还有 {len(results) - 10} 个关系未显示")
    
    return "\n".join(output_lines)


def _format_event_results(results: List[dict], participant: str) -> str:
    """格式化事件查询结果
    
    Args:
        results: 事件列表
        participant: 查询的参与者
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    output_lines.append(f"# 事件查询结果：{participant or '全部'}")
    output_lines.append(f"**找到 {len(results)} 个事件**")
    output_lines.append("")
    
    for i, event in enumerate(results[:10], 1):
        summary = event.get("summary", "未知事件")
        event_type = event.get("type", "")
        chapter_id = event.get("chapter_id", "")
        participants = event.get("participants", [])
        importance = event.get("importance", 5)
        data_source = event.get("data_source", "L1")
        
        output_lines.append(f"### {i}. {summary}")
        if event_type:
            output_lines.append(f"**类型**：{event_type}")
        if chapter_id:
            output_lines.append(f"**章节**：{chapter_id}")
        if participants:
            output_lines.append(f"**参与者**：{', '.join(participants[:5])}")
        output_lines.append(f"**重要性**：{importance}/10")
        output_lines.append(f"**数据来源**：{data_source}")
        output_lines.append("")
    
    if len(results) > 10:
        output_lines.append(f"... 还有 {len(results) - 10} 个事件未显示")
    
    return "\n".join(output_lines)

