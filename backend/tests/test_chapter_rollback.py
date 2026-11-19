"""章节回撤与版本标注 —— 把"某一版写回正文"这根断掉的线接上。

回撤对写小说比对写代码更重要：代码有编译器和 git 兜底，稿子改坏了往往是作者写到
三章之后才发现语气不对。快照一直在存，缺的是出口 —— 端点、恢复之前那一步保护，
以及"这一版改了什么"的一句话。

锁四件事：
1. 回撤**先保住当前稿**再写回目标版 —— 回撤本身绝不能是一个不可回撤的动作。
2. 目标版不删：退回去之后还能继续往前后往后退。
3. 快照含 H1、save_content 收的是不含 H1 的正文，中间的剥离必须对得上，
   否则一次回撤要么把标题吃掉、要么多出一行标题。
4. label / note 只有作者能写，且必须原样出现在版本列表接口里 —— 前端的入口靠它。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.project.project_context import project_context

CID = "chapter_00001"
CHAPTER_FILE = Path("chapters") / "chapter_00001_开局.md"


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一章，手上是第三稿；v2 = 第一稿、v3 = 第二稿。

    每次保存都带 force_version：不带的话 user_edit 那个 60 秒去重窗口会把
    第二、三次保存的快照合并掉，版本号就不是确定的了。
    """
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    for text in ("第一稿", "第二稿", "第三稿"):
        call(api.save_chapter_content(api.SaveChapterRequest(
            chapter_id=CID, content=text, force_version=True
        )))
    return tmp_path


def body(project) -> str:
    return (project / CHAPTER_FILE).read_text(encoding="utf-8")


def versions(project):
    return {v["version"]: v for v in ChapterVersionManager(project).list_versions(CID)}


def rollback(target_version, chapter_id=CID):
    return call(api.post_chapter_rollback(api.ChapterRollbackRequest(
        chapter_id=chapter_id, version=target_version
    )))


class TestRollback:
    def test_writes_the_target_version_back_into_the_chapter(self, book):
        res = rollback(2)

        assert body(book) == "# 开局\n\n第一稿"
        assert res["restored_version"] == 2 and res["word_count"] == 3

    def test_the_draft_it_replaced_is_preserved_first(self, book):
        """本文件的主案：先存当前稿，再覆盖。点错一次不该永久丢掉手上这稿。"""
        rollback(2)

        protected = [v for v in versions(book).values() if v["source"] == "pre_rollback"]
        assert len(protected) == 1, "回撤要留下一版保护快照"
        assert "第三稿" in ChapterVersionManager(book).get_version_content(
            CID, protected[0]["version"]
        ), "那一版必须就是回撤之前的当前稿"

    def test_the_returned_number_is_that_protected_version(self, book):
        """返回 saved_current_version 是给作者看的"你原来那版还在，是 v几"。"""
        res = rollback(2)

        assert res["saved_current_version"] == max(versions(book))
        assert versions(book)[res["saved_current_version"]]["source"] == "pre_rollback"

    def test_the_target_version_survives_the_rollback(self, book):
        """目标版不删：退到 v2 之后还能再退到 v1，也能一路退回 v3。"""
        rollback(2)
        assert 2 in versions(book), "被退回的那一版不该从历史里消失"

        rollback(3)
        assert body(book) == "# 开局\n\n第二稿"

    def test_the_title_survives(self, book):
        """快照是整份文件（含 H1），写回时剥成正文；剥错方向会多出一行标题。"""
        rollback(2)

        assert body(book).startswith("# 开局\n\n"), "H1 只有一个，且还在第一行"
        assert body(book).count("# 开局") == 1

    def test_missing_version_is_404_and_writes_nothing(self, book):
        before = body(book)

        with pytest.raises(HTTPException) as exc:
            rollback(99)

        assert exc.value.status_code == 404
        assert body(book) == before, "版本不存在时一个字都不该动"

    def test_a_few_rolls_back_and_forth_never_lose_a_draft(self, book):
        """来回退三次，每一版都还在：回撤不是消耗品。"""
        rollback(2)
        rollback(3)
        rollback(2)

        sources = [v["source"] for v in versions(book).values()]
        assert sources.count("pre_rollback") == 3
        assert sources.count("manual_save") == 3, "回撤不得覆盖掉原有的任何一版"

    def test_pre_rollback_lands_in_the_milestone_tier(self, tmp_path):
        """保护快照要落在 AI 那一档：它稀疏而值钱，不该被作者连打几下字挤掉。

        判据是反着写的（"不是编辑器产出的就算里程碑"），所以新来源不登记也不会
        掉回手改档 —— 这条断言钉住的就是那个"忘了登记"的口子。
        """
        mgr = ChapterVersionManager(tmp_path, max_versions=1, max_milestones=5)
        mgr.save_version(CID, "手改一\n", source="user_edit")
        mgr.save_version(CID, "手改二\n", source="user_edit")
        mgr.save_version(CID, "回撤前的稿\n", source="pre_rollback")
        mgr.save_version(CID, "手改三\n", source="user_edit")

        assert mgr.get_version_content(CID, 3) == "回撤前的稿\n"


class TestAnnotate:
    def test_label_and_note_show_up_in_the_version_list(self, book):
        """前端只有一个入口：列表接口带不回来，作者写了也等于没写。"""
        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, label="定稿", note="把人物动机改对了"
        )))

        listed = versions(book)[2]
        assert listed["label"] == "定稿" and listed["note"] == "把人物动机改对了"

    def test_passing_one_field_leaves_the_other_untouched(self, book):
        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, note="先写说明"
        )))
        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, label="投稿版"
        )))

        listed = versions(book)[2]
        assert listed["label"] == "投稿版" and listed["note"] == "先写说明"

    def test_empty_string_clears_it(self, book):
        """清空是"作者改主意了"，不是"这个字段别动"，所以必须是另一个值。"""
        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, label="定稿"
        )))
        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, label=""
        )))

        assert versions(book)[2]["label"] == ""

    def test_overlong_label_is_refused_rather_than_truncated(self, book):
        """截断会在列表里显示成看不懂的半截；当场拒掉才有机会改。"""
        with pytest.raises(HTTPException) as exc:
            call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
                chapter_id=CID, version=2, label="标" * 21
            )))

        assert exc.value.status_code == 400
        assert "20" in exc.value.detail

    def test_missing_version_is_404(self, book):
        with pytest.raises(HTTPException) as exc:
            call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
                chapter_id=CID, version=99, label="定稿"
            )))

        assert exc.value.status_code == 404

    def test_giving_nothing_is_a_400_not_a_silent_success(self, book):
        with pytest.raises(HTTPException) as exc:
            call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
                chapter_id=CID, version=2
            )))

        assert exc.value.status_code == 400

    def test_versions_get_the_fields_only_when_the_author_writes_them(self, book):
        """系统不代填：save_version 一个 note/label 都不该凭空造出来。"""
        fresh = versions(book)

        assert all("label" not in v and "note" not in v for v in fresh.values()), \
            "机器编出来的「改动说明」会被当成作者写的话读"

    def test_annotation_does_not_touch_the_chapter_text(self, book):
        """标注只改 manifest。"""
        before = body(book)

        call(api.put_chapter_version_annotate(api.ChapterVersionAnnotateRequest(
            chapter_id=CID, version=2, label="定稿"
        )))

        assert body(book) == before
        manifest = json.loads(
            (Path(book) / ".novelai" / "chapter_versions" / CID / "manifest.json")
            .read_text(encoding="utf-8")
        )
        assert [v["version"] for v in manifest["versions"]] == sorted(versions(book))
