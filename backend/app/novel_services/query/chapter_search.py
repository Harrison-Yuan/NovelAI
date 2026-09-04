"""章节正文关键词检索 —— 逐章扫正文，命中即返回。

这里以前是"语义搜索服务"：走向量索引，向量不可用时降级为关键词匹配。
向量那半边的写入方全仓零调用（整章 faiss 索引从来没被喂过数据），
于是这个服务 100% 的时间都在跑关键词匹配，却对外报称"语义搜索"、
还固定回一个 score=0.5 冒充相关度。现在把名字和行为对齐：
它就是一次全文关键词检索，也就只做这一件事。

章节身份（id / chapter_no / order / title）一律取章节索引，不在这里二次拼装。
"""

from pathlib import Path
from typing import Dict, List

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterSearchService:
    """按关键词在全部章节正文里检索"""

    def __init__(self, project_path: Path):
        self.project_path = project_path

    async def search_chapters(self, query: str, limit: int = 5) -> Dict:
        """逐章做子串匹配，返回前 limit 个命中。

        Returns:
            {"results": [...], "total": int, "truncated": bool}
            每条含 chapter_id / chapter_no / order / title / snippet。
            不再给 score：匹配没有相关度排序，填一个常数只会让模型以为它被排过序。

        `truncated` 是**"还有章节没打开过"**，不是"还有章节命中"——凑够 limit 就提前
        停手是为了不整库读盘，但代价是这一趟的结论只覆盖扫过的那部分。调用方拿到
        truncated=True 时不得把 results 的条数当成"全书共有几章命中"。
        """
        from app.novel_services import chapter_utils

        needle = query.casefold()
        results: List[Dict] = []
        truncated = False
        for chapter in chapter_utils.list_chapters(self.project_path):
            if len(results) >= limit:
                truncated = True
                break
            content = chapter_utils.read_chapter(self.project_path, chapter.chapter_no)
            if not content:
                continue
            position = content.casefold().find(needle)
            if position < 0:
                continue

            results.append({
                "chapter_id": chapter.chapter_id,
                "chapter_no": chapter.chapter_no,
                "order": chapter.order,
                "title": chapter.title,
                "snippet": _around_match(content, position, len(needle)),
            })

        logger.info(f"🔎 关键词检索「{query}」命中 {len(results)} 章（扫完={not truncated}）")
        return {"results": results, "total": len(results), "truncated": truncated}


def _around_match(content: str, position: int, needle_length: int, span: int = 60) -> str:
    """取命中处前后各 span 字作为片段，让模型一眼看到"是哪句话中的"。

    以前这里固定回 content[:100]（章节开头），命中的词在不在里面全看运气——
    搜"戒指"返回第一章开头的环境描写，模型据此判断"这章相关"其实是错觉。
    """
    start = max(0, position - span)
    end = min(len(content), position + needle_length + span)
    snippet = content[start:end].strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    return f"{prefix}{snippet}{suffix}"
