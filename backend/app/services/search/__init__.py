"""搜索服务模块

向量检索只有一层：L1 实体/摘要向量库（l1_entity_vector_store），它的写入方是统一提取器。

曾有两条零调用方的检索通道，都已摘除：
- "整章正文 faiss 向量索引"（faiss_local_search + vector_reader）：唯一写入方法
  add_or_update_content 全仓零调用方 —— 索引永远是空的，读通道却注册成了 agent 工具，
  每次搜索都静默降级成关键词匹配。
- "BM25 关键词检索"（bm25_search）：全仓零 importer，且落盘目录写成进程相对路径
  `./data/bm25`，跟着启动位置漂移。
章节正文检索统一走关键词全文匹配（novel_services/query/chapter_search.py）。
"""

from .l1_entity_vector_store import L1EntityVectorStore, get_l1_entity_store

__all__ = [
    "get_embedding",
    "get_embeddings_batch",
    "get_embedding_service",
    "L1EntityVectorStore",
    "get_l1_entity_store",
]
