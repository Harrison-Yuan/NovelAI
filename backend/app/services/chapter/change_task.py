"""改动任务（Change Task）—— 把「一轮 AI 任务」当作一个可整体撤回的单位。

## 为什么要有这一层

系统所有写操作的记账单位是**章**，作者心里的单位是**这次 AI 干的活**（"这三章路子不对，
全不要了"）。两者之间没有桥，于是"整体回退"这件事在今天只能一章一章手点，
而每章还得作者自己回忆"上一版长什么样、是不是 AI 覆盖的"。
P0a 已经给每一次写入打上了归属（哪条会话的第几轮），这一层是它的**唯一消费者**：
按归属把散落在各章的改动聚回一个任务，并给出可执行的撤回计划。

## 落点规则（判据写错就会静默丢稿的一处，见 docs/creation-scenarios.md §6.2）

版本快照存的是**这次写入要覆盖掉的那一版**（`chapter_store.save_content` 先 `_backup`
后写盘），不是写完之后的那一版。所以：

    撤回轮次 T = 恢复 min(version where 归属 == T) 的内容

不是"往回找第一个归属不等于 T 的版本"。用"A 写两次、B 写一次"的例子验算：
v1@A / v2@A / v3@B，撤回 A 时后者会命中 v3，而 v3 的内容正是"A 全部完成之后" ——
作者点了撤回、稿子一字未动、界面还回报成功。前者命中 v1 = A 动手之前。✅

## 唯一的分支判据：created

上面那条规则对**本任务新建的章**是错的：新建没有"被覆盖掉的上一版"，它压在盘上的
第一条快照 `source="created"` 存的是**创建出来的那一版**。拿它当落点恢复，等于把 AI 的
稿子原样写回去还自称退干净了。所以：

    本章存在属于本任务的 created 快照  →  撤回动作 = 删除整章
    否则                              →  撤回动作 = 恢复那条最早的同标快照

判据只有这一处（`_analyze`），任何调用方都不许再自己比一次 `source`。

## 交叠保护：不许静默抹掉作者自己的手改

落点之后若存在**无归属快照**（作者的 user_edit / manual_save），恢复落点会连它一起抹掉 ——
这是撤回功能最容易新造出来的事故。这类章标记为 `needs_confirmation`，
调用方必须摊开 diff 让作者选，拿不到明确确认就不许动。
`finalized` / `rename` / `pre_rollback` 三种"留快照但没改正文"的来源不入此列，
理由见 `_after` —— 误报的确认框会把真正该看的那一次淹掉。

同一条判据在**对话层**还有第二次出现：`later_turns_touching` 报的是"更晚的轮次写在
这次退掉的稿子上"。它同样只报不猜（界面据此问一句，不自动连带作废），
因为那是同一个概念的同一份用途，不是新机制。

## 撤回一次做的是三层

  ① 正文 → 落点那一版（`rollback_task` 主循环）
  ② 本任务留下的**未处置账目** → 拒掉并留被拒记录（R3 的那套台账，下一轮回告给模型）。
     ⚠️ 语义已翻面（字段名沿用）：那些账目记的是**已经落盘、作者还没逐处处置**的改动，
     不是"磁盘未动的待审稿子"。丢掉一条账的含义是"这一处不再需要作者逐处处置"——
     因为 ① 已经把整章退回本轮动手之前，那处改动连同它的正文一起不见了。
  ③ 这几轮的对话 → 从模型上下文里作废（`void_turns`），并 broadcast 一条 `rolled_back`

缺任何一层都是一种错位，而**错位的形状各不相同**：只做 ① 会得到"稿子回到从前、
AI 却记得自己改好了"；只做 ①② 会让作者以为那段讨论也跟着没了（其实一字未动）；
三层都做了但不回告，模型下一轮读着退回的正文会以为自己写失败了，于是重提同一批改动。
所以这三层绑在一个函数里，`note_rollback` 那一句话也把三层一次讲完。

## 已知边界，必须如实报

归属是 P0a 之后才开始写的，之前的快照全部无标。它们会被算进 `unowned_after_landing`
并触发确认 —— 也就是说老改动**退不干净但不会假装退干净了**。这与"定稿名额满了就拒绝新增、
不偷偷挤掉旧的"是同一个取向：做不到就明说。

## 派生侧的规矩

本模块不新增**存储**：任务清单是从版本元数据与提案文件现算的投影，可重算、幂等、
顺序无关（一律按 chapter_no / version 排序，不依赖遍历顺序），也不许有人往它写东西。
撤回收尾时账本/L1/图谱自动跟上，因为账本本身就是 L1 的投影。

唯一的例外是**事件流上的 `turn/voided`**（撤回连带作废那一轮的对话）。它不算新增存储 ——
事件流是既有的唯一事实源，而追加正是它唯一的写法；事实一条都不改，改的是"哪些内容
还该进入模型的上下文"。为什么必须连带做、以及为什么是作废而不是删除，见 `void_turns`。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from app.core.logging_config import get_logger
from app.novel_services.data.chapter_version_manager import (
    SOURCE_CREATED,
    SOURCE_PRE_ROLLBACK,
)
from app.services.chapter.chapter_identity import format_id, parse_id
from app.services.chapter.chapter_text import body_of

logger = get_logger(__name__)

# 留快照、但**没有改动正文**的三种来源。交叠保护不看它们（理由见 `_after`）。
# 两个 source 常量都在版本管理器那个 source 注册表里定义，这里只转名不改值 ——
# "created" 写错一个字母的代价是本轮新建的章静默地退不掉。
_NON_BODY_SOURCES = frozenset({"finalized", "rename", SOURCE_PRE_ROLLBACK})

# 一条快照 / 一份提案相对于"被查询的那个任务"的归属判定
OWN = "own"      # 就是这个任务干的
FOREIGN = "foreign"  # 有归属，但不是这个任务的（别轮、别的会话）
UNOWNED = "unowned"  # 证不了归属：作者手改、定稿、改名，或 P0a 之前的历史


def attribution_key(meta: Dict) -> Optional[Tuple[str, int]]:
    """这条记录自带的归属坐标 `(会话号, 轮号)`；证不了归属时返回 None。

    **这是全仓唯一读 `session_id` / `turn_seq` 这一对字段的地方**，`attribution_of`
    与 `later_turns_touching` 都从它取数。分开两处读会立刻长出两种"什么算有标"：
    一处把 `turn_seq: 0` 当成有标、另一处不当，被撤回的那一轮就凭空少退或多退一次。
    （`turn_seq: 0` 本来就是脏数据 —— 轮号从 1 起 —— 但判据必须两处是同一条。）
    """
    seq = meta.get("turn_seq")
    if seq is None or isinstance(seq, bool):
        return None
    try:
        seq_i = int(seq)
    except (TypeError, ValueError):
        return None
    recorded_session = meta.get("session_id")
    if not recorded_session:
        # 只有轮号没有会话号：证不了归属。轮号在**会话内**才有意义，跨会话同号是必然的
        # （每条会话都有自己的第 3 轮），拿它当凭据会把别人会话的同一轮当成自己的退掉。
        return None
    return (str(recorded_session), seq_i)


def attribution_of(
    meta: Dict,
    session_id: Optional[str],
    turn_seqs: Iterable[int],
) -> str:
    """一条版本元数据（或提案 dict）算谁的。

    判据收紧在"证不了就不算"这一侧，见 `attribution_key`。
    """
    key = attribution_key(meta)
    if key is None:
        return UNOWNED
    if session_id and key[0] != session_id:
        return FOREIGN
    return OWN if key[1] in set(turn_seqs) else FOREIGN


def _proposal_attribution(
    proposal, session_id: Optional[str], turn_seqs: Iterable[int]
) -> str:
    """提案的归属判定（与快照共用一条判据，靠转成 dict 复用）"""
    return attribution_of(
        {"turn_seq": proposal.turn_seq, "session_id": proposal.session_id},
        session_id,
        turn_seqs,
    )


# ==================== 计划 ====================


@dataclass(frozen=True)
class ChapterImpact:
    """一次任务在某一章上留下的影响，以及撤回它需要做的动作。"""

    chapter_no: int
    chapter_id: str
    title: str
    order: int
    word_count: int
    #: delete = 删除整章（本章是本任务新建的）；restore = 恢复落点那一版；
    #: pending_only = 这一章只留下账目、没有任何属于本任务的正文快照（新语义下的异常形态，
    #:              见下方 `pending_proposals` 那条注释）；none = 查不出影响
    #: ⚠️ 取值名沿用旧语义时代的（"pending_only = 磁盘未动"），本轮不重命名：
    #:    它同时是响应里的 action 字符串与前端判别的字面量，改名牵动前端与封条测试。
    #:    现在它的判据是**归属快照**（`task_versions` 为空），不是"有没有压着待审"。
    action: str
    #: 撤回要把哪一版写回去（action=restore 时非空）
    landing_version: Optional[int] = None
    landing_source: str = ""
    #: 落点那一版还读得出来吗。False = 快照文件丢了，撤回必然失败，只能报不能猜
    landing_readable: bool = True
    #: 本任务在本章留下的全部快照版本号（升序），含 created 那一条
    task_versions: Tuple[int, ...] = ()
    #: 落点之后出现、且证不了归属的快照 —— 恢复会抹掉它们，必须让作者先看 diff
    unowned_after_landing: Tuple[int, ...] = ()
    #: 落点之后属于**另一个任务**的快照（两层任务叠着写）
    foreign_after_landing: Tuple[int, ...] = ()
    #: 落点之后的定稿版（不阻塞撤回：那些版本被钉住，撤回后仍然读得出来）
    pinned_after_landing: Tuple[int, ...] = ()
    #: 本任务在本章留下的**未处置账目** id。
    #: ⚠️ 字段名沿用（`pending_proposals`、响应里的 `pending_*` 一族都保留），语义已翻面：
    #:    这些改动**已经落盘**，"pending"说的是"作者还没逐处收下/退回"，不再是"磁盘未动"。
    #:    本轮不改名的原因：键名同时出现在 URL 响应与前端渲染里，改名要连前端与封条测试一起动，
    #:    属登记债务（改名时这一条注释就是要删掉的那句解释）。
    pending_proposals: Tuple[str, ...] = ()
    #: 本章还压着别的任务的未处置账目（撤回不许顺手丢掉，只能另案处理）
    foreign_pending_proposals: int = 0
    #: 证不了归属的未处置账目（P0a 之前产生的）
    unowned_pending_proposals: int = 0
    #: 当前正文已经等于落点内容 ⇒ 撤回这一章是空操作（幂等判据靠它）
    already_at_landing: bool = False

    @property
    def created_by_task(self) -> bool:
        return self.action == "delete"

    @property
    def will_change_disk(self) -> bool:
        """这一章的撤回到底会不会动盘。连点第二次时全是 False。

        ⚠️ 这里判的是"**本任务有没有可退回的落点**"，不是"这一章的盘上有没有本任务的改动"：
        账目（`pending_proposals`）本身不代表磁盘未动 —— 新语义下它恰恰代表已经动过。
        退回的依据只有归属快照，读不出落点（`pending_only`）时只能不动并如实报。
        """
        if self.action == "delete":
            return True
        if self.action == "restore":
            return not self.already_at_landing
        return False

    @property
    def needs_confirmation(self) -> bool:
        """必须先摊开 diff 让作者确认，才许执行。"""
        if not self.will_change_disk:
            return False
        return bool(self.unowned_after_landing or self.foreign_after_landing)

    def to_dict(self) -> Dict:
        return {
            "chapter_no": self.chapter_no,
            "chapter_id": self.chapter_id,
            "title": self.title,
            "order": self.order,
            "word_count": self.word_count,
            "action": self.action,
            "landing_version": self.landing_version,
            "landing_source": self.landing_source,
            "landing_readable": self.landing_readable,
            "task_versions": list(self.task_versions),
            "unowned_after_landing": list(self.unowned_after_landing),
            "foreign_after_landing": list(self.foreign_after_landing),
            "pinned_after_landing": list(self.pinned_after_landing),
            "pending_proposals": list(self.pending_proposals),
            "foreign_pending_proposals": self.foreign_pending_proposals,
            "unowned_pending_proposals": self.unowned_pending_proposals,
            "already_at_landing": self.already_at_landing,
            "needs_confirmation": self.needs_confirmation,
        }


@dataclass(frozen=True)
class TaskReport:
    """一个任务在这本书上的完整影响面（纯读出来的投影）。"""

    session_id: Optional[str]
    turn_seqs: Tuple[int, ...]
    impacts: Tuple[ChapterImpact, ...]
    #: 这份投影算出来的时刻。它不是账（投影可重算，重启即失效），只是给界面看新鲜度。
    #: 原来这一格的位置上挂的是"查不出归属、但确实压在盘上的待审提案数"—— 那个字段已删，
    #: 数现在由 `pending_total` 现算（新语义下它是"已落盘、作者尚未处置"的账目数）。
    generated_at: float = 0.0

    @property
    def touched(self) -> Tuple[ChapterImpact, ...]:
        return tuple(i for i in self.impacts if i.action != "none")

    @property
    def deletions(self) -> Tuple[ChapterImpact, ...]:
        return tuple(i for i in self.impacts if i.action == "delete")

    @property
    def restorations(self) -> Tuple[ChapterImpact, ...]:
        return tuple(i for i in self.impacts if i.action == "restore")

    @property
    def pending_total(self) -> int:
        """本任务留下的**未处置账目**份数（键名 `pending_proposals` 沿用，语义已翻面）。

        数的是"已经落盘、作者还没逐处收下/退回"的改动记录，不是"还有几处没写进正文"。
        """
        return sum(len(i.pending_proposals) for i in self.impacts)

    @property
    def needs_confirmation(self) -> bool:
        return any(i.needs_confirmation for i in self.impacts)

    @property
    def blocked(self) -> Tuple[ChapterImpact, ...]:
        """落点快照已经丢了：想退也退不了，只能如实报错，绝不能"能退几章退几章"。"""
        return tuple(
            i
            for i in self.impacts
            if i.action == "restore" and not i.landing_readable and not i.already_at_landing
        )

    def to_dict(self) -> Dict:
        return {
            "session_id": self.session_id,
            "turn_seqs": list(self.turn_seqs),
            "generated_at": self.generated_at,
            "summary": {
                "touched": len(self.touched),
                "to_delete": len(self.deletions),
                "to_restore": sum(1 for i in self.restorations if i.will_change_disk),
                "pending_proposals": self.pending_total,
                "needs_confirmation": self.needs_confirmation,
                "blocked": [i.chapter_id for i in self.blocked],
            },
            "chapters": [i.to_dict() for i in self.impacts],
        }


# ==================== 查询 ====================


def normalize_turns(turn: Optional[object], turns: Optional[Sequence[int]]) -> Tuple[int, ...]:
    """把 `turn=5` 与 `turns=[3,5]` 两种入参收敛成升序去重的轮次元组。

    多轮一起退取其中**最小轮次**的那条最早同标快照 —— 落点规则算 min 时自然覆盖，
    不需要额外分支（见 `_analyze`）。
    """
    collected: Set[int] = set()
    for raw in ([turn] if turn is not None else []) + list(turns or []):
        if isinstance(raw, bool) or raw is None:
            continue
        try:
            collected.add(int(raw))
        except (TypeError, ValueError):
            continue
    return tuple(sorted(n for n in collected if n > 0))


def _analyze(
    entry,
    versions: List[Dict],
    proposals: List,
    session_id: Optional[str],
    turn_seqs: Tuple[int, ...],
    read_current: Callable[[], str],
    read_snapshot: Callable[[int], Optional[str]],
) -> ChapterImpact:
    """一章 + 它的版本史 + 它的提案 → 这一章在这次任务里被改变了什么。

    分支顺序是这套算法的全部要点：**先判 created，再谈落点**。
    反过来的话，"本任务建章 + 本任务又改了一次"这种最常见的形态会把 created 那条快照
    当成落点，恢复一次等于什么都没退（见模块文档）。

    正文与快照都以**惰性读取**递进来：判定只看元数据就够，一次查询可能涉及几十章，
    把每一章正文都读进内存去比"是否已经等于落点"，卡点一下就要等半天。
    只有真要恢复、且已经确认落点的那一章会触发这两次读。
    """
    judged = [
        (int(v.get("version") or 0), attribution_of(v, session_id, turn_seqs), v)
        for v in versions
    ]
    judged = [t for t in judged if t[0] > 0]
    task_versions = tuple(sorted(no for no, tag, _ in judged if tag == OWN))

    pending_ids = tuple(
        sorted(
            p.id
            for p in proposals
            if _proposal_attribution(p, session_id, turn_seqs) == OWN
        )
    )
    foreign_pending = sum(
        1 for p in proposals if _proposal_attribution(p, session_id, turn_seqs) == FOREIGN
    )
    unowned_pending = sum(
        1 for p in proposals if _proposal_attribution(p, session_id, turn_seqs) == UNOWNED
    )

    base = dict(
        chapter_no=entry.chapter_no,
        chapter_id=entry.chapter_id,
        title=entry.title,
        order=entry.order,
        word_count=entry.word_count,
        task_versions=task_versions,
        pending_proposals=pending_ids,
        foreign_pending_proposals=foreign_pending,
        unowned_pending_proposals=unowned_pending,
    )

    if not task_versions and not pending_ids:
        return ChapterImpact(action="none", **base)

    # 本任务在本章留下的快照分成两种语义：created 装的是"建出来的那一版"，
    # 其余装的是"被这次写入覆盖掉的那一版"。两种语义的撤回动作相反，所以先分流。
    by_version = {no: meta for no, _, meta in judged}
    created_nos = [
        no for no, tag, meta in judged if tag == OWN and meta.get("source") == SOURCE_CREATED
    ]
    restore_nos = [
        no for no, tag, meta in judged if tag == OWN and meta.get("source") != SOURCE_CREATED
    ]

    # ── 分支 1：本章是这个任务建出来的 → 删掉它 ──
    # 哪怕它同时还有改写快照也走这一支：章在任务开始根本不存在，
    # 恢复任何一版都还是留着 AI 的稿子。
    if created_nos:
        first_created = min(created_nos)
        return ChapterImpact(
            action="delete",
            landing_version=None,
            unowned_after_landing=_after(first_created, judged, UNOWNED),
            foreign_after_landing=_after(first_created, judged, FOREIGN),
            pinned_after_landing=_after(first_created, judged, pinned_only=True),
            **base,
        )

    # ── 分支 2：本章是这个任务改掉的 → 恢复最早那条同标快照 ──
    if not restore_nos:
        # 走到这里说明这一章**没有任何属于本任务的正文快照**，只留下账目。
        # ⚠️ 旧语义把这解释成"改动还没落盘"；新语义下每一次落盘都先存快照（`save_version`）
        # 再记账（`_note_chapter_change`），所以这一支现在是**异常形态**而不是常态：
        # 要么账目来自语义翻面之前（老数据），要么落盘那一次没归属（轮次之外）。
        # 无论哪种，撤回都没有落点可依 —— 只能不动正文、只处置账目，并如实报出去。
        return ChapterImpact(action="pending_only", **base)

    landing = min(restore_nos)
    landing_meta = by_version[landing]
    # 只有真要恢复的这一章、且只读落点那一份：快照全文可能有好几 KB，
    # 而"退不退得动 / 是不是已经在落点上了"这两个判定共用它（读两次会读到中间被改过的状态）
    snapshot = read_snapshot(landing)
    return ChapterImpact(
        action="restore",
        landing_version=landing,
        landing_source=str(landing_meta.get("source") or ""),
        landing_readable=snapshot is not None,
        unowned_after_landing=_after(landing, judged, UNOWNED),
        foreign_after_landing=_after(landing, judged, FOREIGN),
        pinned_after_landing=_after(landing, judged, pinned_only=True),
        already_at_landing=(
            snapshot is not None and body_of(snapshot) == body_of(read_current())
        ),
        **base,
    )


def _after(
    version: int,
    judged: Sequence[Tuple[int, str, Dict]],
    tag: Optional[str] = None,
    pinned_only: bool = False,
) -> Tuple[int, ...]:
    """落点之后（版本号更大）符合条件的快照，按版本升序。

    **"之后"严格大于落点，落点自己不算**：作者完全可能把"任务动手之前那一版"钉成定稿，
    那是一句好消息（退回去正是他定过稿的那一版），把它列进"期间被越过的定稿"就是把
    对的事说成了危险的事，而作者看见危险字样就不敢点了。

    UNOWNED 要抓的是"落点之后发生过一次**无法归属的正文写入**"。所以先按来源排除
    三种"不写正文"的快照：

      finalized     作者钉的一版，内容就是当时手上的正文
      rename        只换 H1，正文一字未动
      pre_rollback  上一次撤回自己存的保护版，装的是任务产物

    把它们算进来会让确认框在正常路径上反复出现，而作者一旦养成"无脑点确认"的习惯，
    真正该看的 diff 就再没人看了 —— 一个天天误报的告警等于没有告警。
    反过来，没登记过的新来源一律当成正文写入（偏向多问一次），失效方向是安全的。

    注意：拦下来不是怕丢稿。撤回前一定会先把当前正文存成 `pre_rollback`，
    作者的字永远读得回来；要防的是"它悄悄从working稿移进历史里"这件事没人打招呼。
    """
    out = []
    for no, meta_tag, meta in judged:
        if no <= version:
            continue
        if pinned_only:
            if meta.get("pinned"):
                out.append(no)
        elif tag is not None:
            if meta_tag != tag or meta.get("source") in _NON_BODY_SOURCES:
                continue
            out.append(no)
    return tuple(sorted(out))


def describe_task(
    project_path: Path,
    session_id: Optional[str] = None,
    turn: Optional[int] = None,
    turns: Optional[Sequence[int]] = None,
) -> TaskReport:
    """这次任务动了哪些章、每章留下几处未处置的账目、撤回各会退到哪一版。

    ⚠️ "留下几处未处置的账目"说的**不是**"有几处还没写进正文"：那些改动都已经落盘，
    账目说的是作者还没逐处收下或退回（`chapter_proposal.py` 模块头）。响应里的
    `pending_*` 键名沿用旧语义，本轮不改名（牵动前端与封条测试，属登记债务）。

    只读，不改任何东西；结果全部由版本元数据与提案文件现算，重启即失效。

    Raises:
        ValueError: 没给任何轮次 —— 撤回没有落点依据，绝不能"那就全部退掉吧"。
    """
    turn_seqs = normalize_turns(turn, turns)
    if not turn_seqs:
        raise ValueError("必须给出 turn 或 turns：没有轮次就没有落点，撤回无从谈起")

    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.chapter.chapter_index import ChapterIndex
    from app.services.chapter.chapter_proposal import ChapterProposalStore

    index = ChapterIndex(Path(project_path))
    version_mgr = ChapterVersionManager(Path(project_path))
    proposal_store = ChapterProposalStore(Path(project_path))

    by_chapter: Dict[int, List] = {}
    for p in proposal_store.list_all_pending():
        by_chapter.setdefault(p.chapter_no, []).append(p)

    # 候选集从"有过历史的那几章"起，而不是从整本书起：一次任务往往只碰十几章，
    # 而 `index.entries()` 会为每一章解析标题与字数 —— 两百章的书里那是一次白扫。
    # 提案目录也并进来：被删掉的章可能还压着提案，只按版本目录找会漏掉它们。
    candidates: Set[int] = set()
    for chapter_id in version_mgr.chapter_ids_with_history():
        no = parse_id(chapter_id)
        if no is not None:
            candidates.add(no)
    candidates.update(by_chapter)

    impacts: List[ChapterImpact] = []
    for chapter_no in sorted(candidates):
        # 按编号逐章取，不建整本 entries 表：`by_no` 只 glob 一次目录、只读这一章的
        # 标题与字数。冷进程里 `index.entries()` 会把全书正文各读一遍，就为了拿十几行的名字
        entry = index.by_no(chapter_no)
        if entry is None:
            continue  # 章已不在盘上：没有正文可退，残留提案由删章那条路负责收
        versions = version_mgr.list_versions(entry.chapter_id)
        proposals = by_chapter.get(chapter_no, [])
        impacts.append(
            _analyze(
                entry=entry,
                versions=versions,
                proposals=proposals,
                session_id=session_id,
                turn_seqs=turn_seqs,
                read_current=lambda e=entry: (
                    e.path.read_text(encoding="utf-8") if e.path.exists() else ""
                ),
                read_snapshot=lambda version, e=entry: version_mgr.get_version_content(
                    e.chapter_id, version
                ),
            )
        )
    return TaskReport(
        session_id=session_id,
        turn_seqs=turn_seqs,
        impacts=tuple(impacts),
        generated_at=time.time(),
    )


# ==================== 执行 ====================


@dataclass
class RollbackResult:
    session_id: Optional[str]
    turn_seqs: Tuple[int, ...]
    deleted: List[str]
    restored: List[Dict]
    skipped_unchanged: List[str]
    dropped_proposals: List[str]
    #: 因为"期间有作者自己的手改 / 叠着别的任务"而没退的章（需要作者先看 diff）
    unconfirmed: List[str]
    #: 落点快照已丢失、想退也退不了的章
    blocked: List[str]
    #: 正文退回后需要重算的派生层：账本 / L1 图谱都是投影，刷新只是让它跟上
    projection_refresh_failed: List[str]
    #: 对话层：真正被作废的轮号（模型下一轮不再记得这些轮的内容）
    voided_turns: List[int]
    #: 建立在被退稿子之上的更晚轮次 —— 界面要拿它问一句"一并作废吗"，不自己决定
    later_turns: List[int]
    #: 界面必须带着这句话去显示：派生层缺哪一章，read_story_state 会报出缺口
    note: str = ""

    def to_dict(self) -> Dict:
        return {
            "session_id": self.session_id,
            "turn_seqs": list(self.turn_seqs),
            "deleted": self.deleted,
            "restored": self.restored,
            "skipped_unchanged": self.skipped_unchanged,
            "dropped_proposals": self.dropped_proposals,
            "unconfirmed": self.unconfirmed,
            "blocked": self.blocked,
            "projection_refresh_failed": self.projection_refresh_failed,
            "voided_turns": self.voided_turns,
            "later_turns": self.later_turns,
            "note": self.note,
        }


def discard_task_proposals(
    project_path: Path,
    session_id: Optional[str],
    turn: Optional[int] = None,
    turns: Optional[Sequence[int]] = None,
) -> Dict:
    """丢掉这次任务留下的全部**未处置账目**（跨章）。只改账的下落，不碰正文。

    ⚠️ 语义已翻面（函数名与端点沿用）：旧语义里这里写着"磁盘本来就没动"，因为当时
    待审提案就是没落盘的稿子。**现在账目描述的改动早就写在正文里了**，所以本函数做的
    是"这些改动不再需要作者逐处处置"，正文一个字都不动。
    作者想连正文一起要回原样，走的是 `rollback_task`（正文退回落点 + 顺带处置这些账）；
    只丢账不退稿，等于"这一轮的改动我整批认下，不再逐处看"。这条区别是翻面后新长出来的，
    界面文案必须说清，否则作者会以为点了一下就把稿子退回去了。

    走 `store.reject` 而不是 `store.delete`：这是作者点出来的"不必再逐处过问"，
    与逐处点 ✕ 是同一个动作的批量形态，因此同样**必须留下被拒记录**。少了这一步，
    "作者整批处置掉"在磁盘上就等于"从没提过"，模型下一轮会原样再提一整批。
    """
    turn_seqs = normalize_turns(turn, turns)
    if not turn_seqs:
        raise ValueError("必须给出 turn 或 turns：没有轮次就不该动别人的提案")

    from app.services.chapter.chapter_proposal import ChapterProposalStore, note_rejection

    store = ChapterProposalStore(Path(project_path))
    dropped: List[str] = []
    rejected_hunks = 0
    remaining: List[str] = []
    by_chapter: Dict[int, int] = {}
    for proposal in store.list_all_pending():
        tag = _proposal_attribution(proposal, session_id, turn_seqs)
        if tag != OWN:
            if tag == FOREIGN:
                remaining.append(proposal.id)
            continue
        n, _left = store.reject(proposal.chapter_no, proposal.id)
        if n:
            dropped.append(proposal.id)
            rejected_hunks += n
            by_chapter[proposal.chapter_no] = by_chapter.get(proposal.chapter_no, 0) + n
    for chapter_no, n in sorted(by_chapter.items()):
        note_rejection(project_path, chapter_no, n)
    logger.info(
        f"🗑️ 只丢账不退稿：处置掉 {len(dropped)} 份未处置账目（共 {rejected_hunks} 处，正文不动）"
        f"，另有 {len(remaining)} 份属于其它任务，未动"
    )
    return {"dropped": dropped, "hunks": rejected_hunks, "kept": len(remaining)}


def rollback_task(
    project_path: Path,
    session_id: Optional[str],
    turn: Optional[int] = None,
    turns: Optional[Sequence[int]] = None,
    confirm_overlap: bool = False,
    void_conversation: bool = True,
) -> RollbackResult:
    """把这次任务已经落盘的改动退回任务开始前，并连带处置对话层。

    三层一起做，缺任何一层都是一种错位：
      ① 正文 → 落点那一版；② 本任务留下的未处置账目 → 拒掉并留痕（正文已经由 ① 退回，
      这些账目描述的改动连正文都不在了，留着只会让作者去点一个"退回"到不存在的稿子）；
      ③ 这一轮的对话 → 作废（模型不再记得内容，但仍知道"这轮被撤过"）。

    Args:
        confirm_overlap: 作者已经看过 diff 并同意连带退掉期间的手改。
            False 时那些章**一条都不动**，只回在 `unconfirmed` 里让界面继续问。
        void_conversation: 默认随撤回一起作废对话。给 False 是为了"我只想要回稿子，
            这段讨论还有用"那种情形 —— 三层里只有文件是不可分的，对话可以单独留。

    顺序与既有单章回退（`POST /chapter/rollback`）保持同一条规矩：
    **先把当前正文存一版（pre_rollback）再覆盖** —— 撤回绝不能是一个不可撤回的动作。
    被退掉的那些版本一律不删档，作者事后还能逐版读回去。
    """
    report = describe_task(project_path, session_id=session_id, turn=turn, turns=turns)
    result = RollbackResult(
        session_id=report.session_id,
        turn_seqs=report.turn_seqs,
        deleted=[],
        restored=[],
        skipped_unchanged=[],
        dropped_proposals=[],
        unconfirmed=[],
        blocked=[],
        projection_refresh_failed=[],
        voided_turns=[],
        later_turns=[],
    )
    if report.blocked:
        result.blocked = [i.chapter_id for i in report.blocked]
        result.note = (
            "落点快照已丢失，无法退回：" + "、".join(result.blocked) + "。"
            "这些章一字未动，请从版本列表手工挑一版退回。"
        )
        return result

    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.chapter.chapter_proposal import ChapterProposalStore
    from app.services.chapter.chapter_store import (
        ChapterNotFound,
        ChapterStore,
        InvalidChapterNo,
        VersionBackupFailed,
    )

    project_path = Path(project_path)
    store = ChapterStore(project_path)
    version_mgr = ChapterVersionManager(project_path)
    proposal_store = ChapterProposalStore(project_path)
    # 这次顺手处置掉几处账目（记成被拒）。只数总量、不按章攒：撤回是一条 `rolled_back` 通知的事，
    # 逐章那份细节由**读侧**的 `rejected_review_note` 覆盖（R3 的两条通路各管一头）。
    rejected_total = 0

    for impact in report.impacts:
        if impact.action == "none":
            continue

        # 需要确认的章**整条跳过**：正文不写、它留下的账目也不动。
        # 账目此刻描述的是**已经在盘上生效**的改动。在作者还没决定要不要退这一章的时候
        # 先把账销掉，等于把那几处改动从"看得见、能逐处退回"变成"已经生效但账上查无此事"——
        # 撤回本该是把改动交还给作者处置，不该反过来造一次静默生效。
        if impact.needs_confirmation and not confirm_overlap:
            result.unconfirmed.append(impact.chapter_id)
            continue

        if impact.action == "delete":
            # 删章会连带清掉这一章的全部提案与被拒记录（`ChapterStore.delete` 里那一步）。
            # 这里因此**不写被拒记录**：那一章已经不存在，"别再提这一处"是给谁看的？
            # 但份数照样如实报出去，否则作者看到"丢弃 0 处"会以为刚才那几处还留着。
            try:
                store.delete(impact.chapter_no)
                result.deleted.append(impact.chapter_id)
                result.dropped_proposals += list(impact.pending_proposals)
            except (ChapterNotFound, InvalidChapterNo) as e:
                # 唯一现实的可能是扫描与删除之间这一章被人删了。不猜它"反正也没了"：
                # 报出来，让作者自己确认那章还在不在
                logger.warning(f"⚠️ 删章失败（章节已不在）: {impact.chapter_id}, {e}")
                result.blocked.append(impact.chapter_id)
        else:
            if impact.action == "restore" and not impact.already_at_landing:
                snapshot = version_mgr.get_version_content(
                    impact.chapter_id, int(impact.landing_version or 0)
                )
                if snapshot is None:
                    result.blocked.append(impact.chapter_id)
                    continue
                try:
                    entry = store.save_content(
                        impact.chapter_no,
                        body_of(snapshot),
                        force_version=True,
                        version_source=SOURCE_PRE_ROLLBACK,
                    )
                except VersionBackupFailed as e:
                    # 与"落点快照已丢失"归同一类：这一章一字未动，如实报出来比硬退一半好。
                    # 撤回要保住的就是"退回之前手上那一版"，它存不下时继续往下写，
                    # 等于用一次撤回又造出一次新的丢失 —— 正是这道闸要拦的事。
                    logger.warning(f"⚠️ 退回被拒（旧稿没保住）: {impact.chapter_id}, {e}")
                    result.blocked.append(impact.chapter_id)
                    continue
                result.restored.append(
                    {
                        "chapter_id": impact.chapter_id,
                        "restored_version": impact.landing_version,
                        "word_count": entry.word_count,
                        # 退回之前手上那稿存在哪一版：让作者能一键再看一眼"我退掉了什么"
                        "saved_current_version": version_mgr.get_latest_version(impact.chapter_id),
                    }
                )
                result.projection_refresh_failed += _refresh_projection(
                    project_path, impact.chapter_no, body_of(snapshot)
                )
            elif impact.already_at_landing:
                result.skipped_unchanged.append(impact.chapter_id)

            for pid in impact.pending_proposals:
                n, _left = proposal_store.reject(impact.chapter_no, pid)
                if n:
                    result.dropped_proposals.append(pid)
                    rejected_total += n

    # 被拒台账已经逐章写好了（`proposal_store.reject` 里那一步，那是盘上的事实）。
    # 通知**不逐章发**：撤回是一次动作，撤五章灌六条几乎一样的通知是纯噪声，
    # 而那些章本来就列在下面这条 `rolled_back` 里。

    # ── 第三层：对话 ──
    # 只在**真的退掉了东西**时才作废。一次什么都没退成的撤回（全被交叠挡住、
    # 或落点快照丢了）若顺手把对话抹了，作者得到的就是"稿子没回来、记忆也没了"
    # —— 那是纯损失，而它恰恰发生在最需要回头查看的时候。
    reverted = [
        *(i.chapter_no for i in report.impacts if i.action == "delete"
          and format_id(i.chapter_no) in result.deleted),
        *(i.chapter_no for i in report.impacts if i.action == "restore"
          and not i.already_at_landing and format_id(i.chapter_no) not in result.blocked
          and not (i.needs_confirmation and not confirm_overlap)),
    ]
    anything_landed = bool(result.deleted or result.restored)
    if void_conversation and (anything_landed or result.dropped_proposals) and result.turn_seqs:
        result.voided_turns = void_turns(project_path, session_id, result.turn_seqs)
        # 建立在被退稿子之上的更晚轮次：只报，不替作者决定（与文件层同一条纪律）
        if session_id and reverted:
            result.later_turns = later_turns_touching(
                project_path, session_id, max(result.turn_seqs), reverted
            )
    if anything_landed or result.dropped_proposals:
        note_rollback(
            project_path,
            [format_id(no) for no in sorted(set(reverted))],
            result.turn_seqs,
            voided=result.voided_turns,
            later_turns=result.later_turns,
            rejected=rejected_total,
        )

    result.note = _compose_note(report, result)
    logger.info(
        f"⏪ 任务撤回完成：删章 {len(result.deleted)}、恢复 {len(result.restored)}、"
        f"丢弃提案 {len(result.dropped_proposals)}、需确认 {len(result.unconfirmed)}、"
        f"作废对话 {len(result.voided_turns)} 轮"
    )
    return result


def later_turns_touching(
    project_path: Path,
    session_id: str,
    from_turn: int,
    chapter_nos: Sequence[int],
) -> List[int]:
    """同一会话里**晚于** `from_turn`、且动过这些章的那些轮号（升序）。

    撤回第 5 轮，而第 6、7 轮是在第 5 轮那篇稿子上接着写的 —— 把第 5 轮的对话作废
    会让模型失去后面那几轮的前提。这与文件层的交叠保护（`needs_confirmation`）
    是**同一个概念的第二次出现**，不是新机制：同一份稿子上叠了别人的活，就得先问。

    这里只负责"报得出来"，不替作者决定要不要一并作废 —— 与 `_after` 同一条纪律：
    猜一次就是一次静默的数据处置。

    只看**真的改过正文**的快照：`finalized` / `rename` / `pre_rollback` 不写正文，
    把它们算进来会让每一次撤回都提示"后面还有轮次"，那句提醒就废了（见 `_after`）。
    """
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    if not chapter_nos:
        return []
    version_mgr = ChapterVersionManager(Path(project_path))
    found: Set[int] = set()
    for chapter_no in chapter_nos:
        for meta in version_mgr.list_versions(format_id(chapter_no)):
            key = attribution_key(meta)
            if key is None or key[0] != session_id:
                continue
            if key[1] <= from_turn or meta.get("source") in _NON_BODY_SOURCES:
                continue
            found.add(key[1])
    return sorted(found)


def note_rollback(
    project_path: Path,
    chapter_ids: Sequence[str],
    turns: Sequence[int],
    voided: Sequence[int] = (),
    later_turns: Sequence[int] = (),
    rejected: int = 0,
) -> None:
    """把"作者撤回了这次任务"broadcast 一条 notice —— 与 `note_rejection` 同一条车道。

    为什么必须回告而不只是默默改文件：模型手上那份对话**仍然写着它改过这几章**。
    下一轮它读到退回的正文，唯一自洽的解释就是"我没写进去 / 被谁改坏了"，
    于是重提同一批改动 —— 那正是 R3 那个循环，只是换了一层发生。

    `rejected` 是这次撤回顺手处置掉的账目处数——它们描述的是**已经落盘、作者还没逐处看过**
    的改动，正文已经随撤回退回，所以这些账也不再需要作者处置。它**并进这一条**而不是逐章走
    `note_rejection`：撤回是一次动作，撤五章就有六条通知是纯噪声，而那条被撤的章
    本来就在 `chapter_ids` 里列着。台账照旧逐章写（那是盘上的事实，不是通知）。

    失败只告警不抛：撤回已经落盘了，回告没送出去不该让整个端点回 500（同 `note_rejection`）。
    """
    if not chapter_ids and not turns:
        return
    try:
        from app.langgraph_agent.notices import append_notice

        where = "、".join(chapter_ids[:8]) + ("…" if len(chapter_ids) > 8 else "")
        parts = [
            f"作者撤回了第 {'、'.join(str(t) for t in turns)} 轮的稿件改动，"
            f"正文已退回该轮动手之前（{where or '没有章实际变动'}）。"
        ]
        if rejected:
            parts.append(
                f"该轮还留有 {rejected} 处作者尚未逐处处置的改动，"
                "它们已经落盘、此刻随正文一起退回，账也一并记为已拒。"
            )
        if voided:
            parts.append(
                f"第 {'、'.join(str(t) for t in voided)} 轮的对话也已作废，"
                "不再进入你的上下文：那轮里讨论过的东西你没见过，别猜。"
            )
        if later_turns:
            parts.append(
                f"注意第 {'、'.join(str(t) for t in later_turns)} 轮建立在被退掉的稿子上，"
                "作者若提到那几轮的结论，先确认它还在不在。"
            )
        parts.append("不要重提已被撤回的那些改动。")
        # 路径给章目录而不是编一个文件名：这条通知讲的是跨章的一件事，
        # 而 notice 里的 path 是模型会拿去 read_file 的字符串（见 note_rejection）。
        append_notice(
            Path(project_path),
            op="rolled_back",
            relpath="chapters/",
            summary="".join(parts),
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 撤回回告投递失败（不影响本次撤回）: 第{list(turns)}轮 ({e})")


def void_turns(
    project_path: Path,
    session_id: Optional[str],
    turns: Sequence[int],
) -> List[int]:
    """把这几轮的对话从**模型的上下文**里剔掉。返回真正作废成功的轮号。

    这是"整体撤回"缺的第三层。撤回已经做了两层：文件退回、未处置账目丢弃。
    只有这两层会留下一种很别扭的错位 —— 稿子回到从前，AI 却记得自己"改好了"，
    下一轮照着一篇已经不存在的稿子往下推理。作者点的是一次撤销，得到的却是
    一个还在讨论旧稿的助手。

    但**不是删除聊天历史**：

    - 撤回是系统里唯一保证可逆的动作，一个可逆的动作顺手做一次不可逆的删除，
      这个组合本身自相矛盾。
    - "作者拒绝过这个方向"是这条会话里最有价值的信息之一（R3 花了一整轮把
      它变成盘上的事实），删掉等于亲手抹掉刚建好的记忆。

    所以拆开：模型**忘掉那一轮的内容**（`context_messages` 按 seq 区间剔除），
    但通过 notice **知道"这轮被撤过"**这个事实，作者那一侧则原样看得见、画成已作废。
    少任何一半都会长出一个新问题：只剔不告 → 作者说"那就照刚才那个思路换个写法"时
    AI 彻底茫然；只告不剔 → AI 记得稿子改好了，而稿子已经退回去了。

    没有 `session_id` 时什么都不做：轮号离开会话就没有意义，而这里要写的恰好是
    "这条会话的第几轮"（同 `describe_task` 对归属的要求）。
    """
    if not session_id or not turns:
        return []
    from app.langgraph_agent.event_log import open_session_event_log

    try:
        log = open_session_event_log(Path(project_path), session_id)
    except Exception as e:  # noqa: BLE001
        # 会话 id 不合法 / 打不开：撤回的主体（文件）已经做完了，不能因为
        # 对话层没接上就让整个端点失败。但必须说 —— 否则作者以为三层都退了。
        logger.warning(f"⚠️ 打不开会话事件流，这一轮的对话未作废: {session_id} ({e})")
        return []
    done: List[int] = []
    for turn in turns:
        # `record_turn_voided` 自己会拒没收尾的轮次并留日志（它剔不出 seq 区间，
        # 硬剔会把后面所有轮次的对话一起抹出上下文）。这里只收成功的。
        if log.record_turn_voided(int(turn), reason="rollback") is not None:
            done.append(int(turn))
    return done


def _refresh_projection(project_path: Path, chapter_no: int, body: str) -> List[str]:
    """正文变了就要让 L1 跟上。失败返回一个标记，成功返回空列表。

    ⚠️ 这里**没有**"重算账本"那一步，也不该有：账本是 L1 的投影
    （见 `novel_services/data/story_state.py` 文件头），L1 换掉了账本自然是新的。
    以前这里是"再调度一次就地合并"，于是被退掉那一版记进去的事件永久留在账里。
    """
    try:
        from app.novel_services.data.story_state import schedule_auto_update

        schedule_auto_update(project_path, chapter_no, body)
        return []
    except Exception as e:  # 刷新失败不能让撤回失败：稿子退回比记账准更急
        logger.warning(f"⚠️ 索引刷新调度失败（账本会缺这一章）: {format_id(chapter_no)} ({e})")
        return [format_id(chapter_no)]


def _compose_note(report: TaskReport, result: RollbackResult) -> str:
    """把"没退干净"的部分拼成人话。空字符串表示真的全退干净了。"""
    parts: List[str] = []
    if result.unconfirmed:
        parts.append(
            f"{len(result.unconfirmed)} 章（{'、'.join(result.unconfirmed)}）"
            "在 AI 改动之后还有无法归属的改动，未退；先看 diff 再决定"
        )
    if result.blocked:
        parts.append(f"{len(result.blocked)} 章（{'、'.join(result.blocked)}）落点快照已丢失，未退")
    if result.projection_refresh_failed:
        parts.append(
            f"{len(result.projection_refresh_failed)} 章的索引刷新失败，"
            "账本暂时缺这些章（read_story_state 会报出缺口）"
        )
    foreign = sum(i.foreign_pending_proposals + i.unowned_pending_proposals for i in report.impacts)
    if foreign:
        # ⚠️ 语义已翻面：这些账目描述的是**已经在盘上生效**的改动（别轮/别会话/无归属）。
        # "保持原样"现在说的是**账目继续挂着等作者逐处处置**，正文照旧一字未动 ——
        # 撤回只退本任务那一份，绝不能顺手把别人已经生效的改动从作者眼前销账。
        parts.append(f"另有 {foreign} 处已生效的改动不属于这次任务，账目继续挂着，正文未动")
    return "；".join(parts)


# ==================== 放行判据已废除（2026-11-10 语义翻面） ====================
#
# 这里曾经有过一条"按归属分级的自动落盘放行判据"，它回答的是"这一章 AI 能不能直接写、
# 不必先拦下来等作者点头"。那条判据连同它的替补（"作者此刻正打开着这一章 ⇒ 一律不放行"）
# 一起删掉了，而且**不会再长回来**：新语义下每一笔对已有章节正文的改动都必然落盘、
# 必然留下一条未处置账目（见 `chapter_proposal.py` 模块头与 `file_tools._note_chapter_change`）。
# 于是"放行"不再是一个需要判的事实 —— 没有"可以静默改而不告诉作者"这条路。
# 归属这一层仍然有人读，但它读的是**撤回落点**与**逐章改动视图**，不是放行资格。
# 封条：钉改动账本契约的那份测试断言这条判据的函数名在全仓零命中，复发即红。


# ==================== 变更流视图（§6.8：作者回看逐章净改动） ====================


@dataclass(frozen=True)
class ChapterChange:
    """一章在这次任务里"被改了什么"——现算的投影，零新增存储（律一）。

    三种事实互不冒充（kind 是唯一的分流处）：
      modified      任务改掉了它 → diff(落点, 盘上正文)。落点与撤回共用 `landing_version`，
                    **不许在这里另算一套**——"要退的那版"和"改前的那版"若是两个数，
                    作者看着 diff 决定退不退时看的就不是同一份稿子。
      new_chapter   整章是这次新造的 → 没有"动手之前"，不造假基线，全文即改动。
                    （词表刻意避开版本 source 的 "created"：那个字面量只许住在
                    版本管理器的注册表里——封条抓的正是"同一个词两处各说各话"，
                    显示枚举撞名字不是它的豁免，是它的靶子。）
      pending       ⚠️ 名字沿用，语义已翻面：它说的是"这一章只留下**未处置账目**、
      却没有一条属于本任务的正文快照"，即**读不出落点**、拿不出 diff 的那一章——
      旧语义把它写成"磁盘一字未动"，那一句话今天已经不成立（账目本身就代表落盘）。
      改动内容在账本的 hunks 里（编辑器行内已渲染），这里只给处数，不把同一事实渲染第二遍。
    """

    chapter_no: int
    chapter_id: str
    title: str
    order: int
    kind: str  # modified | new_chapter | pending
    #: modified：unified diff（落点 → 现在）。空串时 reason 说明为什么没得看
    diff: str = ""
    stats: Dict = field(default_factory=lambda: {"added": 0, "removed": 0})
    #: new_chapter：这一章的正文全文（内容就是改动本身）
    content: str = ""
    #: modified：diff 的基准版（任务动手之前那一版）
    base_version: Optional[int] = None
    #: 没有差异可看时的事实：baseline_missing 落点已被淘汰 / unchanged 盘上就是落点
    reason: str = ""
    #: 落点之后还发生过别的写入（手改或别的任务）——diff 里混有"不是这次任务的改动"，
    #: 视图必须摊开说，不装精。判据与撤回确认框同源（unowned/foreign_after_landing）。
    overwritten_after: Tuple[int, ...] = ()
    #: kind=pending：这一章挂着几处**未处置账目**（键名沿用，语义已翻面：这些改动已落盘，
    #: 只是没有可读出的落点，所以拿不出 diff；不是"还有几处没写进正文"）
    pending_count: int = 0

    def to_dict(self) -> Dict:
        return {
            "chapter_no": self.chapter_no,
            "chapter_id": self.chapter_id,
            "title": self.title,
            "order": self.order,
            "kind": self.kind,
            "diff": self.diff,
            "stats": self.stats,
            "content": self.content,
            "base_version": self.base_version,
            "reason": self.reason,
            "overwritten_after": list(self.overwritten_after),
            "pending_count": self.pending_count,
        }


def task_change_detail(
    project_path: Path,
    session_id: Optional[str] = None,
    turn: Optional[int] = None,
    turns: Optional[Sequence[int]] = None,
) -> List[ChapterChange]:
    """这次任务改了什么（逐章）：作者回看这一轮时必须看到**内容**，不是撤回计划。

    旧注释把这条视图说成"放宽闸门的底气"——那是放行判据时代的说法，判据已经删掉了
    （每一笔对已有章节正文的改动都落盘并留下一条账目，没有"静默直落"这条路了）。
    视图本身的意义不变，而且更吃重：改动既然先生效后过问，作者逐处看的就是这里算出的 diff。

    建立在 `describe_task` 之上（同一套归属判据、同一个落点），再对每章现算 diff。
    只读；重启即失效；不许有人往它写东西。
    """
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.chapter.chapter_index import ChapterIndex
    from app.tools.diff import compute_unified_diff, diff_stats

    report = describe_task(project_path, session_id=session_id, turn=turn, turns=turns)
    version_mgr = ChapterVersionManager(Path(project_path))
    index = ChapterIndex(Path(project_path))

    out: List[ChapterChange] = []
    for impact in report.touched:
        base = dict(
            chapter_no=impact.chapter_no,
            chapter_id=impact.chapter_id,
            title=impact.title,
            order=impact.order,
        )
        overwritten = tuple(
            sorted(set(impact.unowned_after_landing) | set(impact.foreign_after_landing))
        )

        if impact.action == "delete":
            # 本轮新建：全文就是改动，没有可比的基线（造假基线=说谎）
            entry = index.by_no(impact.chapter_no)
            content = ""
            if entry is not None and entry.path.exists():
                content = body_of(entry.path.read_text(encoding="utf-8"))
            out.append(
                ChapterChange(
                    kind="new_chapter",
                    content=content,
                    stats={"added": len(content.splitlines()), "removed": 0},
                    overwritten_after=overwritten,
                    **base,
                )
            )
            continue

        # ⚠️ 语义已翻面（`kind="pending"` / `pending_count` 两个名字沿用）：账目现在描述的是
        # **已经落盘、作者尚未处置**的改动，不再等于"磁盘未动"。
        # 但"这一章到底有没有被本轮动过"这条判据**不在视图里**：它由 `_analyze` 按归属快照判
        # （封条 `test_the_view_never_recomputes_a_landing_of_its_own` 不许这里自己算落点，
        # 否则 diff 与撤回各有一套"动手之前"）。新语义下一次任务常常既落盘又留账，
        # 那种章拿到的是 restore ⇒ 走下面的 diff 分支，净改动照样看得见，不会漏进这一支。
        if impact.action == "pending_only":
            # 读不出落点：只能给出还挂着几处未处置账目，不造假 diff
            out.append(
                ChapterChange(
                    kind="pending",
                    pending_count=len(impact.pending_proposals),
                    **base,
                )
            )
            continue

        # restore 支：diff(落点, 盘上正文)
        entry = index.by_no(impact.chapter_no)
        current = ""
        if entry is not None and entry.path.exists():
            current = body_of(entry.path.read_text(encoding="utf-8"))
        if impact.landing_version is None or not impact.landing_readable:
            out.append(
                ChapterChange(
                    kind="modified",
                    reason="baseline_missing",
                    overwritten_after=overwritten,
                    **base,
                )
            )
            continue
        snapshot = version_mgr.get_version_content(impact.chapter_id, impact.landing_version)
        if snapshot is None:
            # 判据说过 readable，但快照可能在两次读之间被淘汰——再问一次盘，宁缺勿假
            out.append(
                ChapterChange(
                    kind="modified",
                    base_version=impact.landing_version,
                    reason="baseline_missing",
                    overwritten_after=overwritten,
                    **base,
                )
            )
            continue
        diff = compute_unified_diff(body_of(snapshot), current, label=impact.chapter_id)
        out.append(
            ChapterChange(
                kind="modified",
                diff=diff,
                stats=diff_stats(diff),
                base_version=impact.landing_version,
                reason="" if diff else "unchanged",
                overwritten_after=overwritten,
                **base,
            )
        )
    return out
