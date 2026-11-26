"""读侧状态注入 —— 改动当场落盘之后，注解补的是"还没被作者处置"这件事。

⚠️ 2026-11-10 语义翻面。旧语义在这里钉的是另一组事实（"审阅模式扣住了 AI 的写，必须补偿
它的读"：模型读回来看到磁盘原文，于是判定没写进去、原样重提一遍）。那个洞随闸门一起没了 ——
它读回来的就是自己刚写进去的字。今天这一节补的是**另一件**模型零成本查不到、查错代价又大的事：
这些字虽然在场，却**还没被作者逐处收下**，随时可能被逐处退回原文。

于是本文件锁四件事：
1. 无未处置项时**一个字都不注入**（这条注解常驻读路径的前提）。
2. 注入的是**状态**，不是内容 —— data 里不得多出任何字段，content 必须就是磁盘上那份
   （既不把"退回之后的合并稿"塞进去，也不许把已落盘的改动藏起来）。
3. 同一条事实由 `pending_review_note` 一处措辞，各调用点不得各写一份文案。
4. 计数只认「这一处还**退不退得回去**」：作者改在别处不许让账目凭空消失，H1 的加/剥也不许。

**整类删掉的旧用例**（新语义下没有任何对应事实）：`TestSearchToolsSayWhyTheyFoundNothing`
—— 它钉的是"待审提案不在正文里，所以逐章检索搜不到，必须告诉模型'搜不到不等于书里没有'"。
改动当场落盘之后正文就是全部真相，那句话会让模型对一次干净的"全书都没有"凭空多绕一圈；
`unmerged_review_note` 这个函数也随之删除。（grep「一个字都没读 vs 已完整搜索 N 个文件」那条
诚实性判据本身还在，由 `tests/test_file_tools_glob.py` 钉。）

夹具（`seed`）**必须先把 landed_body 真写进章节文件再记账**：只登记不写盘造的是一条指向
"盘上不存在的内容"的假账，而这里每一条断言都要经过按"此刻盘上的正文"回收的读取路径
（`prune_unapplicable` / `pending_review_summary`）—— 假账会在读的那一刻被摘光，
用例会绿成"根本没有未处置项"，什么也没验。
"""

import asyncio

import pytest

from app.services.chapter.chapter_proposal import (
    ChapterProposalStore,
    pending_review_note,
)
from app.services.chapter.chapter_text import body_of, render
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _read_file_fn
from app.tools.knowledge.deslop_tool import deslop_chapter

BODY = "他推开门，走进雨里。\n\n石棺内侧刻着一行不该存在的字。"
NEW_BODY = "他推开门。\n\n棺盖上贴着一枚崭新的封条。"
AI_ADDED_PARA = "AI 又补在结尾的一段。"

CID = "chapter_00001"
CHAPTER_RELPATH = "chapters/chapter_00001_开棺.md"


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一部有一章真实正文的作品，同时把读路径都指向它。"""
    from app.services.project.project_context import project_context

    (tmp_path / "chapters").mkdir(parents=True)
    (tmp_path / CHAPTER_RELPATH).write_text(render("第一章 开棺", BODY), encoding="utf-8")

    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def disk(project) -> str:
    """这一章此刻在盘上的整份文本（含 H1）—— 注解与回收判据读的就是它。"""
    return (project / CHAPTER_RELPATH).read_text(encoding="utf-8")


def seed(project, landed_body=NEW_BODY, chapter_no=1):
    """AI 把这一章**落盘成了** `landed_body`，并留下一条未处置账目（不经过工具层）。

    这里必须硬断言：`record_landed_change` 在"改前 == 改后"时**静默返回 None**。少了这道闸，
    下面每一个用例都会因为"根本没有未处置项"而空过，测试全绿却什么都没验。
    """
    path = project / CHAPTER_RELPATH
    prev_body = body_of(path.read_text(encoding="utf-8"))
    path.write_text(render("第一章 开棺", landed_body), encoding="utf-8")

    proposal = ChapterProposalStore(project).record_landed_change(
        chapter_no,
        prev_body=prev_body,
        landed_body=landed_body,
        source_tool="write_file",
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出账目"
    return proposal


class TestNoteIsQuietWhenNothingIsPending:
    def test_no_accounts_no_words(self, book):
        assert pending_review_note(book, 1, "任意文本\n") == ""

    def test_no_chapter_no_no_words(self, book):
        """非章节文件没有 chapter_no，也就没有"这一章有未处置改动"这回事。"""
        assert pending_review_note(book, None, "任意文本\n") == ""

    def test_read_file_on_a_clean_chapter_has_no_marker(self, book):
        res = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        assert res.success
        assert "📝" not in res.message


class TestPerChapterNote:
    def test_it_names_the_counts_and_says_it_landed(self, book):
        seed(book)

        note = pending_review_note(book, 1, disk(book))

        assert "1 份" in note and "尚未处置" in note
        assert "已经写进正文" in note, "注解必须说改动**已在正文里**，不是旧那句'尚未生效'"
        assert "撤销回原文" in note, "还得说清作者随时能把它撤销回原文，别把这版当定稿往下盖"
        # 旧语义那两句在新语义下是谎话：读到它模型会原样再写一遍，账上因此多挂一份互斥的改动
        assert "尚未生效" not in note and "磁盘原文" not in note

    def test_counts_across_several_accounts(self, book):
        seed(book)
        seed(book, landed_body=f"{NEW_BODY}\n\n{AI_ADDED_PARA}")

        note = pending_review_note(book, 1, disk(book))

        assert "2 份" in note, "两次落盘各记一条，都还等着作者处置"
        assert "共 3 处" in note, "份数与处数不是一回事：一处账可能有好几处改动"

    def test_author_editing_another_paragraph_keeps_the_pending_count(self, book):
        """作者在这一章**别处**补了一段：那几处照样退得回去，注解就必须照旧报它。

        曾经的判据是整章指纹 —— 这种情形会被算成"对不上、系统会自动回收"，于是模型
        以为不用管、作者打开正文也看不见，改动就这么从两边同时消失了。
        """
        proposal = seed(book)
        edited = render("第一章 开棺", f"{NEW_BODY}\n\n作者后来又补了一句。")
        (book / CHAPTER_RELPATH).write_text(edited, encoding="utf-8")

        note = pending_review_note(book, 1, edited)

        assert "1 份" in note, "作者改在别处，不该把这一份从账上抹掉"
        assert body_of(edited).endswith("作者后来又补了一句。")
        assert proposal.hunks[0].old == ("他推开门。",), "作者补的那一段不该改掉账上记的现文"

    def test_h1_is_not_mistaken_for_a_changed_chapter(self, book):
        """账目碰的是不含 H1 的正文：传整份文件和只传正文必须得出同一句注解。

        必须硬断言那句注解**非空** —— 只比"两边相等"的话，函数压根没数到任何东西
        （两边都空）也能通过。
        """
        seed(book)
        whole = disk(book)
        body_only = body_of(whole)

        note = pending_review_note(book, 1, whole)

        assert note == pending_review_note(book, 1, body_only)
        assert "1 份" in note


class TestReadPathsStayHonest:
    def test_read_file_content_is_exactly_what_is_on_disk(self, book):
        """注入只碰 message。content 既不塞"退回之后的合并稿"，也不藏已经落盘的改动。"""
        seed(book)
        on_disk = disk(book)

        res = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))

        assert "棺盖上贴着" in res.data["content"], "已落盘的改动必须读得到（AI 不失忆的前提）"
        assert "石棺内侧刻着" not in res.data["content"], "被改掉的原文不该从账本里回填进正文"
        for line in on_disk.splitlines():
            if line.strip():
                assert line in res.data["content"]

    def test_read_file_gains_no_extra_fields(self, book):
        res_clean = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        seed(book)
        res_pending = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))

        assert res_clean.data.keys() == res_pending.data.keys(), (
            "有未处置账目时不得多出字段：账目状态是给用户看的注解，不是接口数据"
        )

    def test_deslop_report_says_it_evaluated_the_disk_copy(self, book):
        """这份报告评的就是盘上那份稿子 —— 而稿子里有作者还没处置的 AI 改动，必须说一句。"""
        seed(book)

        res = asyncio.run(deslop_chapter(chapter_id=CID))

        assert res.success
        assert "尚未处置" in res.message

    def test_deslop_data_shape_is_unchanged(self, book):
        clean = asyncio.run(deslop_chapter(chapter_id=CID))
        seed(book)
        with_note = asyncio.run(deslop_chapter(chapter_id=CID))

        assert clean.data.keys() == with_note.data.keys()

    def test_one_sentence_backs_both_read_paths(self, book):
        """措辞必须只有一个出处，否则两处迟早各说一套。"""
        seed(book)
        expected = pending_review_note(book, 1, disk(book))

        read = asyncio.run(_read_file_fn(file_path=CHAPTER_RELPATH))
        slop = asyncio.run(deslop_chapter(chapter_id=CID))

        assert expected.strip() in read.message
        assert expected.strip() in slop.message
