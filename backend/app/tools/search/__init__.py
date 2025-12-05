"""
搜索工具模块

提供语义搜索和精确搜索功能
"""

from .semantic_search import semantic_search_novel
from .exact_search import exact_search_novel

__all__ = [
    "semantic_search_novel",
    "exact_search_novel"
]
