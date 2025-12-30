"""OpenAI Embedding API 服务"""

from typing import List, Optional
import httpx
from app.core.settings import (
    OPENAI_EMBEDDING_API_KEY,
    OPENAI_EMBEDDING_BASE_URL,
    OPENAI_EMBEDDING_MODEL,
    OPENAI_EMBEDDING_ENABLED
)
from app.core.logging_config import get_logger
from app.services.search.text_compressor import get_text_compressor

logger = get_logger(__name__)


class OpenAIEmbeddingService:
    """OpenAI Embedding API 服务"""
    
    def __init__(self):
        self.api_key = OPENAI_EMBEDDING_API_KEY
        self.base_url = OPENAI_EMBEDDING_BASE_URL
        self.model = OPENAI_EMBEDDING_MODEL
        self.enabled = OPENAI_EMBEDDING_ENABLED
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        # 文本压缩器（text-embedding-3-large 最大8191 tokens，留余量使用8000）
        self.compressor = get_text_compressor(max_tokens=8000)
        
        # 根据模型设置向量维度
        if "text-embedding-3-large" in self.model:
            self.dimension = 3072
        elif "text-embedding-3-small" in self.model:
            self.dimension = 1536
        elif "text-embedding-ada-002" in self.model:
            self.dimension = 1536
        else:
            self.dimension = 1536  # 默认维度

    
    async def get_embedding(self, text: str, content_type: str = "general") -> Optional[List[float]]:
        """获取文本向量
        
        使用 OpenAI Embeddings API
        模型: text-embedding-3-small (1536维)
        
        Args:
            text: 原始文本
            content_type: 内容类型（chapter/character/relationship/abstract/general）
        """
        if not self.enabled:
            logger.warning("OpenAI Embedding 服务未启用")
            return None
        
        if not self.api_key:
            logger.warning("OpenAI API Key 未配置")
            return None
        
        try:
            # 使用智能压缩器（保留关键信息）
            compressed_text = self.compressor.compress_for_embedding(text, content_type)
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=self.headers,
                    json={
                        "model": self.model,
                        "input": compressed_text,
                        "encoding_format": "float"
                    }
                )
                response.raise_for_status()
                data = response.json()
                
                embedding = data["data"][0]["embedding"]
                logger.info(f"成功生成向量，维度: {len(embedding)}")
                return embedding
                
        except httpx.HTTPStatusError as e:
            logger.error(f"OpenAI API 请求失败 [{e.response.status_code}]: {e.response.text}")
            return None
        except Exception as e:
            logger.error(
                f"获取向量失败:\n"
                f"  错误类型: {type(e).__name__}\n"
                f"  错误信息: {str(e)}",
                exc_info=True
            )
            return None
    
    async def get_embeddings_batch(
        self, 
        texts: List[str],
        content_type: str = "general"
    ) -> Optional[List[List[float]]]:
        """批量获取文本向量
        
        Args:
            texts: 文本列表（最多2048个）
            content_type: 内容类型（chapter/character/relationship/abstract/general）
            
        Returns:
            向量列表，失败返回None
        """
        if not self.enabled or not self.api_key:
            return None
        
        try:
            # 限制批量大小
            if len(texts) > 2048:
                logger.warning(f"批量请求超过限制，截断到2048个")
                texts = texts[:2048]
            
            # 使用智能压缩器处理每个文本
            compressed_texts = [
                self.compressor.compress_for_embedding(t, content_type) 
                for t in texts
            ]
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=self.headers,
                    json={
                        "model": self.model,
                        "input": compressed_texts,
                        "encoding_format": "float"
                    }
                )
                response.raise_for_status()
                data = response.json()
                
                embeddings = [item["embedding"] for item in data["data"]]
                logger.info(f"批量生成 {len(embeddings)} 个向量")
                return embeddings
                
        except Exception as e:
            logger.error(f"批量获取向量失败: {e}")
            return None


# 全局单例
_openai_embedding_service = None

def get_openai_embedding_service() -> OpenAIEmbeddingService:
    """获取 OpenAI Embedding 服务单例"""
    global _openai_embedding_service
    if _openai_embedding_service is None:
        _openai_embedding_service = OpenAIEmbeddingService()
    return _openai_embedding_service
