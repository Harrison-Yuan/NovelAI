"""章节写路径 —— 唯一允许改动 chapters/ 与 chapters.json 的地方。

## 每个操作动几样东西

    create  领编号 → 写文件（投影命名） → 编号进顺序表
    save    备份旧版本 → 写正文（保留 H1）
    rename  改 H1 → 按新标题重命名投影文件        ← 到此为止，下游一个都不动
    delete  删文件 → 编号移出顺序表（编号永不复用）
    move    只改顺序表的数组位置                   ← 连文件都不碰

改名/挪序之所以这么便宜，是因为身份（chapter_no）不携带标题也不携带顺序：
L1 索引、版本目录、图谱、向量全都按 chapter_id 寻址，改标题改顺序不会让它们失配。
旧实现里改名要连着搬文件名、改 H1、换映射表条目、换 L1 文件名、换版本目录、
换前端本地键（实测一次改名就把已提取的摘要判成"从未提取"），那套补丁就是本模块
要消灭的东西。

## 不做什么

不写"同步映射表"：映射表已经没了，字数/标题/时间戳都是读的时候从文件现算的派生值。
顺序表登记的也不是磁盘上已有的事实（磁盘上没有任何地方存着"第几章"），所以它必须显式维护。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import (
    CHAPTERS_DIR_NAME,
    display_file_name,
    format_id,
    is_valid_chapter_no,
)
from app.services.chapter.chapter_index import ChapterEntry, ChapterIndex
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_text import extract_title, render, replace_title

logger = get_logger(__name__)


class ChapterNotFound(KeyError):
    """按 chapter_no 找不到章节（文件不在磁盘上，或从未登记过）"""


class InvalidChapterNo(ValueError):
    """传入的编号本身就不合法（<=0 或非整数）"""


class ChapterNameCollision(RuntimeError):
    """目标文件名被别的编号占用。编号唯一 ⇒ 这只可能是外部塞进来的同名文件。"""


class ChapterStore:
    """章节写操作集合。每次调用都直达磁盘，不留任何进程内状态。"""

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.chapters_dir = self.project_path / CHAPTERS_DIR_NAME
        self.manifest = ChapterManifest(self.project_path)
        self.index = ChapterIndex(self.project_path, self.manifest)

    # ==================== 内部 ====================

    def _entry_or_raise(self, chapter_no: int) -> ChapterEntry:
        if not is_valid_chapter_no(chapter_no):
            raise InvalidChapterNo(f"非法章节编号: {chapter_no!r}")
        entry = self.index.by_no(chapter_no)
        if entry is None:
            raise ChapterNotFound(f"章节不存在: {format_id(chapter_no)}")
        return entry

    def _atomic_write(self, path: Path, text: str) -> None:
        """先写临时文件再 replace：写一半崩溃不会留下半截正文。"""
        import os
        import tempfile

        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    # ==================== 操作 ====================

    def create(
        self, title: str, content: str = "", at_order: Optional[int] = None
    ) -> ChapterEntry:
        """新建一章：领一个永不复用的编号，落盘并进入顺序表。

        at_order 为 None 时追加到末尾；给了就把编号插到那个显示位置。
        插章不改任何其它章的编号 —— 它们只是数组位置后移。
        """
        chapter_no = self.manifest.allocate(order=at_order)
        target = self.chapters_dir / display_file_name(chapter_no, title)
        if target.exists():
            # 编号唯一 ⇒ 正常不会撞。撞了说明盘上有来历不明的同名文件，硬失败比改名安全
            self.manifest.remove(chapter_no)
            raise ChapterNameCollision(f"目标文件已存在: {target.name}")

        self._atomic_write(target, render(title, content))
        logger.info(f"✅ 章节已创建: {target.name} (chapter_no={chapter_no})")
        return self._entry_or_raise(chapter_no)

    def create_many(self, items) -> List[ChapterEntry]:
        """批量建章（导入整本用）。一次领号、一次登记、逐章落盘。

        先校验所有目标文件名再动手：导入到一半才发现撞名，会留下半本书。
        items 是可迭代的 (title, content)。
        """
        plan = list(items)
        if not plan:
            return []

        chapter_nos = self.manifest.allocate_many(len(plan))
        targets = [
            self.chapters_dir / display_file_name(no, title)
            for no, (title, _) in zip(chapter_nos, plan)
        ]
        taken = [t for t in targets if t.exists()]
        if taken:
            for no in chapter_nos:
                self.manifest.remove(no)
            raise ChapterNameCollision(
                f"导入目标已被占用（{len(taken)} 个），例: {[t.name for t in taken[:3]]}"
            )

        for no, (title, content), target in zip(chapter_nos, plan, targets):
            self._atomic_write(target, render(title, content))

        logger.info(f"✅ 批量建章完成: {len(plan)} 章（{format_id(chapter_nos[0])} 起）")
        return [self._entry_or_raise(no) for no in chapter_nos]

    def save_content(
        self,
        chapter_no: int,
        content: str,
        force_version: bool = False,
        version_source: str = "",
    ) -> ChapterEntry:
        """保存正文。content 是不含 H1 的正文（与 body_of/read 返回的形态一致）。

        标题从现有 H1 取回并保留：前端保存正文时不携带标题，
        若这里不保留，一次自动保存就会把标题行抹掉。

        Args:
            force_version: 覆盖之前一定先存一版（⌘S 走这一条）
            version_source: 显式指定那一版的来源标记，非空即隐含 force_version。
                给的是"这一版凭什么值得留"的语义：退回某一版之前存下的当前稿标
                pre_rollback，而不是混进"手动保存"里 —— 作者翻历史时要能认出
                "我退回之前那一版长什么样"。
        """
        entry = self._entry_or_raise(chapter_no)
        chapter_id = entry.chapter_id

        old_text = entry.path.read_text(encoding="utf-8") if entry.path.exists() else ""
        if old_text.strip():
            self._backup(chapter_id, old_text, force_version, version_source)

        # 标题以现有 H1 为准；老文件没有 H1 时用顺序表算出的兜底名
        title = extract_title(old_text) or entry.title
        self._atomic_write(entry.path, render(title, content))

        # 文件名不跟着正文动：投影只由 (编号, 标题) 决定
        return self._entry_or_raise(chapter_no)

    def rename(self, chapter_no: int, title: str) -> ChapterEntry:
        """改标题：改 H1 + 按新标题重命名投影文件。到此为止。

        L1 索引、版本目录、图谱、向量都按 chapter_id 寻址，一个都不用迁移；
        顺序表也不动（它只存编号）。旧实现把标题编进了身份，改名要连带换
        L1 文件名、换版本目录名、换前端本地键，漏一处就是"摘要凭空消失"。
        """
        entry = self._entry_or_raise(chapter_no)

        old_text = entry.path.read_text(encoding="utf-8")
        # 改名不动正文，存下来的是"改名前那一版"：它属于里程碑档，不该和作者敲键盘
        # 产生的快照共用一条衰减曲线（标 manual_save 时它会被当成一次普通手改挤掉）
        self._backup(
            entry.chapter_id, old_text, force_version=True, version_source="rename"
        )
        self._atomic_write(entry.path, replace_title(old_text, title))

        target = self.chapters_dir / display_file_name(chapter_no, title)
        if target != entry.path:
            if target.exists():
                raise ChapterNameCollision(f"目标文件名已占用: {target.name}")
            entry.path.rename(target)
            logger.info(f"✅ 章节已改名: {entry.path.name} -> {target.name}（身份不变）")

        return self._entry_or_raise(chapter_no)

    def delete(self, chapter_no: int) -> bool:
        """删除章节：删文件 + 移出顺序表。编号不回退，永不复用。

        版本目录保留：删章是用户动作，但历史快照留一手比立即销毁更可挽回，
        且编号不复用 ⇒ 它不可能被冒名成新章。
        """
        entry = self._entry_or_raise(chapter_no)
        entry.path.unlink()
        self.manifest.remove(chapter_no)
        logger.info(f"✅ 章节已删除: {entry.path.name} (chapter_no={chapter_no}，编号不复用)")
        return True

    def move(self, chapter_no: int, target_order: int) -> ChapterEntry:
        """挪动显示位置。只改数组位置，不碰文件也不碰编号。"""
        self._entry_or_raise(chapter_no)
        self.manifest.move(chapter_no, target_order)
        return self._entry_or_raise(chapter_no)

    # ==================== 版本 ====================

    def _backup(
        self, chapter_id: str, old_text: str, force_version: bool, version_source: str = ""
    ) -> None:
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager

        try:
            mgr = ChapterVersionManager(self.project_path)
            source = version_source or ("manual_save" if force_version else "user_edit")
            # 显式给了来源就等于"这一版必须留"：调用方知道自己在干什么（AI 覆盖前、
            # 退回前），不该再被 user_edit 那个 60 秒去重窗口悄悄吞掉。
            if force_version or version_source or mgr.should_save_version(chapter_id, source):
                mgr.save_version(
                    chapter_id=chapter_id,
                    content=old_text,
                    source=source,
                )
        except Exception as e:
            # 备份失败不阻塞保存：正文比旧版本快照重要，但必须留下痕迹
            logger.warning(f"⚠️ 版本备份失败（不影响保存）: {chapter_id}, {e}")
