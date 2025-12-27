"""
KuzuDB 图查询工具

为 Agent 提供查询实体、关系、事件等结构化数据的能力
"""

from typing import Optional, List, Dict, Any
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.novel_tools.tools_center import get_tool_metadata

logger = get_logger(__name__)


# ✅ 从 registry 获取元数据
_metadata_entities = get_tool_metadata("query_entities")

@tool(
    name=_metadata_entities.name,
    description=_metadata_entities.description
)
async def query_entities(
    work_id: str,
    entity_type: Optional[str] = None,
    entity_name: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10
) -> str:
    """
    查询实体（人物、地点、物品等）
    
    Args:
        work_id: 作品ID
        entity_type: 实体类型，如 "Person"、"Location"、"Item"
        entity_name: 实体名称（模糊匹配）
        chapter_id: 章节ID（查询该章节中的实体）
        limit: 返回数量限制
    
    Returns:
        格式化的实体信息
    
    Example:
        >>> result = await query_entities("work123", entity_type="Person", entity_name="罗峰")
        >>> print(result)
        找到 1 个人物实体：
        
        1. 罗峰
           - 性别：男
           - 描述：主角，武者
           - 首次出现：第1章
           - 参与事件：3个
           - 关系：2个
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        # 构建查询
        if entity_type == "Person":
            # 查询人物
            if entity_name:
                query = f"""
                MATCH (p:Person)
                WHERE p.name CONTAINS '{entity_name}'
                RETURN p.name AS name, p.gender AS gender, p.description AS description, 
                       p.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (p:Person)
                RETURN p.name AS name, p.gender AS gender, p.description AS description,
                       p.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            
            results = await kuzu_client.execute_query(query)
            return _format_person_results(results)
        
        elif entity_type == "Location":
            # 查询地点
            if entity_name:
                query = f"""
                MATCH (l:Location)
                WHERE l.name CONTAINS '{entity_name}'
                RETURN l.name AS name, l.description AS description,
                       l.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (l:Location)
                RETURN l.name AS name, l.description AS description,
                       l.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            
            results = await kuzu_client.execute_query(query)
            return _format_location_results(results)
        
        elif entity_type == "Item":
            # 查询物品
            if entity_name:
                query = f"""
                MATCH (i:Item)
                WHERE i.name CONTAINS '{entity_name}'
                RETURN i.name AS name, i.description AS description,
                       i.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (i:Item)
                RETURN i.name AS name, i.description AS description,
                       i.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            
            results = await kuzu_client.execute_query(query)
            return _format_item_results(results)
        
        else:
            # 查询所有类型
            query = f"""
            MATCH (n)
            WHERE n.name CONTAINS '{entity_name or ""}'
            RETURN labels(n)[0] AS type, n.name AS name, n.description AS description
            LIMIT {limit}
            """
            results = await kuzu_client.execute_query(query)
            return _format_generic_results(results)
        
    except Exception as e:
        logger.error(f"查询实体失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


# ✅ 从 registry 获取元数据
_metadata_relationships = get_tool_metadata("query_relationships")

@tool(
    name=_metadata_relationships.name,
    description=_metadata_relationships.description
)
async def query_relationships(
    work_id: str,
    person_name: Optional[str] = None,
    relationship_type: Optional[str] = None,
    limit: int = 10
) -> str:
    """
    查询人物关系
    
    Args:
        work_id: 作品ID
        person_name: 人物名称（查询该人物的所有关系）
        relationship_type: 关系类型，如 "Interact"、"LocatedAt"
        limit: 返回数量限制
    
    Returns:
        格式化的关系信息
    
    Example:
        >>> result = await query_relationships("work123", person_name="罗峰")
        >>> print(result)
        罗峰的关系：
        
        1. 罗峰 → 教练 (Interact)
           - 描述：师徒关系
           - 章节：第1章
        
        2. 罗峰 → 武馆 (LocatedAt)
           - 描述：在武馆训练
           - 章节：第1章
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        if person_name:
            # 查询特定人物的关系
            query = f"""
            MATCH (p1:Person {{name: '{person_name}'}})-[r]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif relationship_type:
            # 查询特定类型的关系
            query = f"""
            MATCH (p1)-[r:{relationship_type}]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        else:
            # 查询所有关系
            query = f"""
            MATCH (p1)-[r]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        
        results = await kuzu_client.execute_query(query)
        return _format_relationship_results(results, person_name)
        
    except Exception as e:
        logger.error(f"查询关系失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


# ✅ 从 registry 获取元数据
_metadata_events = get_tool_metadata("query_events")

@tool(
    name=_metadata_events.name,
    description=_metadata_events.description
)
async def query_events(
    work_id: str,
    event_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    chapter_range: Optional[int] = None,
    limit: int = 10
) -> str:
    """
    查询事件
    
    Args:
        work_id: 作品ID
        event_type: 事件类型
        participant: 参与者名称
        chapter_id: 章节ID
        chapter_range: 查询前N章的事件(如10表示前10章),会忽略limit限制
        limit: 返回数量限制
    
    Returns:
        格式化的事件信息
    
    Example:
        >>> result = await query_events("work123", participant="罗峰")
        >>> print(result)
        罗峰参与的事件:
        
        1. 进入武馆
           - 类型:重要事件
           - 描述:罗峰第一次进入武馆
           - 参与者:罗峰、教练
           - 章节:第1章
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        # ✅ 如果指定了chapter_range,先获取前N章的chapter_id列表
        if chapter_range:
            from app.db.session import SessionLocal
            from app.models import Chapter
            
            db = SessionLocal()
            try:
                chapters = db.query(Chapter).filter(
                    Chapter.work_id == work_id
                ).order_by(Chapter.order).limit(chapter_range).all()
                
                chapter_ids = [ch.id for ch in chapters]
                logger.info(f"📋 查询前{chapter_range}章的事件: {chapter_ids}")
            finally:
                db.close()
            
            if not chapter_ids:
                return f"未找到前{chapter_range}章的数据"
            
            # 查询这些章节的所有事件(不限制数量)
            query = """
            MATCH (e:Event)
            WHERE e.chapter_id IN $chapter_ids
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            ORDER BY e.chapter_id
            """
            results = await kuzu_client.execute_query(query, {'chapter_ids': chapter_ids})
            return _format_event_results(results, None, chapter_range)
        
        elif participant:
            # 查询特定人物参与的事件
            query = f"""
            MATCH (p:Person {{name: '{participant}'}})-[:PARTICIPATED]->(e:Event)
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif event_type:
            # 查询特定类型的事件
            query = f"""
            MATCH (e:Event)
            WHERE e.time_indicator = '{event_type}'
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif chapter_id:
            # 查询特定章节的事件
            query = f"""
            MATCH (e:Event {{chapter_id: '{chapter_id}'}})
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        else:
            # 查询所有事件
            query = f"""
            MATCH (e:Event)
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        
        results = await kuzu_client.execute_query(query)
        return _format_event_results(results, participant)
        
    except Exception as e:
        logger.error(f"查询事件失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


# ✅ 从 registry 获取元数据
_metadata_conflicts = get_tool_metadata("query_graph_conflicts")

@tool(
    name=_metadata_conflicts.name,
    description=_metadata_conflicts.description
)
async def query_conflicts(
    work_id: str,
    conflict_type: Optional[str] = None,
    participant: Optional[str] = None,
    chapter_id: Optional[str] = None,
    limit: int = 10
) -> str:
    """
    查询矛盾/冲突
    
    Args:
        work_id: 作品ID
        conflict_type: 矛盾类型
        participant: 参与者名称
        chapter_id: 章节ID（可选，用于过滤特定章节的矛盾）
        limit: 返回数量限制
    
    Returns:
        格式化的矛盾信息
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        # 构建查询条件
        conditions = []
        if chapter_id:
            conditions.append(f"c.start_chapter = '{chapter_id}'")
        if conflict_type:
            conditions.append(f"c.type = '{conflict_type}'")
        
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        
        if participant:
            # 查询特定人物相关的矛盾
            query = f"""
            MATCH (p:Person {{name: '{participant}'}})-[:InvolvedIn]->(c:Conflict)
            {where_clause}
            RETURN c.name AS conflict_name, c.type AS conflict_type, c.description AS description,
                   c.current_status AS status, c.start_chapter AS chapter_id
            LIMIT {limit}
            """
        else:
            # 查询所有矛盾
            query = f"""
            MATCH (c:Conflict)
            {where_clause}
            RETURN c.name AS conflict_name, c.type AS conflict_type, c.description AS description,
                   c.current_status AS status, c.start_chapter AS chapter_id
            LIMIT {limit}
            """
        
        results = await kuzu_client.execute_query(query)
        return _format_conflict_results(results, participant)
        
    except Exception as e:
        logger.error(f"查询矛盾失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


# ==================== 格式化函数 ====================

def _format_person_results(results: List[Dict]) -> str:
    """格式化人物查询结果"""
    if not results:
        return "未找到匹配的人物"
    
    lines = [f"找到 {len(results)} 个人物：\\n"]
    
    for i, person in enumerate(results, 1):
        lines.append(f"{i}. {person.get('name', '未知')}")
        if person.get('gender'):
            lines.append(f"   - 性别：{person['gender']}")
        if person.get('description'):
            lines.append(f"   - 描述：{person['description'][:100]}")
        if person.get('first_chapter'):
            lines.append(f"   - 首次出现：{person['first_chapter']}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_location_results(results: List[Dict]) -> str:
    """格式化地点查询结果"""
    if not results:
        return "未找到匹配的地点"
    
    lines = [f"找到 {len(results)} 个地点：\\n"]
    
    for i, location in enumerate(results, 1):
        lines.append(f"{i}. {location.get('name', '未知')}")
        if location.get('description'):
            lines.append(f"   - 描述：{location['description'][:100]}")
        if location.get('first_chapter'):
            lines.append(f"   - 首次出现：{location['first_chapter']}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_item_results(results: List[Dict]) -> str:
    """格式化物品查询结果"""
    if not results:
        return "未找到匹配的物品"
    
    lines = [f"找到 {len(results)} 个物品：\\n"]
    
    for i, item in enumerate(results, 1):
        lines.append(f"{i}. {item.get('name', '未知')}")
        if item.get('description'):
            lines.append(f"   - 描述：{item['description'][:100]}")
        if item.get('first_chapter'):
            lines.append(f"   - 首次出现：{item['first_chapter']}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_generic_results(results: List[Dict]) -> str:
    """格式化通用查询结果"""
    if not results:
        return "未找到匹配的实体"
    
    lines = [f"找到 {len(results)} 个实体：\\n"]
    
    for i, entity in enumerate(results, 1):
        entity_type = entity.get('type', '未知类型')
        lines.append(f"{i}. {entity.get('name', '未知')} ({entity_type})")
        if entity.get('description'):
            lines.append(f"   - 描述：{entity['description'][:100]}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_relationship_results(results: List[Dict], person_name: Optional[str] = None) -> str:
    """格式化关系查询结果"""
    if not results:
        return f"{person_name}没有关系记录" if person_name else "未找到关系记录"
    
    title = f"{person_name}的关系：\\n" if person_name else f"找到 {len(results)} 个关系：\\n"
    lines = [title]
    
    for i, rel in enumerate(results, 1):
        from_person = rel.get('from_person', '?')
        to_entity = rel.get('to_entity', '?')
        rel_type = rel.get('rel_type', '未知')
        
        lines.append(f"{i}. {from_person} → {to_entity} ({rel_type})")
        if rel.get('description'):
            lines.append(f"   - 描述：{rel['description']}")
        if rel.get('chapter_id'):
            lines.append(f"   - 章节：{rel['chapter_id']}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_event_results(results: List[Dict], participant: Optional[str] = None, chapter_range: Optional[int] = None) -> str:
    """格式化事件查询结果"""
    if not results:
        if chapter_range:
            return f"前{chapter_range}章没有事件记录"
        return f"{participant}没有参与事件" if participant else "未找到事件记录"
    
    if chapter_range:
        title = f"前{chapter_range}章的事件(共{len(results)}个):\\n"
    elif participant:
        title = f"{participant}参与的事件:\\n"
    else:
        title = f"找到 {len(results)} 个事件:\\n"
    
    lines = [title]
    
    for i, event in enumerate(results, 1):
        lines.append(f"{i}. {event.get('event_name', '未知事件')}")
        if event.get('event_type'):
            lines.append(f"   - 类型:{event['event_type']}")
        if event.get('description'):
            lines.append(f"   - 描述:{event['description'][:100]}")
        if event.get('chapter_id'):
            lines.append(f"   - 章节:{event['chapter_id']}")
        lines.append("")
    
    return "\\n".join(lines)


def _format_conflict_results(results: List[Dict], participant: Optional[str] = None) -> str:
    """格式化矛盾查询结果"""
    if not results:
        return f"{participant}没有相关矛盾" if participant else "未找到矛盾记录"
    
    title = f"{participant}相关的矛盾：\\n" if participant else f"找到 {len(results)} 个矛盾：\\n"
    lines = [title]
    
    for i, conflict in enumerate(results, 1):
        lines.append(f"{i}. {conflict.get('conflict_name', '未知矛盾')}")
        if conflict.get('conflict_type'):
            lines.append(f"   - 类型：{conflict['conflict_type']}")
        if conflict.get('description'):
            lines.append(f"   - 描述：{conflict['description'][:100]}")
        if conflict.get('status'):
            lines.append(f"   - 状态：{conflict['status']}")
        if conflict.get('chapter_id'):
            lines.append(f"   - 章节：{conflict['chapter_id']}")
        lines.append("")
    
    return "\\n".join(lines)


# ==================== 工具定义 ====================

ENTITY_QUERY_TOOL = {
    "name": "query_entities",
    "description": "查询实体（人物、地点、物品等）。从知识图谱中查询结构化的实体信息。",
    "parameters": {
        "type": "object",
        "properties": {
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "entity_type": {
                "type": "string",
                "description": "实体类型：Person（人物）、Location（地点）、Item（物品）",
                "enum": ["Person", "Location", "Item"]
            },
            "entity_name": {
                "type": "string",
                "description": "实体名称（模糊匹配）"
            },
            "limit": {
                "type": "integer",
                "description": "返回数量限制，默认10",
                "default": 10
            }
        },
        "required": ["work_id"]
    }
}

RELATIONSHIP_QUERY_TOOL = {
    "name": "query_relationships",
    "description": "查询人物关系。从知识图谱中查询人物之间的关系。",
    "parameters": {
        "type": "object",
        "properties": {
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "person_name": {
                "type": "string",
                "description": "人物名称（查询该人物的所有关系）"
            },
            "relationship_type": {
                "type": "string",
                "description": "关系类型"
            },
            "limit": {
                "type": "integer",
                "description": "返回数量限制，默认10",
                "default": 10
            }
        },
        "required": ["work_id"]
    }
}

EVENT_QUERY_TOOL = {
    "name": "query_events",
    "description": "查询事件。从知识图谱中查询事件信息。支持按章节范围查询(如前10章)。",
    "parameters": {
        "type": "object",
        "properties": {
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "event_type": {
                "type": "string",
                "description": "事件类型"
            },
            "participant": {
                "type": "string",
                "description": "参与者名称"
            },
            "chapter_id": {
                "type": "string",
                "description": "章节ID"
            },
            "chapter_range": {
                "type": "integer",
                "description": "查询前N章的事件(如10表示前10章),会返回这些章节的所有事件,忽略limit限制"
            },
            "limit": {
                "type": "integer",
                "description": "返回数量限制,默认10。注意:使用chapter_range时此参数无效",
                "default": 10
            }
        },
        "required": ["work_id"]
    }
}

CONFLICT_QUERY_TOOL = {
    "name": "query_graph_conflicts",
    "description": "查询矛盾/冲突。从知识图谱中查询矛盾信息。",
    "parameters": {
        "type": "object",
        "properties": {
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "conflict_type": {
                "type": "string",
                "description": "矛盾类型"
            },
            "participant": {
                "type": "string",
                "description": "参与者名称"
            },
            "limit": {
                "type": "integer",
                "description": "返回数量限制，默认10",
                "default": 10
            }
        },
        "required": ["work_id"]
    }
}
