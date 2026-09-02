"""
KùzuDB 关系图谱 API 端点
从图数据库查询关系数据并返回给前端

章节寻址规则（与全系统一致）：
- 对外（HTTP）用规范标识字符串 chapter_00035，前端拿它做 key、两个接口之间来回传
- 对内（Kuzu）一律 parse_id 成 INT64 chapter_no 再查，图里不存在"章节字符串"这一列
- 展示用的"第几章"和标题来自章节索引（chapters.json 的数组位置 + 文件 H1），
  不再去 SQLite 的 Chapter 表里找——那张表的 id 是 6 位 hash，和图里的
  chapter_00035 从来对不上，所以以前每条查询都落进"找不到章节"的兜底分支。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Any, Dict, List, Optional, Set
from pathlib import Path

from app.api.deps import get_current_user, TokenUser
from app.novel_services import chapter_utils
from app.services.chapter.chapter_identity import format_id, parse_id
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.schemas.base import ApiResponse
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


def _require_open_work(work_id: str) -> Path:
    """图数据只属于"当前打开的那部作品"。

    Kuzu 库落在 {作品目录}/.novelai/kuzu_graph，客户端按当前项目路径取，
    所以 URL 上的 work_id 无法选择读哪部作品的图——它只能被校验，不能被忽略。
    传一个不相干的 work_id 却照常返回数据，等于让前端以为看到的是 A 书的图。
    """
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="当前没有打开任何作品")

    project_path = project_context.get_project_path()
    current_work_id = ProjectManager.get_work_id(project_path)
    if work_id and current_work_id and work_id != current_work_id:
        raise HTTPException(
            status_code=400,
            detail=f"work_id 与当前打开的作品不一致（当前为 {current_work_id}）",
        )
    return project_path


def _chapter_no_or_400(chapter_id: str) -> int:
    """规范标识 → 不可变编号；形态不对就是调用方的错，直接 400"""
    chapter_no = parse_id(chapter_id)
    if chapter_no is None:
        raise HTTPException(
            status_code=400,
            detail=f"chapter_id 必须是规范章节标识（形如 chapter_00035），收到 {chapter_id!r}",
        )
    return chapter_no


@router.get("/works/{work_id}/chapters-with-graph", response_model=ApiResponse)
async def get_chapters_with_graph(
    work_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取有图谱数据的章节列表

    返回所有含事件节点的章节（按读取顺序排列），用于时间轴滑块。
    某一章被删掉后图里可能仍残留事件：那种章节没有标题可给，直接跳过，
    而不是编一个"第0章"出来占位。
    """
    _require_open_work(work_id)

    try:
        kuzu_client = await get_kuzu_client()

        rows = await kuzu_client.execute_query("""
        MATCH (e:Event)
        WHERE e.chapter_no IS NOT NULL
        RETURN e.chapter_no AS chapter_no, COUNT(e) AS node_count
        ORDER BY chapter_no
        """)

        chapters: List[Dict[str, Any]] = []
        for row in rows:
            chapter_no = row.get("chapter_no")
            if not isinstance(chapter_no, int):
                continue
            entry = chapter_utils.get_chapter(project_context.get_project_path(), chapter_no)
            if entry is None:
                logger.info(f"图谱里有章节 {chapter_no} 的事件，但盘上已无此章，跳过")
                continue
            chapters.append({
                "chapter_id": entry.chapter_id,
                "title": entry.display_label,
                "order": entry.order,
                "node_count": row.get("node_count", 0),
            })

        logger.info(f"✅ 找到 {len(chapters)} 个有图谱数据的章节")
        return ApiResponse(
            success=True,
            message="获取章节列表成功",
            data={"chapters": chapters, "total": len(chapters)},
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取章节列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取章节列表失败: {str(e)}")


@router.get("/works/{work_id}/graph-relationships", response_model=ApiResponse)
async def get_graph_relationships(
    work_id: str,
    chapter_id: Optional[str] = Query(None, description="筛选特定章节（规范标识 chapter_00035）"),
    chapter_range: Optional[int] = Query(None, description="查询前N章的数据(如10表示前10章)", ge=1, le=100),
    max_nodes: int = Query(50, description="最大节点数量", ge=10, le=500),
    max_edges: int = Query(100, description="最大边数量", ge=10, le=1000),
    sort_by: str = Query("importance", description="排序方式: importance(重要性) 或 chapter(章节顺序)"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从 KùzuDB 获取作品的关系图谱数据

    返回格式兼容前端 G6 图谱组件
    包含: Person(人物)、Event(事件)节点
    以及它们之间的各种关系(地点作为事件属性,不再是独立节点)

    Args:
        work_id: 作品 ID（必须与当前打开的作品一致）
        chapter_id: 可选,筛选特定章节的图谱数据
        chapter_range: 可选,查询前N章的数据(如10表示前10章),会忽略max_nodes限制
        max_nodes: 最大节点数量(默认50,范围10-500),chapter_range时不生效
        max_edges: 最大边数量(默认100,范围10-1000)
        sort_by: 排序方式,importance(按重要性)或chapter(按章节顺序)
    """
    project_path = _require_open_work(work_id)

    try:
        # 章节筛选：先把外部标识换算成整数编号，一次算好给后面所有查询用
        chapter_nos: List[int] = []
        if chapter_range:
            chapter_nos = [
                e.chapter_no for e in chapter_utils.list_chapters(project_path)[:chapter_range]
            ]
            if not chapter_nos:
                logger.warning(f"前 {chapter_range} 章一部都没有，图谱为空")
        elif chapter_id:
            chapter_nos = [_chapter_no_or_400(chapter_id)]

        kuzu_client = await get_kuzu_client()

        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []
        node_ids: Set[str] = set()  # 用于去重

        # ==================== 1. 人物节点（只取在目标章节参与过事件的）====================
        try:
            if chapter_nos:
                persons_query = """
                MATCH (p:Person)-[:PARTICIPATED]->(e:Event)
                WHERE e.chapter_no IN $chapter_nos
                WITH DISTINCT p
                OPTIONAL MATCH (p)-[hs:HasState]->(ps:PersonState)
                WHERE hs.is_current = true
                RETURN p.name, p.gender, p.description,
                       ps.level, ps.personality, ps.abilities, ps.changes, ps.chapter_no
                LIMIT $max_nodes
                """
                persons_params: Dict[str, Any] = {
                    "chapter_nos": chapter_nos,
                    "max_nodes": max_nodes,
                }
            else:
                persons_query = """
                MATCH (p:Person)
                OPTIONAL MATCH (p)-[hs:HasState]->(ps:PersonState)
                WHERE hs.is_current = true
                RETURN p.name, p.gender, p.description,
                       ps.level, ps.personality, ps.abilities, ps.changes, ps.chapter_no
                LIMIT $max_nodes
                """
                persons_params = {"max_nodes": max_nodes}

            for row in await kuzu_client.execute_query(persons_query, persons_params):
                name = row.get('p.name')
                node_id = f"person_{name}"
                if node_id in node_ids:
                    continue

                node_data: Dict[str, Any] = {
                    'id': node_id,
                    'name': name,
                    'type': 'person',
                    'gender': row.get('p.gender') or '未知',
                    'description': row.get('p.description') or '',
                }
                if row.get('ps.level'):
                    state_no = row.get('ps.chapter_no')
                    node_data['state'] = {
                        'level': row.get('ps.level') or '',
                        'personality': row.get('ps.personality') or '',
                        'abilities': row.get('ps.abilities') or '',
                        'changes': row.get('ps.changes') or '',
                        'chapter_id': format_id(state_no) if isinstance(state_no, int) else '',
                    }
                nodes.append(node_data)
                node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询人物节点失败: {e}")

        # ==================== 2. 地点节点 - 已移除 ====================
        # 地点不再作为独立节点，而是作为事件的 location_text 属性

        # ==================== 3. 事件节点 ====================
        try:
            if chapter_nos:
                # 章节范围筛选优先于 max_nodes：时间轴上要看到这一章的完整事件集，
                # 截断会让因果链中间缺一块
                events_query = """
                MATCH (e:Event)
                WHERE e.chapter_no IN $chapter_nos
                RETURN e.id, e.summary, e.chapter_no, e.importance, e.location_text
                ORDER BY e.chapter_no, e.seq
                """
                events_params: Dict[str, Any] = {"chapter_nos": chapter_nos}
            else:
                order_clause = (
                    "ORDER BY e.importance DESC"
                    if sort_by == "importance"
                    else "ORDER BY e.chapter_no, e.seq"
                )
                events_query = f"""
                MATCH (e:Event)
                RETURN e.id, e.summary, e.chapter_no, e.importance, e.location_text
                {order_clause}
                LIMIT $max_nodes
                """
                events_params = {"max_nodes": max_nodes}

            for row in await kuzu_client.execute_query(events_query, events_params):
                event_id = row.get('e.id')
                summary = row.get('e.summary') or ''
                node_id = f"event_{event_id}"
                if node_id in node_ids:
                    continue

                chapter_no = row.get('e.chapter_no')
                nodes.append({
                    'id': node_id,
                    'name': summary[:30] + '...' if len(summary) > 30 else summary,
                    'type': 'event',
                    'summary': summary,
                    'chapter_id': format_id(chapter_no) if isinstance(chapter_no, int) else '',
                    'importance': row.get('e.importance') or 5,
                    'location_text': row.get('e.location_text') or '',
                })
                node_ids.add(node_id)
        except Exception as e:
            logger.warning(f"查询事件节点失败: {e}")

        # ==================== 4. 人物关系（只查已加载人物之间的）====================
        try:
            person_names = [nid[len('person_'):] for nid in node_ids if nid.startswith('person_')]
            if person_names:
                interact_query = """
                MATCH (a:Person)-[r:Interact]->(b:Person)
                WHERE a.name IN $person_names AND b.name IN $person_names
                  AND r.end_chapter_no IS NULL
                RETURN a.name, b.name, r.type, r.summary, r.intensity
                LIMIT $max_edges
                """
                interact_result = await kuzu_client.execute_query(interact_query, {
                    'person_names': person_names,
                    'max_edges': max_edges,
                })

                edge_index = 0
                for row in interact_result:
                    source_id = f"person_{row.get('a.name')}"
                    target_id = f"person_{row.get('b.name')}"
                    if source_id not in node_ids or target_id not in node_ids:
                        continue
                    edge_index += 1
                    rel_type = row.get('r.type') or "Unknown"
                    edges.append({
                        "id": f"{source_id}-{target_id}-{rel_type}-{edge_index}",
                        "source": source_id,
                        "target": target_id,
                        "type": "interact",
                        "relationship_type": rel_type,
                        "relationship_label": rel_type or "关系",
                        "summary": row.get('r.summary') or "",
                        "strength": row.get('r.intensity') or 5,
                    })
        except Exception as e:
            logger.warning(f"查询人物关系失败: {e}")

        # ==================== 5. 人物-事件关系（只查已加载节点之间的）====================
        try:
            person_names = [nid[len('person_'):] for nid in node_ids if nid.startswith('person_')]
            event_ids = [nid[len('event_'):] for nid in node_ids if nid.startswith('event_')]
            if person_names and event_ids:
                participated_query = """
                MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
                WHERE p.name IN $person_names AND e.id IN $event_ids
                RETURN p.name, e.id, r.role
                LIMIT $max_edges
                """
                participated_result = await kuzu_client.execute_query(participated_query, {
                    'person_names': person_names,
                    'event_ids': event_ids,
                    'max_edges': max_edges,
                })

                edge_index = 0
                for row in participated_result:
                    source_id = f"person_{row.get('p.name')}"
                    target_id = f"event_{row.get('e.id')}"
                    if source_id not in node_ids or target_id not in node_ids:
                        continue
                    edge_index += 1
                    edges.append({
                        'id': f"{source_id}-{target_id}-participated-{edge_index}",
                        'source': source_id,
                        'target': target_id,
                        'type': 'participated',
                        'relationship_type': 'other',
                        'relationship_label': row.get('r.role') or '参与',
                        'description': '',
                        'strength': 4,
                    })
        except Exception as e:
            logger.warning(f"查询人物-事件关系失败: {e}")

        # ==================== 6. 因果链（只查已加载事件之间的）====================
        try:
            event_ids = [nid[len('event_'):] for nid in node_ids if nid.startswith('event_')]
            if event_ids:
                causality_query = """
                MATCH (e1:Event)-[r:CAUSED]->(e2:Event)
                WHERE e1.id IN $event_ids AND e2.id IN $event_ids
                RETURN e1.id, e2.id, r.causality_type
                LIMIT $max_edges
                """
                causality_result = await kuzu_client.execute_query(causality_query, {
                    'event_ids': event_ids,
                    'max_edges': max_edges,
                })

                edge_index = 0
                for row in causality_result:
                    source_id = f"event_{row.get('e1.id')}"
                    target_id = f"event_{row.get('e2.id')}"
                    if source_id not in node_ids or target_id not in node_ids:
                        continue
                    edge_index += 1
                    causality_type = row.get('r.causality_type') or '导致'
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

        logger.info(f"📊 KùzuDB 查询结果: {len(nodes)} 个节点, {len(edges)} 条边")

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

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取关系图谱数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取关系图谱数据失败: {str(e)}")
