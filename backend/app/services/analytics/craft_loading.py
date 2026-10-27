"""工艺料的装载读数 —— §E6 第二刀那句话的**下家**。

**为什么要有这一层**：第二刀把「本轮读没读过写作规则」变成了事件流上可折的事实，
并在写正文回执尾部说出来。但它刻意没做另一半（登记在 `docs/harness-alignment.md`
§E6 第二刀「这一刀没做的事」）：**没人统计它**。于是那两条关键读数至今只存在于
一次性探针里，探针跑完就没了 —— 而这一刀唯一要回答的问题恰好是"这条提醒到底有没有
把 27.3% 抬起来"。没有可重算的读数，那句"上线了就有效"就只是愿望。

⇒ 本模块把探针变成投影：**同样的原料，随时能重算，且换个人跑得到同一个数**。

## 口径（每一条都是选择，不是顺手）

· **分母是"动笔的轮次"**，不是"所有轮次"。查资料、改大纲、被闸门扣住的轮次不该进分母 ——
  分母错了，率就没有解释力。
· **动笔 = 调用过 `CHAPTER_WRITE_TOOLS` 里那三个工具且指向某一章正文**。名单的唯一产地在
  `agent_node.CHAPTER_WRITE_TOOLS`，这里只引用不重抄。为什么不只按 `args.file_path` 判
  （探针当初就是这么判的）：**`create_chapter` 根本没有 `file_path` 参数**，按入参判就把它
  整个漏掉 —— 那个盲区在今天的真实数据上恰好没造成差别（见 §E6 读数那节的对账），
  但"今天没踩到"不是口径，是运气。
· **一轮只数一次**（率的分母是轮次，一次读料不会因为读了五份算成 500%）。
  每份料的被读次数则按**次**计，那是另一张表、另一件事（第三刀要去留哪几份料的证据）。
· **"读过"分三档一起报**：本轮读过 `rules/`（提醒真正管的那一档）、本轮读过任何工艺料
  （含 `refs/`，当初那个 27.3% 的口径）、**首次动笔之前**就读过（严格档）。
  只报一个数就会有人替另一个数做决定；当初这两个数在这批数据上同值，那也只是巧合。
· **分叉（fork）的复制前缀必须剔掉**。一份会话分叉出去时是把父本事件**逐字复制**过去的
  （保留原 `seq`，见 `event_log.fork`），不去重就是把同一段历史数两三遍。剔法不靠内容
  签名猜，用血缘头里那格 `boundary_seq`：`seq <= boundary_seq` 的事件不是这一条会话自己
  发生的。这条纪律的价值当场兑现了一次 —— 去重后 `rules/` 被读 **9** 次、`refs/` **3** 次，
  而第二刀那晚登记的是 **13 / 5**（那是没去重的数，已订正）。
· **动笔之后的下落也报**（待审 / 落盘 / 失败）。"停在待审"的判据用
  `chapter_proposal.PROPOSAL_MARKER` 这个既有字符串契约（运行层认闸门用的是同一个），
  不另发明一套说法。这一格是第二刀那条设计依据（"闸门那条路最常走"）的持续可复核版本。

## 形状上的四条纪律（前三条照 `decisions.py`，第四条是本模块特有）

· **不新增存储**：原料就是那条 append-only 事件流（跨全部会话文件），算一次读一次。
· **只读**：读盘复用 `decisions.session_events`（本地裸 JSONL 解析），**不走**
  `open_session_event_log` —— 那个入口会做崩溃修复、往事实源补写合成事件。
· **配对只有一份**：`tool/call` 与 `tool/result` 靠 `call_id` 配对，这件事的唯一实现是
  `transcript.fold()`（`event_log.trajectory()` 就因为自己写过一份配对被登记过）。
  本模块只把折叠好的节点拿来用，不自己配对。
· **数字不落在字段里**：`CraftLoading` 存的是**原料**（一轮一条 `TurnRecord`），所有计数与
  率都是现算的属性。存一份算好的数 = 让它和原料分叉（换一批事件、改一次口径，
  旧数还挂在那里）。同理，**分母为 0 时率返回 `None` 而不是 0%** —— "没数据"与
  "数据是零"是两个事实（`decisions.rejection_rate` 同一纪律）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ═══════════════════════════════════════════════
# 原料的形状（一轮一行；数字不落在这里）
# ═══════════════════════════════════════════════


#: 一次动笔的下落。`unknown` = 调用发生了但没收到回执（崩溃/未收尾的那一轮）——
#: 它**照样算一次动笔**（模型确实写了那段），但不许被算进"落盘"那一格。
OUTCOMES = ("pending", "landed", "failed", "unknown")


@dataclass(frozen=True)
class TurnRecord:
    """一个用户轮里与"读没读料、动没动笔"有关的事实（按发生顺序折叠出来的）。"""

    session_id: str
    turn: int
    started_ts: str = ""
    voided: bool = False
    #: 动笔事件 `(工具名, 下落)`，按发生顺序。下落 ∈ `OUTCOMES`。
    #: **存事件不存计数**：`create_chapter` 建新章根本不过闸门，把它和"改已有正文"混在
    #: 一个分母里算待审率，就是 §E5 那个 90% 与 §E6 第二刀补对不上账的原因 ——
    #: 射程不同的两种动笔必须能分开数，所以原料里得留着工具名，而不是只留四个总数。
    prose_events: Tuple[Tuple[str, str], ...] = ()
    #: 本轮读过的工艺料路径，**按发生顺序、含重复**（顺序用来判"首次动笔之前"）
    craft_reads: Tuple[str, ...] = ()
    #: 第一次动笔之前读过的那几份（`craft_reads` 的前缀切片）
    reads_before_first_prose: Tuple[str, ...] = ()
    #: 这一轮被系统提醒过（回执尾部那句话在场）
    reminded: bool = False
    #: 提醒之后本轮真的又读了 `rules/`（这条是疗效本身，不是次数的副产品）
    read_rules_after_reminder: bool = False
    #: 被提醒的那次回执行裁过尾部 ⇒ 标记可能被裁掉 ⇒ 提醒次数只能算**下界**
    reminder_mark_maybe_lost: bool = False


@dataclass(frozen=True)
class CraftLoading:
    """整部作品的装载原料。计数与率都是从这里现算的属性。"""

    turns: Tuple[TurnRecord, ...] = ()
    #: 盘上有哪些料（`refs/…`、`rules/…`）—— "从未被读" 那张表的另一半，由读盘层给
    catalog: Tuple[str, ...] = ()
    #: 被血缘头剔掉的复制事件条数（分叉越多这个数越大，它是"为什么不数全文件"的凭据）
    seed_events_skipped: int = 0
    #: 读盘时坏掉/读不到的会话名（非空时上面那份数只算到能读到的部分）
    unreadable: Tuple[str, ...] = ()
    sessions_scanned: int = 0


# ═══════════════════════════════════════════════
# 判据（纯函数；测试钉这一层）
# ═══════════════════════════════════════════════


def _args_dict(raw: Any) -> Dict[str, Any]:
    """`arguments` 实测是 dict，但流上没有 schema 保证它是 —— 读成字符串时解一遍再判。

    为什么本地重写而不复用 `craft.loading._paths_in_read_calls`：那边是**运行期热路径**
    上的折叠（每次写正文都要问一遍），这里是离线读数，两者的取法不同（那边只取
    `read_file`，这边要取三种写章工具的入参与出参）。
    """
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _call_path(args: Dict[str, Any]) -> str:
    return str(args.get("file_path") or args.get("path") or "")


def is_prose_call(name: str, args: Dict[str, Any]) -> bool:
    """这次调用算不算"动正文的笔"。

    `create_chapter` 不看路径 —— 它没有 `file_path` 参数，路径是它自己发号之后**回**给你的
    （判据同 `agent_node._chapter_write_effect` 那段教训：从入参反推必然得 None，
    于是整块静默跳过，而没有任何一处会报错）。
    """
    from app.langgraph_agent.nodes.agent_node import CHAPTER_WRITE_TOOLS
    from app.services.chapter.chapter_identity import chapter_no_from_path

    if name not in CHAPTER_WRITE_TOOLS:
        return False
    if name == "create_chapter":
        return True
    p = _call_path(args)
    if not p:
        return False
    return chapter_no_from_path(p) is not None


def _is_pending_result(result: Optional[str]) -> bool:
    """停在待审（审阅闸门扣住，一个字都没落盘）—— 用的是运行层同一个字符串契约。"""
    from app.services.chapter.chapter_proposal import PROPOSAL_MARKER

    return bool(result) and str(result).startswith(PROPOSAL_MARKER)


def fold_turn(
    session_id: str,
    turn: int,
    nodes: Iterable[Any],
    *,
    started_ts: str = "",
    voided: bool = False,
) -> TurnRecord:
    """把一轮里**已经配对好**的工具节点折成 `TurnRecord`。

    `nodes` 就是 `transcript.fold()` 折出来的 `ToolNode`（配对靠 `call_id`，那份实现只有一
    个家，这里不重做）。**传入顺序 = 事件顺序**：判"首次动笔之前读没读"靠的就是这个顺序。

    ⚠️ 一个已知损失：投影里的 `result` 只留 600 字（`transcript._RESULT_INLINE_MAX`），
    而事件流存 4000 字。那句话挂在回执**尾部**，尾部正是先被裁掉的一段 ——
    所以被裁的那些次只算"提醒过**至少**这么多次"，并在 `reminder_mark_maybe_lost` 里申报。
    宁可报下界，不猜"它大概在那儿"。
    """
    from app.services.craft.loading import CRAFT_PREFIXES, REMINDER_MARK

    reads: List[str] = []
    rule_indices: List[int] = []      # 读 `rules/` 在 `reads` 里的下标（用来判"提醒之后有没有补读"）
    prose: List[Tuple[str, str]] = []
    reminded = False
    remind_after = -1                 # 提醒出现时已经发生过几次读料
    lost_tail = False
    first_prose_at: Optional[int] = None

    for node in nodes:
        name = getattr(node, "name", "")
        state = getattr(node, "state", "")
        args = _args_dict(getattr(node, "args", None))
        result = str(getattr(node, "result", "") or "")
        p = _call_path(args)

        if name == "read_file" and p.startswith(CRAFT_PREFIXES):
            if p.startswith("rules/"):
                rule_indices.append(len(reads))
            reads.append(p)
        elif is_prose_call(name, args):
            if first_prose_at is None:
                first_prose_at = len(reads)
            if state == "ok":
                held = _is_pending_result(result)
                prose.append((name, "pending" if held else "landed"))
                if bool(getattr(node, "result_truncated", False)) and REMINDER_MARK not in result:
                    lost_tail = True
            elif state in ("error", "lost"):
                prose.append((name, "failed"))
            else:
                prose.append((name, "unknown"))

        if REMINDER_MARK in result:
            reminded = True
            remind_after = len(reads)

    before = reads[: first_prose_at if first_prose_at is not None else len(reads)]
    return TurnRecord(
        session_id=session_id,
        turn=turn,
        started_ts=started_ts,
        voided=voided,
        prose_events=tuple(prose),
        craft_reads=tuple(reads),
        reads_before_first_prose=tuple(before),
        reminded=reminded,
        read_rules_after_reminder=reminded and any(i >= remind_after for i in rule_indices),
        reminder_mark_maybe_lost=lost_tail,
    )


# ═══════════════════════════════════════════════
# 读数（全部是 `turns` 的现算属性，没有一个数字存在字段里）
# ═══════════════════════════════════════════════


def _prose(turns: Sequence[TurnRecord]) -> List[TurnRecord]:
    return [t for t in turns if t.prose_events]


def outcome_totals(turns: Sequence[TurnRecord]) -> Dict[str, int]:
    """动笔的下落。四个键**恒在**（没发生过的那种也是 0，不是缺格）——
    缺格与零在两处会被读成同一件事，而"没统计到"和"统计到没有"必须能分开。
    """
    out: Dict[str, int] = {k: 0 for k in OUTCOMES}
    for t in _prose(turns):
        for _tool, outcome in t.prose_events:
            out[outcome] = out.get(outcome, 0) + 1
    return out


def outcomes_by_tool(turns: Sequence[TurnRecord]) -> Dict[str, Dict[str, int]]:
    """下落**按工具摊开**。这张表不是加分项，是这条读数的分母能对上账的唯一凭据：
    `create_chapter` 建新章不过审阅闸门，把它和"改已有正文"合在一个分母里算待审率，
    算出来的那个百分比没有任何一句真话可说。
    """
    out: Dict[str, Dict[str, int]] = {}
    for t in _prose(turns):
        for tool, outcome in t.prose_events:
            bucket = out.setdefault(tool, {})
            bucket[outcome] = bucket.get(outcome, 0) + 1
    return out


def rules_rate(turns: Sequence[TurnRecord]) -> Optional[float]:
    """动笔轮次里本轮读过 `rules/` 的比例；**没有动笔轮次时是 None，不是 0%**。"""
    prose = _prose(turns)
    if not prose:
        return None
    return sum(1 for t in prose if any(r.startswith("rules/") for r in t.craft_reads)) / len(prose)


def any_craft_rate(turns: Sequence[TurnRecord]) -> Optional[float]:
    """同上，但分子含 `refs/`（当初那个 27.3% 用的是这一档）。"""
    prose = _prose(turns)
    if not prose:
        return None
    return sum(1 for t in prose if t.craft_reads) / len(prose)


def read_before_prose_rate(turns: Sequence[TurnRecord]) -> Optional[float]:
    """严格档：首次动笔**之前**就读过料。这一档才配叫"装载"，晚读等于没读。"""
    prose = _prose(turns)
    if not prose:
        return None
    return sum(1 for t in prose if t.reads_before_first_prose) / len(prose)


def reminder_response_rate(turns: Sequence[TurnRecord]) -> Optional[float]:
    """疗效：被提醒的那些轮里，后来真的去读 `rules/` 的占多少。

    分母是被提醒过的**动笔轮次**。一次都没提醒 ⇒ `None`（不是 0%）——
    第二刀刚落地时必然走这一支，那句"上线了就有效"在这里连被误读的机会都没有。
    """
    hit = [t for t in _prose(turns) if t.reminded]
    if not hit:
        return None
    return sum(1 for t in hit if t.read_rules_after_reminder) / len(hit)


def first_reminder_ts(turns: Sequence[TurnRecord]) -> str:
    """第一条提醒真实出现的时刻 —— "上线前/上线后"的分界**由数据给**，不由提交日期拍。

    为什么不写死发版时间：这条流里出现那句话的那一刻，才是它开始影响行为的那一刻。
    空串 = 一次都没出现（那就没有"上线后"的样本，读数只能当基线用）。
    """
    stamps = sorted(t.started_ts for t in turns if t.reminded and t.started_ts)
    return stamps[0] if stamps else ""


def split_by_reminder(
    turns: Sequence[TurnRecord],
) -> Tuple[List[TurnRecord], List[TurnRecord]]:
    """以首条提醒为界切成（之前, 之后）。没有提醒时全部算"之前"。"""
    cut = first_reminder_ts(turns)
    if not cut:
        return list(turns), []
    return [t for t in turns if t.started_ts < cut], [t for t in turns if t.started_ts >= cut]


def reads_by_file(turns: Sequence[TurnRecord]) -> Dict[str, int]:
    """每份料被读的次数（按次计，含同一轮里重复读 —— 这张表回答"哪几份真的有人读"）。"""
    out: Dict[str, int] = {}
    for t in turns:
        for p in t.craft_reads:
            out[p] = out.get(p, 0) + 1
    return out


def never_read(turns: Sequence[TurnRecord], catalog: Sequence[str]) -> Tuple[str, ...]:
    """盘上有、事件流里从没读过的料。`catalog` 为空时返回空表 —— 没清单就不许说"没人读"。"""
    seen = set(reads_by_file(turns))
    return tuple(sorted(p for p in catalog if p not in seen))


def totals(turns: Sequence[TurnRecord]) -> Dict[str, int]:
    """摊平的计数（动笔次数、各下落、被提醒、提醒后补读、尾部可能被裁）。"""
    prose = _prose(turns)
    out = outcome_totals(turns)
    return {
        "turns": len(turns),
        "prose_turns": len(prose),
        "voided_prose_turns": sum(1 for t in prose if t.voided),
        "prose_calls": sum(len(t.prose_events) for t in prose),
        "pending": out["pending"],
        "landed": out["landed"],
        "failed": out["failed"],
        "unknown": out["unknown"],
        "reminded_turns": sum(1 for t in prose if t.reminded),
        "followed_turns": sum(1 for t in prose if t.reminded and t.read_rules_after_reminder),
        "mark_maybe_lost": sum(1 for t in turns if t.reminder_mark_maybe_lost),
    }


# ═══════════════════════════════════════════════
# 读盘（原料就是 decisions 那一层已经在读的事件流，不另开路径）
# ═══════════════════════════════════════════════


def craft_catalog() -> Tuple[str, ...]:
    """盘上有哪些料（`refs/xxx.md` + `rules/xxx.json`）。目录的唯一产地是 `REFS_DIRS`。"""
    from app.tools.atomic.file_tools import REFS_DIRS

    out: List[str] = []
    for prefix, base in sorted(REFS_DIRS.items()):
        try:
            out.extend(f"{prefix}/{p.name}" for p in sorted(Path(base).glob("*")))
        except OSError as e:
            logger.warning(f"⚠️ 内置知识库清单读不到（{base}）: {e}")
    return tuple(out)


def own_events(session_id: str, events: Sequence[Dict]) -> Tuple[List[Dict], int]:
    """剔掉这一条会话从父本**逐字复制**来的那段前缀。

    判据是血缘头里的 `boundary_seq`（`event_log.fork` 把复制边界落成**具体 seq**，正是为了
    这一刻能被读出来），不是内容签名 —— 按签名去重那份探针跑过一次，代价是"看着像去重了"
    而实际去掉了什么没人能复核。

    Returns: (这一条会话自己发生的事件, 剔掉的条数)
    """
    if not events:
        return [], 0
    from app.langgraph_agent.event_log import read_lineage

    lineage = read_lineage(session_id, events[0])
    boundary = lineage.get("boundary_seq")
    if not lineage.get("forked") or not isinstance(boundary, int):
        return list(events), 0
    # 血缘头（`session/created`，seq=0）**不是复制来的**：它说的是"我是一次分叉"，
    # 属于这一条会话自己。把它一起剔掉，`seed_events_skipped` 就会每条分叉虚高一格。
    own = [e for e in events
           if e.get("type") == "session/created" or e.get("seq", 0) > boundary]
    return own, len(events) - len(own)


def compute_craft_loading(project_path: Optional[Any]) -> CraftLoading:
    """整部作品的装载原料（现算，不落盘）。

    代价说在前面：这条路径要读**全部会话**的事件流（真实作品实测单条最大 12 MB），
    比运行期那句提醒贵得多 —— 提醒只看尾部 2 MB 窗口（`event_log.tail_events`）。
    所以它的下家是一次一跑的脚本，不是每一轮都问一遍的上下文段：贵的读数不该上热路径。
    """
    if not project_path:
        return CraftLoading()
    from app.langgraph_agent.transcript import fold
    from app.services.analytics.decisions import session_events

    path = Path(project_path)
    try:
        by_session = session_events(path)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 装载读数读不到事件流: {e}")
        return CraftLoading(unreadable=("事件流",))

    records: List[TurnRecord] = []
    skipped = 0
    unreadable: List[str] = []
    for session_id, events in sorted(by_session.items()):
        try:
            own, cut = own_events(session_id, events)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 会话 {session_id} 折不动（跳过这一条，不猜）: {e}")
            unreadable.append(session_id)
            continue
        skipped += cut
        transcript = fold(own)
        for t in transcript.turns:
            records.append(fold_turn(
                session_id, t.turn, t.nodes,
                started_ts=t.started_ts, voided=bool(t.voided),
            ))
    return replace(
        CraftLoading(
            turns=tuple(records),
            catalog=craft_catalog(),
            seed_events_skipped=skipped,
            sessions_scanned=len(by_session),
        ),
        unreadable=tuple(unreadable),
    )


# ═══════════════════════════════════════════════
# 文案（读者是造这套系统的人；数字仍只在上面那层算）
# ═══════════════════════════════════════════════


def _pct(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.1%}"


def _line(name: str, turns: Sequence[TurnRecord]) -> str:
    prose = _prose(turns)
    hit = sum(1 for t in prose if any(r.startswith("rules/") for r in t.craft_reads))
    any_hit = sum(1 for t in prose if t.craft_reads)
    before = sum(1 for t in prose if t.reads_before_first_prose)
    return (
        f"{name}：动笔 {len(prose)} 轮 / 共 {len(turns)} 轮"
        f"｜读过 rules/ {hit} = {_pct(rules_rate(turns))}"
        f"｜读过任何料 {any_hit} = {_pct(any_craft_rate(turns))}"
        f"｜动笔前就读 {before} = {_pct(read_before_prose_rate(turns))}"
    )


#: 「由代码替它读」那一支的重新评估阈值。它是 §E6 第二刀留下的**决策阈值**，
#: 不是读数 —— 但它落在读数这一层才有可执行的形状（分母 = 上线后的动笔轮次）。
REASSESS_BELOW = 0.5


def _reassessment_line(turns: Sequence[TurnRecord], after: Sequence[TurnRecord]) -> str:
    """那条「再谈由代码替它读」的触发条件，**必须有机器可读的下家**。

    §E6 第二刀留了一句「若这刀上线后读规则率仍 < 50% 再谈'由代码替它读'」。它当时只写在文档里，
    于是任何时刻拿任何一个数都能读成"满足/不满足" —— 实测基线 `rules_rate` 是 22.7%，看着已经
    低于 50% 了，但那**全是提醒出现之前的行为**：上线后的样本是 0 轮。拿它去触发那条决策，
    是「拿愿望当结论」的镜像错误 —— **拿基线当疗效**（登记 `ARCHITECTURE.md` N31）。
    ⇒ 所以分母写死成 `first_reminder_ts` 切出来的那一段，且**没样本时当场说"不具备评估资格"**，
    而不是留一个 `None` 让读的人自己决定它算不算。
    """
    if not after:
        return (
            f"重新评估门槛：上线后的 rules 率 < {REASSESS_BELOW:.0%} 才谈「由代码替它读」"
            f"｜上线后样本 0 轮 ⇒ **不具备评估资格**"
            f"（基线 {_pct(rules_rate(turns))} 数的是提醒出现之前的行为，不许拿来触发这条）"
        )
    rate = rules_rate(after)
    verdict = "已达条件，可以谈这一支" if rate is not None and rate < REASSESS_BELOW else "未达条件"
    return (
        f"重新评估门槛：上线后的 rules 率 < {REASSESS_BELOW:.0%} 才谈「由代码替它读」"
        f"｜上线后 {_pct(rate)} ⇒ {verdict}"
    )


def craft_loading_to_text(stats: CraftLoading) -> str:
    turns = list(stats.turns)
    t = totals(turns)
    before, after = split_by_reminder(turns)
    cut = first_reminder_ts(turns)

    lines: List[str] = ["工艺料装载读数（现算，不落盘）"]
    lines.append(
        f"原料：{stats.sessions_scanned} 条会话事件流 / {t['turns']} 个轮次"
        + (f"（剔掉分叉复制来的 {stats.seed_events_skipped} 条事件）"
           if stats.seed_events_skipped else "")
    )
    lines.append(_line("全部", turns))
    if after:
        lines.append(_line(f"提醒上线后（自 {cut[:19]}）", after))
        lines.append(_line("提醒上线前", before))
    else:
        lines.append(
            "提醒上线后：无样本 —— 这条提醒**还一次都没真的出现过**，"
            "所以它此刻只有基线价值，不许读成'上线了有效'"
        )

    resp = reminder_response_rate(turns)
    lines.append(
        f"疗效：被提醒 {t['reminded_turns']} 轮，其中本轮补读 rules/ "
        f"{t['followed_turns']} 轮 = {_pct(resp)}"
        + ("（分母是 0：连一次都没触发，谈不上响应）" if t["reminded_turns"] == 0 else "")
    )
    lines.append(_reassessment_line(turns, after))
    if t["mark_maybe_lost"]:
        lines.append(
            f"⚠️ 有 {t['mark_maybe_lost']} 轮回执尾部被裁过：那句话在尾部，"
            f"所以**上面的提醒次数是下界**（宁可少报，不猜）"
        )
    lines.append(
        f"动笔下落：{t['prose_calls']} 次调用 —— "
        f"停在待审 {t['pending']} / 落盘 {t['landed']} / 失败 {t['failed']}"
        + (f" / 无回执 {t['unknown']}" if t["unknown"] else "")
        + (f"；其中 {t['voided_prose_turns']} 轮后来被作者作废"
           if t["voided_prose_turns"] else "")
    )
    by_tool = outcomes_by_tool(turns)
    for tool in sorted(by_tool):
        row = by_tool[tool]
        called = sum(row.values())
        lines.append(
            f"  {tool:<14} 共 {called:>3} 次："
            f"待审 {row.get('pending', 0)}、落盘 {row.get('landed', 0)}、"
            f"失败 {row.get('failed', 0)}"
            + (f"、无回执 {row['unknown']}" if row.get("unknown") else "")
        )

    counts = reads_by_file(turns)
    lines.append("每份料被读次数（这张表才是'哪几份真有人读'的证据）：")
    if counts:
        for name, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"  {c:>3}  {name}")
    else:
        lines.append("    （一次都没读过）")
    if stats.catalog:
        missing = never_read(turns, stats.catalog)
        lines.append(
            f"从未被读：{len(missing)}/{len(stats.catalog)} 份"
            + (f" —— {'、'.join(missing)}" if missing else "")
        )
    else:
        lines.append("从未被读：无从谈起（内置知识库清单没读到，不猜有几份）")
    if stats.unreadable:
        lines.append(
            f"⚠️ 读不出：{'、'.join(stats.unreadable)}（上面的数只算到能读到的部分）"
        )
    return "\n".join(lines)
