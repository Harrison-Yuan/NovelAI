"""工艺料装载提醒（`docs/harness-alignment.md` §E6 第二刀）的判据。

钉的是两句话，它们以前都只是话：

1. 能力正文里原来那句 **「[写作规则] 强制规则文件，创作/修改对应场景时 read_file 加载」**。
   实测（7 份会话事件流 / 去重后 274 次 `read_file`；最初那晚记成 9 份 / 348 次，
   分叉副本与子运行被当成了新会话 —— 订正见 `ARCHITECTURE.md` N28）：
   做了正文级写入的轮次里只有 **6 / 22 = 27.3%** 在本轮读过工艺料，而读过的那些轮
   **6/6 全是先读后写**。⇒ 病灶不在"读得太晚"，在"根本没想起来读"；而"强制"这个词
   在全仓**没有任何一处代码知道这一轮读没读过**。
2. `file_tools.py:382` 那句 **「两个目录为后端内置知识库（只读）」**。实测 `json_edit` 拦住了
   写这条通道（`json_edit_tool.py:55`），而 `write_file`/`edit_file` 走同一个
   `_resolve_safe_path`、写侧零拦截 ⇒ 一次工具调用就能改掉**所有作品共用**的写作规则。

⇒ 这一刀不新增存储、不新增事件类型，只做三件事：把"这一轮读没读"变成**从事件流现折**的
事实（不建第五份清单）、把它**当场说在写正文的回执尾部**（只尾追不前插）、让"只读"那句
在三个写盘点上共用同一句话并真的拦得住。
"""

import ast
import asyncio
import re
from pathlib import Path

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent import event_log as event_log_mod
from app.novel_services.data import story_state
from app.services.chapter.chapter_text import render
from app.services.craft.loading import (
    REMINDER_MARK,
    applicable_rules,
    chapter_range_matches,
    craft_reads_this_turn,
    load_reminder,
)
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools
from app.tools.atomic import json_edit_tool
from app.tools.atomic.file_tools import (
    REFS_DIRS,
    REFS_READONLY_REASON,
    _edit_file_fn,
    _write_file_fn,
)
from app.tools.atomic.json_edit_tool import _json_edit_fn

APP = Path(__file__).resolve().parents[1] / "app"
SOURCE = APP / "tools" / "atomic" / "file_tools.py"
CAPABILITY = APP / "prompt_registry" / "prompts" / "capabilities" / "chapter-dialogue.json"

BODY = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。\n\n雨一直下到天亮。"
ORIGINAL = render("开局", BODY)
REL1 = "chapters/chapter_00001_开局.md"


def call(coro):
    return asyncio.run(coro)


# ═════════════════ 造事件流的小零件（形状来自实测）═════════════════
# tool/call 的参数键是 `file_path`（不是 `path`）——探针在这里取错字段时把 348 次
# read_file 全读成空路径，差点把"没读过"当成事实。判据必须钉住这个形状。

def _turn(turn: int = 1) -> dict:
    return {"type": "turn/start", "data": {"turn": turn}}


def _read(path: str, turn: int = 1) -> dict:
    return {
        "type": "tool/call",
        "data": {"name": "read_file", "turn": turn, "arguments": {"file_path": path}},
    }


def _result(name: str, result: str, turn: int = 1) -> dict:
    return {"type": "tool/result", "data": {"name": name, "turn": turn, "result": result}}


# ═══════════════════════ T11｜折叠本身（续 §E6 第一刀的 T 编号） ═══════════════════════

def test_craft_reads_only_covers_this_turn():
    """本轮读了 refs/rules 才叫读过；上一轮读的不算。"""
    events = [
        _turn(1),
        _read("rules/rhythm_control.json", 1),
        _turn(2),
        _read("chapters/chapter_00001_开局.md", 2),
    ]
    assert craft_reads_this_turn(events) == [], "把上一轮读的规则算进了本轮 —— 提醒会静默"
    assert craft_reads_this_turn(events[:2]) == ["rules/rhythm_control.json"]


def test_a_read_of_a_chapter_is_not_a_read_of_the_craft_knowledge():
    """读正文不等于读规则。混了就等于这条判据从来没在工作。"""
    events = [_turn(1), _read("chapters/chapter_00002_坠舰.md", 1)]
    assert craft_reads_this_turn(events) == []


# ═══════════════════════ T12｜该提就提，且按章点名 ═══════════════════════

def test_reminder_names_the_rules_that_apply_to_this_chapter():
    """"这一章适用哪几份"来自盘上文件自己的 `activation.chapter_range`。

    那个字段此前全仓零读取方（`ARCHITECTURE.md` N6）。这里读它，是为了**不在代码里
    另抄一份"1-3 章"**——那会变成第二个产地，而两个产地必然有一个是过期的。
    """
    rules_dir = REFS_DIRS["rules"]
    opening = load_reminder([_turn(1)], rules_dir, 1, writing_chapter=True)
    later = load_reminder([_turn(1)], rules_dir, 6, writing_chapter=True)
    assert REMINDER_MARK in opening and REMINDER_MARK in later
    assert "golden_three_chapters" in opening, "第 1 章没被指到黄金三章，等于这条判据白接了字段"
    assert "golden_three_chapters" not in later, "第 6 章还提黄金三章 = 把 1-3 那份铁律推给全稿"
    assert "rhythm_control" in later and "show_dont_tell" in later


def test_chapter_range_parsing_does_not_guess():
    """读不懂的形状返回 None（调用方退回"适用于所有章"并当场 warning），不猜一个范围。"""
    assert chapter_range_matches("", 7) is True
    assert chapter_range_matches("1-3", 3) is True
    assert chapter_range_matches("1-3", 4) is False
    assert chapter_range_matches("第一章", 1) is None
    assert chapter_range_matches("9-3", 5) is None      # 倒写的区间也是读不懂
    assert applicable_rules(REFS_DIRS["rules"], None) == [
        "golden_three_chapters.json",
        "rhythm_control.json",
        "show_dont_tell.json",
    ], "没有章号时应当把三份都列出来，而不是替模型挑一份"


# ═══════════════════════ T13–T15｜三处必须闭嘴 ═══════════════════════

def test_silent_once_read_and_once_reminded():
    """读过就闭嘴；一轮也只提一次（第二处写入不再喊，免得变成 nag）。"""
    rules_dir = REFS_DIRS["rules"]
    assert load_reminder([_turn(1), _read("rules/rhythm_control.json")],
                         rules_dir, 6, writing_chapter=True) == ""
    reminded = [_turn(1), _result("write_file", f"✅ 已写入\n   ⚠️ {REMINDER_MARK}…")]
    assert load_reminder(reminded, rules_dir, 6, writing_chapter=True) == ""


def test_silent_when_not_writing_prose():
    """改 tracking/、world_bible/ 这些记账文件不提 —— 那不是动笔。"""
    assert load_reminder([_turn(1)], REFS_DIRS["rules"], None, writing_chapter=False) == ""


def test_silent_when_the_turn_cannot_be_bounded():
    """折不出轮次边界就**不说**，而不是当成"没读过"每次都喊。

    不在运行内（HTTP 直调、脚本）根本没有模型在听这句话；而把"读不出"静默补成一个
    肯定结论，正是本仓一直在清的那一类错（`services/analytics/decisions.py` 的同一纪律）。
    """
    assert load_reminder([], REFS_DIRS["rules"], 6, writing_chapter=True) == ""
    assert load_reminder([_read("chapters/x.md")], REFS_DIRS["rules"], 6,
                         writing_chapter=True) == ""


# ═══════════════════ T16｜四条出口都挂着，且只尾追不前插 ═══════════════════

EXITS = ["_review_gate", "_write_file_fn", "_apply_edit", "_create_chapter_fn"]

#: 闸门回执开头那个变量名（`chapter_proposal.PROPOSAL_MARKER`）。判"有没有被前插"用的
#: 就是这个形状 —— 它比抄一遍「📝 提案待审」稳：文案改了判据不会跟着变绿成假阳。
PROPOSAL_HEAD = "PROPOSAL_MARKER"


def _fn(name: str) -> ast.AST:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(
        f"{SOURCE.name} 里找不到 {name} —— 写正文的出口被改名或删掉了，"
        f"判据必须红，不许改成跳过"
    )


def test_every_prose_exit_carries_the_reminder():
    """四个出口一个都不能漏。

    尤其 `_review_gate`：实测闸门射程内 90 次章节写入有 81 次停在待审（§E5 的账），
    而它命中时是整体 `return gated`、成功回执那句根本不构造 ⇒ 提醒只挂成功回执，
    等于在**最常动笔的那条路上不说话**。
    """
    for name in EXITS:
        callees = {
            (n.func.id if isinstance(n.func, ast.Name)
             else getattr(n.func, "attr", ""))
            for n in ast.walk(_fn(name))
            if isinstance(n, ast.Call)
        }
        assert "_craft_loading_reminder" in callees, f"{name} 这条出口没挂提醒"


def test_the_gate_message_still_starts_with_the_marker():
    """`agent_node.py` 用 `startswith(PROPOSAL_MARKER)` 认闸门 ⇒ 只许尾部追加。

    认的是**表达式形状**而不是文案：`message = f"{PROPOSAL_MARKER}…" + 提醒()`。
    抄一遍「📝 提案待审」会随措辞失效，而这个形状一变（前插、或折进列表）就必然改判据行为。
    """
    gate = _fn("_review_gate")
    gated = [
        next(kw.value for kw in node.keywords if kw.arg == "message")
        for node in ast.walk(gate)
        if isinstance(node, ast.Call)
        and any(kw.arg == "message" for kw in node.keywords)
        and PROPOSAL_HEAD in ast.dump(node)
    ]
    assert gated, "找不到以 PROPOSAL_MARKER 起头的那条闸门回执"
    msg = gated[0]
    assert isinstance(msg, ast.BinOp), "提醒没有以拼接挂在尾部（前插会改写 startswith 那条判据）"
    assert isinstance(msg.left, ast.JoinedStr)
    assert PROPOSAL_HEAD in ast.dump(msg.left.values[0]), "闸门回执的开头被换掉了"
    tail = msg.right
    assert isinstance(tail, ast.Call) and getattr(tail.func, "id", "") == (
        "_craft_loading_reminder"
    ), f"挂在尾部的那一句不是提醒：{ast.dump(tail)[:80]}"


# ═══════════════════════ T17｜端到端真挂上 ═══════════════════════

@pytest.fixture
def book(tmp_path, monkeypatch):
    """一部真作品 + 一个假事件流（只给轮次边界，没读过任何规则）。"""
    root = tmp_path / "书"
    (root / "chapters").mkdir(parents=True)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: root)
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: ("sess_e6", 1))
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    call(api.save_chapter_content(
        api.SaveChapterRequest(chapter_id="chapter_00001", content=BODY)
    ))
    assert (root / REL1).read_text(encoding="utf-8") == ORIGINAL, "夹具坏了"

    events = [_turn(1)]

    class _Log:
        def tail_events(self):
            return list(events)

        def iter_events(self):  # 生产路径不该再用全量扫，留着只为让"改回去"会被判据抓到
            yield from events

    monkeypatch.setattr(event_log_mod, "get_current_event_log", lambda: _Log())
    return root, events


def test_a_real_chapter_write_without_reading_rules_says_so(book):
    """真跑一次 `write_file` 改已有章 ⇒ 提醒挂在回执**尾部**。

    这条不赌它走哪条出口（待审 or 直写，取决于这一章是不是 AI 建的、作者碰过没碰过）——
    四条出口都挂是 T16 用 AST 钉的事，这里只验真挂上了、且是尾追不是前插。
    """
    root, _ = book
    res = call(_write_file_fn(REL1, render("开局", "他推开门，走进雨里。\n\n新加的段落。\n\n风很大。"), "replace"))
    assert res.success, res.error
    assert REMINDER_MARK in res.message
    assert res.message.rstrip().endswith("那句话说的是你没有的东西。"), res.message[-160:]


def test_the_reminder_disappears_once_the_rules_are_read(book):
    """同一轮里读了规则，第二处写入就一个字的提醒都不带（稳态零开销）。"""
    root, events = book
    first = call(_write_file_fn(REL1, render("开局", "他推开门。\n\n第一段改。"), "replace"))
    assert REMINDER_MARK in first.message
    events.append(_read("rules/rhythm_control.json"))
    second = call(_write_file_fn(REL1, render("开局", "他推开门。\n\n第二段改。"), "replace"))
    assert REMINDER_MARK not in second.message, second.message[-120:]


def test_only_one_reminder_per_turn(book):
    """一次都没读 ⇒ 第二处写入也不再喊第二遍（折 tool/result 里那句标记，不另存状态）。"""
    _, events = book
    a = call(_write_file_fn(REL1, render("开局", "他推开门。\n\n甲。"), "replace"))
    assert REMINDER_MARK in a.message
    events.append(_result("write_file", a.message))
    b = call(_write_file_fn(REL1, render("开局", "他推开门。\n\n乙。"), "replace"))
    assert REMINDER_MARK not in b.message, "同一轮喊了两遍 = nag"


# ═══════════════ T18｜每份料自述的读取路径必须真解析得到 ═══════════════

_LOAD_LINE = re.compile(r"加载方式:\s*`read_file\(\"([^\"]+)\"\)`")


def test_every_reference_declares_a_path_that_the_channel_can_resolve():
    """12 份 refs 的 `> 加载方式:` 以前全写的是 `data/writing_references/xxx.md` ——
    那不是白名单通道，照它读只会得到"文件不存在"。

    判据不比对字符串：它把那句里的路径交给**真解析器** `_resolve_refs_path`，
    并要求落到的正是这份文件本身。这样以后通道再改名，这一条会替模型先撞上。
    """
    refs_dir = REFS_DIRS["refs"]
    files = sorted(refs_dir.glob("*.md"))
    assert len(files) == 12, (
        f"refs 的数量变了（{len(files)}），先确认这条判据的范围对不对 —— "
        f"12 这个数是 §E6 第三刀·第三口删掉 `show-dont-tell.md` 之后的账"
        f"（它与 `rules/show_dont_tell.json` 是一对双产地，作者定形：删 refs 那份，不并内容）"
    )
    for f in files:
        text = f.read_text(encoding="utf-8")
        m = _LOAD_LINE.search(text)
        assert m, f"{f.name} 没有一行能被认成「加载方式」—— 模型无从知道怎么取它"
        declared = m.group(1)
        resolved = file_tools._resolve_refs_path(declared)
        assert resolved == f.resolve(), (
            f"{f.name} 自述的加载路径 {declared!r} 解析到 {resolved}，"
            f"不是它自己 —— 照这句读会拿到「文件不存在」"
        )


# ═══════════════════ T19｜「只读」这句话现在拦得住 ═══════════════════

def test_writing_into_the_built_in_knowledge_base_is_refused(tmp_path, monkeypatch):
    """write_file / edit_file 都不许落到 refs/ 或 rules/ 里（后端知识库对所有作品共享）。"""
    root = tmp_path / "书2"
    (root / "chapters").mkdir(parents=True)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: root)

    for bad in ("rules/rhythm_control.json", "refs/hooks-chapter.md",
                "rules/brand_new_rule.json"):
        res = call(_write_file_fn(bad, "{}"))
        assert not res.success, f"{bad} 竟然写进去了 —— 安装目录被改了"
        assert res.error == REFS_READONLY_REASON, f"{bad} 的拒写理由不是那句共用的话"
        edit = call(_edit_file_fn(bad, "x", "y"))
        assert not edit.success and edit.error == REFS_READONLY_REASON

    assert not (REFS_DIRS["rules"] / "brand_new_rule.json").exists(), (
        "拒写判据落在 mkdir 之后 —— 安装目录里已经多出空文件/空目录了"
    )


def test_the_three_write_points_share_one_sentence():
    """三个写盘点用**同一句**话拒绝，不许一份目录里躺着两种措辞。"""
    tree = ast.parse(
        (APP / "tools" / "atomic" / "json_edit_tool.py").read_text(encoding="utf-8")
    )
    names = {
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name)
    } | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    assert "REFS_READONLY_REASON" in names, "json_edit 还在自己抄一句"
    src = (APP / "tools" / "atomic" / "json_edit_tool.py").read_text(encoding="utf-8")
    assert "工具只能读不能改" not in src.replace(REFS_READONLY_REASON, ""), (
        "json_edit 里残留了第二份措辞"
    )


def test_json_edit_still_refuses_to_write_the_knowledge_base(tmp_path, monkeypatch):
    """补一条真行为：`json_edit` 走的是同一句判据（它以前是唯一拦得住的那个）。"""
    root = tmp_path / "书3"
    (root / "chapters").mkdir(parents=True)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    monkeypatch.setattr(json_edit_tool, "_get_project_path", lambda: root)
    res = call(_json_edit_fn(
        operation="set", file_path="rules/rhythm_control.json",
        json_path="$.priority", value="1",
    ))
    assert not res.success and REFS_READONLY_REASON in (res.error or ""), res.error


# ═════════════ T20｜扫描必须有界（会话文件实测最大 12 MB）═════════════


def test_the_reminder_reads_the_tail_not_the_whole_log():
    """写正文每一次都要问一遍"这轮读没读过规则"。全量扫 = 代价随会话长度单调涨。

    认调用形状：`_craft_loading_reminder` 里必须用 `tail_events`，不许出现 `iter_events`。
    """
    fn = _fn("_craft_loading_reminder")
    attrs = {n.func.attr for n in ast.walk(fn) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute)}
    assert "tail_events" in attrs, "提醒改回了全量扫事件流"
    assert "iter_events" not in attrs, "写正文路径上不该有整条会话的读取"


def test_tail_events_is_bounded_and_drops_the_cut_first_line(tmp_path):
    """尾部窗口从半行开始时必须丢掉那一段，而不是把坏 JSON 递出去。"""
    from app.langgraph_agent.event_log import SessionEventLog

    path = tmp_path / "events.jsonl"
    log = SessionEventLog(path, "sess_t20")
    for i in range(3):
        log.append("tool/call", {"name": "read_file", "turn": i + 1,
                                 "arguments": {"file_path": f"chapters/c_{i}.md"}})
    whole = log.tail_events(max_bytes=10 ** 6)
    assert len(whole) == 3, "窗口够得着全文时，有界读取不该丢事件"
    # 窗口只给一半字节：必然从某条的中间切开 ⇒ 那一段要丢掉，且读回来的条数变少
    half = log.tail_events(max_bytes=path.stat().st_size // 2)
    assert half, "窗口够不到任何完整行 —— 有界读取本身失败了"
    assert all(e.get("type") == "tool/call" for e in half)
    assert len(half) < 3, f"窗口只有一半字节却读回了 {len(half)} 条"


def test_no_turn_boundary_inside_the_window_means_silence(tmp_path):
    """尾部窗口够不到轮次边界 ⇒ 说不出"本轮" ⇒ **不提**，不拿窗口里的历史冒充本轮。"""
    from app.langgraph_agent.event_log import SessionEventLog

    path = tmp_path / "events.jsonl"
    log = SessionEventLog(path, "sess_t20b")
    log.record_turn_start("开始")
    log.append("tool/call", {"name": "read_file", "arguments": {
        "file_path": "rules/rhythm_control.json"}})
    for i in range(200):
        log.append("tool/call", {"name": "read_file", "arguments": {
            "file_path": f"chapters/long_{i}_" + "x" * 200 + ".md"}})
    tiny = log.tail_events(max_bytes=900)
    assert tiny, "窗口读不到东西，先修有界读取"
    assert load_reminder(tiny, REFS_DIRS["rules"], 6, writing_chapter=True) == "", (
        "窗口里没有轮次边界时不该假装知道本轮读过什么"
    )


# ═══════════════════ T21｜无背书的宣称立墓碑 + 不拦 + 不新增存储 ═══════════════════

def test_the_unbacked_word_forced_is_gone_from_the_capability_body():
    """「强制规则文件」这句不许回来 —— 它曾经是零背书的一句话。"""
    body = CAPABILITY.read_text(encoding="utf-8")
    assert "强制规则文件" not in body
    assert "[写作规则]" in body
    assert "回执尾部" in body, "正文必须说出这一刀真的会提醒，否则它又是一句空话"
    assert "不拦你" in body, "正文不许把提醒说成拦截"


def test_the_reminder_text_does_not_claim_a_block():
    """文案与行为一致：不拦你，就不许在回执里说"必须/不许写/已拒绝"。"""
    text = load_reminder([_turn(1)], REFS_DIRS["rules"], 6, writing_chapter=True)
    for banned in ("必须", "不许写", "已拒绝", "无法写入", "禁止"):
        assert banned not in text, f"提醒里出现了「{banned}」—— 它就变成拦截了"
    assert "读不读由你定" in text


def test_no_new_store_or_event_type_was_introduced():
    """§E6 契约 7：为一份观察新开一张表就是第二份事实。这里连文件都没新增存储。"""
    src = (APP / "services" / "craft" / "loading.py").read_text(encoding="utf-8")
    for banned in ("open(", "mkdir", "StorageConfig", "note_nonchapter_write",
                   "append_notice"):
        assert banned not in src, f"loading.py 出现了 {banned} —— 它应当只是事件流的投影"


# ═════════ T42｜「按需」那句也得有产地：refs 族系统不数，就得说它不数（§E6 第三刀·E 条）═════════


def _rendered_system(delegated: bool) -> str:
    from app.prompt_registry.registry import get_prompt_registry

    return get_prompt_registry().render(
        "agent.system", {"core": {}}, extra_vars={"delegated": delegated}
    ).content


def _refs_section(text: str) -> str:
    start = text.index("[写作参考]")
    nxt = text.find("[写作规则]", start)
    return text[start:nxt] if nxt > 0 else text[start:]


def test_the_on_demand_family_says_the_system_does_not_count_it():
    """第二刀给 `[写作规则]` 那句「强制」装了产地，隔壁那句「按需 read_file」**一直是零背书**。

    它比"强制"更容易被信以为真，因为它听起来无害：盘上没有任何一处统计 refs 的装载
    （`load_reminder` 的触发条件只认 `rules/`，文案也只点 `rules/` 那三份），
    于是模型说「已按写作参考检查过」时，**没有任何一处能否证**。
    ⇒ 这一条钉的不是机制（E 条的机制欠账仍在，见 N31），而是**措辞不许暗示有一双眼睛在看**：
    读没读过 refs 只能是模型自己的自述，所以它得报出文件名让作者去核。

    ⚠️ 代价实测，而且这条代价值得记：**给"没人统计"这件事说句真话，比补上那个统计更贵** ——
    这三行进的是常驻前缀，两支各 **+138 字**（5677 → **5815**、4573 → **4711**）。
    """
    for delegated in (False, True):
        tag = "子 Agent 支" if delegated else "作者支"
        text = _rendered_system(delegated)
        sec = _refs_section(text)
        assert "不数" in sec, f"{tag}的「按需」又变回一个无人认领的承诺了"
        assert "凭据" in sec, f"{tag}读不到「盘上没有凭据」这句 —— 读的人会以为系统记着"
        assert "已按写作参考检查过" in sec, (
            f"{tag}缺了反向免责：它拦的正是模型对作者说的那一句"
        )
        assert "rules/" in sec, f"{tag}两族的差别要并排说出来，否则「按需」与「强制」各自漂"
    # 对照：rules 那一族的背书声明不许被顺手删掉（这一条才让"不数"两个字有参照）
    assert "会数" in _rendered_system(False)[_rendered_system(False).index("[写作规则]"):]
