"""章节快照的保留策略 —— 修掉"作者连打十分钟字，就把 AI 改写前的唯一备份挤掉"。

原故障：10 个名额归一条按时间等权的 FIFO，四种 source 混在一个池子里抢。
user_edit 受编辑器 3 秒防抖驱动（去重窗口 60 秒 ⇒ 每分钟一版），于是十几分钟的
正常写作就能把某次 pre_write_backup（AI 即将覆盖掉的那份正文，**唯一能撤销那次
改动的东西**）整批冲掉。把 10 提到 100 也不解决 —— 最频繁的来源照样吃满队列，
要分开的是淘汰压力，所以改成两档各走各的保留曲线。

手改档后来又从"只留最近 N 版"改成了按时间衰减，理由在这文件最后一个类里。
"""

import json
import time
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
    raw = json.loads((versions_dir(project, chapter_id) / "manifest.json")
                     .read_text(encoding="utf-8"))
    return [v["version"] for v in raw["versions"]]


def age_versions(project, day_offsets, chapter_id=CID):
    """把已有版本按顺序"变旧"：day_offsets[i] 是第 i+1 版距今多少天。

    改的是盘上的 manifest.json，而不是给生产代码开一个注入假时钟的口子 ——
    判定读的就是这份时间戳，所以这样测出来的东西和线上跑的判据是同一个。
    快照文件名里那个时间戳（v003_1707801234.md）不动：它是给人看的投影，
    所有判定都走 meta["timestamp"] 与 meta["file"]。
    """
    path = versions_dir(project, chapter_id) / "manifest.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    now = time.time()
    for meta, days in zip(raw["versions"], day_offsets):
        meta["timestamp"] = int(now - days * 86400)
    path.write_text(json.dumps(raw), encoding="utf-8")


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


class TestOrderingAndSnapshotReadsStillHold:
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

    def test_any_surviving_version_reads_back_its_own_content(self, tmp_path):
        """读哪一版都行，且**不猜**：这里没有"默认上一版"那种便利参数。

        原先有个 rollback(version=None) 取 versions[-2] 当"上一版"。两档保留曲线不同
        又叠了时间衰减之后，"倒数第二条"完全可能是半年前 AI 改写前的备份 —— 那不是
        上一版，那是另一次事故。名字撒谎的方法删了，退回动作改由端点用
        ChapterStore.save_content 落地（见 test_chapter_rollback.py）。
        """
        mgr = ChapterVersionManager(tmp_path, max_versions=3, max_milestones=3)
        mgr.save_version(CID, "甲\n", source=MILESTONE)
        mgr.save_version(CID, "乙\n", source=EDITOR)
        mgr.save_version(CID, "丙\n", source=MILESTONE)

        assert [mgr.get_version_content(CID, n) for n in (1, 2, 3)] == ["甲\n", "乙\n", "丙\n"]
        assert mgr.get_version_content(CID, 9) is None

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
    def test_default_budgets_are_wide_per_tier(self):
        """默认额度钉在这里，别在代码里飘：手改 80 是衰减之后的总量兜底，里程碑 300 是硬上限。

        旧默认（各 10）撑不住写作的节奏 —— 手改档 60 秒去重 × 10 版只覆盖十几分钟，
        而"上周那版更好，退回去再改改"是常态需求。
        """
        assert ChapterVersionManager.DEFAULT_MAX_VERSIONS == 80
        assert ChapterVersionManager.DEFAULT_MAX_MILESTONES == 300

    def test_nothing_dies_within_the_last_day(self, tmp_path):
        """一天以内不衰减、也够不到总量上限：作者正在反复改，每一版都可能是回点。"""
        mgr = ChapterVersionManager(tmp_path)
        for i in range(30):
            mgr.save_version(CID, f"手改{i}\n", source=EDITOR)
            mgr.save_version(CID, f"AI前{i}\n", source=MILESTONE)

        versions = mgr.list_versions(CID)
        assert len(versions) == 60, "全部落在「刚刚」，谁都不该被淘汰"
        assert len([v for v in versions if v["source"] == EDITOR]) == 30
        assert len([v for v in versions if v["source"] == MILESTONE]) == 30

    def test_manifest_records_both_budgets(self, tmp_path):
        ChapterVersionManager(tmp_path, max_versions=4, max_milestones=7).save_version(
            CID, "正文\n", source=EDITOR
        )
        manifest = json.loads((versions_dir(tmp_path) / "manifest.json")
                              .read_text(encoding="utf-8"))
        assert manifest["max_versions"] == 4
        assert manifest["max_milestones"] == 7


class TestEditorTierDecaysByAge:
    """手改档改成按时间衰减：越旧的时段留得越稀，但任何一段历史都不会整段消失。

    取代的是"只留最近 N 版"。那个窗口在写作场景里几乎没有意义：作者 60 秒一版
    地敲，10 版只覆盖十几分钟，而他真正会说的是"上周那版更好，退回去再改改"。
    """

    def test_older_than_a_day_collapses_to_one_per_day(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path)
        for i in range(6):
            mgr.save_version(CID, f"正文 {i}\n", source=EDITOR)
        age_versions(tmp_path, [1.5, 1.5, 2.5, 2.5, 3.5, 3.5])

        mgr.save_version(CID, "今天这版\n", source=EDITOR)

        # 三个旧日各留当天最后一版（2、4、6），今天这一版另算
        assert [v["version"] for v in mgr.list_versions(CID)] == [2, 4, 6, 7]
        assert mgr.get_version_content(CID, 4) == "正文 3\n", "留下的那版还得读得出来"

    def test_older_than_a_week_collapses_to_one_per_week(self, tmp_path):
        mgr = ChapterVersionManager(tmp_path)
        for i in range(4):
            mgr.save_version(CID, f"正文 {i}\n", source=EDITOR)
        age_versions(tmp_path, [10, 10, 20, 45])

        mgr.save_version(CID, "今天这版\n", source=EDITOR)

        assert [v["version"] for v in mgr.list_versions(CID)] == [2, 3, 4, 5]

    def test_a_months_old_draft_is_still_reachable(self, tmp_path):
        """衰减的目标不是"丢东西"，是"别把每一版都当成等价的东西留着"。

        断一个月前那天只有一版可退 —— 那一版就是那天最后的形态，作者要退的正是它。
        """
        mgr = ChapterVersionManager(tmp_path)
        for i in range(8):
            mgr.save_version(CID, f"那天改了第 {i} 稿\n", source=EDITOR)
        age_versions(tmp_path, [31] * 8)

        mgr.save_version(CID, "今天这版\n", source=EDITOR)

        kept = [v["version"] for v in mgr.list_versions(CID)]
        assert kept == [8, 9], "同一天（同一周）里只留最后一版，加今天这版"
        assert mgr.get_version_content(CID, 8) == "那天改了第 7 稿\n"

    def test_milestones_never_decay(self, tmp_path):
        """AI 改写前的备份放一年也该在：这一档只有硬上限会碰它，不做时间衰减。

        每一份都对应一次具体的、可能毁掉整章的动作；它不像手改那样密集，
        所以"留稀一点"换来的空间，配不上丢错一次的代价。
        """
        mgr = ChapterVersionManager(tmp_path)
        for i in range(5):
            mgr.save_version(CID, f"AI 改写前 {i}\n", source=MILESTONE)
        age_versions(tmp_path, [400, 200, 100, 60, 30])

        mgr.save_version(CID, "今天这版是手改\n", source=EDITOR)

        left = [v for v in mgr.list_versions(CID) if v["source"] == MILESTONE]
        assert len(left) == 5, "五份 AI 备份一份都不该被时间衰减掉"

    def test_fresh_versions_survive_even_when_old_ones_collapse(self, tmp_path):
        """衰减只动旧的。今天正在改的那几版绝对不能被归并掉 —— 那是作者手上这稿的退路。"""
        mgr = ChapterVersionManager(tmp_path)
        for i in range(4):
            mgr.save_version(CID, f"旧稿 {i}\n", source=EDITOR)
        age_versions(tmp_path, [10, 10, 10, 10])
        for i in range(3):
            mgr.save_version(CID, f"今天 {i}\n", source=EDITOR)

        kept = [v["version"] for v in mgr.list_versions(CID)]
        assert kept == [4, 5, 6, 7], "旧的四周并成一版（v4），今天的三版一版不少"
