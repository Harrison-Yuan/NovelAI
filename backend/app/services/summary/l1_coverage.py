"""
L1 索引覆盖度（单一真源）

索引"好了没有"这件事，系统里曾有 5 套口径（文件存在 / text_hash 对账 / mtime 新鲜度 /
registry 快照 / 前端 API 字段），导致"UI 显示已索引、构建链路判定要重提"。
本模块把判定收敛到一处：以 text_hash 对账为准，与 needs_reindex、全局索引构建链路同一口径。

消费方三个，全部从这里取数，不再各算各的：
- HTTP：GET /api/global-index/coverage（侧栏"待索引 N"徽标与清单）
- agent：index_status 工具（模型自查）
- prompt：index_coverage_section（仅在有缺口时注入）

性能：mtime 快路径免哈希。章节文件不比 L1 新 → 直接判定已索引（保存 L1 必然晚于其源章节
写入，故 mtime 不后退时该推断成立）；只有"章节比索引新"的少数章才读全文算哈希。
一部 2000 章的书，稳态下这里只是 2000 次 stat。
"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

from app.core.logging_config import get_logger
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

# 缺口原因：missing = 从未提取；stale = 章节改写过，索引内容与正文不一致
REASON_MISSING = "missing"
REASON_STALE = "stale"


@dataclass
class L1Coverage:
    """L1 索引覆盖度"""

    total: int = 0
    indexed: int = 0
    # 每项：{"chapter_id": str, "order": int, "title": str, "reason": missing|stale}
    pending: List[Dict] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.total > 0 and not self.pending

    @property
    def stale_count(self) -> int:
        return sum(1 for p in self.pending if p["reason"] == REASON_STALE)


def list_chapter_files(project_path: Union[str, Path]) -> List[Dict]:
    """枚举真实章节清单 → [{"id": 文件名 stem, "order": int, "title": str, "path": Path}]

    id 用文件名 stem，与 L1 文件名、registry 保持同一身份（形如 chapter_00001 或
    chapter_00001_开局）。不读文件内容，只解析文件名，成本是一次 glob。
    """
    chapters_dir = Path(project_path) / "chapters"
    if not chapters_dir.exists():
        return []

    chapters: List[Dict] = []
    for ch_file in sorted(chapters_dir.glob("chapter_*.md")):
        parts = ch_file.stem.split("_", 2)  # ['chapter', '00001', '标题?']
        if len(parts) < 2:
            continue
        try:
            order = int(parts[1])
        except ValueError:
            continue
        chapters.append(
            {
                "id": ch_file.stem,
                "order": order,
                "title": parts[2] if len(parts) > 2 else f"第{order}章",
                "path": ch_file,
            }
        )
    chapters.sort(key=lambda c: c["order"])
    return chapters


def compute_l1_coverage(project_path: Union[str, Path]) -> L1Coverage:
    """计算当前作品的 L1 索引覆盖度（唯一判定入口）"""
    result = L1Coverage()

    path = Path(project_path)
    chapters = list_chapter_files(path)
    result.total = len(chapters)
    if not chapters:
        return result

    index_dir = StorageConfig.get_l1_index_dir(path)
    # 懒建：全部命中 mtime 快路径时不读任何 L1，稳态下这里只有一次 glob + N 次 stat
    store: Optional[L1IndexStore] = None

    for ch in chapters:
        l1_path = index_dir / f"{ch['id']}.json"

        if not l1_path.exists():
            result.pending.append(_gap(ch, REASON_MISSING))
            continue

        # 快路径：章节不比索引新 → 索引必然来自当前正文，免读全文
        try:
            if ch["path"].stat().st_mtime <= l1_path.stat().st_mtime:
                result.indexed += 1
                continue
        except OSError:
            pass  # stat 失败则退回哈希对账

        content = _read_text(ch["path"])
        if content is None:
            result.pending.append(_gap(ch, REASON_MISSING))
            continue

        if store is None:
            store = L1IndexStore(path)
        text_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
        if store.needs_reindex(ch["id"], text_hash):
            result.pending.append(_gap(ch, REASON_STALE))
        else:
            result.indexed += 1

    return result


def _gap(chapter: Dict, reason: str) -> Dict:
    return {
        "chapter_id": chapter["id"],
        "order": chapter["order"],
        "title": chapter["title"],
        "reason": reason,
    }


def _read_text(file_path: Path) -> Optional[str]:
    try:
        return file_path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"读取章节文件失败（视为缺索引）: {file_path}, {e}")
        return None
