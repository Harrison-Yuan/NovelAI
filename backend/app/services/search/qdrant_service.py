"""Qdrant 向量数据库服务"""

from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from app.core.settings import QDRANT_HOST, QDRANT_PORT, QDRANT_COLLECTION_PREFIX
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class QdrantService:
    """Qdrant 向量数据库服务"""
    
    def __init__(self):
        self.client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
        self.collection_prefix = QDRANT_COLLECTION_PREFIX
        self.chapters_collection = f"{self.collection_prefix}_chapters"
        self.vector_size = 3072  # OpenAI text-embedding-3-large 维度
        
    async def initialize(self):
        """初始化集合"""
        try:
            # 检查集合是否存在
            collections = self.client.get_collections().collections
            collection_names = [c.name for c in collections]
            
            if self.chapters_collection not in collection_names:
                # 创建章节集合
                self.client.create_collection(
                    collection_name=self.chapters_collection,
                    vectors_config=VectorParams(
                        size=self.vector_size,
                        distance=Distance.COSINE
                    )
                )
                logger.info(f"创建集合: {self.chapters_collection}")
                
        except Exception as e:
            logger.error(f"初始化 Qdrant 失败: {e}")
            raise
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        embedding: List[float],
        summary: Optional[str] = None,
        word_count: int = 0
    ) -> bool:
        """索引单个章节向量"""
        try:
            point = PointStruct(
                id=hash(chapter_id) % (2**63),  # 转换为整数 ID
                vector=embedding,
                payload={
                    "chapter_id": chapter_id,
                    "work_id": work_id,
                    "user_id": user_id,
                    "title": title,
                    "summary": summary or "",
                    "word_count": word_count
                }
            )
            
            self.client.upsert(
                collection_name=self.chapters_collection,
                points=[point]
            )
            
            logger.info(f"索引章节向量: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"索引章节向量失败 {chapter_id}: {e}")
            return False
    
    async def search_similar_chapters(
        self,
        query_vector: List[float],
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """搜索相似章节"""
        try:
            # 构建过滤条件
            filter_conditions = []
            if work_id:
                filter_conditions.append(
                    FieldCondition(key="work_id", match=MatchValue(value=work_id))
                )
            if user_id:
                filter_conditions.append(
                    FieldCondition(key="user_id", match=MatchValue(value=user_id))
                )
            
            query_filter = Filter(must=filter_conditions) if filter_conditions else None
            
            # 搜索
            search_result = self.client.search(
                collection_name=self.chapters_collection,
                query_vector=query_vector,
                query_filter=query_filter,
                limit=limit
            )
            
            results = []
            for hit in search_result:
                result = {
                    "chapter_id": hit.payload["chapter_id"],
                    "title": hit.payload["title"],
                    "summary": hit.payload.get("summary", ""),
                    "word_count": hit.payload["word_count"],
                    "score": hit.score
                }
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error(f"搜索相似章节失败: {e}")
            return []
    
    async def delete_chapter(self, chapter_id: str) -> bool:
        """删除章节向量"""
        try:
            point_id = hash(chapter_id) % (2**63)
            self.client.delete(
                collection_name=self.chapters_collection,
                points_selector=[point_id]
            )
            logger.info(f"删除章节向量: {chapter_id}")
            return True
        except Exception as e:
            logger.error(f"删除章节向量失败 {chapter_id}: {e}")
            return False
