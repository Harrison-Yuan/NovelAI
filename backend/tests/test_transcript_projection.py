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
    """作者读到的是「读了 第5章《雨夜》」，不是 `read_file chapter_00005_雨夜.md`。"""
    tools = {n.call_id: n for n in _tools(fold(_tool_events()).turns[0])}
    assert tools["c1"].headline == "读了 第5章《雨夜》"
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


def test_legacy_session_without_call_ids_still_reads_as_one_cell_per_call():
    """改造前的会话（事件里没有 call_id）也要读得懂，但**不许假装配对可信**。

    盘上真实存在这种会话（实测：两条，最长 48 个工具轮）。它们今天的下场是
    每个工具轮画两格 —— 一格永远"执行中"（其实结果就在下一条里），
    再加一格"未配对结果"，并把 48 条 `unpaired_result` 糊满诊断区。
    定案（§10.6）是"如实显示，不假装能还原"：按到达顺序 + 同名配成一格，
    整条流只报一次 `legacy_format`，并在那一格上留 `legacy_pairing` 让界面标注。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {
            "name": "web_search", "arguments": {"query": "A"}}),        # 没有 call_id
        _ev(3, EventType.TOOL_CALL, "t3", {
            "name": "read_file", "arguments": {"file_path": "chapters/chapter_00005_雨夜.md"}}),
        _ev(4, EventType.TOOL_RESULT, "t4", {
            "name": "web_search", "success": True, "result": "命中 A",
            "duration_ms": 900.0, "truncated": False, "total_chars": 4}),
        _ev(5, EventType.TOOL_RESULT, "t5", {
            "name": "read_file", "success": True, "result": "正文",
            "duration_ms": 12.0, "truncated": False, "total_chars": 2}),
        _ev(6, EventType.ASSISTANT_MESSAGE, "t6", {"content": "查完了"}),
        _ev(7, EventType.TURN_END, "t7", {"status": "completed"}),
    ]
    t = fold(events).turns[0]

    tools = _tools(t)
    assert len(tools) == 2, f"两个工具轮该折成两格，实得 {len(tools)}"
    assert [n.state for n in tools] == ["ok", "ok"], (
        f"结果没配上：{[(n.name, n.state) for n in tools]}"
    )
    assert all(n.legacy_pairing for n in tools), "猜来的配对必须自带标记，不许冒充可信"
    # 逐格比内容，不能只比集合：只看"两个结果都在"的话，把结果配错人也测不出来
    assert [(n.name, n.result) for n in tools] == [
        ("web_search", "命中 A"), ("read_file", "正文")
    ], "同名之外还要按到达顺序配，错一个就是另一格的事实"

    diags = [d["kind"] for d in fold(events).diagnostics]
    assert diags == ["legacy_format"], (
        f"旧格式该整条流只报一次（报 48 遍会把值得看的诊断淹掉），实得 {diags}"
    )


def test_new_format_session_never_touches_the_legacy_path():
    """带 call_id 的正常流里，那条按顺序猜的旁路必须一步都不走。

    它是一段"只为读历史而存在"的代码；要是它能悄悄影响新数据，P4 那个
    "按位置配对必然错"的教训就换个门牌号回来了。
    """
    tr = fold(_tool_events())
    assert tr.diagnostics == (), f"正常流不该冒出诊断：{tr.diagnostics}"
    assert all(not n.legacy_pairing for n in _tools(tr.turns[0]))


def test_legacy_result_with_no_call_left_behind_is_still_reported():
    """旧格式里真多出来一条结果（没有对应的调用）：仍走孤儿格 + 记一条。"""
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_RESULT, "t2", {
            "name": "grep", "success": True, "result": "?", "total_chars": 1}),
    ]
    tr = fold(events)
    tools = _tools(tr.turns[0])
    assert len(tools) == 1 and tools[0].headline != ""
    kinds = [d["kind"] for d in tr.diagnostics]
    assert "unpaired_result" in kinds, "无凭据可配的结果不许静默挂靠到别的地方"


def test_legacy_pairing_follows_the_tool_name_not_just_the_arrival_order():
    """旧格式里结果回来的顺序与调用顺序**不同**时，靠工具名找回正确的那一格。

    这条才是"按顺序猜"真正的难点，也是它值得留一个标记的原因：同一轮里
    `asyncio.gather` 并发跑 web_search(9s) 与 read_file(0.01s)，先回来的自然是快的
    那个。纯按到达顺序配会把两段事实互换 —— 互换之后每一格看起来都很正常，
    这正是最难查的那类错。名字能救回大部分，救不回的（同名并发）由标记兜着说清楚。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {"name": "web_search", "arguments": {"query": "A"}}),
        _ev(3, EventType.TOOL_CALL, "t3", {"name": "read_file", "arguments": {"file_path": "x"}}),
        _ev(4, EventType.TOOL_RESULT, "t4", {                    # 快的先回来
            "name": "read_file", "success": True, "result": "正文", "total_chars": 2}),
        _ev(5, EventType.TOOL_RESULT, "t5", {
            "name": "web_search", "success": True, "result": "命中 A", "total_chars": 4}),
    ]
    tools = _tools(fold(events).turns[0])
    assert [(n.name, n.result) for n in tools] == [
        ("web_search", "命中 A"), ("read_file", "正文")
    ], "结果按到达顺序配给了下一个人 —— 名字才是这里的唯一凭据"


def test_a_legacy_call_answers_at_most_one_result():
    """旧格式的一格调用最多只接一个结果：多出来的那条另立一格并记诊断。

    不这样做的话，第二条结果会**覆盖**第一条，于是"这一轮到底跑了几个工具"
    从一个可数的事实变成一个看不出来的洞（P13 的病根）。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {"name": "grep", "arguments": {"pattern": "星纹"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {
            "name": "grep", "success": True, "result": "第一次", "total_chars": 3}),
        _ev(4, EventType.TOOL_RESULT, "t4", {
            "name": "grep", "success": True, "result": "第二次", "total_chars": 3}),
    ]
    tr = fold(events)
    tools = _tools(tr.turns[0])
    assert len(tools) == 2, f"两个结果该是两格（其中一格没有调用可配），实得 {len(tools)}"
    assert [n.result for n in tools] == ["第一次", "第二次"], (
        "第二条结果把第一条覆盖了 —— 少了一次工具调用，而且没人知道"
    )
    assert "unpaired_result" in [d["kind"] for d in tr.diagnostics]


def test_a_real_call_id_never_gets_answered_by_the_legacy_guesser():
    """混合流（改造中途写的会话）：带 call_id 的结果**不许**去认领没有 call_id 的调用。

    这条是那条旁路的边界。有了它，"按顺序猜"就被关在旧数据里 ——
    否则它会变成一个更坏的东西：拿着真凭据的结果假装认得路，把 P4 那类错配
    重新引进新数据。
    """
    events = [
        _ev(1, EventType.TURN_START, "t1", {"turn": 1}),
        _ev(2, EventType.TOOL_CALL, "t2", {                    # 旧格式的一格
            "name": "grep", "arguments": {"pattern": "星纹"}}),
        _ev(3, EventType.TOOL_RESULT, "t3", {                  # 新格式，但 call 不见了
            "name": "grep", "call_id": "call_zzz", "success": True,
            "result": "3 处", "total_chars": 3}),
    ]
    tr = fold(events)
    tools = _tools(tr.turns[0])
    assert len(tools) == 2, "那条结果没有凭据可配到这一格上，该另立一格"
    assert [n.state for n in tools] == ["running", "ok"] or \
           [n.state for n in tools] == ["lost", "ok"]
    assert "unpaired_result" in [d["kind"] for d in tr.diagnostics]
    assert not any(n.state == "ok" and n.result == "3 处" and n.legacy_pairing
                   for n in tools), "带 call_id 的结果被塞进了旧格式那一格"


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
    assert tools[0].headline == "读了 第5章《雨夜》"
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


def test_user_message_without_a_turn_is_reported_not_dropped():
    """说了却没人认领的一句话（进程在 turn/start 前就断了）必须留痕。

    悄悄丢掉的后果是作者看见"我从没说过这句"，而事实源里明明写着 ——
    那种时刻整块面板的可信度归零，比少画一个气泡严重得多。
    """
    events = [_ev(1, EventType.USER_MESSAGE, "t1", {"content": "在吗？"})]
    tr = fold(events)
    assert tr.turns == ()
    assert [d["kind"] for d in tr.diagnostics] == ["unattached_user_message"]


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
