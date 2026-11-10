"""撤回一轮之后，对话层怎么办（R7 的第三层：文件、账本之外的那一层）。

先钉住**动手之前**的现状，再钉改动之后的规矩 —— 这两组测试看着重复，作用完全不同：
前者防的是"改着改着把承重的那条规则碰坏了"，后者防的是"新规矩没生效"。

## 现状（characterization）

1. `conversation()` 是跨轮上下文的唯一产地（`runtime` 每轮从它重建消息链），
   它只认 `user/message` + `assistant/message` 两种事件，其余一律不进模型。
2. 一条消息**属于哪一轮**，目前没有任何字段记载：`user/message` 落在 `turn/start`
   之前（传输层先写用户那句，agent 后开轮次），写的那一刻轮号还不存在。
   归属只存在于投影 `_pending_user_text` 那份折叠里。
3. 因此"作废第 N 轮"绝不能再去折一遍那个状态机 —— 那是第二份折叠，
   正是 transcript 模块开头列出的病根。可复用的翻译只有一个：`turn_boundary(N)`，
   而"第 N 轮的消息"= `boundary(N-1) < seq ≤ boundary(N)` 这个**区间**，
   它天然把 `user/message` 包进来（它一定在上一轮的 `turn/end` 之后）。

## 改动之后的规矩

4. 事件流一字不动：追加一条 `turn/voided{turn}`，投影据此把那一轮画成已作废。
5. 剔除发生在 `context_messages()`（模型侧）而**不是** `conversation()`（展示侧）——
   **模型忘掉内容，作者记得它存在过，而 notice 让它知道"这轮被撤过"**。
   分成两个具名视图而不是一个布尔形参，是因为"谁该看见"是**读者**的属性。
   不然作者撤完接着说"那就照刚才那个思路换个写法"，AI 完全不知道"刚才那个"是什么。
6. 撤掉的稿子如果是后面几轮的基础 ⇒ 与文件层同一形状的交叠保护：只报不用猜。
7. notice 由 `rollback_task` 统一发（`change_task.note_rollback`，`op="rolled_back"`），
   **不由 `record_turn_voided` 顺带发**：事件写入只管事实源，而回告讲的是
   "撤回这一次点击"的后果 —— 它与正文退回、账目作废是同一批后果，该一处发完。
"""

import pytest

from app.langgraph_agent import notices
from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    open_session_event_log,
)
from app.langgraph_agent.transcript import fold_session
from app.services.chapter.chapter_text import body_of


T1 = "把第1章结尾改一下"
A1 = "第1章已改好，结尾更有力了。"
T2 = "再把第2章的对话收紧"
A2 = "第2章已收紧。"
BEFORE = "作者原来的开头。\n\n这一段谁也没动过。"
AI_TEXT = "AI 改过之后的正文。"


@pytest.fixture
def log(tmp_path):
    return SessionEventLog(tmp_path / "events" / "s.jsonl", "s")


def write_two_turns(log):
    """两轮完整的对话：每轮都是 user → turn/start → 工具 → assistant → turn/end"""
    log.record_chat_message("user", T1)
    log.record_turn_start(T1)
    log.set_round(1)
    log.record_tool_call("edit_file", {"file_path": "chapters/chapter_00001_开局.md"},
                         call_id="c1")
    log.record_tool_result("edit_file", True, result="✅ 已编辑 chapters/chapter_00001_开局.md",
                           call_id="c1")
    log.record_chat_message("assistant", A1)
    log.record_turn_end(status="completed", final_output=A1)

    log.record_chat_message("user", T2)
    log.record_turn_start(T2)
    log.set_round(1)
    log.record_tool_call("edit_file", {"file_path": "chapters/chapter_00002_雨夜.md"},
                         call_id="c2")
    log.record_tool_result("edit_file", True, result="已写入", call_id="c2")
    log.record_chat_message("assistant", A2)
    log.record_turn_end(status="completed", final_output=A2)


# ═════════════ 一、钉住现状 ═════════════


def test_baseline_conversation_returns_every_turn_in_order(log):
    """现状：两轮全在，顺序即 seq 顺序 —— 这条是作废功能的分母"""
    write_two_turns(log)

    got = [(m["role"], m["content"]) for m in log.conversation()]

    assert got == [("user", T1), ("assistant", A1), ("user", T2), ("assistant", A2)]


def test_baseline_no_message_carries_a_turn_coordinate(log):
    """现状（也是本功能不能走的路）：消息事件里**没有**轮号可依据。

    写 `user/message` 的那一刻轮次还没开（`turn/start` 才自增轮号），所以当时无从盖章。
    这条测试钉在这里是给后来人的路标：别以为补个字段就能按轮过滤 ——
    那要改的是传输层与 agent 的先后次序，代价远大于用 seq 区间。
    """
    write_two_turns(log)

    for e in log.read_all():
        if e["type"] in (EventType.USER_MESSAGE, EventType.ASSISTANT_MESSAGE):
            assert "turn" not in e["data"], f"消息自己带轮号了，那条路已存在，重新评估方案：{e}"


def test_baseline_turn_boundary_translates_a_turn_number_into_its_end_seq(log):
    """唯一的轮号→seq 翻译器：本功能整个建立在它之上"""
    write_two_turns(log)

    ends = {e["seq"] for e in log.read_all() if e["type"] == EventType.TURN_END}

    assert {log.turn_boundary(1), log.turn_boundary(2)} == ends
    assert log.turn_boundary(3) is None, "没有第 3 轮就没有它的边界"


def test_baseline_the_projector_is_the_only_place_that_kinds_messages_into_turns(log):
    """现状：投影把每轮折成 user_text + answer + 工具格。作废要显示的正是这份。"""
    write_two_turns(log)

    turns = fold_session(log).turns

    assert [(t.turn, t.user_text, t.answer) for t in turns] == [
        (1, T1, A1), (2, T2, A2)
    ]


def test_baseline_voiding_does_not_exist_yet(log):
    """开工前的地基：全仓没有任何"作废"事件 —— 这条测试在实现后会**转红再被我改掉**。
    留着它的价值是：如果有人以为这功能早就有了，这条会告诉他答案。
    """
    write_two_turns(log)

    assert not any(e["type"] == "turn/voided" for e in log.read_all())


# ═════════════ 二、作废之后 ═════════════


def test_voiding_a_turn_removes_both_its_messages_from_the_context(log):
    """核心那条：**撤销 = 让模型失忆，让作者记得**。

    一轮的两条消息（作者的要求 + AI 的交付）必须一起走 —— 只删答案留着要求，
    模型会以为那句话还没处理；只删要求留着答案，模型会凭空记得一个没被问过的问题。

    剔的是 `context_messages()`（喂模型的那一份），不是 `conversation()`（画给人的那一份）。
    同一轮、两个视图：这条测试同时钉住"该剔的剔了"和"不该剔的没剔"。
    """
    write_two_turns(log)

    log.record_turn_voided(1, reason="rollback")

    got = [(m["role"], m["content"]) for m in log.context_messages()]
    assert got == [("user", T2), ("assistant", A2)], f"第1轮的两条都该不见：{got}"
    # 展示侧一个字都不能少
    assert len(log.conversation()) == 4, "作者那一侧不该看不见自己撤回过什么"


def test_the_event_stream_is_never_rewritten(log):
    """append-only 是这一层唯一的不可让：可重放全靠它。

    作废之后事件流只是**多了一条**，一条都没少、没改 —— 这正是"不删历史"的机械化证明。
    """
    write_two_turns(log)
    before = log.read_all()

    log.record_turn_voided(1, reason="rollback")

    after = log.read_all()
    assert after[: len(before)] == before, "既有事件被改过，事实源就不再可重放了"
    assert len(after) == len(before) + 1
    assert after[-1]["type"] == "turn/voided"
    assert after[-1]["data"]["turn"] == 1


def test_voiding_the_middle_turn_keeps_both_neighbours(log):
    """只剔被点名的那一轮，前后照旧。区间判据最怕的就是"顺带多删一格"。"""
    write_two_turns(log)
    log.record_chat_message("user", "第三句")
    log.record_turn_start("第三句")
    log.record_chat_message("assistant", "第三答")
    log.record_turn_end(status="completed", final_output="第三答")
    before = [(m["role"], m["content"]) for m in log.context_messages()]
    assert len(before) == 6, f"三轮各两条：{before}"

    log.record_turn_voided(2, reason="rollback")

    got = [(m["role"], m["content"]) for m in log.context_messages()]
    assert got == [before[0], before[1], before[4], before[5]]


def test_an_unended_turn_cannot_be_voided_by_the_interval(log):
    """没收尾的那一轮没有边界 ⇒ 剔不出区间。这时**宁可什么都不剔**，也不能"退到文件末尾"。

    后者会把之后所有轮次的对话一起抹出上下文，而撤回的代价从来不该是别人失忆。
    界面据此禁用按钮，不靠这里报错 —— 报错的是"作者以为撤了而没撤"。
    """
    write_two_turns(log)
    log.record_chat_message("user", "还没收尾的第三句")
    log.record_turn_start("还没收尾的第三句")

    assert log.turn_boundary(3) is None
    assert log.record_turn_voided(3, reason="rollback") is None, "剔不出区间就不该写事件"

    assert [m["content"] for m in log.context_messages()].count("还没收尾的第三句") == 1
    assert not any(e["type"] == "turn/voided" for e in log.read_all()), \
        "返回 None 还顺手写一条，等于留下一个永远不会被任何轮次命中的孤儿事件"


def test_voiding_is_idempotent(log):
    """连点两次撤回不该攒出两条剔除，更不该多删别人。

    撤回按钮会二次点击（第一次只退了没交叠的章，第二次带 confirm 再来），
    这不是异常情况，是既有流程。
    """
    write_two_turns(log)

    log.record_turn_voided(1, reason="rollback")
    log.record_turn_voided(1, reason="rollback")

    assert [m["content"] for m in log.context_messages()] == [T2, A2]
    assert sum(1 for e in log.read_all() if e["type"] == "turn/voided") == 2, \
        "事实源如实记下点过两次（那是真发生过的事），剔除只看轮号集合"


def test_an_unowned_event_in_the_stream_does_not_widen_any_interval(log):
    """脏数据（区间重叠 / 未来轮号的作废事件）不该让剔除面扩大。

    `voided_turns()` 是个集合，一旦某轮号被标掉，它命中的是那一轮的**唯一**区间；
    真正的风险是 `turn_spans()` 把 floor 算错 —— 所以这里钉住"两轮收尾的区间不重叠"
    这条前提，它一旦被破坏，作废任何一轮都会连带吃掉邻居。
    """
    write_two_turns(log)

    spans = log.turn_spans()

    assert spans[1][1] < spans[2][0] or spans[1][1] == spans[2][0], \
        f"区间必须首尾相接而不重叠，否则剔一轮连带删两连：{spans}"
    assert spans[2][0] == spans[1][1]


# ═════════════ 三、回告（notice）════════════


def test_rolling_back_sends_one_notice_naming_the_voided_turn(tmp_path):
    """模型必须忘掉那一轮的**内容**，同时知道"这一轮被作者撤回了"这个**事实**。

    两者缺一都不成立：只有前者 → 作者说"照刚才的思路"时 AI 彻底茫然；
    只有后者 → 稿子已经退回去了，AI 还在按改过的版本往下推理。

    ⚠️ 回告不是 `record_turn_voided` 发的。事件写入只管事实源（哪个读者信不信是各读者
    自己的事），而 notice 讲的是"**撤回这一次点击**"的后果 —— 它和正文退回、账目作废
    同属 `rollback_task` 那次动作，所以由它统一发，不在事件写入里偷偷带一条。
    """
    from app.langgraph_agent import notices
    from app.services.chapter.change_task import note_rollback

    note_rollback(tmp_path, [], [1], voided=[1])

    sent = notices.read_unconsumed_notices(tmp_path)
    assert len(sent) == 1, f"一次撤回一条回告：{sent}"
    assert sent[0]["op"] == "rolled_back"
    assert "1 轮" in sent[0]["summary"]
    assert "作废" in sent[0]["summary"], "被撤的轮次要明确告诉模型别再推理它"


def test_notice_names_which_chapters_went_back(tmp_path):
    """回告要说清退掉了哪几章：作者撤的是"这次任务"，模型接下来要接着写的是那几章。"""
    from app.langgraph_agent import notices
    from app.services.chapter.change_task import note_rollback

    note_rollback(tmp_path, ["chapter_00001", "chapter_00003"], [2])

    summary = notices.read_unconsumed_notices(tmp_path)[0]["summary"]
    assert "第 2 轮" in summary.replace("、", " ").replace("第 2 轮", "第 2 轮") or "2 轮" in summary
    assert "chapter_00001" in summary and "chapter_00003" in summary


def test_a_rollback_that_changed_nothing_is_not_reported(tmp_path):
    """什么都没退成就不该发通知。

    空 notice 不只是噪声：模型会照它说的"已退回"去理解现状，而现状其实没变 ——
    那比不发更容易把它带偏。
    """
    from app.langgraph_agent import notices
    from app.services.chapter.change_task import note_rollback

    note_rollback(tmp_path, [], [])

    assert notices.read_unconsumed_notices(tmp_path) == []


def test_void_turns_needs_a_session_to_do_anything(tmp_path):
    """没有会话号 ⇒ 什么都不做，而且**一条真实会话一个字都不许动**。

    轮号离开会话就没有意义：每条会话都有自己的第 3 轮。最坏的实现不是报错，
    是"没有就现读一个当前会话凑上" —— 那正是本仓在版本快照那层已经踩过的坑
    （见 `chapter_store.save_content` 的 `version_attribution`：归属由调用方传入，
    存储层不现读）。所以这里钉的是"另一条会话原样不动"，不是"返回了空列表"。
    """
    from app.services.chapter.change_task import void_turns

    log = open_session_event_log(tmp_path, "sess_keep")
    write_two_turns(log)

    assert void_turns(tmp_path, None, [1, 2]) == []
    assert void_turns(tmp_path, "sess_v", []) == []

    untouched = open_session_event_log(tmp_path, "sess_keep")
    assert untouched.voided_turns() == set(), "没有会话号却作废了别人会话的轮次"
    assert [m["content"] for m in untouched.context_messages()] == [T1, A1, T2, A2]


def test_an_empty_message_is_in_neither_view(log):
    """空正文既不该喂模型，也不该占作者一屏。

    模型看见一条空的 assistant 消息，它会以为"我那轮说了话但没内容"，接着往下补；
    而展示侧多一个空气泡，作者会以为渲染坏了。两个读者都不该收到它 ——
    所以剪空正文的规则住在 `_chat_events`（两个视图共用），不是只住在上下文那一侧。
    """
    write_two_turns(log)
    log.record_turn_start("第四句")
    log.record_chat_message("assistant", "   ")
    log.record_chat_message("user", "")
    log.record_turn_end(status="completed", final_output="")

    assert all(str(m["content"]).strip() for m in log.conversation()), \
        "展示侧混进了空消息"
    assert all(str(m["content"]).strip() for m in log.context_messages()), \
        "上下文混进了空消息"


def test_the_two_views_share_one_definition_of_a_message(log):
    """两个视图唯一的差别是"剔不剔作废轮次"，"什么算一条消息"必须完全同源。

    变异验证里最容易漏的就是这条：给 `context_messages()` 单独加一条过滤规则，
    两侧就长出两份"什么算一条对话"，而它们长出差异的方式通常是某侧悄悄少一类消息。

    `record_chat_message` 的 role 只区分 assistant / 其余全算 user，所以"混进别的东西"
    只能靠直接 append 造 —— 与孤儿作废事件那条测试同理：写入侧拦住的路，
    脏数据还是会走到，判据必须自己扛得住。
    """
    write_two_turns(log)
    log.append(EventType.ASSISTANT_ATTEMPT, {"turn": 2, "content": "这是过程，不是交付的话"})
    log.append(EventType.NOTICE, {"text": "这是系统提示，也不是对话"})

    shown = [m["content"] for m in log.conversation()]
    assert shown == [T1, A1, T2, A2], f"过程事件混进了对话：{shown}"
    # 没作废任何一轮时，两份必须逐字相同（上下文侧只做一件事：掐头去尾的空白）
    assert [m["content"] for m in log.context_messages()] == shown


# ═════════════ 四、投影侧的呈现 ═════════════


def test_the_projection_marks_the_turn_as_voided(log):
    """作者那侧一个字都不能少：那一轮还在，只是被划掉。"""
    write_two_turns(log)

    log.record_turn_voided(1, reason="rollback")

    turns = fold_session(log).turns
    assert [t.turn for t in turns] == [1, 2], "轮次不许从作者眼前消失"
    assert turns[0].voided is True and turns[1].voided is False
    assert turns[0].answer == A1, "正文照旧在，只是画成已作废"


def test_realtime_and_replay_agree_on_the_voided_flag(log):
    """双路等值：实时按 patch 合并出来的作废位，必须和刷新后全量折出来的一样。

    这条不是形式检查 —— "刷新前后不一致"是本次投影重构列出的头号病灶（P12）。
    """
    from app.langgraph_agent.transcript import Projector, merge_patch, new_state

    write_two_turns(log)
    log.record_turn_voided(1, reason="rollback")

    state = new_state()
    proj = Projector()
    for e in log.read_all():
        patch = proj.feed(e)
        if patch is not None:
            merge_patch(state, patch)
    tail = proj.flush()
    if tail is not None:
        merge_patch(state, tail)

    assert [(t.turn, t.voided) for t in fold_session(log).turns] == [(1, True), (2, False)]
    merged = state["turns"][1]
    assert merged["voided"] is True, "实时那一侧没收到作废位，刷新前后就是两副样子"
    assert state["turns"][2].get("voided") is not True


def test_a_void_event_without_a_matching_turn_is_reported_not_invented(log):
    """指向一个不存在的轮号：不许凭空造出一张"已作废"的空卡，但必须留痕。

    写入侧本来就拦住了这种情况（见 `test_an_unended_turn_cannot_be_voided_by_the_interval`），
    所以这里绕开它直接 append —— 到达折叠层的孤儿事件只可能是手改过的事件流或旧数据，
    而对投影来说"来了一条我没见过的类型"和"这条我认得但落不到任何格上"都该报不该编。
    """
    write_two_turns(log)

    assert log.record_turn_voided(9, reason="rollback") is None, "写入侧先拦一道"
    log.append(EventType.TURN_VOIDED, {"turn": 9, "reason": "rollback"})

    tr = fold_session(log)
    assert [t.turn for t in tr.turns] == [1, 2], "系统不该因为一句作废就凭空多出一轮对话"
    kinds = [d["kind"] for d in tr.diagnostics]
    assert "void_without_a_turn" in kinds, f"孤儿作废事件必须成为诊断：{kinds}"


# ═════════════ 五、与文件层的接缝 ═════════════


def test_rollback_task_actually_fills_in_the_later_turns(tmp_path, monkeypatch):
    """`later_turns_touching` 算得再对，`rollback_task` 忘了填进结果里也等于没有。

    这条与上面那条分开写，是因为它们坏法是两种：一个是判据错，一个是**没接线**。
    界面读的是 `result.later_turns`，只测函数本体会留下一条"单测全绿、那句话永远不出现"
    的缝 —— 而这句话恰恰是防止作者以为"AI 怎么突然不提第 3 轮了"的唯一提示。
    """
    from app.services.chapter import change_task
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    log = open_session_event_log(tmp_path, "sess_v")
    write_two_turns(log)

    ChapterStore(tmp_path).create("开局", BEFORE)
    ChapterStore(tmp_path).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    ChapterStore(tmp_path).save_content(
        1, "第 3 轮又改了一版。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 3),
    )

    result = change_task.rollback_task(tmp_path, "sess_v", turns=[2], confirm_overlap=True)

    assert result.restored, f"第 2 轮该退掉：{result.to_dict()}"
    assert result.voided_turns == [2]
    assert result.later_turns == [3], f"第 3 轮建立在被退的稿子上：{result.to_dict()}"


def test_rollback_task_offers_to_void_the_following_turns(tmp_path, monkeypatch):
    """撤第 2 轮，而第 3 轮是在第 2 轮那篇稿子上继续写的 ⇒ 要问一句。

    这与文件层的交叠保护是**同一个形状**：不是新机制，是同一个概念换一层。
    这里断言的是"报得出来"，不替作者决定要不要一并作废。
    """
    from app.services.chapter import change_task
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    ChapterStore(tmp_path).create("开局", "作者原来的开头。")
    ChapterStore(tmp_path).save_content(
        1, "AI 第一次改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    ChapterStore(tmp_path).save_content(
        1, "AI 第二次改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 3),
    )

    later = change_task.later_turns_touching(tmp_path, "sess_v", 2, [1])

    assert later == [3], f"第 3 轮建立在被退的那章上，要报出来：{later}"


def test_later_turns_of_another_session_are_not_reported(tmp_path, monkeypatch):
    """别的会话在同一章上写的字不算"你的后续轮次" —— 那是别人的稿子，不是错位。"""
    from app.services.chapter import change_task
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    ChapterStore(tmp_path).create("开局", "作者原来的开头。")
    ChapterStore(tmp_path).save_content(
        1, "AI 改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    ChapterStore(tmp_path).save_content(
        1, "别人改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_other", 5),
    )

    assert change_task.later_turns_touching(tmp_path, "sess_v", 2, [1]) == []


def test_a_snapshot_that_did_not_write_the_body_is_not_reported(tmp_path, monkeypatch):
    """定稿 / 改名 / 退回前的那一版都没改正文 ⇒ 把它们算进来会让每次撤回都报警。

    这条挡的是"提醒作废"：那句"后面还有轮次建立在被退的稿子上"一旦每次都出现，
    作者和模型都会开始忽略它，而它真正该起作用的那次也就跟着被忽略。
    """
    from app.services.chapter import change_task
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    ChapterStore(tmp_path).create("开局", "作者原来的开头。")
    ChapterStore(tmp_path).save_content(
        1, "AI 改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    # 第 3 轮只是把第 2 轮那一版定稿，没动过一个字
    ChapterStore(tmp_path).save_content(
        1, "AI 改的。", force_version=True, version_source="finalized",
        version_attribution=("sess_v", 3),
    )

    assert change_task.later_turns_touching(tmp_path, "sess_v", 2, [1]) == []


def test_an_unattributed_later_save_is_not_reported(tmp_path, monkeypatch):
    """作者手改没有归属 ⇒ 报不出轮号，也不该编一个。

    这类改动真正的防线是文件层的 `unowned_after_landing`（它会让撤回拒绝落盘），
    不是对话层的"后面还有几轮"。两边各管各的，别在这里重复决定一次。
    """
    from app.services.chapter import change_task
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    ChapterStore(tmp_path).create("开局", "作者原来的开头。")
    ChapterStore(tmp_path).save_content(
        1, "AI 改的。", force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    ChapterStore(tmp_path).save_content(1, "作者自己又改了一版。")

    assert change_task.later_turns_touching(tmp_path, "sess_v", 2, [1]) == []


def test_void_turns_writes_through_the_real_session_log(tmp_path):
    """`void_turns` 要能真的找到那条会话的事件流并写进去。

    前面那些测试都直接拿着 `SessionEventLog` 对象，绕过了"从项目路径 + 会话号
    找到那条流"这一步。而撤回发生在**作者点按钮的那一刻**，它手上只有项目路径和
    一个存在别处的 session_id —— 这一跳断了，整个功能就是"测试全绿、线上什么都不删"。
    """
    from app.services.chapter.change_task import void_turns

    log = open_session_event_log(tmp_path, "sess_v")
    write_two_turns(log)

    assert void_turns(tmp_path, "sess_v", [1]) == [1]

    # 换一个对象重新打开：证明写进去的是盘上的事实，不是这个实例的内存
    reopened = open_session_event_log(tmp_path, "sess_v")
    assert [m["content"] for m in reopened.context_messages()] == [T2, A2]
    assert len(reopened.conversation()) == 4


def test_void_turns_also_voids_a_turn_killed_midflight(tmp_path):
    """被砍断的那一轮**能**作废 —— 它恰恰是最该作废的那一轮。

    这条测试原本写的是"未收尾的轮作废失败 ⇒ 只返回成功的那些"。跑出来才发现预期是错的：
    `open_session_event_log` 打开时会跑崩溃修复，给未闭合的轮补一条 `turn/end`，
    于是它在这里是有边界的（`turn_boundary` 的 docstring 早就写明了这点）。

    而这是**对的**取向：作者中断了第 3 轮、把那一轮的稿子退回去，对话层却没作废 ——
    模型会记得一句它其实没交付完的需求。真正该被拦住的是"作者正在打字的那一轮"，
    而那由 `has_live_writer` 把住（还在写的流不修复 ⇒ 依旧没有边界 ⇒ 剔不出来）。
    """
    from app.services.chapter.change_task import void_turns

    log = open_session_event_log(tmp_path, "sess_v")
    write_two_turns(log)
    log.record_chat_message("user", "跑到一半被打断的第三句")
    log.record_turn_start("跑到一半被打断的第三句")

    assert void_turns(tmp_path, "sess_v", [2, 3]) == [2, 3]

    after = open_session_event_log(tmp_path, "sess_v")
    assert [m["content"] for m in after.context_messages()] == [T1, A1]
    assert len(after.conversation()) == 5, "展示侧三轮都还在（第三轮只来得及留下一句话）"


def test_void_turns_survives_an_unopenable_session(tmp_path):
    """会话号非法（打不开流）时返回空列表而不是抛。

    文件层的退回**已经落盘了**，这时让端点回 500 会让作者以为整个撤回没做成，
    然后他再点一次 —— 而那一次真的会再改一遍文件。
    少剔一轮可以补救（`context_messages` 多留了一轮，模型顶多少忘一次），
    重复退回不可补救。
    """
    from app.services.chapter.change_task import void_turns

    assert void_turns(tmp_path, "../escape", [1]) == []


# ═════════════ 六、三层一起做（端到端）════════════


BEFORE = "作者原来的开头。\n\n这一段谁也没动过。"
AI_TEXT = "AI 改过之后的正文。"


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本有一章的书 + 一个当前项目上下文，并拦住索引刷新（它会真起一次 LLM 提取）。"""
    from app.novel_services.data import story_state
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(story_state, "schedule_auto_update", lambda *a, **k: None)
    ChapterStore(tmp_path).create("开局", BEFORE)
    return tmp_path


def test_a_rollback_moves_all_three_layers_at_once(book):
    """一次撤回 = 正文退回 + 账目拒掉留痕 + 对话作废。少一层就是一种错位，所以整体验。

    这一条是 R7 第三层的**总验收**：前面每一组测试各管一层，而作者点的是**一个按钮**。
    最真实的失败不是某一层写错，是三层各自都对、但没有任何一处把它们绑在一起。

    ⚠️ 中间那一层的**造法**随 2026-11-10 语义翻面换了：账目必须先落盘再登记
    （`save_content` + `record_landed_change`）。前身用的 `proposals.create` 是"只挂账、
    磁盘不动"的旧入口，迁到新语义下会留一条指向盘上不存在内容的假账 —— 读路径一回收就没了，
    `dropped_proposals` 会莫名其妙地空掉。
    """
    from app.langgraph_agent import notices
    from app.services.chapter.change_task import rollback_task
    from app.services.chapter.chapter_proposal import ChapterProposalStore
    from app.services.chapter.chapter_store import ChapterStore

    log = open_session_event_log(book, "sess_v")
    write_two_turns(log)
    LANDED = AI_TEXT + "\n\n还压着一处没处置的改动。"
    ChapterStore(book).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    # 同轮里 AI 又写了一次：照样先落盘，再按"此刻盘上这一版"记账
    ChapterStore(book).save_content(
        1, LANDED, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    proposals = ChapterProposalStore(book)
    proposals.record_landed_change(
        1, prev_body=AI_TEXT, landed_body=LANDED,
        source_tool="edit_file", session_id="sess_v", turn_seq=2,
    )
    assert proposals.list_pending(1), "前置条件：确实有一份属于这次任务的未处置账目"

    result = rollback_task(book, "sess_v", turns=[2])

    # ① 正文
    entry = ChapterStore(book)._entry_or_raise(1)
    assert body_of(entry.path.read_text(encoding="utf-8")) == BEFORE
    # ② 未处置账目
    assert proposals.list_pending(1) == []
    assert result.dropped_proposals, "本任务的账目必须一起拒掉并留痕"
    # ③ 对话
    assert result.voided_turns == [2]
    assert [m["content"] for m in open_session_event_log(book, "sess_v").context_messages()] \
        == [T1, A1]
    # ④ 回告：一句话把三层讲完，模型下一轮才知道发生了什么
    sent = notices.read_unconsumed_notices(book)
    assert len(sent) == 1, f"一次撤回一条回告：{sent}"
    assert sent[0]["op"] == "rolled_back"
    assert "chapter_00001" in sent[0]["summary"] and "作废" in sent[0]["summary"]


def test_keeping_the_conversation_is_an_opt_out_not_an_accident(book):
    """`void_conversation=False` ⇒ 稿子退回去，讨论还留在上下文里。

    这条是那个开关存在的理由："这段讨论还有用，我只是不想要那篇稿子"是真的需求。
    但它必须是**明说**的：默认值走的是三层一起做，谁想要两层得自己讲。
    """
    from app.services.chapter.change_task import rollback_task
    from app.services.chapter.chapter_store import ChapterStore

    log = open_session_event_log(book, "sess_v")
    write_two_turns(log)
    ChapterStore(book).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )

    result = rollback_task(book, "sess_v", turns=[2], void_conversation=False)

    assert result.restored, "文件层照旧要退"
    assert result.voided_turns == []
    assert [m["content"] for m in
            open_session_event_log(book, "sess_v").context_messages()] == [T1, A1, T2, A2]


def test_a_rollback_that_reverted_nothing_leaves_the_conversation_alone(book):
    """什么都没退成 ⇒ 一个字都不该动，包括对话。

    这是"点了但没退干净"最坏的一种：稿子没回来（全被交叠挡住），记忆倒是先没了。
    作者接下来面对的是一个既看不到改动、又不记得讨论过什么的助手。
    """
    from app.services.chapter.change_task import rollback_task
    from app.services.chapter.chapter_store import ChapterStore

    log = open_session_event_log(book, "sess_v")
    write_two_turns(log)
    ChapterStore(book).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )
    # 第 4 轮作者手改过 ⇒ 交叠，需要确认；而这次没带 confirm
    ChapterStore(book).save_content(1, "作者自己又改了。", force_version=True)

    result = rollback_task(book, "sess_v", turns=[2])

    assert result.unconfirmed == ["chapter_00001"], f"该被挡住：{result.to_dict()}"
    assert not result.restored and not result.deleted
    assert result.voided_turns == []
    assert [m["content"] for m in
            open_session_event_log(book, "sess_v").context_messages()] == [T1, A1, T2, A2]
    assert notices.read_unconsumed_notices(book) == [], "没退成就不该告诉模型「退回了」"


def test_the_endpoint_actually_passes_the_switch_through(book):
    """端点必须真的把 `void_conversation` 递下去。

    服务层那条测试全绿，端点少写一个形参却照样 200 —— 这是这一层最常见的"测试绿着、
    功能没有"。而请求体上的字段有默认值兜着，Pydantic 会安静地填上 True，
    所以只有把 False 一路送到服务层那条路钉住，才知道这个开关真的是活的。
    """
    import asyncio

    from app.api.endpoints import project as api
    from app.services.chapter.chapter_store import ChapterStore

    log = open_session_event_log(book, "sess_v")
    write_two_turns(log)
    ChapterStore(book).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )

    payload = asyncio.run(api.post_rollback_task(api.TaskRollbackRequest(
        session_id="sess_v", turns=[2], void_conversation=False
    )))

    assert payload["restored"], "文件层照旧退了"
    assert payload["voided_turns"] == []
    assert open_session_event_log(book, "sess_v").voided_turns() == set()


def test_the_endpoint_defaults_to_voiding(book):
    """默认值必须是"三层一起做"。

    这条看着像上一条的重复，但它钉的是**另一件事**：老前端不发这个字段时行为不许变。
    一个默认成 False 的开关会让所有没升级的界面悄悄退回两层，而没有任何一处报错。
    """
    import asyncio

    from app.api.endpoints import project as api
    from app.services.chapter.chapter_store import ChapterStore

    log = open_session_event_log(book, "sess_v")
    write_two_turns(log)
    ChapterStore(book).save_content(
        1, AI_TEXT, force_version=True, version_source="pre_accept",
        version_attribution=("sess_v", 2),
    )

    payload = asyncio.run(api.post_rollback_task(api.TaskRollbackRequest(
        session_id="sess_v", turns=[2]
    )))

    assert payload["voided_turns"] == [2], f"默认就该作废：{payload}"
