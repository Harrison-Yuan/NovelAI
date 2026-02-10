"""图查询工具"""

from typing import Optional, List
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger
from app.novel_tools.query.graph_query import GraphQueryService
from app.services.knowledge_graph.kuzu_utils import kuzu_db_exists
from app.services.project.project_context import project_context
from app.novel_tools.data.l1_reader import L1IndexReader
from app.novel_tools.agent.response_filer import should_file_response, file_large_response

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
                message=f"未找到名为 '{entity_name}' 的实体。请检查名称是否正确或先提取 L1 数据。"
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
        
        # 🔥 Dynamic Context Discovery: 大响应自动文件化
        result_data = {
            "entities": combined[:limit],
            "graph_data": graph_data,
            "source": "L1+Graph"
        }
        
        if should_file_response(result_data):
            filed_info = file_large_response(result_data, "query_entities", preview_items=3)
            if filed_info.get("filed"):
                message = f"### 查询实体结果\n\n"
                message += f"📄 **完整结果已保存**: `{filed_info.get('file_name')}`\n"
                message += f"📊 **总计**: {len(combined)} 个实体\n\n"
                message += f"**预览**:\n"
                message += _format_l1_entity_results(combined[:3], entity_name, {}, work_name)
                message += f"\n\n> 💡 使用 `read_tool_output` 读取完整结果"
                
                return ToolResult(
                    success=True,
                    data={
                        "filed": True,
                        "file_name": filed_info.get("file_name"),
                        "preview": combined[:3],
                        "total": len(combined)
                    },
                    message=message,
                    extractable_values=extractable_values
                )
        
        return ToolResult(
            success=True,
            data=result_data,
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
                message=f"未找到与 '{person_name}' 相关的关系记录。请检查名称是否正确。"
            )
        
        # 格式化输出
        message = _format_relationship_results(combined, person_name)
        
        # 🔥 构建 extractable_values
        extractable_values = {
            "ENTITY_NAMES": list(set(
                [r.get("source") for r in combined if r.get("source")] +
                [r.get("target") for r in combined if r.get("target")]
            )),
            "RELATIONSHIP_TYPES": list(set([r.get("type") for r in combined if r.get("type")])),
        }
        
        return ToolResult(
            success=True,
            data={"relationships": combined[:limit], "source": "L1+Graph"},
            message=message,
            extractable_values=extractable_values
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
                message=f"未找到与 '{participant}' 相关的事件记录。请检查名称是否正确。"
            )
        
        # 格式化输出
        message = _format_event_results(combined, participant)
        
        # 🔥 构建 extractable_values
        extractable_values = {
            "EVENT_IDS": [e.get("id") for e in combined if e.get("id")][:limit],
            "CHAPTER_IDS": list(set([e.get("chapter_id") for e in combined if e.get("chapter_id")])),
            "PARTICIPANT_NAMES": list(set(
                p for e in combined 
                for p in (e.get("participants") or [])
            ))[:20],
        }
        
        return ToolResult(
            success=True,
            data={"events": combined[:limit], "source": "L1+Graph"},
            message=message,
            extractable_values=extractable_values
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
        
        # 🔥 构建 extractable_values
        conflicts = result.get("conflicts", [])
        extractable_values = {
            "CONFLICT_IDS": [c.get("id") for c in conflicts if c.get("id")][:limit],
            "CHAPTER_IDS": list(set([c.get("chapter_id") for c in conflicts if c.get("chapter_id")])),
            "PARTICIPANT_NAMES": list(set(
                p for c in conflicts 
                for p in (c.get("participants") or [])
            ))[:20],
        }
        
        return ToolResult(
            success=True,
            data=result,
            message=message,
            extractable_values=extractable_values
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
    
    # 显示图数据（关系和事件）- 使用排序和去重
    if graph_data:
        relations = graph_data.get("relations", [])
        events = graph_data.get("events", [])
        
        # 🔥 显示关系（排序 + 去重）
        if relations:
            sorted_rels = _sort_relations_by_importance(relations)
            deduped_rels = _dedupe_relations(sorted_rels)
            
            output_lines.append(f"## 关联关系（原 {len(relations)} 个，去重后 {len(deduped_rels)} 个）")
            
            for i, rel in enumerate(deduped_rels[:5], 1):
                rel_type = rel.get("type", "未知")
                target = rel.get("target", "未知")
                description = rel.get("description", "")
                chapters = rel.get("merged_chapters", [])
                merge_count = rel.get("merge_count", 1)
                
                title = f"### {i}. {rel_type} → {target}"
                if merge_count > 1:
                    title += f" （{merge_count}处）"
                output_lines.append(title)
                
                if chapters and len(chapters) > 1:
                    output_lines.append(f"**章节**：{', '.join(chapters[:3])}")
                if description:
                    output_lines.append(f"**说明**：{description[:80]}...")
                output_lines.append("")
            
            if len(deduped_rels) > 5:
                output_lines.append(f"... 还有 {len(deduped_rels) - 5} 个关系未显示")
                output_lines.append("")
        
        # 🔥 显示事件（排序 + 去重）
        if events:
            sorted_events = _sort_events_by_importance(events)
            deduped_events = _dedupe_events(sorted_events)
            
            output_lines.append(f"## 相关事件（原 {len(events)} 个，去重后 {len(deduped_events)} 个）")
            
            for i, event in enumerate(deduped_events[:5], 1):
                summary = event.get("summary", event.get("description", ""))
                chapters = event.get("merged_chapters", [])
                merge_count = event.get("merge_count", 1)
                
                # 获取参与者
                entities = event.get("entities", {})
                persons = entities.get("persons", event.get("participants", []))
                
                title = f"### {i}. {summary[:50]}"
                if merge_count > 1:
                    title += f" （{merge_count}处）"
                output_lines.append(title)
                
                if chapters and len(chapters) > 1:
                    output_lines.append(f"**章节**：{', '.join(chapters[:3])}")
                if persons:
                    output_lines.append(f"**参与者**：{', '.join(persons[:5])}")
                output_lines.append("")
            
            if len(deduped_events) > 5:
                output_lines.append(f"... 还有 {len(deduped_events) - 5} 个事件未显示")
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
    """格式化关系查询结果（带智能排序和去重）
    
    Args:
        results: 关系列表
        person_name: 查询的人物名称
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    output_lines.append(f"# 关系查询结果：{person_name or '全部'}")
    output_lines.append(f"**原始数据 {len(results)} 个关系**")
    
    # 🔥 步骤1：智能排序（按类型重要性）
    sorted_results = _sort_relations_by_importance(results)
    
    # 🔥 步骤2：去重合并（相同类型+目标合并）
    deduped_results = _dedupe_relations(sorted_results)
    
    output_lines.append(f"**去重后 {len(deduped_results)} 个关系**")
    output_lines.append("")
    
    # 限制显示数量
    display_results = deduped_results[:8]
    
    for i, rel in enumerate(display_results, 1):
        source = rel.get("source", "未知")
        target = rel.get("target", "未知")
        rel_type = rel.get("type", "未知关系")
        description = rel.get("description", "")
        chapter_id = rel.get("chapter_id", "")
        chapters = rel.get("merged_chapters", [])
        merge_count = rel.get("merge_count", 1)
        
        # 显示合并信息
        title = f"### {i}. {source} —[{rel_type}]→ {target}"
        if merge_count > 1:
            title += f" （{merge_count}处）"
        output_lines.append(title)
        
        # 显示章节（合并后可能有多个）
        if chapters and len(chapters) > 1:
            output_lines.append(f"**章节**：{', '.join(chapters[:5])}")
        elif chapter_id:
            output_lines.append(f"**章节**：{chapter_id}")
        
        if description:
            output_lines.append(f"**描述**：{description[:100]}...")
        output_lines.append("")
    
    if len(deduped_results) > 8:
        output_lines.append(f"... 还有 {len(deduped_results) - 8} 个关系未显示")
    
    return "\n".join(output_lines)


def _format_event_results(results: List[dict], participant: str) -> str:
    """格式化事件查询结果（带智能排序和去重）
    
    Args:
        results: 事件列表
        participant: 查询的参与者
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    output_lines.append(f"# 事件查询结果：{participant or '全部'}")
    output_lines.append(f"**原始数据 {len(results)} 个事件**")
    
    # 🔥 步骤1：智能排序（按重要性和章节）
    sorted_results = _sort_events_by_importance(results)
    
    # 🔥 步骤2：去重合并（相似事件合并）
    deduped_results = _dedupe_events(sorted_results)
    
    output_lines.append(f"**去重后 {len(deduped_results)} 个事件**")
    output_lines.append("")
    
    # 限制显示数量
    display_results = deduped_results[:8]
    
    for i, event in enumerate(display_results, 1):
        summary = event.get("summary", "未知事件")
        event_type = event.get("type", "")
        chapter_id = event.get("chapter_id", "")
        chapters = event.get("merged_chapters", [])  # 合并的章节列表
        participants = event.get("participants", [])
        importance = event.get("importance", 5)
        merge_count = event.get("merge_count", 1)
        
        # 显示合并信息
        title = f"### {i}. {summary}"
        if merge_count > 1:
            title += f" （{merge_count}处）"
        output_lines.append(title)
        
        if event_type:
            output_lines.append(f"**类型**：{event_type}")
        
        # 显示章节（合并后可能有多个）
        if chapters and len(chapters) > 1:
            output_lines.append(f"**章节**：{', '.join(chapters[:5])}")
        elif chapter_id:
            output_lines.append(f"**章节**：{chapter_id}")
        
        if participants:
            output_lines.append(f"**参与者**：{', '.join(participants[:5])}")
        
        output_lines.append(f"**重要性**：{importance}/10")
        output_lines.append("")
    
    if len(deduped_results) > 8:
        output_lines.append(f"... 还有 {len(deduped_results) - 8} 个事件未显示")
    
    return "\n".join(output_lines)


# ==================== 排序和去重辅助函数 ====================

def _sort_events_by_importance(events: List[dict]) -> List[dict]:
    """按重要性排序事件
    
    排序优先级：
    1. 重要性分数（高优先）
    2. 章节顺序（早优先）
    3. 参与者数量（多优先）
    """
    import re
    
    def score(event):
        importance = event.get("importance", 5)
        participants_count = len(event.get("participants", []))
        
        # 🔥 安全提取章节数字（支持 "chapter_0001_罗峰"、"chapter_1" 等格式）
        chapter_id = event.get("chapter_id", "999")
        if chapter_id:
            match = re.search(r'(\d+)', str(chapter_id))
            chapter = int(match.group(1)) if match else 999
        else:
            chapter = 999
        
        # 综合评分：重要性 * 10 - 章节 + 参与者
        return importance * 10 - chapter * 0.1 + participants_count
    
    return sorted(events, key=score, reverse=True)


def _dedupe_events(events: List[dict]) -> List[dict]:
    """去重合并相似事件
    
    合并策略：相同 summary 或 相同 type+participants 组合
    """
    merged = {}
    
    for event in events:
        # 生成去重键：summary 或 type+参与者
        summary = event.get("summary", "")
        event_type = event.get("type", "")
        participants = tuple(sorted(event.get("participants", [])))
        
        # 优先按 summary 去重
        key = summary[:30] if summary else f"{event_type}_{participants}"
        
        if key in merged:
            # 合并：增加计数，添加章节
            merged[key]["merge_count"] = merged[key].get("merge_count", 1) + 1
            chapter_id = event.get("chapter_id", "")
            if chapter_id and chapter_id not in merged[key].get("merged_chapters", []):
                merged[key].setdefault("merged_chapters", []).append(chapter_id)
            # 保留更高的重要性
            if event.get("importance", 0) > merged[key].get("importance", 0):
                merged[key]["importance"] = event["importance"]
        else:
            merged[key] = {
                **event,
                "merge_count": 1,
                "merged_chapters": [event.get("chapter_id", "")] if event.get("chapter_id") else []
            }
    
    return list(merged.values())


def _sort_relations_by_importance(relations: List[dict]) -> List[dict]:
    """按重要性排序关系"""
    import re
    
    type_priority = {
        "核心关系": 10,
        "主要关系": 8,
        "互动": 5,
        "冲突": 7,
        "合作": 6,
    }
    
    def score(rel):
        rel_type = rel.get("type", "")
        priority = type_priority.get(rel_type, 3)
        
        # 🔥 安全提取章节数字（支持 "chapter_1"、"0001_罗峰" 等格式）
        chapter_id = rel.get("chapter_id", "999")
        if chapter_id:
            match = re.search(r'(\d+)', str(chapter_id))
            chapter = int(match.group(1)) if match else 999
        else:
            chapter = 999
        
        return priority * 10 - chapter * 0.1
    
    return sorted(relations, key=score, reverse=True)


def _dedupe_relations(relations: List[dict]) -> List[dict]:
    """去重合并相似关系
    
    合并策略：相同 type + target 的关系合并
    """
    merged = {}
    
    for rel in relations:
        rel_type = rel.get("type", "")
        target = rel.get("target", "")
        key = f"{rel_type}_{target}"
        
        if key in merged:
            merged[key]["merge_count"] = merged[key].get("merge_count", 1) + 1
            chapter_id = rel.get("chapter_id", "")
            if chapter_id and chapter_id not in merged[key].get("merged_chapters", []):
                merged[key].setdefault("merged_chapters", []).append(chapter_id)
        else:
            merged[key] = {
                **rel,
                "merge_count": 1,
                "merged_chapters": [rel.get("chapter_id", "")] if rel.get("chapter_id") else []
            }
    
    return list(merged.values())


# ==================== 统一图查询入口 ====================

@tool(
    name="query_graph",
    description="统一图查询入口：查询实体、事件、关系、冲突。通过 query_type 参数选择查询类型"
)
async def query_graph(
    query_type: str,
    name: Optional[str] = None,
    entity_type: Optional[str] = None,
    relationship_type: Optional[str] = None,
    chapter_id: Optional[str] = None,
    chapter_range: Optional[int] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """统一图查询工具
    
    通过 query_type 参数选择查询类型，委托给对应的专用工具。
    
    Args:
        query_type: 查询类型，可选值：
            - "entities" - 查询实体（人物、地点、物品）
            - "events" - 查询事件
            - "relationships" - 查询人物关系
            - "conflicts" - 查询矛盾冲突
        name: 查询名称（实体名/参与者名）
        entity_type: 实体类型（仅 entities 查询）
        relationship_type: 关系类型（仅 relationships 查询）
        chapter_id: 章节ID
        chapter_range: 查询前N章（仅 events 查询）
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    query_type = query_type.lower().strip()
    
    # 🔥 修复：处理参数别名，LLM 可能传 entity_name/participant_name 而非 name
    if name is None:
        name = kwargs.pop("entity_name", None) or kwargs.pop("participant_name", None) or kwargs.pop("query", None)
    
    # 🔥 清理 kwargs 中可能与下游工具冲突的参数
    kwargs.pop("entity_name", None)
    kwargs.pop("participant_name", None)
    kwargs.pop("filters", None)  # 移除空 filters
    
    if query_type == "entities":
        return await query_entities(
            entity_name=name,
            entity_type=entity_type,
            chapter_id=chapter_id,
            limit=limit,
            **kwargs
        )
    
    elif query_type == "events":
        return await query_events(
            participant=name,
            event_type=entity_type,  # 复用 entity_type 作为 event_type
            chapter_id=chapter_id,
            chapter_range=chapter_range,
            limit=limit,
            **kwargs
        )
    
    elif query_type == "relationships":
        return await query_relationships(
            person_name=name,
            relationship_type=relationship_type,
            limit=limit,
            **kwargs
        )
    
    elif query_type == "conflicts":
        return await query_conflicts(
            participant=name,
            conflict_type=entity_type,  # 复用 entity_type 作为 conflict_type
            chapter_id=chapter_id,
            limit=limit,
            **kwargs
        )
    
    # 🔥 扩展：L1 数据查询
    elif query_type == "l1":
        from app.novel_tools.agent.l1_tools import query_chapter_l1_data
        # 🔥 修复：避免重复传递 chapter_order 参数
        chapter_order_value = kwargs.pop("chapter_order", None)
        return await query_chapter_l1_data(
            chapter_order=chapter_order_value,
            chapter_id=chapter_id,
            data_type=entity_type,  # 复用 entity_type 作为 data_type
            filter_name=name,  # 使用 filter_name 而不是 entity_name
            limit=limit,
            **kwargs
        )
    
    # 🔥 扩展：语义搜索
    elif query_type == "semantic":
        from app.novel_tools.agent.search_tools import search_chapters_semantic
        if not name:
            return ToolResult(success=False, error="语义搜索需要 name 参数作为查询内容")
        return await search_chapters_semantic(
            query=name,
            limit=limit,
            **kwargs
        )
    
    # 🔥 Phase 3: 智能自动搜索（替代 smart_search）
    elif query_type == "auto":
        if not name:
            return ToolResult(success=False, error="自动搜索需要 name 参数")
        
        # 同时查询多个源，合并结果
        results = {"query": name, "entities": [], "chapters": [], "events": []}
        message_parts = [f"## 搜索结果：{name}\n"]
        
        # 1. 实体搜索
        try:
            entity_result = await query_entities(entity_name=name, limit=limit//2, **kwargs)
            if entity_result.success and entity_result.data:
                entities = entity_result.data.get("entities", [])
                if entities:
                    results["entities"] = entities
                    message_parts.append(f"### 🎭 找到 {len(entities)} 个相关实体")
                    for e in entities[:3]:
                        message_parts.append(f"- **{e.get('name', '')}**: {e.get('description', '')[:50]}...")
                    message_parts.append("")
        except Exception as e:
            logger.warning(f"auto模式实体搜索失败: {e}")
        
        # 2. 语义章节搜索
        try:
            from app.novel_tools.agent.search_tools import search_chapters_semantic
            chapter_result = await search_chapters_semantic(query=name, limit=limit//2, **kwargs)
            if chapter_result.success and chapter_result.data:
                chapters = chapter_result.data.get("results", [])
                if chapters:
                    results["chapters"] = chapters
                    message_parts.append(f"### 📚 找到 {len(chapters)} 个相关章节")
                    for ch in chapters[:3]:
                        message_parts.append(f"- 第{ch.get('chapter_order', '?')}章《{ch.get('title', '')}》")
                    message_parts.append("")
        except Exception as e:
            logger.warning(f"auto模式章节搜索失败: {e}")
        
        # 构建 extractable_values
        extractable = {}
        if results["entities"]:
            extractable["ENTITY_NAMES"] = [e.get("name") for e in results["entities"] if e.get("name")]
        if results["chapters"]:
            extractable["CHAPTER_IDS"] = [c.get("chapter_id") for c in results["chapters"] if c.get("chapter_id")]
            extractable["CHAPTER_ORDERS"] = [c.get("chapter_order") for c in results["chapters"] if c.get("chapter_order")]
        
        total = len(results["entities"]) + len(results["chapters"])
        if total == 0:
            message_parts.append("未找到相关结果。")
        
        return ToolResult(
            success=True,
            data=results,
            message="\n".join(message_parts),
            extractable_values=extractable
        )
    
    else:
        return ToolResult(
            success=False,
            error=f"未知的查询类型: {query_type}。支持的类型: entities, events, relationships, conflicts, l1, semantic, auto"
        )
