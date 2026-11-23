"""章节读路径的唯一入口 —— 全部转发到 ChapterIndex / ChapterManifest。

这里**没有** register / update / add 之类的函数：读路径不接受"维护事实"的操作。
事实只有两处 —— 章节文件本身（正文、标题）与 chapters.json（顺序），
其余一律是每次现算的派生视图。这条边界是本次改造的核心：
一旦允许"顺手登记一下"，就会回到 ChapterRegistry 那种"写入点忘了登记 →
按 order 取章节报「不存在」→ agent 任务静默中断"的结构。

也**不留缓存**：ChapterIndex 内部有带指纹校验的元数据缓存，命中前必比 (size, mtime_ns)，
所以这里再套一层实例缓存只会多出一个会过期的东西。

## 消费方约定

拿到的都是 ChapterEntry（不可变 dataclass），按属性取：
    entry.chapter_no / entry.chapter_id / entry.order / entry.title
    entry.word_count / entry.path
它不支持下标访问 —— 老的 dict 写法（chapter["file_path"]）会直接 TypeError。
这是故意的：换线期间宁可炸在启动/调用时，也不要静默读到 None 再继续往下算。
"""

from pathlib import Path
from typing import Dict, List, Optional

from app.core.logging_config import get_logger
from app.services.chapter.chapter_index import ChapterEntry, ChapterIndex
from app.services.chapter.chapter_manifest import ChapterManifest

logger = get_logger(__name__)

__all__ = [
    "ChapterEntry",
    "list_chapters",
    "get_chapter",
    "get_chapter_by_order",
    "get_chapter_by_id",
    "read_chapter",
    "total_chapters",
    "public_list",
    "move_chapter",
    "next_chapter_no",
    "chapter_file_name",
    "reconcile_chapters",
    "chapter_problems",
    "repair_chapter_projections",
    "live_chapter_ids",
]


# ==================== 在册面 ====================


def live_chapter_ids(project_path: Path) -> Optional[set]:
    """在册章的规范 id 集合（`chapter_00042` 这种，不是文件名）。读不出来 → `None`。

    为什么这条规则由这里持有，而不是每个读 L1 的地方自己 glob 完各自判断：
    改造前 `glob("chapter_*.json")` 这条动作在 `app/` 里有 **6 处**（`git show HEAD` 数出来的，
    分属 5 个文件：账本、图谱、圣经候选、跨章统计，以及 `L1IndexStore` 一个文件占两处），
    于是"这一章还算不算数"有六个各自的答案。而"L1 还在不在册"只有两个值是有意义的 ——
    空集是"这本书真的一章都没有"，`None` 是"我们没读到册面"。把后者当前者，
    一次目录读抖动就会被演成"整本书没有剧情"，而模型会照这句话向作者汇报。
    **这两个值不许合并，而它们唯一的分岔点只能有一处。**

    消费方拿到的语义：
    · `set`（含空集）→ 按它过滤，不在册的 L1 是删除没清干净的残留；
    · `None` → **不要过滤**（宁可带着可疑的派生继续算，也不许清空）。
    """
    try:
        return {e.chapter_id for e in list_chapters(project_path)}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 在册章清单读不出来，这一轮的派生不按册面过滤: {e}")
        return None


# ==================== 读 ====================


def _index(project_path: Path) -> ChapterIndex:
    return ChapterIndex(Path(project_path))


# ==================== 读 ====================


def list_chapters(project_path: Path) -> List[ChapterEntry]:
    """按显示顺序列出全部章节"""
    return _index(project_path).entries()


def get_chapter(project_path: Path, chapter_no: int) -> Optional[ChapterEntry]:
    """按身份取章。chapter_no 是整数主键，不是序号、不是文件名。"""
    return _index(project_path).by_no(chapter_no)


def get_chapter_by_order(project_path: Path, order: int) -> Optional[ChapterEntry]:
    """按显示序号（第几章，1-based）取章"""
    return _index(project_path).by_order(order)


def get_chapter_by_id(project_path: Path, chapter_id: str) -> Optional[ChapterEntry]:
    """按规范标识（format_id 的产物）取章。

    只认 `chapter_00055`，不认 `chapter_00055_标题` —— 后者是投影不是身份。
    """
    return _index(project_path).resolve(chapter_id)


def read_chapter(project_path: Path, chapter_no: int) -> Optional[str]:
    """读章节正文原文（含 H1 标题行）。找不到文件返回 None。"""
    entry = get_chapter(project_path, chapter_no)
    if entry is None:
        return None
    try:
        return entry.path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"⚠️ 章节正文读取失败: {entry.path.name}, {e}")
        return None


def total_chapters(project_path: Path) -> int:
    """章节总数（以磁盘上真实可解析的文件为准）"""
    return _index(project_path).total()


def public_list(project_path: Path) -> List[Dict]:
    """章节列表的对外视图：id / chapter_no / order / title / word_count / updated_at。

    绝对路径不外泄，也不带前端用不到的占位字段。
    """
    return _index(project_path).public_list()


# ==================== 顺序（身份不变，只动位置） ====================


def next_chapter_no(project_path: Path) -> int:
    """领一个新章节编号（永不复用）。落盘由调用方完成，清单登记也在同一处。"""
    return ChapterManifest(Path(project_path)).allocate()


def move_chapter(project_path: Path, chapter_no: int, target_order: int) -> bool:
    """挪动某一章的显示位置。只改 chapters.json 的数组位置，
    不碰文件、不碰编号，因此 L1 / 版本 / 图谱 / 向量全部零影响。"""
    return ChapterManifest(Path(project_path)).move(chapter_no, target_order)


def chapter_file_name(project_path: Path, chapter_no: int) -> Optional[str]:
    """某章当前应有的文件名（标题投影）。磁盘上的实际路径读 entry.path。"""
    entry = get_chapter(project_path, chapter_no)
    return entry.expected_file_name if entry else None


# ==================== 一致性 ====================


def reconcile_chapters(project_path: Path) -> Dict:
    """把磁盘上未登记的章节正式纳入顺序表（只补不删）"""
    return _index(project_path).reconcile()


def chapter_problems(project_path: Path) -> Dict:
    """ghost / orphan / conflicts / drift / unresolved 一次性报齐"""
    return _index(project_path).problems()


def repair_chapter_projections(project_path: Path, dry_run: bool = True) -> List[Dict]:
    """把漂移的文件名重命名回应有的样子。只有这一个动作，下游全部不动。"""
    return _index(project_path).repair_projections(dry_run=dry_run)
