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
    MIRROR_TIERS,
    MIRROR_TIERS_USED,
    OUTCOMES,
    REASSESS_BELOW,
    CraftLoading,
    any_craft_rate,
    compute_craft_loading,
    craft_catalog,
    craft_loading_to_text,
    fold_turn,
    first_reminder_ts,
    inspect_tools,
    mirror_calls,
    mirror_rate,
    mirrors_seen,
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
    unclassified_tools,
)
from app.services.craft.loading import REMINDER_MARK

APP = Path(__file__).resolve().parents[1] / "app"
MODULE_SOURCE = APP / "services" / "analytics" / "craft_loading.py"
SCRIPT = APP.parent / "scripts" / "report_craft_loading.py"

RULES = "rules/rhythm_control.json"
REFS = "refs/hooks-chapter.md"
CHAPTER = "chapters/chapter_00001_开局.md"
LANDED = "✅ 已编辑 chapters/chapter_00001_开局.md（3 处改动）"
#: 2026-11-10 语义翻面**之前**那条"被审阅闸门扣住"的回执长什么样。这里写死字面量而不是
#: import `chapter_proposal.PROPOSAL_MARKER`：那个常量现在零生产者、只剩历史意义，
#: 读数层的判据一旦从它取形状，常量被删那天这条判据就跟着一起消失。
LEGACY_GATED_RECEIPT = "📝 提案待审：3 处改动已提交待审"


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


# ═══════════ T24｜下落按工具摊开：改已有章与建新章不许混算（下落只剩落盘一档） ═══════════


def test_a_successful_write_always_folds_to_landed_and_pending_is_a_dead_bucket():
    """2026-11-10 语义翻面之后，`pending` 那一档**再没有生产者**：回执 `ok` 的写正文一律落盘。

    前身这一条钉的是"闸门射程内（改已有章）与射程外（建新章）不许混算待审率"——
    那个 90% 的读数正是混算出来的假账。翻面之后"停在待审"这一档没了，但**分档的理由一个字没变**：
    `create_chapter` 建新章根本没有"改前的那一版"，它不进改动账本（见 `test_auto_landing.py`），
    和"改已有章"混在一个分母里，那个百分比仍然没有一句真话可说。所以这里改钉两件事：

    · 下落只剩 `landed` 一档（连**旧语义那条闸门回执的原文**今天也一律折成 landed ——
      口径跨这条界不可比，模块头那条申报说的就是这件事，这里让它可复核）；
    · `pending` 那一格**恒在但恒 0**：缺格与零在 JSON 里必须分得开（`OUTCOMES` 上那句）。
    """
    landed = fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    legacy = fold([node("edit_file", {"file_path": CHAPTER}, result=LEGACY_GATED_RECEIPT)])
    fresh = fold([node("create_chapter", {"title": "新章"}, result="✅ 已新建第 9 章")])
    assert landed.prose_events == (("edit_file", "landed"),)
    assert legacy.prose_events == (("edit_file", "landed"),), (
        "旧那条「闸门扣住」的回执今天读作已落盘 —— 这是口径翻面的代价，必须如实折，"
        "不许为它留一条只会数出 0 的死分支（留着的判据没人再喂，就成了假账的产地）"
    )
    assert fresh.prose_events == (("create_chapter", "landed"),)

    both = outcome_totals([landed, fresh])
    assert both["pending"] == 0 and both["landed"] == 2
    assert set(both) == set(OUTCOMES), "四种下落必须恒在 —— 缺格与零会被读成同一件事"

    per_tool = outcomes_by_tool([landed, fresh])
    assert set(per_tool) == {"edit_file", "create_chapter"}, (
        "建章和改章仍是两种射程不同的动笔，摊到工具上才谈得上对上账"
    )
    assert per_tool["create_chapter"].get("pending", 0) == 0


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
        _tool_event("tool/result", "edit_file", {}, LANDED, 5),
    ]
    _write_session(events_dir, "sess_p", parent)
    _write_session(events_dir, "sess_c", _seeded("sess_c", 5, [dict(e) for e in parent]))

    stats = compute_craft_loading(book)
    t = totals(stats.turns)
    assert t["prose_turns"] == 1, "分叉复制的那一轮被数了两遍"
    assert rules_rate(stats.turns) == 1.0
    assert stats.seed_events_skipped == 5
    # 翻面之后真读盘这一侧也只剩 `landed` 一档；`pending` 恒在但恒 0（不是缺格）
    assert outcome_totals(stats.turns)["landed"] == 1
    assert outcome_totals(stats.turns)["pending"] == 0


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
    before = sorted(p.relative_to(book).as_posix() for p in book.rglob("*"))
    compute_craft_loading(book)
    assert sorted(p.relative_to(book).as_posix() for p in book.rglob("*")) == before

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
        _tool_event("tool/result", "edit_file", {}, LANDED, 3),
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


# ═══════ T44｜镜子的名单有产地：分档的并集必须等于注册表里的 inspect 全集 ═══════


def _load_tools():
    from app.tools.loader import auto_load_tools

    auto_load_tools()


def test_the_mirror_tiers_cover_exactly_what_the_registry_calls_inspect():
    """`MIRROR_TIERS` 不许是一份手抄清单。它的**定义**是"把注册表的 inspect 全集分档"，
    所以判据只能是"并集 == 全集"：多写一个不存在的名字（我上一轮就这么把
    `consistency_check` 说成存在的镜子）、或者新加一个 inspect 工具没归档，都得当场红。

    没归档的后果不是报错而是**静默漏数**：调用照样折进原料，却没有任何一档数它，
    于是镜子率偏低而无人知晓 —— 那与 §E6 第三刀·第一口那两处悬空引用是同一族。
    """
    _load_tools()
    roster = inspect_tools()
    assert roster, "注册表没装载 ⇒ 这条判据失去意义，宁可红也不要空转通过"
    covered = {nm for names in MIRROR_TIERS.values() for nm in names}
    assert covered == set(roster), (
        f"分档与产地已分叉：分档里多 {sorted(covered - set(roster))}、"
        f"漏 {sorted(set(roster) - covered)}"
    )
    assert sum(len(v) for v in MIRROR_TIERS.values()) == len(covered), "同一工具不许被两档重复数"
    assert set(MIRROR_TIERS_USED) <= set(MIRROR_TIERS), "写错档名不会报错，只会静默少算一档"
    assert unclassified_tools(roster) == ()


def test_a_new_inspect_tool_is_reported_as_unclassified_at_read_time():
    """判据只护住仓库里跑得过的路径；真实作品上多出一个没归档的工具时，
    读数必须**当场承认自己是漏的**，而不是安静地少算。"""
    assert unclassified_tools(("deslop_chapter", "brand_new_mirror")) == ("brand_new_mirror",)
    stats = CraftLoading(
        turns=(fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)]),),
        mirror_roster=("deslop_chapter", "brand_new_mirror"),
    )
    text = craft_loading_to_text(stats)
    loose = next(ln for ln in text.splitlines() if "没归档" in ln)
    assert "brand_new_mirror" in loose and "是漏的" in loose


# ═════════════ T45｜只有回执 ok 才算照过镜子；分母是动笔轮次 ═════════════


def test_a_mirror_that_errored_evaluated_nothing():
    """一次报错的 `analyze_structure` 什么也没评估 —— 它连数据都没拿到（description 里
    就写着"目标章节没有 L1 时它直接报错"）。把它算成"评估过了"，这条读数就替它自己造假，
    而"我检查过了"正是这条读数要核对的那句话。"""
    bad = fold(
        [node("analyze_structure", {}, state="error", result="❌ 目标章节缺少 L1"),
         node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
        inspect_names=("analyze_structure",))
    lost = fold(
        [node("analyze_structure", {}, state="lost"),
         node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
        inspect_names=("analyze_structure",))
    good = fold(
        [node("analyze_structure", {}, result="节奏地图：冲突密度…"),
         node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
        inspect_names=("analyze_structure",))

    assert mirrors_seen(bad, "书级镜子") is False
    assert mirrors_seen(lost, "书级镜子") is False
    assert mirrors_seen(good, "书级镜子")
    assert mirror_rate([bad], "书级镜子") == 0.0, "报错的调用不许冒充分子，也不许让分母消失"
    assert mirror_rate([good], "书级镜子") == 1.0
    assert mirror_calls([bad, lost, good])["analyze_structure"] == {
        "error": 1, "lost": 1, "ok": 1}, "三种下落要能分开，否则下一步动作无法决定"


def test_a_never_called_mirror_still_occupies_a_slot():
    """`--json` 里"这个键不见了"不许是"它从没被调过"的表示法 —— 那与"名单里根本没这个工具"
    在消费方眼里会长成同一个形状（`outcome_totals` 四个键恒在是同一条纪律）。"""
    calls = mirror_calls([], ("deslop_chapter", "analyze_structure"))
    assert set(calls) == {"deslop_chapter", "analyze_structure"}
    assert calls["analyze_structure"] == {}
    assert sum(calls["analyze_structure"].values()) == 0

    text = craft_loading_to_text(CraftLoading(
        turns=(fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
                    inspect_names=("deslop_chapter",)),),
        mirror_roster=("deslop_chapter", "analyze_structure"),
    ))
    book_line = next(ln for ln in text.splitlines() if ln.startswith("  书级镜子"))
    assert "analyze_structure 从没调过" in book_line, "文案侧这句话也要说出来，不靠缺项暗示"
    assert "deslop_chapter 从没调过" in next(
        ln for ln in text.splitlines() if ln.startswith("  稿级镜子"))


def test_the_mirror_rate_denominator_is_prose_turns_only():
    """查资料的轮次不该进分母（本模块第一条口径）。一轮只读不写，镜子率必须报 `None`。"""
    only_reading = fold(
        [node("deslop_chapter", {"chapter_path": CHAPTER}, result="AI 味 3 处"),
         node("read_file", {"file_path": RULES})],
        inspect_names=("deslop_chapter",))
    assert not only_reading.prose_events
    assert mirror_rate([only_reading], "稿级镜子") is None, "分母为 0 ⇒ 没数据，不是 0%"
    assert mirror_calls([only_reading])["deslop_chapter"]["ok"] == 1, "次数照数，只是不进率"


def test_a_mirror_called_in_another_turn_is_not_this_turns_self_check():
    """跨轮不算：这一轮写完没自查、下一轮才补一个 `deslop_chapter`，
    分子记在后一轮 —— 同轮才是"这份稿子写完就被照过"。"""
    wrote = fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
                 inspect_names=("deslop_chapter",))
    checked = fold([node("deslop_chapter", {"chapter_path": CHAPTER}, result="AI 味 3 处"),
                    node("edit_file", {"file_path": CHAPTER}, result=LANDED)],
                   inspect_names=("deslop_chapter",))
    assert mirror_rate([wrote, checked], "稿级镜子") == 0.5


# ══════════ T46｜名单拉不到 ⇒ 镜子那一格拒绝读数（不许与"一个没调过"混淆） ══════════


def test_the_mirror_section_refuses_to_speak_without_a_roster():
    """注册表没装载时 `inspect_tools()` 返回空 —— 那是"拉不到有几个"，不是"一个都没有"。
    两者在文案里必须长成**不同的一句话**，否则脚本少一步装载就会静默产出一张假表
    （而假表最像真话的样子就是一个整整齐齐的 0）。"""
    one = fold([node("edit_file", {"file_path": CHAPTER}, result=LANDED)])
    text = craft_loading_to_text(CraftLoading(turns=(one,)))
    line = next(ln for ln in text.splitlines() if ln.startswith("镜子"))
    assert "无从谈起" in line and "没拉到" in line
    assert "= 0.0%" not in line and "0/" not in line, "拉不到名单时不许给出任何率"

    loaded = craft_loading_to_text(CraftLoading(turns=(one,), mirror_roster=("deslop_chapter",)))
    loaded_line = next(ln for ln in loaded.splitlines() if ln.startswith("镜子"))
    assert "无从谈起" not in loaded_line, "名单在场时这一格必须真的读数"
    assert any(ln.startswith("  稿级镜子") for ln in loaded.splitlines()), (
        "读数不能只报一句'名单在场'，那一档的率必须真的打出来"
    )


# ══════════════ T47｜端到端：镜子的"造料 / 回看"是两个事实，分开报 ══════════════


def test_the_readout_separates_making_the_material_from_looking_at_it(tmp_path):
    """真实作品上的形状：`extract_chapter_l1` 被调 35 次（造料），
    `analyze_structure` 0 次（回看整本书）。合起来说"索引都建好了所以不缺分析"就是假话，
    所以这两件事必须在文案里分成两格，且**书级为 0 + 基建有数**时当场点出来。"""
    _load_tools()
    book = tmp_path / "造了料没人回看的书"
    events = [
        {"seq": 1, "ts": "2026-10-27T10:01:00", "type": "turn/start", "data": {"turn": 1}},
        _tool_event("tool/call", "extract_chapter_l1", {}, "", 2, call_id="x"),
        _tool_event("tool/result", "extract_chapter_l1", {}, "L1 已提取", 3, call_id="x"),
        _tool_event("tool/call", "deslop_chapter", {"chapter_path": CHAPTER}, "", 4, call_id="d"),
        _tool_event("tool/result", "deslop_chapter", {}, "AI 味 2 处", 5, call_id="d"),
        _tool_event("tool/call", "edit_file", {"file_path": CHAPTER}, "", 6),
        _tool_event("tool/result", "edit_file", {}, LANDED, 7),
    ]
    _write_session(book / ".novelai" / "agent" / "events", "sess_m", events)

    stats = compute_craft_loading(book)
    assert stats.mirror_roster, "名单没拉到就等于这条读数没落地"
    text = craft_loading_to_text(stats)
    assert "稿级镜子（算镜子）：同轮真照过 1/1 = 100.0%" in text
    assert "书级镜子（算镜子）：同轮真照过 0/1 = 0.0%" in text
    warn = next(ln for ln in text.splitlines() if "造料的调了" in ln)
    assert "回看整本书的一次都没有" in warn and "不许并成" in warn
