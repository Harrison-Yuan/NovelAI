"""检索共享工具

只剩查询规范化与错误码（search_common）。

三条检索通道都在这里消失过：
- "整章正文 faiss 向量索引"（faiss_local_search + vector_reader）：唯一写入方法
  add_or_update_content 全仓零调用方 —— 索引永远是空的，读通道却注册成了 agent 工具，
  每次搜索都静默降级成关键词匹配。
- "BM25 关键词检索"（bm25_search）：全仓零 importer，落盘目录还写成进程相对路径。
- "L1 实体/事件向量库"（l1_entity_vector_store + 两级 embedding 服务）：有写入方，
  但写入方喂的是 L1 原子单元，而索引函数读的是顶层 events/entities/relations ——
  键根本不存在，added 恒为 0，磁盘上从没出现过一份按作品分片的库文件。
  工具名却叫 search_entities_events，模型每次调用都拿到"没有相关实体"。

结论：章节正文关键词匹配（novel_services/query/chapter_search.py）是现在唯一的检索。
要恢复语义检索，前提是先有一个"确实写得进数据并被验证读得出"的索引。
"""

from .search_common import SearchError, SearchErrorCode, normalize_query

__all__ = [
    "SearchError",
    "SearchErrorCode",
    "normalize_query",
]
