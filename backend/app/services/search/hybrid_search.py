"""
混合搜索服务
结合 BM25 关键词搜索和 Faiss 向量搜索
使用 RRF (Reciprocal Rank Fusion) 进行结果融合 — 2026 最佳实践

RRF 公式: score(d) = Σ 1/(k + rank_i(d))
  - k=60（标准常数）
  - 按排名而非分数绝对值融合，消除 BM25/向量分数分布差异
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from app.core.logging_config import get_logger
from app.services.search.bm25_search import get_bm25_search_service
from app.services.search.faiss_local_search import VectorIndexEngine
from app.services.search.search_common import SearchError, SearchErrorCode, normalize_query

logger = get_logger(__name__)

# RRF 常数（业界标准值）
RRF_K = 60


@dataclass
class SearchResult:
    """搜索结果"""
    chapter_id: str
    work_id: str
    user_id: int
    title: str
    content: str
    final_score: float
    metadata: Dict[str, Any]
    source: str  # 'bm25', 'vector', 'hybrid'


class HybridSearchService:
    """混合搜索服务（RRF 融合）"""
    
    def __init__(self):
        self.bm25_service = None
        self.faiss_service = None
    
    async def initialize(self, faiss_service: VectorIndexEngine):
        """初始化混合搜索服务"""
        try:
            self.bm25_service = await get_bm25_search_service()
            self.faiss_service = faiss_service
            
            logger.info("✅ 混合搜索初始化完成 (RRF k=60)")
            
        except Exception as e:
            logger.error(f"❌ 混合搜索初始化失败: {e}")
            raise
    
    async def search(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10,
        bm25_limit: int = 20,
        vector_limit: int = 20,
        score_threshold: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        RRF 混合搜索

        Args:
            query: 查询字符串（规范化：trim / 折叠空白 / 拒绝 NUL）
            work_id: 作品ID过滤
            user_id: 用户ID过滤
            limit: 最终返回结果数量
            bm25_limit: BM25 搜索返回数量
            vector_limit: 向量搜索返回数量
            score_threshold: RRF 分数阈值（0.0 不过滤）

        Returns:
            搜索结果列表，按 RRF 分数降序

        Raises:
            SearchError: QUERY_EMPTY / QUERY_INVALID / EMBEDDING_*（环境失败，由上层降级）
        """
        normalized = normalize_query(query)

        if not self.bm25_service or not self.faiss_service:
            raise SearchError(SearchErrorCode.INDEX_DISABLED, "混合搜索服务未初始化")

        # 1. BM25 关键词搜索
        bm25_results = await self.bm25_service.search(
            query=normalized,
            work_id=work_id,
            user_id=user_id,
            limit=bm25_limit
        )

        # 2. Faiss 向量搜索（环境失败抛 SearchError，不伪装成空结果）
        vector_results = await self.faiss_service.search_similar(
            query=normalized,
            work_id=work_id,
            user_id=user_id,
            limit=vector_limit,
            score_threshold=0.3
        )

        # 3. RRF 融合
        merged = self._rrf_fusion(bm25_results, vector_results)

        # 4. 按 RRF 分数排序
        ranked = sorted(merged.values(), key=lambda x: x['final_score'], reverse=True)

        # 5. 过滤 + 截断
        final_results = [
            r for r in ranked
            if r['final_score'] >= score_threshold
        ][:limit]

        logger.info(
            f"RRF搜索完成: 查询='{normalized}', "
            f"BM25={len(bm25_results)}, Vector={len(vector_results)}, "
            f"最终={len(final_results)}"
        )

        return final_results

    def _rrf_fusion(
        self,
        bm25_results: List[Dict[str, Any]],
        vector_results: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Reciprocal Rank Fusion

        对每个结果列表按 rank 计算 RRF 分数:
          rrf(d) = Σ 1/(k + rank_i(d))

        BM25 和向量搜索的分数分布完全不同（BM25 无上界，向量在 [0,1]），
        RRF 只关心排名不关心绝对值，天然解决分布差异问题。

        Rank 从 1 开始（rank=1 是最佳结果）。
        """
        merged: Dict[str, Dict[str, Any]] = {}
        k = RRF_K

        # 处理 BM25 排名（按 score 降序）
        for rank, r in enumerate(bm25_results, start=1):
            doc_id = r['chapter_id']
            if doc_id not in merged:
                merged[doc_id] = {
                    'chapter_id': doc_id,
                    'work_id': r['work_id'],
                    'user_id': r['user_id'],
                    'title': r.get('title', ''),
                    'content': r['content'],
                    'metadata': r.get('metadata', {}),
                    'source': 'bm25',
                }
            merged[doc_id]['final_score'] = merged[doc_id].get('final_score', 0.0) + 1.0 / (k + rank)

        # 处理向量搜索排名（按 similarity 降序）
        vec_sorted = sorted(vector_results, key=lambda r: r.get('similarity', 0), reverse=True)
        for rank, r in enumerate(vec_sorted, start=1):
            doc_id = r['chapter_id']
            if doc_id in merged:
                merged[doc_id]['source'] = 'hybrid'
            else:
                merged[doc_id] = {
                    'chapter_id': doc_id,
                    'work_id': r['work_id'],
                    'user_id': r['user_id'],
                    'title': r['metadata'].get('title', ''),
                    'content': r['content'],
                    'metadata': r.get('metadata', {}),
                    'source': 'vector',
                }
            merged[doc_id]['final_score'] = merged[doc_id].get('final_score', 0.0) + 1.0 / (k + rank)

        return merged
    
    async def add_or_update_document(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """同时更新 BM25 和 Faiss 索引"""
        try:
            # 更新 BM25 索引
            bm25_success = await self.bm25_service.add_or_update_document(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                content=content,
                metadata=metadata
            )
            
            # 更新 Faiss 索引
            faiss_success = await self.faiss_service.add_or_update_content(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                content=content,
                metadata=metadata
            )
            
            return bm25_success and faiss_success
            
        except Exception as e:
            logger.error(f"更新混合索引失败 {chapter_id}: {e}")
            return False
    
    async def delete_document(self, chapter_id: str, work_id: str) -> bool:
        """同时删除 BM25 和 Faiss 索引"""
        try:
            # 删除 BM25 索引
            bm25_success = await self.bm25_service.delete_document(
                chapter_id=chapter_id,
                work_id=work_id
            )
            
            # 删除 Faiss 索引
            faiss_success = await self.faiss_service.delete_content(
                chapter_id=chapter_id
            )
            
            return bm25_success and faiss_success
            
        except Exception as e:
            logger.error(f"删除混合索引失败 {chapter_id}: {e}")
            return False


# 全局单例
_hybrid_search_service: Optional[HybridSearchService] = None


async def get_hybrid_search_service(
    faiss_service: VectorIndexEngine,
) -> HybridSearchService:
    """获取混合搜索服务单例（RRF 融合，无需手动调权重）"""
    global _hybrid_search_service
    if _hybrid_search_service is None:
        _hybrid_search_service = HybridSearchService()
        await _hybrid_search_service.initialize(faiss_service)
    return _hybrid_search_service
