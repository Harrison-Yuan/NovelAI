"""统一向量服务接口

根据配置自动选择 OpenAI 或 BGE-M3 向量服务
"""

from typing import List, Optional
from app.core.settings import EMBEDDING_PROVIDER
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def get_embedding_service():
    """
    获取向量服务（根据配置自动选择）
    
    Returns:
        OpenAIEmbeddingService 或 BGEM3EmbeddingService
    """
    if EMBEDDING_PROVIDER == "bge-m3":
        from app.services.search.bge_m3_embedding_service import get_bge_m3_embedding_service
        logger.debug("使用 BGE-M3 本地向量服务")
        return get_bge_m3_embedding_service()
    elif EMBEDDING_PROVIDER == "openai":
        from app.services.search.openai_embedding_service import get_openai_embedding_service
        logger.debug("使用 OpenAI 向量服务")
        return get_openai_embedding_service()
    else:
        raise ValueError(f"不支持的向量服务提供商: {EMBEDDING_PROVIDER}")


async def get_embedding(text: str, content_type: str = "general") -> Optional[List[float]]:
    """
    获取文本向量（统一接口）
    
    Args:
        text: 输入文本
        content_type: 内容类型
        
    Returns:
        向量列表，失败返回None
    """
    service = await get_embedding_service()
    return await service.get_embedding(text, content_type)


async def get_embeddings_batch(
    texts: List[str],
    content_type: str = "general"
) -> Optional[List[List[float]]]:
    """
    批量获取文本向量（统一接口）
    
    Args:
        texts: 文本列表
        content_type: 内容类型
        
    Returns:
        向量列表，失败返回None
    """
    service = await get_embedding_service()
    return await service.get_embeddings_batch(texts, content_type)
