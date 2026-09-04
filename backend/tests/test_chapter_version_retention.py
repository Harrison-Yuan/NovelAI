"""章节快照的保留策略 —— 修掉"作者连打十分钟字，就把 AI 改写前的唯一备份挤掉"。

原故障：10 个名额归一条按时间等权的 FIFO，四种 source 混在一个池子里抢。
user_edit 受编辑器 3 秒防抖驱动（去重窗口 60 秒 ⇒ 每分钟一版），于是十几分钟的
正常写作就能把某次 pre_write_backup（AI 即将覆盖掉的那份正文，**唯一能撤销那次
改动的东西**）整批冲掉。把 10 提到 100 也不解决 —— 最频繁的来源照样吃满队列，
要分开的是淘汰压力，所以改成两档各留各的名额。
"""

import json
from pathlib import Path

from app.novel_services.data.chapter_version_manager import ChapterVersionManager

CID = "chapter_00001"
VERSIONS_SUBPATH = Path(".novelai") / "chapter_versions"

EDITOR = "user_edit"
MILESTONE = "pre_write_backup"


def versions_dir(project, chapter_id=CID):
    return project / VERSIONS_SUBPATH / chapter_id


def snapshot_files(project, chapter_id=CID):
    return sorted(p.name for p in versions_dir(project, chapter_id).glob("v*.md"))


def manifest_versions(project, chapter_id=CID):
    """直接从盘上的 manifest.json 读版本号序列 —— 不经 list_versions，
    这样它才能用来核对那个方法有没有偷偷改动顺序。"""
    raw = json.loads((versions_dir(project, chapter_id) / "manifest.json").read_text())
    return [v["version"] for v in raw["versions"]]


class TestMilestonesAreNotEvictedByTyping:
    """本文件的主案。"""

    def test_a_storm_of_autosaves_leaves_the_ai_backup_intact(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path, max_versions=3, max_milestones=2)
        mgr.save_version(CID, "AI 改写前的原稿\n", source=MILESTONE)
        for i in range(20):
            mgr.save_version(CID, f"作者敲的第{i}版\n", source=EDITOR)

        kept = [v for v in mgr.list_versions(CID) if v["source"] == MILESTONE]
        assert len(kept) == 1, "那一份 AI 改写前的备份不该被打字挤掉"
        assert mgr.get_version_content(CID, kept[0]["version"]) == "AI 改写前的原稿\n"

    def test_editor_tier_still_evicts_its_own_oldest(self, tmp_path):
        """分开名额不等于放宽淘汰：手改档超出自己的额度照样要掉。"""
        mgr = ChapterVersionManager(tmp_path, max_versions=3, max_milestones=5)
        for i in range(10):
            mgr.save_version(CID, f"作者敲的第{i}版\n", source=EDITOR)

        editor = [v for v in mgr.list_versions(CID) if v["source"] == EDITOR]
        assert len(editor) == 3
        assert [v["version"] for v in editor] == [8, 9, 10], "留的必须是最新的三个"

    def test_tiers_do_not_borrow_each_others_budget(self, tmp_path):
        """总数可以超过单档名额：两档各 3 时，6 版并存是正常状态。"""
        mgr = ChapterVersionManager(tmp_path, max_versions=3, max_milestones=3)
        for i in range(3):
            mgr.save_version(CID, f"手改{i}\n", source=EDITOR)
            mgr.save_version(CID, f"AI前{i}\n", source=MILESTONE)

        versions = mgr.list_versions(CID)
        assert len(versions) == 6
        assert len([v for v in versions if v["source"] == EDITOR]) == 3
        assert len([v for v in versions if v["source"] == MILESTONE]) == 3


class TestEvictionLeavesNoOrphan:
    def test_evicted_snapshot_file_is_deleted(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path, max_versions=2, max_milestones=2)
        for i in range(6):
            mgr.save_version(CID, f"第{i}版\n", source=EDITOR)

        kept_files = {v["file"] for v in mgr.list_versions(CID)}
        on_disk = set(snapshot_files(tmp_path))
        assert on_disk == kept_files, "盘上不许留 manifest 里没有的快照，反之亦然"

    def test_every_recorded_snapshot_is_readable(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path, max_versions=2, max_milestones=2)
        for i in range(6):
            mgr.save_version(CID, f"第{i}版\n", source=EDITOR if i % 2 else MILESTONE)

        for meta in mgr.list_versions(CID):
            assert mgr.get_version_content(CID, meta["version"]) is not None


class TestTierAssignmentIsFailSafe:
    def test_an_unregistered_source_is_protected_as_a_milestone(self, tmp_path):
        """判据是"非编辑器来源"，不是列举 AI 来源。

        新增一个写章入口却忘了登记 source 时，代价必须是"多占一个里程碑名额"
        （看得见、有上限），而不是"那份唯一可回滚的快照被键盘挤掉"（静默、丢稿）。
        """
        mgr = ChapterVersionManager(tmp_path, max_versions=2, max_milestones=2)
        mgr.save_version(CID, "某个新入口产出的备份\n", source="pre_whatever_backup")
        for i in range(8):
            mgr.save_version(CID, f"作者敲的第{i}版\n", source=EDITOR)

        assert mgr.get_version_content(CID, 1) == "某个新入口产出的备份\n"

    def test_manual_save_shares_the_editor_budget(self, tmp_path):
        """⌘S 也是人手出来的快照，它不该占用为 AI 保留的那一档。"""
        mgr = ChapterVersionManager(tmp_path, max_versions=2, max_milestones=5)
        mgr.save_version(CID, "手改\n", source=EDITOR)
        mgr.save_version(CID, "按了⌘S\n", source="manual_save")
        mgr.save_version(CID, "又手改\n", source=EDITOR)

        editor_versions = [
            v["version"] for v in mgr.list_versions(CID) if v["source"] != MILESTONE
        ]
        assert editor_versions == [2, 3]


class TestOrderingAndRollbackStillHold:
    def test_version_numbers_stay_globally_monotonic(self, tmp_path):
        """两档共用一个序号空间：read_diff 比的是 version-1，序号不能按档各编一套。"""
        mgr = ChapterVersionManager(tmp_path, max_versions=1, max_milestones=1)
        for i in range(4):
            mgr.save_version(CID, f"第{i}版\n", source=EDITOR if i % 2 else MILESTONE)

        numbers = [v["version"] for v in mgr.list_versions(CID)]
        assert numbers == [3, 4], "两档各自满额后，最先被淘汰的是最早那两版"
        assert numbers == manifest_versions(tmp_path), "盘上的顺序不得被重排"
        assert numbers == sorted(numbers)
        assert numbers[-1] == 4, "最新版本号等于累计次数，与档位无关"

    def test_rollback_without_version_lands_on_the_previous_snapshot(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path, max_versions=3, max_milestones=3)
        mgr.save_version(CID, "甲\n", source=MILESTONE)
        mgr.save_version(CID, "乙\n", source=EDITOR)
        mgr.save_version(CID, "丙\n", source=MILESTONE)

        assert mgr.rollback(CID) == "乙\n"
        assert mgr.rollback(CID, version=1) == "甲\n"

    def test_a_tight_editor_budget_does_not_borrow_from_the_milestone_tier(self, tmp_path):
        """手改档只留 1 版时，AI 备份一行都不该少 —— 名额不互通是双向的。"""
        mgr = ChapterVersionManager(tmp_path, max_versions=1, max_milestones=3)
        mgr.save_version(CID, "AI 改写前\n", source=MILESTONE)
        for i in range(5):
            mgr.save_version(CID, f"手改{i}\n", source=EDITOR)

        assert mgr.get_version_content(CID, 1) == "AI 改写前\n"
        assert [(v["version"], v["source"]) for v in mgr.list_versions(CID)] == [
            (1, MILESTONE),
            (6, EDITOR),
        ]


class TestDefaultsAreTheDocumentedOnes:
    def test_default_budget_is_ten_per_tier(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path)
        for i in range(30):
            mgr.save_version(CID, f"手改{i}\n", source=EDITOR)
            mgr.save_version(CID, f"AI前{i}\n", source=MILESTONE)

        versions = mgr.list_versions(CID)
        assert len(versions) == 20, "默认共 20 版：两档各 10，不是原来的 10 版混池"
        assert len([v for v in versions if v["source"] == EDITOR]) == 10
        assert len([v for v in versions if v["source"] == MILESTONE]) == 10

    def test_manifest_records_both_budgets(self, tmp_path):
        ChapterVersionManager(tmp_path, max_versions=4, max_milestones=7).save_version(
            CID, "正文\n", source=EDITOR
        )
        manifest = json.loads((versions_dir(tmp_path) / "manifest.json").read_text())
        assert manifest["max_versions"] == 4
        assert manifest["max_milestones"] == 7
