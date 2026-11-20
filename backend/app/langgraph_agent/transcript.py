"""会话过程投影 —— 事件流到"作者看得见的东西"的唯一折叠处

规格：docs/transcript-projection.md（§5 分层 / §6 事件字典 / §7 输出类型）。

为什么这个文件必须存在：
过程一旦被折叠两次，就必然不一致。此前同时存在三份折叠 —— Python 保存期
（ws_agent 的 collected_events）、TS 实时期（useChatStream.handleSSEEvent）、
Python 分析期（event_log.trajectory）。三份代码不可能长期一致，P2/P3/P9/P12
全是它的必然结果，与谁写错无关。本模块是第四份，也是最后一份：
**历史回放与实时增量都从这里出去**（同一个 `Projector`，两种用法）。

三条纪律（违反任何一条，这个文件就退化回那三份之一）：

1. **纯函数、永不抛错**。坏行 / 未配对 / 未知事件类型 → 折成 diagnostics，
   不静默丢、不崩。diagnostics 是输出的一等字段，不是日志 —— 前端必须能画出
   "这里少一条"，否则重放的正确性只有用户能发现。
2. **状态派生，不存字段**。running = 有 tool/call 无配对 result；
   lost = 同上且 turn 已收尾（或 closer 是 repair 补写的）。这里没有任何一个
   "状态"列需要写入方记得去更新。
3. **折叠只认事件流派生的坐标**（turn / step），不猜、不数数组下标。
   配对靠 call_id —— 同轮多工具是 asyncio.gather 并发的，
   按下标配对是**必然**错的，不是偶尔错（§2.4 实测复现过）。

与 harness 的唯一主动偏离：折叠权威放在后端（它放在前端）。
理由见 §3.3 —— 本项目只有一个前端，放后端换来的"刷新前后不一致"
从"需要纪律维持"变成"结构上不可能"，而且能被 pytest 覆盖。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.langgraph_agent.event_log import EventType, delegation_pointer
from app.tools.presentation import KIND_PLAN, present

# 工具结果的展示上限：事件流里存了 4000 字，UI 折叠态只给一句，
# 展开时给到这里为止。刻意小于存储上限，且**申报截了多少**（P6/P11 的解法是申报，
# 不是把两处改成同一个数 —— 那只会让下一次改动又把差值拉出来）。
_RESULT_INLINE_MAX = 600

# 节点类型标记（内部用）：_Builder 里存可变 dict，出口按这个字段转 frozen 节点。
_TOOL, _NOTICE, _ATTEMPT = "tool", "notice", "attempt"

# goal/change 的动作 → 目标状态。写在这里而不是去 import goal.py 的 fold：
# 投影要的是"这一条事件把目标卡摆成什么样"，goal.py 的 `apply_goal_event` 要的是
# "整个目标系统的状态演化（含单 active 约束）"。后者要读全量事件流，
# 拿它做投影等于要求实时那条流先重放一遍历史 —— 那是另一种形态的第二份折叠。
_GOAL_OP_STATUS = {
    "create": "active",
    "pause": "paused",
    "resume": "active",
    "complete": "completed",
    "block": "blocked",
}


def _text(value: Any, limit: int) -> Tuple[str, bool]:
    """截断并申报是否截断。返回 (文本, 被截)。"""
    s = "" if value is None else str(value)
    if len(s) <= limit:
        return s, False
    return s[:limit], True


# ═══════════════════════════════════════════════════════════
# 节点类型（呈现的最小单位）
# ═══════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ToolNode:
    """`done` 车道的一格：一次工具调用的完整事实。

    作者从这里读到的是**作品语言**（presentation.headline，"改了第5章《雨夜》"），
    工具语言（name + args）留在同一条记录里备查，两者都不需要模型转述。
    """
    node_id: str
    call_id: str
    name: str
    turn: Optional[int]
    step: Optional[int]
    kind: str                      # read / search / edit / fetch / check / plan / other
    headline: str                  # 面向作品的一句话
    args: Dict[str, Any]
    state: str                     # running | ok | error | lost
    started_ts: str
    duration_ms: Optional[float] = None
    result: Optional[str] = None
    result_truncated: bool = False
    total_chars: Optional[int] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    locations: Tuple[str, ...] = ()
    count: Optional[int] = None
    count_total: Optional[int] = None
    # 这一条是 repair 补写的 closer：工具真实结果未知，画 lost 不画 failed
    synthesized: bool = False
    # 委派指针：这一次调用派生了一个子运行。只有指针（子的会话 id / 深度），
    # **不抄子的 counts / 账 / 结局** —— 那些事实活在子自己的投影里，抄过来就是
    # 第二个事实源，而且子还在跑的时候父侧那一份必然先变成假话。
    # 指针出自 `subagent/spawn`（派发时刻），所以这一格转着圈的时候就能点开看子的全过程。
    delegation: Optional[Dict[str, Any]] = None


@dataclass(frozen=True)
class NoticeNode:
    """系统提示（说话人是系统，不是模型）。见 §6.3。"""
    node_id: str
    turn: Optional[int]
    step: Optional[int]
    kind: str                      # budget / overflow / handoff / limit / quality / style / failure / info
    text: str


@dataclass(frozen=True)
class AttemptNode:
    """一轮里模型说的话与想的（§2.2 的"升格"：从副块搬进正位）。"""
    node_id: str
    turn: int
    step: Optional[int]
    reasoning: str = ""
    text: str = ""
    reasoning_truncated: bool = False
    text_truncated: bool = False


@dataclass(frozen=True)
class GoalCard:
    """`next` 车道：当前目标。见 §6.5。"""
    node_id: str
    goal_id: str
    title: str
    status: str                    # active / paused / completed / blocked
    note: Optional[str] = None
    # ★ 模型自报的进度：只当自述文本显示，**不当进度条分母**（§4.5 定案）。
    # 有真实分母（已写字数/目标字数、大纲节点完成度）时用 Progress，不用这个。
    self_reported_progress: Optional[int] = None
    updated_seq: int = 0


@dataclass(frozen=True)
class TurnProcess:
    """一个用户轮的过程。四车道在这里按 turn/step 归组。"""
    turn: int
    # 作者这一轮说了什么。来自 user/message 原文（不裁剪）—— 不是 turn/start 里
    # 那份 500 字的 `user_input` 摘要。投影是 UI 的唯一数据源，"聊了什么"和
    # "干了什么"分在两个接口里，迟早长成两套渲染口径。
    user_text: str = ""
    nodes: Tuple[Any, ...] = ()
    goal: Optional[GoalCard] = None
    # 答案锚点：本轮最终正文落在哪条 assistant/message 的 seq 上。
    # 由后端判定（§7.2：前端不再自己猜 lastReply）。
    answer_seq: Optional[int] = None
    answer: str = ""
    status: Optional[str] = None      # turn/end 的 completed / failed / truncated / interrupted
    # 作者把这一轮撤回了（`turn/voided`）。**这一轮的全部内容照旧呈现**，只是画成已作废：
    # 撤回的是稿子，不是记忆 —— 作者要能想起自己退掉了什么。
    # 它同时是"模型不再记得这段"的那个原因，两份事实共用这一个坐标（见 event_log
    # 的 `context_messages`：剔除用的是 seq 区间，判定用的是同一批 `turn/voided` 事件）。
    voided: bool = False
    counts: Dict[str, int] = field(default_factory=dict)
    started_ts: str = ""
    ended_ts: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Transcript:
    turns: Tuple[TurnProcess, ...] = ()
    diagnostics: Tuple[Dict[str, Any], ...] = ()
    # 作者说了、却没有任何一轮接住的话：既没有 `turn/start` 来认领，也没有带盖章轮号的
    # 失败 notice 当它的下场（那条规则见 §7.1 第 4 条）。条目形状 `{seq, ts, text}`——
    # **text 是原文不裁**（裁过的字拿去重发就是悄悄丢字），**seq 是那句话自己的**
    # （不是"折叠走到哪儿了"：旧写法把被盖掉那句报在新事件的坐标上，指错了事件）。
    #
    # 它刻意**不**是 `diagnostics` 的一行：那条账记的是"过程记录缺了一格"，作者无从行动；
    # 这笔账记的是"我有一句话没人在场接住"，而作者原地就能动作。两个判据不许抢同一件事。
    unclaimed_user_messages: Tuple[Dict[str, Any], ...] = ()
    last_seq: int = 0


@dataclass(frozen=True)
class TurnPatch:
    """一条事件造成的**可见变化**。SSE 推的就是这个。

    为什么要 patch 这一层，而不是"每次事件重推整轮"或"把原始事件转给前端自己折"：
    - 重推整轮：数据量随轮次线性膨胀，且掩盖了"到底哪一格变了"；
    - 转原始事件：等于把折叠搬到前端，又长出第二份 —— 正是本次重构的靶子。
    patch 只带这次变动的字段（None = 没变），接收方做且只做一件事：按 node_id 覆盖。

    `turn=None` 是合法的：只带 diagnostics 的补丁不属于任何一轮（例如流结束时
    还没人认领的那句 user/message）。
    """
    turn: Optional[int] = None
    seq: int = 0
    user_text: Optional[str] = None
    nodes: Tuple[Any, ...] = ()          # 新增或状态变化的节点
    goal: Optional[GoalCard] = None
    answer: Optional[str] = None
    answer_seq: Optional[int] = None
    status: Optional[str] = None
    # 只有作废那一条事件会带 True；其余补丁不带这个字段（None = 这格没变）。
    # 用一个可覆盖的三态而不是 bool 默认值：默认 False 会让每一份普通 patch
    # 都把已经立起来的作废位擦掉 —— 而撤回发生在这一轮所有事件之后。
    voided: Optional[bool] = None
    counts: Optional[Dict[str, int]] = None
    started_ts: Optional[str] = None
    ended_ts: Optional[str] = None
    diagnostics: Tuple[Dict[str, Any], ...] = ()
    # 这一次新交出去的"没人接住的话"（**增量**，与 diagnostics 同一条合并规则：只追加，
    # 谁都不许吞掉谁）。带它的那份补丁永远是 `turn=None`：这句话不属于任何一轮，
    # 而那正是它要说的内容。
    unclaimed_user_messages: Tuple[Dict[str, Any], ...] = ()
    # 本轮的 token / 成本记账（跟着答案一起从 assistant/message 来）。
    # 它曾在 SSE 里单独占一帧："content 帧，正文为空，只带 stats"。空正文的
    # 正文事件是一个反类型 —— 而这份账本来就长在答案那条消息上。
    metadata: Optional[Dict[str, Any]] = None


# ═══════════════════════════════════════════════════════════
# 折叠
# ═══════════════════════════════════════════════════════════

@dataclass
class _Builder:
    """可变累加器。只在投影内部活，出口一律转成 frozen 节点。

    为什么要一层可变：frozen dataclass 每次改 state 都要整条重建，
    而一次 tool/result 只动三个字段。可变留在内部，输出仍然是不可变的。
    """
    turn: int
    user_text: str = ""
    nodes: List[Dict[str, Any]] = field(default_factory=list)
    # node_id → 同一个 dict 对象（不是副本）。tool/result 靠它找回对应的 call 那格；
    # 用 node_id 而不是 call_id 索引，是为了孤儿 result 也能按自己的 id 落格。
    by_node_id: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    goal: Optional[Dict[str, Any]] = None
    answer_seq: Optional[int] = None
    answer: str = ""
    status: Optional[str] = None
    voided: bool = False
    started_ts: str = ""
    ended_ts: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    # 这一轮改了几次**作者资产**（大纲/人物/矛盾/伏笔/设定）。它不画节点，
    # 但界面那张改动卡的出现判据读它（见 `_fold_event` 的 NONCHAPTER_WRITE 分支）；
    # 出口是 `counts["asset_writes"]`，不在 wire 上另开一个字段。
    asset_writes: int = 0


class Projector:
    """增量折叠器 —— `fold()` 是它的一次性用法，SSE 是它的持续用法。

    两条路共用同一套代码，所以"实时看到的"与"刷新后看到的"不是"尽力一致"，
    而是同一段逻辑的两种调用。§10.1 那条双路等值测试钉的就是这件事：
    逐条 feed、按 patch 合并，结果必须与全量 fold 逐字段相等。
    """

    def __init__(self) -> None:
        self._builders: Dict[int, _Builder] = {}
        self._order: List[int] = []
        self._diagnostics: List[Dict[str, Any]] = []
        self._last_seq = 0
        # 不在任何 turn 内时到的事件（跨轮恢复期、repair 补写）挂到第 0 轮，
        # 绝不丢弃 —— 丢了就等于那段过程从没发生过。
        self._current_turn = 0
        # `user/message` 落在 `turn/start` **之前**（传输层先写用户消息，agent 后开
        # 轮次），所以它得先挂着，等下一个轮次出生时认领。挂着的是一件东西的三件属性：
        # 字、它自己的 seq、它自己的 ts —— 少了后两件，交出去时只能说"折叠走到哪儿了"，
        # 而那条坐标指的不是这句话（旧写法就这么把 #1210 报成了 #1212）。
        self._pending_user_text: Optional[str] = None
        self._pending_user_seq: Optional[int] = None
        self._pending_user_ts: str = ""
        # 没有任何一轮接住的话（认领规则两条都没打上）。见 `Transcript` 上那段：
        # 它是作者能行动的一等条目，不是"事件流对不上"的一行账。
        self._unclaimed: List[Dict[str, Any]] = []
        # 已交出去的 diagnostics 条数（patch 只带增量的那一段）
        self._diag_cursor = 0
        self._flushed = False

    # ── 内部 ──

    def _builder(self, turn: int) -> _Builder:
        b = self._builders.get(turn)
        if b is None:
            b = _Builder(turn=turn)
            self._builders[turn] = b
            self._order.append(turn)
        return b

    def _diagnostic(self, kind: str, seq: Any, detail: str) -> None:
        self._diagnostics.append({"kind": kind, "seq": seq, "detail": detail})

    def _new_diagnostics(self) -> Tuple[Dict[str, Any], ...]:
        """本次 feed 新产生的 diagnostics（patch 要带上，前端才画得出"这里少一条"）。"""
        out = tuple(self._diagnostics[self._diag_cursor:])
        self._diag_cursor = len(self._diagnostics)
        return out

    # 悬着的那句 user/message 只有一个入口（`_hold`）与两个去处：被认领（`_clear`），
    # 或者交出去成为"没人接住的话"（`_take`）。三件属性必须同进同出 ——
    # 少清一件，下一句就会带着上一句的坐标被交出去；少带 seq，交出去的话就指错事件。

    def _hold_user_message(self, text: str, seq: Any, ts: str) -> None:
        self._pending_user_text = text
        self._pending_user_seq = seq if isinstance(seq, int) else None
        self._pending_user_ts = ts

    def _clear_pending_user_message(self) -> None:
        self._pending_user_text = None
        self._pending_user_seq = None
        self._pending_user_ts = ""

    def _take_pending_user_message(self) -> Dict[str, Any]:
        """取下悬着的那句：它不会再被任何轮次读到了，记为"没人接住的话"。

        丢是不得不丢（本轮的答案只对应最后一句），但必须**原样**留痕：
        `text` 不裁（裁过的字拿去重发就是悄悄丢字），`seq`/`ts` 用那句话自己的
        （作者据此知道它是哪一次、什么时候说的，界面也不必假装它是最新的一条）。
        """
        entry = {
            "seq": self._pending_user_seq if self._pending_user_seq is not None else self._last_seq,
            "ts": self._pending_user_ts,
            "text": self._pending_user_text or "",
        }
        self._unclaimed.append(entry)
        self._clear_pending_user_message()
        return entry

    # ── 一条事件进，一次变化出 ──

    def feed(self, event: Dict[str, Any]) -> Optional[TurnPatch]:
        """喂一条事件，返回这次造成的可见变化。

        外面套这一层只为一条保证：**诊断不会因为某个分支"这格没变"而掉队**。
        折叠里到处是 `return None`（这条事件不产生可见变化），而"没产生变化"和
        "没产生变化但发现事件流本身缺了一格"是两件事 —— 后者必须出去。
        让每个 `return None` 的分支各自记得带 diagnostics，就等于再养出一份
        "每处都要记得"的纪律，而那正是本次重构拆掉的东西。
        """
        patch = self._fold_event(event)
        if patch is None:
            pending = self._new_diagnostics()
            if pending:
                seq = event.get("seq")
                patch = TurnPatch(
                    turn=None, seq=seq if isinstance(seq, int) else 0,
                    diagnostics=pending,
                )
        return patch

    def _fold_event(self, event: Dict[str, Any]) -> Optional[TurnPatch]:
        seq = event.get("seq")
        if isinstance(seq, int):
            self._last_seq = max(self._last_seq, seq)
        etype = event.get("type")
        data = event.get("data") or {}
        ts = event.get("ts", "") or ""

        # 坐标以事件里盖章的为准；缺了才退回"当前轮"（改造前的旧事件就是缺的）。
        raw_turn = data.get("turn")
        turn = self._current_turn if raw_turn is None else int(raw_turn)
        step = data.get("step")

        if etype == EventType.USER_MESSAGE:
            text = str(data.get("content") or "")
            dropped = None
            if self._pending_user_text:
                # 连续两句都没人认领（进程在两句之间被换过）：前一句不会再有机会被任何
                # 轮次读到。丢是不得不丢（本轮的答案只对应最后一句），但它必须**原样**
                # 留在输出里 —— 否则作者看见的就是"我说过的那句话凭空没了"。
                dropped = self._take_pending_user_message()
            self._hold_user_message(text, seq, ts)
            if dropped is None:
                return None
            # 这句话不属于任何一轮 ⇒ `turn=None`。它是**一等输出**而不是 diagnostics：
            # 那条账记"过程记录缺了一格"（作者无从行动），这笔账记"我有一句悬着的话"
            # （作者原地就能重发）。两个判据不许抢同一件事。
            return TurnPatch(
                turn=None,
                seq=seq if isinstance(seq, int) else 0,
                unclaimed_user_messages=(dropped,),
                diagnostics=self._new_diagnostics(),
            )

        if etype == EventType.TURN_START:
            self._current_turn = int(
                data.get("turn") or (self._current_turn + 1 if self._current_turn else 1)
            )
            b = self._builder(self._current_turn)
            b.started_ts = ts
            user_text = None
            if self._pending_user_text is not None:
                b.user_text = self._pending_user_text
                user_text = self._pending_user_text
                self._clear_pending_user_message()
            return self._patch(b, seq, started_ts=ts, user_text=user_text)

        if etype == EventType.TURN_END:
            b = self._builder(turn)
            b.status = data.get("status") or "completed"
            b.ended_ts = ts
            # 收尾了 yet 有 call 无 result → lost。判定在这里派生，
            # 不需要谁去写"状态"字段（纪律 2）。
            flipped = [
                n for n in b.nodes if n.get("kind_state") == "running"
            ]
            for n in flipped:
                n["kind_state"] = "lost"
            return self._patch(b, seq, status=b.status, ended_ts=ts, touched=flipped)

        if etype == EventType.TOOL_CALL:
            b = self._builder(turn)
            call_id = data.get("call_id")
            if not call_id:
                # 缺配对凭据是**生产方的 bug**：`record_tool_call` 的 `call_id` 必填，
                # 而唯一的工具执行口（`registry.execute`）缺省时自己造一个。
                # 所以走到这里只剩一种可能：有人绕开收口手写了事件，或盘上有半成品。
                # 这一格照样画（调用确实发生过），但它永远配不上结果 —— 那条 result
                # 会作为 `unpaired_result` 另立一格。**宁缺勿猜**：按到达顺序猜配对
                # 是"看不出来是猜的"，比空着更坏（§2.4）。
                self._diagnostic("missing_call_id", seq, str(data.get("name") or ""))
                call_id = f"uncertain_{seq}"
            node_id = f"tool:{call_id}"
            pres = present(data.get("name") or "", data.get("arguments") or {}, None)
            node = {
                "_type": _TOOL,
                "node_id": node_id,
                "call_id": call_id,
                "name": data.get("name") or "",
                "turn": turn,
                "step": step,
                "kind": pres.kind,
                "headline": pres.headline,
                "args": data.get("arguments") or {},
                "kind_state": "running",
                "started_ts": ts,
                "locations": list(pres.locations),
                "count": pres.count,
                "count_total": pres.total if pres.total != pres.count else None,
                "_seq": seq,
            }
            if node_id in b.by_node_id:
                # 同一个 call_id 进流两次：并发下的 call_id 由模型铸造，撞号是
                # provider 的问题，但绝不能悄悄后一条覆盖前一条 —— 那两次调用
                # 各自的事实会合并成一格。
                self._diagnostic("duplicate_call_id", seq, str(call_id))
                # 后缀用"本回合已有几格"而不是 seq：合并那一侧是
                # `turn.nodes[node_id] = node`（同名覆盖），而 seq 只在
                # "一条流里 seq 唯一"时才保证不撞 —— 那是别人家的不变式，
                # 不该拿来做最后一道防线。
                node["node_id"] = f"{node_id}#{len(b.nodes)}"
                node_id = node["node_id"]
            b.nodes.append(node)
            b.by_node_id[node_id] = node
            return self._patch(b, seq, touched=[node])

        if etype == EventType.TOOL_RESULT:
            b = self._builder(turn)
            call_id = data.get("call_id")
            node_id = f"tool:{call_id}" if call_id else None
            node = b.by_node_id.get(node_id) if node_id else None
            if node is None:
                # 孤儿 result：单独成格并记 diagnostic。
                # 静默丢掉就是"这一轮到底调了什么"永远查不清，那正是 P13 的病。
                self._diagnostic("unpaired_result", seq, str(call_id))
                node = {
                    "_type": _TOOL,
                    "node_id": f"tool:{call_id or 'orphan_' + str(seq)}",
                    "call_id": call_id or "",
                    "name": data.get("name") or "",
                    "turn": turn,
                    "step": step,
                    "kind": "",
                    "headline": "",
                    "args": {},
                    "kind_state": "ok" if data.get("success") else "error",
                    "started_ts": ts,
                    "locations": [],
                    "count": None,
                    "count_total": None,
                    "_seq": seq,
                }
                b.nodes.append(node)
                b.by_node_id[node["node_id"]] = node
            if data.get("name") and not node.get("headline"):
                node["name"] = data["name"]
            synthesized = bool(data.get("synthesized"))
            node["duration_ms"] = data.get("duration_ms")
            node["total_chars"] = data.get("total_chars")
            node["result_truncated"] = bool(data.get("truncated"))
            node["synthesized"] = synthesized
            # 结果一到，head 就用**带结果**的呈现重算一次：
            # "在全书找了「星纹」，命中 3 章" 里的 3 只有结果里才有。
            pres = present(node["name"], node.get("args") or {}, _ResultShim(data))
            node["kind"] = pres.kind
            node["headline"] = pres.headline
            if pres.locations:
                node["locations"] = list(pres.locations)
            if pres.count is not None:
                node["count"] = pres.count
                node["count_total"] = (
                    pres.total if pres.total != pres.count else None
                )
            if synthesized:
                node["kind_state"] = "lost"
                node["error"] = data.get("error")
            elif data.get("success"):
                node["kind_state"] = "ok"
                text, clipped = _text(data.get("result"), _RESULT_INLINE_MAX)
                node["result"] = text
                node["result_truncated"] = bool(data.get("truncated")) or clipped
            else:
                node["kind_state"] = "error"
                node["error"] = data.get("error") or ""
                node["error_code"] = data.get("error_code")
            return self._patch(b, seq, touched=[node])

        if etype == EventType.NOTICE:
            b = self._builder(turn)
            node = {
                "_type": _NOTICE,
                "node_id": f"notice:{seq}",
                "turn": turn,
                "step": step,
                "kind": data.get("kind") or "info",
                "text": str(data.get("text") or ""),
                "_seq": seq,
            }
            b.nodes.append(node)
            extra: Dict[str, Any] = {}
            if (
                node["kind"] == "failure"
                and raw_turn is not None
                and self._pending_user_text is not None
            ):
                # **带盖章轮号的失败 notice 就是那句悬着的话的下场**：轮没开起来，但系统
                # 当时已经把这轮判死并把原因写进流。不认领会让作者两头落空——时间线上
                # 看不见自己那句话（盘上实测 2026-10-14：缺网关配置的执行失败 1.1 秒后落
                # notice，那句话 7 天后以一条全局诊断弹回作者面前，而它其实早就有了回答）。
                # 认领 = 把话挂进它死掉的那轮并标 failed：账目原地成立，那条诊断不再重复
                # 报同一件事（两个判据不许抢同一件事）。
                # 边界两条，都朝保守侧：① 只认 failure——info 不是下场，真回答随后就到，
                # 提前认领会把话从回答者手里偷走；② 只认**事件自带 turn** 的——坐标缺失
                # 时 `turn` 回退成"当前轮"，拿别人的轮次认领悬句就是错配。
                b.user_text = self._pending_user_text
                b.status = "failed"
                extra = {"user_text": self._pending_user_text, "status": "failed"}
                self._clear_pending_user_message()
            return self._patch(b, seq, touched=[node], **extra)

        if etype == EventType.ASSISTANT_ATTEMPT:
            b = self._builder(turn)
            node = {
                "_type": _ATTEMPT,
                "node_id": f"attempt:{turn}:{step if step is not None else seq}",
                "turn": turn,
                "step": step,
                "reasoning": str(data.get("reasoning") or ""),
                "text": str(data.get("text") or ""),
                "reasoning_truncated": bool(data.get("reasoning_truncated")),
                "text_truncated": bool(data.get("text_truncated")),
                "_seq": seq,
            }
            b.nodes.append(node)
            return self._patch(b, seq, touched=[node])

        if etype == EventType.SUBAGENT_SPAWN:
            # 委派指针：把"这一格下面还有一整条子会话可看"挂到**发起它的那一格**上。
            # 载体是独立一条事件而不是 tool/result，为的是**派发时刻**就挂上 ——
            # 结果要等子跑完才落盘，而那一段正是作者最需要知道"这里有东西在跑"的时间。
            b = self._builder(turn)
            call_id = data.get("call_id")
            node = b.by_node_id.get(f"tool:{call_id}") if call_id else None
            deleg = delegation_pointer(data)
            if node is None or deleg is None:
                # 挂不上：要么派发时没带凭据（直调 run_subagent_once），要么凭据对不上
                # 任何一格。丢掉就是"子明明存在，父侧却看不出来这格派生过什么" —— 必须响。
                self._diagnostic("unattached_delegation", seq, str(call_id))
                return None
            if node.get("delegation"):
                # 同一格派生过两个子：后一个会盖掉前一个，而那条子会话就此隐形。
                # 现状下不该发生（一次工具调用只跑一次委派），发生了就是接缝裂开。
                self._diagnostic("duplicate_delegation", seq, str(call_id))
            node["delegation"] = deleg
            return self._patch(b, seq, touched=[node])

        if etype == EventType.GOAL_CHANGE:
            b = self._builder(turn)
            goal_id = str(data.get("goal_id") or "")
            # op → 状态。语气能从主题派生，这里同理：状态能从动作推出。
            op_status = _GOAL_OP_STATUS.get(data.get("op"))
            prev = b.goal or {}
            b.goal = {
                # node_id 只跟 goal_id：一个目标的多次变更覆盖同一格，而不是长出好几张卡
                "node_id": f"goal:{goal_id or seq}",
                "goal_id": goal_id,
                # 缺字段就从上一张卡补 —— 一张目标卡必须自己说得出自己是什么。
                # 生产者在每条 goal/change 里都写了完整快照（见 goal_tools._update_goal_fn），
                # 这里补的是改造之前落在磁盘上的那些只写增量的旧事件。
                "title": str(data.get("title") or prev.get("title") or goal_id),
                "status": str(
                    op_status or data.get("status") or prev.get("status") or "active"
                ),
                "note": data.get("note") if data.get("note") is not None else prev.get("note"),
                "self_reported_progress": (
                    data.get("progress") if data.get("progress") is not None
                    else prev.get("self_reported_progress")
                ),
                "updated_seq": seq or 0,
            }
            return self._patch(b, seq, goal=GoalCard(**b.goal))

        if etype == EventType.ASSISTANT_MESSAGE:
            b = self._builder(turn)
            content = str(data.get("content") or "")
            meta = data.get("metadata")
            if isinstance(meta, dict) and meta:
                b.metadata = dict(meta)
            # 答案锚点取**最后一条非空** assistant/message：一轮里模型可能先说一段
            # 再补一段，正文区要显示的是它最终交付的那份。
            # 以前这个判断在前端（useChatStream 按插入序找 lastReply），
            # 于是"实时看 A、刷新看 B"是结构可能的，不只是偶发。
            if content.strip():
                b.answer_seq = seq
                b.answer = content
                return self._patch(
                    b, seq, answer=content, answer_seq=seq, metadata=b.metadata or None
                )
            return None

        if etype == EventType.TURN_VOIDED:
            # 撤回发生在被撤那一轮的**所有事件之后**（作者可能三天后才点），所以这一条
            # 只能补记到早已存在的那一格上。指向一个不存在的轮号时**绝不 `_builder(turn)`**
            # —— 那会长出一张空的"已作废"卡，作者看到的是系统凭空造了一轮对话。
            b = self._builders.get(turn)
            if b is None:
                self._diagnostic(
                    "void_without_a_turn", seq,
                    f"第 {turn} 轮在这条会话里不存在，这句作废没有落点",
                )
                return TurnPatch(
                    turn=None, seq=seq if isinstance(seq, int) else 0,
                    diagnostics=self._new_diagnostics(),
                )
            if b.voided:
                # 连点两次撤回（第一次只退了没交叠的章，第二次带 confirm 再来）是正常流程。
                # 那一格已经是灰的，不必再发一次变化 —— 但也不能当成事件流缺了一格。
                return None
            b.voided = True
            return self._patch(b, seq, voided=True)

        if etype == EventType.NONCHAPTER_WRITE:
            # 不画节点：一次任务改七八个记账文件是常态，逐条铺成流水账会把对话冲走。
            # 但它**不再是全沉默的事件** —— 这一格给本轮留一个数 `asset_writes`，
            # 读者是界面那张「作者资产改动卡」的出现判据（作者报的"看不出改了大纲"，
            # L0-8）。数的是**作者资产**的写入次数，不是所有非章节写入：只算 tracking
            # 那种 agent 自己的账本会让每张卡都出现、又多数是空的 —— 空卡教会人的是
            # "这格不用看"，那比没有这格更坏。
            # 射程判据不在这里写第二遍：产地是 `world_bible/assets.py`（写侧防线与
            # 改动卡读的是同一条）。⚠️ 走的是 **target**（落点文件名）那一条，不是
            # `module_from_relative_path`：后者只认五个 json，用它计数就等于
            # "AI 改了一整份设定集手稿，而这张卡对它无话可说"（v5.4 只读终验登记的那格）。
            from app.services.world_bible.assets import target_from_relative_path

            if target_from_relative_path(str(data.get("path") or "")) is not None:
                self._builder(turn).asset_writes += 1
            return None

        if etype in _SILENT_EVENTS:
            return None

        self._diagnostic("unknown_event_type", seq, str(etype))
        # 不挂任何一轮：这是一条关于**事件流本身**的话，不是关于某一轮干了什么。
        # 折进 turn 里就会长出一个空的轮次卡。
        return TurnPatch(
            turn=None,
            seq=seq if isinstance(seq, int) else 0,
            diagnostics=self._new_diagnostics(),
        )

    def _patch(
        self,
        b: _Builder,
        seq: Any,
        *,
        touched: Optional[List[Dict[str, Any]]] = None,
        **fields: Any,
    ) -> TurnPatch:
        return TurnPatch(
            turn=b.turn,
            seq=seq if isinstance(seq, int) else 0,
            nodes=tuple(_to_node(n) for n in (touched or [])),
            counts=_counts(b),
            diagnostics=self._new_diagnostics(),
            **fields,
        )

    # ── 出口 ──

    def flush(self) -> Optional[TurnPatch]:
        """流读完了：把"没人接住的那句话"作为最后一份补丁交出去（幂等）。

        为什么增量这一侧需要一个显式的收尾信号：全量折叠读完整个流，自然知道那句话
        没被任何轮次认领；增量方只看见"到目前为止的事件"，它**没有**"后面不会有了"
        这个知识。忘了调 flush 的后果正是 P12 反过来长的一副样子：实时看得见自己
        发的那句话，刷新后消失。
        """
        if self._flushed:
            return None
        self._flushed = True
        if not self._pending_user_text:
            return None
        entry = self._take_pending_user_message()
        return TurnPatch(
            turn=None,
            seq=self._last_seq,
            unclaimed_user_messages=(entry,),
            diagnostics=self._new_diagnostics(),
        )

    def transcript(self) -> Transcript:
        self.flush()
        turns = tuple(
            _finalize(self._builders[turn]) for turn in sorted(self._order)
        )
        return Transcript(
            turns=turns,
            diagnostics=tuple(self._diagnostics),
            unclaimed_user_messages=tuple(self._unclaimed),
            last_seq=self._last_seq,
        )


class _ResultShim:
    """把 tool/result 事件伪装成 ToolResult 交给 present()。

    present() 面向的是"工具刚返回"的场景，吃的是 ToolResult；投影这里只有
    已经落盘的事件字典。与其为投影再写一份措辞（那就是第二套真相），
    不如给一个只读 .data 的壳 —— 措辞逻辑仍然只有一份。
    """

    __slots__ = ("data", "success")

    def __init__(self, event_data: Dict[str, Any]):
        text = event_data.get("result")
        self.data: Any = None
        self.success = bool(event_data.get("success"))
        # 事件流里存的是**文本化的结果**（registry 记 message/data 的字符串形态），
        # 因此结构化计数大多拿不到。这里只在能解析时解析，解析不了就退回
        # 无结果的措辞 —— 宁可句子少一截"命中 3 处"，不猜一个数。
        if isinstance(text, str) and text.strip().startswith("{"):
            try:
                import json
                parsed = json.loads(text)
                self.data = parsed if isinstance(parsed, dict) else None
            except Exception:
                self.data = None


_SILENT_EVENTS = frozenset({
    # 这些是"给分析用"的记录，不产生作者可见节点。列出来而不是靠 default 分支
    # 归到 unknown —— 未知事件类型必须报警，已知的沉默事件不该天天报警。
    EventType.SESSION_CREATED, EventType.SESSION_END_SEED, EventType.SESSION_TITLE,
    EventType.LLM_REQUEST, EventType.LLM_RESPONSE,
    # `capability/change` 也是沉默的，但理由与上面几个不同，值得单独写一句：
    # 它的**作者可见那一格已经画好了** —— `use_capability` 是一次工具调用，
    # tool/call + tool/result 会生成一个 ToolNode，呈现句在 `tools/presentation.py`。
    # 这条事件是给模型的跨轮续期用的（fold 出"现在开着哪几条"），不是第二份过程记录；
    # 真把它折成节点，同一件事就在面板上出现两次 —— 那正是本次重构拆掉的第五份表示。
    EventType.CAPABILITY_CHANGE,
    # `nonchapter/write` 曾在这一格里（v1.13 的"先记不拦"：只喂统计，界面一格不画）。
    # v5.4 起它有显式分支：仍不画节点，但它喂给本轮一个 `counts.asset_writes`，
    # 读者是界面的「作者资产改动卡」。判据的理由也换了位置 —— 见那条分支的注释。
})


def _to_node(n: Dict[str, Any]) -> Any:
    """可变累加 dict → frozen 节点。"""
    if n.get("_type") == _TOOL:
        return ToolNode(
            node_id=n["node_id"], call_id=n["call_id"], name=n["name"],
            turn=n["turn"], step=n["step"], kind=n["kind"], headline=n["headline"],
            args=n.get("args") or {}, state=n["kind_state"],
            started_ts=n.get("started_ts", ""),
            duration_ms=n.get("duration_ms"), result=n.get("result"),
            result_truncated=n.get("result_truncated", False),
            total_chars=n.get("total_chars"), error=n.get("error"),
            error_code=n.get("error_code"), locations=tuple(n.get("locations") or ()),
            count=n.get("count"), count_total=n.get("count_total"),
            synthesized=n.get("synthesized", False),
            delegation=n.get("delegation"),
        )
    if n.get("_type") == _NOTICE:
        return NoticeNode(
            node_id=n["node_id"], turn=n["turn"], step=n["step"],
            kind=n["kind"], text=n["text"],
        )
    return AttemptNode(
        node_id=n["node_id"], turn=n["turn"], step=n["step"],
        reasoning=n.get("reasoning", ""), text=n.get("text", ""),
        reasoning_truncated=n.get("reasoning_truncated", False),
        text_truncated=n.get("text_truncated", False),
    )


def _counts(b: _Builder) -> Dict[str, int]:
    """本轮的数（done 车道覆盖率的分子）。

    plan 类工具（create_goal / update_goal）不重复计入动作数：它们是 `next` 车道，
    一次 `update_goal` 既进目标卡又算一次"干了活"，作者会看见两份。
    """
    tools = [n for n in b.nodes if n.get("_type") == _TOOL]
    return {
        "tool_calls": sum(1 for n in tools if n.get("kind") != KIND_PLAN),
        "notices": sum(1 for n in b.nodes if n.get("_type") == _NOTICE),
        # 作者资产被改了几次（射程判据在 `world_bible/assets.py`，不是这里）。
        # 读者：界面的「作者资产改动卡」——它决定这张卡出不出现，零请求。
        "asset_writes": b.asset_writes,
    }


def _finalize(b: _Builder) -> TurnProcess:
    return TurnProcess(
        turn=b.turn, user_text=b.user_text,
        nodes=tuple(
            _to_node(n) for n in sorted(b.nodes, key=lambda x: x.get("_seq") or 0)
        ),
        goal=GoalCard(**b.goal) if b.goal else None,
        answer_seq=b.answer_seq, answer=b.answer, status=b.status,
        voided=b.voided,
        counts=_counts(b), started_ts=b.started_ts, ended_ts=b.ended_ts,
        metadata=dict(b.metadata),
    )


def new_state() -> Dict[str, Any]:
    """合并状态的空壳：{turns: {轮号: 轮状态}, diagnostics: [...], unclaimed: [...]}。

    为什么这个函数存在：接收方（前端）自己 `{}` 起步时，字段名一写错就是
    "静默丢掉一整轮"。这里给一个形状，测试也用同一个形状。
    """
    return {"turns": {}, "diagnostics": [], "unclaimed": []}


def patch_scalar_fields() -> Tuple[str, ...]:
    """patch 里"按字段名覆盖"的那组轮次级标量 —— 合并规则的组成部分。

    单独成一个函数只有一个原因：前端那份翻译（`src/lib/transcriptStore.ts`）必须
    并**同一组**字段。双路等值那条测试比的是这里的参考合并，前端少并一个字段时它是绿的，
    线上却照样丢数据 —— 于是这份清单成了两边对账的东西（见同名测试）。

    悬句（`unclaimed_user_messages`）**不在这张表里**，与 `diagnostics` 同因：
    它是"只追加"的一份账，不是"这一轮的这个字段现在长这样"。
    """
    return ("user_text", "goal", "answer", "answer_seq", "status",
            "voided",
            "counts", "started_ts", "ended_ts", "metadata")


def merge_patch(state: Dict[str, Any], patch: TurnPatch) -> Dict[str, Any]:
    """把一份 patch 并进累计状态 —— **接收方做的正是这一步**。

    合并规则就三条，没有第四条：按 node_id 覆盖节点、按字段名覆盖标量、按到达顺序定序。
    把它放在这个模块里，是为了让 §10.1 那条"双路等值"测试能用**同一个合并**去比，
    而不是测试自己再发明一份规则 —— 那样测试是绿的、前端照旧可以是错的。
    前端那份是这段代码的翻译，不是另一套设计。
    """
    # 两份"只追加"的账必须在 `turn is None` 那次早退**之前**并入：悬句与诊断恰恰都
    # 是"不属于任何一轮"的那类东西，把它们放在早退之后就是让它们永远出不去。
    state["diagnostics"].extend(patch.diagnostics)
    state["unclaimed"].extend(patch.unclaimed_user_messages)
    if patch.turn is None:
        return state

    turn = state["turns"].get(patch.turn)
    if turn is None:
        turn = {"nodes": {}}
        state["turns"][patch.turn] = turn
    for node in patch.nodes:
        # dict 保序 = 到达顺序。重复 node_id 覆盖内容但**不挪位置** ——
        # tool/result 修的是那一格，不是把它移到末尾。
        turn["nodes"][node.node_id] = node
    for key in patch_scalar_fields():
        value = getattr(patch, key)
        if value is not None:
            turn[key] = value
    return state


def state_to_transcript(state: Dict[str, Any], last_seq: int = 0) -> Transcript:
    """累计状态 → Transcript（与 `fold()` 同一个出口类型，因此可逐字段比）。"""
    turns: List[TurnProcess] = []
    for turn_no in sorted(state["turns"]):
        t = state["turns"][turn_no]
        turns.append(TurnProcess(
            turn=turn_no,
            user_text=t.get("user_text", "") or "",
            # dict 的键序就是节点到达序，与 fold 里按 _seq 排序得到同一个结果
            nodes=tuple(t.get("nodes", {}).values()),
            goal=t.get("goal"),
            answer_seq=t.get("answer_seq"),
            answer=t.get("answer", "") or "",
            status=t.get("status"),
            # 缺键 = 没被作废。用 bool() 而不是 t.get(...,False)：合并状态里
            # 这个键只会以 True 出现过，任何别的东西都该按"没作废"处理。
            voided=bool(t.get("voided")),
            counts=dict(t.get("counts") or {}),
            started_ts=t.get("started_ts", "") or "",
            ended_ts=t.get("ended_ts", "") or "",
            metadata=dict(t.get("metadata") or {}),
        ))
    return Transcript(
        turns=tuple(turns),
        diagnostics=tuple(state["diagnostics"]),
        unclaimed_user_messages=tuple(state["unclaimed"]),
        last_seq=last_seq,
    )


def node_to_dict(node: Any) -> Dict[str, Any]:
    """投影节点 → 上线 JSON。

    带一个 `node_type` 标签而不是让前端猜字段：前端 merge 之后要渲染，
    而 ToolNode 与 NoticeNode 的字段集合有重叠（都有 turn/step），
    靠"有没有 result 字段"分辨类型迟早分辨不出新加的节点种类。

    刻意把 tuple 归一成 list：`asdict()` 对 tuple 是**保型**的，而 JSON 没有 tuple。
    不归一的话，走 SSE 的那份（经过一次真序列化）是 list、进程内直接调端点函数拿到的
    那份是 tuple —— 于是"两边字段一致"这件事只在生产环境成立，测试里全红，
    而它恰恰是要靠测试守住的。
    """
    out = {}
    for key, value in asdict(node).items():
        out[key] = list(value) if isinstance(value, tuple) else value
    out["node_type"] = {
        "ToolNode": "tool",
        "NoticeNode": "notice",
        "AttemptNode": "attempt",
        "GoalCard": "goal",
    }.get(type(node).__name__, type(node).__name__.lower())
    return out


def patch_to_dict(patch: TurnPatch) -> Dict[str, Any]:
    """TurnPatch → 上线 JSON（SSE 的 `process` 帧载荷就是它）。"""
    return {
        "turn": patch.turn,
        "seq": patch.seq,
        "user_text": patch.user_text,
        "nodes": [node_to_dict(n) for n in patch.nodes],
        "goal": node_to_dict(patch.goal) if patch.goal else None,
        "answer": patch.answer,
        "answer_seq": patch.answer_seq,
        "status": patch.status,
        # 三态直送：null = 这一格没变，true = 这一轮被作废。没有 false 这个取值，
        # 前端因此可以只管"来了就覆盖"，不必判断要不要清掉已有的作废位。
        "voided": patch.voided,
        "counts": patch.counts,
        "started_ts": patch.started_ts,
        "ended_ts": patch.ended_ts,
        "metadata": patch.metadata,
        "diagnostics": list(patch.diagnostics),
        "unclaimed_user_messages": list(patch.unclaimed_user_messages),
    }


def transcript_to_dict(transcript: Transcript) -> Dict[str, Any]:
    """Transcript → JSON（`GET /sessions/{id}/transcript` 的响应体）。

    与 `patch_to_dict` 必须在同一个文件里，是因为它们描述的是同一批节点。
    分两处写就有两份字段清单，然后"实时推来的节点少一个字段、刷新后多一个字段"
    这种查不动的毛病就会长出来 —— 而前端正是同时吃这两个口的。
    """
    return {
        "last_seq": transcript.last_seq,
        "turns": [turn_to_dict(t) for t in transcript.turns],
        "diagnostics": list(transcript.diagnostics),
        "unclaimed_user_messages": list(transcript.unclaimed_user_messages),
    }


def turn_to_dict(t: TurnProcess) -> Dict[str, Any]:
    return {
        "turn": t.turn,
        "user_text": t.user_text,
        "nodes": [node_to_dict(n) for n in t.nodes],
        "goal": node_to_dict(t.goal) if t.goal else None,
        "answer_seq": t.answer_seq,
        "answer": t.answer,
        "status": t.status,
        "voided": t.voided,
        "counts": dict(t.counts),
        "started_ts": t.started_ts,
        "ended_ts": t.ended_ts,
        "metadata": dict(t.metadata),
    }


def fold(events: Iterable[Dict[str, Any]]) -> Transcript:
    """把会话事件流折成 Transcript。

    历史回放（GET /transcript）走这里；实时增量走 `Projector.feed`，
    两者共用同一套分支 —— 这就是"刷新前后长得一样"的结构保证，
    不是靠两边各自小心。
    """
    projector = Projector()
    for event in events:
        projector.feed(event)
    return projector.transcript()


def fold_session(log) -> Transcript:
    """从会话事件流折一份投影。"""
    return fold(log.iter_events())
