"""
KùzuDB 关系图谱 API 端点
从图数据库查询关系数据并返回给前端
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Dict, Any, Set, Optional
from app.api.deps import get_current_user, TokenUser
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.schemas.base import ApiResponse
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()

@router.get("/works/{work_id}/chapters-with-graph", response_model=ApiResponse)
async def get_chapters_with_graph(
    work_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取有图谱数据的章节列表
    
    返回所有包含节点数据的章节，用于时间轴显示
    """
    logger.info(f"📊 收到章节列表请求: work_id={work_id}, user_id={current_user.id}")
    
    try:
        # 获取 KùzuDB 客户端
        kuzu_client = await get_kuzu_client(work_id)
        
        # 查询所有有事件节点的章节
        chapters_query = """
        MATCH (e:Event)
        RETURN DISTINCT e.chapter_id
        ORDER BY e.chapter_id
        """
        
        chapters_result = await kuzu_client.execute_query(chapters_query)
        
        # ✅ 从 SQLite 查询章节信息
        from app.db.session import SessionLocal
        from app.models import Chapter
        
        db = SessionLocal()
        try:
            chapters = []
            for row_dict in chapters_result:
                chapter_id = row_dict.get('e.chapter_id')
                if not chapter_id:
                    continue
                
                # 查询 SQLite 获取章节标题和序号
                chapter = db.query(Chapter).filter(
                    Chapter.id == chapter_id,
                    Chapter.work_id == work_id
                ).first()
                
                if not chapter:
                    # 如果找不到章节，使用默认标题
                    title = f"第{chapter_id.replace('chapter_', '')}章"
                    # 🔥 安全提取数字（支持 "chapter_0007_最终成绩" 格式）
                    import re
                    match = re.search(r'(\d+)', chapter_id)
                    order = int(match.group(1)) if match else 0
                else:
                    # 使用真实的章节标题和序号
                    title = f"第{chapter.order}章 {chapter.title}" if chapter.title else f"第{chapter.order}章"
                    order = chapter.order
                
                # 简化统计：只统计该章节的事件数量
                stats_query = """
                MATCH (e:Event)
                WHERE e.chapter_id = $chapter_id
                RETURN COUNT(e) as node_count
                """
                
                stats_result = await kuzu_client.execute_query(stats_query, {'chapter_id': chapter_id})
                node_count = stats_result[0].get('node_count', 0) if stats_result else 0
                
                chapters.append({
                    'chapter_id': chapter_id,
                    'title': title,
                    'order': order,
                    'node_count': node_count
                })
            
            # 按序号排序
            chapters.sort(key=lambda x: x['order'])
            
        finally:
            db.close()
        
        logger.info(f"✅ 找到 {len(chapters)} 个有图谱数据的章节")
        
        return ApiResponse(
            success=True,
            message="获取章节列表成功",
            data={
                "chapters": chapters,
                "total": len(chapters)
            }
        )
        
    except Exception as e:
        logger.error(f"❌ 获取章节列表失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"获取章节列表失败: {str(e)}"
        )


@router.get("/works/{work_id}/graph-relationships", response_model=ApiResponse)
async def get_graph_relationships(
    work_id: str,
    chapter_id: Optional[str] = Query(None, description="筛选特定章节的图谱数据"),
    chapter_range: Optional[int] = Query(None, description="查询前N章的数据(如10表示前10章)", ge=1, le=100),
    max_nodes: int = Query(50, description="最大节点数量", ge=10, le=500),
    max_edges: int = Query(100, description="最大边数量", ge=10, le=1000),
    sort_by: str = Query("importance", description="排序方式: importance(重要性) 或 chapter(章节顺序)"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从 KùzuDB 获取作品的关系图谱数据
    
    返回格式兼容前端 G6 图谱组件
    包含:Person(人物)、Event(事件)节点
    以及它们之间的各种关系(地点作为事件属性,不再是独立节点)
    
    Args:
        work_id: 作品 ID
        chapter_id: 可选,筛选特定章节的图谱数据
        chapter_range: 可选,查询前N章的数据(如10表示前10章),会忽略max_nodes限制
        max_nodes: 最大节点数量(默认50,范围10-500),chapter_range时不生效
        max_edges: 最大边数量(默认100,范围10-1000)
        sort_by: 排序方式,importance(按重要性)或chapter(按章节顺序)
    """
    logger.info(f"📊 收到关系图谱请求: work_id={work_id}, chapter_id={chapter_id}, chapter_range={chapter_range}, max_nodes={max_nodes}, max_edges={max_edges}, sort_by={sort_by}, user_id={current_user.id}")
    
    try:
        # 获取 KùzuDB 客户端
        kuzu_client = await get_kuzu_client(work_id)
        
        nodes = []
        edges = []
        node_ids: Set[str] = set()  # 用于去重
        
        # ==================== 1. 查询人物节点(✅ 优化:只查询参与事件的人物)====================
        try:
            # ✅ 性能优化:只查询在指定章节有事件参与的人物
            if chapter_id:
                persons_query = """
                MATCH (p:Person)-[:PARTICIPATED]->(e:Event)
                WHERE e.chapter_id = $chapter_id
                WITH DISTINCT p
                OPTIONAL MATCH (p)-[hs:HasState]->(ps:PersonState)
                WHERE hs.is_current = true
                RETURN p.name, p.gender, p.description,
                       ps.level, ps.personality, ps.abilities, ps.changes, ps.chapter_id
                LIMIT $max_nodes
                """
                persons_result = await kuzu_client.execute_query(persons_query, {
                    'chapter_id': chapter_id,
                    'max_nodes': max_nodes
                })
            else:
                # 全局查询:限制数量
                persons_query = """
                MATCH (p:Person)
                OPTIONAL MATCH (p)-[hs:HasState]->(ps:PersonState)
                WHERE hs.is_current = true
                RETURN p.name, p.gender, p.description,
                       ps.level, ps.personality, ps.abilities, ps.changes, ps.chapter_id
                LIMIT $max_nodes
                """
                persons_result = await kuzu_client.execute_query(persons_query, {
                    'max_nodes': max_nodes
                })
            
            # execute_query 现在返回 List[Dict]
            for row_dict in persons_result:
                name = row_dict.get('p.name')
                node_id = f"person_{name}"
                
                if node_id not in node_ids:
                    # ✅ 将 PersonState 信息附加到人物节点
                    node_data = {
                        'id': node_id,
                        'name': name,
                        'type': 'person',
                        'gender': row_dict.get('p.gender') or '未知',
                        'description': row_dict.get('p.description') or ''
                    }
                    
                    # ✅ 添加状态信息(如果存在)
                    if row_dict.get('ps.level'):
                        node_data['state'] = {
                            'level': row_dict.get('ps.level') or '',
                            'personality': row_dict.get('ps.personality') or '',
                            'abilities': row_dict.get('ps.abilities') or '',
                            'changes': row_dict.get('ps.changes') or '',
                            'chapter_id': row_dict.get('ps.chapter_id') or ''
                        }
                    
                    nodes.append(node_data)
                    node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询人物节点失败: {e}")
        
        # ==================== 2. 地点节点 - 已移除 ====================
        # 地点不再作为独立节点，而是作为事件的 location_text 属性
        
        # ==================== 3. 查询事件节点(✅ 支持前N章查询) ====================
        try:
            # ✅ 如果指定了chapter_range,先获取前N章的chapter_id列表
            if chapter_range:
                # 从SQLite获取前N章的chapter_id
                from app.db.session import SessionLocal
                from app.models import Chapter
                
                db = SessionLocal()
                try:
                    chapters = db.query(Chapter).filter(
                        Chapter.work_id == work_id
                    ).order_by(Chapter.order).limit(chapter_range).all()
                    
                    chapter_ids = [ch.id for ch in chapters]
                    logger.info(f"📋 查询前{chapter_range}章: {chapter_ids}")
                finally:
                    db.close()
                
                if not chapter_ids:
                    logger.warning(f"未找到前{chapter_range}章的数据")
                    events_result = []
                else:
                    # 查询这些章节的所有事件(不限制数量)
                    events_query = """
                    MATCH (e:Event)
                    WHERE e.chapter_id IN $chapter_ids
                    RETURN e.id, e.summary, e.chapter_id, e.importance, e.location_text
                    ORDER BY e.chapter_id
                    """
                    events_result = await kuzu_client.execute_query(events_query, {
                        'chapter_ids': chapter_ids
                    })
            elif chapter_id:
                # 单章节查询
                events_query = """
                MATCH (e:Event)
                WHERE e.chapter_id = $chapter_id
                RETURN e.id, e.summary, e.chapter_id, e.importance, e.location_text
                LIMIT $max_nodes
                """
                events_result = await kuzu_client.execute_query(events_query, {
                    'chapter_id': chapter_id,
                    'max_nodes': max_nodes
                })
            else:
                # 全局查询,按排序方式
                order_clause = "ORDER BY e.importance DESC" if sort_by == "importance" else "ORDER BY e.chapter_id"
                events_query = f"""
                MATCH (e:Event)
                RETURN e.id, e.summary, e.chapter_id, e.importance, e.location_text
                {order_clause}
                LIMIT $max_nodes
                """
                events_result = await kuzu_client.execute_query(events_query, {
                    'max_nodes': max_nodes
                })
            
            # execute_query 现在返回 List[Dict]
            for row_dict in events_result:
                event_id = row_dict.get('e.id')
                summary = row_dict.get('e.summary') or ''
                node_id = f"event_{event_id}"
                
                if node_id not in node_ids:
                    nodes.append({
                        'id': node_id,
                        'name': summary[:30] + '...' if len(summary) > 30 else summary,
                        'type': 'event',
                        'summary': summary,
                        'chapter_id': row_dict.get('e.chapter_id') or '',
                        'importance': row_dict.get('e.importance') or 5,
                        'location_text': row_dict.get('e.location_text') or ''
                    })
                    node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询事件节点失败: {e}")
        
        # ==================== 4. 查询人物关系(✅ 优化:只查询已加载人物之间的关系) ====================
        try:
            # ✅ 性能优化:只查询已加载人物之间的关系,避免查询所有关系
            if len(node_ids) > 0:
                # 提取人物名称列表
                person_names = [nid.replace('person_', '') for nid in node_ids if nid.startswith('person_')]
                
                if len(person_names) > 0:
                    interact_query = """
                    MATCH (a:Person)-[r:Interact]->(b:Person)
                    WHERE a.name IN $person_names AND b.name IN $person_names
                      AND (r.end_chapter IS NULL OR r.end_chapter = '')
                    RETURN a.name, b.name, r.type, r.summary, r.intensity
                    LIMIT $max_edges
                    """
                    
                    interact_result = await kuzu_client.execute_query(interact_query, {
                        'person_names': person_names,
                        'max_edges': max_edges
                    })
                    
                    edge_index = 0
                    for row_dict in interact_result:
                        source_name = row_dict.get('a.name')
                        target_name = row_dict.get('b.name')
                        source_id = f"person_{source_name}"
                        target_id = f"person_{target_name}"
                        
                        if source_id in node_ids and target_id in node_ids:
                            edge_index += 1
                            rel_type = row_dict.get('r.type') or "Unknown"
                            edges.append({
                                "id": f"{source_id}-{target_id}-{rel_type}-{edge_index}",
                                "source": source_id,
                                "target": target_id,
                                "type": "interact",
                                "relationship_type": rel_type,
                                "relationship_label": rel_type or "关系",
                                "summary": row_dict.get('r.summary') or "",
                                "strength": row_dict.get('r.intensity') or 5
                            })
        except Exception as e:
            logger.warning(f"查询人物关系失败: {e}")
        
        # ==================== 5. 人物-地点关系 - 已移除 ====================
        # 地点不再作为独立节点，因此不再有人物-地点关系
        
        # ==================== 6. 查询人物-事件关系(✅ 优化:只查询已加载节点之间的关系) ====================
        try:
            # ✅ 性能优化:只查询已加载的人物和事件之间的关系
            if len(node_ids) > 0:
                person_names = [nid.replace('person_', '') for nid in node_ids if nid.startswith('person_')]
                event_ids = [nid.replace('event_', '') for nid in node_ids if nid.startswith('event_')]
                
                if len(person_names) > 0 and len(event_ids) > 0:
                    participated_query = """
                    MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
                    WHERE p.name IN $person_names AND e.id IN $event_ids
                    RETURN p.name, e.id, r.role
                    LIMIT $max_edges
                    """
                    
                    participated_result = await kuzu_client.execute_query(participated_query, {
                        'person_names': person_names,
                        'event_ids': event_ids,
                        'max_edges': max_edges
                    })
                    
                    edge_index = 0
                    for row_dict in participated_result:
                        person_name = row_dict.get('p.name')
                        event_id = row_dict.get('e.id')
                        source_id = f"person_{person_name}"
                        target_id = f"event_{event_id}"
                        
                        if source_id in node_ids and target_id in node_ids:
                            edge_index += 1
                            edges.append({
                                'id': f"{source_id}-{target_id}-participated-{edge_index}",
                                'source': source_id,
                                'target': target_id,
                                'type': 'participated',
                                'relationship_type': 'other',
                                'relationship_label': row_dict.get('r.role') or '参与',
                                'description': '',
                                'strength': 4,
                            })
        except Exception as e:
            logger.warning(f"查询人物-事件关系失败: {e}")
        
        # ==================== 7. 事件-地点关系 - 已移除 ====================
        # 地点信息现在保存在事件的 location_text 属性中
        
        # ==================== ✅ 8. PersonState 已整合到人物节点，不再单独查询 ====================
        # PersonState 信息现在作为人物节点的 state 字段返回
        
        # ==================== ✅ 9. 查询因果链(O-E-C-S)(✅ 优化:只查询已加载事件之间的因果关系)====================
        try:
            # ✅ 性能优化:只查询已加载事件之间的因果关系
            event_ids = [nid.replace('event_', '') for nid in node_ids if nid.startswith('event_')]
            
            if len(event_ids) > 0:
                causality_query = """
                MATCH (e1:Event)-[r:CAUSED]->(e2:Event)
                WHERE e1.id IN $event_ids AND e2.id IN $event_ids
                RETURN e1.id, e2.id, r.causality_type
                LIMIT $max_edges
                """
                
                causality_result = await kuzu_client.execute_query(causality_query, {
                    'event_ids': event_ids,
                    'max_edges': max_edges
                })
                
                edge_index = 0
                for row_dict in causality_result:
                    event1_id = row_dict.get('e1.id')
                    event2_id = row_dict.get('e2.id')
                    source_id = f"event_{event1_id}"
                    target_id = f"event_{event2_id}"
                    
                    if source_id in node_ids and target_id in node_ids:
                        edge_index += 1
                        causality_type = row_dict.get('r.causality_type') or '导致'
                        edges.append({
                            'id': f"{source_id}-{target_id}-caused-{edge_index}",
                            'source': source_id,
                            'target': target_id,
                            'type': 'causality',
                            'relationship_type': 'causality',
                            'relationship_label': causality_type,
                            'description': f'因果关系: {causality_type}',
                            'strength': 8,
                        })
        except Exception as e:
            logger.warning(f"查询因果链失败: {e}")
        
        # ==================== ✅ 10. 查询人物-状态关系（HasState）已整合到人物节点，不再单独查询 ====================
        # HasState 关系信息现在作为人物节点的 state 字段返回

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
