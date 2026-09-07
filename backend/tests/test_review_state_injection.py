"""读侧状态注入 —— 审阅模式扣住了 AI 的写，必须补偿它的读。

不注入会怎样：模型提交完提案再回去读同一章，读到的是磁盘原文，于是判定"刚才那次
没写进去"、原样重提一遍 —— 提案库里多出近似重复的一份，作者要连点两次采纳。
同理，search_chapters / grep 逐章读磁盘，待审改动天生搜不到，而"没搜到"会被模型
当成"书里没有"，接着新增一条正好撞上待审改动的设定。

这里锁四件事：
1. 无待审项时**一个字都不注入**（这条注解常驻读路径的前提）。
2. 注入的是**状态**，不是内容 —— data 里不得多出任何字段，content 必须仍是磁盘原文。
3. 同一条事实由 pending_review_note 一处措辞，四个调用点不得各写一份文案。
4. 计数只认「这一处还落不落得了地」：作者改在别处不许让待审项凭空消失，H1 的加/剥也不许。
"""

import asyncio

import pytest

from app.services.chapter.chapter_proposal import (
    ChapterProposalStore,
    pending_review_note,
    unmerged_review_note,
)
from app.services.chapter.chapter_text import render
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _glob_fn, _grep_fn, _read_file_fn
from app.tools.knowledge import search_tools
from app.tools.knowledge.deslop_tool import deslop_chapter

BODY = "他推开门，走进雨里。\n\n石棺内侧刻着一行不该存在的字。"
NEW_BODY = "他推开门。\n\n棺盖上贴着一枚崭新的封条。"

CID = "chapter_00001"
CHAPTER_RELPATH = "chapters/chapter_00001_开棺.md"


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一部有一章真实正文的作品，同时把三条读路径都指向它。"""
    from app.services.project.project_context import project_context

    (tmp_path / "chapters").mkdir(parents=True)
    (tmp_path / CHAPTER_RELPATH).write_text(render("第一章 开棺", BODY), encoding="utf-8")

    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def seed(project, chapter_no=1, old_body=BODY, new_body=NEW_BODY):
    """直接往提案库里放一份待审改动（走 store，不经过写入闸门）。

    这里必须硬断言：create() 在内容签名为空或被去重时**静默返回 None**。少了这道闸，
    上面每一个用例都会因为"根本没有待审项"而空过，测试全绿却什么都没验。
    """
    proposal = ChapterProposalStore(project).create(
        chapter_no, old_body, new_body, source_tool="write_file"
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出提案"
    return proposal


class TestNoteIsQuietWhenNothingIsPending:
    def test_no_proposals_no_words(self, book):
        assert pending_review_note(book, 1, "任意文本\n") == ""

    def test_no_chapter_no_no_words(self, book):
        """非章节文件没有 chapter_no，也就没有"这一章有待审"这回事。"""
        assert pending_review_note(book, None, "任意文本\n") == ""

    def test_empty_project_stays_quiet(self, book):
        assert unmerged_review_note(book) == ""

    def test_read_file_on_a_clean_chapter_has_no_marker(self, book):
        res = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        assert res.success
        assert "📝" not in res.message


class TestPerChapterNote:
    def test_it_names_the_counts_and_says_it_did_not_land(self, book):
        seed(book)
        note = pending_review_note(book, 1, render("第一章 开棺", BODY))
        assert "1 份待审提案" in note
        assert "尚未生效" in note
        assert "磁盘原文" in note
        assert "别再提交同一处改动" in note

    def test_hunk_count_across_several_proposals(self, book):
        seed(book)
        seed(book, old_body=BODY, new_body="完全另一套改法。\n\n还有一段。")
        note = pending_review_note(book, 1, render("第一章 开棺", BODY))
        assert "2 份待审提案" in note

    def test_author_editing_another_paragraph_keeps_the_pending_count(self, book):
        """作者在这一章**别处**补了一段：那处改动照样落得了地，注解就必须照旧报它。

        曾经的判据是整章指纹 —— 这种情形会被算成"对不上、系统会自动回收"，于是模型
        以为不用管、作者打开正文也看不见，改动就这么从两边同时消失了。
        """
        seed(book)
        edited = render("第一章 开棺", BODY + "\n\n作者后来又补了一句。")
        (book / CHAPTER_RELPATH).write_text(edited, encoding="utf-8")

        note = pending_review_note(book, 1, edited)

        assert "1 份待审提案" in note, "作者改在别处，不该把这一份从账上抹掉"
        # 回收的说法已经随判据一起作废：现在没有"对不上但先摆着"这一类
        assert "对不上" not in note and "回收" not in note

    def test_h1_is_not_mistaken_for_a_changed_chapter(self, book):
        """提案碰的是不含 H1 的正文：传整份文件和只传正文必须得出同一句注解。

        必须硬断言那句注解**非空** —— 只比"两边相等"的话，函数压根没数到任何东西
        （两边都空）也能通过。
        """
        seed(book)
        whole = render("第一章 开棺", BODY)
        body_only = whole.split("\n", 1)[1].lstrip("\n")

        note = pending_review_note(book, 1, whole)

        assert note == pending_review_note(book, 1, body_only)
        assert "1 份待审提案" in note


class TestSearchToolsSayWhyTheyFoundNothing:
    def test_the_project_wide_note_counts_chapters_and_proposals(self, book):
        seed(book)
        note = unmerged_review_note(book)
        assert "1 章共 1 份" in note
        assert "搜不到不等于书里没有" in note

    def test_chapter_search_zero_hit_carries_it(self, book):
        seed(book)
        res = asyncio.run(search_tools.search_chapters(query="这个词全书都没有"))
        assert res.success
        assert res.data["total"] == 0
        assert "搜不到不等于书里没有" in res.message

    def test_grep_zero_hit_after_a_real_read_carries_it(self, book):
        seed(book)
        res = asyncio.run(_grep_fn(pattern="〇〇不可能出现的词〇〇"))
        assert res.success and res.data["count"] == 0
        assert "已完整搜索 1 个文件" in res.message
        assert "搜不到不等于书里没有" in res.message

    def test_grep_that_read_nothing_does_not_blame_the_queue(self, book):
        """一个文件都没读就提"待审队列"，是把模型的注意力往错方向带。"""
        seed(book)
        res = asyncio.run(_grep_fn(pattern="开棺", glob_pattern="*.xyz"))
        assert res.success and res.data["count"] == 0
        assert "一个字都没读" in res.message
        assert "搜不到不等于书里没有" not in res.message

    def test_glob_is_left_alone(self, book):
        """glob 的 0 命中说的是"模式没匹配上"，语义与检索不同，不该混进同一套话术。"""
        seed(book)
        res = asyncio.run(_glob_fn(pattern="*.xyz"))
        assert res.success
        assert "搜不到不等于书里没有" not in res.message


class TestReadPathsStayHonest:
    def test_read_file_content_is_still_what_is_on_disk(self, book):
        """注入只碰 message。把待审内容混进 content 就是造合并稿，那是另一条路。"""
        seed(book)
        on_disk = (book / CHAPTER_RELPATH).read_text(encoding="utf-8")

        res = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))

        assert "棺盖上贴着" not in res.data["content"], "待审的新文字不许进正文"
        for line in on_disk.splitlines():
            if line.strip():
                assert line in res.data["content"]

    def test_read_file_gains_no_extra_fields(self, book):
        res_clean = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        seed(book)
        res_pending = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))

        assert res_clean.data.keys() == res_pending.data.keys(), (
            "有未生效提案时不得多出字段：提案状态是给用户看的注解，不是接口数据"
        )

    def test_deslop_report_says_it_evaluated_the_disk_copy(self, book):
        seed(book)
        res = asyncio.run(deslop_chapter(chapter_id=CID))
        assert res.success
        assert "尚未生效" in res.message

    def test_deslop_data_shape_is_unchanged(self, book):
        clean = asyncio.run(deslop_chapter(chapter_id=CID))
        seed(book)
        with_note = asyncio.run(deslop_chapter(chapter_id=CID))

        assert clean.data.keys() == with_note.data.keys()

    def test_one_sentence_backs_both_read_paths(self, book):
        """措辞必须只有一个出处，否则两处迟早各说一套。"""
        seed(book)
        expected = pending_review_note(book, 1, render("第一章 开棺", BODY))

        read = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        slop = asyncio.run(deslop_chapter(chapter_id=CID))

        assert expected.strip() in read.message
        assert expected.strip() in slop.message
