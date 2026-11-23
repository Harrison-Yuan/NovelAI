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
import json
import re
from pathlib import Path

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent import event_log as event_log_mod
from app.novel_services.data import story_state
from app.services.chapter.chapter_manifest import ChapterManifest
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
    CHAPTERS_MANIFEST_READONLY_REASON,
    INDEXES_READONLY_REASON,
    ASSET_JSON_ENTRY_LEVEL_ONLY_REASON,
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


# ═══════════════════ T16｜写正文的出口都挂着提醒，且只尾追不前插 ═══════════════════

#: 出口名单。**2026-11-10 语义翻面删掉了第四个出口 `_review_gate`**（改动照常落盘、
#: 只在作者那一侧留一条未处置账目，闸门那条"整体 return gated"的路径连回执都不再造），
#: 剩下的三条都是真写盘的成功回执。少一条不是把判据调窄去迁就删掉的代码：
#: 那个出口本身没了，而"提醒只挂在写正文的回执上"这件事仍然必须由三条一起扛。
EXITS = ["_write_file_fn", "_apply_edit", "_create_chapter_fn"]

#: 旧闸门回执开头那个变量名（`chapter_proposal.PROPOSAL_MARKER`）。
#: 它从前判的是"闸门那条回执必须以它起头"，现在判的是**反面**（见下面那条测试）。
#: 认名字而不是抄「📝 提案待审」那句文案：措辞改了判据不会跟着变成假阳。
PROPOSAL_HEAD = "PROPOSAL_MARKER"

#: 那个常量的值本身。抄一遍字面量而不引用常量，同样是一条"闸门还活着"的证据，
#: 所以这一半也要量到 —— 判据不能只防它最顺手的那种写法。
PROPOSAL_HEAD_TEXT = "提案待审"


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
    """三条出口一个都不能漏。

    以前这里更要紧的是第四条 `_review_gate`：实测闸门射程内 90 次章节写入有 81 次停在
    待审（§E5 的账），提醒只挂成功回执等于在**最常动笔的那条路上不说话**。闸门没了之后，
    "不说话"那一档的成因消失了 —— 每一次写正文都真的落盘，也就每一次都构造成功回执，
    所以三条出口挂上就等于全覆盖，没有第四条路可以漏。
    """
    for name in EXITS:
        callees = {
            (n.func.id if isinstance(n.func, ast.Name)
             else getattr(n.func, "attr", ""))
            for n in ast.walk(_fn(name))
            if isinstance(n, ast.Call)
        }
        assert "_craft_loading_reminder" in callees, f"{name} 这条出口没挂提醒"


def _parents(tree: ast.AST) -> dict:
    out = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            out[child] = node
    return out


def test_no_receipt_is_built_on_the_proposal_marker_anymore():
    """这条的断言方向与它的前身**完全相反**，所以把理由写全。

    前身钉的是「闸门回执必须以 `PROPOSAL_MARKER` 起头」：`agent_node.py` 拿
    `startswith(PROPOSAL_MARKER)` 认"这一次写入被扣住了"，扣住就整块跳过"章节已写入"
    那套后续动作（通知前端、追踪账本、质量护栏）。那句话是真的，但它有一个今天不复存在的
    前提 —— **存在一种"写正文但没落盘"的下落**。

    2026-11-10 翻面之后这个前提被抽掉了：每一次写正文都当场落盘，回执一律是
    `✅ 已写入 / ✅ 已编辑 / ✅ 已创建`，作者的否决改由**账本**承载（逐处「收下 / 退回」）。
    于是"必须以它起头"这条封条保护的东西一件都不剩，而它反过来变成一件必须防的事：
    谁再构造一条以它起头的回执，`agent_node` 里那些"看到它就跳过写盘后续动作"的判据
    （早已删净）不会复活，**跳过的那一半却会** —— 前端不重读正文、追踪账本记一次
    其实发生了的改动、质量护栏评的根本不是这次写的字。所以该钉的是**根本不许再有产地**。

    判据两半：① 生产代码里除了那个常量自己的定义，不许再有任何一处引用它的名字；
    ② 也不许有人绕过常量、把「📝 提案待审」那几个字直接抄进一条回执。
    （注释与 docstring 里提它不算产地 —— 那些字是这次翻面的现场证词，删掉它们等于销毁理由。）
    """
    unparseable = []
    hits = []
    for module in sorted(APP.rglob("*.py")):
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except SyntaxError as e:
            unparseable.append(f"{module.relative_to(APP)}: {e}")
            continue
        parents = _parents(tree)
        defined = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == PROPOSAL_HEAD for t in node.targets
            ):
                defined.update(id(x) for x in ast.walk(node))
        for node in ast.walk(tree):
            if id(node) in defined:
                continue
            rel = module.relative_to(APP).as_posix()
            if isinstance(node, ast.Name) and node.id == PROPOSAL_HEAD:
                hits.append(f"{rel}:{getattr(parents.get(node), 'lineno', '?')} 引用常量名")
            elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
                  and PROPOSAL_HEAD_TEXT in node.value):
                hits.append(f"{rel}:{node.lineno} 抄了回执文案的字面量")
    for path in sorted(APP.rglob("*.json")):
        if PROPOSAL_HEAD_TEXT in path.read_text(encoding="utf-8", errors="ignore"):
            hits.append(f"{path.relative_to(APP).as_posix()} 提示词里出现「提案待审」")

    assert not unparseable, f"这些文件解析不了，封条量不到它们：{unparseable}"
    assert not hits, f"以 PROPOSAL_MARKER 起头的闸门回执又长出了产地：{hits}"


def test_the_reminder_is_still_only_ever_appended_to_the_tail():
    """"装载提醒只许尾追、不许前插"这条规矩换了承载点，规矩本身没松。

    前身在 `_review_gate` 里钉那个形状（`message = f"{PROPOSAL_MARKER}…" + 提醒()`），
    因为 `agent_node` 用 `startswith` 认闸门，前插会改写那条判据。闸门没了之后，
    这句规矩仍然不是洁癖，只是**判据挪到了唯一还活着的落点**上：三条成功回执。
    前插的代价今天看得见摸得着 —— `craft/loading.py::already_reminded` 折的是
    `tool/result` 里那句 `REMINDER_MARK`，而结果文本会被截断（事件流 4000 字、
    投影 600 字，先裁的正是尾部之外的另一端）；把提醒顶到最前面，它挤掉的就是
    回执自己那句"已写入第几章"，而那是模型判断这次动作下落的依据。
    """
    for name in EXITS:
        fn = _fn(name)
        parents = _parents(fn)
        calls = [
            n for n in ast.walk(fn)
            if isinstance(n, ast.Call)
            and (n.func.id if isinstance(n.func, ast.Name)
                 else getattr(n.func, "attr", "")) == "_craft_loading_reminder"
        ]
        assert calls, f"{name} 里找不到提醒调用（出口被改写了，去看上一条）"
        for call_node in calls:
            holder = parents.get(call_node)
            tail_appended = (
                isinstance(holder, ast.BinOp)
                and isinstance(holder.op, ast.Add)
                and holder.right is call_node
            ) or (
                isinstance(holder, ast.AugAssign)
                and isinstance(holder.op, ast.Add)
                and holder.value is call_node
            )
            assert tail_appended, (
                f"{name} 的装载提醒不是拼在回执尾部（挂在 {type(holder).__name__} 上）"
                "—— 前插会把『已写入』那句顶掉"
            )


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

    2026-11-10 翻面之后这条路径没有分岔了（改已有章不再"停在待审"，一律落盘），
    所以它验的就是唯一那条出口：三条出口都挂是 T16 用 AST 钉的事，这里只验真挂上了、
    且是尾追不是前插。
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
    # P0-b 同一条律：派生层那两句也只能有一份。搬走判据却留下理由的复述，
    # 下次改理由的人只会改一处，而模型在两个工具里看到两种说法（契约 35）。
    for wording in ("只能由章节正文重新提取生成", "章节顺序与编号发放的唯一入口"):
        assert wording not in src.replace(INDEXES_READONLY_REASON, "").replace(
            CHAPTERS_MANIFEST_READONLY_REASON, ""
        ), f"json_edit 里残留了派生层的第二份措辞：{wording}"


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


# ═══════ T19b｜派生层也只有"由正文重算"这一条路（P0-b）═══════
# `docs/impact-surface.md` §五 实测：改造前 `write_file`/`edit_file` 直接改得动
# `.novelai/indexes/l1_index/chapter_00009.json` 与 `.novelai/chapters.json`（都回
# success=True），手改那一格 `story_state.characters` 之后 `read_story_state` 立刻当真
# （角色 10→11）。⇒ 一次工具调用就能造出一条作者从没写过的剧情，而模型接下来照着它写。
# 判据形状沿用 §五 的取证：不看 success 的返回值，看**盘上字节变没变**。

L1_REL = ".novelai/indexes/l1_index/chapter_00001.json"
L1_ORIG = '{"chapter_id": "chapter_00001", "story_state": {"characters": [{"name": "李明"}]}}'


@pytest.fixture
def indexed_book(tmp_path, monkeypatch):
    """一本有一章、且已经提取过 L1 的作品（L1 里有角色，方便验"手改当真"那条路被堵）。

    ⚠️ 不叫 `book`：这个文件里已经有一个 `book` 夹具（返回 `(作品根, 事件流)`），
    pytest 里后定义的会**顶掉**先定义的，撞名的代价是三条毫不相关的提醒判据当场解体。
    """
    (tmp_path / "chapters").mkdir(parents=True)
    ChapterManifest(tmp_path).register(1)
    (tmp_path / "chapters" / "chapter_00001_开局.md").write_text(ORIGINAL, encoding="utf-8")
    l1 = tmp_path / ".novelai" / "indexes" / "l1_index"
    l1.mkdir(parents=True)
    (l1 / "chapter_00001.json").write_text(L1_ORIG, encoding="utf-8")
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(json_edit_tool, "_get_project_path", lambda: tmp_path)
    return tmp_path


def _tampered(marker: str) -> str:
    """把 L1 里那个角色换成模型凭空造的 —— 与 §五 取证用的是同一个动作。"""
    return L1_ORIG.replace("李明", marker)


def test_write_file_cannot_overwrite_the_l1_index(indexed_book):
    res = call(_write_file_fn(L1_REL, _tampered("探针虚构人")))

    assert not res.success, "write_file 仍能直改派生索引 —— §五 第 1 条漏回来了"
    assert res.error == INDEXES_READONLY_REASON, res.error
    assert (indexed_book / L1_REL).read_text(encoding="utf-8") == L1_ORIG, "拒了却还是改了盘"


def test_edit_file_cannot_patch_the_l1_index(indexed_book):
    """§五 表里那一条 **success=True，盘上真的改了** 的本体：edit_file 局部替换。"""
    res = call(_edit_file_fn(file_path=L1_REL, old_string="李明", new_string="探针虚构人"))

    assert not res.success, "edit_file 仍能直改派生索引"
    assert res.error == INDEXES_READONLY_REASON, res.error
    assert (indexed_book / L1_REL).read_text(encoding="utf-8") == L1_ORIG


def test_json_edit_still_refuses_the_l1_index(indexed_book):
    """搬判据不许把原来唯一那个执行者搬漏：`json_edit` 必须照样拦得住。"""
    res = call(_json_edit_fn(
        operation="set", file_path=L1_REL, json_path="$.chapter_id", value="chapter_00007",
    ))

    assert not res.success, res.error
    assert INDEXES_READONLY_REASON in (res.error or ""), res.error
    assert (indexed_book / L1_REL).read_text(encoding="utf-8") == L1_ORIG


def test_write_file_cannot_forge_the_chapter_manifest(indexed_book):
    """§五 表里那一条 **`chapter_nos` 变成 `[7, 9]`** 的本体：把已用过的编号塞回去。

    拦它的理由不是"盘上多了个脏文件"，是「编号永不复用」这条身份前提 —— 所以判据
    要落在清单实际读出来的编号上，不只落在文件字节上。
    """
    raw = json.loads((indexed_book / ".novelai" / "chapters.json").read_text(encoding="utf-8"))
    raw["chapter_nos"] = [1, 7]
    forged = json.dumps(raw, ensure_ascii=False, indent=2)

    res = call(_write_file_fn(".novelai/chapters.json", forged))

    assert not res.success, "write_file 仍能直改 chapters.json"
    assert res.error == CHAPTERS_MANIFEST_READONLY_REASON, res.error
    assert "create_chapter" in res.error, "报错必须给出路，否则模型只会换工具再试一次"
    assert ChapterManifest(indexed_book).chapter_nos() == [1], "幽灵编号进了清单"


def test_refused_derived_write_leaves_no_directory_behind(tmp_path, monkeypatch):
    """闸门自己不许有写副作用：判据必须落在 mkdir **之前**，取锚时也不许顺手建目录。

    三条漏法都会被这一条抓到，而它们**各需要一次不同的拒写**才看得见：
    ① 判据挪到 `resolved.parent.mkdir()` 之后 ⇒ 拒写了但 `indexes/ln_intermediate/` 已建出来；
    ② 取 indexes 锚时用了 `get_indexes_dir(create=True)` ⇒ 拒写了但 `.novelai/` 已建出来；
    ③ 取 chapters.json 锚时用了 `get_chapters_manifest_path(create=True)` ⇒ 同上，
       而它藏在 indexes 那一支**之后**，只试派生索引这一条路径永远跑不到它。
    拒写还留下目录，等于模型每试一次就在作品里堆一层空壳。
    """
    root = tmp_path / "空书"
    (root / "chapters").mkdir(parents=True)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: root)

    res = call(_write_file_fn(".novelai/indexes/ln_intermediate/l2.md", "内容"))

    assert not res.success and res.error == INDEXES_READONLY_REASON, res.error
    assert not (root / ".novelai").exists(), (
        "拒写之后作品里多出了 .novelai —— 拦写的闸门自己先把目录建出来了"
    )

    res2 = call(_write_file_fn(".novelai/chapters.json", '{"chapter_nos": [1, 7]}'))

    assert not res2.success and res2.error == CHAPTERS_MANIFEST_READONLY_REASON, res2.error
    assert not (root / ".novelai").exists(), (
        "拦 chapters.json 的那一支自己建出了 .novelai —— 它的锚取了 create=True"
    )


def test_the_author_own_files_are_still_writable(indexed_book):
    """正例：闸门只拦派生层与身份表，作者自己的资产与正文照常能写。

    没有这一条，"撤掉整道 `_derived_write_guard`"这种变异照样全绿 ——
    尺子自己要有正例（§E6 契约 31）。
    后两条是**按名字猜**那种实现的正例：`.novelai/` 里一个名字叫 `indexes_*` 的兄弟目录、
    以及正文之外任何含 `indexes` 字样的文件，都不该被拦。判据必须是目录归属，
    否则作品名/作者自己的文件名撞上这几个字就被误锁（`notes/` 那一条同理）。
    """
    assert call(_write_file_fn(".novelai/tracking/context.md", "写到第 1 章")).success
    assert call(_write_file_fn(".novelai/world_bible/tech_base_v3.md", "练气期")).success
    assert call(_write_file_fn("notes/idea.md", "灵感")).success
    assert call(_write_file_fn(REL1, "# 开局\n\n换了正文")).success
    assert call(_write_file_fn(".novelai/indexes_backup/清单.md", "我自己记的索引清单")).success
    assert call(_write_file_fn("notes/indexes_复盘.md", "为什么这一章要建索引")).success


# ==================== 作者地基那五份 JSON：只许条目级改法 ====================
#
# `edit_world_bible` 的自述早就写着"不要再用 write_file / json_edit 直接改那几个 JSON"，
# 而那句话**没人执行** —— 这台机器上的真实读数：落在 world_bible 的 21 次写入里
# 12 次走的是整份覆盖（`write_file` 6 + `edit_file` 6），比两条条目级通路加起来还多。
# 收这一刀的收益不在"少改坏几次"，而在**保住一件可执行性**：整份覆盖把
# "哪几条是这次动的"从数据上抹掉，于是作者那条规则
# 「AI 可以改设定，但要我采纳了才算生效」连对象都没有（面板上无从逐条点采纳）。


def _asset_json_rel(module: str) -> str:
    return f".novelai/world_bible/{module}.json"


def test_the_five_asset_jsons_reject_whole_file_writes(indexed_book):
    """五份结构化 JSON：`write_file` 与 `edit_file` 两条整份覆盖路都拒，且**一字未改**。

    两条都要试：它们是两处调用点（整章覆盖 / 文本替换），漏接一处不会报错，
    只会让那一类改动照旧静默发生 —— 与 `_note_chapter_change` 那两个埋点同形的问题。
    盘上原样是这条判据的落点：拒了却还是改了，比不拒更糟（模型以为没改成，作者书已被改）。
    """
    from app.services.world_bible.assets import ASSET_MODULES

    shelf = indexed_book / ".novelai" / "world_bible"
    shelf.mkdir(parents=True, exist_ok=True)
    for module in ASSET_MODULES:
        # 先造出五份**已存在**的文件：拒绝判在 exists() 之前，而"拒了却没改成"
        # 这件事只有对着真实存在的文件才断得出来（文件本就不存在时它恒真）。
        (shelf / f"{module}.json").write_text('{"sentinel": "作者填的"}', encoding="utf-8")

    for module in ASSET_MODULES:
        rel = _asset_json_rel(module)
        before = (shelf / f"{module}.json").read_text(encoding="utf-8")

        written = call(_write_file_fn(rel, '{"characters": []}'))
        assert not written.success, f"{rel} 还能整份盖 —— §五 那条自述依旧没人执行"
        assert written.error == ASSET_JSON_ENTRY_LEVEL_ONLY_REASON, written.error

        edited = call(_edit_file_fn(rel, '"characters"', '"chars"'))
        assert not edited.success, f"{rel} 还能当纯文本替换"
        assert edited.error == ASSET_JSON_ENTRY_LEVEL_ONLY_REASON, edited.error

        after = (indexed_book / ".novelai" / "world_bible" / f"{module}.json").read_text(
            encoding="utf-8"
        )
        assert after == before, f"拒了却还是改了盘：{rel}"


def test_the_refusal_is_pointed_at_a_tool_that_actually_exists(indexed_book):
    """拒写必须**当场指路**，而路上那个工具与那几个参数名都得是真的。

    只回一句"不许改"的闸门会把模型逼进死循环（换个名字再试、或干脆去改别的地方）。
    这条判据把回执里的工具名与 `collection` 取值拿去和注册表、与模型字段对账 ——
    指路不说地点等于没指（§E5 第一半），而指错了地点比不指更坏：模型会照着一个
    不存在的参数名反复失败，作者看到的是一整轮"我改不了设定"。
    """
    from app.services.world_bible.fill import entry_collections
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    # 注册表要先把工具装进来（生产侧由启动流程做，测试进程里没人做这一步）
    registry = get_tool_registry()
    if not registry.list_tools():
        auto_load_tools()
    # 判据读的是**模型真看得见的那一份**（注册表即事实源，与 tool_schemas 同一入口），
    # 不是"代码里有个叫这名字的工具"
    registered = {t.name for t in registry.list_tools() if t.function}
    assert "edit_world_bible" in registered, "拒写理由指向一个不暴露给模型的工具"

    res = call(_write_file_fn(_asset_json_rel("outline"), "{}"))
    assert not res.success
    for token in ("edit_world_bible", "create", "fill", "delete", "entries", "collection"):
        assert token in res.error, f"回执没提「{token}」：模型拿到拒写却不知道该怎么写"
    # 大纲那四类是回执里点名列举的，必须与模型真有的格对得上（少一类模型就会撞"必须点名"）
    for group in ("events", "edges", "groups", "threads"):
        assert group in res.error, f"回执漏了 outline 的 collection `{group}`"
    assert set(entry_collections("outline")) <= {"events", "edges", "groups", "threads"}, \
        f"回执点名的 collection 与模型不一致：{entry_collections('outline')}"


def test_this_blade_does_not_reach_the_manuscripts_or_meta(indexed_book):
    """正例（尺子自己要有反方向）：这一刀**只**收那五份结构化 JSON。

    `.md` 手稿照旧能整份写 —— 它没有条目级通路（`json_edit` 只收 .json、
    `edit_world_bible` 只写那五个模块），禁掉等于禁绝 AI 写手稿，
    而"手稿该不该有采纳这一格"是个未定形的产品决定（实测它被写了 5 次）。
    `meta.json` 同理：它不在五个模块里，也不是 agent 的素材。
    误收的代价不是"少改一次"，是把模型逼进一条无路可走的死角 —— 那比不拦更糟。
    """
    assert call(_write_file_fn(".novelai/world_bible/tech_base_v3.md", "练气期")).success
    assert call(_write_file_fn(".novelai/world_bible/meta.json", "{}")).success


def test_the_derived_layer_has_one_guard_shared_by_the_three_write_points():
    """封条：派生层那句判据只有一个产地，三个写盘点各调一次。

    认**调用形状**不认注释。上一口刚立的律（契约 31：判据只有一个产地，消费方才可能一致）
    在这里同样成立 —— 实测改造前 `json_edit` 拦得住而 `write_file`/`edit_file` 改得动，
    就是因为这句话躺着两份实现，而其中一份只挂在一个点上。
    """
    src = (APP / "tools" / "atomic" / "file_tools.py").read_text(encoding="utf-8")
    tree = ast.parse(src)

    def callers_of(fn_name: str) -> set:
        """`app` 里哪些**函数**直接调用了 `fn_name`（按函数体找，不看注释）

        两个写盘点都是 `async def` ⇒ 必须连 `AsyncFunctionDef` 一起认，
        只认 `FunctionDef` 会得到空集，看着像"没人调用"而实际是数错了形状。
        """
        hit = set()
        kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
        for fn in [n for n in ast.walk(tree) if isinstance(n, kinds)]:
            for c in [x for x in ast.walk(fn) if isinstance(x, ast.Call)]:
                f = c.func
                if (isinstance(f, ast.Name) and f.id == fn_name) or (
                    isinstance(f, ast.Attribute) and f.attr == fn_name
                ):
                    hit.add(fn.name)
                    break
        return hit

    assert callers_of("_write_boundary_guard") == {"_write_file_fn", "_edit_file_fn"}, (
        f"调用 `_write_boundary_guard` 的是 {callers_of('_write_boundary_guard')}，"
        f"应该是两个写盘点各一次"
    )
    # 派生层的判据不许在 file_tools 里被抄第二份：只有共享入口那一处能调它
    assert callers_of("_derived_write_guard") == {"_write_boundary_guard"}, (
        f"`_derived_write_guard` 被 {callers_of('_derived_write_guard')} 直接调用"
    )

    je = (APP / "tools" / "atomic" / "json_edit_tool.py").read_text(encoding="utf-8")
    assert "_derived_write_guard(" in je, "json_edit 没有走共享判据（它可能又抄了一份）"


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
