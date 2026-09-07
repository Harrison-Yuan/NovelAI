"""定稿（钉住版本）—— 让作者说一句"这一版别弄丢"真的算数。

原故障有两层，第二层是我在上一轮引入的：
1. 只有"来源 + 时间"决定一版活多久。作者给某版写了 label 之后，它照样会随时间衰减、
   照样会被 AI 改写挤掉 —— 也就是说"定稿"这个动作此前一直是假动作。
2. 光有 label 不够：那是自由文本，改个名字顺手就解除了保护。所以保护位（pinned）与
   名字（label）必须各存各的。

锁的几件事：
- 钉住的版本**不进任何一条淘汰曲线**（衰减、溢出都不碰它），而它旁边的版本照旧会被丢。
- 定稿钉的是**磁盘上现在这一份**，不是 save_content 那种"被覆盖掉的上一稿"。
- 与最新快照一字不差时只钉不存：不新建重复快照、不多占名额。
- 名额到顶是**拒绝并说明**，绝不自动解钉谁 —— 悄悄丢定稿等于骗作者说保护过了。
- label 与 pinned 各管各的；系统不代填任何一句"这是定稿"。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.novel_services.data.chapter_version_manager import (
    ChapterVersionManager,
    PinnedLimitReached,
)
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.project.project_context import project_context

CID = "chapter_00001"
CHAPTER_FILE = Path("chapters") / "chapter_00001_开局.md"
VERSIONS_SUBPATH = Path(".novelai") / "chapter_versions"


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一章，手上是"第三稿"，且刚刚保存过（最新快照与磁盘正文一字不差）。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="第三稿", force_version=True
    )))
    return tmp_path


def body(project) -> str:
    return (project / CHAPTER_FILE).read_text(encoding="utf-8")


def mgr(project) -> ChapterVersionManager:
    return ChapterVersionManager(project)


def versions(project):
    return {v["version"]: v for v in mgr(project).list_versions(CID)}


def raw_manifest(project):
    path = project / VERSIONS_SUBPATH / CID / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot_files(project):
    return sorted(
        p.name for p in (project / VERSIONS_SUBPATH / CID).glob("v*.md")
    )


def finalize(label=None):
    return call(api.post_chapter_finalize(
        api.ChapterFinalizeRequest(chapter_id=CID, label=label)
    ))


def annotate(**kw):
    return call(api.put_chapter_version_annotate(
        api.ChapterVersionAnnotateRequest(**{"chapter_id": CID, **kw})
    ))


def age(project, day_offsets):
    """把已有版本按顺序变旧（改盘上的时间戳，判据读的就是它）"""
    path = project / VERSIONS_SUBPATH / CID / "manifest.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    import time

    now = time.time()
    for meta, days in zip(raw["versions"], day_offsets):
        meta["timestamp"] = int(now - days * 86400)
    path.write_text(json.dumps(raw), encoding="utf-8")


class TestPinnedNeverEvicted:
    """钉住的全部意义是"作者说过这版不许丢"，所以它必须压过两条曲线。"""

    def test_a_pinned_editor_version_survives_time_decay(self, tmp_path):
        m = ChapterVersionManager(tmp_path)
        for i in range(6):
            m.save_version(CID, f"手改 {i}\n", source="user_edit")
        m.annotate(CID, 2, pinned=True)
        age(tmp_path, [1.5, 1.5, 2.5, 2.5, 3.5, 3.5])

        m.save_version(CID, "今天这版\n", source="user_edit")

        kept = [v["version"] for v in m.list_versions(CID)]
        assert 2 in kept, "钉住的那版正是衰减想归并掉的那一版"
        assert m.get_version_content(CID, 2) == "手改 1\n"

    def test_its_neighbours_still_decay_normally(self, tmp_path):
        """钉住一版不等于冻住整档：旁边那些照旧按时间归并。"""
        m = ChapterVersionManager(tmp_path)
        for i in range(6):
            m.save_version(CID, f"手改 {i}\n", source="user_edit")
        m.annotate(CID, 2, pinned=True)
        age(tmp_path, [1.5] * 6)

        m.save_version(CID, "今天这版\n", source="user_edit")

        assert [v["version"] for v in m.list_versions(CID)] == [2, 6, 7], \
            "同一天里只留最后一版（v6），外加钉住的 v2 与今天这版"

    def test_a_pinned_milestone_survives_the_overflow_cap(self, tmp_path):
        m = ChapterVersionManager(tmp_path, max_milestones=2)
        m.save_version(CID, "最早那份 AI 前的稿\n", source="pre_write_backup")
        m.annotate(CID, 1, pinned=True)
        for i in range(4):
            m.save_version(CID, f"后来的 AI 前备份 {i}\n", source="pre_write_backup")

        assert m.get_version_content(CID, 1) == "最早那份 AI 前的稿\n"
        assert len(m.list_versions(CID)) == 3, "钉住的那版不占 max_milestones 的额度"


class TestFinalizeAction:
    def test_it_pins_the_text_on_disk_not_the_previous_draft(self, book):
        """本文件的主案：定稿不能走 save_content。

        那条路的 _backup 存的是"被这次写入覆盖掉的旧文本"，走它会把定稿钉在上一稿上 ——
        差一版，而且从版本列表上看不出来。
        """
        res = finalize()

        assert res["success"] is True
        assert res["reused"] is False, "最新那一版快照存的是保存前的旧稿，不是定稿"
        assert mgr(book).get_version_content(CID, res["version"]) == body(book)
        assert res["version"] == max(versions(book))

    def test_the_finalized_version_is_pinned_and_typed(self, book):
        res = finalize()

        meta = versions(book)[res["version"]]
        assert meta["source"] == "finalized"
        assert meta["pinned"] is True, "只写 label 不写保护位的话，定稿照样会被衰减掉"

    def test_a_second_finalize_without_changes_reuses_the_snapshot(self, book):
        """刚保存过就定稿：盘上已经有了，别再存一份一字不差的、也别多占一个名额。"""
        first = finalize()
        files = snapshot_files(book)
        second = finalize()

        assert second["reused"] is True
        assert second["version"] == first["version"]
        assert second["pinned_count"] == 1
        assert snapshot_files(book) == files, "复用路径不该新建快照文件"

    def test_finalize_after_new_edits_makes_a_second_final(self, book):
        first = finalize()
        call(api.save_chapter_content(api.SaveChapterRequest(
            chapter_id=CID, content="第三稿，又把结尾改了", force_version=True
        )))
        second = finalize()

        assert second["reused"] is False
        assert second["pinned_count"] == 2
        assert second["version"] != first["version"]
        assert mgr(book).get_version_content(CID, second["version"]).endswith("改了")

    def test_an_empty_label_is_not_backfilled(self, book):
        """留空就什么都不写。"定稿 #1" 那个名字是前端按钉住序号推出来的派生值。"""
        res = finalize()

        assert "label" not in versions(book)[res["version"]]
        assert "定稿" not in (book / VERSIONS_SUBPATH / CID / "manifest.json").read_text()

    def test_a_label_given_by_the_author_is_stored_verbatim(self, book):
        res = finalize(label="投稿版")

        assert versions(book)[res["version"]]["label"] == "投稿版"

    def test_it_does_not_touch_the_chapter_text(self, book):
        before = body(book)

        finalize()

        assert body(book) == before, "定稿只写快照与 manifest，正文一个字不动"

    def test_an_empty_chapter_has_nothing_to_finalize(self, tmp_path, monkeypatch):
        monkeypatch.setattr(project_context, "is_project_open", lambda: True)
        monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
        call(api.create_chapter(api.CreateChapterRequest(title="空章")))

        with pytest.raises(HTTPException) as exc:
            call(api.post_chapter_finalize(
                api.ChapterFinalizeRequest(chapter_id=CID, label=None)
            ))

        assert exc.value.status_code == 400


class TestPinnedQuota:
    """到顶是拒绝，不是"替你丢一个最旧的定稿"。"""

    def test_the_limit_is_visible_and_small(self):
        assert ChapterVersionManager.PINNED_MAX == 30

    def test_pin_at_the_limit_raises_and_costs_no_slot(self, tmp_path):
        m = ChapterVersionManager(tmp_path)
        for i in range(ChapterVersionManager.PINNED_MAX):
            m.save_version(CID, f"第{i}版\n", source="user_edit", pinned=True)

        assert m.pinned_count(CID) == ChapterVersionManager.PINNED_MAX
        with pytest.raises(PinnedLimitReached):
            m.save_version(CID, "超出的一版\n", source="user_edit", pinned=True)
        assert m.pinned_count(CID) == ChapterVersionManager.PINNED_MAX

    def test_a_rejected_save_writes_no_snapshot_file(self, tmp_path):
        """钉不住却已经把正文写出来，会留下一版"看着像定稿"的孤儿。"""
        m = ChapterVersionManager(tmp_path)
        for i in range(ChapterVersionManager.PINNED_MAX):
            m.save_version(CID, f"第{i}版\n", source="user_edit", pinned=True)
        before = snapshot_files(tmp_path)

        with pytest.raises(PinnedLimitReached):
            m.save_version(CID, "超出的一版\n", source="user_edit", pinned=True)

        assert snapshot_files(tmp_path) == before

    def test_repinning_an_already_pinned_version_costs_nothing(self, tmp_path):
        """作者只是顺手又点了一次保存标记，不该被"名额已满"挡下来。"""
        m = ChapterVersionManager(tmp_path)
        for i in range(ChapterVersionManager.PINNED_MAX):
            m.save_version(CID, f"第{i}版\n", source="user_edit", pinned=True)

        assert m.annotate(CID, 1, pinned=True)["pinned"] is True

    def test_unpinning_always_works_and_frees_a_slot(self, tmp_path):
        m = ChapterVersionManager(tmp_path)
        for i in range(ChapterVersionManager.PINNED_MAX):
            m.save_version(CID, f"第{i}版\n", source="user_edit", pinned=True)

        m.annotate(CID, 1, pinned=False)

        assert m.pinned_count(CID) == ChapterVersionManager.PINNED_MAX - 1
        m.save_version(CID, "腾出来的一版\n", source="user_edit", pinned=True)

    def test_endpoint_reports_a_full_quota_in_human_words(self, book):
        """409 + reason：前端要能分清"名额满了"和"出错了"，前者是作者自己能解决的事。"""
        m = mgr(book)
        for i in range(ChapterVersionManager.PINNED_MAX):
            m.save_version(CID, f"钉住的第{i}版\n", source="user_edit", pinned=True)

        with pytest.raises(HTTPException) as exc:
            call(api.post_chapter_finalize(
                api.ChapterFinalizeRequest(chapter_id=CID, label=None)
            ))

        assert exc.value.status_code == 409
        assert exc.value.detail["reason"] == "pinned_limit"
        assert "30" in exc.value.detail["message"]
        assert m.pinned_count(CID) == ChapterVersionManager.PINNED_MAX, "报错不该顺手丢一个定稿"


class TestPinnedViaAnnotate:
    def test_pin_and_unpin_survive_the_version_list(self, book):
        annotate(version=1, pinned=True)
        assert versions(book)[1]["pinned"] is True

        listed = call(api.get_chapter_versions(CID))["versions"]
        assert next(v for v in listed if v["version"] == 1)["pinned"] is True

    def test_unpin_removes_the_key_entirely(self, book):
        """盘上不写 "pinned": false —— 读侧一律 .get()，多余的键是噪声。"""
        annotate(version=1, pinned=True)
        annotate(version=1, pinned=False)

        assert "pinned" not in versions(book)[1]
        assert "pinned" not in raw_manifest(book)["versions"][0]

    def test_pinned_alone_passes_the_nothing_to_change_guard(self, book):
        """只给 pinned 不给 label/note 是一次完整的变化（定稿/取消定稿），必须受理。

        响应里刻意不回 pinned：定稿序号与剩余名额要整张表才算得准，前端本来就是重拉。
        """
        res = annotate(version=1, pinned=True)

        assert res["success"] is True
        assert versions(book)[1]["pinned"] is True

    def test_nailing_protection_does_not_rename_it(self, book):
        """保护位与名字各存各的：钉住不该顺手写 label，改名字也不该顺手解钉。"""
        annotate(version=1, label="改过了")
        annotate(version=1, pinned=True)
        annotate(version=1, label="")

        meta = versions(book)[1]
        assert meta["pinned"] is True, "清空名字不该把保护一起解除"
        assert meta["label"] == ""
        assert "定稿" not in json.dumps(meta, ensure_ascii=False)

    def test_pin_without_label_or_note_is_not_a_400_anymore(self, book):
        """三个字段全不给才是"没有要改的东西"。"""
        with pytest.raises(HTTPException) as exc:
            annotate(version=1)

        assert exc.value.status_code == 400


class TestSourceSplit:
    """改名与采纳 AI 之前的那版，不该混在"手动保存"那一堆里。

    它们既更值钱（是唯一能撤销那次动作的东西）又更稀疏，所以要走里程碑档；
    而且作者翻历史时要能认出"这是改名前那一版"。
    """

    def test_rename_snapshot_says_rename(self, book):
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id=CID, title="新的开局")))

        sources = [v["source"] for v in versions(book).values()]
        assert "rename" in sources, "改名前那一版不该顶着一个 manual_save 的名字"
        # 投影文件按新标题重命名，所以这里读的是另一个路径
        renamed = (book / "chapters" / "chapter_00001_新的开局.md").read_text(encoding="utf-8")
        assert renamed.startswith("# 新的开局")

    def test_rename_snapshot_is_in_the_milestone_tier(self, book):
        """档位不能只靠约定：把它灌进手改档，作者敲几下字就能把这份备份挤掉。"""
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id=CID, title="新的开局")))
        renamed = [v for v in versions(book).values() if v["source"] == "rename"][0]

        m = ChapterVersionManager(book, max_versions=1, max_milestones=5)
        for i in range(8):
            m.save_version(CID, f"手改{i}\n", source="user_edit")

        assert m.get_version_content(CID, renamed["version"]) is not None

    def test_accepting_a_proposal_marks_the_original_draft(self, book):
        store = ChapterProposalStore(book)
        proposal = store.create(1, body(book).split("\n\n", 1)[-1], "第三稿，改好了", "test")
        assert proposal is not None

        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=proposal.id, hunk_ids=None
        )))

        sources = [v["source"] for v in versions(book).values()]
        assert "pre_accept" in sources, \
            "采纳前那一版是「AI 要改掉的原稿」，标成 manual_save 就找不回来了"

    def test_pre_accept_snapshot_holds_the_pre_accept_text(self, book):
        store = ChapterProposalStore(book)
        original = body(book)
        proposal = store.create(1, "第三稿", "第三稿，改好了", "test")

        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=proposal.id, hunk_ids=None
        )))

        protected = [v for v in versions(book).values() if v["source"] == "pre_accept"]
        assert len(protected) == 1
        assert mgr(book).get_version_content(CID, protected[0]["version"]) == original
