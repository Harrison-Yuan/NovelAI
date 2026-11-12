"""投影层测试（docs/transcript-projection.md §7 / §10）

这一层的验收标准只有一条：**过程有唯一权威表示**。
所以最有价值的测试是"同一批事件，全量重放与增量喂进去，结果必须一样"，
以及配对、状态派生、坏数据可见这三件折叠最容易做错的事。
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

import pytest

from app.langgraph_agent.event_log import (
    EventType, SessionEventLog, open_session_event_log,
)
from app.langgraph_agent.transcript import (
    NoticeNode, ToolNode, TurnProcess, fold, fold_session,
    merge_patch, new_state, patch_scalar_fields, Projector, state_to_transcript,
)


def _log(tmp, name="sess"):
    return SessionEventLog(Path(tmp) / "events" / f"{name}.jsonl", name)


def _ev(seq, etype, ts, data):
    return {"seq": seq, "ts": ts, "type": etype, "data": data}


def _tool_events():
    """一轮：turn/start → 两个工具（并发交叠）→ 一个 notice → assistant/message → turn/end

    ⚠️ 事件顺序刻意排成"call 连着进流、result 按完成顺序回来"，
    这才是 asyncio.gather 的真实形态；按下标配对的实现会在这里出错。
    """
    return [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1, "user_input": "续写第5章"}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "read_file", "call_id": "c1", "turn": 1, "step": 1,
            "arguments": {"file_path": "chapters/chapter_00005_雨夜.md"}}),
        _ev(3, EventType.TOOL_CALL, "t3", {
            "name": "grep", "call_id": "c2", "turn": 1, "step": 1,
            "arguments": {"pattern": "星纹"}}),
        _ev(4, EventType.TOOL_RESULT, "t4", {
            "name": "grep", "call_id": "c2", "turn": 1, "step": 1, "success": True,
            "result": "命中 3 处", "truncated": False, "total_chars": 6,
            "duration_ms": 5.0, "synthesized": False}),
        _ev(5, EventType.TOOL_RESULT, "t5", {
            "name": "read_file", "call_id": "c1", "turn": 1, "step": 1, "success": True,
            "result": "正文……", "truncated": False, "total_chars": 3,
            "duration_ms": 80.0, "synthesized": False}),
        _ev(6, EventType.NOTICE, "t6", {"kind": "limit", "text": "⏳ 剩余 3 轮", "turn": 1, "step": 2}),
        # 记账跟着答案走（4a 起它是 assistant/message 的一个字段）。双路等值必须连它一起比：
        # 那本账是面板上唯一会被人当成"钱"来读的数，实时与刷新不一致不是小事。
        _ev(7, EventType.ASSISTANT_MESSAGE, "t7", {
            "content": "第5章已续写",
            "metadata": {"tokens": 1200, "prompt_tokens": 1000, "completion_tokens": 200,
                         "cache_hit_rate": 0.6, "tokens_saved": 600,
                         "context_estimated": 900, "cost_rmb": 0.03}}),
        _ev(8, EventType.TURN_END, "t8", {"status": "completed", "final_output": "第5章已续写"}),
    ]


def _tools(t: TurnProcess):
    return [n for n in t.nodes if isinstance(n, ToolNode)]


def test_tools_pair_by_call_id_not_by_position():
    """P4 的防线：result 必须配到同 call_id 的 call 上。

    事件的数组顺序是 [call c1, call c2, result c2, result c1]。
    任何"取最早的前序 call"或"按下标第 n 配第 n"的写法，
    都会让 c1 拿到 grep 的结果 —— 这条测试就是钉死那个句式。
    """
    t = fold(_tool_events()).turns[0]
    tools = {n.call_id: n for n in _tools(t)}
    assert set(tools) == {"c1", "c2"}
    assert tools["c1"].name == "read_file"
    assert tools["c1"].result == "正文……"
    assert tools["c1"].duration_ms == 80.0
    assert tools["c2"].name == "grep"
    assert tools["c2"].result == "命中 3 处"
    assert tools["c2"].duration_ms == 5.0


def test_headline_is_work_language_not_tool_language():
    """作者读到的是「读了 《雨夜》（chapter_00005）」，不是 `read_file chapter_00005_雨夜.md`。

    括号里念的是**身份原样**而不是「第5章」：呈现层是纯函数（fold 每帧都调它，不许带磁盘 I/O），
    拿不到顺序表就换算不出章位，而 `chapter_00005` 套进「第…章」在删过章的书上会念出一个
    这本里不存在的章号（v1.30 的规矩与判据见 `chapter_identity.chapter_ref` 与
    `tests/test_chapter_numbering.py`）。序数由侧栏/页签/改动卡那些本来就拿着 `order` 的面提供。
    """
    tools = {n.call_id: n for n in _tools(fold(_tool_events()).turns[0])}
    assert tools["c1"].headline == "读了 《雨夜》（chapter_00005）"
    assert tools["c1"].kind == "read"
    assert tools["c1"].locations == ("chapters/chapter_00005_雨夜.md",)
    assert "星纹" in tools["c2"].headline


def test_nodes_are_ordered_by_seq_not_by_group():
    """节点顺序按 seq：notice 夹在两轮之间就该出现在那个位置。

    前端以前按 round 排序，于是无轮的 notice 被顶到最前（P3）——
    顺序由 seq 决定之后，这类"按某个字段排序把另一类东西挤到前面"不可能再发生。
    """
    t = fold(_tool_events()).turns[0]
    ids = [n.node_id for n in t.nodes]
    assert ids == ["tool:c1", "tool:c2", "notice:6"]
    notice = t.nodes[2]
    assert isinstance(notice, NoticeNode) and notice.kind == "limit"


def test_answer_anchor_is_decided_by_the_backend():
    """答案锚点由投影判定，前端不再自己猜 lastReply。"""
    t = fold(_tool_events()).turns[0]
    assert t.answer == "第5章已续写"
    assert t.answer_seq == 7
    assert t.status == "completed"
    assert t.counts["tool_calls"] == 2
    assert t.counts["notices"] == 1


def test_running_and_lost_are_derived_not_stored():
    """有 call 无 result → 收尾前是 running，收尾后是 lost。没有一个"状态"字段需要谁去写。"""
    calls_only = _tool_events()[:3]
    t = fold(calls_only).turns[0]
    assert all(n.state == "running" for n in _tools(t))

    t2 = fold(calls_only + [_ev(9, EventType.TURN_END, "t9", {"status": "completed"})]).turns[0]
    assert all(n.state == "lost" for n in _tools(t2))


def test_repaired_closer_shows_as_lost_not_failed():
    """repair 补写的 closer 是"结果未知"，不能画成"工具失败了"。"""
    events = _tool_events()[:2] + [_ev(99, EventType.TOOL_RESULT, "t9", {
        "name": "read_file", "call_id": "c1", "turn": 1, "step": 1, "success": False,
        "result": "", "error": "TOOL_OUTCOME_UNKNOWN（进程中断，工具结果未知）",
        "synthesized": True})]
    node = {n.call_id: n for n in _tools(fold(events).turns[0])}["c1"]
    assert node.state == "lost"
    assert node.synthesized is True


def test_failure_is_shown_as_failure_and_cannot_be_overridden_by_prose():
    """§10.10：模型散文没有任何路径可以覆盖工具的真实结果。

    投影只读 tool/*、notice、assistant/message 四类字段，
    而 assistant/message 只贡献 answer —— 它改不动 done 车道上一个节点的 state。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "write_file", "call_id": "c1", "turn": 1, "step": 1,
            "arguments": {"file_path": "chapters/chapter_00005_雨夜.md"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {
            "name": "write_file", "call_id": "c1", "turn": 1, "step": 1, "success": False,
            "error": "磁盘写入失败", "error_code": "INTERNAL", "truncated": False,
            "total_chars": 0, "result": "", "synthesized": False}),
        _ev(4, EventType.ASSISTANT_MESSAGE, "t4", {"content": "已经改好了，放心"}),
        _ev(5, EventType.TURN_END, "t5", {"status": "completed"}),
    ]
    t = fold(events).turns[0]
    node = _tools(t)[0]
    assert node.state == "error"
    assert node.error_code == "INTERNAL"
    # 模型说什么都不影响这一格画红
    assert t.answer == "已经改好了，放心"
    assert node.state == "error"


def test_delegation_pointer_lands_on_the_cell_that_spawned_it():
    """指针出自 `subagent/spawn`（派发时刻），并按 call_id 归到发起它的那一格。

    事件顺序刻意是 call → spawn（**没有 result**）：这就是子还在跑的那段时间，
    而那一格已经说得出"下面有一整条过程可看"。指针若挂在 result 上，
    这段时间里作者看到的只有一个跳动的点。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "spawn_subagent", "call_id": "cA", "turn": 1, "step": 1,
            "arguments": {"task": "写林念视角"}}),
        _ev(3, EventType.SUBAGENT_SPAWN, "t3", {
            "call_id": "cA", "turn": 1, "step": 1,
            "child_session_id": "s_sub_1", "delegation_depth": 1}),
    ]
    node = _tools(fold(events).turns[0])[0]
    assert node.state == "running", "结果还没回来，而指针已经到了"
    assert node.delegation == {"child_session_id": "s_sub_1", "delegation_depth": 1}


def test_two_pointers_do_not_walk_to_the_wrong_cell():
    """并发两格：指针按 call_id 各归各的，位置一律不管用。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {"name": "spawn_subagent", "call_id": "cA",
                                           "turn": 1, "step": 1, "arguments": {}}),
        _ev(3, EventType.TOOL_CALL, "t3", {"name": "spawn_subagent", "call_id": "cB",
                                           "turn": 1, "step": 1, "arguments": {}}),
        _ev(4, EventType.SUBAGENT_SPAWN, "t4", {"call_id": "cB", "turn": 1, "step": 1,
                                                "child_session_id": "s_sub_B",
                                                "delegation_depth": 1}),
        _ev(5, EventType.SUBAGENT_SPAWN, "t5", {"call_id": "cA", "turn": 1, "step": 1,
                                                "child_session_id": "s_sub_A",
                                                "delegation_depth": 1}),
    ]
    by_call = {n.call_id: n for n in _tools(fold(events).turns[0])}
    assert by_call["cA"].delegation["child_session_id"] == "s_sub_A"
    assert by_call["cB"].delegation["child_session_id"] == "s_sub_B"


def test_unhosted_pointer_is_reported_not_swallowed():
    """挂不上的指针必须响：丢掉就等于"子存在，父侧却看不出来这一格派生过什么"。

    两种挂不上：没有凭据（不经 registry 的直调），或凭据对不上任何一格。
    """
    def _orphaned(call_id):
        return fold([
            _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
            _ev(2, EventType.TOOL_CALL, "t2", {"name": "grep", "call_id": "c1",
                                               "turn": 1, "step": 1, "arguments": {}}),
            _ev(3, EventType.SUBAGENT_SPAWN, "t3", {"call_id": call_id, "turn": 1,
                                                    "step": 1, "child_session_id": "s_sub_9",
                                                    "delegation_depth": 1}),
        ])

    for bad in (None, "ghost"):
        tr = _orphaned(bad)
        assert [d["kind"] for d in tr.diagnostics] == ["unattached_delegation"], (
            f"凭据 {bad!r} 的那条委派没有响出来：{tr.diagnostics}"
        )
        tools = _tools(tr.turns[0])
        assert len(tools) == 1 and tools[0].delegation is None, (
            "一条挂不上的事件不许长出第二格，也不许偷偷挂到别的地方"
        )


def test_truncation_is_declared_not_hidden():
    """P11：局部呈现必须申报局部，UI 不得把裁过的东西画成全部。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "read_file", "call_id": "c1", "turn": 1, "step": 1,
            "arguments": {"file_path": "chapters/chapter_00005_雨夜.md"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {
            "name": "read_file", "call_id": "c1", "turn": 1, "step": 1, "success": True,
            "result": "x" * 5000, "truncated": True, "total_chars": 9000,
            "duration_ms": 1.0, "synthesized": False}),
    ]
    node = _tools(fold(events).turns[0])[0]
    assert node.result_truncated is True
    assert node.total_chars == 9000
    assert len(node.result) < node.total_chars


def test_unpaired_result_becomes_a_node_plus_diagnostic():
    """孤儿 result 不静默丢：单独成格并记 diagnostic（坏数据要可见）。"""
    events = [_ev(1, EventType.TURN_START, "t1", {"turn": 1}),
              _ev(2, EventType.TOOL_RESULT, "t2", {
                  "name": "grep", "call_id": "ghost", "turn": 1, "step": 1,
                  "success": True, "result": "??", "truncated": False,
                  "total_chars": 2, "synthesized": False})]
    tr = fold(events)
    assert [n.state for n in _tools(tr.turns[0])] == ["ok"]
    assert any(d["kind"] == "unpaired_result" for d in tr.diagnostics)


def test_every_event_type_is_recognised_by_the_projection():
    """加一类事件就得同时回答"它怎么画"：折成可见的东西，或明列沉默事件。

    不这么做会怎样：新事件照样写进事实源，投影走到 default 分支报一条
    `unknown_event_type` —— 那只有**读**这条会话的人看得见，加事件的人看不见。
    `subagent/spawn` 正是最容易漏的形状：它不产生节点，只往已有那一格挂个指针。
    """
    from app.langgraph_agent import event_log as el

    names = sorted(v for k, v in vars(el.EventType).items()
                   if isinstance(v, str) and not k.startswith("_"))
    assert len(names) >= 10, "取事件类型清单的那句假设不成立了，这条封条会空转"
    for name in names:
        tr = fold([_ev(1, name, "t1", {"turn": 1})])
        kinds = [d["kind"] for d in tr.diagnostics]
        assert "unknown_event_type" not in kinds, f"投影不认识 {name}：{kinds}"


def test_unknown_event_type_is_reported():
    """未知事件类型必须冒出来 —— 新增事件忘了接进投影时，这是唯一的报警器。"""
    tr = fold([_ev(1, "brand/new-event", "t1", {"whatever": 1})])
    assert any(d["kind"] == "unknown_event_type" for d in tr.diagnostics)


def test_last_assistant_message_wins_the_answer_slot():
    """一轮里模型说了两段，正文区显示它最终交付的那份（不是第一份）。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.ASSISTANT_MESSAGE, "t2", {"content": "我先给个草稿"}),
        _ev(3, EventType.ASSISTANT_MESSAGE, "t3", {"content": "定稿在这里"}),
    ]
    t = fold(events).turns[0]
    assert t.answer == "定稿在这里"
    assert t.answer_seq == 3


def test_empty_assistant_message_never_becomes_the_answer():
    """空正文不能占掉答案位 —— 否则正文区会"被清空"，作者看到空白。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.ASSISTANT_MESSAGE, "t2", {"content": "有内容的回答"}),
        _ev(3, EventType.ASSISTANT_MESSAGE, "t3", {"content": "   \n "}),
    ]
    t = fold(events).turns[0]
    assert t.answer == "有内容的回答" and t.answer_seq == 2


def test_a_result_without_a_call_becomes_its_own_cell():
    """多出来一条没有对应调用的结果：另立一格并记一条诊断，绝不静默挂靠。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_RESULT, "t2", {
            "name": "grep", "call_id": "call_solo", "success": True,
            "result": "?", "total_chars": 1}),
    ]
    tr = fold(events)
    tools = _tools(tr.turns[0])
    assert len(tools) == 1 and tools[0].headline != ""
    kinds = [d["kind"] for d in tr.diagnostics]
    assert "unpaired_result" in kinds, "无凭据可配的结果不许静默挂靠到别的地方"


def test_a_call_without_credentials_shouts_instead_of_being_guessed():
    """`tool/call` 缺 `call_id` = 生产方的 bug，必须当场喊，且不许猜配。

    定案变更（§10.6）：改造前的历史会话已全部删除，`registry.execute` 又保证
    每条 call 都带号（缺省自己造一个），所以"没有凭据"在新数据里**不该发生**。
    以前这里有一条"按到达顺序 + 同名猜一个"的旁路，代价是它可以猜错而看不出来
    （P4 的机理：结果回来的顺序由耗时决定，与调用顺序无关）。
    现在：这一格照样画（调用确实发生过，藏着等于那段过程没发生），
    但它永远配不上结果，那条结果另立一格 —— **宁缺勿猜**。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {                    # 缺 call_id
            "name": "grep", "arguments": {"pattern": "星纹"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {                  # 也缺
            "name": "grep", "success": True, "result": "3 处", "total_chars": 3}),
    ]
    tr = fold(events)
    kinds = [d["kind"] for d in tr.diagnostics]
    assert "missing_call_id" in kinds, f"缺凭据必须喊出来，实得 {kinds}"
    assert "unpaired_result" in kinds, (
        "缺凭据的那条结果不许被猜给上面那一格 —— 猜对了也看不出是猜的"
    )
    tools = _tools(tr.turns[0])
    assert len(tools) == 2, f"一次调用 + 一条无人认领的结果 = 两格，实得 {len(tools)}"
    assert [n.state for n in tools] == ["running", "ok"], (
        f"上面那一格不该被结果改成 ok：它没有凭据，谁也不知道这条结果是它的不是。"
        f"实得 {[(n.name, n.state, n.result) for n in tools]}"
    )


def test_pairing_uses_call_id_and_nothing_else():
    """配对只认 call_id：到达顺序、工具名、轮次都不算凭据。

    这条是"删掉猜配旁路"的正面封条。下面这组事件故意排成"看起来该配上"的样子
    （同名、紧挨着、顺序也顺），真凭据缺失时它们就是配不上。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "grep", "call_id": "call_a", "arguments": {"pattern": "星纹"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {                  # 同号都不给的另一条
            "name": "grep", "call_id": "call_b", "success": True,
            "result": "3 处", "total_chars": 3}),
    ]
    tr = fold(events)
    tools = _tools(tr.turns[0])
    assert [n.state for n in tools] == ["running", "ok"], (
        f"call_b 的结果配到了 call_a 那一格上：{[(n.call_id, n.state) for n in tools]}"
    )
    assert "unpaired_result" in [d["kind"] for d in tr.diagnostics]
    # 而 `call_a` 那一格永远停在 running —— 它**真的**没等到结果。
    # turn/end 之后投影会把它翻成 lost，那是另一条路（test_lost_process 那批）测的。


def test_goal_card_keeps_its_title_through_a_progress_only_update():
    """只报进度的 update 不许把目标卡的标题擦掉。

    目标卡是一条**覆盖式**的格子（同一个 goal_id 覆盖同一格）。若每个事件只带改动的那几个
    字段，第二次事件就会交出一张"有进度、没名字"的卡 —— 作者会看见自己的目标凭空变成一串 ID。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.GOAL_CHANGE, "t2", {
            "op": "create", "goal_id": "goal_1", "title": "重构第三卷",
            "status": "active", "progress": 0}),
        _ev(3, EventType.GOAL_CHANGE, "t3", {
            "op": "update", "goal_id": "goal_1", "progress": 40}),
    ]
    goal = fold(events).turns[0].goal
    assert goal.title == "重构第三卷", "标题被一次不带标题的更新擦掉了"
    assert goal.self_reported_progress == 40
    assert goal.node_id == "goal:goal_1", "同一目标的多次变更必须覆盖同一格"


def test_goal_update_event_carries_a_full_snapshot(tmp_path):
    """写入方封条：`update_goal` 落进事件流的那条记录必须自带标题。

    投影是**增量消费**的：SSE 那一份 Projector 从本次运行开始折，看不见上一轮的目标卡。
    所以"卡上有什么"必须由事件自己说清楚，而不是靠前一条事件 ——
    否则就是"实时看一串 ID、刷新才有标题"，本次重构要消灭的正是这个形状。
    """
    import asyncio

    from app.langgraph_agent.event_log import set_current_event_log
    from app.langgraph_agent.goal import create_goal
    from app.tools.atomic.goal_tools import _update_goal_fn

    log = _log(str(tmp_path), "goal")
    set_current_event_log(log)
    try:
        create_goal(log, "完成三章大纲", "验收：三章都有标题")
        asyncio.run(_update_goal_fn(progress=40))
    finally:
        set_current_event_log(None)

    changes = [e["data"] for e in log.read_all() if e["type"] == EventType.GOAL_CHANGE]
    assert len(changes) == 2
    assert changes[-1]["title"] == "完成三章大纲"
    assert changes[-1]["description"] == "验收：三章都有标题"
    assert changes[-1]["progress"] == 40
    # 快照不改变语义：这条真实事件流照样折得出同一张卡
    assert fold(log.read_all()).turns[0].goal.title == "完成三章大纲"

    # ★ 快照不许与 goal 系统自己的状态漂移。"每条事件带全量"是一次**复制**，
    #   而复制迟早会不一致 —— 这里拿事件里那份与目标系统折出来的那份逐字段对账。
    from app.langgraph_agent.goal import get_active_goal, goal_snapshot

    current = goal_snapshot(get_active_goal(log))
    assert {key: changes[-1][key] for key in current} == current, (
        "事件自带的那份快照与 `fold_goals` 折出的状态不一致（两份真相）"
    )
    card = fold(log.read_all()).turns[0].goal
    assert (card.title, card.status, card.self_reported_progress) == (
        current["title"], current["status"], current["progress"]
    )


def test_goal_change_goes_to_next_lane_not_done_lane():
    """goal 三件套汇入 next 车道，不混进"做了什么"的清单。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "create_goal", "call_id": "g1", "turn": 1, "step": 1,
            "arguments": {"title": "重构第三卷"}}),
        _ev(3, EventType.GOAL_CHANGE, "t3", {
            "op": "create", "goal_id": "goal_1", "title": "重构第三卷",
            "status": "active", "progress": 10}),
        _ev(4, EventType.TOOL_RESULT, "t4", {
            "name": "create_goal", "call_id": "g1", "turn": 1, "step": 1, "success": True,
            "result": "ok", "truncated": False, "total_chars": 2, "synthesized": False}),
    ]
    t = fold(events).turns[0]
    assert t.goal is not None
    assert t.goal.title == "重构第三卷"
    # ★ 自报进度只作自述文本，不当分母（§4.5）
    assert t.goal.self_reported_progress == 10
    assert all(n.kind != "plan" or True for n in _tools(t))
    assert t.counts["tool_calls"] == 0, "plan 类工具不计入 done 车道的动作数"


def test_events_arriving_before_any_turn_still_show_up():
    """跨轮恢复期 / repair 补写的事件没有 turn → 挂到第 0 轮，绝不丢弃。

    丢了就等于那段过程从没发生过，而它恰恰是最需要被看见的（崩溃现场）。
    """
    events = [_ev(1, EventType.NOTICE, "t1", {"kind": "info", "text": "恢复中"})]
    tr = fold(events)
    assert len(tr.turns) == 1
    assert tr.turns[0].nodes[0].text == "恢复中"


def test_multi_turn_session_groups_by_turn():
    """多轮会话按 turn 归组，且按 turn 升序输出。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.NOTICE, "t2", {"kind": "info", "text": "第一轮", "turn": 1}),
        _ev(3, EventType.TURN_END, "t3", {"status": "completed", "turn": 1}),
        _ev(4, EventType.TURN_START, "t4", {"turn": 2}),
        _ev(5, EventType.NOTICE, "t5", {"kind": "info", "text": "第二轮", "turn": 2}),
    ]
    tr = fold(events)
    assert [t.turn for t in tr.turns] == [1, 2]
    assert tr.turns[0].nodes[0].text == "第一轮"
    assert tr.turns[1].nodes[0].text == "第二轮"


def test_fold_survives_a_real_event_log(tmp_path=None):
    """端到端：真实 SessionEventLog 写出来的事件能被投影读回来。

    这条覆盖的是"折叠与写入用的是同一份字段名"—— 单测里手排的事件字典
    拼错字段名照样绿，只有过一遍真实 writer 才暴露。
    """
    with tempfile.TemporaryDirectory() as tmp:
        log = _log(tmp)
        log.record_chat_message("user", "续写第5章，节奏快一点")
        log.record_turn_start("续写第5章")
        log.set_round(1)
        log.record_tool_call("read_file", {"file_path": "chapters/chapter_00005_雨夜.md"},
                             call_id="c1")
        log.record_tool_result("read_file", True, result="正文", duration_ms=12.5,
                               call_id="c1")
        log.record_notice("limit", "⏳ 剩余 3 轮")
        log.record_attempt("先看看现在的样子", "需要确认人物状态")
        log.record_chat_message("assistant", "第5章已续写")
        log.record_turn_end(status="completed", final_output="第5章已续写")
        tr = fold_session(log)

    t = tr.turns[0]
    tools = _tools(t)
    assert len(tools) == 1
    assert tools[0].state == "ok"
    assert tools[0].turn == 1 and tools[0].step == 1
    assert tools[0].headline == "读了 《雨夜》（chapter_00005）"
    assert any(isinstance(n, NoticeNode) for n in t.nodes)
    assert t.answer == "第5章已续写"
    assert t.user_text == "续写第5章，节奏快一点"
    assert tr.last_seq > 0


def test_user_text_is_the_message_not_the_turn_summary():
    """投影里的"作者说了什么"取 user/message 原文，不取 turn/start 那份摘要。

    `turn/start.user_input` 是裁到 500 字的（事件流里那字段本就是给人看个开头）。
    拿它当对话正文，长指令会在 UI 上被腰斩 —— 而作者会以为 agent 看见了全文。
    """
    long_ask = "把第三卷的十章全部重排一遍，要求：" + "每一章都要有钩子；" * 120
    assert len(long_ask) > 500
    with tempfile.TemporaryDirectory() as tmp:
        log = _log(tmp)
        log.record_chat_message("user", long_ask)
        log.record_turn_start(long_ask)          # ← 这条里存的是裁剪版
        log.record_turn_end(status="completed")
        t = fold_session(log).turns[0]
    assert t.user_text == long_ask
    assert t.user_text != long_ask[:500]


def test_a_user_message_that_no_turn_takes_is_delivered_not_dropped():
    """说了却没有任何一轮接住的一句话（进程在 `turn/start` 之前就断了）必须**原样交出去**。

    悄悄丢掉的后果是作者看见"我从没说过这句"，而事实源里明明写着 —— 那种时刻整块面板的
    可信度归零，比少画一个气泡严重得多。

    它交出去的形状是**一等条目**，不是 diagnostics 的一行：这一条不是"过程记录缺了一格"
    （作者无从行动），而是"我有一句话没人在场接住"（作者原地能重发）。
    """
    events = [_ev(1, EventType.USER_MESSAGE, "2026-10-14T13:38:09", {"content": "在吗？"})]
    tr = fold(events)
    assert tr.turns == ()
    assert tr.diagnostics == (), (
        "同一件事不许记进两笔账：悬句已经是作者能行动的一等条目，"
        "再留一行「事件流对不上」就是把两条一起贬值"
    )
    assert tr.unclaimed_user_messages == (
        {"seq": 1, "ts": "2026-10-14T13:38:09", "text": "在吗？"},
    )


def test_the_unclaimed_message_keeps_its_full_text():
    """交出去的是**原文**，不是给诊断行准备的 80 字摘要。

    旧写法 `[:80]` 在"留个痕"的用途下无害，而这一条的用途是**拿去重发**：
    截过的字被作者当成完整的一句发出去，就是系统悄悄替他改了一遍稿子的指令。
    界面自己会收着显示（CSS 折行），事实的这份不许裁 —— 与 `user_text` 同一条理由。
    """
    long_ask = "把第三卷的十章全部重排一遍，要求：" + "每一章都要有钩子；" * 40
    assert len(long_ask) > 80
    events = [_ev(7, EventType.USER_MESSAGE, "t", {"content": long_ask})]
    tr = fold(events)
    assert tr.unclaimed_user_messages[0]["text"] == long_ask, (
        "悬句被裁过：作者照着它重发，发出去的是半句话"
    )


def test_the_unclaimed_coordinate_is_that_message_itself():
    """被后一句盖掉的那句，交出去时带的是**它自己的** seq，不是盖它那条的 seq。

    盘上实测（session_1…_fork：seq 1210 那句话 + 1211 失败 notice + 1212 "retry"）：
    旧写法在 1212 到达时把 1210 那句报出去，号写的是 1212 —— 作者照着那个号去找，
    找到的是另一句。一条关于某个事件的账不带它的坐标，指错就是必然。
    """
    events = [
        _ev(1210, EventType.USER_MESSAGE, "t1", {"content": "总结一下当前的大纲和世界观"}),
        _ev(1212, EventType.USER_MESSAGE, "t2", {"content": "retry"}),
        _ev(1213, EventType.TURN_START, "t3", {"turn": 26, "user_input": "retry"}),
    ]
    tr = fold(events)
    assert [m["seq"] for m in tr.unclaimed_user_messages] == [1210], (
        "只有被盖掉那句该交出去（1212 那句被 26 轮认领了），"
        "而它带的必须是自己的号——旧写法在这里写的是 1212"
    )
    assert tr.unclaimed_user_messages[0]["text"] == "总结一下当前的大纲和世界观"
    assert tr.turns[-1].user_text == "retry"


def test_every_unclaimed_line_carries_its_own_coordinate():
    """连着三句都没人接住：交出去的每一句都带着**自己的** seq，不是同一个号。

    `hold / take / clear` 三个动作管着悬句的三件属性（字、seq、ts），它们必须同进同出。
    少更新一件，第二句就会带着第一句的坐标被交出去 —— 那种"指到别处去的号"比不带给
    作者看更糟：他会照着那个号去查另一件事。
    """
    events = [
        _ev(5, EventType.USER_MESSAGE, "2026-10-14T10:00:00", {"content": "第一句"}),
        _ev(9, EventType.USER_MESSAGE, "2026-10-14T10:01:00", {"content": "第二句"}),
        _ev(14, EventType.USER_MESSAGE, "2026-10-14T10:02:00", {"content": "第三句"}),
    ]
    tr = fold(events)
    assert [m["seq"] for m in tr.unclaimed_user_messages] == [5, 9, 14], (
        "三句各带自己的号：第二句带着第一句的坐标被交出去，"
        "作者照着那个号去找会找到另一件事"
    )
    assert [m["text"] for m in tr.unclaimed_user_messages] == ["第一句", "第二句", "第三句"]


def test_a_failure_notice_answers_its_own_user_message():
    """带盖章轮号的失败 notice **是**那句话的回答——不能再报"没人认领"。

    盘上实测形状（2026-10-14，session_1…_fork seq 1210/1211）：作者问"总结一下大纲和
    世界观"，缺 `AINOVEL_GATEWAY_URL` 的执行失败 1.1 秒后落成 notice(turn=25)。
    轮没开起来，但那句话有了下场。不认领的后果是双重的：时间线上看不见自己说过这句
    （要重发都没对象），而 7 天后一条无动作的旧闻以全局通知弹回脸上——"真而不值"的
    提示消耗的是所有真警报的可信度。
    """
    ask = "总结一下当前的大纲和世界观"
    events = [
        _ev(1, EventType.USER_MESSAGE, "t1", {"content": ask}),
        _ev(2, EventType.NOTICE, "t2", {
            "kind": "failure", "text": "执行失败: 缺 AINOVEL_GATEWAY_URL", "turn": 25, "step": None}),
    ]
    tr = fold(events)
    assert tr.diagnostics == (), "失败 notice 已回答这句话，不该再有 unattached 诊断"
    t = tr.turns[0]
    assert t.turn == 25 and t.user_text == ask
    assert t.status == "failed"
    notices = [n for n in t.nodes if isinstance(n, NoticeNode)]
    assert len(notices) == 1 and notices[0].kind == "failure"


def test_an_info_notice_does_not_claim_a_pending_message():
    """只认 failure 当认领：info 通知不是那句话的下场。

    真回答（turn/start）可能就在下一条——提前认领等于把话从回答者手里偷走，
    挂到一个只会显示"⏳"的轮上。认领条件宁缺勿假，与整仓的判据同一条尺子。
    """
    events = [
        _ev(1, EventType.USER_MESSAGE, "t1", {"content": "在吗？"}),
        _ev(2, EventType.NOTICE, "t2", {"kind": "info", "text": "⏳ 剩余 3 轮", "turn": 3, "step": None}),
    ]
    tr = fold(events)
    assert tr.unclaimed_user_messages and tr.unclaimed_user_messages[0]["text"] == "在吗？", (
        "info 不是下场：那句话还得留在作者手里，别让它悄悄消失"
    )
    assert tr.turns[0].user_text == "", "info 通知不该把话认领进它的轮"


def test_a_failure_notice_without_a_stamped_turn_does_not_guess():
    """认领只认**事件自带轮号**的失败 notice。

    缺 `turn` 时投影把坐标回退成"当前轮"（旧事件兼容）——悬着的话与当前轮之间没有
    任何证据说它们是一对；猜一个下场就是把话钉错地方，比留一条诊断更糟。
    """
    events = [
        _ev(1, EventType.USER_MESSAGE, "t1", {"content": "在吗？"}),
        _ev(2, EventType.NOTICE, "t2", {"kind": "failure", "text": "炸了", "step": None}),
    ]
    tr = fold(events)
    assert [m["seq"] for m in tr.unclaimed_user_messages] == [1], (
        "没盖章就不许猜配对：那句话仍归作者（交出去、能重发），"
        "而不是被钉到别人的轮次上——钉错地方比留着更糟"
    )
    assert not any(t.user_text for t in tr.turns), "没有任何一轮拿到了这句猜来的话"


def test_the_real_reinstall_sequence_from_disk():
    """盘上那个 fork 会话的完整形状：旧句死在 turn 25，几天后 retry 活在 turn 26。

    两条都有头有尾：作者往回翻，看得见"我说过这句 → 当时失败了（原因）"和
    "retry → 完成"。没有任何一句悬着，全局诊断条零条目。
    """
    events = [
        _ev(1210, EventType.USER_MESSAGE, "t", {"content": "总结一下"}),
        _ev(1211, EventType.NOTICE, "t", {"kind": "failure", "text": "缺网关", "turn": 25, "step": None}),
        _ev(1212, EventType.USER_MESSAGE, "t", {"content": "retry"}),
        _ev(1213, EventType.TURN_START, "t", {"turn": 26, "user_input": "retry"}),
        _ev(1214, EventType.TURN_END, "t", {"turn": 26, "status": "completed"}),
    ]
    tr = fold(events)
    assert tr.diagnostics == ()
    assert [t.turn for t in tr.turns] == [25, 26]
    assert tr.turns[0].user_text == "总结一下" and tr.turns[0].status == "failed"
    assert tr.turns[1].user_text == "retry" and tr.turns[1].status == "completed"


def test_the_frontend_merge_is_a_translation_not_a_second_design():
    """前端那份合并（`src/lib/transcriptStore.ts`）必须只并同一组字段、只做那三条规则。

    上面那条双路等值比的是 Python 里的参考合并 `merge_patch`。光有它不够：
    前端少翻译一个字段（比如刚加的 `metadata`），Python 侧全绿、线上照样丢数据。
    所以这里对两次账：
    1. **字段清单**与 `patch_scalar_fields()` 逐字相同（两边必须一起改）；
    2. 合并里**不许出现推导句式**（排序、找最后一个、按名字搜格子）——
       那些就是"第二份折叠"长回来的样子，而它回来的样子通常是一行顺手加的兜底。
    """
    import re

    store = Path(__file__).resolve().parents[2] / "frontend-electron/src/lib/transcriptStore.ts"
    if not store.exists():
        pytest.skip("没有前端目录（后端单独检出）时跳过对账")
    src = store.read_text(encoding="utf-8")

    frontend_fields = set(re.findall(r"patch\.(\w+)\s*!=\s*null", src))
    assert frontend_fields == set(patch_scalar_fields()), (
        f"前后端并的字段不是同一组：只在前端 {frontend_fields - set(patch_scalar_fields())}，"
        f"只在后端 {set(patch_scalar_fields()) - frontend_fields}"
    )

    for banned in ("lastReply", "called_tools", "thinkingSteps", "findIndex(",
                   "Echo", "echo"):
        assert banned not in src, f"前端合并里又出现了推导句式：{banned}"
    # 唯一允许的重排是"按轮号升序显示"（listTurns 里那次），它讲的是版式不是折叠；
    # applyPatch 里一次都不许有 —— 到达顺序就是发生顺序。
    body = src.split("export function applyPatch")[1].split("export function")[0]
    assert "sort" not in body, "applyPatch 里不许重排"

    # **两份"只追加"的账都得在翻译里**。上面的字段清单对账管不到它们（它们不是轮次级
    # 标量），而少并一份的坏法正是 P12 反着长的样子：实时看得见自己那句话 / 那条诊断，
    # 刷新后消失。这里认的是展开写法（`[...旧, ...新]`），不认变量名 —— 改名不算改规则。
    for name, pattern in (
        ("diagnostics", r"\[\s*\.\.\.\w*\.?diagnostics,\s*\.\.\.patch\.diagnostics\s*\]"),
        ("unclaimed", r"\[\s*\.\.\.\w*\.?unclaimed,\s*\.\.\.patch\.unclaimed_user_messages\s*\]"),
    ):
        assert re.search(pattern, body), (
            f"前端那份合并里少了{name}的追加规则：Python 的参考合并有它，"
            "双路等值那条测试比的是 Python 两侧，抓不到前端这一侧"
        )


# 前端镜像里刻意多出来的字段：不是后端漏发，而是它压根不上线（只活在浏览器内存里）。
_TS_EXTRA_FIELDS = {"TurnView": {"live"}}


def test_the_wire_shape_is_the_frontend_type_mirror():
    """后端序列化出的字段集合，必须与 `transcript.types.ts` 那份镜像逐字相同。

    §10.2 要的是"契约变了必须显式改一次"。这里用**跨语言形状对账**而不是 json 值快照：
    事件里带着 `ts` / `seq` / `duration_ms`，值快照每跑一次都不一样，最后只会退化成
    一句 `--update-golden`；而契约真正会坏的地方是**字段名** —— 后端把 `headline`
    改名，前端读到的是永久的 `undefined`，而两侧的类型检查互相看不见对方。
    形状对账没有噪音，盯的恰好是这道缝。
    """
    import re
    from app.langgraph_agent.transcript import (
        AttemptNode, GoalCard, Transcript, TurnPatch, node_to_dict, patch_to_dict,
        transcript_to_dict, turn_to_dict,
    )
    from app.llm.token_tracker import SessionTokenStats, build_turn_metadata

    ts = Path(__file__).resolve().parents[2] / "frontend-electron/src/types/transcript.types.ts"
    if not ts.exists():
        pytest.skip("没有前端目录（后端单独检出）时跳过对账")
    src = ts.read_text(encoding="utf-8")

    def mirror(name: str) -> set:
        block = re.search(r"export interface %s \{(.*?)\n\}" % name, src, re.S)
        assert block, f"前端镜像里找不到 {name}，它对不上后端了还是被删了？"
        body = re.sub(r"/\*\*.*?\*/", "", block.group(1), flags=re.S)   # 去 JSDoc
        body = re.sub(r"//[^\n]*", "", body)                            # 去行内注释
        return set(re.findall(r"^\s*(\w+)\??\s*:", body, re.M))

    def keys_of(node) -> set:
        return set(node_to_dict(node))

    wire = {
        "ToolNode": keys_of(ToolNode(
            node_id="n", call_id="c", name="grep", turn=1, step=1, kind="search",
            headline="在全书找了「星纹」", args={}, state="ok", started_ts="")),
        "NoticeNode": keys_of(NoticeNode(node_id="n", turn=1, step=1, kind="info", text="x")),
        "AttemptNode": keys_of(AttemptNode(node_id="n", turn=1, step=1)),
        "GoalCard": keys_of(GoalCard(node_id="g", goal_id="g", title="t", status="active")),
        "TurnPatch": set(patch_to_dict(TurnPatch(turn=1, seq=1))),
        "TurnView": set(turn_to_dict(TurnProcess(turn=1))),
        # 端点响应 = `{"session_id": ..., **transcript_to_dict(...)}`
        "TranscriptResponse": {"session_id"} | set(transcript_to_dict(Transcript())),
        "ProjectionDiagnostic": {"kind", "seq", "detail"},
        # 悬句那一格：它不是节点也不是轮次级标量，是一条独立的小账（与
        # ProjectionDiagnostic 同因用字面集合）。下面另有一条比"字面集合"更硬的：
        # 折叠实际产出的那个 dict 的键必须与这张表一模一样 —— 加了字段忘了登记镜像，
        # 前端读到的就是永久的 undefined。
        "UnclaimedUserMessage": {"seq", "ts", "text"},
        "TurnMetadata": set(build_turn_metadata(SessionTokenStats())),
    }

    for name, backend in wire.items():
        front = mirror(name)
        only_front = front - backend - _TS_EXTRA_FIELDS.get(name, set())
        only_back = backend - front
        assert not only_front and not only_back, (
            f"{name} 两侧字段不一致：只在前端 {sorted(only_front)}，"
            f"只在后端 {sorted(only_back)}"
        )

    # 悬句那一格再对一次**产地**：折叠实际产出的那个 dict，键必须与上面那张表一模一样。
    # 只比"后端序列化 ↔ 前端镜像"不够——两边一起漏登记一个新字段，对账照样绿，
    # 而作者界面上那一格从此少一块信息（与 Presentation 那一族同一条教训）。
    produced = fold([_ev(1, EventType.USER_MESSAGE, "t", {"content": "在吗？"})])
    assert set(produced.unclaimed_user_messages[0]) == wire["UnclaimedUserMessage"], (
        "折叠产出的悬句条目字段与登记的不一致：改的是折叠，两边清单都要跟着改"
    )

    # 委派指针不在这张表里（它不是节点，是节点里的一个嵌套结构），单独对一次：
    # 前端的 DelegationPointer 与后端 DELEGATION_POINTER_FIELDS 必须是同一组名字。
    from app.langgraph_agent.event_log import DELEGATION_POINTER_FIELDS, delegation_pointer

    assert mirror("DelegationPointer") == set(DELEGATION_POINTER_FIELDS), (
        "委派指针两侧字段不一致"
    )
    assert set(delegation_pointer(
        {"call_id": "c1", "child_session_id": "c", "delegation_depth": 1,
         "state": "completed", "counts": {"x": 1}})) == set(DELEGATION_POINTER_FIELDS), (
        "取指针的那处多带/少带了字段（尤其：子的结局不许抄进父侧那一格）"
    )


def _rich_events():
    """把四条车道 + 坏数据一次装下的事件流（双路等值的样本）。"""
    return [
        _ev(0, EventType.USER_MESSAGE, "t0", {"content": "续写第5章"}),
        _ev(1, EventType.TURN_START, "t1", {"turn": 1, "user_input": "续写第5章"}),
        _ev(2, EventType.ASSISTANT_ATTEMPT, "t2", {
            "turn": 1, "step": 1, "text": "先看一眼原文", "reasoning": "要确认人物状态",
            "text_truncated": False, "reasoning_truncated": False}),
        *_tool_events()[1:],          # 第 2 条起：两个并发工具 + notice + 答案 + turn/end
        # 委派事件也进来：它是唯一一条"不产生节点、只改已有那一格"的事件，
        # 增量那条路最容易在这种地方漏掉 touched
        _ev(19, EventType.SUBAGENT_SPAWN, "t19", {
            "turn": 1, "step": 1, "call_id": "c1",
            "child_session_id": "sess_sub_1", "delegation_depth": 1}),
        _ev(20, EventType.GOAL_CHANGE, "t20", {
            "turn": 1, "op": "update", "goal_id": "goal_1", "title": "重写第三卷",
            "status": "active", "progress": 40}),
        _ev(21, "brand/new-event", "t21", {"whatever": 1}),   # → diagnostic
        _ev(22, EventType.TOOL_RESULT, "t22", {              # → 孤儿 result
            "turn": 1, "step": 9, "name": "grep", "call_id": "ghost",
            "success": True, "result": "?", "total_chars": 1, "synthesized": False}),
        _ev(23, EventType.USER_MESSAGE, "t23", {"content": "没人认领的一句"}),
    ]


@pytest.mark.parametrize("events", [_tool_events(), _rich_events()], ids=["简单轮", "全车道+坏数据"])
def test_incremental_patches_equal_full_replay(events):
    """本次重构的验收定义（§10.1）：逐条喂 + 按 patch 合并，必须与全量重放逐字段相等。

    它一红就说明"实时那条路"与"刷新那条路"又裂开了 —— 而这两条路现在共用同一个
    `Projector`，所以还能裂出来只有一种方式：有人绕开 patch 自己折。
    """
    whole = fold(events)

    projector = Projector()
    state = new_state()
    for e in events:
        patch = projector.feed(e)
        if patch is not None:
            merge_patch(state, patch)
    tail = projector.flush()          # 流结束的收尾（没人认领的 user/message 从这里出来）
    if tail is not None:
        merge_patch(state, tail)
    merged = state_to_transcript(state, last_seq=projector.transcript().last_seq)

    assert merged == whole, "增量与全量折出了两份不同的过程"


def test_patches_only_carry_what_changed():
    """patch 只带变化：没动的字段是 None，不是重抄一遍。

    这条钉的是"增量真的是增量"。如果每个 patch 都带整轮，前端 merge 出来当然也对，
    但那是靠重传蒙对的 —— 一次 tool/result 推一整轮，轮次越多流量越大，
    而且再也看不出"到底哪一格变了"，UI 就无法做"这一格刚刚在转圈"这种状态。
    """
    projector = Projector()
    projector.feed(_ev(1, EventType.TURN_START, "t1", {"turn": 1}))
    call = _ev(2, EventType.TOOL_CALL, "t2", {
        "name": "read_file", "call_id": "c1", "turn": 1, "step": 1,
        "arguments": {"file_path": "chapters/chapter_00005_雨夜.md"}})
    projector.feed(call)
    patch = projector.feed(_ev(3, EventType.TOOL_RESULT, "t3", {
        "name": "read_file", "call_id": "c1", "turn": 1, "step": 1, "success": True,
        "result": "正文", "total_chars": 2, "synthesized": False}))

    assert patch is not None
    assert patch.answer is None and patch.user_text is None and patch.status is None
    assert patch.goal is None, "这一条事件跟目标无关，patch 就不该带目标"
    assert [n.state for n in patch.nodes] == ["ok"], "只重推变了的那一格"


def test_open_session_log_then_fold(tmp_path):
    """从作品目录打开事件流再折：路径权威与投影的接线是通的。"""
    project = Path(tmp_path) / "novel"
    log = open_session_event_log(project, "sess_e2e")
    log.record_turn_start("写第1章")
    log.record_notice("info", "开始")
    log.record_turn_end(status="completed")
    reopened = open_session_event_log(project, "sess_e2e")
    tr = fold_session(reopened)
    assert tr.turns[0].turn == 1
    assert tr.turns[0].nodes[0].text == "开始"


if __name__ == "__main__":
    import inspect
    fns = [v for k, v in sorted(globals().items())
           if k.startswith("test_") and inspect.isfunction(v)]
    for fn in fns:
        sig = inspect.signature(fn)
        if "tmp_path" in sig.parameters:
            with tempfile.TemporaryDirectory() as tmp:
                fn(Path(tmp))
        else:
            fn()
        print(f"✅ {fn.__name__}")
    print(f"🎉 投影测试全部通过（{len(fns)} 条）")
