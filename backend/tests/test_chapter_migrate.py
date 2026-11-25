"""一次性迁移器（chapter_migrate）的行为契约。

这一步会改用户真实作品里的文件名，所以每一处动作都要能被测出来：
编号绝不重新分配、已存在的 L1 尽量保住、派生物删干净、dry-run 不碰盘、
备份落在作品库**外面**且永不互相覆盖。
"""

import json
from pathlib import Path

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_migrate import (
    apply_plan,
    discover_projects,
    plan_project,
    render_plan,
)
from app.services.chapter.chapter_text import render


def make_legacy_project(root: Path, chapters, registry_orders=None):
    """造一部迁移前的老作品：chapters/chapter_NNNNN.md + 可选 registry + L1"""
    (root / "chapters").mkdir(parents=True, exist_ok=True)
    (root / ".novelai" / "indexes" / "l1_index").mkdir(parents=True, exist_ok=True)

    for no, title, body in chapters:
        (root / "chapters" / f"chapter_{no:05d}.md").write_text(
            render(title, body), encoding="utf-8"
        )

    if registry_orders is not None:
        reg_dir = root / ".novelai" / "registry"
        reg_dir.mkdir(parents=True, exist_ok=True)
        (reg_dir / "chapter_registry.json").write_text(
            json.dumps(
                {
                    "version": "1.0",
                    "chapters": {
                        str(order): {
                            "order": order,
                            "file_path": f"chapters/chapter_{no:05d}.md",
                        }
                        for no, order in registry_orders.items()
                    },
                }
            ),
            encoding="utf-8",
        )

    # 派生目录，逐个建出来好验证"删干净"
    for rel in ("indexes/kuzu", "indexes/ln_index", "indexes/l2_arcs", "cache"):
        (root / ".novelai" / rel).mkdir(parents=True, exist_ok=True)
    (root / ".novelai" / "indexes" / "progress.json").write_text("{}", encoding="utf-8")
    return root


def write_l1(root: Path, chapter_id: str):
    (root / ".novelai" / "indexes" / "l1_index" / f"{chapter_id}.json").write_text(
        json.dumps({"unit_id": chapter_id}), encoding="utf-8"
    )


# ==================== 编号 ====================


def test_numbers_are_inherited_never_reassigned(tmp_path):
    """断号必须原样保留：重编号会让 L1 与版本目录全体错位"""
    make_legacy_project(
        tmp_path / "book",
        [(3, "第三章 起", "甲"), (7, "第七章 承", "乙"), (9, "第九章 转", "丙")],
    )
    plan = plan_project(tmp_path / "book")

    assert [c.chapter_no for c in plan.chapters] == [3, 7, 9]


def test_registry_order_decides_reading_order(tmp_path):
    """旧 registry 里的 order 是用户真实排过的顺序，迁移要照它排"""
    make_legacy_project(
        tmp_path / "book",
        [(1, "第一章 甲", "a"), (2, "第二章 乙", "b"), (3, "第三章 丙", "c")],
        # 用户把 3 挪到了最前
        registry_orders={3: 1, 1: 2, 2: 3},
    )
    plan = plan_project(tmp_path / "book")

    assert [c.chapter_no for c in plan.chapters] == [3, 1, 2]
    assert [c.order for c in plan.chapters] == [1, 2, 3]


def test_unrecognizable_file_gets_a_fresh_number_and_is_reported(tmp_path):
    chapters_dir = tmp_path / "book" / "chapters"
    chapters_dir.mkdir(parents=True)
    (chapters_dir / "chapter_00001.md").write_text(render("第一章 甲", "a"), encoding="utf-8")
    # 匹配章节通配符但认不出编号：手动复制出来的 chapter_draft.md
    (chapters_dir / "chapter_draft.md").write_text(render("草稿章", "b"), encoding="utf-8")

    plan = plan_project(tmp_path / "book")

    assert len(plan.chapters) == 2
    assert plan.chapters[-1].chapter_no == 2  # 新领号，不冒充别人
    assert any("认不出章节编号" in w for w in plan.warnings)


def test_duplicate_numbers_do_not_collide(tmp_path):
    chapters_dir = tmp_path / "book" / "chapters"
    chapters_dir.mkdir(parents=True)
    (chapters_dir / "chapter_00001.md").write_text(render("第一章 甲", "a"), encoding="utf-8")
    (chapters_dir / "chapter_00001_副本.md").write_text(render("第一章 甲副本", "b"), encoding="utf-8")

    plan = plan_project(tmp_path / "book")

    assert sorted(c.chapter_no for c in plan.chapters) == [1, 2]
    assert len({c.dst_name for c in plan.chapters}) == 2


# ==================== 文件名投影 ====================


def test_files_are_renamed_to_projection(tmp_path):
    make_legacy_project(tmp_path / "book", [(1, "第一章 开棺", "甲"), (2, "第二章 净区", "乙")])
    plan = plan_project(tmp_path / "book")
    apply_plan(plan)

    names = sorted(p.name for p in (tmp_path / "book" / "chapters").iterdir())
    assert names == ["chapter_00001_开棺.md", "chapter_00002_净区.md"]
    # 正文一字未动
    assert (tmp_path / "book" / "chapters" / "chapter_00001_开棺.md").read_text(
        encoding="utf-8"
    ) == render("第一章 开棺", "甲")


def test_manifest_written_in_reading_order(tmp_path):
    make_legacy_project(
        tmp_path / "book",
        [(1, "第一章 甲", "a"), (2, "第二章 乙", "b")],
        registry_orders={2: 1, 1: 2},
    )
    apply_plan(plan_project(tmp_path / "book"))

    manifest = json.loads(
        (tmp_path / "book" / ".novelai" / "chapters.json").read_text(encoding="utf-8")
    )
    assert manifest["chapter_nos"] == [2, 1]
    assert manifest["next_chapter_no"] == 3


def test_existing_manifest_is_not_overwritten(tmp_path):
    """已有 chapters.json 说明迁过；那里面是用户后来挪过的顺序，不能被冲掉"""
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "a"), (2, "第二章 乙", "b")])
    (tmp_path / "book" / ".novelai" / "chapters.json").write_text(
        json.dumps({"version": "1.0", "next_chapter_no": 3, "chapter_nos": [2, 1]}),
        encoding="utf-8",
    )

    apply_plan(plan_project(tmp_path / "book"))

    after = json.loads(
        (tmp_path / "book" / ".novelai" / "chapters.json").read_text(encoding="utf-8")
    )
    assert after["chapter_nos"] == [2, 1]


# ==================== 派生物 ====================


def test_matching_l1_is_kept_and_stale_l1_dropped(tmp_path):
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "a"), (2, "第二章 乙", "b")])
    write_l1(tmp_path / "book", format_id(1))
    write_l1(tmp_path / "book", "chapter_00099")  # 编号在盘上已不存在

    plan = plan_project(tmp_path / "book")
    assert plan.kept_l1 == ["chapter_00001.json"]
    assert plan.dropped_l1 == ["chapter_00099.json"]

    apply_plan(plan)
    l1 = sorted(p.name for p in (tmp_path / "book" / ".novelai" / "indexes" / "l1_index").iterdir())
    assert l1 == ["chapter_00001.json"]


def test_derived_dirs_removed_registry_included(tmp_path):
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "a")])
    apply_plan(plan_project(tmp_path / "book"))

    novelai = tmp_path / "book" / ".novelai"
    assert not (novelai / "registry").exists()
    assert not (novelai / "indexes" / "kuzu").exists()
    assert not (novelai / "indexes" / "ln_index").exists()
    assert not (novelai / "indexes" / "progress.json").exists()
    # 不可再生的东西一个都没碰
    assert (novelai / "chapters.json").exists()
    assert (novelai / "indexes" / "l1_index").exists()


def test_backup_is_made_before_touching_anything(tmp_path, monkeypatch):
    backup_root = tmp_path / "migration-backups"
    monkeypatch.setattr("app.core.paths.MIGRATION_BACKUP_ROOT", str(backup_root))
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "原正文")])
    apply_plan(plan_project(tmp_path / "book"))

    backups = list(backup_root.glob("book.migration-backup-*"))
    assert len(backups) == 1
    old = backups[0] / "chapters" / "chapter_00001.md"
    assert old.read_text(encoding="utf-8") == render("第一章 甲", "原正文")


def test_backup_does_not_pollute_the_projects_library(tmp_path, monkeypatch):
    """备份绝不能落在作品库里：它是作品的完整副本（带 chapters/ 与 project.json），
    扫库的每一处都会把它数成第二部书——实测迁完再跑 dry-run，它说要迁的就是这份备份，
    真跑一次还会去改备份里的文件名，把"改名前的现场"自己毁掉。
    """
    projects_root = tmp_path / "projects"
    backup_root = tmp_path / "migration-backups"
    monkeypatch.setattr("app.core.paths.MIGRATION_BACKUP_ROOT", str(backup_root))
    make_legacy_project(projects_root / "book", [(1, "第一章 甲", "原正文")])

    apply_plan(plan_project(projects_root / "book"))

    # 作品库里只剩那一部真作品
    assert discover_projects(projects_root) == [projects_root / "book"]
    # 再算一次计划：迁完的作品应当"无需迁移"，而不是"还剩一部要迁（那份备份）"
    assert all(p.already_current for p in map(plan_project, discover_projects(projects_root)))

    # 备份落在库外，并且原样保留着改名之前的文件名
    backups = list(backup_root.glob("book.migration-backup-*"))
    assert len(backups) == 1 and backups[0].is_relative_to(backup_root)
    assert (backups[0] / "chapters" / "chapter_00001.md").is_file()
    assert not (projects_root / "book" / "chapters" / "chapter_00001.md").exists()


def test_two_backups_never_overwrite_each_other(tmp_path, monkeypatch):
    """备份目录名只精确到秒：同秒跑两次、或两部同名作品（不同目录）都会撞上同一个名字。
    撞车的后果不是报错就是了——是把第一份备份覆盖掉，而备份存在的唯一理由就是
    "改坏了还能回到改名之前"。所以要各自留一份。
    """
    from app.services.chapter.chapter_migrate import _backup_project

    backup_root = tmp_path / "migration-backups"
    monkeypatch.setattr("app.core.paths.MIGRATION_BACKUP_ROOT", str(backup_root))
    first = tmp_path / "projects" / "book"
    make_legacy_project(first, [(1, "第一章 甲", "原正文")])

    a = _backup_project(first)
    b = _backup_project(first)

    assert a != b
    assert (a / "chapters" / "chapter_00001.md").is_file()
    assert (b / "chapters" / "chapter_00001.md").is_file()


def test_pruning_old_backups_never_fails_a_finished_migration(tmp_path, monkeypatch):
    """清理旧备份失败只许告警——这是 `_prune_old_backups` 自己 docstring 立的规矩。

    排序键以前是裸的 `path.stat()`：备份目录在 `iterdir` 与 `stat` 之间被别人删掉
    （并发的第二次迁移，或作者自己手动清了旧备份）时，`FileNotFoundError` 会从
    `sorted` 里穿出去，把一次**备份已经写好、正文还没动**的迁移整个判成失败——
    报错的位置与真正的失败毫无关系，正是最难查的那一类。
    """
    from app.services.chapter import chapter_migrate as migrate

    backup_root = tmp_path / "migration-backups"
    prefix = "book.migration-backup-"
    keep = backup_root / f"{prefix}20260109-000000"
    flaky = backup_root / f"{prefix}20260101-000000"
    healthy = backup_root / f"{prefix}20260102-000000"
    for path in (keep, flaky, healthy):
        (path / "chapters").mkdir(parents=True)

    original_stat = Path.stat
    seen = {"n": 0}

    def stat_that_vanishes(self, *args, **kwargs):
        if self == flaky:
            seen["n"] += 1
            if seen["n"] > 1:  # `is_dir()` 那一眼还在，排序这一眼已经被人删了
                raise FileNotFoundError(str(self))
        return original_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_that_vanishes)

    migrate._prune_old_backups(backup_root, prefix, keep)  # 不许抛

    assert keep.exists()


def test_library_scan_skips_backups_and_hidden_entries(tmp_path):
    """库里已经存在的旧备份（改规则之前留下的）也必须被跳过"""
    from app.services.project.project_manager import ProjectManager

    for name in ("书甲", "书甲.migration-backup-20260101-000000", ".隐藏"):
        (tmp_path / name / "chapters").mkdir(parents=True)

    assert discover_projects(tmp_path) == [tmp_path / "书甲"]
    assert ProjectManager.is_library_entry(tmp_path / "书甲") is True
    assert ProjectManager.is_library_entry(tmp_path / "书甲.migration-backup-20260101-000000") is False
    assert ProjectManager.is_library_entry(tmp_path / ".隐藏") is False


# ==================== dry-run 与幂等 ====================


def test_plan_project_does_not_touch_disk(tmp_path):
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "a")])
    before = sorted(p.name for p in (tmp_path / "book" / "chapters").iterdir())

    render_plan(plan_project(tmp_path / "book"))

    assert sorted(p.name for p in (tmp_path / "book" / "chapters").iterdir()) == before
    assert not (tmp_path / "book" / ".novelai" / "chapters.json").exists()


def test_second_run_is_a_noop(tmp_path):
    make_legacy_project(tmp_path / "book", [(1, "第一章 甲", "a"), (2, "第二章 乙", "b")])
    apply_plan(plan_project(tmp_path / "book"))

    plan2 = plan_project(tmp_path / "book")
    assert plan2.already_current is True
    assert plan2.is_noop is True
    names = sorted(p.name for p in (tmp_path / "book" / "chapters").iterdir())
    assert names == ["chapter_00001_甲.md", "chapter_00002_乙.md"]


def test_migrated_project_is_readable_by_the_index(tmp_path):
    """迁移的验收标准只有一条：新的章节索引能按身份读出每一章"""
    from app.novel_services import chapter_utils

    make_legacy_project(tmp_path / "book", [(1, "第一章 开棺", "甲"), (5, "第五章 净区", "乙")])
    apply_plan(plan_project(tmp_path / "book"))

    entries = chapter_utils.list_chapters(tmp_path / "book")
    assert [e.chapter_no for e in entries] == [1, 5]
    assert [e.order for e in entries] == [1, 2]
    assert entries[1].title == "第五章 净区"
    assert chapter_utils.read_chapter(tmp_path / "book", 5) == render("第五章 净区", "乙")
