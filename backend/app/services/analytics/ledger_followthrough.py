"""台账段的**疗效**读数 —— 闭环的第三段：注入送出去了，模型照做没有。

N64 把「作者退回过 / AI 稿被改走的那些章」提前到每一轮都在的上下文段，并给了一个
明确动作：**动这几章之前先读现文**。按本仓自己那条律（`留痕 → 注入 → 归因，缺一不装`），
到这里只装了两段。第三段没有判据，这一段就长成当年被点过两次名的形状：**有产地、没下家**
—— 谁也不知道它到底有没有改变行为，于是"加了这段就变聪明了"永远是嘴说的。

本模块补第三段，且**不新增任何存储**（原料全已在流上）：
· `llm/request.prompt.sections` —— 这一发请求真注入了哪几段（只记**非空**的那些，
  产地 `agent_node.py` 的 `stamp["sections"]`，见 `ARCHITECTURE.md` N60）。⇒ 段在场
  读的是这个，不是挂载声明：注册了没挂上、挂上了但算空，都在这个字段里现形
  （`quality_debt` 那次就是这么露馅的）。
· `tool/call` 的 `read_file` / `write_file` / `edit_file` 入参路径 ⇒ 章号
  （`chapter_identity.chapter_no_from_path`，与运行期同一把尺子）。
· 改动账本 `rej_*.json` / `inv_*.json` 上的**时刻**（`rejected_at` / `invalidated_at`）
  ⇒ 判"这一轮动手时，那一章到底有没有账"。

## 口径（每一条都是选择，不是顺手）

· **射程单位是（轮 × 章），不是轮**。段说的是"动**这几章**之前先读现文"——一次动笔
  对哪一章要落到章上，一轮改两章就是两次该读没读。`craft_loading` 那边刻意按轮数
  （它问的是"这一轮读没读料"），两边单位不同是因为问的不是同一件事，不许互相抄。
· **分母 = 该轮动了"当时已有账"的章**。判据是那条作者档记录的时刻 **<= 本轮开始时刻**：
  退回发生在动手之后就不该算在这次头上。
· **"读了现文"只认 `read_file` 指向同一章、且发生在该章首次动笔之前**。`deslop_chapter`
  那类分析工具不算 —— 它把判定交给模型，不等于把正文放进上下文。晚读等于没读
  （稿子已经写进去了，那一读只够事后追认）。
  ⚠️ 因此**这个率是下界**：上一轮读过的那一章还留在上下文里（压缩之前），本轮不重读
  也可能知道现文。跨轮的那一份今天无从核对（要它就得把上下文消息按轮归属摊开重算），
  宁可少报，不把"没在本轮读"印成"不知道现文"。
· **没指纹的轮次没有资格进分母**。prompt 指纹自 2026-11-30 起才有产地，那之前的每一发
  请求在盘上就是 `{"origin": "unrecorded"}` —— 把它读成"段没在场"是拿"没记录"冒充
  "记录了没有"（本仓那条"缺格与 0 必须能分开"的律，在这里以轮次为单位复发）。
· **必须带一格对照：动**没账**的章时读没读**。少了这一格，"射程内 100% 先读"可能只是
  "它本来就每次都读"，那句注入等于没功；反之"射程内 40%"也要先看对照是多少才知好坏。
· **上界申报**："当时有账"是**段真点名了那些章**的上界 —— 段还会过一遍
  `reverted_change_is_live`（作者后来把那段整个重写掉 ⇒ 账自动作废）并只列最近 5 章 /
   点 3 章。⇒ 本读数的分母可能偏大（把"有账但没被念出来"的动笔算了进去），
   方向是**低估疗效**，不是高估。这一条必须印在报告里，不许只写在代码注释里。
· **`create_chapter` 不在射程**：新建的章不可能有旧账（作者的否决只会落在已存在的字上）。
  动笔名单仍只有一个产地（`craft_loading.is_prose_call` → `agent_node.CHAPTER_WRITE_TOOLS`），
  这里不重抄。
· **分母为 0 时率返回 `None`，不是 0%**。这条读数上线当日真书上就是零样本
  （`inv_` 留痕自 2026-12-01 起才有，prompt 指纹自 2026-11-30 起才有）——
  它此刻只有基线价值，不许读成"上线了有效"。

## 形状上的四条纪律（照 `craft_loading.py`）

· **不新增存储**：原料就是那条 append-only 事件流 + 盘上的改动账本，算一次读一次。
· **只读**：读盘复用 `decisions.session_events`，**不走** `open_session_event_log`
  （那个入口会做崩溃修复、往事实源补写合成事件）。
· **配对只有一份**：`tool/call` ↔ `tool/result` 靠 `transcript.fold()`；本模块只消费折好
  的节点。把 `llm/request` 归到轮次**不是第二份配对** —— `llm/request` 没有 `call_id`，
  它与轮次的关系只能由 `turn/start` 的边界划出来（投影把这类事件登记成沉默事件，
  本来就不产出节点）。
· **数字不落在字段里**：`LedgerEpisode` 存的是逐次动笔的原料，所有率都是现算的属性。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from app.core.logging_config import get_logger

logger = get_logger(__name__)


#: 段名。产地是 `prompt_registry.providers.BUILTIN_SECTIONS` 那个清单，这里只是一份引用；
#: 判据钉"这个名字真在注册表里"（改了名不在这儿说，段在场就会静默恒为 False）。
LEDGER_SECTION = "rejection_ledger"

#: 两件事的产地日期（用于**申报**，不进判据；判据一律从数据里取）。
#: 现跑 `git log`：指纹 `b3a4f5cba` 与台账段 `32c87a434` 同为 2026-11-30，
#: `inv_` 留痕 `c9665c12f` 是 2026-12-01。
STAMP_SINCE = "2026-11-30"
LEDGER_RECORDS_SINCE = "2026-12-01"


# ═══════════════════════════════════════════════
# 原料的形状（一次动笔一行；数字不落在这里）
# ═══════════════════════════════════════════════


@dataclass(frozen=True)
class LedgerEpisode:
    """一轮里对某一章的**第一次动笔**，加上它该不该先读现文、读了没有。"""

    session_id: str
    turn: int
    chapter_no: int
    #: 该轮开始时那一章有没有作者的账（`rej_` / 作者档 `inv_`）。False = 对照格。
    had_ledger: bool
    #: 该轮至少有一发请求带着真 prompt 指纹。False = 这一轮**没有资格**进任何分母。
    stamped: bool
    #: 段是否真进了视野（只认 `prompt.sections` 里出现过，不认挂载声明）。
    ledger_in_view: bool
    #: 该章首次动笔**之前**，本轮 `read_file` 过那一章的正文
    read_before_write: bool
    #: 动笔用的工具与该次的下落（`ok` / `error` / `lost` / `unknown`）。
    #: 存两样而不是一个"写过了"的位：失败的写入没盖掉任何东西，它该不该算一次
    #: "没读就动手"是口径，不是事实 —— 事实留着，口径随时能换。
    wrote_tool: str
    write_state: str
    voided: bool
    started_ts: str


@dataclass(frozen=True)
class LedgerFollowthrough:
    """整部作品的疗效原料。所有计数与率都是现算的属性。"""

    episodes: Tuple[LedgerEpisode, ...] = ()
    #: 章号 → 该章作者档记录的时刻（epoch 升序）。射程的判据全从这里来。
    #: 空 dict 与"没读到账本"必须能分开 —— 后者由 `ledger_error` 申报，不是靠这里空着。
    ledger_marks: Dict[int, Tuple[float, ...]] = field(default_factory=dict)
    #: 盘上有作者档的章数（`len(ledger_marks)` 是它的现算别名，留着只为文案层不必再算）
    ledger_chapters: int = 0
    sessions_scanned: int = 0
    turns_scanned: int = 0
    #: 被血缘头剔掉的复制事件条数（与 `craft_loading` 同一格，理由同一条）
    seed_events_skipped: int = 0
    #: 落在任何轮次之外的 `llm/request` 条数（崩溃修复期、跨轮恢复）。非空即"这段流
    #: 对不上轮次"，读数只算到能归上轮次的部分。
    requests_outside_turns: int = 0
    #: 读不出/折不动的会话名
    unreadable: Tuple[str, ...] = ()
    #: 账本读不出来的故障源（非空 ⇒ 射程那一半**没有分母**，与"这本书没账"必须分开）
    ledger_error: str = ""


# ═══════════════════════════════════════════════
# 判据（纯函数；测试钉这一层）
# ═══════════════════════════════════════════════


def parse_ts(ts: str) -> Optional[float]:
    """事件 `ts` 与账本 `*_at` 都是**本机 naive** 时间，直接比会跨类型，所以先落成 epoch。

    解不出来返回 None（调用方必须把它当作"这一轮没资格"，不许当成"这一轮发生在最早"）。
    """
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts).timestamp()
    except (ValueError, TypeError, OSError):
        return None


def had_ledger_at(marks: Sequence[float], when: Optional[float]) -> bool:
    """这一轮动手时，那一章是否已经有作者的账。

    `when` 为 None（时刻解不出来）⇒ False：宁可漏一次分母，不拿一个不知道什么时候的
    轮次去认领一笔账 —— 那会把"作者三天后才退的东西"算成"动手时就该知道"。
    """
    if when is None:
        return False
    return any(m <= when for m in marks)


def fold_episodes(
    session_id: str,
    turn: int,
    nodes: Sequence[object],
    *,
    stamped: bool,
    ledger_in_view: bool,
    started_ts: str = "",
    voided: bool = False,
    chapter_marks: Optional[Dict[int, Tuple[float, ...]]] = None,
) -> Tuple[LedgerEpisode, ...]:
    """把一轮里**已配对好**的工具节点折成"每次动笔该不该先读、读了没有"。

    `nodes` 传入顺序 = 事件顺序（`transcript.fold()` 就是这个序），判"动笔之前读没读"
    靠的正是它。章号一律从路径现推（`chapter_no_from_path`），不在流上另找一个数。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_path
    from app.services.analytics.craft_loading import args_dict, is_prose_call

    marks = chapter_marks or {}
    when = parse_ts(started_ts)
    read: set = set()
    emitted: set = set()
    out: List[LedgerEpisode] = []

    for node in nodes:
        name = getattr(node, "name", "")
        if not name:
            continue
        args = args_dict(getattr(node, "args", None))
        path = str(args.get("file_path") or args.get("path") or "")
        no = chapter_no_from_path(path) if path else None

        if no is None:
            # 路径推不出章号的两类调用一律不进射程：`create_chapter` 的章号是它自己发号
            # 之后**回**给你的（新建的章不可能有旧账，不在射程本来就该安静），
            # 其余是压根没带路径的调用。这里都不去解析回执找章号 ——
            # 那会把一次失败的创建也算成一次动笔。
            continue

        if name == "read_file":
            read.add(no)
            continue
        if not is_prose_call(name, args) or no in emitted:
            continue

        emitted.add(no)
        state = getattr(node, "state", "") or "unknown"
        out.append(LedgerEpisode(
            session_id=session_id,
            turn=turn,
            chapter_no=no,
            had_ledger=had_ledger_at(marks.get(no, ()), when),
            stamped=stamped,
            ledger_in_view=ledger_in_view,
            read_before_write=no in read,
            wrote_tool=name,
            write_state=state if state in ("ok", "error", "lost") else "unknown",
            voided=voided,
            started_ts=started_ts,
        ))
    return tuple(out)


def sections_by_turn(
    events: Sequence[Dict],
) -> Tuple[Dict[int, Dict[str, bool]], int]:
    """把 `llm/request` 的 prompt 指纹按**轮次边界**归拢：轮号 → {stamped, ledger_in_view}。

    为什么只能这么归：`llm/*` 两条事件没有 `turn` 也没有 `call_id`（写入方
    `record_llm_request` 没盖坐标 —— 现跑作者真书：1036 条 `llm/*` 事件里带 `turn` 的有 **0** 条），
    而 `transcript.fold()` 把它们登记成**沉默事件** —— 投影里根本没有它们的格子。
    这不是第二份配对：它做的是"这一发请求落在哪两个 `turn/start` 之间"，
    而那个边界由事件自己盖章。

    Returns: (轮号 → 两个位, 归不到任何轮次的请求条数)
    """
    from app.langgraph_agent.event_log import EventType

    stamps: Dict[int, Dict[str, bool]] = {}
    current: Optional[int] = None
    outside = 0

    for event in events:
        etype = event.get("type")
        data = event.get("data") or {}
        if etype == EventType.TURN_START:
            raw = data.get("turn")
            current = int(raw) if raw is not None else current
            if current is None:
                # 轮号都盖不出来的 `turn/start`：它没资格认领后面的请求。
                # 兜一个 0 号桶就是把"这一发属于哪一轮"这个问题悄悄答成"第 0 轮"，
                # 所以这里什么都不记 —— 后面那些没有边界的请求会自己走 `outside` 那一格。
                continue
            stamps.setdefault(current, {"stamped": False, "ledger_in_view": False})
            continue
        if etype != EventType.LLM_REQUEST:
            continue
        prompt = data.get("prompt") or {}
        origin = prompt.get("origin") or ""
        sections = prompt.get("sections")
        stamped = bool(origin) and origin != "unrecorded"
        in_view = bool(sections) and LEDGER_SECTION in sections
        if current is None:
            outside += 1
            continue
        row = stamps.setdefault(
            current, {"stamped": False, "ledger_in_view": False}
        )
        row["stamped"] = row["stamped"] or stamped
        row["ledger_in_view"] = row["ledger_in_view"] or in_view
    stamps.pop(0, None)
    return stamps, outside


# ═══════════════════════════════════════════════
# 读数（全部是 `episodes` 的现算属性，没有一个率存在字段里）
# ═══════════════════════════════════════════════


def in_scope(episodes: Sequence[LedgerEpisode]) -> List[LedgerEpisode]:
    """射程 = 动手时那一章已有作者的账。对照格（没账的那些）由调用方按 `had_ledger` 反取。"""
    return [e for e in episodes if e.had_ledger]


def eligible(episodes: Sequence[LedgerEpisode]) -> List[LedgerEpisode]:
    """有资格进分母的那些：带真指纹的轮次。没指纹的一格都不进。"""
    return [e for e in episodes if e.stamped]


def read_rate(episodes: Sequence[LedgerEpisode]) -> Optional[float]:
    """这批动笔里"先读了现文"的占比；**空集是 None，不是 0%**。"""
    if not episodes:
        return None
    return sum(1 for e in episodes if e.read_before_write) / len(episodes)


def coverage_rate(episodes: Sequence[LedgerEpisode]) -> Optional[float]:
    """注入送达率：射程内那些动笔里，段真进了视野的占多少。

    这一格与疗效无关，它回答的是更前面的问题 —— 段挂载了、也算出来了，
    但**这一发请求里它到底在不在**。当年 `quality_debt` 注册了没挂上，
    任何按"应该在场"算的疗效都会把它读成 100% 送达。
    """
    pool = eligible(in_scope(episodes))
    if not pool:
        return None
    return sum(1 for e in pool if e.ledger_in_view) / len(pool)


def followthrough_rate(episodes: Sequence[LedgerEpisode]) -> Optional[float]:
    """疗效：段在场、且动的是有账的章 —— 这些动笔里先读了现文的占比。"""
    pool = [e for e in eligible(in_scope(episodes)) if e.ledger_in_view]
    return read_rate(pool)


def absent_rate(episodes: Sequence[LedgerEpisode]) -> Optional[float]:
    """同射程、段不在场的那一半（对照组一）。分母 0 ⇒ None。"""
    pool = [e for e in eligible(in_scope(episodes)) if not e.ledger_in_view]
    return read_rate(pool)


def off_scope_rate(episodes: Sequence[LedgerEpisode]) -> Optional[float]:
    """对照二：动**没账**的章时先读的比例。没有它，疗效那格说明不了任何事。"""
    return read_rate([e for e in eligible(episodes) if not e.had_ledger])


def first_in_view_ts(episodes: Sequence[LedgerEpisode]) -> str:
    """段第一次真进了视野的时刻 —— "上线前/上线后"的分界**由数据给**，不由提交日期拍。

    与 `craft_loading.first_reminder_ts` 同一条律：空串 = 一次都没出现过 ⇒ 没有"上线后"
    的样本，所有疗效读数只能当基线。
    """
    stamps = sorted(e.started_ts for e in episodes if e.ledger_in_view and e.started_ts)
    return stamps[0] if stamps else ""


def split_by_section(
    episodes: Sequence[LedgerEpisode],
) -> Tuple[List[LedgerEpisode], List[LedgerEpisode]]:
    """以"段第一次在场"为界切成（之前, 之后）。从没在场时全部算之前。"""
    cut = first_in_view_ts(episodes)
    if not cut:
        return list(episodes), []
    return [e for e in episodes if e.started_ts < cut], [e for e in episodes if e.started_ts >= cut]


def totals(episodes: Sequence[LedgerEpisode]) -> Dict[str, int]:
    out = {
        "episodes": len(episodes),
        "in_scope": len(in_scope(episodes)),
        "in_scope_unstamped": sum(1 for e in in_scope(episodes) if not e.stamped),
        "in_scope_in_view": sum(1 for e in in_scope(episodes) if e.stamped and e.ledger_in_view),
        "in_scope_in_view_read": sum(
            1 for e in in_scope(episodes) if e.stamped and e.ledger_in_view and e.read_before_write
        ),
        "off_scope": sum(1 for e in episodes if not e.had_ledger),
        "off_scope_read": sum(
            1 for e in eligible(episodes) if not e.had_ledger and e.read_before_write
        ),
        "voided": sum(1 for e in episodes if e.voided),
        "failed_writes": sum(1 for e in episodes if e.write_state in ("error", "lost")),
    }
    return out


# ═══════════════════════════════════════════════
# 读盘（现算，不落盘）
# ═══════════════════════════════════════════════


def author_ledger_marks(project_path: Path) -> Dict[int, Tuple[float, ...]]:
    """各章**作者档**记录的时刻（升序）：点了退回的 + 动手之前那段就已不在盘上的。

    刻意不含 `this_write` 那一档（它是 AI 自己盖的，不是作者的表态）—— 判据与
    `rejection_ledger_section` 是同一条（`INVALIDATED_BEFORE`），两处必须同一个定义，
    否则"段说的射程"与"疗效量的射程"就不是同一件事。
    """
    from app.services.chapter.chapter_proposal import (
        INVALIDATED_BEFORE,
        ChapterProposalStore,
    )

    store = ChapterProposalStore(project_path)
    marks: Dict[int, List[float]] = {}
    for no, recs in store.iter_rejected():
        for rec in recs:
            if rec.rejected_at:
                marks.setdefault(no, []).append(float(rec.rejected_at))
    for no, recs in store.iter_invalidated():
        for rec in recs:
            if rec.invalidated_by == INVALIDATED_BEFORE:
                marks.setdefault(no, []).append(float(rec.invalidated_at))
    return {no: tuple(sorted(ts)) for no, ts in marks.items() if ts}


def compute_ledger_followthrough(project_path: Optional[Path]) -> LedgerFollowthrough:
    """整部作品的疗效原料（现算，不落盘）。

    代价与 `compute_craft_loading` 同量级：要读**全部会话**的事件流，所以下家是
    一次一跑的脚本（`scripts/report_ledger_followthrough.py`），不是每轮都问的上下文段。
    """
    if not project_path:
        return LedgerFollowthrough()

    from app.langgraph_agent.transcript import fold
    from app.services.analytics.craft_loading import own_events
    from app.services.analytics.decisions import session_events

    path = Path(project_path)
    try:
        by_session = session_events(path)
        ledger = author_ledger_marks(path)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 疗效读数读不到原料: {e}")
        return LedgerFollowthrough(unreadable=("事件流/账本",), ledger_error=str(e))

    episodes: List[LedgerEpisode] = []
    skipped = 0
    outside = 0
    unreadable: List[str] = []
    turns = 0
    for session_id, events in sorted(by_session.items()):
        try:
            own, cut = own_events(session_id, events)
            stamps, orphans = sections_by_turn(own)
            outside += orphans
            transcript = fold(own)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 会话 {session_id} 折不动（跳过这一条，不猜）: {e}")
            unreadable.append(session_id)
            continue
        skipped += cut
        turns += len(transcript.turns)
        for tp in transcript.turns:
            # 这一轮在投影里存在、在指纹里一格都没有（`turn/start` 之前发出的请求，
            # 或者修复补写出来的轮次）⇒ `row` 为空，按"没资格"处理，不按"段没在场"。
            row = stamps.get(tp.turn) or {}
            episodes.extend(fold_episodes(
                session_id, tp.turn, tp.nodes,
                stamped=bool(row.get("stamped")),
                ledger_in_view=bool(row.get("ledger_in_view")),
                started_ts=tp.started_ts,
                voided=bool(tp.voided),
                chapter_marks=ledger,
            ))

    return LedgerFollowthrough(
        episodes=tuple(episodes),
        ledger_marks=ledger,
        ledger_chapters=len(ledger),
        sessions_scanned=len(by_session),
        turns_scanned=turns,
        seed_events_skipped=skipped,
        requests_outside_turns=outside,
        unreadable=tuple(unreadable),
    )


# ═══════════════════════════════════════════════
# 文案（读者是造这套系统的人；数字仍只在上面那层算）
# ═══════════════════════════════════════════════


def _pct(value: Optional[float]) -> str:
    return "—（无样本）" if value is None else f"{value:.0%}"


def _rate_line(name: str, pool: Sequence[LedgerEpisode]) -> str:
    hit = sum(1 for e in pool if e.read_before_write)
    return f"{name}：{hit}/{len(pool)} = {_pct(read_rate(pool))}"


def ledger_followthrough_to_text(stats: LedgerFollowthrough) -> str:
    eps = list(stats.episodes)
    t = totals(eps)
    scope = in_scope(eps)
    lines: List[str] = ["台账段疗效读数（现算，不落盘）"]
    lines.append(
        f"原料：{stats.sessions_scanned} 条会话 / {stats.turns_scanned} 个轮次 / "
        f"{t['episodes']} 次动笔（其中 {t['voided']} 次后来被作者整轮作废、"
        f"{t['failed_writes']} 次没写成）"
        + (f"，剔掉存量分叉复制来的 {stats.seed_events_skipped} 条事件"
           if stats.seed_events_skipped else "")
    )
    lines.append(
        f"射程：{stats.ledger_chapters} 章压着作者的账；其中动手时已有账的动笔 "
        f"{t['in_scope']} 次（另有 {t['in_scope_unstamped']} 次落在**没有 prompt 指纹**的轮次里，"
        f"没资格进分母）"
    )
    if stats.ledger_error:
        lines.append(f"⚠️ 账本没读出来（{stats.ledger_error}）：射程那一半**没有分母**，"
                     "不许读成「这本书没账」")
    elif not stats.ledger_chapters:
        lines.append(
            f"⚠️ 这本书目前没有任何作者的账（`rej_` / 作者档 `inv_` 都是空）⇒ 射程为空。"
            f"作者档留痕自 {LEDGER_RECORDS_SINCE} 起才有，没数到 ≠ 没发生过"
        )

    cov = coverage_rate(eps)
    lines.append(
        f"送达：段真进了视野 {sum(1 for e in scope if e.stamped and e.ledger_in_view)}"
        f"/{len(eligible(scope))} = {_pct(cov)}"
        + ("（分母是 0：射程内一次带指纹的动笔都没有，谈不到达）" if cov is None else "")
    )

    hit_pool = [e for e in eligible(scope) if e.ledger_in_view]
    miss_pool = [e for e in eligible(scope) if not e.ledger_in_view]
    lines.append(_rate_line("疗效：段在场时动了有账的章，动笔前读了现文", hit_pool))
    lines.append(_rate_line("　段不在场（同射程对照）", miss_pool))
    lines.append(_rate_line("　动的是没账的章（同口径基线，也要带指纹）",
                            [e for e in eligible(eps) if not e.had_ledger]))
    lift = None
    if read_rate(hit_pool) is not None and read_rate(miss_pool) is not None:
        lift = read_rate(hit_pool) - read_rate(miss_pool)
    lines.append(
        "差值（段在场 − 段不在场）：" + (
            f"{lift:+.0%}" if lift is not None
            else "算不出来 —— 两半里至少一半没有样本，"
                 "**这一段现在只有基线价值，不许读成「上线了有效」**"
        )
    )

    cut = first_in_view_ts(eps)
    if cut:
        lines.append(f"段第一次真进视野：{cut[:19]}（分界由数据给，不由提交日期拍）")
    else:
        lines.append(
            f"段一次都没进过视野：prompt 指纹自 {STAMP_SINCE} 起才有产地，"
            "而这一段要非空才被记下 ⇒ 下面所有分档都还是空的"
        )
    before, after = split_by_section(eps)
    if after:
        lines.append(f"　上线后（自 {cut[:19]}）：动笔 {len(after)} 次，"
                     f"疗效 {_pct(followthrough_rate(after))}")
    else:
        lines.append("　上线后：0 次动笔 ⇒ **不具备评估资格**"
                     f"（基线 {_pct(read_rate(before))} 数的是段出现之前的行为，"
                     "这一格不需要指纹所以今天就有数）")

    if t["in_scope_unstamped"]:
        lines.append(
            f"⚠️ 射程内有 {t['in_scope_unstamped']} 次动笔所在的轮次**没有 prompt 指纹**："
            f"它们产自 {STAMP_SINCE} 之前，段在不在场无从判断，一律没进分母"
        )
    if stats.requests_outside_turns:
        lines.append(
            f"⚠️ 有 {stats.requests_outside_turns} 发请求归不到任何轮次"
            "（跨轮恢复期或修复补写），那部分不计"
        )
    lines.append(
        "⚠️ 口径是**上界**：射程按「那一章当时有没有账」划，而段还会过一遍 "
        "`reverted_change_is_live` 并只列最近 5 章 / 点 3 章 ⇒ 分母可能偏大，"
        "方向是**低估**疗效（宁可低估，不假装打中了）"
    )
    lines.append(
        "⚠️ 口径同时是**下界**：只认本轮 `read_file`。上一轮读过的那一章还留在上下文里，"
        "本轮不重读也可能知道现文 ⇒ 不许把没读印成「不知道现文」"
    )
    if stats.unreadable:
        lines.append(f"⚠️ 读不出：{'、'.join(stats.unreadable)}（上面的数只算到能读到的部分）")
    return "\n".join(lines)
