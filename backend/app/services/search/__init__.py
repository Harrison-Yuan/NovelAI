"""搜索服务模块

向量检索只有一层：L1 实体/摘要向量库（l1_entity_vector_store），它的写入方是统一提取器。
曾有第二套"整章正文 faiss 向量索引"（faiss_local_search + vector_reader），
唯一写入方法 add_or_update_content 全仓零调用方 —— 索引永远是空的，读通道却注册成了
agent 工具，每次搜索都静默降级成关键词匹配。那条死通道已摘除。

bm25_search.py 同样是零 importer（ARCHITECTURE.md N13 已记），但它是有真实排序能力的
关键词检索，接线成本远低于向量库；是否启用属于单独一次决策，这里先原样留着。
"""

from .l1_entity_vector_store import L1EntityVectorStore, get_l1_entity_store

__all__ = [
    "get_embedding",
    "get_embeddings_batch",
    "get_embedding_service",
    "L1EntityVectorStore",
    "get_l1_entity_store",
]
