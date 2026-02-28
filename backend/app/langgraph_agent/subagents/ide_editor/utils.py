"""
ide_editor/utils.py — 底层写入工具函数（单一数据源）

设计铁律：
  所有 Agent 发起的章节写入都调用 write_chapter_to_disk()
  无论是 IDEEditor 子图还是 edit_chapter 工具调用，底层只有这一个函数。

职责：
  1. 检查文件是否存在（区分 create / update）
  2. 调用 ChapterWriter 执行写入
  3. 推送 SSE chapter_written 通知（前端自动刷新章节列表）
  4. 返回结构化结果

不负责：
  - 重试逻辑（由 IDEEditor 的 execute_write_node 负责）
  - Human Review（由主图的 human_review_node 负责）
  - 内容生成（由 Ghostwriter/Polisher 负责）
"""

import re
from pathlib import Path
from typing import Optional, TypedDict

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class WriteResult(TypedDict):
    success: bool
    chapter_id: str
    is_new: bool
    word_count: int
    error: str        # 写失败时的错误信息，成功时为空字符串


async def write_chapter_to_disk(
    chapter_id: str,
    content: str,
    project_path: Path,
    chapter_title: Optional[str] = None,
    push_sse: bool = True,
) -> WriteResult:
    """
    将章节内容写入磁盘 —— 所有 Agent 写入的唯一入口。

    Args:
        chapter_id:     目标章节 ID（如 chapter_00001）
        content:        待写入的纯文本内容（已由 Ghostwriter/Polisher 生成）
        project_path:   项目根路径（Path 对象）
        chapter_title:  章节标题（新建时使用，若为空则从 content 首行提取）
        push_sse:       是否推送 SSE chapter_written 通知（默认 True）

    Returns:
        WriteResult —— {success, chapter_id, is_new, word_count, error}
    """
    chapters_dir = project_path / "chapters"
    chapter_file = chapters_dir / f"{chapter_id}.md"
    is_new = not chapter_file.exists()

    try:
        from app.novel_tools.data.chapter_writer import ChapterWriter
        writer = ChapterWriter()

        if is_new:
            # ── 新建章节 ──
            # 尝试从内容首行提取标题，降级为 chapter_id 派生
            if not chapter_title:
                first_line = content.split("\n")[0].strip()
                if first_line.startswith("# "):
                    chapter_title = first_line[2:].strip()
                    content = "\n".join(content.split("\n")[1:]).strip()
                else:
                    m = re.match(r"chapter_0*(\d+)", chapter_id)
                    chapter_title = f"第{m.group(1)}章" if m else chapter_id

            success = writer.create_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                title=chapter_title,
                content=content,
            )
            op = "新建"
        else:
            # ── 更新章节 ──
            success = writer.update_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                content=content,
                mode="replace",
            )
            op = "更新"

        if not success:
            error_msg = f"ChapterWriter.{op}_chapter 返回 False"
            logger.error(f"❌ write_chapter_to_disk 失败: {error_msg}")
            return WriteResult(
                success=False, chapter_id=chapter_id,
                is_new=is_new, word_count=0, error=error_msg
            )

        word_count = len(content)
        logger.info(f"💾 write_chapter_to_disk [{op}] 成功: {chapter_id} ({word_count} 字)")

        # ── 推送 SSE 通知（前端章节列表自动刷新）──
        if push_sse:
            try:
                from app.langgraph_agent.sse.service import push_complete
                await push_complete(
                    agent="Supervisor",
                    content=f"章节 {chapter_id} 已{op}",
                    success=True,
                    summary=f"章节 {chapter_id} 已{op}（{word_count} 字）",
                    chapter_written={
                        "chapter_id": chapter_id,
                        "is_new": is_new,
                        "word_count": word_count,
                    },
                )
                logger.info(f"📡 SSE chapter_written 通知已推送: {chapter_id}, is_new={is_new}")
            except Exception as sse_err:
                # SSE 推送失败不影响写入结果
                logger.warning(f"⚠️ SSE 通知推送失败（不影响写入）: {sse_err}")

        return WriteResult(
            success=True, chapter_id=chapter_id,
            is_new=is_new, word_count=word_count, error=""
        )

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        logger.error(f"❌ write_chapter_to_disk 异常: {error_msg}", exc_info=True)
        return WriteResult(
            success=False, chapter_id=chapter_id,
            is_new=is_new, word_count=0, error=error_msg
        )
