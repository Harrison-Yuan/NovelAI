"""
关系图谱 API 端点

读的是 L1 的投影（app/services/graph/projection.py），不查任何图库：
事件与参与者、事件之间的因果/动机边、人物之间的关系，全部来自
``l1_index/*.json`` 的 graph_data；再并上世界圣经里用户手填的角色关系。

章节寻址规则（与全系统一致）：
- 对外（HTTP）用规范标识字符串 chapter_00035，前端拿它做 key、两个接口之间来回传
- 对内一律 parse_id 成 chapter_no 再筛，投影里不存在"章节字符串"这种键
- 展示用的"第几章"和标题由章节索引现算，绝不落盘
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.core.logging_config import get_logger
from app.novel_services import chapter_utils
from app.services.chapter.chapter_identity import chapter_ref, format_id, parse_id
from app.services.graph.projection import (
    Projection,
    RelationshipEdge,
    get_projection,
    latest_states,
    merge_user_relationships,
)
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.services.world_bible.manager import WorldBibleManager
from app.schemas.base import ApiResponse

logger = get_logger(__name__)

router = APIRouter()

# ESM 的关系语义 → 图上写的中文
_CAUSALITY_LABELS = {
    "ENABLES": "使能",
    "REQUIRES": "需要前置",
    "TRIGGERS_EMOTION": "触发情绪",
    "MOTIVATED_BY": "动机来自",
}

# L1 的实体标签 → 前端节点类型（前端按它配色，认不出的落到 person）
_NODE_KINDS = {
    "Person": "person",
    "Organization": "organization",
    "Location": "location",
    "Item": "item",
    "Concept": "concept",
}


def _require_open_work(work_id: str) -> Path:
    """图数据只属于"当前打开的那部作品"。

    URL 上的 work_id 无法选择读哪部作品的图——它只能被校验，不能被忽略。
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


def _user_relationships(path: Path) -> Tuple[RelationshipEdge, ...]:
    """世界圣经里手填的角色关系。

    chapter_no 一律给 0：手填关系是设定层的事实，不属于任何一章。
    把"陆沉第 12 章出场"算到"陆沉的姐姐是白砚"头上，等于替白砚编了一次出场 ——
    出场章数只从参与事件统计（_chapter_counts 会跳过 chapter_no<=0 的边）。
    切章节时这条边不跟着切：只要两端人物都在图上，这条边就在。
    """
    wb = WorldBibleManager.get_instance(path)
    edges: List[RelationshipEdge] = []
    for char in wb.characters.characters:
        for rel in char.relationships:
            target = (rel.target or "").strip()
            if not target or target == char.name:
                continue
            edges.append(
                RelationshipEdge(
                    source=char.name,
                    target=target,
                    relation_type=(rel.type or "关系").strip(),
                    sentiment=0.0,
                    chapter_no=0,
                    origin="user",
                )
            )
    return tuple(edges)


def _load_projection(path: Path) -> Projection:
    return merge_user_relationships(get_projection(path), _user_relationships(path))


# ==================== 装配 ====================

class _Assembler:
    """把投影切成"这一次请求要的那张图"。

    章节标题必须按作品现算，所以它挂在实例上而不是模块级字典里 ——
    用模块级缓存会把 A 书第 1 章的标题贴到 B 书第 1 章上。
    """

    def __init__(self, project_path: Path, projection: Projection):
        self.project_path = project_path
        self.projection = projection
        self._labels: Dict[int, str] = {}
        self._entities = {e.name: e for e in projection.entities}
        self.chapter_count = self._chapter_counts()

    def kind_of(self, name: str) -> str:
        """节点类型取自 L1 的实体标签。

        关系两端不一定是人（"陆沉 隶属 净化司"），染错色是小事，
        把机构画成人是把读者往坑里带。
        """
        entity = self._entities.get(name)
        return _NODE_KINDS.get(entity.label, "person") if entity else "person"

    def entity_id(self, name: str) -> str:
        return f"{self.kind_of(name)}_{name}"

    def _chapter_counts(self) -> Dict[str, Set[int]]:
        """每个实体出现在多少不同章节（参与事件 + 关系边两端都算）"""
        counts: Dict[str, Set[int]] = {}
        event_chapter = {e.event_id: e.chapter_no for e in self.projection.events}
        for p in self.projection.participations:
            no = event_chapter.get(p.event_id)
            if no is not None:
                counts.setdefault(p.person, set()).add(no)
        for r in self.projection.relationships:
            # 手填关系固定是 chapter_no=0（设定层，不属于任何一章），不参与出场统计
            if r.chapter_no <= 0:
                continue
            counts.setdefault(r.source, set()).add(r.chapter_no)
            counts.setdefault(r.target, set()).add(r.chapter_no)
        return counts

    def chapter_label(self, chapter_no: int) -> str:
        if chapter_no not in self._labels:
            entry = chapter_utils.get_chapter(self.project_path, chapter_no)
            # 兜底念身份原样：`chapter_no` 是身份号不是位置，删过章的书里直接套
            # 「第…章」会报出一个这本里不存在的章号（判据：`tests/test_chapter_numbering.py`）。
            self._labels[chapter_no] = entry.display_label if entry else chapter_ref(chapter_no)
        return self._labels[chapter_no]

    def entity_node(self, name: str) -> Dict[str, Any]:
        entity = self._entities.get(name)
        states = [
            {
                "attribute": s.attribute,
                "value": s.value,
                "old_value": s.old_value,
                "chapter_id": format_id(s.chapter_no),
                "chapter_label": self.chapter_label(s.chapter_no),
            }
            for s in latest_states(self.projection, name)[:6]
        ]
        return {
            "id": self.entity_id(name),
            "name": name,
            "type": self.kind_of(name),
            "description": entity.description if entity else "",
            "chapter_count": len(self.chapter_count.get(name, ())),
            "states": states,
        }

    def event_node(self, event) -> Dict[str, Any]:
        summary = event.summary
        return {
            "id": f"event_{event.event_id}",
            "name": summary[:30] + "..." if len(summary) > 30 else summary,
            "type": "event",
            "summary": summary,
            "event_type": event.event_type,
            "importance": event.importance,
            "chapter_id": format_id(event.chapter_no),
            "chapter_label": self.chapter_label(event.chapter_no),
        }

    def graph(self, chapter_no: Optional[int], max_nodes: int, max_edges: int, sort_by: str):
        """节点 + 边。边只连两端都已入选的节点，且总数量受 max_edges 约束。"""
        proj = self.projection
        chapter_nos = {chapter_no} if chapter_no is not None else None

        # 事件：限定章节时给全（截断会让因果链断在中间），否则按预算取
        if chapter_nos is not None:
            events = sorted(
                (e for e in proj.events if e.chapter_no in chapter_nos),
                key=lambda e: e.seq,
            )
        else:
            key = (lambda e: (-e.importance, e.chapter_no, e.seq)) if sort_by == "importance" \
                else (lambda e: (e.chapter_no, e.seq))
            events = sorted(proj.events, key=key)[:max_nodes]
        included_events = {e.event_id for e in events}

        # 人物：这一章参与过事件的人，出场章数多的优先
        names = {p.person for p in proj.participations if p.event_id in included_events}
        if chapter_nos is None:
            names |= {p.person for p in proj.participations}
            # 全书视图里关系两端的角色都要有节点：用户在圣经里写的"姐姐"
            # 可能一次也没参与事件，只写着一句"陆沉的姐姐是白砚"
            for r in proj.relationships:
                names.add(r.source)
                names.add(r.target)
        picked = sorted(names, key=lambda n: (-len(self.chapter_count.get(n, ())), n))[:max_nodes]

        nodes = [self.entity_node(n) for n in picked] + [self.event_node(e) for e in events]
        node_ids = {n["id"] for n in nodes}

        edges: List[Dict[str, Any]] = []

        def budget_left() -> bool:
            return len(edges) < max_edges

        for p in proj.participations:
            src, dst = self.entity_id(p.person), f"event_{p.event_id}"
            if not budget_left():
                break
            if src in node_ids and dst in node_ids:
                edges.append({"id": f"{src}-{dst}", "source": src, "target": dst,
                              "type": "participated"})

        for i, r in enumerate(proj.relationships):
            src, dst = self.entity_id(r.source), self.entity_id(r.target)
            if not budget_left():
                break
            # 提取出的关系是"某一章里读到的"，限定章节时它得跟着那一章走；
            # 圣经里手填的是设定层事实，两端人物都在图上就该看得见
            if chapter_nos is not None and r.origin == "l1" and r.chapter_no not in chapter_nos:
                continue
            if src in node_ids and dst in node_ids:
                edges.append({
                    "id": f"{src}-{dst}-{i}",
                    "source": src,
                    "target": dst,
                    "type": "interact",
                    "relationship_type": r.relation_type,
                    "relationship_label": r.relation_type,
                    "strength": _strength(r.sentiment),
                    "origin": r.origin,
                })

        for i, c in enumerate(proj.causalities):
            src, dst = f"event_{c.from_id}", f"event_{c.to_id}"
            if not budget_left():
                break
            if src in node_ids and dst in node_ids:
                edges.append({
                    "id": f"{src}-{dst}-{i}",
                    "source": src,
                    "target": dst,
                    "type": "causality",
                    "relationship_type": "causality",
                    "relationship_label": _CAUSALITY_LABELS.get(c.relation, c.relation),
                    "causality_kind": c.kind,
                    "description": c.description,
                    "strength": 8,
                })

        return nodes, edges


def _strength(sentiment: float) -> int:
    """情感强度换成 [1-10] 的线宽；0 表示没标注，给个中间值而不是最细"""
    if not sentiment:
        return 5
    return max(1, min(10, round(abs(sentiment) * 10)))


# ==================== 端点 ====================

@router.get("/works/{work_id}/chapters-with-graph", response_model=ApiResponse)
async def get_chapters_with_graph(
    work_id: str,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("人物关系图谱")),
):
    """有事件节点的章节列表（按章节号升序），给时间轴滑块用。

    某一章被删掉后 L1 文件可能还在：那种章节没有标题可给，直接跳过，
    而不是编一个"第0章"出来占位。
    """
    path = _require_open_work(work_id)

    try:
        assembler = _Assembler(path, _load_projection(path))
        grouped = assembler.projection.events_by_chapter()

        chapters: List[Dict[str, Any]] = []
        for chapter_no in sorted(grouped):
            if chapter_utils.get_chapter(path, chapter_no) is None:
                logger.info(f"投影里有章节 {chapter_no} 的事件，但盘上已无此章，跳过")
                continue
            chapters.append({
                "chapter_id": format_id(chapter_no),
                "title": assembler.chapter_label(chapter_no),
                "node_count": len(grouped[chapter_no]),
            })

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
    chapter_id: Optional[str] = Query(None, description="只看某一章（规范标识 chapter_00035）"),
    max_nodes: int = Query(50, description="不限定章节时的节点上限", ge=10, le=500),
    max_edges: int = Query(100, description="边数量上限", ge=10, le=1000),
    sort_by: str = Query("importance", description="不限定章节时的取点方式: importance / chapter"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("人物关系图谱")),
):
    """关系图谱数据（前端 G6 直接可用的 nodes/edges）"""
    path = _require_open_work(work_id)
    chapter_no = _chapter_no_or_400(chapter_id) if chapter_id else None

    try:
        assembler = _Assembler(path, _load_projection(path))
        nodes, edges = assembler.graph(chapter_no, max_nodes, max_edges, sort_by)

        return ApiResponse(
            success=True,
            message="获取关系图谱数据成功",
            data={
                "nodes": nodes,
                "edges": edges,
                "total_nodes": len(nodes),
                "total_edges": len(edges),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取关系图谱数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取关系图谱数据失败: {str(e)}")
