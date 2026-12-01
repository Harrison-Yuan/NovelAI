"""台账段的**疗效**读数判据（`ARCHITECTURE.md` N64「没做①」那一格）。

段说的是"动这几章之前先读现文"。这一层要判的是那句有没有变成行为，而它自己也得先
满足本仓那条律：留痕 → 注入 → **归因**，缺一不装。钉的东西分四类：

· **射程**（谁的动笔该进分母 —— 只有作者档那一类，且必须是从那一刻之前就有账）；
· **折叠口径**（本轮、同一章、动笔之前读过才算读了；建章不在射程）；
· **资格与诚实**（没指纹的轮次不进分母；分母 0 是 None 不是 0%；上下界都要申报）；
· **只有一个家**（段名、作者档定义、动笔名单都必须引用产地，不许重抄）。
"""

import ast
import json
from datetime import datetime
from pathlib import Path

from app.langgraph_agent.transcript import ToolNode
from app.prompt_registry.providers import BUILTIN_SECTIONS
from app.services.analytics.ledger_followthrough import (
    LEDGER_RECORDS_SINCE,
    LEDGER_SECTION,
    STAMP_SINCE,
    LedgerEpisode,
    LedgerFollowthrough,
    absent_rate,
    author_ledger_marks,
    compute_ledger_followthrough,
    coverage_rate,
    eligible,
    first_in_view_ts,
    followthrough_rate,
    fold_episodes,
    had_ledger_at,
    in_scope,
    ledger_followthrough_to_text,
    off_scope_rate,
    parse_ts,
    read_rate,
    sections_by_turn,
    split_by_section,
    totals,
)
from app.services.chapter.chapter_proposal import (
    ChapterProposalStore,
    Hunk,
    Proposal,
)

APP = Path(__file__).resolve().parents[1] / "app"
MODULE_SOURCE = APP / "services" / "analytics" / "ledger_followthrough.py"
SCRIPT = APP.parent / "scripts" / "report_ledger_followthrough.py"

CH1 = "chapters/chapter_00001_第1章.md"
CH2 = "chapters/chapter_00002_第2章.md"


def node(name, args=None, *, state="ok", call_id="c", turn=1):
    return ToolNode(
        node_id=f"tool:{call_id}", call_id=call_id, name=name, turn=turn, step=1,
        kind="edit", headline="", args=args or {}, state=state, started_ts="",
    )


def fold(nodes, **kw):
    return fold_episodes("sess_a", 1, nodes, **kw)


def eps(*pairs):
    """`[(章号, 有账, 指纹, 在场, 读了)]` → 原料（读数层的函数只吃这个形状）。"""
    return [
        LedgerEpisode(
            session_id="s", turn=i, chapter_no=no, had_ledger=scope, stamped=stamp,
            ledger_in_view=view, read_before_write=read, wrote_tool="edit_file",
            write_state="ok", voided=False, started_ts=f"2026-12-0{i + 1}T10:00:00",
        )
        for i, (no, scope, stamp, view, read) in enumerate(pairs)
    ]


# ═══════════════ L1｜射程：只有作者那一档，且要在那一刻之前 ═══════════════


def test_an_ai_overwriting_its_own_draft_never_enters_the_scope(tmp_path):
    """`this_write` 不构成射程 —— 段没说过那一章，读数也不能拿它冒充"该读没读"。

    这段与 `rejection_ledger_section`（N65）必须是同一条定义：那边少报一档、这边多算一档，
    两处就说的不是同一件事了，而这条读数唯一的存在理由是核对那一句注入。
    """
    store = ChapterProposalStore(tmp_path)
    assert store.record_landed_change(
        1, prev_body="原文一段。", landed_body="AI 第一版。", source_tool="edit_file",
    ) is not None
    assert store.record_landed_change(
        1, prev_body="AI 第一版。", landed_body="AI 第二版。", source_tool="edit_file",
    ) is not None
    assert [r.invalidated_by for r in store.list_invalidated(1)] == ["this_write"]

    assert author_ledger_marks(tmp_path) == {}, "AI 自己盖的那一条被算成了作者的账"


def test_a_rejection_only_counts_from_its_own_moment_on():
    """退发生在动手**之后**就不能算在这次头上 —— 判据是时刻，不是"这本书有过退回"。"""
    marks = (1_700_000_000.0,)
    assert had_ledger_at(marks, 1_700_000_001.0)
    assert not had_ledger_at(marks, 1_699_999_999.0), "动手之前还没这笔账"
    assert not had_ledger_at(marks, None), (
        "轮次时刻解不出来 ⇒ 宁可漏一次分母，不拿一个不知道什么时候的轮次认领一笔账"
    )
    assert not had_ledger_at((), 1_700_000_001.0)


def test_an_unparsable_timestamp_is_not_silently_treated_as_earliest():
    assert parse_ts("") is None
    assert parse_ts("不是时间") is None
    assert isinstance(parse_ts("2026-12-01T10:00:00"), float)


# ═══════════════ L2｜折叠：本轮、同一章、动笔之前 ═══════════════


def test_only_a_read_of_that_same_chapter_before_the_write_counts():
    """读别的章不算、动笔之后才读也不算 —— 严格档才是那句注入要的档。"""
    read_first = fold(
        [node("read_file", {"file_path": CH1}), node("edit_file", {"file_path": CH1})],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert [(e.chapter_no, e.read_before_write, e.had_ledger) for e in read_first] == [
        (1, True, True)
    ]

    late = fold(
        [node("edit_file", {"file_path": CH1}), node("read_file", {"file_path": CH1})],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert late[0].read_before_write is False, "晚读被算成动笔前就读"

    wrong_chapter = fold(
        [node("read_file", {"file_path": CH2}), node("edit_file", {"file_path": CH1})],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert wrong_chapter[0].read_before_write is False, "读了别的章 = 没读这一章"


def test_a_chapter_is_counted_once_per_turn():
    """一轮里同一章写三遍是**一次**该读没读，不是三次（率的分母是动笔的机会）。"""
    got = fold(
        [node("edit_file", {"file_path": CH1}, call_id="a"),
         node("edit_file", {"file_path": CH1}, call_id="b"),
         node("edit_file", {"file_path": CH1}, call_id="c")],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert len(got) == 1


def test_creating_a_chapter_is_not_an_episode():
    """`create_chapter` 没有入参路径，而新建的章不可能有作者的账 —— 它不在射程，就该安静。"""
    got = fold(
        [node("create_chapter", {"title": "第 9 章", "content": "……"})],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert got == ()


def test_a_failed_write_is_kept_as_a_fact_not_as_a_verdict():
    """下落存进原料而不是被折叠层直接判掉：一次没写成的动笔算不算"没读就动手"是口径，
    口径随时能换 —— 在原料里做掉，就再也换不回来了。"""
    got = fold(
        [node("edit_file", {"file_path": CH1}, state="error")],
        stamped=True, ledger_in_view=True, chapter_marks={1: (0.0,)},
        started_ts="2026-12-01T10:00:00",
    )
    assert got[0].write_state == "error"
    assert got[0].read_before_write is False


# ═══════════════ L3｜资格：没指纹的轮次不许冒充"段没在场" ═══════════════


def test_a_turn_without_a_prompt_fingerprint_is_not_eligible():
    """prompt 指纹自 `STAMP_SINCE` 起才有产地。把"没记录"读成"段没在场"，
    送达率会一路虚低，而疗效率的对照格里塞满根本没记过号的旧轮次。"""
    pool = eps((1, True, False, False, False), (2, True, True, True, True))
    assert eligible(pool) == [pool[1]]
    assert coverage_rate(pool) == 1.0, "没指纹那一格被算进了没送达"
    assert totals(pool)["in_scope_unstamped"] == 1


def test_the_rates_of_an_empty_denominator_are_none_not_zero():
    """这本书今天就是零样本（射程为空）。0% 会被读成"段一句也没被照做"，
    而真相是"还一次都没被测过"。"""
    assert read_rate([]) is None
    assert coverage_rate([]) is None
    assert followthrough_rate([]) is None
    assert absent_rate([]) is None
    assert off_scope_rate([]) is None


def test_the_control_group_is_a_different_population():
    """疗效那格必须只数"段在场 + 射程内"，对照那格只数"段不在场 + 射程内"，
    而全书基线（没账的章）单独一格。三者混算，那条"差值"就什么也不说。"""
    pool = eps(
        (1, True, True, True, True),     # 射程内、在场、读了
        (2, True, True, True, False),    # 射程内、在场、没读
        (3, True, True, False, True),    # 射程内、不在场、读了
        (4, False, True, True, False),   # 对照：没账的章
    )
    assert len(in_scope(pool)) == 3
    assert followthrough_rate(pool) == 0.5
    assert absent_rate(pool) == 1.0
    assert off_scope_rate(pool) == 0.0
    assert coverage_rate(pool) == 2 / 3


def test_the_cut_between_before_and_after_comes_from_the_data():
    """"上线时间"由段第一次真进视野那一刻给，不由提交日期拍（`first_reminder_ts` 同一条律）。"""
    with_view = eps((1, True, True, True, True))
    assert first_in_view_ts(with_view) == "2026-12-01T10:00:00"
    assert split_by_section(with_view)[1] == with_view

    never = eps((1, True, True, False, False))
    assert first_in_view_ts(never) == ""
    before, after = split_by_section(never)
    assert after == [] and len(before) == 1, "从没在场时凭空切出一个「上线后」= 自己造疗效"


# ═══════════════ L4｜指纹归轮：`llm/request` 没坐标，只能按边界划 ═══════════════


def _req(seq, sections, origin="registry"):
    return {"seq": seq, "ts": "2026-12-01T10:00:00", "type": "llm/request",
            "data": {"prompt": {"origin": origin, "sections": sections}}}


def test_the_stamp_is_attached_to_the_turn_that_asked():
    from app.services.analytics.ledger_followthrough import LEDGER_SECTION as NAME

    events = [
        {"seq": 1, "ts": "", "type": "turn/start", "data": {"turn": 1}},
        _req(2, ["story_so_far"]),
        _req(3, [NAME, "story_so_far"]),
        {"seq": 4, "ts": "", "type": "turn/end", "data": {"turn": 1, "status": "completed"}},
        {"seq": 5, "ts": "", "type": "turn/start", "data": {"turn": 2}},
        _req(6, ["story_so_far"]),
    ]
    stamps, outside = sections_by_turn(events)
    assert outside == 0
    assert stamps[1] == {"stamped": True, "ledger_in_view": True}
    assert stamps[2] == {"stamped": True, "ledger_in_view": False}, (
        "段没被记下 = 那一轮它没进视野（只记非空的段），串到下一轮就假报在场"
    )


def test_an_unrecorded_stamp_means_no_qualification_not_absence():
    stamps, _ = sections_by_turn([
        {"seq": 1, "ts": "", "type": "turn/start", "data": {"turn": 1}},
        {"seq": 2, "ts": "", "type": "llm/request",
         "data": {"prompt": {"origin": "unrecorded"}}},
    ])
    assert stamps[1] == {"stamped": False, "ledger_in_view": False}


def test_a_request_before_any_turn_is_counted_not_guessed():
    stamps, outside = sections_by_turn([_req(1, [LEDGER_SECTION])])
    assert outside == 1 and stamps == {}, "归不到轮次的请求被塞进了第 0 轮 = 凭空造一轮"


# ═══════════════ L5｜端到端 + 只读性 ═══════════════


def _reject(store, chapter_no, ts_hint=None):
    store.record_rejection(
        Proposal(
            id=f"p{chapter_no}", chapter_no=chapter_no,
            hunks=(Hunk(old=("AI 写的那段。",), new=("原文那段。",)),),
            source_tool="edit_file", created_at=1.0,
        ),
        reason="author",
    )


def _e2e_book(tmp_path):
    """两章都有作者的账；第 1 轮"段在场且先读了"、第 2 轮"段在场但没读"。

    账是 `record_rejection` 当场记的（`rejected_at = now`）⇒ 轮次时刻必须不早于它，
    否则射程判据（`had_ledger_at`）把两次都剔掉，这条端到端就成了空跑一遍还全绿。
    """
    book = tmp_path / "书"
    events = book / ".novelai" / "agent" / "events"
    events.mkdir(parents=True)
    store = ChapterProposalStore(book)
    _reject(store, 1)
    _reject(store, 2)
    assert len(author_ledger_marks(book)) == 2, "前置条件：两章都有作者的账"

    ts = datetime.now().isoformat()
    rows = [
        {"seq": 1, "ts": ts, "type": "turn/start", "data": {"turn": 1}},
        {"seq": 2, "ts": ts, "type": "llm/request",
         "data": {"prompt": {"origin": "registry", "sections": [LEDGER_SECTION]}}},
        {"seq": 3, "ts": ts, "type": "tool/call",
         "data": {"name": "read_file", "turn": 1, "call_id": "r1", "arguments": {"file_path": CH1}}},
        {"seq": 4, "ts": ts, "type": "tool/result",
         "data": {"name": "read_file", "turn": 1, "call_id": "r1", "success": True,
                  "result": "原文那段。", "truncated": False}},
        {"seq": 5, "ts": ts, "type": "tool/call",
         "data": {"name": "edit_file", "turn": 1, "call_id": "w1",
                  "arguments": {"file_path": CH1, "edits": []}}},
        {"seq": 6, "ts": ts, "type": "tool/result",
         "data": {"name": "edit_file", "turn": 1, "call_id": "w1", "success": True,
                  "result": "✅ 已编辑", "truncated": False}},
        {"seq": 7, "ts": ts, "type": "turn/end", "data": {"turn": 1, "status": "completed"}},
        {"seq": 8, "ts": ts, "type": "turn/start", "data": {"turn": 2}},
        {"seq": 9, "ts": ts, "type": "llm/request",
         "data": {"prompt": {"origin": "registry", "sections": [LEDGER_SECTION]}}},
        {"seq": 10, "ts": ts, "type": "tool/call",
         "data": {"name": "write_file", "turn": 2, "call_id": "w2",
                  "arguments": {"file_path": CH2, "content": "整段重写"}}},
        {"seq": 11, "ts": ts, "type": "tool/result",
         "data": {"name": "write_file", "turn": 2, "call_id": "w2", "success": True,
                  "result": "✅ 已写入", "truncated": False}},
        {"seq": 12, "ts": ts, "type": "turn/end", "data": {"turn": 2, "status": "completed"}},
    ]
    (events / "sess_e2e.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in rows), encoding="utf-8"
    )
    return book, ts


def test_the_whole_chain_from_events_and_ledger_to_a_number(tmp_path):
    """真写事件流、真记账、真读回一个数（不靠手摆 dict 喂给读数层）。"""
    book, ts = _e2e_book(tmp_path)
    stats = compute_ledger_followthrough(book)
    scope = in_scope(list(stats.episodes))
    assert [e.chapter_no for e in scope] == [1, 2], f"射程不对：{stats.episodes}"
    assert [e.read_before_write for e in scope] == [True, False]
    assert coverage_rate(list(stats.episodes)) == 1.0
    assert followthrough_rate(list(stats.episodes)) == 0.5
    assert totals(list(stats.episodes))["in_scope"] == 2
    assert first_in_view_ts(list(stats.episodes)) == ts

    text = ledger_followthrough_to_text(stats)
    assert "1/2 = 50%" in text, text


def test_reading_the_stream_touches_nothing(tmp_path):
    """这一层与 `craft_loading` 同一条律：只读。写一条事件进去、算一次账，盘上不许多一个文件
    （`open_session_event_log` 那个入口会补写合成事件，走错入口这条就红）。"""
    book = tmp_path / "书"
    (book / ".novelai" / "agent" / "events").mkdir(parents=True)
    _reject(ChapterProposalStore(book), 1)
    (book / ".novelai" / "agent" / "events" / "s.jsonl").write_text(
        json.dumps({"seq": 1, "ts": datetime.now().isoformat(), "type": "turn/start",
                    "data": {"turn": 1}}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    before = sorted(p.relative_to(book).as_posix() for p in book.rglob("*"))
    compute_ledger_followthrough(book)
    assert sorted(p.relative_to(book).as_posix() for p in book.rglob("*")) == before
    compute_ledger_followthrough(None)


def test_a_missing_work_is_not_reported_as_a_clean_ledger(tmp_path):
    """没有这本书 ⇒ 空原料，而不是"这本书没人否过 AI 的稿子"。"""
    stats = compute_ledger_followthrough(tmp_path / "还不存在")
    assert stats == LedgerFollowthrough()
    assert not stats.episodes and not stats.ledger_error


# ═══════════════ L6｜申报必须在文案里，不许只活在注释里 ═══════════════


def test_the_text_declares_both_bounds_and_the_zero_sample_branch():
    """上界（有账 ≥ 被点名）与下界（跨轮的记忆不在射程）都会被读成"疗效"，
    所以申报必须印出来。零样本那一支同理 —— 它最容易被读成"上线了没效果"。"""
    text = ledger_followthrough_to_text(LedgerFollowthrough())
    assert "上界" in text and "下界" in text, text
    assert "无样本" in text, text
    assert "不具备评估资格" in text, text
    assert LEDGER_RECORDS_SINCE in text, "留痕起点没申报：读的人会以为这本书真的一条账都没有"

    filled = LedgerFollowthrough(episodes=tuple(eps((1, True, True, True, False))),
                                 ledger_chapters=1)
    assert "段在场" in ledger_followthrough_to_text(filled)


def test_the_ship_date_is_not_used_as_the_cut():
    """分界取自数据（段第一次真进视野），提交日期只出现在申报句里。
    拿发版日期当分界 = 拿愿望当疗效（`ARCHITECTURE.md` N31 那一格）。"""
    pool = eps((1, True, True, True, True))
    assert first_in_view_ts(pool) == "2026-12-01T10:00:00"
    assert STAMP_SINCE not in first_in_view_ts(pool)


# ═══════════════ L7｜只有一个家（AST 封条） ═══════════════


def test_the_section_name_has_a_home_on_the_registry():
    """`LEDGER_SECTION` 只是个字符串。注册表把它改名而这里没跟上，
    "段在场"就**恒为 False**，而整张表看起来像"作者没账"或"段从没生效"。"""
    assert LEDGER_SECTION in [sid for sid, _fn in BUILTIN_SECTIONS]


def test_the_author_bucket_definition_is_shared_with_the_section():
    """射程用哪一档失效记录，必须与段用的是同一个常量（N65 刚修过的那处）。
    这里再写一份字面量，段少念一档、这边多算一档，两条线就永远对不上账。"""
    src = MODULE_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(src)
    assert "INVALIDATED_BEFORE" in src
    assert "before_this_write" not in {
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
    }, "作者档被写成了字面量，而它的产地在 chapter_proposal"


def test_the_prose_tool_roster_is_referenced_not_recopied():
    """动笔名单的产地是 `agent_node.CHAPTER_WRITE_TOOLS`（经 `craft_loading.is_prose_call`）。
    重抄一份，将来加一个写章工具时这张表会安静地漏掉它。"""
    src = MODULE_SOURCE.read_text(encoding="utf-8")
    assert "is_prose_call" in src
    for el in (ast.Tuple, ast.List, ast.Set):
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, el):
                vals = {e.value for e in n.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                assert len(vals & {"write_file", "edit_file", "create_chapter"}) < 2


# ═══════════════ L8｜下家：脚本真跑得通，且替读者守住那三个 None ═══════════════


def _readout():
    import importlib.util

    spec = importlib.util.spec_from_file_location("report_ledger_followthrough", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_readout_runs_and_refuses_to_turn_no_sample_into_a_verdict(tmp_path, capsys):
    """读数没有下家 = §6.11 那个病再犯一遍；而下家在最难看的时候不许替读者下结论。

    `--json` 那一侧同样要判：`lift: null` 与 `lift: 0.0` 在文案里是一句话，
    在 JSON 里是两件事（前者"没法判"，后者"没有差别"）。
    """
    module = _readout()
    book, _ts = _e2e_book(tmp_path)

    assert module.main([str(tmp_path / "没有这部作品")]) == 2

    assert module.main([str(book)]) == 0
    out = capsys.readouterr().out
    assert "台账段疗效读数" in out and "射程" in out, out

    assert module.main([str(book), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    derived = payload["derived"]
    assert derived["followthrough_rate"] == 0.5
    assert derived["in_scope"] == 2 and derived["coverage_rate"] == 1.0
    assert derived["provenance"]["prompt_stamp_since"] == STAMP_SINCE
    assert derived["scope_is_upper_bound"] is True

    empty = tmp_path / "新书"          # 一部还没跑过会话的书：三格全无样本
    empty.mkdir()
    assert module.main([str(empty), "--json"]) == 0
    bare = json.loads(capsys.readouterr().out)["derived"]
    for key in ("coverage_rate", "followthrough_rate", "absent_rate", "off_scope_rate", "lift"):
        assert bare[key] is None, f"{key} 被写成了 0 —— 把「没测过」冒充「测过且为零」"
