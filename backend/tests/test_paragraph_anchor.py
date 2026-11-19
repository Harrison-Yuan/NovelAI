"""¶N 段落寻址：坐标数的是正文，证据是段内引文。

坐标只答"第几段"，它对自己指的是什么**毫无证据**：前文插一段或删一段，¶7 就换成了
别的内容，而按段号整段替换不会报错、只会安静地改错一段。所以这一轮做两件事：

1. **尺子归一**：¶N 数正文（¶1 = 正文第一段），标题块不算段。此前 read_file/edit_file
   数整份文件（¶1 = H1），而提案层的段级 diff 数正文，同一个"第 N 段"恒差一格 ——
   正是 chapter_text 文件头明令禁止的那件事；顺带还开着"用 ¶1 整段替换标题"这条
   不记 rename 账的旁路。
2. **免检路径消失**：省略 old_string 的整段替换/删除、按段插入，必须带 `paragraph_quote`
   （该段里的一句原文）。对不上就拒绝，并把"它现在在第几段"直接报回去。

钉四层：P 判据纯函数、R 读侧尺子、G 写侧接线、S 产地与文案封条。
"""

import asyncio
from pathlib import Path

import pytest

from app.services.chapter import chapter_text
from app.services.chapter.chapter_text import (
    addressable_paragraphs,
    body_of,
    collapse_ws,
    paragraphs_holding_quote,
    render,
    split_paragraphs,
    split_title,
)
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _edit_file_fn, _read_file_fn, edit_file_tool

# ═══════════════════════ P：判据（纯函数） ═══════════════════════

FILE = "# 第三章\n\n第一段甲，他笑了。\n\n第二段乙。\n\n第三段丙，他笑了。"


def test_head_and_body_reassemble_the_file_exactly():
    """`split_title` 是 `body_of` 的配对：切开的两块拼回去逐字相等。"""
    head, body = split_title(FILE)
    assert head == "# 第三章\n\n"
    assert body == "第一段甲，他笑了。\n\n第二段乙。\n\n第三段丙，他笑了。"
    assert head + body == FILE


def test_head_is_empty_when_there_is_no_title_block():
    head, body = split_title("只有一段正文。\n\n还有一段。")
    assert head == "" and body == "只有一段正文。\n\n还有一段。"


def test_coordinates_count_the_body_not_the_file():
    """¶ 的尺子从正文第一段起算，标题块根本不成段。"""
    paras = addressable_paragraphs(FILE)
    assert [t for _, _, t in paras] == [
        "第一段甲，他笑了。",
        "第二段乙。",
        "第三段丙，他笑了。",
    ]


def test_offsets_are_relative_to_the_body():
    """区间相对正文 —— 拼回时配 head + new_body，标题结构上碰不到。"""
    head, body, spans = file_tools._paragraph_frame(FILE)
    start, end, text = spans[1]
    assert body[start:end] == text
    assert head + body == FILE


def test_the_coordinate_ruler_is_the_review_layers_ruler():
    """¶N 与提案层（compute_hunks 那一侧）切出的是同一段序列、同一个 N。

    这条就是 chapter_text 文件头那句"两套切法就会有两套段号"的可执行版本。
    """
    assert addressable_paragraphs(FILE) == split_paragraphs(body_of(FILE))


def test_a_quote_points_at_the_paragraphs_holding_it():
    """引文在哪几段，一次答完：含不含（¶N 在不在表里）与唯一不唯一（表多长）。"""
    texts = [t for _, _, t in addressable_paragraphs(FILE)]
    assert paragraphs_holding_quote(texts, "第二段乙") == [2]
    assert paragraphs_holding_quote(texts, "不存在的一句") == []


def test_an_empty_quote_is_not_evidence():
    texts = [t for _, _, t in addressable_paragraphs(FILE)]
    assert paragraphs_holding_quote(texts, "") == []


def test_quotes_survive_whitespace_drift():
    """模型复述时的空格/换行差异不算另一句话（尺子只有一把：collapse_ws）。"""
    texts = ["他 推开门\n走进雨里。", "另一段。"]
    assert paragraphs_holding_quote(texts, "他推开门 走进雨里") == [1]
    assert collapse_ws("他 推开门\n门") == "他推开门门"


def test_repeated_quote_reports_every_paragraph_holding_it():
    """同一句在两处都有一律都报 —— 裁决权不在判据手里，接线层据"多于一处"拒绝。"""
    texts = [t for _, _, t in addressable_paragraphs(FILE)]
    assert paragraphs_holding_quote(texts, "他笑了") == [1, 3]


# ═══════════════════════ R：读侧的尺子 ═══════════════════════

CID = "chapter_00001"
CHAPTER_RELPATH = "chapters/chapter_00001_开棺.md"
READ_BODY = "他推开门，走进雨里。\n\n石棺内侧刻着一行不该存在的字。"


@pytest.fixture
def book(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context

    (tmp_path / "chapters").mkdir(parents=True)
    (tmp_path / CHAPTER_RELPATH).write_text(
        render("第一章 开棺", READ_BODY), encoding="utf-8"
    )
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def _read(path):
    return asyncio.run(_read_file_fn(path)).data["content"]


def test_read_file_numbers_the_first_body_paragraph_as_para_1(book):
    text = _read(CHAPTER_RELPATH)
    lines = text.split("\n")
    assert lines[0] == "# 第一章 开棺", "标题行不许带段号：¶1 是正文第一段"
    assert lines[2] == "¶1 他推开门，走进雨里。"
    assert lines[4] == "¶2 石棺内侧刻着一行不该存在的字。"


def test_the_numbers_the_model_sees_match_the_paragraphs(book):
    """模型眼里的 ¶N 序列 == 审阅层的段序列（把 R 层和 P 层对起来）。"""
    numbered = [ln for ln in _read(CHAPTER_RELPATH).split("\n") if ln.startswith("¶")]
    assert [n.split(" ", 1)[1] for n in numbered] == [
        t for _, _, t in addressable_paragraphs(render("第一章 开棺", READ_BODY))
    ]


# ═══════════════════════ G：写侧接线 ═══════════════════════

REL = "chapters/_scratch.md"
TWO = "# 第三章\n\n甲段：他推开门。\n\n乙段：棺上贴着封条。\n\n丙段：雨停了。"


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    (tmp_path / REL).parent.mkdir(parents=True)
    (tmp_path / REL).write_text(TWO, encoding="utf-8")
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    return tmp_path / REL


def _edit(**kwargs):
    return asyncio.run(_edit_file_fn(**kwargs))


def _on(chapter):
    return chapter.read_text(encoding="utf-8")


def test_whole_paragraph_replace_without_evidence_is_refused(scratch):
    """坐标免检的老路封死：省略 old_string 又没引文 ⇒ 一个字都不写。"""
    r = _edit(file_path=REL, paragraph_index=2, new_string="新写的乙段。")
    assert not r.success
    assert "paragraph_quote" in r.error
    assert _on(scratch) == TWO, "被拒绝的编辑不许已经落盘"


def test_whole_paragraph_replace_with_evidence_lands(scratch):
    r = _edit(
        file_path=REL, paragraph_index=2, paragraph_quote="棺上贴着封条",
        new_string="新写的乙段。",
    )
    assert r.success, r.error
    out = _on(scratch)
    assert out == "# 第三章\n\n甲段：他推开门。\n\n新写的乙段。\n\n丙段：雨停了。"


def test_deleting_a_paragraph_also_needs_evidence(scratch):
    """删除是整段替换的 degenerate 形态，同样没有段内文字自证。"""
    assert not _edit(file_path=REL, paragraph_index=1, new_string="").success
    r = _edit(file_path=REL, paragraph_index=1, paragraph_quote="他推开门", new_string="")
    assert r.success, r.error
    assert _on(scratch) == "# 第三章\n\n乙段：棺上贴着封条。\n\n丙段：雨停了。"


def test_the_title_is_out_of_reach_of_paragraph_coordinates(scratch):
    """¶1 换成正文第一段之后，标题在结构上就改不到了（改标题走 rename，记自己的账）。"""
    r = _edit(
        file_path=REL, paragraph_index=1, paragraph_quote="他推开门",
        new_string="重写的第一段。",
    )
    assert r.success
    assert _on(scratch).startswith("# 第三章\n\n重写的第一段。")


def test_a_shifted_coordinate_says_where_the_text_actually_went(scratch):
    """段号漂了不许安静改错段：拒绝 + 把新的 N 直接报回去（自我纠正的文案）。"""
    r = _edit(
        file_path=REL, paragraph_index=1, paragraph_quote="棺上贴着封条",
        new_string="塞进乙段的。",
    )
    assert not r.success
    assert "¶2" in r.error and "已经不是你读到的那一段" in r.error
    assert _on(scratch) == TWO


def test_an_ambiguous_quote_is_refused_not_resolved_by_guessing(scratch):
    """一句在两处一模一样的话证明不了任何一处；猜一个就是把静默错改请回来。"""
    ambiguous = "# 第三章\n\n甲段：他笑了。\n\n乙段：他笑了。\n\n丙段：雨停了。"
    scratch.write_text(ambiguous, encoding="utf-8")

    r = _edit(
        file_path=REL, paragraph_index=1, paragraph_quote="他笑了",
        new_string="改甲段。",
    )
    assert not r.success
    assert "出现在" in r.error and "¶1" in r.error and "¶2" in r.error
    assert _on(scratch) == ambiguous


def test_a_quote_that_exists_nowhere_is_said_so(book):
    """引文在正文里根本没有 = 模型记错了/读的是旧版 ⇒ 说"找不到"，不说"在别处"。"""
    path = "chapters/_mem.md"
    (book / path).write_text("# 章\n\n甲段。\n\n乙段。", encoding="utf-8")
    r = _edit(file_path=path, paragraph_index=1, paragraph_quote="不存在的一句", new_string="x")
    assert not r.success and "找不到" in r.error


def test_old_string_inside_the_paragraph_needs_no_extra_quote(scratch):
    """带 old_string 时内容自证已经在了，不许再加一次摩擦。"""
    r = _edit(
        file_path=REL, paragraph_index=2, old_string="棺上贴着封条",
        new_string="棺上贴着一张新封条",
    )
    assert r.success, r.error
    assert "棺上贴着一张新封条" in _on(scratch)


def test_a_quote_given_alongside_old_string_is_still_honoured(scratch):
    """传了就成立：引文与段号对不上时，即便带了 old_string 也要拦下来。"""
    r = _edit(
        file_path=REL, paragraph_index=1, paragraph_quote="棺上贴着封条",
        old_string="他推开门", new_string="他推门进去",
    )
    assert not r.success and "¶2" in r.error
    assert "他推门进去" not in _on(scratch)


def test_insert_after_a_paragraph_needs_evidence(scratch):
    assert not _edit(
        file_path=REL, mode="insert", paragraph_index=2, new_string="补一段。"
    ).success
    r = _edit(
        file_path=REL, mode="insert", paragraph_index=2,
        paragraph_quote="棺上贴着封条", new_string="补一段。",
    )
    assert r.success, r.error
    out = _on(scratch)
    assert "乙段：棺上贴着封条。\n\n补一段。\n\n丙段：雨停了。" in out
    assert out.startswith("# 第三章\n\n甲段")


def test_insert_at_the_top_of_the_body_is_the_one_unanchored_case(scratch):
    """¶0 = 正文最前：没有"那一段"可引证，也不覆盖任何旧内容 —— 唯一免引文的段号。"""
    r = _edit(file_path=REL, mode="insert", paragraph_index=0, new_string="开篇一段。")
    assert r.success, r.error
    assert _on(scratch) == (
        "# 第三章\n\n开篇一段。\n\n甲段：他推开门。\n\n乙段：棺上贴着封条。\n\n丙段：雨停了。"
    )


def test_out_of_range_says_how_many_body_paragraphs_there_are(scratch):
    r = _edit(
        file_path=REL, paragraph_index=9, paragraph_quote="他推开门", new_string="x"
    )
    assert not r.success
    assert "本章正文共 3 段" in r.error and "¶1 = 正文第一段" in r.error


def test_a_chapter_with_no_body_says_so_instead_of_just_being_out_of_range(book):
    """正文还没有段落：段号无一段可数，出路要一起说清（否则模型只会原地重试）。"""
    path = "chapters/_empty.md"
    (book / path).write_text("# 空章\n", encoding="utf-8")
    r = _edit(file_path=path, paragraph_index=1, paragraph_quote="任一句", new_string="第一段。")
    assert not r.success and "还没有任何段落" in r.error


def test_the_paragraph_edit_still_lands_when_body_is_unchanged_shape(scratch):
    """改造没有改变"编辑成功"的产物形状：标题、其他段、段间空行一律原样。"""
    r = _edit(
        file_path=REL, paragraph_index=3, paragraph_quote="雨停了",
        new_string="丙段：雨还没停。",
    )
    assert r.success
    assert _on(scratch) == (
        "# 第三章\n\n甲段：他推开门。\n\n乙段：棺上贴着封条。\n\n丙段：雨还没停。"
    )


# ═══════════════════════ S：产地与文案封条 ═══════════════════════

APP = Path(__file__).resolve().parents[1] / "app"


def test_the_paragraph_ruler_is_cut_in_exactly_one_module():
    """尺子（切段 + 剥标题 + 引文判据）只许有一个产地，file_tools 只是消费者。

    工具层自己切一份段，就是"模型眼里的第 N 段"的第二个产地 —— 两套段号的错位
    比报错难发现，这一轮修的正是它。
    """
    for name in ("addressable_paragraphs", "split_title", "paragraphs_holding_quote", "collapse_ws"):
        defines = []
        consumers = []
        for py in sorted(APP.rglob("*.py")):
            text = py.read_text(encoding="utf-8")
            rel = py.relative_to(APP).as_posix()
            if f"def {name}(" in text:
                defines.append(rel)
            if name in text:
                consumers.append(rel)
        assert defines == ["services/chapter/chapter_text.py"], f"{name} 的定义出现在多处：{defines}"
        assert set(consumers) <= {
            "services/chapter/chapter_text.py",
            "services/chapter/chapter_proposal.py",
            "tools/atomic/file_tools.py",
            # 文风基线量段落用的是同一把尺（`split_paragraphs` / `collapse_ws`），
            # 不是又切一份 —— 允许它进来，正是因为没有第二把。
            "services/style/baseline.py",
        }, f"{name} 出现了新的触达方：{set(consumers)}"


def test_the_rulers_that_were_folded_away_stay_folded():
    """被合掉的旧尺子不许复活：`_split_paragraphs`（按整份文件切段）与 `quote_in`
    （单段版引文判据）。留着它们就是给"两套段号 / 两个含不含"再开一次入口。"""
    assert not hasattr(file_tools, "_split_paragraphs")
    assert not hasattr(chapter_text, "quote_in")


def test_the_tool_advertises_the_evidence_it_demands():
    """注册表就是给模型看的事实源：要求 paragraph_quote 的工具必须自己说出来。

    （照 test_file_tools_glob.py 那一手的做法：断文案与真实行为一致，
    而不是只在实现里改了判据、模型继续按老说明调工具、然后一路吃拒绝。）
    """
    names = {p.name for p in edit_file_tool.parameters}
    assert "paragraph_quote" in names
    quoted = next(p for p in edit_file_tool.parameters if p.name == "paragraph_quote")
    assert "段号会漂" in quoted.description
    assert "paragraph_quote" in edit_file_tool.description


def test_the_tool_rule_lives_in_exactly_one_place():
    """¶N 这套编辑纪律只许有一份，而且那份必须在 `Tool.description` 里。

    这条原本是同步检查："工具说明在注册表与 agent_system.json 各存一份，
    两份不许各说各话"。两份本身就是病 —— 手写那份曾经落后一整代
    （`read_asset_version_diff` 注册了、有 374 字定义，`[工具]` 段里却一个字没有），
    而它的下游表现就是模型照着一个不存在的工具名去调。v3 把那份删了，
    所以判据反过来：**纪律必须在工具定义里，且提示词层不许再有第二份**。
    """
    from app.tools.atomic.file_tools import edit_file_tool

    assert "paragraph_quote" in edit_file_tool.description, (
        "省略证据就能整段替换这条护栏只写在提示词里，模型实际收不到"
    )
    assert "¶1 = 正文第一段" in edit_file_tool.description, (
        "段号口径（标题不算段）没随 read_file 的输出一起改进工具定义"
    )

    blob = (APP / "prompt_registry" / "prompts" / "agent" / "agent_system.json").read_text(
        encoding="utf-8"
    )
    for copy in ("paragraph_quote", "¶1=正文第一段", "¶1 = 正文第一段"):
        assert copy not in blob, f"提示词层又长回一份工具纪律：{copy}"
