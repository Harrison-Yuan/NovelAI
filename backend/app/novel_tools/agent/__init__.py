"""Agent 工具层 - 工具接口

本模块提供 Agent 调用的工具接口，负责参数验证、调用 query 层、格式化输出。
"""

from .chapter_tools import (
    get_chapter_summary,
    get_chapter_tree,
    get_chapter_content,
    create_chapter,
    update_chapter_content,
    delete_chapter,
    move_chapter
)
from .search_tools import search_chapters_semantic
from .graph_tools import (
    query_entities,
    query_relationships,
    query_events,
    query_conflicts
)
from .l1_tools import query_chapter_l1_data
from .worldbible_tools import get_world_bible_context_tool as get_world_bible_context
from .generation_tools import generate_chapter_content_local_tool
from .history_tools import search_chat_history_tool, read_chat_history_tool
from .discovery_tools import get_tool_description_tool, list_tools_by_category_tool, get_tool_index
from .memorybank_tools import search_memory_bank_tool, read_memory_bank_tool, list_memory_bank_files_tool, get_memory_bank_index
from .output_tools import read_tool_output_tool, list_tool_outputs_tool
from .context_tools import get_continuation_context_tool, get_chapter_tail_tool

__all__ = [
    'get_chapter_summary',
    'get_chapter_tree',
    'get_chapter_content',
    'create_chapter',
    'update_chapter_content',
    'delete_chapter',
    'move_chapter',
    'search_chapters_semantic',
    'query_entities',
    'query_relationships',
    'query_events',
    'query_conflicts',
    'query_chapter_l1_data',
    'get_world_bible_context',
    'generate_chapter_content_local_tool',
    'search_chat_history_tool',
    'read_chat_history_tool',
    'get_tool_description_tool',
    'list_tools_by_category_tool',
    'get_tool_index',
    'search_memory_bank_tool',
    'read_memory_bank_tool',
    'list_memory_bank_files_tool',
    'get_memory_bank_index',
    'read_tool_output_tool',
    'list_tool_outputs_tool',
    'get_continuation_context_tool',
    'get_chapter_tail_tool',
]
