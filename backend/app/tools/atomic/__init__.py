"""原子工具模块 - 单核Agent架构的核心工具集

设计原则：
- 每个工具只做一件事
- 参数接受精确值，不接受自然语言描述
- 与文件系统/KB直接交互，不经过中间路由层

这里曾有过一个 search_tool（"统一搜索"，并发查多个源）。它挂的两个源里
`query_graph` 从没注册过、`search_entities_events` 背后那套实体向量库从没写进过
一条数据 —— 一次调用实际只有 search_chapters 一个源干活，那就直接暴露
search_chapters（在 tools/knowledge/search_tools.py），不要一层会撒谎的转发。
"""

from app.tools.atomic.file_tools import (
    glob_tool,
    grep_tool,
    read_file_tool,
    write_file_tool,
    edit_file_tool,
    create_chapter_tool,
)
from app.tools.atomic.task_done_tool import task_done_tool

__all__ = [
    "glob_tool",
    "grep_tool",
    "read_file_tool",
    "write_file_tool",
    "edit_file_tool",
    "create_chapter_tool",
    "task_done_tool",
]
