"""一次性迁移：把已有作品收编到"不可变 chapter_no"这套身份下。

用法：
    uv run python -m app.services.chapter.chapter_migrate 查看计划（默认 dry-run）
    uv run python -m app.services.chapter.chapter_migrate --apply   真正执行

## 为什么必须显式 --apply

这一步会**改名用户真实作品里的文件**。dry-run 先把每一处动作列出来，
看完再落地；落地前把 `chapters/` 与 `.novelai/` 整份复制到
`{USER_DATA_DIR}/migration-backups/<作品目录名>.migration-backup-<时间戳>/`
——故意放在作品库外面，理由见 `_backup_project`。

## 迁移的边界

不可再生的只有 chapters/*.md 的正文。其它一切都是派生物：
- chapters.json（顺序）：从旧 registry 的 order 或文件名顺序一次性生成，之后不再手改
- 文件名：按 f(chapter_no, H1) 重写成投影
- L1 索引：文件名恰好等于 format_id(chapter_no) 的**保留**（省掉一次 LLM 重提），
  其余删除。判留不留的依据是"重命名后还能不能被按身份找到"，不是"看起来像不像"
- Kuzu / faiss / Ln / l2_* / registry：一律删除，下次建索引时重建
  （Kuzu 与 faiss 已退役，删掉就是清遗留物，不再有"重建"一说：
  图谱现在是 L1 的只读投影，见 app/services/graph/projection.py）

不做兼容读：迁完之后系统里只剩一种章节身份，读不到旧格式的分支一律不留。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import (
    CHAPTER_FILE_GLOB,
    CHAPTERS_DIR_NAME,
    MIN_CHAPTER_NO,
    display_file_name,
    format_id,
)
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_text import extract_title
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

LEGACY_REGISTRY_FILE = Path("registry") / "chapter_registry.json"

# 迁移时要清掉的下游目录：派生物由下一次索引重建，已退役的（kuzu 图库）不再重建
DERIVED_DIRS = (
    Path("registry"),
    Path("indexes") / "kuzu",
    Path("indexes") / "kuzu.wal",
    Path("indexes") / "ln_index",
    Path("indexes") / "ln_intermediate",
    Path("indexes") / "l1_atomic_units",
    Path("indexes") / "l2_arcs",
    Path("indexes") / "l2_errors",
    Path("cache"),
)
DERIVED_FILES = (Path("indexes") / "progress.json",)


# ═══════════════════════════════════════════════════════════
# 计划
# ═══════════════════════════════════════════════════════════


@dataclass
class ChapterPlan:
    chapter_no: int
    src: Path
    dst_name: str
    title: str
    order: int

    @property
    def renames(self) -> bool:
        return self.src.name != self.dst_name


@dataclass
class ProjectPlan:
    project_path: Path
    chapters: List[ChapterPlan] = field(default_factory=list)
    kept_l1: List[str] = field(default_factory=list)
    dropped_l1: List[str] = field(default_factory=list)
    derived_removed: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    already_current: bool = False
    work_name: str = ""

    @property
    def label(self) -> str:
        """给人看的作品标识。目录名以后是 work_id（一串十六进制），
        光打印它等于没打印，所以优先用 project.json 里的作品名。"""
        return self.work_name or self.project_path.name

    @property
    def is_noop(self) -> bool:
        return self.already_current and not self.renames and not self.dropped_l1

    @property
    def renames(self) -> List[ChapterPlan]:
        return [c for c in self.chapters if c.renames]

    @property
    def next_chapter_no(self) -> int:
        return max((c.chapter_no for c in self.chapters), default=MIN_CHAPTER_NO - 1) + 1


def _read_legacy_registry(project_path: Path) -> Dict[str, int]:
    """旧 registry：文件名 stem -> order（旧体系里 order 就是身份的一部分）

    只用来决定"哪些章排在前"，不当编号权威：旧 order 是连续的 1..N，
    而新编号要能表达断号，所以编号最终仍从文件名推导。
    """
    path = project_path / ".novelai" / LEGACY_REGISTRY_FILE
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"旧 registry 解析失败（忽略，按文件名顺序迁移）: {path} ({e})")
        return {}

    out: Dict[str, int] = {}
    for entry in (raw.get("chapters") or {}).values():
        if not isinstance(entry, dict):
            continue
        file_path = entry.get("file_path") or ""
        order = entry.get("order")
        stem = Path(str(file_path)).name
        if stem.endswith(".md"):
            stem = stem[: -len(".md")]
        if stem and isinstance(order, int) and not isinstance(order, bool):
            out[stem] = order
    return out


def _legacy_order(stem: str, registry: Dict[str, int]) -> Optional[int]:
    return registry.get(stem)


def plan_project(project_path: Path) -> ProjectPlan:
    """算出这部作品的迁移计划（不碰盘）"""
    project_path = Path(project_path)
    from app.services.project.project_manager import ProjectManager

    plan = ProjectPlan(project_path=project_path,
                       work_name=ProjectManager.get_work_name(project_path))

    chapters_dir = project_path / CHAPTERS_DIR_NAME
    files = sorted(chapters_dir.glob(CHAPTER_FILE_GLOB)) if chapters_dir.is_dir() else []
    if not files:
        plan.warnings.append("chapters/ 下没有章节文件，跳过")
        return plan

    registry = _read_legacy_registry(project_path)

    # 1. 编号：文件名里那段数字就是历史身份，直接沿用（不重新编号！
    #    重新编号会让已存在的 L1 / 版本目录全部错位）
    numbered: List[Tuple[int, Path]] = []
    used: set[int] = set()
    unnumbered: List[Path] = []

    # 先按旧 registry 的 order 排，没有 registry 条目的按文件名排在其后
    def sort_key(path: Path) -> Tuple[int, int, str]:
        order = _legacy_order(path.stem, registry)
        return (0, order, path.name) if order is not None else (1, 0, path.name)

    for path in sorted(files, key=sort_key):
        from app.services.chapter.chapter_identity import chapter_no_from_file_name

        no = chapter_no_from_file_name(path.name)
        if no is None or no in used:
            unnumbered.append(path)
            continue
        used.add(no)
        numbered.append((no, path))

    # 2. 认不出编号或撞号的文件（手动复制出来的 chapter_draft.md、同名的两份副本）：
    #    分配新编号，排在末尾，并如实报出让人复核
    next_no = max(used, default=MIN_CHAPTER_NO - 1) + 1
    for path in unnumbered:
        while next_no in used:
            next_no += 1
        used.add(next_no)
        numbered.append((next_no, path))
        plan.warnings.append(
            f"{path.name} 认不出章节编号或与其它文件撞号，"
            f"分配新编号 {format_id(next_no)}，请人工确认它是不是重复副本"
        )
        next_no += 1

    # 3. 生成投影文件名
    for order, (no, path) in enumerate(numbered, start=1):
        title = extract_title(_read_text(path)) or ""
        plan.chapters.append(
            ChapterPlan(
                chapter_no=no,
                src=path,
                dst_name=display_file_name(no, title),
                title=title,
                order=order,
            )
        )

    # 4. L1 去留：只有"重命名后仍能按身份定位到"的才留
    l1_dir = project_path / ".novelai" / "indexes" / "l1_index"
    valid_ids = {format_id(c.chapter_no) for c in plan.chapters}
    if l1_dir.is_dir():
        for f in sorted(l1_dir.glob("*.json")):
            (plan.kept_l1 if f.stem in valid_ids else plan.dropped_l1).append(f.name)

    # 5. 派生目录
    for rel in DERIVED_DIRS:
        if (project_path / ".novelai" / rel).exists():
            plan.derived_removed.append(str(rel))
    for rel in DERIVED_FILES:
        if (project_path / ".novelai" / rel).exists():
            plan.derived_removed.append(str(rel))

    # 6. 已经迁过的作品：chapters.json 在、文件名都是投影、没有 registry
    plan.already_current = (
        StorageConfig.get_chapters_manifest_path(project_path).exists()
        and not (project_path / ".novelai" / LEGACY_REGISTRY_FILE).exists()
        and not plan.renames
        and not plan.dropped_l1
        and not plan.derived_removed
    )
    return plan


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"读取章节失败（标题按空处理）: {path} ({e})")
        return ""


# ═══════════════════════════════════════════════════════════
# 执行
# ═══════════════════════════════════════════════════════════


def apply_plan(plan: ProjectPlan) -> None:
    """落地一份迁移计划。

    顺序很讲究：先备份 → 写 chapters.json → 改文件名 → 删派生物。
    文件名改在删派生物之前，是因为 L1 的"留/删"判定以迁移计划为准，
    先把身份定下来，再清理对不上号的缓存。
    """
    project_path = plan.project_path

    backup = _backup_project(project_path)
    if backup:
        logger.info(f"🗂️ 已备份 chapters/ 与 .novelai/ 到 {backup}")

    _write_manifest(plan)
    _rename_chapters(plan)
    _drop_l1(plan)
    _drop_derived(plan)


#: 同一部作品最多留几份迁移备份。
#:
#: 不是 1：备份是"迁移改坏了还能回去"的安全网，只留一份意味着第二次迁移就把第一份顶掉，
#: 而第二次迁移本身也可能是在一个已经不对的状态上跑的。3 份足够覆盖连续几次迁移，
#: 总量也可控（每份是 chapters/ 与 .novelai/ 的副本，不是整部书的所有历史版本）。
MAX_MIGRATION_BACKUPS_PER_PROJECT = 3


def _prune_old_backups(backup_root: Path, prefix: str, keep: Path) -> None:
    """删掉同一部作品的旧迁移备份，只留最近 N 份（含这次刚写的）。

    失败只告警：清理是收尾动作，删不掉旧备份不该让一次成功的迁移报错。
    """
    try:
        siblings = [
            path
            for path in backup_root.iterdir()
            if path.is_dir() and path.name.startswith(prefix) and path != keep
        ]
    except OSError as exc:
        logger.warning(f"  · 旧迁移备份扫不动（{backup_root}）: {exc}")
        return

    def mtime_of(path: Path) -> float:
        """按 0 排到最后，**绝不在这儿抛**。

        备份目录可能在 `iterdir` 与 `stat` 之间被别人清掉（并发的第二次迁移，或作者
        自己手动删了旧备份）。上面那句 docstring 立的规矩是"清理失败只告警、不许让一次
        成功的迁移报错"，而排序键以前是裸的 `path.stat()` —— 那正是本函数自己唯一的
        破口：`FileNotFoundError` 会从 `sorted` 里穿出 `_backup_project`，把已经写好的
        备份与整次迁移一起判成失败。
        """
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    ordered = sorted(siblings, key=mtime_of, reverse=True)
    for stale in ordered[MAX_MIGRATION_BACKUPS_PER_PROJECT - 1:]:
        try:
            shutil.rmtree(stale)
            logger.info(f"  · 清理旧迁移备份: {stale.name}")
        except OSError as exc:
            logger.warning(f"  · 旧迁移备份没删掉（{stale.name}）: {exc}")


def _backup_project(project_path: Path) -> Optional[Path]:
    """把要动到的东西整个复制一份：chapters/ 与 .novelai/。

    只备 .novelai 是不够的——迁移同时会改章节文件名。

    备份落在 MIGRATION_BACKUP_ROOT（作品库**外面**）。原先写的是
    `project_path.parent / "{name}.migration-backup-{ts}"`，也就是落在作品库里面：
    备份目录自带 chapters/ 和一份 work_name 相同的 project.json，于是"扫一遍作品库"
    的每一处都会把它数成第二部书——实测跑完一次迁移，dry-run 立刻报"共 2 部作品，
    需要迁移 1 部"，要迁的正是那份备份：再跑一次就会去改备份里的文件名，
    备份本身也就废了。
    """
    from app.core.paths import MIGRATION_BACKUP_ROOT
    from app.services.project.project_manager import ProjectManager

    parts = [project_path / CHAPTERS_DIR_NAME, project_path / ".novelai"]
    if not any(p.exists() for p in parts):
        return None

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_root = Path(MIGRATION_BACKUP_ROOT)
    backup_root.mkdir(parents=True, exist_ok=True)
    base = f"{project_path.name}{ProjectManager.BACKUP_MARKER}{stamp}"
    # 备份只精确到秒，而"备份已存在"绝不能被覆盖：同名作品（不同目录）、
    # 同一秒内跑两次都会撞上来，撞上一次就换一个后缀。
    n = 0
    while True:
        dst = backup_root / (base if n == 0 else f"{base}-{n}")
        if not dst.exists():
            break
        n += 1
    for part in parts:
        if part.is_dir():
            shutil.copytree(part, dst / part.name)
    _prune_old_backups(
        backup_root, f"{project_path.name}{ProjectManager.BACKUP_MARKER}", dst
    )
    return dst


def _write_manifest(plan: ProjectPlan) -> None:
    """写 chapters.json：顺序数组 + next_chapter_no

    已有 chapters.json 时不覆盖（那说明已经迁过，位置是用户后来挪过的真数据）。
    """
    manifest = ChapterManifest(plan.project_path)
    if manifest.path.exists():
        logger.info("  · chapters.json 已存在，保留现状")
        return
    manifest.replace_with([c.chapter_no for c in plan.chapters])


def _rename_chapters(plan: ProjectPlan) -> None:
    chapters_dir = plan.project_path / CHAPTERS_DIR_NAME

    # 先全部挪到临时名，再落到目标名：A→B 同时 B→C 这种链式改名直接改会撞车
    staged: List[Tuple[Path, Path]] = []
    for c in plan.chapters:
        dst = chapters_dir / c.dst_name
        if c.src == dst:
            continue
        tmp = chapters_dir / f".migrating-{c.chapter_no}.md"
        c.src.rename(tmp)
        staged.append((tmp, dst))
    for tmp, dst in staged:
        tmp.rename(dst)

    for c in plan.chapters:
        if c.renames:
            logger.info(f"  · 改名 {c.src.name} → {c.dst_name}")


def _drop_l1(plan: ProjectPlan) -> None:
    l1_dir = plan.project_path / ".novelai" / "indexes" / "l1_index"
    for name in plan.dropped_l1:
        (l1_dir / name).unlink(missing_ok=True)
        logger.info(f"  · 丢弃对不上身份的 L1：{name}")


def _drop_derived(plan: ProjectPlan) -> None:
    storage = plan.project_path / ".novelai"
    for rel in plan.derived_removed:
        target = storage / rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
        logger.info(f"  · 删除派生物 {rel}")


# ═══════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════


def discover_projects(root: Path) -> List[Path]:
    """作品库里待迁移的作品。

    判据用 ProjectManager.is_library_entry：备份目录里同样有 chapters/，
    认它为一部作品就会去改它（那正是"备份"要留下的改名前现场）。
    """
    from app.services.project.project_manager import ProjectManager

    root = Path(root)
    if not root.is_dir():
        return []
    return [
        p for p in sorted(root.iterdir())
        if ProjectManager.is_library_entry(p) and (p / CHAPTERS_DIR_NAME).is_dir()
    ]


def render_plan(plan: ProjectPlan) -> str:
    lines = [f"\n📖 {plan.label}"]
    if plan.already_current:
        lines.append("  已是新格式，无需迁移")
        return "\n".join(lines)

    lines.append(f"  章节 {len(plan.chapters)} 章，编号 {', '.join(str(c.chapter_no) for c in plan.chapters[:12])}"
                 + (" …" if len(plan.chapters) > 12 else ""))
    if plan.renames:
        lines.append(f"  改文件名 {len(plan.renames)} 处：")
        for c in plan.renames[:10]:
            lines.append(f"    {c.src.name} → {c.dst_name}")
        if len(plan.renames) > 10:
            lines.append(f"    …另 {len(plan.renames) - 10} 处")
    else:
        lines.append("  改文件名 0 处（投影已就位）")

    lines.append(f"  L1 索引：保留 {len(plan.kept_l1)}，丢弃 {len(plan.dropped_l1)}")
    if plan.derived_removed:
        lines.append("  删除派生物：" + "、".join(plan.derived_removed))
    for w in plan.warnings:
        lines.append(f"  ⚠️  {w}")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    from app.core.paths import PROJECTS_ROOT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects-root", default=PROJECTS_ROOT,
                        help="作品目录的父目录（默认与运行时同一个根）")
    parser.add_argument("--project", action="append", default=[],
                        help="只迁移指定的作品目录，可重复")
    parser.add_argument("--apply", action="store_true", help="真正执行（默认只打印计划）")
    args = parser.parse_args(argv)

    targets = [Path(p) for p in args.project] or discover_projects(Path(args.projects_root))
    if not targets:
        print(f"没有找到任何作品目录：{args.projects_root}")
        return 1

    plans = [plan_project(p) for p in targets]
    for plan in plans:
        print(render_plan(plan))

    todo = [p for p in plans if not p.is_noop]
    print(f"\n共 {len(plans)} 部作品，需要迁移 {len(todo)} 部")
    if not args.apply:
        print("这是 dry-run。确认无误后加 --apply 执行"
              "（执行前会把 chapters/ 与 .novelai/ 备份到作品库外的 migration-backups/）。")
        return 0

    for plan in todo:
        print(f"\n▶ 迁移 {plan.label}")
        apply_plan(plan)
    print("\n✅ 迁移完成。请重新打开作品。Ln/进度等派生物已清掉，下次建索引时从保留的 L1 重建；"
          "图谱是 L1 的只读投影，没有「重建图谱」这一步。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
