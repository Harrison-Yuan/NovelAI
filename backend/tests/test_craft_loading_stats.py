"""工艺料装载**读数**的判据（`docs/harness-alignment.md` §E6 第二刀·补）。

第二刀把「本轮读没读写作规则」变成了能当场说出来的一句话，但刻意没做另一半：**没人统计它**。
于是 27.3% 这个数只存在于一次性探针里 —— 而这一刀唯一要回答的问题恰好是"那条提醒有没有
把它抬起来"。本模块把探针变成可重算的投影，判据编号续 §E6 的 T 序列（第一刀 T1–T10、
第二刀 T11–T21，本补 **T22–T33**）。

钉的东西分三类：
· **口径**（折叠对不对、分母是谁、射程不同的两种动笔不许混进一个百分比）；
· **诚实**（没样本不许说成 0%、尾部被裁只算下界、读不出的那一块要申报）；
· **只有一个家**（工具名单与前缀必须引用产地，事件流目录不许自己拼，配对不许重做）。
"""

import ast
import json
from pathlib import Path

from app.langgraph_agent.transcript import ToolNode
from app.services.analytics.craft_loading import (
    OUTCOMES,
    REASSESS_BELOW,
    any_craft_rate,
    compute_craft_loading,
    craft_catalog,
    craft_loading_to_text,
    fold_turn,
    first_reminder_ts,
    never_read,
    outcome_totals,
    outcomes_by_tool,
    own_events,
    read_before_prose_rate,
    reads_by_file,
    reminder_response_rate,
    rules_rate,
    split_by_reminder,
    totals,
)
from app.services.chapter.chapter_proposal import PROPOSAL_MARKER
from app.services.craft.loading import REMINDER_MARK

APP = Path(__file__).resolve().parents[1] / "app"
MODULE_SOURCE = APP / "services" / "analytics" / "craft_loading.py"
SCRIPT = APP.parent / "scripts" / "report_craft_loading.py"

RULES = "rules/rhythm_control.json"
REFS = "refs/hooks-chapter.md"
CHAPTER = "chapters/chapter_00001_开局.md"
LANDED = "✅ 已编辑 chapters/chapter_00001_开局.md（3 处改动）"
PENDING = f"{PROPOSAL_MARKER}：3 处改动已提交待审"


def node(name, args=None, *, state="ok", result="", truncated=False, call_id="c", turn=1):
    """造一个折叠后的工具节点（字段清单见 `transcript.ToolNode`）。"""
    return ToolNode(
        node_id=f"tool:{call_id}", call_id=call_id, name=name, turn=turn, step=1,
        kind="edit", headline="", args=args or {}, state=state, started_ts="",
        result=result or None, result_truncated=truncated,
    )


def fold(nodes, **kw):
    return fold_turn("sess_a", 1, nodes, **kw)


# ═══════════════════ T22｜折叠本身：读料与读正文、动笔前与动笔后 ═══════════════════


def test_a_read_before_the_first_prose_write_counts_as_loading():
    """读了 rules 再动笔 = 装载上了；顺序反过来就不算"之前"（但"本轮读过"那一档仍算）。"""
    before = fold([node("read_file", {"file_path": RULES}),
                   node("write_file", {"file_path": CHAPTER}, result=LANDED)])
    assert before.prose_events == (("write_file", "landed"),)
    assert before.reads_before_first_prose == (RULES,)

    after = fold([node("write_file", {"file_path": CHAPTER}, result=LANDED),
                  node("read_file", {"file_path": RULES})])
    assert after.reads_before_first_prose == (), "晚读被算成了动笔前就读 —— 严格档就废了"
    assert after.craft_reads == (RULES,), "宽松档丢了本轮读过的记录"


def test_reading_the_chapter_itself_is_not_reading_the_craft_knowledge():
    """读自己的正文不算读料（它与 `test_craft_loading_reminder.py` T11 同一条，
    但钉的是读数这一侧：分子被污染，率会一路虚高到没人发现）。"""
    t = fold([node("read_file", {"file_path": CHAPTER}),
              node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    assert t.craft_reads == ()
    assert t.prose_events == (("edit_file", "landed"),)


# ═══════════ T23｜`create_chapter` 没有 file_path，但它就是动笔（盲区） ═══════════


def test_create_chapter_counts_as_prose_even_though_it_takes_no_path():
    """按入参判"动没动正文"会整个漏掉建章 —— 它的路径是发号之后**回**给你的。

    这条钉的是探针当初踩过的口径：那份只按 `args.file_path` 判的读数恰好没被真实数据
    打中（那 12 次建章都落在已经有正文写入的轮次里），所以盲区是运气没踩到，不是不存在。
    """
    t = fold([node("create_chapter", {"title": "开局", "content": "正文"})])
    assert t.prose_events, "建章没被算成动笔 —— 分母漏了一整类"
    assert t.prose_events[0][0] == "create_chapter"


# ═══════════════ T24｜下落按工具摊开：闸门射程内与射程外不许混算 ═══════════════


def test_the_gate_receipt_is_pending_and_a_new_chapter_never_is():
    """待审的判据用运行层那个字符串契约（`PROPOSAL_MARKER`），不另发明一套说法。"""
    gated = fold([node("edit_file", {"file_path": CHAPTER}, result=PENDING)])
    fresh = fold([node("create_chapter", {"title": "新章"}, result="✅ 已新建第 9 章")])
    assert gated.prose_events == (("edit_file", "pending"),)
    assert fresh.prose_events == (("create_chapter", "landed"),)

    both = outcome_totals([gated, fresh])
    assert both["pending"] == 1 and both["landed"] == 1
    assert set(both) == set(OUTCOMES), "四种下落必须恒在 —— 缺格与零会被读成同一件事"

    per_tool = outcomes_by_tool([gated, fresh])
    assert per_tool["create_chapter"].get("pending", 0) == 0, (
        "建章和改章混在一个分母里算待审率，那个百分比没有一句真话可说"
    )


def test_a_call_with_no_receipt_is_not_silently_landed():
    """崩溃/未收尾的那次调用照样算动笔，但下落是 unknown，不许被算进"落盘"。"""
    t = fold([node("write_file", {"file_path": CHAPTER}, state="running")])
    assert t.prose_events == (("write_file", "unknown"),)
    assert outcome_totals([t])["landed"] == 0


# ═══════════════ T25｜没数据不是 0%：三档率与疗效的分母为 0 时是 None ═══════════════


def test_rates_are_none_when_there_is_no_prose_turn():
    """一本书还没动过笔 ⇒ "读料率 0%"是一句假话（它说的是"从没读"，而事实是"从没写"）。"""
    turns = [fold([node("read_file", {"file_path": RULES})])]
    for fn in (rules_rate, any_craft_rate, read_before_prose_rate, reminder_response_rate):
        assert fn(turns) is None, f"{fn.__name__} 把没有样本折成了数"
    assert totals(turns)["prose_turns"] == 0


def test_rates_do_not_double_count_turns_or_mix_in_non_prose_turns():
    """分母是**动笔的轮次**：查资料没写作的轮次进分母，率会被稀释成看不出问题的数。"""
    wrote_read = fold([node("read_file", {"file_path": RULES}),
                       node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    wrote_blank = fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    only_read = fold([node("read_file", {"file_path": RULES})])
    turns = [wrote_read, wrote_blank, only_read]
    assert rules_rate(turns) == 0.5, "分母该是 2 个动笔轮次（读过一份 = 1），不是 3"
    assert totals(turns)["turns"] == 3, "全部轮次仍要能报出来，否则上面那个 2 无法解释"


# ══════════════════ T26｜疗效：提醒之后本轮有没有真的补读 ══════════════════


def test_reminder_response_counts_only_a_read_that_came_after_it():
    """先读后写、或提醒之后再读，两种形状要分得开 —— 疗效测的是"那句话起作用了没有"。"""
    reminded_then_read = fold([
        node("edit_file", {"file_path": CHAPTER}, result=LANDED + "\n   ⚠️ " + REMINDER_MARK,
             call_id="c1"),
        node("read_file", {"file_path": RULES}, call_id="c2"),
        node("edit_file", {"file_path": CHAPTER}, result=LANDED, call_id="c3"),
    ])
    reminded_and_ignored = fold([
        node("edit_file", {"file_path": CHAPTER}, result=LANDED + "\n   ⚠️ " + REMINDER_MARK),
    ])
    assert reminded_then_read.reminded and reminded_then_read.read_rules_after_reminder
    assert reminded_and_ignored.reminded and not reminded_and_ignored.read_rules_after_reminder
    assert reminder_response_rate([reminded_then_read, reminded_and_ignored]) == 0.5
    assert reminder_response_rate([reminded_and_ignored]) == 0.0, (
        "提醒一次都没被理会时该说 0%（这是有样本的零），与没样本的 None 是两件事"
    )


def test_the_reminder_line_itself_is_not_counted_as_a_read():
    """提醒那句话挂在写章回执里。它不是 `read_file` —— 把它数进分子，
    这条读数就自证有效了（探针最容易犯的正是这种"把自己的输出当成用户的输入"）。"""
    t = fold([node("edit_file", {"file_path": CHAPTER},
                  result=LANDED + "\n   ⚠️ " + REMINDER_MARK + "（`rules/…`）")])
    assert t.craft_reads == ()
    assert t.reminded and not t.read_rules_after_reminder


# ══════════════════ T27｜尾部被裁 ⇒ 提醒次数只算下界 ══════════════════


def test_a_truncated_tail_is_declared_instead_of_guessed():
    """投影里 `result` 只留 600 字（事件流存 4000），而那句话挂在尾部 ——
    裁掉的尾部没看见标记时，宁可报"至少这么多次"，也不猜"它大概在那儿"。"""
    t = fold([node("edit_file", {"file_path": CHAPTER}, result="✅ 已编辑…", truncated=True)])
    assert t.reminder_mark_maybe_lost and not t.reminded
    stats = compute_craft_loading(None)
    text = craft_loading_to_text(
        stats.__class__(turns=(t,), catalog=("rules/a.json",))
    )
    assert "下界" in text, "申报丢了：读的人会把下界当成准确次数"


# ══════════════════ T28｜分叉复制的前缀必须剔掉（血缘头，不猜签名） ══════════════════


def _seeded(session_id, boundary, events):
    head = {"seq": 0, "ts": "", "type": "session/created",
            "data": {"session_id": session_id, "parent_session": "sess_p",
                     "boundary_seq": boundary, "seed_length": 1, "delegation_depth": 1}}
    return [head] + events


def test_a_fork_does_not_count_the_inherited_history_twice():
    """父本历史是**逐字复制**的（保留原 seq），所以剔法用 `boundary_seq` 而不是内容签名。"""
    parent = [{"seq": 1, "ts": "", "type": "turn/start", "data": {"turn": 1}},
              {"seq": 2, "ts": "", "type": "tool/call",
               "data": {"name": "edit_file", "turn": 1, "call_id": "c",
                        "arguments": {"file_path": CHAPTER}}}]
    child = _seeded("sess_c", 2, [dict(e) for e in parent] + [
        {"seq": 3, "ts": "", "type": "turn/start", "data": {"turn": 2}},
    ])
    assert own_events("sess_p", parent)[1] == 0
    kept, cut = own_events("sess_c", child)
    assert cut == 2, "复制来的两条事件没剔掉 —— 同一轮被数了两遍"
    assert [e["seq"] for e in kept] == [0, 3], (
        "血缘头说的是「我是一次分叉」，属于这条会话自己，不该被当成复制品剔掉"
    )

    legacy = [e for e in parent]           # 旧文件没有血缘头：那不是"复制来的"，全留
    assert own_events("sess_old", legacy) == (legacy, 0)


def test_no_reminder_means_no_after_period():
    """一条提醒都没有 ⇒ 只能有一份基线，不许凭空切出一个「上线后」的样本冒充疗效。"""
    turns = [fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)])]
    assert first_reminder_ts(turns) == ""
    assert split_by_reminder(turns) == (turns, [])


# ══════════════════ T29｜端到端：真读盘、真折叠、真去重 ══════════════════


def _write_session(events_dir: Path, name: str, events) -> None:
    events_dir.mkdir(parents=True, exist_ok=True)
    with (events_dir / f"{name}.jsonl").open("w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def _tool_event(etype, name, args, result, seq, *, success=True, call_id="c"):
    data = {"name": name, "turn": 1, "step": 1, "call_id": call_id, "arguments": args}
    if etype == "tool/result":
        data = {"name": name, "turn": 1, "step": 1, "call_id": call_id,
                "success": success, "result": result, "truncated": False}
    return {"seq": seq, "ts": f"2026-10-27T10:0{seq}:00", "type": etype, "data": data}


def test_the_projection_reads_a_real_work_and_dedups_by_lineage(tmp_path):
    """两条会话：子把父那轮逐字复制了一份 ⇒ 动笔轮次必须是 1，不是 2。"""
    book = tmp_path / "书"
    events_dir = book / ".novelai" / "agent" / "events"
    parent = [
        {"seq": 1, "ts": "2026-10-27T10:01:00", "type": "turn/start", "data": {"turn": 1}},
        _tool_event("tool/call", "read_file", {"file_path": RULES}, "", 2, call_id="r"),
        _tool_event("tool/result", "read_file", {}, "（规则正文）", 3, call_id="r"),
        _tool_event("tool/call", "edit_file", {"file_path": CHAPTER}, "", 4),
        _tool_event("tool/result", "edit_file", {}, PENDING, 5),
    ]
    _write_session(events_dir, "sess_p", parent)
    _write_session(events_dir, "sess_c", _seeded("sess_c", 5, [dict(e) for e in parent]))

    stats = compute_craft_loading(book)
    t = totals(stats.turns)
    assert t["prose_turns"] == 1, "分叉复制的那一轮被数了两遍"
    assert rules_rate(stats.turns) == 1.0
    assert stats.seed_events_skipped == 5
    assert outcome_totals(stats.turns)["pending"] == 1


def test_the_catalog_is_the_disk_listing_not_a_hand_written_number():
    """"从未被读 10/16" 那个分母来自 `REFS_DIRS` 的盘上清单。
    手写一个 16 进去，加一份料那天这条读数就开始说谎。"""
    catalog = craft_catalog()
    assert len(catalog) == len(set(catalog)) > 0
    assert all(p.startswith(("refs/", "rules/")) for p in catalog)
    assert never_read([], catalog) == catalog, "一次都没读过 ⇒ 全都该点名为没读过"
    read = fold([node("read_file", {"file_path": RULES}),
                 node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    assert never_read([read], (RULES, REFS)) == (REFS,)
    assert reads_by_file([read, read])[RULES] == 2, "每份料的次数按**次**计，不是一轮一次"


# ═════════════ 名单、目录、配对：都只许有一个家（AST 封条） ═════════════


def _string_constants(tree):
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
            and isinstance(n.value, str)}


def test_the_prose_tool_roster_is_referenced_not_recopied():
    """动笔工具名单的唯一产地是 `agent_node.CHAPTER_WRITE_TOOLS`。
    重抄一份就是第二个家：加一个写章工具时，读数会安静地漏掉它（`trajectory()` 记过同一课）。"""
    src = MODULE_SOURCE.read_text(encoding="utf-8")
    assert "CHAPTER_WRITE_TOOLS" in src, "名单必须引用产地，不是自己列一份"
    tree = ast.parse(src)
    for el in (ast.Tuple, ast.List, ast.Set):
        for node_ in ast.walk(tree):
            if isinstance(node_, el):
                vals = {e.value for e in node_.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                bad = {"write_file", "edit_file", "create_chapter", "read_file"}
                assert len(vals & bad) < 2, (
                    f"本模块自己摊了一份工具名单 {sorted(vals & bad)} —— 引用 CHAPTER_WRITE_TOOLS"
                )


def test_the_events_directory_is_not_spelled_out_again():
    """跨会话读事件流复用 `decisions.session_events`：那个目录在仓里已被四处各拼一遍，
    统计层再拼一次就是第五处 —— 目录口径一改，五处里必有一处漏。

    ⚠️ 认的是 **AST 上的调用名与字符串常量**，不是源码文本：本文件的 docstring 里就写着
    "不走 `open_session_event_log`"这种事故证词，按文本扫第一条就会抓到它自己
    （§E6 第一刀那条封条犯过同一个错，处置也是升尺子层级而不是放宽判据）。
    """
    tree = ast.parse(MODULE_SOURCE.read_text(encoding="utf-8"))
    called = {
        n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        for n in ast.walk(tree) if isinstance(n, ast.Call)
    }
    assert "session_events" in called, "没复用那唯一的一处读取（自己拼了目录）"
    assert "open_session_event_log" not in called, (
        "统计层不许走那个会做崩溃修复的入口（它会往事实源补写合成事件）"
    )
    assert not ({"agent/events", "agent", "events"} & _string_constants(tree)), (
        "本模块把事件流目录拼了一遍"
    )


def test_the_stats_never_leave_anything_on_disk(tmp_path):
    """只读层最后的验收不是"源码里找不到写的动作"，而是盘上什么都没多。"""
    book = tmp_path / "书"
    _write_session(book / ".novelai" / "agent" / "events", "sess_p", [
        {"seq": 1, "ts": "", "type": "turn/start", "data": {"turn": 1}},
        _tool_event("tool/call", "write_file", {"file_path": CHAPTER}, "", 2),
        _tool_event("tool/result", "write_file", {}, LANDED, 3),
    ])
    before = sorted(str(p.relative_to(book)) for p in book.rglob("*"))
    compute_craft_loading(book)
    assert sorted(str(p.relative_to(book)) for p in book.rglob("*")) == before

    untouched = tmp_path / "还没开写"
    untouched.mkdir()
    compute_craft_loading(untouched)
    assert list(untouched.rglob("*")) == [], "看一眼统计，作者的地基里多出一个目录"


# ═══════════════════ T33｜这份读数真的有下家（脚本那扇门） ═══════════════════


def _readout():
    import importlib.util

    spec = importlib.util.spec_from_file_location("report_craft_loading", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_readout_actually_runs_and_says_so_when_there_is_no_sample(tmp_path, capsys):
    """读数没有下家 = §6.11 诊断过的那个病再犯一遍。这条测的是那扇门打得开。"""
    module = _readout()
    book = tmp_path / "书"
    _write_session(book / ".novelai" / "agent" / "events", "sess_p", [
        {"seq": 1, "ts": "2026-10-27T10:01:00", "type": "turn/start", "data": {"turn": 1}},
        _tool_event("tool/call", "edit_file", {"file_path": CHAPTER}, "", 2),
        _tool_event("tool/result", "edit_file", {}, PENDING, 3),
    ])

    assert module.main([str(book)]) == 0
    out = capsys.readouterr().out
    assert "工艺料装载读数" in out and "从未被读" in out
    assert "一次都没真的出现过" in out, (
        "提醒一次都没触发时文案必须自己说出来 —— 否则读的人会把它当成「上线了有效」"
    )
    remedy = next(ln for ln in out.splitlines() if ln.startswith("疗效"))
    assert "= —" in remedy and "0.0%" not in remedy, (
        "分母是 0 时那条必须印成「—」：把「没有样本」写成 0% 就是在报疗效"
    )

    assert module.main([str(tmp_path / "没有这部作品")]) == 2
    assert module.main([str(book), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) >= {"turns", "catalog", "seed_events_skipped", "unreadable"}
    assert set(payload["derived"]) >= {"rules_rate", "outcomes_by_tool", "reminder_response_rate"}
    assert payload["derived"]["reassess_eligible"] is False, (
        "那本书里提醒一次都没出现过 —— 不许把自己判成'有上线后的样本'"
    )


# ═══════════ T43｜那条「上线后 < 50% 再谈由代码替它读」的门槛：分母只许是上线后（N31） ═══════════


def test_the_reevaluation_gate_has_a_denominator_and_refuses_a_baseline():
    """§E6 第二刀留了一句「若这刀**上线后**读规则率仍 < 50%，再谈'由代码替它读'」。
    它当时只是文档里的一句话 —— 危险不在那个阈值，在**它的分母没有产地**。

    实测基线 `rules_rate` 是 22.7%（5/22 轮），看着已经低于 50% 了，可那**全是提醒出现之前**
    的行为：上线后的样本是 0 轮。拿基线去触发那条决策，等于把没验证过的疗效当成已知结论 ——
    与「拿愿望当结论」是同一个错的镜像面（登记 `ARCHITECTURE.md` N31）。
    ⇒ 门槛的下家做成读数的一行：**没样本时当场说"不具备评估资格"**，并当句写清基线不许触发。
    """
    stats = compute_craft_loading(None)
    one = fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    text = craft_loading_to_text(stats.__class__(turns=(one,), catalog=("rules/a.json",)))
    gate = next(ln for ln in text.splitlines() if ln.startswith("重新评估门槛"))
    assert "不具备评估资格" in gate and "上线后样本 0 轮" in gate
    assert "不许拿来触发" in gate, "基线那个数必须当句说清它不算触发条件"
    assert f"< {REASSESS_BELOW:.0%}" in gate, "阈值本身要印出来，否则读的人无从复核这条门槛"


def test_the_gate_fires_once_there_is_a_sample(tmp_path):
    """反向半条：有了上线后的样本，门槛就得给**结论**（达 / 未达），
    不能一直躲在"不具备评估资格"里 —— 那等于这条门槛从来没在工作。"""
    book = tmp_path / "提醒真的出现过的那本书"
    _write_session(book / ".novelai" / "agent" / "events", "sess_p", [
        {"seq": 1, "ts": "2026-10-28T10:01:00", "type": "turn/start", "data": {"turn": 1}},
        _tool_event("tool/call", "edit_file", {"file_path": CHAPTER}, "", 2),
        _tool_event("tool/result", "edit_file", {},
                    LANDED + "\n   ⚠️ " + REMINDER_MARK, 3),
        {"seq": 4, "ts": "2026-10-28T10:05:00", "type": "turn/start", "data": {"turn": 2}},
        _tool_event("tool/call", "edit_file", {"file_path": CHAPTER}, "", 5, call_id="c2"),
        _tool_event("tool/result", "edit_file", {},
                    LANDED + "\n   ⚠️ " + REMINDER_MARK, 6, call_id="c2"),
    ])
    text = craft_loading_to_text(compute_craft_loading(book))
    assert "提醒上线后" in text and "提醒上线前" in text, "切不出这两段，就没有'上线后'的样本可言"
    gate = next(ln for ln in text.splitlines() if ln.startswith("重新评估门槛"))
    assert "不具备评估资格" not in gate and "已达条件" in gate, (
        f"上线后 0% 却被判成没资格：{gate}"
    )
