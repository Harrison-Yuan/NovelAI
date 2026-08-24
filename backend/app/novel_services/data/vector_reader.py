"""向量索引读取器 - 纯IO，无业务逻辑"""

from typing import List, Dict
from app.core.logging_config import get_logger
from app.services.search.search_common import SearchError

logger = get_logger(__name__)


class VectorIndexReader:
    """向量索引读取器
    
    职责：
    - 读取向量索引
    - 执行向量搜索
    - 不包含任何业务逻辑
    """
    
    def __init__(self):
        """初始化"""
        self.vector_index = None
    
    async def load_index(self) -> bool:
        """加载向量索引
        
        Returns:
            是否加载成功
        """
        try:
            from app.services.search import get_vector_index
            
            self.vector_index = await get_vector_index()
            
            if self.vector_index:
                logger.info("✅ 向量索引加载成功")
                return True
            else:
                logger.warning("⚠️ 向量索引不存在")
                return False
        
        except Exception as e:
            logger.error(f"❌ 加载向量索引失败: {e}")
            return False
    
    async def search_similar(
        self,
        query: str,
        limit: int = 5,
        score_threshold: float = 0.0
    ) -> List[Dict]:
        """搜索相似章节

        Args:
            query: 搜索查询
            limit: 返回数量
            score_threshold: 相似度阈值

        Returns:
            [{"chapter_id": str, "score": float, "metadata": dict}, ...]

        Raises:
            SearchError: 索引环境失败（由上层降级，而非伪装成空结果）
        """
        if not self.vector_index:
            logger.warning("向量索引未加载")
            return []

        try:
            results = await self.vector_index.search_similar(
                query=query,
                limit=limit,
                score_threshold=score_threshold
            )

            logger.debug(f"向量搜索返回 {len(results)} 个结果")
            return results

        except SearchError:
            # 环境失败（embedding 不可用/查询非法）向上传播，由业务层降级
            raise
        except Exception as e:
            logger.error(f"向量搜索失败: {e}")
            return []
    
    def is_available(self) -> bool:
        """检查向量索引是否可用
        
        Returns:
            是否可用
        """
        return self.vector_index is not None
