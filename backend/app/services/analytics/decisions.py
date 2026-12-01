"""作者决策统计 —— 把"作者到底点了什么"算成一份可重算的投影。

**为什么要有这一层**（`docs/creation-scenarios.md` §6.1 末，登记至今的两条欠账）：
那份 MVP 排序的每一条判据（"静默错误 / 高频 / 滚雪球"）证据都来自**代码事实**，
没有一条来自真实作者的反馈。两个补救动作里，"记成事件"这一半散落在各处早已落盘
（改动账本的三类记录 `prop_` / `rej_` / `inv_`、`turn/voided`、`notice`、
`nonchapter/write`），**缺的是没人把它们读成一个数**。产物没有下家 = §6.11 诊断过的
那个病，所以这里就是那个下家。

**形状上的三条纪律**：

· 这里**不新增任何存储**。四类原料全在盘上（见 `compute_author_decisions` 的读法清单），
  本模块只做一次读取 + 计数；换一个数重算，永远一致（律一）。
· 分类是派生量：事件里只存相对路径这个原始事实，"这是人设还是索引"在这里算。
  日后目录口径变了，改这一处判据即可，历史数据不用回填。
· 只读不许有副作用：读事件流走裸 JSONL 解析，**不走 `open_session_event_log`** ——
  那个入口会做崩溃修复，往事实源里补写合成事件。一次"看看统计"不该改动任何一条历史。

## 2026-12-01：删掉了那个"拒绝率"，因为它数的是同一件事的两个面

原来这里有 `ACCEPT_SOURCE = "pre_accept"`，配一句"采纳 N 次 / 拒绝 M 处 → 拒绝率 X%"。
它已经是一句假话，而且是**两道债叠在一起**：

① **名字与含义在 2026-11-10 翻过面**。`pre_accept` 今天由
   `services/chapter/proposal_landing.py` 在作者点「退回」的那一刻写
   （它自己登记了这笔命名债），装的是"**退回之前**那一版"，不是"采纳之前那一版"。
   于是 `accepted` 数的是退回，`rejected_hunks` 数的也是退回 ——
   同一次退回动作在 `POST /chapter/proposals/apply` 里**同时**产生一条 `pre_accept`
   快照和一条 `rej_*.json`，`decided = accepted + rejected_hunks` 于是成了
   "动作数 + 处数"，一个分子分母不同单位的百分比。
② **真正的"采纳"今天没有产地**。新语义下 AI 改动照常落盘，作者点「收下」走
   `drop-hunk`：只销账、不写盘、**也不留任何痕迹**（`api/endpoints/project.py` 明写）。
   所以"作者收下了"与"作者还没看到"在盘上完全同形 —— 这个数不是"还没人去算"，
   是**算不出来**，直到有一条留痕为止。本模块不许把它印成一个 0%。

替代它的两档各有产地：退回（`rej_`，作者点过按钮）与**改掉原话**（`inv_`，
作者没点按钮但那一段已不再逐字躺在正文里）。`inv_` 这一族 2026-12-01 才补上，
补之前它连痕迹都没有 —— 摘账的那一步就是唯一的取证现场。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Sequence, Tuple, Union

from app.core.logging_config import get_logger
from app.services.chapter.chapter_proposal import (
    INVALIDATED_BEFORE,
    INVALIDATED_BY_WRITE,
    INVALIDATED_UNKNOWN,
)
from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES

logger = get_logger(__name__)

#: 撤回动作在事件流里的 reason 值（今天唯一的产地是"整体撤回这次任务"）。
ROLLBACK_REASON = "rollback"

#: 「这一处 AI 稿已不在现文里」的三档归因从产地引（`INVALIDATED_*`，见上面的 import），
#: 不在这里再抄一遍字面量 —— 把"AI 自己盖掉的"数成"作者改掉的"，就是拿系统自己的动作
#: 冒充作者的表态（三档各是什么、为什么必须有第三档，写在
#: `services/chapter/chapter_proposal.py` 那份常量注释里）。
#: ⚠️ 本模块不许再写 `"pre_accept"` 那个串：它是**退回**的快照名，不是采纳（见文件头）。
#: 封条：`test_the_analytics_layer_no_longer_reads_pre_accept_as_adoption`。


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


#: 作者 2026-10-30 的定形：「**人设与设定是两个概念**……**矛盾和伏笔各自维护，四格**」。
#: 原来那一桶 `bible`「人设与设定」把五份资产并成一格，于是"改掉一个人物"与"补了一条世界观"
#: 在作者看到的账上长得一模一样 —— 那是合并，不是分类。
#:
#: ⚠️ **四格的名字不许在这里再抄一遍中文**：逐格取自 `ASSET_LABELS`（对作者说话的名字
#: 只有一个产地，契约 40）。由封条 `test_the_asset_bucket_names_are_not_retyped_here` 钉住 ——
#: 在那一行写死中文字面量，判据当场红。
ASSET_BUCKETS: Tuple[Tuple[str, str], ...] = tuple(
    (module, ASSET_LABELS[module]) for module in ASSET_MODULES
)

#: 同一个目录里那些**不属于任何一格**的落点，各自留一格，不许冒充四格中的任何一格。
#: · `bible_manuscript`：那一层的 `.md`（0b 之后在作者资产射程内）。它常常同时讲人设与设定，
#:   替一份手稿判它是哪种内容属**内容判断**，不由路径判据替作者做。
#: · `bible_other`：`meta.json`、`candidates_ignored.json` 这类系统自己的账 —— 作者素材与系统账
#:   混在一格，"AI 动了你的设定"与"AI 记了一笔自己的账"就在这份统计里分不开了。
BIBLE_MANUSCRIPT = "bible_manuscript"
BIBLE_OTHER = "bible_other"

BUCKETS: Tuple[Tuple[str, str], ...] = ASSET_BUCKETS + (
    (BIBLE_MANUSCRIPT, "手稿（未分格）"),
    (BIBLE_OTHER, "圣经目录里的系统账"),
    ("index", "派生索引"),
    ("ledger", "记账与事件流"),
    ("manuscript", "章节正文"),
    ("other", "其他"),
)
"""桶的名字与给人看的说法。`manuscript` 出现即说明分类漏了一类章节文件 ——
它宁可单独成桶也不并入"其他"，因为"AI 改了正文却没进闸门"是必须被看见的那种事。
⚠️ 反过来这条同样成立：**判据返回的每一个键都必须在这张表里有个名字**，
否则 `bucket_lines()` 会把机器名直接印给作者看（`labels.get(k, k)` 那一步是兜底，不是许可）。"""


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
        # 2026-10-30 作者定形：五份资产**各自一格**（人设与设定是两个概念、矛盾与伏笔各自维护）。
        # 认的是**文件名等于模块名**那一份（`characters.json` 就是人物那一格），
        # 不是"名字里含不含 outline" —— 旧判据会把 `story_outline.md` 那份手稿领进「大纲」那一格。
        # ⚠️ 这里原先还写着"而它恰恰不是权威的那一份（`outline.json` 才是）"，2026-11-03 上午撤掉过
        # 那半句（当时现跑读到两份文件互指对方为权威，看着像一件**未裁**的事）；
        # **同日作者把它裁了**，原话：「**当然是json权威啊，md只是伴生产物。
        # md不是代码逻辑需要而是给人看的**」⇒ 那半句恢复，而且它现在既是事实也是裁定：
        # 大纲的真值只住 `outline.json`，`story_outline.md` 那一类 md 是给人看的伴生物。
        # ⚠️ 但这条裁定**没有把上面那半句"不冒领"变多余**，两件正交：
        # "谁权威"是**语义**问题（作者裁），"这次写入落在哪一格的账上"是**落点归属**问题（系统判）。
        # 就算 md 权威，`story_outline.md` 也**不许**被归进 `outline` 那一格 —— 它不是同一份文件的
        # 另一种后缀，它是另一样东西（与 0b 治的"同名不同后缀互相冒领"同一条病）。
        # 判据 `test_author_decisions.py::test_a_manuscript_never_borrows_an_asset_bucket` 钉住这一半，
        # 而"代码不许把 md 读回当输入"那一半由
        # `test_readiness.py::test_enumerating_manuscripts_never_reads_their_contents` 钉着。
        # （那句"以这份为准"仍是**模型自铸**的，全仓找不到产地，见 `readiness.py::read_manuscripts` 的考古。）
        stem = name.split(".", 1)[0]
        if stem in ASSET_MODULES:
            return stem
        if name.lower().endswith(".md"):
            return BIBLE_MANUSCRIPT
        return BIBLE_OTHER
    if path.startswith(roots.storage + "/") or path == roots.storage:
        return "ledger"
    return "other"


# ═══════════════════════════════════════════════
# 统计的形状
# ═══════════════════════════════════════════════


#: 失效记录的三档**恒有键**。为什么必须恒在（与 `craft_loading.outcome_totals` 同一条律）：
#: 缺一个键与那个键是 0 在 JSON 里会被读成同一件事，而这三档的下一步动作完全不同 ——
#: "作者改掉了原话"要问的是稿子合不合口味，"被本次写入盖掉"要问的是模型是不是在反复
#: 改写同一段，"无对照"要问的是留痕那条路有没有断。合成一个数就没法行动。
INVALIDATED_BUCKETS: Tuple[str, ...] = (
    INVALIDATED_BEFORE,
    INVALIDATED_BY_WRITE,
    INVALIDATED_UNKNOWN,
)

#: 念给人听的档位名（`""` 那一档不许念成"未知原因"就完事，要说清是**没拿到对照物**）。
INVALIDATED_LABELS = {
    INVALIDATED_BEFORE: "作者改掉原话",
    INVALIDATED_BY_WRITE: "被下一次 AI 写入盖掉",
    INVALIDATED_UNKNOWN: "无对照（判不出是谁盖的）",
}


def _empty_invalidated() -> Dict[str, int]:
    return {bucket: 0 for bucket in INVALIDATED_BUCKETS}


@dataclass(frozen=True)
class AuthorDecisions:
    sessions: int = 0
    turns: int = 0
    #: 作者**点了「退回」**的：处数与动作数（一次动作可以只退一处，也可以整份/整章一起退）。
    #: 原料是 `rej_*.json`。字段名 2026-12-01 从 `rejected_*` 改成 `reverted_*`：新语义下
    #: 那一下点的是"把这段换回原文"，不是"这条提案不存在"，与「收下」正好相反。
    reverted_hunks: int = 0
    revert_actions: int = 0
    #: AI 稿不再逐字躺在现文里的处数，按归因分三档（键恒在，见 `INVALIDATED_BUCKETS`）。
    #: `作者改掉原话` 那一档是这条读数的全部意义所在，但它仍**不等于**"作者否决了这一处"
    #: —— 他可能只是把它改成了别的话，也可能连带被别的退回抹掉（见下面那格）。
    invalidated: Dict[str, int] = field(default_factory=_empty_invalidated)
    #: `before_this_write` 档那些处的 AI 文字总字符数（量，不是处数）。
    #: 它只能在失效那一刻算出来，所以由 `inv_` 记录携带，这里只求和。
    edited_away_ai_chars: int = 0
    #: `before_this_write` 里，同一个 (提案, 处) 已另有一条 `rej_` 记录的那些 ——
    #: 那是**别的退回连带抹掉**的账，不是作者直接编辑掉了那一段。不许混进"改掉原话"。
    reverted_collateral: int = 0
    #: 还挂在账上、作者尚未处置的处数（"作者还没表态"那一档的分母）
    pending_hunks: int = 0
    rollbacks: int = 0
    voided_turns: int = 0
    nonchapter_writes: int = 0
    writes_by_bucket: Dict[str, int] = field(default_factory=dict)
    writes_by_tool: Dict[str, int] = field(default_factory=dict)
    notices_by_kind: Dict[str, int] = field(default_factory=dict)
    unreadable: Tuple[str, ...] = ()
    """读不出的那几块（"改动账本"…）。非空时上面的数只算到了能读到的部分。"""

    @property
    def edited_away(self) -> int:
        """作者**没点按钮**却改掉/删掉了 AI 那段文字的处数 —— AI 稿质量唯一那个硬读数。

        它是 `作者改掉原话` 那一档扣掉"退回连带"之后的净值。
        ⚠️ 它**不是**"作者否决率"：改动账本上"作者明确收下"与"作者还没看到"在盘上同形
        （`drop-hunk` 只销账、零留痕），所以这里没有分母可言 —— 拿 `pending_hunks` 当
        分母算一个百分比，就是把"还没人处置"读成"作者认了"。只能报处数与量。
        """
        return self.invalidated.get(INVALIDATED_BEFORE, 0) - self.reverted_collateral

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
    rejected_records: Iterable[Any],
    roots: WriteRoots,
    invalidated_records: Sequence[Any] = (),
    pending_hunks: int = 0,
) -> AuthorDecisions:
    """三类原料 → 一份统计。纯函数：幂等、与读盘顺序无关、不落盘。

    · `events_by_session`：每条会话的事件清单（原始 dict，按落盘顺序即可）；
    · `rejected_records`：每份 `rej_` 记录（`Proposal` 形状 —— 要的是它的 `id` 与逐处
      `Hunk.id`，那两样决定"退回连带"能不能对得上号）；
    · `invalidated_records`：每条 `inv_` 记录（`InvalidatedLanding`）；
    · `pending_hunks`：还挂在账上的处数。

    ⚠️ 这里**不再读版本快照**。原先读它只为了数 `pre_accept`，而那个来源名装的是
    "退回之前那一版" —— 同一次退回归根还在 `rej_` 里躺着（处数更全）。留着一份更粗的
    副本去数同一件事，就是给"采纳率"这样一个假百分比供原料。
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

    reverted_hunks = 0
    revert_actions = 0
    reverted_keys = set()
    for record in rejected_records:
        hunks = list(getattr(record, "hunks", ()) or ())
        if not hunks:
            continue
        revert_actions += 1
        reverted_hunks += len(hunks)
        rid = str(getattr(record, "id", "") or "")
        reverted_keys.update((rid, str(h.id)) for h in hunks)

    invalidated: Dict[str, int] = _empty_invalidated()
    collateral = 0
    edited_chars = 0
    for rec in invalidated_records:
        bucket = str(rec.invalidated_by)
        # 认不出的档位**不并进已知档**，另开一键（宁可让文案层念出一个陌生的键名，
        # 也不把一件没登记过的事算成一件登记过的事 —— 与 `craft_loading.unclassified_tools`
        # 同一取向：漏归档的读数比没有读数更难发现）
        invalidated = merge_counts(invalidated, [(bucket, 1)])
        if bucket != INVALIDATED_BEFORE:
            continue
        if (str(rec.proposal_id), str(rec.hunk_id)) in reverted_keys:
            collateral += 1
            continue
        edited_chars += int(rec.ai_chars or 0)

    return AuthorDecisions(
        sessions=len(events_by_session),
        turns=turns,
        reverted_hunks=reverted_hunks,
        revert_actions=revert_actions,
        invalidated=invalidated,
        edited_away_ai_chars=edited_chars,
        reverted_collateral=collateral,
        pending_hunks=pending_hunks,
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


def _ledger_records(project_path: Path) -> Tuple[List[Any], List[Any], int]:
    """改动账本的三类记录（被退回的 / 已失效的 / 还挂着待处置的处数）。

    三个读法都走**目录遍历**（`iter_rejected` / `iter_invalidated` / `list_all_pending`），
    不走章节清单。理由有两层：① 被删掉的章也可能还压着账，按索引遍历会让它们变成
    谁也数不清的幽灵；② 本模块原先正是按 `list_chapter_files` 遍历的 —— 一份坏章节
    清单会让"退回次数"静默变成 0，而 0 与"没读到"是两个事实（见
    `compute_author_decisions` 那段）。换成目录遍历之后，那条故障面整个没有了。
    """
    from app.services.chapter.chapter_proposal import ChapterProposalStore

    store = ChapterProposalStore(project_path)
    rejected = [rec for _no, recs in store.iter_rejected() for rec in recs]
    invalidated = [rec for _no, recs in store.iter_invalidated() for rec in recs]
    pending_hunks = sum(len(list(p.hunks)) for p in store.list_all_pending())
    return rejected, invalidated, pending_hunks


def compute_author_decisions(project_path: Union[str, Path, None]) -> AuthorDecisions:
    """整部作品的作者决策统计（现算，不落盘）。

    读不出来的那一块**申报**而不是静默当 0：账本读失败会让"退回处数"变成 0，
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
    rejected, invalidated, pending = _read("改动账本", lambda: _ledger_records(path), ((), (), 0))

    stats = compute_decisions_from_facts(
        events_by_session=events,
        rejected_records=list(rejected),
        invalidated_records=list(invalidated),
        pending_hunks=int(pending),
        roots=write_roots(path),
    )
    return replace(stats, unreadable=tuple(unreadable))


# ═══════════════════════════════════════════════
# 读数（给人看的那一份；数字仍只在上面那一层算）
# ═══════════════════════════════════════════════


#: `inv_` 留痕上线的那一天。**读数必须知道自己是哪天开始的**：早于这一天的失效
#: 一条记录都没有，那一档的 0 是"没数到"，不是"没发生过"。
#: （与 `craft_loading.first_reminder_ts` 同一族教训——那条把分母交给数据而不是提交日期，
#: 这里做不到：失效记录里没有别的时间戳可比，只能显式申报射程起点。）
INVALIDATED_SINCE = "2026-12-01"


def _invalidated_lines(stats: AuthorDecisions) -> List[str]:
    """AI 稿的三档下落，逐档打印（0 也打印）。

    为什么不省略 0 的档位：这三档各自回答一个不同的问题（稿子合不合口味 / 模型是不是
    在反复改写同一段 / 留痕那条路有没有断），省掉一格就等于替读的人决定它不重要。
    """
    lines: List[str] = []
    total = sum(stats.invalidated.values())
    if not total:
        lines.append(
            f"  AI 稿下落：一处都没失效（自 {INVALIDATED_SINCE} 起才留痕 —— "
            "此前的失效没有记录，这一格是**没数到**，不是**没发生过**）"
        )
        return lines
    lines.append(f"  AI 稿下落（{total} 处已不在现文里）：")
    for bucket in INVALIDATED_BUCKETS:
        count = stats.invalidated.get(bucket, 0)
        label = INVALIDATED_LABELS.get(bucket, f"未归档档位 {bucket!r}")
        lines.append(f"    {label}：{count} 处")
    extra = sorted(set(stats.invalidated) - set(INVALIDATED_BUCKETS))
    if extra:
        shown = "、".join(f"`{e}`" if e else "空串" for e in extra)
        lines.append(
            f"  ⚠️ 有 {len(extra)} 个归因没归档（{shown}）："
            "上面的分档**是漏的**，去 `chapter_proposal` 的 `INVALIDATED_*` 决定它算哪一档"
        )
    if stats.reverted_collateral:
        lines.append(
            f"    （其中 {stats.reverted_collateral} 处另有 `rej_` 记录，是**别的退回连带抹掉**的，"
            "不算作者直接编辑）"
        )
    lines.append(
        f"  作者没点按钮改掉的原话：{stats.edited_away} 处 / {stats.edited_away_ai_chars} 字"
    )
    return lines


def decisions_to_text(stats: AuthorDecisions) -> str:
    """一份统计 → 几行读数。空统计也是一句实话，不是空白。"""
    lines = [f"作者决策（{stats.sessions} 条会话 / {stats.turns} 轮）"]
    lines.append(
        f"  作者点「退回」：{stats.reverted_hunks} 处（{stats.revert_actions} 次动作）"
    )
    lines.extend(_invalidated_lines(stats))
    lines.append(
        # 「明确收下」这一档**永远算不出来**，所以这句话恒在。它是本读数唯一一处
        # 明知不填的格子：`drop-hunk` 只销账、不写盘、不留痕，于是"作者收下了"
        # 与"作者还没看到"在盘上同形。宁可念一句"算不出来"，也不许把它印成 0 或一个率
        # —— 那正是这里曾经错过的那次（旧文案把"退回快照"读成"采纳"，见文件头）。
        f"  作者明确收下：**算不出来**（`drop-hunk` 只销账、零留痕）；"
        f"还挂着 {stats.pending_hunks} 处未处置——那不等于作者认了，只是还没处置"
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
