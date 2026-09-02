"""图谱投影 —— 从 L1 现算，不另存一份图

事实源只有一个：``{project}/.novelai/indexes/l1_index/*.json`` 里的 ``graph_data``
（ESMGraphBuilder 的产物：Event / State / 实体节点，加 ENABLES·REQUIRES·
TRIGGERS_EMOTION·MOTIVATED_BY·CHANGES_STATE·关系 六类边）。
图谱是这份数据的投影，随取随算，删掉不丢任何东西。

为什么不再是嵌入式 KuzuDB：
  1. 同一份事实存了两处，而两处之间没有对账 —— 结果是那句写错的 Cypher
     （``CREATE TABLE`` 而非 ``CREATE NODE TABLE``）让整条写入链停摆了很久，
     盘上只剩一个 7MB 的旧 schema 库，读端照常返回"成功 + 空图"。
  2. 规模不需要图库。一本 400 章的书约 3-4 千事件节点、1-2 万条边，
     这里的查询全是"某一章的邻域"和"按重要性取前 N"，字典遍历毫秒级。
  3. 嵌入式图库带文件写锁：应用后端在跑的时候，任何第二个进程
     （重建脚本、诊断脚本、测试）都打不开它。

缓存策略与 ``ChapterIndex`` 同构：以 l1_index 目录下各文件的
``(name, size, mtime_ns)`` 指纹为键，指纹一致就复用现算结果。
"""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import parse_id
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

# L1 边的 label → 因果类别。ENABLES/REQUIRES 是物理因果，
# TRIGGERS_EMOTION/MOTIVATED_BY 是心理动机（叙事上同样是"因为…所以…"）
_PHYSICAL_CAUSALITY = frozenset({"ENABLES", "REQUIRES"})
_PSYCHOLOGICAL_CAUSALITY = frozenset({"TRIGGERS_EMOTION", "MOTIVATED_BY"})


@dataclass(frozen=True)
class EventNode:
    """一章里的一个事件。seq 是该章 events 数组里的位置（叙述顺序，现算不落盘）"""
    event_id: str
    chapter_no: int
    seq: int
    summary: str
    event_type: str        # Setup / Climax / Resolution
    importance: int


@dataclass(frozen=True)
class EntityNode:
    """人物 / 组织 / 地点 / 物品 / 概念：图谱里除事件外的全部实体"""
    name: str
    label: str             # Person / Organization / Location / Item / Concept
    description: str


@dataclass(frozen=True)
class Participation:
    person: str
    event_id: str


@dataclass(frozen=True)
class CausalLink:
    from_id: str
    to_id: str
    relation: str          # ENABLES / REQUIRES / TRIGGERS_EMOTION / MOTIVATED_BY
    kind: str              # physical / psychological
    description: str


@dataclass(frozen=True)
class RelationshipEdge:
    source: str
    target: str
    relation_type: str     # 中文关系名，如"冲突"/"师徒"
    sentiment: float       # -1 .. 1
    chapter_no: int
    origin: str            # "l1"（提取） / "user"（圣经里手填）


@dataclass(frozen=True)
class StateChange:
    entity: str
    attribute: str         # 心理状态 / 身份认知 / 能力 …
    value: str
    old_value: str
    chapter_no: int


@dataclass(frozen=True)
class Projection:
    """一部作品的图谱投影（不可变）"""
    events: Tuple[EventNode, ...]
    entities: Tuple[EntityNode, ...]
    participations: Tuple[Participation, ...]
    causalities: Tuple[CausalLink, ...]
    relationships: Tuple[RelationshipEdge, ...]
    states: Tuple[StateChange, ...]
    chapters: Tuple[int, ...]

    def events_by_chapter(self) -> Dict[int, List[EventNode]]:
        grouped: Dict[int, List[EventNode]] = {}
        for e in self.events:
            grouped.setdefault(e.chapter_no, []).append(e)
        for bucket in grouped.values():
            bucket.sort(key=lambda e: e.seq)
        return grouped

    def person_names(self) -> List[str]:
        return [n.name for n in self.entities if n.label == "Person"]


# ==================== 构建 ====================

def _l1_files(project_path: Path) -> List[Path]:
    index_dir = StorageConfig.get_l1_index_dir(project_path, create=False)
    if not index_dir.exists():
        return []
    return sorted(index_dir.glob("chapter_*.json"))


def _fingerprint(files: List[Path]) -> Tuple[Tuple[str, int, int], ...]:
    """投影缓存的键：文件名 + 大小 + 修改时间，与 ChapterIndex 同一套路。
    不比对内容哈希是因为便宜 —— 提取器重写 L1 一定动 mtime。"""
    stamp = []
    for f in files:
        try:
            st = f.stat()
            stamp.append((f.name, st.st_size, st.st_mtime_ns))
        except OSError:
            continue
    return tuple(stamp)


def _entity_name(node: dict) -> str:
    props = node.get("properties") or {}
    return str(props.get("name") or node.get("id") or "").strip()


def _as_name(ref: str) -> str:
    """关系边的端点：ESMGraphBuilder 写的是实体名本身，这里只做清洗"""
    return (ref or "").strip()


def _build(units: List[Tuple[int, dict]]) -> Projection:
    events: List[EventNode] = []
    entity_map: Dict[str, EntityNode] = {}
    participations: List[Participation] = []
    causalities: List[CausalLink] = []
    relationships: List[RelationshipEdge] = []
    states: List[StateChange] = []
    state_nodes: Dict[str, StateChange] = {}   # state 节点 id → 变更（供 CHANGES_STATE 边取用）
    chapters: List[int] = []

    for chapter_no, unit in units:
        if chapter_no not in chapters:
            chapters.append(chapter_no)
        graph = unit.get("graph_data") or {}

        seq = 0
        for node in graph.get("nodes") or []:
            label = str(node.get("label") or "")
            props = node.get("properties") or {}
            node_id = str(node.get("id") or "")

            if label == "Event":
                summary = str(props.get("summary") or "").strip()
                if not summary:
                    continue
                importance = props.get("importance")
                events.append(
                    EventNode(
                        event_id=node_id,
                        chapter_no=chapter_no,
                        seq=seq,
                        summary=summary,
                        event_type=str(props.get("type") or ""),
                        importance=importance if isinstance(importance, int) else 5,
                    )
                )
                seq += 1
                for person in props.get("persons") or []:
                    name = str(person).strip()
                    if name:
                        participations.append(Participation(person=name, event_id=node_id))
                        entity_map.setdefault(name, EntityNode(name=name, label="Person", description=""))
            elif label == "State":
                change = StateChange(
                    entity=str(props.get("entity") or "").strip(),
                    attribute=str(props.get("attribute") or "").strip(),
                    value=str(props.get("value") or "").strip(),
                    old_value=str(props.get("old_value") or "").strip(),
                    chapter_no=chapter_no,
                )
                if change.entity and change.attribute:
                    state_nodes[node_id] = change
            elif node_id:
                name = _entity_name(node)
                if name:
                    description = str(props.get("description") or "").strip()
                    known = entity_map.get(name)
                    # 同一个实体在多章被描述过：留信息更多的那份
                    if known is None or len(description) > len(known.description):
                        entity_map[name] = EntityNode(name=name, label=label or "Entity", description=description)

        for edge in graph.get("edges") or []:
            props = edge.get("properties") or {}
            src, dst, label = str(edge.get("from") or ""), str(edge.get("to") or ""), str(edge.get("label") or "")
            if not src or not dst:
                continue

            if label in _PHYSICAL_CAUSALITY or label in _PSYCHOLOGICAL_CAUSALITY:
                causalities.append(
                    CausalLink(
                        from_id=src,
                        to_id=dst,
                        relation=label,
                        kind="physical" if label in _PHYSICAL_CAUSALITY else "psychological",
                        description=str(props.get("description") or ""),
                    )
                )
            elif props.get("type") == "relationship":
                source, target = _as_name(src), _as_name(dst)
                relation_type = str(props.get("relation_type") or label or "").strip()
                sentiment = props.get("sentiment")
                if source and target and source != target:
                    relationships.append(
                        RelationshipEdge(
                            source=source,
                            target=target,
                            relation_type=relation_type or "关系",
                            sentiment=sentiment if isinstance(sentiment, (int, float)) else 0.0,
                            chapter_no=chapter_no,
                            origin="l1",
                        )
                    )
            elif label == "CHANGES_STATE":
                change = state_nodes.get(dst)
                if change is not None:
                    states.append(change)

    chapters.sort()
    return Projection(
        events=tuple(events),
        entities=tuple(entity_map.values()),
        participations=tuple(participations),
        causalities=tuple(causalities),
        relationships=tuple(relationships),
        states=tuple(states),
        chapters=tuple(chapters),
    )


def build_projection(project_path: Path) -> Projection:
    """扫全部 L1 单元现算投影（不经缓存，测试与重建脚本用它）"""
    path = Path(project_path)
    units: List[Tuple[int, dict]] = []
    for f in _l1_files(path):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"⚠️ L1 文件读取失败，跳过: {f.name} ({e})")
            continue
        chapter_no = parse_id(data.get("unit_id", "")) if isinstance(data, dict) else None
        if chapter_no is None:
            logger.warning(f"⚠️ L1 单元缺少规范 unit_id，跳过: {f.name}")
            continue
        units.append((chapter_no, data))
    units.sort(key=lambda item: item[0])
    return _build(units)


# ==================== 带指纹的进程内缓存 ====================

# project_path → (指纹, 投影)
_cache: Dict[str, Tuple[Tuple, Projection]] = {}


def get_projection(project_path: Path) -> Projection:
    """取投影：L1 没动就直接用上一次现算的结果。"""
    path = Path(project_path)
    key = str(path)
    stamp = _fingerprint(_l1_files(path))

    cached = _cache.get(key)
    if cached is not None and cached[0] == stamp:
        return cached[1]

    projection = build_projection(path)
    _cache[key] = (stamp, projection)
    return projection


def clear_projection_cache(project_path: Optional[Path] = None) -> int:
    """丢掉缓存（测试隔离、或外部批量改动了 L1 文件时用）"""
    global _cache
    if project_path is None:
        n = len(_cache)
        _cache = {}
        return n
    return 1 if _cache.pop(str(project_path), None) is not None else 0


def merge_user_relationships(projection: Projection, extra: Tuple[RelationshipEdge, ...]) -> Projection:
    """把圣经里手填的角色关系并进投影。

    手填的优先：同一个有向对上已有手填边，就不再放提取边 —— 用户说过"他们是师徒"
    比提取器猜的"冲突"更该出现在图上。
    """
    if not extra:
        return projection
    user_pairs = {(e.source, e.target) for e in extra}
    kept = [e for e in projection.relationships if (e.source, e.target) not in user_pairs]
    return Projection(
        events=projection.events,
        entities=projection.entities,
        participations=projection.participations,
        causalities=projection.causalities,
        relationships=tuple(list(extra) + kept),
        states=projection.states,
        chapters=projection.chapters,
    )


def latest_states(projection: Projection, name: str) -> List[StateChange]:
    """某实体最新的每条状态线（同名属性只留章节号最大的那次）"""
    newest: Dict[str, StateChange] = {}
    for s in projection.states:
        if s.entity != name:
            continue
        current = newest.get(s.attribute)
        if current is None or s.chapter_no >= current.chapter_no:
            newest[s.attribute] = s
    return sorted(newest.values(), key=lambda s: (-s.chapter_no, s.attribute))


__all__ = [
    "Projection",
    "EventNode",
    "EntityNode",
    "Participation",
    "CausalLink",
    "RelationshipEdge",
    "StateChange",
    "build_projection",
    "get_projection",
    "clear_projection_cache",
    "merge_user_relationships",
    "latest_states",
]
