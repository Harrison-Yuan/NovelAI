"""
混合搜索服务
结合 BM25 关键词搜索和 Faiss 向量搜索
实现 Cursor 风格的混合搜索策略
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from app.core.logging_config import get_logger
from app.services.search.bm25_search import get_bm25_search_service
from app.services.search.faiss_local_search import VectorIndexEngine

logger = get_logger(__name__)


@dataclass
class SearchResult:
    """搜索结果"""
    chapter_id: str
    work_id: str
    user_id: int
    title: str
    content: str
    bm25_score: float
    vector_score: float
    final_score: float
    metadata: Dict[str, Any]
    source: str  # 'bm25', 'vector', 'hybrid'


class HybridSearchService:
    """混合搜索服务"""
    
    def __init__(
        self,
        bm25_weight: float = 0.4,
        vector_weight: float = 0.6
    ):
        """
        初始化混合搜索
        
        Args:
            bm25_weight: BM25 权重（默认 0.4）
            vector_weight: 向量搜索权重（默认 0.6）
        """
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight
        
        self.bm25_service = None
        self.faiss_service = None
    
    async def initialize(self, faiss_service: VectorIndexEngine):
        """初始化混合搜索服务"""
        try:
            # 初始化 BM25 服务
            self.bm25_service = await get_bm25_search_service()
            
            # 使用传入的 Faiss 服务
            self.faiss_service = faiss_service
            
            logger.info(f"✅ 混合搜索初始化完成 (BM25: {self.bm25_weight}, Vector: {self.vector_weight})")
            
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
        混合搜索
        
        Args:
            query: 查询字符串
            work_id: 作品ID过滤
            user_id: 用户ID过滤
            limit: 最终返回结果数量
            bm25_limit: BM25 搜索返回数量
            vector_limit: 向量搜索返回数量
            score_threshold: 最终分数阈值
        
        Returns:
            搜索结果列表
        """
        try:
            # 1. BM25 关键词搜索
            bm25_results = await self.bm25_service.search(
                query=query,
                work_id=work_id,
                user_id=user_id,
                limit=bm25_limit
            )
            
            # 2. Faiss 向量搜索
            vector_results = await self.faiss_service.search_similar(
                query=query,
                work_id=work_id,
                user_id=user_id,
                limit=vector_limit,
                score_threshold=0.3  # 向量搜索的阈值
            )
            
            # 3. 归一化分数
            bm25_results = self._normalize_bm25_scores(bm25_results)
            vector_results = self._normalize_vector_scores(vector_results)
            
            # 4. 合并结果
            merged_results = self._merge_results(bm25_results, vector_results)
            
            # 5. 重新排序
            ranked_results = self._rerank(merged_results)
            
            # 6. 过滤低分结果
            filtered_results = [
                r for r in ranked_results 
                if r['final_score'] >= score_threshold
            ]
            
            # 7. 限制结果数量
            final_results = filtered_results[:limit]
            
            logger.info(
                f"混合搜索完成: 查询='{query}', "
                f"BM25={len(bm25_results)}, Vector={len(vector_results)}, "
                f"合并={len(merged_results)}, 最终={len(final_results)}"
            )
            
            return final_results
            
        except Exception as e:
            logger.error(f"混合搜索失败: {e}")
            return []
    
    def _normalize_bm25_scores(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """归一化 BM25 分数到 [0, 1]"""
        if not results:
            return []
        
        # 找到最大分数
        max_score = max(r['score'] for r in results)
        
        if max_score == 0:
            return results
        
        # 归一化
        for r in results:
            r['normalized_score'] = r['score'] / max_score
        
        return results
    
    def _normalize_vector_scores(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """归一化向量分数到 [0, 1]"""
        if not results:
            return []
        
        # 向量相似度已经在 [0, 1] 范围内
        for r in results:
            r['normalized_score'] = r.get('similarity', 0.0)
        
        return results
    
    def _merge_results(
        self,
        bm25_results: List[Dict[str, Any]],
        vector_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """合并 BM25 和向量搜索结果"""
        # 使用 chapter_id 作为唯一标识
        merged = {}
        
        # 添加 BM25 结果
        for r in bm25_results:
            chapter_id = r['chapter_id']
            merged[chapter_id] = {
                'chapter_id': chapter_id,
                'work_id': r['work_id'],
                'user_id': r['user_id'],
                'title': r.get('title', ''),
                'content': r['content'],
                'bm25_score': r.get('normalized_score', 0.0),
                'vector_score': 0.0,
                'metadata': r.get('metadata', {}),
                'source': 'bm25'
            }
        
        # 添加向量结果
        for r in vector_results:
            chapter_id = r['chapter_id']
            if chapter_id in merged:
                # 已存在，更新向量分数
                merged[chapter_id]['vector_score'] = r.get('normalized_score', 0.0)
                merged[chapter_id]['source'] = 'hybrid'
            else:
                # 新结果
                merged[chapter_id] = {
                    'chapter_id': chapter_id,
                    'work_id': r['work_id'],
                    'user_id': r['user_id'],
                    'title': r['metadata'].get('title', ''),
                    'content': r['content'],
                    'bm25_score': 0.0,
                    'vector_score': r.get('normalized_score', 0.0),
                    'metadata': r.get('metadata', {}),
                    'source': 'vector'
                }
        
        return list(merged.values())
    
    def _rerank(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """重新排序（加权融合）"""
        for r in results:
            # 计算最终分数
            final_score = (
                self.bm25_weight * r['bm25_score'] +
                self.vector_weight * r['vector_score']
            )
            r['final_score'] = final_score
        
        # 按最终分数排序
        results.sort(key=lambda x: x['final_score'], reverse=True)
        
        return results
    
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
    bm25_weight: float = 0.4,
    vector_weight: float = 0.6
) -> HybridSearchService:
    """获取混合搜索服务单例"""
    global _hybrid_search_service
    if _hybrid_search_service is None:
        _hybrid_search_service = HybridSearchService(
            bm25_weight=bm25_weight,
            vector_weight=vector_weight
        )
        await _hybrid_search_service.initialize(faiss_service)
    return _hybrid_search_service
