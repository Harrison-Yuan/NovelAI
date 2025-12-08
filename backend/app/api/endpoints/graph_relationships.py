"""
KùzuDB 关系图谱 API 端点
从图数据库查询关系数据并返回给前端
"""

from fastapi import APIRouter, Depends, HTTPException
from typing import List, Dict, Any, Set
from app.api.deps import get_current_user, TokenUser
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.schemas.base import ApiResponse
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()

@router.get("/works/{work_id}/graph-relationships", response_model=ApiResponse)
async def get_graph_relationships(
    work_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从 KùzuDB 获取作品的关系图谱数据
    
    返回格式兼容前端 G6 图谱组件
    包含：Person（人物）、Location（地点）、Event（事件）节点
    以及它们之间的各种关系
    """
    try:
        # 获取 KùzuDB 客户端
        kuzu_client = await get_kuzu_client()
        
        nodes = []
        edges = []
        node_ids: Set[str] = set()  # 用于去重
        
        # ==================== 1. 查询人物节点 ====================
        try:
            persons_query = """
            MATCH (p:Person)
            RETURN DISTINCT p.name, p.gender, p.description
            """
            
            persons_result = kuzu_client.conn.execute(persons_query)
            
            while persons_result.has_next():
                row = persons_result.get_next()
                node_id = f"person_{row[0]}"
                
                if node_id not in node_ids:
                    nodes.append({
                        'id': node_id,
                        'name': row[0],
                        'type': 'person',
                        'gender': row[1] or '未知',
                        'description': row[2] or ''
                    })
                    node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询人物节点失败: {e}")
        
        # ==================== 2. 查询地点节点 ====================
        try:
            locations_query = """
            MATCH (l:Location)
            RETURN DISTINCT l.name, l.type, l.description
            """
            
            locations_result = kuzu_client.conn.execute(locations_query)
            
            while locations_result.has_next():
                row = locations_result.get_next()
                node_id = f"location_{row[0]}"
                
                if node_id not in node_ids:
                    nodes.append({
                        'id': node_id,
                        'name': row[0],
                        'type': 'location',
                        'location_type': row[1] or '未知',
                        'description': row[2] or ''
                    })
                    node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询地点节点失败: {e}")
        
        # ==================== 3. 查询事件节点 ====================
        try:
            events_query = """
            MATCH (e:Event)
            RETURN DISTINCT e.id, e.summary, e.chapter_id, e.importance, e.location_text
            LIMIT 50
            """
            
            events_result = kuzu_client.conn.execute(events_query)
            
            while events_result.has_next():
                row = events_result.get_next()
                node_id = f"event_{row[0]}"
                
                if node_id not in node_ids:
                    nodes.append({
                        'id': node_id,
                        'name': row[1][:30] + '...' if len(row[1]) > 30 else row[1],
                        'type': 'event',
                        'summary': row[1] or '',
                        'chapter_id': row[2] or '',
                        'importance': row[3] or 5,
                        'location_text': row[4] or ''  # 新增：普通地点文本
                    })
                    node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询事件节点失败: {e}")
        
        # ==================== 4. 查询人物关系 ====================
        try:
            interact_query = """
            MATCH (a:Person)-[r:Interact]->(b:Person)
            WHERE r.end_chapter IS NULL OR r.end_chapter = ''
            RETURN DISTINCT a.name, b.name, r.type, r.summary, r.intensity
            """
            
            interact_result = kuzu_client.conn.execute(interact_query)
            
            edge_index = 0  # 添加边索引
            while interact_result.has_next():
                row = interact_result.get_next()
                source_id = f"person_{row[0]}"
                target_id = f"person_{row[1]}"
                
                if source_id in node_ids and target_id in node_ids:
                    edge_index += 1
                    edges.append({
                        "id": f"{source_id}-{target_id}-{row[2]}-{edge_index}",  # 添加索引确保唯一性
                        "source": source_id,
                        "target": target_id,
                        "type": "interact",
                        "relationship_type": row[2] or "Unknown",
                        "relationship_label": row[2] or "关系",
                        "summary": row[3] or "",
                        "strength": row[4] or 5
                    })
        except Exception as e:
            logger.warning(f"查询人物关系失败: {e}")
        
        # ==================== 5. 查询人物-地点关系 ====================
        try:
            located_query = """
            MATCH (p:Person)-[r:LocatedAt]->(l:Location)
            WHERE r.end_chapter IS NULL OR r.end_chapter = ''
            RETURN DISTINCT p.name, l.name
            """
            
            located_result = kuzu_client.conn.execute(located_query)
            
            edge_index = 0
            while located_result.has_next():
                row = located_result.get_next()
                source_id = f"person_{row[0]}"
                target_id = f"location_{row[1]}"
                
                if source_id in node_ids and target_id in node_ids:
                    edge_index += 1
                    edges.append({
                        'id': f"{source_id}-{target_id}-located-{edge_index}",
                        'source': source_id,
                        'target': target_id,
                        'type': 'located_at',
                        'relationship_type': 'other',
                        'relationship_label': '位于',
                        'description': '',
                        'strength': 3,
                    })
        except Exception as e:
            logger.warning(f"查询人物-地点关系失败: {e}")
        
        # ==================== 6. 查询人物-事件关系 ====================
        try:
            participated_query = """
            MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
            RETURN DISTINCT p.name, e.id, r.role
            LIMIT 100
            """
            
            participated_result = kuzu_client.conn.execute(participated_query)
            
            edge_index = 0
            while participated_result.has_next():
                row = participated_result.get_next()
                source_id = f"person_{row[0]}"
                target_id = f"event_{row[1]}"
                
                if source_id in node_ids and target_id in node_ids:
                    edge_index += 1
                    edges.append({
                        'id': f"{source_id}-{target_id}-participated-{edge_index}",
                        'source': source_id,
                        'target': target_id,
                        'type': 'participated',
                        'relationship_type': 'other',
                        'relationship_label': row[2] or '参与',
                        'description': '',
                        'strength': 4,
                    })
        except Exception as e:
            logger.warning(f"查询人物-事件关系失败: {e}")
        
        # ==================== 7. 查询事件-地点关系（HAPPENED_AT）====================
        try:
            happened_at_query = """
            MATCH (e:Event)-[r:HAPPENED_AT]->(l:Location)
            RETURN DISTINCT e.id, l.name
            LIMIT 100
            """
            
            happened_at_result = kuzu_client.conn.execute(happened_at_query)
            
            edge_index = 0
            while happened_at_result.has_next():
                row = happened_at_result.get_next()
                source_id = f"event_{row[0]}"
                target_id = f"location_{row[1]}"
                
                if source_id in node_ids and target_id in node_ids:
                    edge_index += 1
                    edges.append({
                        'id': f"{source_id}-{target_id}-happened_at-{edge_index}",
                        'source': source_id,
                        'target': target_id,
                        'type': 'happened_at',
                        'relationship_type': 'other',
                        'relationship_label': '发生在',
                        'description': '',
                        'strength': 4,
                    })
        except Exception as e:
            logger.warning(f"查询事件-地点关系失败: {e}")
        
        logger.info(f"📊 KùzuDB 查询结果: {len(nodes)} 个节点, {len(edges)} 条边")
        logger.info(f"   节点类型统计: Person={sum(1 for n in nodes if n['type']=='person')}, "
                   f"Location={sum(1 for n in nodes if n['type']=='location')}, "
                   f"Event={sum(1 for n in nodes if n['type']=='event')}")
        logger.info(f"✅ 查询完成: {len(nodes)} 个节点, {len(edges)} 条边")
        
        
        
        return ApiResponse(
            success=True,
            message="获取关系图谱数据成功",
            data={
                "nodes": nodes,
                "edges": edges,
                "combos": [],  # 不再使用 Combo
                "total_nodes": len(nodes),
                "total_edges": len(edges)
            }
        )
        
    except Exception as e:
        logger.error(f"❌ 获取关系图谱数据失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"获取关系图谱数据失败: {str(e)}"
        )


def _map_relationship_type(kuzu_type: str) -> str:
    """
    将 KùzuDB 的关系类型映射到前端定义的类型
    
    KùzuDB: Friend, Enemy, Teacher, Lover, Rival, etc.
    前端: family, friend, enemy, mentor, lover, other
    """
    type_mapping = {
        'Friend': 'friend',
        'Enemy': 'enemy',
        'Teacher': 'mentor',
        'Student': 'mentor',
        'Lover': 'lover',
        'Rival': 'enemy',
        'Family': 'family',
        'Father': 'family',
        'Mother': 'family',
        'Son': 'family',
        'Daughter': 'family',
        'Brother': 'family',
        'Sister': 'family',
    }
    
    return type_mapping.get(kuzu_type, 'other')
