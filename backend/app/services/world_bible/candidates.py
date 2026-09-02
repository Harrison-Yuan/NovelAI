"""
圣经候选（candidate）聚合与采纳

L1 索引是**派生缓存**，世界圣经是**用户资产**。两者之间不做"同步"
（sync 的语义是覆盖，会把手填内容冲掉），只做一件事：
从 L1 现算一批候选条目，由用户逐条**采纳**或**忽略**。

三条不变量：
  N1 派生永不覆盖手填 —— 采纳只新建条目；圣经里已有同名条目时只补出处章节。
  N2 候选不落盘 —— 每次都从 l1_index 现算；圣经目录里只存已采纳条目 + 忽略名单。
  N3 每条候选都带 origin_chapters（不可变 chapter_no），面板的"提及章节"就是它。

候选与圣经的对应关系（一个 kind 一个明确来源，不混用）：
    characters    ← story_state.characters    {name, status, aliases}
    concepts      ← tree_data.concepts        {name, category, description, importance}
    conflicts     ← tree_data.conflicts       {type, desc, participants, status}
    foreshadowing ← story_state.foreshadowing {description, status}

story_state 的 locations / items / organizations 与 tree_data.open_loops 不进候选：
前者是"谁在哪、什么东西在谁手上"的状态跟踪，后者是章内悬念，都不是世界观设定；
塞进设定面板只会与 concepts 产生重复条目（实测"神序"既是组织也是设定概念）。
"""

import hashlib
import json
import uuid
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import parse_id
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    Character,
    Concept,
    Conflict,
    ConflictParticipant,
    ConflictStatus,
    ConflictType,
    DataSource,
    Foreshadowing,
    ForeshadowingStatus,
)

logger = get_logger(__name__)

KINDS = ("characters", "concepts", "conflicts", "foreshadowing")

# 忽略名单文件：候选不落盘（N2），但"用户说过不要"是用户意图，必须记住
_IGNORED_FILE = "candidates_ignored.json"


# ==================== 模型 ====================

class BibleCandidate(BaseModel):
    """一条来自 L1 的圣经候选。kind 不适用的字段留空，前端按 kind 取用。"""
    kind: str = Field(..., description=f"候选类型：{'/'.join(KINDS)}")
    key: str = Field(..., description="稳定身份（kind + 标题哈希），用于忽略/撤销")
    name: str = Field(..., description="条目标题")
    description: str = Field(default="", description="建议写入圣经的描述")
    origin_chapters: List[int] = Field(default_factory=list, description="出处章节")
    aliases: List[str] = Field(default_factory=list, description="别名（角色）")
    category: Optional[str] = Field(default=None, description="分类（设定）")
    importance: Optional[int] = Field(default=None, description="重要性 1-10（设定/矛盾/伏笔）")
    participants: List[str] = Field(default_factory=list, description="参与方（矛盾）")
    l1_type: Optional[str] = Field(default=None, description="L1 原始类型（矛盾）")
    l1_status: Optional[str] = Field(default=None, description="L1 原始状态（矛盾/伏笔）")
    adopted: bool = Field(default=False, description="圣经里是否已有同名条目")


class AdoptResult(BaseModel):
    """一次采纳的结果"""
    created: List[str] = Field(default_factory=list, description="新建的条目名")
    merged: List[str] = Field(default_factory=list, description="已存在，只补了出处章节")
    missing: List[str] = Field(default_factory=list, description="候选已不存在（索引变了）")


# ==================== L1 读取 ====================

def _norm(text: str) -> str:
    """归一化匹配键：去空白 + 大小写折叠"""
    return "".join((text or "").split()).casefold()


def _key(kind: str, name: str) -> str:
    digest = hashlib.sha1(_norm(name).encode("utf-8")).hexdigest()[:12]
    return f"{kind}:{digest}"


def _clean(text: str, limit: int = 200) -> str:
    text = (text or "").strip()
    if not isinstance(text, str):
        return ""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _clamp(value: object, low: int = 1, high: int = 10) -> Optional[int]:
    return value if isinstance(value, int) and low <= value <= high else None


def _load_units(project_path: Path) -> List[dict]:
    """读取全部 L1 单元，按章节号升序。缺规范 unit_id 的跳过（不从文件名猜）。"""
    l1_dir = StorageConfig.get_l1_index_dir(project_path, create=False)
    if not l1_dir.exists():
        return []

    units: List[dict] = []
    for path in sorted(l1_dir.glob("chapter_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"⚠️ L1 文件读取失败，跳过: {path.name} ({e})")
            continue
        chapter_no = parse_id(data.get("unit_id", "")) if isinstance(data, dict) else None
        if chapter_no is None:
            logger.warning(f"⚠️ L1 单元缺少规范 unit_id，跳过: {path.name}")
            continue
        data["_chapter_no"] = chapter_no
        units.append(data)
    return units


# ==================== 聚合 ====================

class _Bucket:
    """同名候选的归并桶：出处章节累加，字段以最新一章为准，别名并集。"""

    def __init__(self, kind: str, name: str):
        self.kind = kind
        self.name = name
        self.chapters: set = set()
        self.fields: Dict[str, object] = {}
        self.aliases: set = set()

    def add(self, chapter_no: int, aliases: Optional[List[str]] = None, **fields) -> None:
        self.chapters.add(chapter_no)
        if aliases:
            self.aliases.update(a for a in aliases if a and _norm(a) != _norm(self.name))
        for name, value in fields.items():
            if value in (None, "", [], {}, 0):
                continue
            self.fields[name] = value  # 后一章覆盖前一章：状态/描述取最新


def _aggregate(units: List[dict]) -> List[_Bucket]:
    buckets: "OrderedDict[tuple, _Bucket]" = OrderedDict()

    def bucket(kind: str, name: str) -> _Bucket:
        bkey = (kind, _norm(name))
        if bkey not in buckets:
            buckets[bkey] = _Bucket(kind, name)
        return buckets[bkey]

    for unit in units:
        no = unit["_chapter_no"]
        story = unit.get("story_state") or {}
        tree = unit.get("tree_data") or {}

        for raw in story.get("characters") or []:
            name = _clean(str(raw.get("name", "")), 50)
            if name:
                bucket("characters", name).add(
                    no,
                    aliases=[a for a in (raw.get("aliases") or []) if isinstance(a, str)],
                    description=_clean(str(raw.get("status", ""))),
                )

        for raw in story.get("foreshadowing") or []:
            text = _clean(str(raw.get("description", "")), 120)
            if text:
                bucket("foreshadowing", text).add(
                    no,
                    description=text,
                    l1_status=str(raw.get("status", "")),
                )

        for raw in tree.get("concepts") or []:
            name = _clean(str(raw.get("name", "")), 50)
            if name:
                bucket("concepts", name).add(
                    no,
                    description=_clean(str(raw.get("description", ""))),
                    category=_clean(str(raw.get("category", "")), 30) or "其他",
                    importance=_clamp(raw.get("importance")),
                )

        for raw in tree.get("conflicts") or []:
            name = _clean(str(raw.get("desc", "")), 120)
            if name:
                bucket("conflicts", name).add(
                    no,
                    description=name,
                    l1_type=str(raw.get("type", "")),
                    l1_status=str(raw.get("status", "")),
                    participants=[p for p in (raw.get("participants") or []) if isinstance(p, str)],
                )

    return list(buckets.values())


def _str_list(value: object) -> List[str]:
    return [v for v in (value or []) if isinstance(v, str)] if isinstance(value, list) else []


def collect_candidates(project_path: Path, kind: Optional[str] = None) -> List[BibleCandidate]:
    """从 L1 现算候选（N2：不落盘），出处章节多的排前面，过滤已忽略的。"""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"未知候选类型: {kind}")

    path = Path(project_path)
    ignored = set(load_ignored(path))
    existing = _existing_names(path)

    candidates: List[BibleCandidate] = []
    for b in _aggregate(_load_units(path)):
        if kind and b.kind != kind:
            continue
        key = _key(b.kind, b.name)
        if key in ignored:
            continue
        candidates.append(
            BibleCandidate(
                kind=b.kind,
                key=key,
                name=b.name,
                description=str(b.fields.get("description") or ""),
                origin_chapters=sorted(b.chapters),
                aliases=sorted(b.aliases),
                category=b.fields.get("category"),
                importance=_clamp(b.fields.get("importance")),
                participants=_str_list(b.fields.get("participants")),
                l1_type=b.fields.get("l1_type") or None,
                l1_status=b.fields.get("l1_status") or None,
                adopted=_norm(b.name) in existing.get(b.kind, set()),
            )
        )

    candidates.sort(key=lambda c: (-len(c.origin_chapters), c.kind, c.name))
    return candidates


def _existing_names(project_path: Path) -> Dict[str, set]:
    """圣经已有条目的名字集合（按 kind）：用于标记已采纳，以及 N1 判定。"""
    wb = WorldBibleManager.get_instance(project_path)
    return {
        "characters": {_norm(c.name) for c in wb.characters.characters},
        "concepts": {_norm(c.name) for c in wb.worldbuilding.concepts},
        "conflicts": {_norm(c.name) for c in wb.conflicts.conflicts},
        "foreshadowing": {_norm(f.title) for f in wb.foreshadowing.foreshadowing},
    }


# ==================== 忽略名单 ====================

def _ignored_path(project_path: Path) -> Path:
    return WorldBibleManager.get_instance(project_path).storage.wb_dir / _IGNORED_FILE


def load_ignored(project_path: Path) -> List[str]:
    path = _ignored_path(project_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.warning(f"⚠️ 候选忽略名单读取失败，按空处理: {e}")
        return []
    return [k for k in (data.get("keys") or []) if isinstance(k, str)]


def _save_ignored(project_path: Path, keys: List[str]) -> None:
    _ignored_path(project_path).write_text(
        json.dumps({"keys": keys}, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def ignore_candidates(project_path: Path, keys: List[str]) -> int:
    """把候选加入忽略名单，返回新增条数。"""
    current = load_ignored(project_path)
    merged = list(OrderedDict.fromkeys(current + list(keys)))
    _save_ignored(project_path, merged)
    return len(merged) - len(current)


def restore_candidates(project_path: Path, keys: List[str]) -> int:
    """撤销忽略，返回移除条数。"""
    current = load_ignored(project_path)
    dropped = set(keys)
    kept = [k for k in current if k not in dropped]
    removed = len(current) - len(kept)
    if removed:
        _save_ignored(project_path, kept)
    return removed


# ==================== 采纳：候选 → 圣经条目 ====================

_CONFLICT_TYPES = {
    "interpersonal": ConflictType.PERSON_VS_PERSON,
    "person_vs_person": ConflictType.PERSON_VS_PERSON,
    "social": ConflictType.PERSON_VS_SOCIETY,
    "person_vs_society": ConflictType.PERSON_VS_SOCIETY,
    "environmental": ConflictType.PERSON_VS_NATURE,
    "nature": ConflictType.PERSON_VS_NATURE,
    "person_vs_nature": ConflictType.PERSON_VS_NATURE,
    "internal": ConflictType.PERSON_VS_SELF,
    "person_vs_self": ConflictType.PERSON_VS_SELF,
}

_CONFLICT_STATUS = {
    "active": ConflictStatus.ONGOING,
    "ongoing": ConflictStatus.ONGOING,
    "escalating": ConflictStatus.ESCALATING,
    "resolving": ConflictStatus.RESOLVING,
    "resolved": ConflictStatus.RESOLVED,
    "closed": ConflictStatus.RESOLVED,
}

_HOOK_STATUS = {
    "resolved": ForeshadowingStatus.RESOLVED,
    "abandoned": ForeshadowingStatus.ABANDONED,
}


def _to_character(cand: BibleCandidate) -> Character:
    now = datetime.now()
    chapters = sorted(cand.origin_chapters)
    return Character(
        id=f"char_{uuid.uuid4().hex[:8]}",
        name=cand.name,
        aliases=list(cand.aliases),
        description=cand.description or None,
        current_state={"status": "active", "last_appearance": chapters[-1] if chapters else None},
        created_at=now,
        updated_at=now,
        source=DataSource.L1_EXTRACTED,
        origin_chapters=chapters,
    )


def _to_concept(cand: BibleCandidate) -> Concept:
    return Concept(
        id=uuid.uuid4().hex[:6],
        name=cand.name,
        category=cand.category or "其他",
        description=cand.description,
        importance=cand.importance or 5,
        source=DataSource.L1_EXTRACTED,
        origin_chapters=sorted(cand.origin_chapters),
    )


def _to_conflict(cand: BibleCandidate) -> Conflict:
    return Conflict(
        id=f"conflict_{uuid.uuid4().hex[:8]}",
        name=cand.name,
        type=_CONFLICT_TYPES.get(_norm(cand.l1_type or ""), ConflictType.EXTERNAL),
        description=cand.description,
        participants=[ConflictParticipant(entity=p, role="") for p in cand.participants],
        status=_CONFLICT_STATUS.get(_norm(cand.l1_status or ""), ConflictStatus.PLANNING),
        intensity=cand.importance or 5,
        source=DataSource.L1_EXTRACTED,
        origin_chapters=sorted(cand.origin_chapters),
    )


def _to_foreshadowing(cand: BibleCandidate) -> Foreshadowing:
    chapters = sorted(cand.origin_chapters)
    return Foreshadowing(
        id=f"hook_{uuid.uuid4().hex[:8]}",
        title=cand.name,
        description=cand.description,
        planted_at=chapters[0] if chapters else 1,
        status=_HOOK_STATUS.get(_norm(cand.l1_status or ""), ForeshadowingStatus.ACTIVE),
        importance=cand.importance or 5,
        source=DataSource.L1_EXTRACTED,
        origin_chapters=chapters,
    )


_BUILDERS = {
    "characters": _to_character,
    "concepts": _to_concept,
    "conflicts": _to_conflict,
    "foreshadowing": _to_foreshadowing,
}

# kind → (世界圣经模块名, 集合属性名, 名字字段)
_TARGETS = {
    "characters": ("characters", "characters", "name"),
    "concepts": ("worldbuilding", "concepts", "name"),
    "conflicts": ("conflicts", "conflicts", "name"),
    "foreshadowing": ("foreshadowing", "foreshadowing", "title"),
}


def _union_chapters(entry, chapters: List[int]) -> bool:
    """只补出处章节，其它字段一个都不碰（N1）。返回是否真的补到了。"""
    known = set(entry.origin_chapters)
    if set(chapters) <= known:
        return False
    entry.origin_chapters = sorted(known | set(chapters))
    return True


def adopt_candidates(project_path: Path, kind: str, keys: List[str]) -> AdoptResult:
    """采纳候选：写入圣经。命中同名条目只补出处，绝不覆盖手填内容。"""
    if kind not in KINDS:
        raise ValueError(f"未知候选类型: {kind}")

    available = {c.key: c for c in collect_candidates(project_path, kind=kind)}
    wb = WorldBibleManager.get_instance(project_path)
    module, attr, name_field = _TARGETS[kind]
    entries = getattr(getattr(wb, module), attr)

    result = AdoptResult()
    touched = False
    for key in keys:
        cand = available.get(key)
        if cand is None:
            result.missing.append(key)
            continue
        twin = next(
            (e for e in entries if _norm(getattr(e, name_field)) == _norm(cand.name)), None
        )
        if twin is not None:
            touched |= _union_chapters(twin, cand.origin_chapters)
            result.merged.append(cand.name)
            continue
        entries.append(_BUILDERS[kind](cand))
        touched = True
        result.created.append(cand.name)

    if touched:
        wb.save_module(module)
        if module == "worldbuilding":
            _regenerate_worldbuilding_md(wb)
    return result


def _regenerate_worldbuilding_md(wb) -> None:
    """设定变更后刷新 worldbuilding.md 视图（与 /api/settings 的写入路径同一套）。"""
    from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown

    generate_worldbuilding_markdown(
        [
            {
                "id": c.id,
                "name": c.name,
                "category": c.category,
                "description": c.description,
                "importance": c.importance,
                "source_chapters": c.origin_chapters,
            }
            for c in wb.worldbuilding.concepts
        ],
        wb.project_path,
    )


__all__ = [
    "KINDS",
    "BibleCandidate",
    "AdoptResult",
    "collect_candidates",
    "adopt_candidates",
    "ignore_candidates",
    "restore_candidates",
    "load_ignored",
]
