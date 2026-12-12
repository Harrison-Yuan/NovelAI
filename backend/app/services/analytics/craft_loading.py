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
  （保留原 `seq`），不去重就是把同一段历史数两三遍。分叉入口已于 2026-11 下线，
  但**盘上已有的那种文件仍要按血缘头去重**，否则读数会把存量会话的历史数重。
  剔法不靠内容签名猜，用血缘头里那格 `boundary_seq`：`seq <= boundary_seq` 的事件不是这一条会话自己
  发生的。这条纪律的价值当场兑现了一次 —— 去重后 `rules/` 被读 **9** 次、`refs/` **3** 次，
  而第二刀那晚登记的是 **13 / 5**（那是没去重的数，已订正）。
· **动笔之后的下落也报**（落盘 / 失败 / 未收尾）。旧语义里这里还有一档"停在待审"，判据是
  `chapter_proposal.PROPOSAL_MARKER` 那个字符串契约（回执以它起头 = 闸门把这次写入扣住了）。
  闸门已随 2026-11-10 那次语义翻转删除：**每一次成功的写正文都真的落了盘**，那个前缀再也没有
  生产者，`_is_pending_result` 与它的调用点一起删了。`OUTCOMES` 里 `pending` 那一格留着，只为
  让 `outcome_totals` 的四键形状不漂（它从此**恒为 0**）。
  ⚠️ 代价要说清：跨这条界比"待审率"没有意义 —— 翻转之前那些确实停在待审的写入，今天一律
  折成 `landed`。这一格读数在 2026-11-10 之前与之后不是同一个口径，要查旧档只能读事件流里
  回执的原文。第二刀那条设计依据（"闸门那条路最常走"）到此**不再可复核**，它已被换掉的行为
  本身作废。
· **镜子（自我评估工具）按"射程"分档，名单从注册表现拉**。见下面 `MIRROR_TIERS`：
  判据 T45 钉"四档的并集 == `ToolCategory.INSPECT` 全集"，所以这不是手抄的清单，
  是一条会被机器核对的映射 —— 新增一个分析类工具就必须当场决定它算哪一档。
  **只有回执 `ok` 才算照过镜子**：`error`/`lost` 让它冒充"评估过了"，正是这条读数
  自己的失效模式（§E4 那条"把没测到印成测到 0"同族）。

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
#: ⚠️ `pending` 那一档**再也没有生产者**（闸门已删，成功的写入就是落盘的写入），
#: 留着它只为 `outcome_totals` 的四键形状不漂；它恒为 0，跨 2026-11-10 比较它没有意义。
OUTCOMES = ("pending", "landed", "failed", "unknown")

#: 一次镜子调用的下落，直接沿用 `transcript.ToolNode.state` 的四个取值
#: （`running` 折成 `unknown`）。为什么不另发明一套说法：这份原料的 state 只有一个产地。
MIRROR_OUTCOMES = ("ok", "error", "lost", "unknown")

#: 分析类工具的**射程分档**。名单的产地是注册表里的 `ToolCategory.INSPECT`（现拉，见
#: `inspect_tools()`），这四档的并集必须等于那个全集 —— 判据 T45 每次核对。
#:
#: 为什么只把前两档叫"镜子"：`稿级/书级` 是**对本作品已写内容给出判定**的工具，
#: 也就是模型那句"我检查过了"在盘上唯一的凭据。剩下两档不是镜子但必须一起数，
#: 否则读数为 0 时没人能分清"没人评估"与"评估的前置条件没满足"：
#: · `索引基建` 是镜子的**前置条件**（`analyze_structure` 没有 L1 直接报错），
#:   它被调多少次说明"料在不在/谁在造料"，不说明"有没有回看过"。
#: · `射程不同` 那两个是一次性导入与读市场（对象不是自己的稿），0 次不算病 ——
#:   把它们混进镜子率里就是把分母搞错，而分母错了率就没有解释力（本模块第一条口径）。
MIRROR_TIERS: Dict[str, Tuple[str, ...]] = {
    "稿级镜子": ("deslop_chapter",),
    "书级镜子": ("analyze_structure",),
    "索引基建": ("extract_chapter_l1", "index_status"),
    "射程不同": ("reverse_import", "scan_market"),
}

#: 真正算"照过镜子"的那两档。
MIRROR_TIERS_USED = ("稿级镜子", "书级镜子")


def inspect_tools() -> Tuple[str, ...]:
    """分析类工具名单的**产地**（注册表现拉，不写死）。

    为什么要现拉：这一族清单已经在文档里抄出过两次漂移（§E6 第二刀补的 13/5、
    第三刀·第一口的两处悬空引用）。类别是 `ToolSpec` 上的字段，有产地就必须从产地取。

    ⚠️ 注册表没装载时这里返回空元组 —— 那是**真话**（"这一层现在拉不到名单"），
    调用方必须把它当作"读数作废"处理，不许读成"一个分析类工具都没有"（判据 T44）。
    """
    from app.tools.base import ToolCategory
    from app.tools.registry import get_tool_registry

    return tuple(sorted(
        spec.name for spec in get_tool_registry().list_tools()
        if spec.category == ToolCategory.INSPECT
    ))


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
    #: 本轮调用过的分析类工具 `(工具名, 下落)`，按发生顺序；下落 ∈ `MIRROR_OUTCOMES`。
    #: 同样**存事件不存计数**："调过镜子但镜子报错"与"没调过"是两个事实，
    #: 只留一个次数的话，前者会冒充后者 —— 那正是这条读数要防的那类错。
    mirror_events: Tuple[Tuple[str, str], ...] = ()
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
    #: 读盘时注册表里的分析类工具名单（镜子的分母另一半）。空 = **名单没拉到，读数作废**，
    #: 文案层必须说出来，不许让它和"一个镜子都没被调过"长得一样（同 `catalog` 那条纪律）。
    mirror_roster: Tuple[str, ...] = ()
    #: 被血缘头剔掉的复制事件条数（存量分叉越多这个数越大，它是"为什么不数全文件"的凭据）
    seed_events_skipped: int = 0
    #: 读盘时坏掉/读不到的会话名（非空时上面那份数只算到能读到的部分）
    unreadable: Tuple[str, ...] = ()
    sessions_scanned: int = 0


# ═══════════════════════════════════════════════
# 判据（纯函数；测试钉这一层）
# ═══════════════════════════════════════════════


def args_dict(raw: Any) -> Dict[str, Any]:
    """`arguments` 实测是 dict，但流上没有 schema 保证它是 —— 读成字符串时解一遍再判。

    为什么本地重写而不复用 `craft.loading._paths_in_read_calls`：那边是**运行期热路径**
    上的折叠（每次写正文都要问一遍），这里是离线读数，两者的取法不同（那边只取
    `read_file`，这边要取三种写章工具的入参与出参）。

    为什么它是公开的（原名 `_args_dict`）：`ledger_followthrough` 折的是同一批工具节点，
    再写一份"dict 还是 JSON 字符串"的解析就是第二把尺子。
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


def _mirror_outcome(state: str) -> str:
    return state if state in ("ok", "error", "lost") else "unknown"


def fold_turn(
    session_id: str,
    turn: int,
    nodes: Iterable[Any],
    *,
    started_ts: str = "",
    voided: bool = False,
    inspect_names: Sequence[str] = (),
) -> TurnRecord:
    """把一轮里**已经配对好**的工具节点折成 `TurnRecord`。

    `nodes` 就是 `transcript.fold()` 折出来的 `ToolNode`（配对靠 `call_id`，那份实现只有一
    个家，这里不重做）。**传入顺序 = 事件顺序**：判"首次动笔之前读没读"靠的就是这个顺序。

    `inspect_names` 是这一轮该认作"分析类工具"的名单，**必须由调用方从注册表现拉**
    （`inspect_tools()`）。为什么不在这里现拉：读数是一条会话一条会话折的，
    拉一次和拉 61 次是两件事；更重要的是名单空着的时候，调用方能当场判定"读数作废"，
    而在这里现拉失败只会静默折出"一个镜子都没调过"—— 那是最像真话的一种假话。

    ⚠️ 一个已知损失：投影里的 `result` 只留 600 字（`transcript._RESULT_INLINE_MAX`），
    而事件流存 4000 字。那句话挂在回执**尾部**，尾部正是先被裁掉的一段 ——
    所以被裁的那些次只算"提醒过**至少**这么多次"，并在 `reminder_mark_maybe_lost` 里申报。
    宁可报下界，不猜"它大概在那儿"。
    """
    from app.services.craft.loading import CRAFT_PREFIXES, REMINDER_MARK

    known = set(inspect_names)
    reads: List[str] = []
    rule_indices: List[int] = []      # 读 `rules/` 在 `reads` 里的下标（用来判"提醒之后有没有补读"）
    prose: List[Tuple[str, str]] = []
    mirrors: List[Tuple[str, str]] = []
    reminded = False
    remind_after = -1                 # 提醒出现时已经发生过几次读料
    lost_tail = False
    first_prose_at: Optional[int] = None

    for node in nodes:
        name = getattr(node, "name", "")
        state = getattr(node, "state", "")
        args = args_dict(getattr(node, "args", None))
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
                # 闸门已删：回执 `ok` 的写正文一律是**已落盘**（旧那条"停在待审"再无生产者，
                # 见模块头那条口径与 `OUTCOMES` 上那句恒为 0 的申报）
                prose.append((name, "landed"))
                if bool(getattr(node, "result_truncated", False)) and REMINDER_MARK not in result:
                    lost_tail = True
            elif state in ("error", "lost"):
                prose.append((name, "failed"))
            else:
                prose.append((name, "unknown"))

        if name in known:
            mirrors.append((name, _mirror_outcome(state)))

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
        mirror_events=tuple(mirrors),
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


# ── 镜子（自我评估工具）的读数 ──────────────────────────────


def tier_tools(tier: str) -> Tuple[str, ...]:
    return MIRROR_TIERS[tier]


def unclassified_tools(roster: Sequence[str]) -> Tuple[str, ...]:
    """注册表里是分析类、但 `MIRROR_TIERS` 没归档的工具。

    非空时**镜子率是漏的**（那些调用被折进了原料，却没有任何一档数它们）。判据 T45 在
    测试里钉这件事，但测试只护住仓库里跑得过的路径；读盘时现算一次是为了让作者在
    真实作品上也能看见 —— 新增工具而没改分档，不该等到某次 CI 才暴露。
    """
    covered = {nm for names in MIRROR_TIERS.values() for nm in names}
    return tuple(nm for nm in roster if nm not in covered)


def mirrors_seen(t: TurnRecord, tier: str) -> bool:
    """这一轮**真的照过**这一档的镜子：调用发生了，且回执是 `ok`。

    `error` / `lost` 都不算。这不是苛刻 —— `analyze_structure` 的 description 里就写着
    "目标章节没有 L1 时它直接报错"，一次报错的调用什么也没评估。把它算成"评估过了"，
    这条读数就会替它自己造假。
    """
    names = MIRROR_TIERS[tier]
    return any(nm in names and outcome == "ok" for nm, outcome in t.mirror_events)


def mirror_rate(turns: Sequence[TurnRecord], tier: str) -> Optional[float]:
    """动笔轮次里同轮真的照过这一档镜子的比例；没有动笔轮次 ⇒ `None`（不是 0%）。"""
    prose = _prose(turns)
    if not prose:
        return None
    return sum(1 for t in prose if mirrors_seen(t, tier)) / len(prose)


def mirrors_in_prose(turns: Sequence[TurnRecord], tier: str) -> int:
    prose = _prose(turns)
    return sum(1 for t in prose if mirrors_seen(t, tier))


def mirror_calls(
    turns: Sequence[TurnRecord],
    roster: Sequence[str] = (),
) -> Dict[str, Dict[str, int]]:
    """每个分析类工具的调用次数与下落（**全部轮次**，不只动笔轮）。

    摊开到工具+下落两级是有必要的：只看率的话，"调了 8 次全报错"和"从没调过"
    在文案上会长成同一句话（都是 0%），而那两件事的下一步动作完全不同。

    传 `roster` 时名单里的工具**恒有一格**（从没调过 = 空 dict，不是缺键）——
    与 `outcome_totals` 那条纪律同一件：缺格与零在 JSON 里必须能分开，
    否则消费方得靠"这个键不见了"去猜"它是不是根本不存在"。
    """
    out: Dict[str, Dict[str, int]] = {nm: {} for nm in roster}
    for t in turns:
        for nm, outcome in t.mirror_events:
            bucket = out.setdefault(nm, {})
            bucket[outcome] = bucket.get(outcome, 0) + 1
    return out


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

    判据是血缘头里的 `boundary_seq`（历史上 `fork()` 把复制边界落成**具体 seq**，
    正是为了这一刻能被读出来；分叉入口虽已下线，存量文件仍按这格读），
    不是内容签名 —— 按签名去重那份探针跑过一次，代价是"看着像去重了"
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
    # 属于这一条会话自己。把它一起剔掉，`seed_events_skipped` 就会每条存量分叉虚高一格。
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

    # 名单只拉一次（也是唯一一次申报"这一层的分母有没有产地"的地方）
    roster = inspect_tools()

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
                inspect_names=roster,
            ))
    return replace(
        CraftLoading(
            turns=tuple(records),
            catalog=craft_catalog(),
            mirror_roster=roster,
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


def _call_cell(name: str, row: Dict[str, int]) -> str:
    """一格工具的调用账目。`row` 为空 = 从没调过 —— 这句话说出来，不靠缺键暗示。"""
    called = sum(row.values())
    if not called:
        return f"{name} 从没调过"
    bad = called - row.get("ok", 0)
    return f"{name} 共 {called} 次（ok {row.get('ok', 0)}" + (f"、没照出东西 {bad}）" if bad else "）")


def _mirror_lines(stats: CraftLoading) -> List[str]:
    """自我评估的调用率：**"我检查过了"这句话在盘上有没有凭据**。

    §E6 第一刀的设计依据是"模型读了料就会按料自检"，而自检这件事一直只有模型自己的说法。
    分析类工具是系统里唯一留下回执的自检 —— 所以"动笔轮里同轮调过镜子"是一个能核对的读数。
    读数本身不改任何行为、不加任何提醒（那是 E 条机制那一支，用户已定形押后）。

    四档分开报，因为"0%"这句话有几种完全不同的病因：没人照镜子 / 镜子报错 / 前置条件没满足 /
    那两件的射程根本不在这本书上。合成一个数就没法行动。
    """
    turns = list(stats.turns)
    if not stats.mirror_roster:
        return [(
            "镜子（自我评估）：无从谈起 —— 注册表里分析类工具的名单**没拉到**，"
            "连「有几个」都不知道（不许读成「一个都没被调过」）"
        )]

    calls = mirror_calls(turns, stats.mirror_roster)
    prose_n = len(_prose(turns))
    lines = [
        f"镜子（自我评估）：分母 = 动笔 {prose_n} 轮"
        f"｜名单现拉自注册表 inspect 类，共 {len(stats.mirror_roster)} 个"
    ]
    for tier in ("稿级镜子", "书级镜子", "索引基建", "射程不同"):
        names = MIRROR_TIERS[tier]
        hit = mirrors_in_prose(turns, tier)
        detail = "、".join(_call_cell(nm, calls.get(nm, {})) for nm in names)
        # 措辞跟着口径走：只有前两档能叫"照过镜子"，基建那档说"调过"——
        # 用同一个动词会把"前置条件满足"混成"自我评估发生"，那正是分档想拆开的事。
        is_mirror = tier in MIRROR_TIERS_USED
        mark = "算镜子" if is_mirror else "不算镜子"
        verb = "同轮真照过" if is_mirror else "同轮调过"
        line = f"  {tier}（{mark}）：{verb} {hit}/{prose_n} = {_pct(mirror_rate(turns, tier))}｜{detail}"
        if prose_n == 0:
            line += "｜分母为 0，这个率不作数"
        lines.append(line)

    # "没照出东西"的分落已经印在每一档那一格里（`_call_cell`），这里不再另起一行 ——
    # 同一个事实说两遍，两处就迟早会说不一样。细到 error/lost 的账在 `--json` 的
    # `mirror_calls` 里，那才是给机器摊开的地方。
    infra = sum(sum(calls.get(nm, {}).values()) for nm in MIRROR_TIERS["索引基建"])
    book_hit = mirrors_in_prose(turns, "书级镜子")
    if book_hit == 0 and infra:
        lines.append(
            f"⚠️ 造料的调了 {infra} 次，回看整本书的一次都没有：L1 在生成、生成完没人聚合读回。"
            "这是两个事实，不许并成「索引建好了所以不缺分析」"
        )
    loose = unclassified_tools(stats.mirror_roster)
    if loose:
        lines.append(
            f"⚠️ 有分析类工具没归档：{'、'.join(loose)} —— 它们的调用进了原料却没被任何一档数到，"
            f"上面的率**是漏的**（去 `MIRROR_TIERS` 决定它算哪一档）"
        )
    return lines


def craft_loading_to_text(stats: CraftLoading) -> str:
    turns = list(stats.turns)
    t = totals(turns)
    before, after = split_by_reminder(turns)
    cut = first_reminder_ts(turns)

    lines: List[str] = ["工艺料装载读数（现算，不落盘）"]
    lines.append(
        f"原料：{stats.sessions_scanned} 条会话事件流 / {t['turns']} 个轮次"
        + (f"（剔掉存量分叉复制来的 {stats.seed_events_skipped} 条事件）"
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
    lines.extend(_mirror_lines(stats))
    lines.append(
        # 「停在待审」那一档已从这句话里删掉：它自 2026-11-10 起恒为 0（闸门已删，
        # 见模块头），而一句永远读得出 0 的指标会指挥人去查一个不存在的问题。
        # `OUTCOMES` 里那一格仍留着，只为 `outcome_totals` 的四键形状不漂。
        f"动笔下落：{t['prose_calls']} 次调用 —— "
        f"落盘 {t['landed']} / 失败 {t['failed']}"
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
