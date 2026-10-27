"""作者决策统计 —— 把"作者到底点了什么"算成一份可重算的投影。

**为什么要有这一层**（`docs/creation-scenarios.md` §6.1 末，登记至今的两条欠账）：
那份 MVP 排序的每一条判据（"静默错误 / 高频 / 滚雪球"）证据都来自**代码事实**，
没有一条来自真实作者的反馈。两个补救动作里，"记成事件"这一半散落在各处早已落盘
（版本快照的 `source`、被拒台账、`turn/voided`、`notice`、`nonchapter/write`），
**缺的是没人把它们读成一个数**。产物没有下家 = §6.11 诊断过的那个病，所以这里就是那个下家。

**形状上的三条纪律**：

· 这里**不新增任何存储**。四类原料全在盘上（见 `compute_author_decisions` 的读法清单），
  本模块只做一次读取 + 计数；换一个数重算，永远一致（律一）。
· 分类是派生量：事件里只存相对路径这个原始事实，"这是人设还是索引"在这里算。
  日后目录口径变了，改这一处判据即可，历史数据不用回填。
· 只读不许有副作用：读事件流走裸 JSONL 解析，**不走 `open_session_event_log`** ——
  那个入口会做崩溃修复，往事实源里补写合成事件。一次"看看统计"不该改动任何一条历史。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 撤回动作在事件流里的 reason 值（今天唯一的产地是"整体撤回这次任务"）。
ROLLBACK_REASON = "rollback"

#: 采纳一次的证据：`chapter_store.save_content(..., version_source="pre_accept")`
#: —— 一次采纳必存一版"AI 要改掉之前的原稿"。这条字符串的产地在 `api/endpoints/project.py`，
#: 由封条 `test_the_accepted_label_matches_the_endpoint` 钉住两处同源（§八 那类"同名不同义"
#: 就是这么长出来的）。
ACCEPT_SOURCE = "pre_accept"


# ═══════════════════════════════════════════════
# 分类判据（派生量的唯一产地）
# ═══════════════════════════════════════════════

@dataclass(frozen=True)
class WriteRoots:
    """非章节写入的落点分类所用的目录前缀（相对作品根，posix 风格）。"""

    bible: str = ".novelai/world_bible"
    creation: str = ".novelai/creation"
    indexes: str = ".novelai/indexes"
    storage: str = ".novelai"
    chapters: str = "chapters"


def write_roots(project_path: Union[str, Path]) -> WriteRoots:
    """目录前缀取自 `StorageConfig`，不在这张表里手写第二遍字符串。

    只取**相对作品根**的那一段：事件里存的就是相对路径，比相对路径才不用猜。
    一律 `create=False` —— 只想问"这个路径算哪一类"的读方不该把目录建出来
    （`StorageConfig` 里批过的那句"判定函数顺手 mkdir"，纯读路径同样中招）。
    """
    from app.services.summary.storage_config import StorageConfig

    root = Path(project_path)

    def rel(path: Path) -> str:
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()

    return WriteRoots(
        bible=rel(StorageConfig.get_world_bible_dir(root, create=False)),
        creation=rel(StorageConfig.get_creation_dir(root, create=False)),
        indexes=rel(StorageConfig.get_indexes_dir(root, create=False)),
        storage=rel(StorageConfig.get_project_storage_dir(root, create=False)),
        chapters="chapters",
    )


BUCKETS: Tuple[Tuple[str, str], ...] = (
    ("outline", "大纲"),
    ("bible", "人设与设定"),
    ("index", "派生索引"),
    ("ledger", "记账与事件流"),
    ("manuscript", "章节正文"),
    ("other", "其他"),
)
"""桶的名字与给人看的说法。`manuscript` 出现即说明分类漏了一类章节文件 ——
它宁可单独成桶也不并入"其他"，因为"AI 改了正文却没进闸门"是必须被看见的那种事。"""


def bucket_of(relative_path: str, roots: WriteRoots) -> str:
    """这一次非章节写入落在哪一类（判据只在这一处）。"""
    path = (relative_path or "").replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    path = path.lstrip("/")
    name = path.rsplit("/", 1)[-1]

    if path == roots.chapters or path.startswith(roots.chapters + "/"):
        return "manuscript"
    if path.startswith(roots.indexes + "/"):
        return "index"
    if path.startswith(roots.bible + "/") or path.startswith(roots.creation + "/"):
        # 大纲与人设都在 world_bible 里，靠文件名分家（`outline.json` 是大纲的权威位置）
        if "outline" in name:
            return "outline"
        return "bible"
    if path.startswith(roots.storage + "/") or path == roots.storage:
        return "ledger"
    return "other"


# ═══════════════════════════════════════════════
# 统计的形状
# ═══════════════════════════════════════════════


@dataclass(frozen=True)
class AuthorDecisions:
    sessions: int = 0
    turns: int = 0
    accepted: int = 0
    rejected_hunks: int = 0
    rejection_actions: int = 0
    rollbacks: int = 0
    voided_turns: int = 0
    nonchapter_writes: int = 0
    writes_by_bucket: Dict[str, int] = field(default_factory=dict)
    writes_by_tool: Dict[str, int] = field(default_factory=dict)
    notices_by_kind: Dict[str, int] = field(default_factory=dict)
    unreadable: Tuple[str, ...] = ()
    """读不出的那几块（"版本历史"…）。非空时上面的数只算到了能读到的部分。"""

    @property
    def decided(self) -> int:
        """作者真的做过决定的次数：采纳 + 拒绝。分母没有它，"拒绝率"就无从谈起。"""
        return self.accepted + self.rejected_hunks

    @property
    def rejection_rate(self) -> Optional[float]:
        if not self.decided:
            return None  # 一次都没决定过 —— 说"拒绝率 0%"是把没数据当结论
        return self.rejected_hunks / self.decided

    def bucket_lines(self) -> List[Tuple[str, int]]:
        """按数量降序摊开（读的人第一眼该看到最常被改的那一类）。"""
        labels = dict(BUCKETS)
        return sorted(
            ((labels.get(k, k), v) for k, v in self.writes_by_bucket.items()),
            key=lambda kv: (-kv[1], kv[0]),
        )


# ═══════════════════════════════════════════════
# 纯判据（喂数据就能算，测试钉这一层）
# ═══════════════════════════════════════════════


def count_events(events: Iterable[Dict]) -> Dict[str, object]:
    """一条会话的事件清单 → 轮数 / 撤回 / 作废 / notice 主题 / 非章节写入清单。

    只认 `EventType` 那几个名字，不猜别的；坏的一条（缺 type）跳过而不是整份失声。
    """
    turns = 0
    rollbacks = 0
    voided = 0
    notices: Dict[str, int] = {}
    writes: List[Tuple[str, str, str]] = []
    for event in events:
        etype = event.get("type")
        data = event.get("data") or {}
        if etype == "turn/start":
            turns += 1
        elif etype == "turn/voided":
            voided += 1
            if data.get("reason") == ROLLBACK_REASON:
                rollbacks += 1
        elif etype == "notice":
            kind = str(data.get("kind") or "info")
            notices[kind] = notices.get(kind, 0) + 1
        elif etype == "nonchapter/write":
            writes.append(
                (str(data.get("path") or ""), str(data.get("tool") or ""), str(data.get("operation") or ""))
            )
    return {
        "turns": turns,
        "rollbacks": rollbacks,
        "voided": voided,
        "notices": notices,
        "writes": writes,
    }


def merge_counts(targets: Dict[str, int], incoming: Iterable[Tuple[str, int]]) -> Dict[str, int]:
    """把一处处的计数并进同一张表（返回新表，不改入参 —— 投影不许被就地写坏）。"""
    merged = dict(targets)
    for key, value in incoming:
        merged[key] = merged.get(key, 0) + value
    return merged


def compute_decisions_from_facts(
    *,
    events_by_session: Dict[str, Sequence[Dict]],
    version_records: Iterable[Dict],
    rejected_records: Iterable[Sequence[object]],
    roots: WriteRoots,
) -> AuthorDecisions:
    """三类原料 → 一份统计。纯函数：幂等、与读盘顺序无关、不落盘。

    · `events_by_session`：每条会话的事件清单（原始 dict，按落盘顺序即可）；
    · `version_records`：全书所有版本元数据（含 `source`）；
    · `rejected_records`：每份被拒记录里的 hunk 清单。
    """
    turns = rollbacks = voided = 0
    notices: Dict[str, int] = {}
    writes: List[Tuple[str, str, str]] = []
    for session in sorted(events_by_session):
        counted = count_events(events_by_session[session])
        turns += int(counted["turns"])
        rollbacks += int(counted["rollbacks"])
        voided += int(counted["voided"])
        notices = merge_counts(notices, counted["notices"].items())
        writes.extend(counted["writes"])

    by_bucket: Dict[str, int] = {}
    by_tool: Dict[str, int] = {}
    for path, tool, _operation in writes:
        by_bucket = merge_counts(by_bucket, [(bucket_of(path, roots), 1)])
        by_tool = merge_counts(by_tool, [(tool or "unknown", 1)])

    accepted = sum(1 for meta in version_records if meta.get("source") == ACCEPT_SOURCE)
    rejected_hunks = sum(len(list(hunks)) for hunks in rejected_records)

    return AuthorDecisions(
        sessions=len(events_by_session),
        turns=turns,
        accepted=accepted,
        rejected_hunks=rejected_hunks,
        rejection_actions=sum(1 for hunks in rejected_records if len(list(hunks))),
        rollbacks=rollbacks,
        voided_turns=voided,
        nonchapter_writes=len(writes),
        writes_by_bucket=by_bucket,
        writes_by_tool=by_tool,
        notices_by_kind=notices,
    )


# ═══════════════════════════════════════════════
# 读盘（唯一入口）
# ═══════════════════════════════════════════════


def _read_jsonl(path: Path) -> List[Dict]:
    """只读一条事件流。坏行跳过，且**绝不修复**（修复会往事实源补写合成事件）。"""
    events: List[Dict] = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    events.append(parsed)
    except OSError as e:
        logger.debug(f"事件流读不出（跳过这一条会话）: {path.name}, {e}")
    return events


def session_events(project_path: Path) -> Dict[str, List[Dict]]:
    """跨**全部**会话读事件流（会话名 → 事件清单）。统计层唯一的一处。

    为什么它公开：装载读数（`craft_loading.py`）读的是同一份原料，而 `.novelai/agent/events`
    这个目录路径在本仓已经被四处各自拼过一遍（`project_context` / `ws_agent_sessions` /
    `event_log` / 这里）。统计层再拼一次就是第五处 —— 目录口径改了，前五处里必有一处漏。
    """
    from app.services.summary.storage_config import StorageConfig

    events_dir = StorageConfig.get_project_storage_dir(project_path, create=False) / "agent" / "events"
    if not events_dir.exists():
        return {}
    return {p.stem: _read_jsonl(p) for p in sorted(events_dir.glob("*.jsonl"))}


def _version_records(project_path: Path) -> List[Dict]:
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.summary.l1_coverage import list_chapter_files
    from app.services.summary.storage_config import StorageConfig

    # 从没存过版本的作品，那个目录就不存在；先问一句再构造 ——
    # 管理器一实例化就会把目录建出来，而"看一眼统计"不该在作品里留下任何新东西。
    if not StorageConfig.get_chapter_versions_dir(project_path, create=False).is_dir():
        return []

    manager = ChapterVersionManager(project_path)
    records: List[Dict] = []
    for chapter in list_chapter_files(project_path):
        records.extend(manager.list_versions(chapter["id"]))
    return records


def _rejected_records(project_path: Path) -> List[List]:
    from app.services.chapter.chapter_proposal import ChapterProposalStore
    from app.services.summary.l1_coverage import list_chapter_files

    store = ChapterProposalStore(project_path)
    return [list(store.list_rejected(chapter["chapter_no"])) for chapter in list_chapter_files(project_path)]


def compute_author_decisions(project_path: Union[str, Path, None]) -> AuthorDecisions:
    """整部作品的作者决策统计（现算，不落盘）。

    读不出来的那一块**申报**而不是静默当 0：一份坏章节清单会让"采纳次数"变成 0，
    而 0 与"没读到"是两个事实 —— 后者才让人知道上面那份数不能拿去下结论。
    """
    if not project_path:
        return AuthorDecisions()
    path = Path(project_path)

    from app.services.summary.storage_config import StorageConfig

    # 连 `.novelai` 都还没有的作品，四类原料必然全空。先问这一句再往下读：
    # 下游几个读方（章节清单、提案台账）会顺手把这个目录建出来，而"看一眼统计"
    # 不该在作者的作品里留下任何新东西 —— 一次读取留下的东西，下次就说不清是谁写的。
    if not StorageConfig.get_project_storage_dir(path, create=False).is_dir():
        return AuthorDecisions()

    unreadable: List[str] = []

    def _read(label: str, reader: Callable[[], Any], empty: Any) -> Any:
        try:
            return reader()
        except Exception as e:
            logger.warning(f"⚠️ 作者决策统计读不出{label}: {e}")
            unreadable.append(label)
            return empty

    events = _read("事件流", lambda: session_events(path), {})
    versions = _read("版本历史", lambda: _version_records(path), [])
    rejections = _read("被拒台账", lambda: _rejected_records(path), [])

    stats = compute_decisions_from_facts(
        events_by_session=events,
        version_records=versions,
        rejected_records=rejections,
        roots=write_roots(path),
    )
    return replace(stats, unreadable=tuple(unreadable))


# ═══════════════════════════════════════════════
# 读数（给人看的那一份；数字仍只在上面那一层算）
# ═══════════════════════════════════════════════


def decisions_to_text(stats: AuthorDecisions) -> str:
    """一份统计 → 几行读数。空统计也是一句实话，不是空白。"""
    lines = [f"作者决策（{stats.sessions} 条会话 / {stats.turns} 轮）"]
    rate = "—" if stats.rejection_rate is None else f"{stats.rejection_rate * 100:.0f}%"
    lines.append(
        f"  采纳 {stats.accepted} 次 / 拒绝 {stats.rejected_hunks} 处"
        f"（{stats.rejection_actions} 次动作）→ 拒绝率 {rate}"
    )
    lines.append(f"  整体撤回 {stats.rollbacks} 次（作废 {stats.voided_turns} 轮）")

    if stats.nonchapter_writes:
        buckets = " / ".join(f"{label} {n}" for label, n in stats.bucket_lines())
        lines.append(f"  AI 写非章节文件 {stats.nonchapter_writes} 次：{buckets}")
    else:
        lines.append("  AI 写非章节文件 0 次")

    if stats.notices_by_kind:
        kinds = " / ".join(
            f"{kind} {n}" for kind, n in sorted(stats.notices_by_kind.items(), key=lambda kv: (-kv[1], kv[0]))
        )
        lines.append(f"  系统播报：{kinds}")
    if stats.unreadable:
        # 申报而不是静默补 0：上面那些数只算到了能读到的部分。
        lines.append(f"  ⚠️ 读不出：{'、'.join(stats.unreadable)}（上面的数只到能读的部分）")
    return "\n".join(lines)
