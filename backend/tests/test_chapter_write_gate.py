"""章节写入闸门 + create_chapter —— 消灭"写成功了，但没人看得见"的孤儿正文。

真事故（2026-09-03 的发现）：agent 要为"排在第 1 章之前的序章"落盘，工具集里没有发号入口，
它只能自己猜一个名字，于是写了 chapters/chapter_00000.md。编号从 1 起 ⇒ 这个名字解析不出
chapter_no ⇒ ChapterIndex 扫到就跳过 ⇒ 这一篇在章节列表、检索、L1、图谱里全都不存在，
而 write_file 当场回报"写入成功"。3299 字正文在盘上躺了两天，没有任何一处代码觉得不对。

闸门的三条规则各堵一类静默失效（第 3 类是 2026-09-07 的孪生事故）：
    1. 名字像章节却认不出编号 → 拒写
    2. 凭空写一个未登记的编号 → 拒写（自己数号还会撞上已有章节，把别人的正文整篇覆盖）
    3. 给已登记的编号另开第二个文件 → 拒写（一个编号两处正文，被读到的未必是你写的那份）
新建一律走 create_chapter：编号、文件名投影、显示顺序这三件事本来就不归写入方算。
"""

import asyncio

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_index import ChapterIndex, clear_memo
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_proposal import set_review_enabled
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import render
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import (
    _create_chapter_fn,
    _edit_file_fn,
    _write_file_fn,
)


@pytest.fixture(autouse=True)
def _clean_memo():
    clear_memo()
    yield
    clear_memo()


@pytest.fixture
def project(tmp_path, monkeypatch):
    """打开一本已有一章的作品（chapters.json 里登记着 chapter_no=1）

    这里显式关掉审阅模式：本文件验的是**写入闸门**（身份非法就拒写），前提是
    write_file 真的会写盘。审阅模式开着时"改已有章节"会变成产出提案而不是落盘，
    那是另一条链路（见 test_chapter_review_gate.py），两种闸门混在一个用例里
    失败时分不清是哪一道拦的。
    """
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    ChapterManifest(tmp_path).register(1)
    (tmp_path / "chapters" / "chapter_00001_开局.md").write_text(
        render("开局", "他推开门，走进雨里。"), encoding="utf-8"
    )
    set_review_enabled(tmp_path, False)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def empty_project(tmp_path, monkeypatch):
    """一本还没写过任何东西的作品：连 chapters.json 都没有。"""
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    return tmp_path


def write(path: str, content: str = "内容"):
    return asyncio.run(_write_file_fn(file_path=path, content=content))


def edit(path: str, old_string: str, new_string: str):
    return asyncio.run(_edit_file_fn(file_path=path, old_string=old_string, new_string=new_string))


# ==================== 1. 认不出编号的章节名，写不下去 ====================


def test_write_file_refuses_illegal_number(project):
    """就是这次的事故本体：chapter_00000.md 必须被拒，且一个字节都不落盘。"""
    r = write("chapters/chapter_00000.md", "# 序章 新地平线\n\n正文")

    assert not r.success
    assert "解析不出" in r.error or "编号" in r.error
    assert "create_chapter" in r.error  # 报错必须给出路，不然模型只会再猜一个名字
    assert not (project / "chapters" / "chapter_00000.md").exists()


def test_write_file_refuses_name_without_digits(project):
    """`chapter_notes.md` 同样被索引的 glob 抓到又解析不出编号 —— 同一种孤儿。"""
    r = write("chapters/chapter_notes.md", "随笔")

    assert not r.success
    assert not (project / "chapters" / "chapter_notes.md").exists()


def test_write_file_refuses_second_file_for_a_registered_number(project):
    """规则 3：编号合法且已登记，但正文在**另一个文件**里 —— 一样拒。

    这是 2026-09-07 的事故本体：agent 猜裸名 `edit_file chapters/chapter_00002.md`
    报"文件不存在"（edit 要求文件先存在），glob 学到真名之后它改用 `write_file` 写同一个
    裸名 —— write 不要求先存在，而旧闸门只拦"未登记的编号"，2 是登记过的，于是放行，
    凭空多出第二个文件。之后索引按文件名排序先到先得（`.` 排在 `_` 前），**手写那份赢**，
    `create_chapter` 发号写出来的正主反倒对全系统隐身；再往后编辑器保存也落进了错的那份，
    两篇正文就此分叉。闸门在这里拦下，比任何"事后认出孪生"都便宜。
    """
    r = write("chapters/chapter_00001.md", "# 开局\n\n模型按编号拼出来的第二份")

    assert not r.success
    assert "chapter_00001_开局.md" in r.error, "报错必须给出真名，否则模型只会再猜第三种拼法"
    assert not (project / "chapters" / "chapter_00001.md").exists(), "一个字都不许落盘"
    # 正主原封不动
    assert (project / "chapters" / "chapter_00001_开局.md").read_text(
        encoding="utf-8"
    ) == render("开局", "他推开门，走进雨里。")


def test_writing_the_real_file_is_still_allowed(project):
    """规则 3 不许顺手把正路堵死：往真名那份写，照常成功。"""
    r = write("chapters/chapter_00001_开局.md", "# 开局\n\n换了正文")

    assert r.success
    assert "换了正文" in (project / "chapters" / "chapter_00001_开局.md").read_text(
        encoding="utf-8"
    )


def test_edit_file_refuses_existing_orphan(project):
    """已经躺在盘上的孤儿也不给继续写：修它只会让它继续隐身。"""
    orphan = project / "chapters" / "chapter_00000.md"
    orphan.write_text(render("序章 新地平线", "原正文"), encoding="utf-8")

    r = edit("chapters/chapter_00000.md", "原正文", "改后的正文")

    assert not r.success
    assert "create_chapter" in r.error
    assert orphan.read_text(encoding="utf-8") == render("序章 新地平线", "原正文")


def test_non_chapter_files_are_not_gated(project):
    """闸门只管"会被索引当成章节"的名字：chapters/notes.md 不是章节，照写。"""
    assert write("chapters/notes.md", "写作笔记").success
    assert write(".novelai/tracking/context.md", "写到第 1 章").success
    assert (project / "chapters" / "notes.md").read_text(encoding="utf-8") == "写作笔记"


# ==================== 2. 编号不许自己数 ====================


def test_write_file_refuses_inventing_a_number(project):
    """凭空造一章未登记的编号：拒。发号是 chapters.json 的活。"""
    r = write("chapters/chapter_00009_新章.md", "自增出来的章")

    assert not r.success
    assert "create_chapter" in r.error
    assert not (project / "chapters" / "chapter_00009_新章.md").exists()


def test_write_file_refuses_clobbering_another_number(project):
    """撞号比孤儿更贵：那一章的正文会被整篇换掉。"""
    r = write("chapters/chapter_00001_开局.md", "被误覆盖的正文")

    assert r.success  # 已登记的章，改正文是正当动作
    assert ChapterManifest(project).chapter_nos() == [1]


def test_registered_but_missing_file_can_be_written_back(project):
    """ghost（清单有、文件没了）要能就地重建，闸门不能把人锁在门外。"""
    (project / "chapters" / "chapter_00001_开局.md").unlink()

    assert write("chapters/chapter_00001_开局.md", "找回来的正文").success


def test_write_file_still_edits_registered_chapter(project):
    r = write("chapters/chapter_00001_开局.md", "# 开局\n\n改过的正文")

    assert r.success
    assert r.data["chapter_no"] == 1 and r.data["chapter_id"] == "chapter_00001"
    assert "改过的正文" in (project / "chapters" / "chapter_00001_开局.md").read_text(
        encoding="utf-8"
    )


# ==================== 3. 索引侧：跳过它，但要报出来 ====================


def test_scan_reports_unresolved_file(project):
    (project / "chapters" / "chapter_00000.md").write_text(render("序章", "正文"), encoding="utf-8")

    idx = ChapterIndex(project)
    problems = idx.problems()

    assert problems["unresolved"] == ["chapter_00000.md"]
    # 好章照常可见：一个来历不明的文件不该让整本书读不出来
    assert [e.chapter_no for e in idx.entries()] == [1]
    assert idx.total() == 1


def test_reconcile_never_gives_the_orphan_a_fake_identity(project):
    """补齐只认真解析出来的编号：把 0 登记进去就是伪造身份。"""
    (project / "chapters" / "chapter_00000.md").write_text(render("序章", "正文"), encoding="utf-8")

    assert ChapterIndex(project).reconcile()["added"] == []
    assert ChapterManifest(project).chapter_nos() == [1]


def test_chapter_count_facade_excludes_the_orphan(project):
    """侧栏「共 N 章」走门面计数。`len(glob("chapter_*.md"))` 会把孤儿数成一章，
    于是章数比列表/检索/L1 看到的多 1，覆盖率也跟着失真。"""
    from app.novel_services import chapter_utils

    (project / "chapters" / "chapter_00000.md").write_text(render("序章", "正文"), encoding="utf-8")
    (project / "chapters" / "notes.md").write_text("笔记", encoding="utf-8")

    assert chapter_utils.total_chapters(project) == 1


# ==================== 4. create_chapter：发号方归位 ====================


def make_chapter(title: str, content: str = "", at_order=None):
    return asyncio.run(
        _create_chapter_fn(title=title, content=content, at_order=at_order)
    )


def test_create_chapter_allocates_names_and_registers(empty_project):
    """全新作品：编号从 1 起连续发放，文件名带标题投影，顺序表认账。"""
    first = make_chapter("新地平线", "正文一")
    second = make_chapter("开棺", "正文二")

    assert first.success and second.success
    assert (first.data["chapter_no"], second.data["chapter_no"]) == (1, 2)
    assert first.data["chapter_id"] == format_id(1)
    names = sorted(p.name for p in (empty_project / "chapters").iterdir())
    assert names == ["chapter_00001_新地平线.md", "chapter_00002_开棺.md"]
    assert ChapterManifest(empty_project).chapter_nos() == [1, 2]
    body = (empty_project / "chapters" / "chapter_00001_新地平线.md").read_text(encoding="utf-8")
    assert body.startswith("# 新地平线\n\n正文一")


def test_create_chapter_inserts_prologue_before_chapter_one(project):
    """这次真正缺的能力：把序章插到第 1 章之前，还拿不到一个合法编号。"""
    r = make_chapter("序章 新地平线", "飞船起锚。", at_order=1)

    assert r.success
    assert r.data["order"] == 1
    assert ChapterManifest(project).chapter_nos() == [2, 1]

    entries = ChapterIndex(project).entries()
    assert [(e.order, e.title) for e in entries] == [(1, "序章 新地平线"), (2, "开局")]
    assert all(e.registered for e in entries)


def test_created_chapter_can_then_be_written(project):
    """闭环：create_chapter 给出的路径，write_file 必须接得住，否则闸门把人堵死。"""
    r = make_chapter("第二章", "旧正文")

    path = r.data["file_path"]
    assert write(path, "# 第二章\n\n新正文").success
    assert "新正文" in (project / path).read_text(encoding="utf-8")


def test_create_chapter_never_reuses_a_number(project):
    ChapterStore(project).delete(1)
    r = make_chapter("全新第一章", "换了本书")

    assert r.success
    assert r.data["chapter_no"] == 2
    assert r.data["chapter_id"] == format_id(2)


def test_create_chapter_rejects_bad_input(project):
    assert not make_chapter("").success
    assert not make_chapter("  ").success
    assert not make_chapter("第二章", "# 第二章\n\n正文").success  # 不收两个 H1
    assert not (project / "chapters" / "chapter_00002_第二章.md").exists()
    assert ChapterManifest(project).chapter_nos() == [1]  # 非法入参不消耗编号
