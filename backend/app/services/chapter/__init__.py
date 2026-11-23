"""章节服务模块 —— 身份、顺序、派生索引三件套。

分工（一个事实只存一处）：
    chapter_identity  身份：chapter_no 与它的规范字符串形态、文件名投影
    chapter_manifest  顺序：chapters.json（数组位置即顺序）
    chapter_index     派生视图：扫描 + 指纹缓存，只读，不提供登记接口
    chapter_text      正文纯函数：H1 标题、字数口径

消费方一律走 app/novel_services/chapter_utils，不直接 import 本包。
"""

from .chapter_identity import (
    InvalidChapterId,
    chapter_no_from_file_name,
    display_file_name,
    format_id,
    parse_id,
)
from .chapter_index import ChapterEntry, ChapterIndex
from .chapter_manifest import ChapterManifest, ChapterManifestError

__all__ = [
    "InvalidChapterId",
    "ChapterManifest",
    "ChapterManifestError",
    "ChapterIndex",
    "ChapterEntry",
    "format_id",
    "parse_id",
    "display_file_name",
    "chapter_no_from_file_name",
]
