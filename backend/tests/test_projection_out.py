"""投影出流（事件流 → SSE）—— "进了事实源"与"出了流"是同一个动作。

`install_projection_sink` 把投影挂在 `SessionEventLog.append` 之后。挂在这里而不是
挂在各个 `push_*` 调用点上，理由只有一个：挂在 push_* 上等于要求每个产生事件的人
**另外记得**推一份给前端，忘一处就是 P12（"实时看得见、刷新才有"，或反过来）。
本文件验的就是这个"忘不掉"到底成不成立，以及实时那条路与刷新那条路是不是同一份东西。

规格：docs/transcript-projection.md §5（事件即传输）/ §9.1 步 4b / §10.1 / §10.9。
"""
import asyncio
import importlib
import json
import sys
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest

from app.langgraph_agent.event_log import (
    EventType, SessionEventLog, open_session_event_log,
)
from app.langgraph_agent.run_context import AgentRunContext
from app.langgraph_agent.sse.service import (
    get_sse_queue, set_sse_queue, install_projection_sink,
)
from app.langgraph_agent.state import NovelContext, create_initial_state
from app.langgraph_agent.transcript import (
    fold_session, Projector, transcript_to_dict,
)

# nodes/__init__ 把 agent_node 这个名字重绑成了函数，只能走 sys.modules 拿模块
an = importlib.import_module("app.langgraph_agent.nodes.agent_node")

SESSION = "sess_out"


def _parse(frame: str):
    etype, data = None, None
    for line in frame.strip().split("\n"):
        if line.startswith("event: "):
            etype = line[7:].strip()
        elif line.startswith("data: "):
            data = json.loads(line[6:])
    return etype, data


def _drain():
    """取空当前 run 的 SSE 队列（本文件的断言都按"这一批帧"为单位写）"""
    frames = []
    q = get_sse_queue()
    while q is not None and not q.empty():
        frames.append(q.get_nowait())
    return frames


def _bind_queue() -> asyncio.Queue:
    """给这"一次运行"绑一份出流队列（生产里这一步由 AgentRunContext 做）"""
    q: asyncio.Queue = asyncio.Queue()
    set_sse_queue(q)
    return q


def _record(seq, etype, data, ts="t"):
    return {"seq": seq, "ts": ts, "type": etype, "data": data}


def _patches(frames):
    """从 SSE 帧里挑出投影补丁（按到达顺序）"""
    out = []
    for f in frames:
        etype, data = _parse(f)
        if etype == "process" and data.get("patch"):
            out.append(data["patch"])
    return out


# ═════════════ 1. 挂上钩之后，写事件就自动出流 ═════════════

def test_writing_an_event_alone_emits_a_patch(tmp_path):
    """不经任何 push_*，只往事件流写一条 notice —— 它照样得出流。

    这条是 sink 的意义本身。如果"出流"依赖某个调用点记得推，这里就是零帧。
    """
    async def go():
        log = open_session_event_log(tmp_path, SESSION)
        _bind_queue()
        detach = install_projection_sink(log, SESSION)
        try:
            log.record_turn_start("续写第5章")
            log.record_notice("limit", "⏳ 剩余 3 轮")
            frames = []
            q = get_sse_queue()
            while not q.empty():
                frames.append(q.get_nowait())
        finally:
            detach()
            set_sse_queue(None)
        return frames

    frames = asyncio.run(go())

    notices = [n for p in _patches(frames) for n in p["nodes"] if n["node_type"] == "notice"]
    assert len(notices) == 1
    assert notices[0]["text"] == "⏳ 剩余 3 轮"
    assert notices[0]["kind"] == "limit"


def test_projection_failure_cannot_break_the_write(tmp_path):
    """投影挂掉必须不影响落盘：写进去才是事实，投影只是它的一次读出。

    反过来（让异常冒泡）的后果是"事件写一半 + 调用链炸"，那才是不可恢复的损坏。
    """
    log = SessionEventLog(tmp_path / "events" / "boom.jsonl", "boom")

    def _bad_sink(record):
        raise RuntimeError("投影自己炸了")

    log.set_sink(_bad_sink)
    seq = log.record_notice("info", "照常落盘")     # 不该抛
    log.set_sink(None)

    events = log.read_all()
    assert seq > 0
    assert [e["data"].get("text") for e in events] == ["照常落盘"], (
        "投影失败把写入一起带走了"
    )
    # 摘钩之后恢复正常
    log.record_notice("info", "第二条")
    assert len(log.read_all()) == 2


def test_detach_stops_the_flow_and_restores_the_previous_sink(tmp_path):
    """摘钩要还回上一层的槽，而不是一律清空（嵌套运行时才不会互相关掉）"""
    log = open_session_event_log(tmp_path, "nested")
    _bind_queue()
    outer_calls = []
    log.set_sink(outer_calls.append)

    detach = install_projection_sink(log, "nested")
    log.record_notice("info", "内层看得见")
    frames = []
    q = get_sse_queue()
    while not q.empty():
        frames.append(q.get_nowait())
    assert any(n.get("text") == "内层看得见"
               for p in _patches(frames) for n in p["nodes"]), "内层投影没出流"
    assert outer_calls == [], "同一层里两个投影同时出流（前端会看见两份）"

    detach()
    log.record_notice("info", "内层已经摘钩")
    set_sse_queue(None)
    assert [r["data"]["text"] for r in outer_calls] == ["内层已经摘钩"], (
        "detach 把上一层的投影一起关掉了"
    )


# ═════════════ 2. 真运行：done 车道 100% 覆盖 + 双路等值 ═════════════

class _ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        resp = self._script.pop(0) if self._script else SimpleNamespace(
            content="收尾", finish_reason="stop", tool_calls=None, reasoning_content=""
        )
        if result is not None:
            result.fill(resp)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def _resp(content="", tool_calls=None):
    return SimpleNamespace(
        content=content, finish_reason="stop", tool_calls=tool_calls,
        reasoning_content="",
    )


def _run_real_agent(monkeypatch, tmp_path):
    """跑一次真 agent_node（一个工具轮 + 一个答案轮），返回 (事件流, SSE 帧列表)"""
    from app.tools.registry import get_tool_registry

    async def _fake_execute(tool_name, parameters, *, call_id=None):
        from app.tools.base import ToolResult
        return ToolResult(success=True, message=f"读了 {parameters}", data={"path": "x"})

    registry = get_tool_registry()
    monkeypatch.setattr(registry, "_run_pipeline", _fake_execute, raising=False)
    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM([
        _resp("先看一眼原文", [SimpleNamespace(id="call_1", name="read_file",
                                              arguments={"file_path": "chapters/chapter_00005_雨夜.md"})]),
        _resp("第5章已改好。"),
    ]))

    async def go():
        async with AgentRunContext(session_id=SESSION, project_path=tmp_path) as ctx:
            state = create_initial_state(
                user_input="改第5章", user_id="u", session_id=SESSION,
                context=NovelContext(user_id="u"),
            )
            await an.agent_node(state, None)
            frames = []
            q = get_sse_queue()
            while not q.empty():
                frames.append(q.get_nowait())
            return ctx.event_log, frames

    log, frames = asyncio.run(go())
    return log, frames


def test_every_tool_call_shows_up_in_the_live_stream(monkeypatch, tmp_path):
    """§10.9 那条恒等式的实时化身：live patch 里的工具格数 == 事件流里 tool/call 条数。

    这就是 33.9% 那个数字的解药 —— 覆盖与否不取决于模型有没有汇报，
    也不取决于哪个调用点记得推，因为两者都已经不在链路上。
    """
    log, frames = _run_real_agent(monkeypatch, tmp_path)
    events = log.read_all()
    calls = [e for e in events if e["type"] == EventType.TOOL_CALL]
    assert calls, "样例运行应当真的调用过工具"

    tool_nodes = [n for p in _patches(frames) for n in p["nodes"] if n["node_type"] == "tool"]
    assert {n["node_id"] for n in tool_nodes} == {
        f"tool:{c['data']['call_id']}" for c in calls
    }, "实时看见的工具格与真实派发过的调用不是一批"
    # 同一格会被推两次（call → running、result → ok），这是 patch 的本意：
    # "变了的那一格"重推一次，而不是整轮重传。
    states = [n["state"] for n in tool_nodes]
    assert "running" in states, "派发时就得出流（P5：卡死的工具不至于零痕迹）"
    assert states[-1] == "ok", "结果到达后同一格收敛到 ok"


def test_live_patches_reproduce_the_replay_transcript(monkeypatch, tmp_path):
    """§10.1 的真身：把 SSE 推来的 patch 按顺序并起来，必须与事后全量重放同形。

    合并是**现场重写的一份笨合并**（按 node_id 覆盖、按字段名覆盖），不是调
    `Projector` —— 因为它模拟的是前端拿到 JSON 之后做的事。两边比的是 wire 形态，
    所以"/transcript 里有的字段实时没推来"这种漏也躲不过去。
    """
    log, frames = _run_real_agent(monkeypatch, tmp_path)
    patches = _patches(frames)
    assert patches, "一次真运行应当产出投影"

    turns = {}
    for p in patches:
        if p["turn"] is None:
            continue
        t = turns.setdefault(p["turn"], {"nodes": {}, "answer": "", "status": None,
                                         "counts": {}, "goal": None,
                                         "user_text": "", "metadata": {}})
        for node in p["nodes"]:
            t["nodes"][node["node_id"]] = node      # 覆盖内容，不挪位置
        for key in ("answer", "status", "counts", "goal", "user_text", "metadata"):
            if p.get(key) is not None:
                t[key] = p[key]

    replay = transcript_to_dict(fold_session(log))
    live_turns = [
        {
            "turn": no,
            # 到达顺序 == 事件顺序 == 重放里按 _seq 排出来的顺序
            "nodes": list(t["nodes"].values()),
            "goal": t["goal"],
            "answer": t["answer"],
            "status": t["status"],
            "counts": t["counts"],
            "user_text": t["user_text"],
            "metadata": t["metadata"],
        }
        for no, t in sorted(turns.items())
    ]
    replay_same = [
        {
            "turn": r["turn"],
            "nodes": r["nodes"],
            "goal": r["goal"],
            "answer": r["answer"],
            "status": r["status"],
            "counts": r["counts"],
            "user_text": r["user_text"],
            "metadata": r["metadata"],
        }
        for r in replay["turns"]
    ]
    assert live_turns == replay_same, "实时与刷新折出了两份不同的过程"


def test_turn_accounting_arrives_with_the_answer_not_as_a_second_frame(monkeypatch, tmp_path):
    """记账（token / 命中率 / 成本）跟着答案那一格出流，不再单独占一帧。

    它以前是一帧"正文为空、只带 stats 的 content 事件"。三样东西因此叠在一起：
    空正文的正文事件是反类型；反类型会被前端当成最终回复再存一遍；
    而这本账本来就长在 `assistant/message` 那条消息上 —— 它已经有自己的格子。
    """
    log, frames = _run_real_agent(monkeypatch, tmp_path)
    patches = _patches(frames)

    with_meta = [p["metadata"] for p in patches if p.get("metadata")]
    assert len(with_meta) == 1, f"一轮一次记账，实得 {len(with_meta)}"
    meta = with_meta[0]
    assert {"tokens", "prompt_tokens", "completion_tokens", "cache_hit_rate",
            "cost_rmb"} <= set(meta), f"记账字段不全：{sorted(meta)}"

    # 与事件流里那条 assistant/message 是**同一份**换算，不是第二次算出来的
    msgs = [e for e in log.read_all() if e["type"] == EventType.ASSISTANT_MESSAGE]
    assert meta == msgs[-1]["data"]["metadata"], "实时那本账与落盘那本账不是同一本"

    assert not [d for _, d in map(_parse, frames) if d.get("stats")], (
        "stats 帧不许回来：记账走 patch.metadata，与答案同格同时到"
    )

    # 双路等值：刷新那条路（全量重放）拿到的必须是同一个数
    replay = transcript_to_dict(fold_session(log))
    assert replay["turns"][-1]["metadata"] == meta


def test_answer_arrives_as_a_node_not_as_a_transcription(monkeypatch, tmp_path):
    """答案走 patch 的 `answer` 字段（后端判定），不是"最后一段正文"的猜测。

    以前这件事在前端：`useChatStream` 收到 DONE 时遍历 thinkingSteps 找
    `lastReply`。于是"实时看 A、刷新看 B"结构上就可能发生，而不只是偶发。
    """
    _log, frames = _run_real_agent(monkeypatch, tmp_path)
    answers = [p["answer"] for p in _patches(frames) if p.get("answer")]
    assert answers == ["第5章已改好。"], (
        "过渡语（" + "先看一眼原文" + "）不该作为答案出现，它属于 attempt 那一格"
    )


def test_the_users_own_words_are_there_from_the_first_patch(tmp_path):
    """作者那句话是实时流的**第一个字段**，不是刷新之后才补上的。

    `user/message` 是本次运行里唯一一件发生在"本 run 的事件流绑定"之前的事
    （传输层写完才建运行上下文）。缺的从来不是数据，是喂给投影的时机 ——
    所以装钩之前要把尾部那几条 `user/message` 按同一个 `feed` 喂进去。
    少了这一步，前端就只能自己补一份回声，而"自己补的那一份"历来就是第二份折叠
    的起点（P12 只剩这一个入口，堵住它）。

    样本里刻意先放一**整轮**已完成的对话：种子只能取尾部那一句。
    把历史上每句话都喂一遍的写法会红 —— 它既会把前一句报成"没人认领"，
    也会让前端凭空多出一格已经看见过的东西。
    """
    from app.langgraph_agent.event_log import set_current_event_log

    async def go():
        # 传输层用的是**另一个** SessionEventLog 实例写这些话 —— 缺口成立的前提
        writer = open_session_event_log(tmp_path, "seed")
        writer.record_chat_message("user", "上一轮问的那句")
        writer.record_turn_start("上一轮问的那句")
        writer.record_turn_end(status="completed")
        writer.record_chat_message("user", "把第五章节奏收紧，砍掉回忆段")

        log = open_session_event_log(tmp_path, "seed")
        set_current_event_log(log)
        _bind_queue()
        detach = install_projection_sink(log, "seed")
        try:
            log.record_turn_start("把第五章节奏收紧")
            log.record_notice("limit", "⏳ 剩余 3 轮")
            frames = _drain()
        finally:
            detach()
            set_sse_queue(None)
            set_current_event_log(None)
        return frames, log

    frames, log = asyncio.run(go())
    patches = _patches(frames)
    carried = [p.get("user_text") for p in patches if p.get("user_text")]
    assert carried == ["把第五章节奏收紧，砍掉回忆段"], (
        f"实时流里作者那句话出现在 {carried}，应当只在新一轮出生时出现一次"
    )
    dropped = [m for p in patches for m in p["unclaimed_user_messages"]]
    assert dropped == [], f"种子把已经认领过的历史也喂了一遍：{dropped}"

    # 双路等值：这一格实时与刷新必须是同一个值，不是"实时靠前端补"
    replay = fold_session(log)
    assert replay.turns[-1].user_text == "把第五章节奏收紧，砍掉回忆段"
    assert replay.turns[0].user_text == "上一轮问的那句"


def test_two_unclaimed_user_messages_leave_a_trace_instead_of_vanishing():
    """连着两句都没被轮次认领：前一句必须**当场**交出去，不能悄悄被后一句盖掉。

    断言写在 `feed(b)` 的返回值上，而不是"最后 flush 出来的那一份"上：
    靠 flush 兜底也能把它送出去，但那是**另一条路**（事件当场没出流、等收尾才补）——
    而"要有人记得在收尾时补一次"正是本次重构拆掉的那类纪律。

    交的是一等条目，**不是** diagnostics 的一行：这条不是"过程记录缺了一格"（作者
    无从行动、只能红在测试里），而是"我有一句话没人在场接住"（作者原地能重发）。
    两个判据不许抢同一件事。
    """
    a = _record(1, EventType.USER_MESSAGE, {"content": "在吗？"}, ts="2026-10-14T13:38:09")
    b = _record(2, EventType.USER_MESSAGE, {"content": "帮我改第五章"}, ts="2026-10-16T09:25:06")

    projector = Projector()
    assert projector.feed(a) is None, "第一条只是挂起，还没有任何可见变化"
    second = projector.feed(b)
    assert second is not None, (
        "被盖掉的那句在**它被盖掉的那一刻**就该出流，不该等收尾才想起来"
    )
    assert second.turn is None, "这句话不属于任何一轮，不该凭空长出一轮"
    assert second.unclaimed_user_messages == (
        {"seq": 1, "ts": "2026-10-14T13:38:09", "text": "在吗？"},
    ), (
        "交的必须是**那句被盖掉的话自己**的 seq 与 ts。旧写法把被盖掉那句报在新事件的"
        "坐标上（盘上实测：#1210 那句被报成 #1212），作者照着那个号去找，找到的是另一句"
    )
    assert second.diagnostics == (), (
        "悬句不再进「事件流对不上」那笔账：同一件事被两个判据各报一遍，"
        "作者只会学会把两条一起划掉"
    )


def test_the_seed_path_delivers_the_same_unclaimed_lines_as_replay(tmp_path):
    """种子出流的那条路，交出去的悬句必须与全量重放**同一批**（一条不多，一条不少）。

    这条钉的是刚踩到的那个坑：种子如果直接调 `Projector.feed` 并把返回值丢掉，
    它折出来的东西就静默消失 —— 测试全绿、线上少一条，且没有任何人会知道。
    """
    from app.langgraph_agent.event_log import set_current_event_log

    async def go():
        writer = open_session_event_log(tmp_path, "twopending")
        writer.record_chat_message("user", "在吗？")
        writer.record_chat_message("user", "帮我改第五章")   # 上一轮崩在这两句之间
        log = open_session_event_log(tmp_path, "twopending")
        set_current_event_log(log)
        _bind_queue()
        detach = install_projection_sink(log, "twopending")
        try:
            frames = _drain()
        finally:
            detach()                       # flush 在这里补最后一条
            frames += _drain()
            set_sse_queue(None)
            set_current_event_log(None)
        return frames, log

    frames, log = asyncio.run(go())
    on_the_wire = sorted(
        (m["seq"], m["text"]) for p in _patches(frames) for m in p["unclaimed_user_messages"]
    )
    replay_tr = fold_session(log)
    replay = sorted((m["seq"], m["text"]) for m in replay_tr.unclaimed_user_messages)
    assert [t for _, t in on_the_wire] == ["在吗？", "帮我改第五章"], (
        f"两句都该交出去（一句被盖掉、一句悬在流末），实时只给了 {on_the_wire}"
    )
    assert on_the_wire == replay, f"实时 {on_the_wire} != 重放 {replay}"
    assert replay_tr.diagnostics == (), (
        f"同一件事又记进诊断账，作者会看见两遍：{replay_tr.diagnostics}"
    )


# ═════════════ 4. 借道：子运行的进度走父那条流 ═════════════
#
# 子不在任何 HTTP 请求里，它自己那份 SSE 队列没有读者。`AgentRunContext(relay_queue=…)`
# 让它把 patch 寄到父的队列上 —— 谁的流有人在读就借谁的走。借道不改归属：
# 每一帧仍带着自己的 session_id，前端据此分桶（少了它就会把子的第 3 轮画到父的第 3 轮上）。

def test_a_childs_progress_rides_the_parents_stream(monkeypatch, tmp_path):
    """派一个子：它的过程要出现在**父那条流**上，并且每一帧写着子的会话 id。"""
    from app.langgraph_agent.subagent import run_subagent_once
    from app.tools.registry import get_tool_registry

    async def _fake_execute(tool_name, parameters, *, call_id=None):
        from app.tools.base import ToolResult
        return ToolResult(success=True, message=f"读了 {parameters}", data=None)

    monkeypatch.setattr(get_tool_registry(), "_run_pipeline", _fake_execute, raising=False)
    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM([
        _resp("子先读一眼原文", [SimpleNamespace(
            id="kid_1", name="read_file",
            arguments={"file_path": "chapters/chapter_00005_雨夜.md"})]),
        _resp("子写出来的那章正文。"),
    ]))

    async def go():
        async with AgentRunContext(session_id=SESSION, project_path=tmp_path) as ctx:
            ctx.event_log.record_turn_start("派个子写第7章")
            ctx.event_log.record_tool_call("spawn_subagent", {"task": "写第7章"}, call_id="cS")
            out = await run_subagent_once(
                "写第7章", parent_log=ctx.event_log, project_path=tmp_path, call_id="cS")
            return out, _drain()

    out, frames = asyncio.run(go())
    assert out.ok, out.error
    parsed = [d for _, d in map(_parse, frames)]
    kid, parent = out.child_session_id, SESSION

    assert all(d.get("session_id") for d in parsed), (
        f"有帧没写自己属于哪条会话：{[d.get('session_id') for d in parsed]}"
    )
    frames_of_kid = [d for d in parsed if d["session_id"] == kid]
    frames_of_parent = [d for d in parsed if d["session_id"] == parent]
    assert frames_of_kid, "子的进度没寄到父这条流上（作者看不见子在写什么）"
    assert frames_of_parent, "借道把父自己的帧挤掉了"

    # 子那一侧看得见它自己的过程：工具格 + 答案 + 收尾（面板据此停转圈）
    kid_tools = [n for d in frames_of_kid for n in (d.get("patch") or {}).get("nodes", [])
                 if n["node_type"] == "tool"]
    assert {n["call_id"] for n in kid_tools} == {"kid_1"}, (
        f"子那一格没出流，实得 {[(n['name'], n['state']) for n in kid_tools]}"
    )
    kid_texts = json.dumps([d.get("patch") for d in frames_of_kid], ensure_ascii=False)
    assert "子写出来的那章正文。" in kid_texts
    assert any((d.get("patch") or {}).get("status") for d in frames_of_kid), (
        "子那一轮收尾了却没出流：内嵌的那块面板会一直转圈"
    )
    # 归属不串：父的帧里一个字节都不该出现子的正文
    parent_texts = json.dumps([d.get("patch") for d in frames_of_parent], ensure_ascii=False)
    assert "子写出来的那章正文。" not in parent_texts, "子的过程混进了父的帧里"
    assert "spawn_subagent" in parent_texts, "父那一格（这次委派本身）仍在父的帧里"

    # 顺序本身就是"派发即指针 + 借道"的合取：父的 spawn 帧先到，子的帧随后
    order = [d["session_id"] for d in parsed]
    assert order.index(kid) > order.index(parent), f"子的帧比父的派发还早到：{order}"

    # 逐字预览那一类帧同样要标着归属。它们不是事实（随后被 patch 覆盖），
    # 但它们在**借道**这条流上 —— 没标就会被并进父那一格的 live 里，
    # 于是父的正文预览里凭空长出半句子的话。
    previews = [d for et, d in map(_parse, frames) if et in ("content", "thought")]
    assert previews, "子在逐字生成，预览帧本该在这条流上"
    assert all(d["session_id"] == kid for d in previews), (
        f"子的预览没标归属：{[d.get('session_id') for d in previews]}"
    )


def test_two_children_do_not_blend_into_one_another(monkeypatch, tmp_path):
    """并发两个子：三条会话的帧混在同一条流里，各归各的归属。

    这是"同屏产出多个角色"的真实形状。串了会怎样：两个子长得一模一样，
    而看上去完全正常 —— 没有任何一条错误会因此冒出来。
    """
    from app.langgraph_agent.subagent import run_subagent_once
    from app.tools.registry import get_tool_registry

    async def _fake_execute(tool_name, parameters, *, call_id=None):
        from app.tools.base import ToolResult
        return ToolResult(success=True, message="读了", data=None)

    monkeypatch.setattr(get_tool_registry(), "_run_pipeline", _fake_execute, raising=False)

    class _PerChildLLM:
        async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kw):
            joined = " ".join(str(m.get("content") or "") for m in (messages or []))
            who = "B" if "苏执视角 B" in joined else "A"
            resp = _resp(f"角色 {who} 的稿子")
            if result is not None:
                result.fill(resp)
            yield "#content" + resp.content

        async def chat(self, *args, **kw):
            return SimpleNamespace(content="")

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _PerChildLLM())

    async def go():
        async with AgentRunContext(session_id="sess_two", project_path=tmp_path) as ctx:
            ctx.event_log.record_turn_start("同时写两个角色")
            a, b = await asyncio.gather(
                run_subagent_once("林念视角 A", parent_log=ctx.event_log,
                                  project_path=tmp_path, call_id="cA"),
                run_subagent_once("苏执视角 B", parent_log=ctx.event_log,
                                  project_path=tmp_path, call_id="cB"),
            )
            return a, b, _drain()

    a, b, frames = asyncio.run(go())
    assert a.ok and b.ok, (a.error, b.error)
    parsed = [d for _, d in map(_parse, frames)]
    by_sid = {}
    for d in parsed:
        by_sid.setdefault(d["session_id"], []).append(
            json.dumps(d.get("patch"), ensure_ascii=False))

    assert {"sess_two", a.child_session_id, b.child_session_id} <= set(by_sid), (
        f"三条会话都该在这条流上出现，实得 {sorted(by_sid)}"
    )
    for who, other in ((a, b), (b, a)):
        mine = "".join(by_sid[who.child_session_id])
        theirs = "".join(by_sid[other.child_session_id])
        tag = f"角色 {'A' if who is a else 'B'} 的稿子"
        assert tag in mine, f"{tag} 没出现在它自己的会话里"
        assert tag not in theirs and tag not in "".join(by_sid["sess_two"]), (
            f"{tag} 串到别人的帧里去了"
        )


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
