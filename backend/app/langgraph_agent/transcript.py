"""会话过程投影 —— 事件流到"作者看得见的东西"的唯一折叠处

规格：docs/transcript-projection.md（§5 分层 / §6 事件字典 / §7 输出类型）。

为什么这个文件必须存在：
过程一旦被折叠两次，就必然不一致。此前同时存在三份折叠 —— Python 保存期
（ws_agent 的 collected_events）、TS 实时期（useChatStream.handleSSEEvent）、
Python 分析期（event_log.trajectory）。三份代码不可能长期一致，P2/P3/P9/P12
全是它的必然结果，与谁写错无关。本模块是第四份，也是最后一份：
**历史回放与实时增量都从这里出去**。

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

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.langgraph_agent.event_log import EventType
from app.tools.presentation import KIND_PLAN, present

# 工具结果的展示上限：事件流里存了 4000 字，UI 折叠态只给一句，
# 展开时给到这里为止。刻意小于存储上限，且**申报截了多少**（P6/P11 的解法是申报，
# 不是把两处改成同一个数 —— 那只会让下一次改动又把差值拉出来）。
_RESULT_INLINE_MAX = 600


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


@dataclass(frozen=True)
class NoticeNode:
    """系统提示（说话人是系统，不是模型）。见 §6.3。"""
    node_id: str
    turn: Optional[int]
    step: Optional[int]
    kind: str                      # budget / overflow / handoff / limit / quality / failure / info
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
    counts: Dict[str, int] = field(default_factory=dict)
    started_ts: str = ""
    ended_ts: str = ""


@dataclass(frozen=True)
class Transcript:
    turns: Tuple[TurnProcess, ...] = ()
    diagnostics: Tuple[Dict[str, Any], ...] = ()
    last_seq: int = 0


# ═══════════════════════════════════════════════════════════
# 折叠
# ═══════════════════════════════════════════════════════════

@dataclass
class _Builder:
    """可变累加器。只在 fold 内部活，Fold 结束即转成 frozen 节点。

    为什么要一层可变：frozen dataclass 每次改 state 都要整条重建，
    而一次 tool/result 只动三个字段。可变留在内部，输出仍然是不可变的。
    """
    turn: int
    user_text: str = ""
    nodes: List[Dict[str, Any]] = field(default_factory=list)
    by_call_id: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    goal: Optional[Dict[str, Any]] = None
    answer_seq: Optional[int] = None
    answer: str = ""
    status: Optional[str] = None
    started_ts: str = ""
    ended_ts: str = ""


def _diagnostic(out: List[Dict[str, Any]], kind: str, seq: Any, detail: str) -> None:
    out.append({"kind": kind, "seq": seq, "detail": detail})


def fold(events: Iterable[Dict[str, Any]]) -> Transcript:
    """把会话事件流折成 Transcript。

    历史回放（GET /transcript）与实时增量（SSE）共用这一个入口 ——
    这就是"刷新前后长得一样"的结构保证，不是靠两边各自小心。
    """
    builders: Dict[int, _Builder] = {}
    order: List[int] = []
    diagnostics: List[Dict[str, Any]] = []
    last_seq = 0
    # 不在任何 turn 内时到的事件（跨轮恢复期、repair 补写）挂到这个隐式轮，
    # 绝不丢弃 —— 丢了就等于那段过程从没发生过。
    fallback_turn = 0
    current_turn = fallback_turn
    # `user/message` 落在 `turn/start` **之前**（传输层先写用户消息，agent 后开轮次），
    # 所以它得先挂在这里，等下一个轮次出生时认领。丢了它就是"作者说的话没进历史"。
    pending_user_text: Optional[str] = None

    def builder(turn: int) -> _Builder:
        b = builders.get(turn)
        if b is None:
            b = _Builder(turn=turn)
            builders[turn] = b
            order.append(turn)
        return b

    for event in events:
        seq = event.get("seq")
        if isinstance(seq, int):
            last_seq = max(last_seq, seq)
        etype = event.get("type")
        data = event.get("data") or {}
        ts = event.get("ts", "") or ""

        # 坐标以事件里盖章的为准；缺了才退回"当前轮"（改造前的旧事件就是缺的）。
        turn = data.get("turn")
        turn = current_turn if turn is None else int(turn)
        step = data.get("step")

        if etype == EventType.USER_MESSAGE:
            pending_user_text = str(data.get("content") or "")
            continue

        if etype == EventType.TURN_START:
            current_turn = int(data.get("turn") or (current_turn + 1 if current_turn else 1))
            b = builder(current_turn)
            b.started_ts = ts
            if pending_user_text is not None:
                b.user_text = pending_user_text
                pending_user_text = None
            continue
        if etype == EventType.TURN_END:
            b = builder(current_turn)
            b.status = data.get("status") or "completed"
            b.ended_ts = ts
            # 收尾了 yet 有 call 无 result → lost。判定在这里派生，
            # 不需要谁去写"状态"字段（纪律 2）。
            for node in b.nodes:
                if node.get("kind_state") == "running":
                    node["kind_state"] = "lost"
            continue

        if etype == EventType.TOOL_CALL:
            b = builder(turn)
            call_id = data.get("call_id") or f"seq_{seq}"
            pres = present(data.get("name") or "", data.get("arguments") or {}, None)
            node = {
                "node_id": f"tool:{call_id}",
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
            b.nodes.append(node)
            if call_id in b.by_call_id:
                _diagnostic(diagnostics, "duplicate_call_id", seq, str(call_id))
            b.by_call_id[call_id] = node
            continue

        if etype == EventType.TOOL_RESULT:
            call_id = data.get("call_id")
            b = builder(turn)
            node = b.by_call_id.get(call_id) if call_id else None
            if node is None:
                # 孤儿 result：单独成格并记 diagnostic。
                # 静默丢掉就是"这一轮到底调了什么"永远查不清，那正是 P13 的病。
                _diagnostic(diagnostics, "unpaired_result", seq, str(call_id))
                node = {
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
            continue

        if etype == EventType.NOTICE:
            b = builder(turn)
            b.nodes.append({
                "node_id": f"notice:{seq}",
                "turn": turn,
                "step": step,
                "kind": data.get("kind") or "info",
                "text": str(data.get("text") or ""),
                "kind_state": None,
                "_seq": seq,
            })
            continue

        if etype == EventType.ASSISTANT_ATTEMPT:
            b = builder(turn)
            b.nodes.append({
                "node_id": f"attempt:{turn}:{step if step is not None else seq}",
                "turn": turn,
                "step": step,
                "reasoning": str(data.get("reasoning") or ""),
                "text": str(data.get("text") or ""),
                "reasoning_truncated": bool(data.get("reasoning_truncated")),
                "text_truncated": bool(data.get("text_truncated")),
                "kind_state": None,
                "_seq": seq,
            })
            continue

        if etype == EventType.GOAL_CHANGE:
            b = builder(turn)
            b.goal = {
                "node_id": f"goal:{data.get('goal_id') or seq}",
                "goal_id": str(data.get("goal_id") or ""),
                "title": str(data.get("title") or ""),
                "status": str(data.get("status") or "active"),
                "note": data.get("note"),
                "self_reported_progress": data.get("progress"),
                "updated_seq": seq or 0,
            }
            continue

        if etype == EventType.ASSISTANT_MESSAGE:
            b = builder(turn)
            content = str(data.get("content") or "")
            # 答案锚点取**最后一条非空** assistant/message：一轮里模型可能先说一段
            # 再补一段，正文区要显示的是它最终交付的那份。
            # 以前这个判断在前端（useChatStream 按插入序找 lastReply），
            # 于是"实时看 A、刷新看 B"是结构可能的，不只是偶发。
            if content.strip():
                b.answer_seq = seq
                b.answer = content
            continue

        if etype in _SILENT_EVENTS:
            continue

        _diagnostic(diagnostics, "unknown_event_type", seq, str(etype))

    turns: List[TurnProcess] = []
    for turn in sorted(order):
        turns.append(_finalize(builders[turn]))
    if pending_user_text:
        # 说了却没人认领的一句话：轮次从没为它开过（进程在 turn/start 前就断了，
        # 或这是一条改造前的旧事件）。如实留痕，绝不悄悄丢掉 —— 丢掉之后
        # 作者看到的是"我根本没说过这句"，而事实源里明明有。
        _diagnostic(diagnostics, "unattached_user_message", last_seq, pending_user_text[:80])
    return Transcript(turns=tuple(turns), diagnostics=tuple(diagnostics), last_seq=last_seq)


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
    EventType.STEP_START, EventType.STEP_END,
})


def _finalize(b: _Builder) -> TurnProcess:
    nodes: List[Any] = []
    for n in sorted(b.nodes, key=lambda x: x.get("_seq") or 0):
        state = n.get("kind_state")
        if state is None:
            if "notice" in n["node_id"]:
                nodes.append(NoticeNode(
                    node_id=n["node_id"], turn=n["turn"], step=n["step"],
                    kind=n["kind"], text=n["text"],
                ))
            else:
                nodes.append(AttemptNode(
                    node_id=n["node_id"], turn=n["turn"], step=n["step"],
                    reasoning=n.get("reasoning", ""), text=n.get("text", ""),
                    reasoning_truncated=n.get("reasoning_truncated", False),
                    text_truncated=n.get("text_truncated", False),
                ))
            continue
        nodes.append(ToolNode(
            node_id=n["node_id"], call_id=n["call_id"], name=n["name"],
            turn=n["turn"], step=n["step"], kind=n["kind"], headline=n["headline"],
            args=n.get("args") or {}, state=state, started_ts=n.get("started_ts", ""),
            duration_ms=n.get("duration_ms"), result=n.get("result"),
            result_truncated=n.get("result_truncated", False),
            total_chars=n.get("total_chars"), error=n.get("error"),
            error_code=n.get("error_code"), locations=tuple(n.get("locations") or ()),
            count=n.get("count"), count_total=n.get("count_total"),
            synthesized=n.get("synthesized", False),
        ))
    counts: Dict[str, int] = {
        "tool_calls": sum(1 for x in nodes if isinstance(x, ToolNode)),
        "notices": sum(1 for x in nodes if isinstance(x, NoticeNode)),
    }
    goal = None
    if b.goal:
        goal = GoalCard(**b.goal)
        # plan 类工具（create_goal/update_goal）不重复计入 done 车道的动作数
        counts["tool_calls"] -= sum(
            1 for x in nodes if isinstance(x, ToolNode) and x.kind == KIND_PLAN
        )
    return TurnProcess(
        turn=b.turn, user_text=b.user_text, nodes=tuple(nodes), goal=goal,
        answer_seq=b.answer_seq, answer=b.answer, status=b.status,
        counts=counts, started_ts=b.started_ts, ended_ts=b.ended_ts,
    )


def fold_session(log) -> Transcript:
    """从会话事件流折一份投影。"""
    return fold(log.iter_events())
