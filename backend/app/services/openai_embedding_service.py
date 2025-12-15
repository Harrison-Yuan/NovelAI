"""
OpenAI 向量模型服务
使用 text-embedding-3-small 生成向量
"""
import asyncio
from typing import List, Optional
import os
from openai import AsyncOpenAI

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class OpenAIEmbeddingService:
    """OpenAI 向量模型服务"""
    
    def __init__(self, api_key: str, base_url: Optional[str] = None, model: str = "text-embedding-3-small"):
        """
        初始化 OpenAI 向量服务
        
        Args:
            api_key: OpenAI API Key
            base_url: API Base URL（可选）
            model: 模型名称，默认 text-embedding-3-small
        """
        self.model = model
        # 根据模型动态设置维度
        if "3-large" in model:
            self.dimension = 3072  # text-embedding-3-large 的维度
        else:
            self.dimension = 1536  # text-embedding-3-small 的维度
        
        # 创建 OpenAI 客户端
        client_kwargs = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url
        
        self.client = AsyncOpenAI(**client_kwargs)
        
        logger.info(f"✅ OpenAI 向量服务初始化: model={model}, dimension={self.dimension}")
    
    async def get_embedding(self, text: str, content_type: str = "text") -> List[float]:
        """
        生成单个文本的向量
        
        Args:
            text: 输入文本
            content_type: 内容类型（用于日志）
            
        Returns:
            向量列表
        """
        try:
            response = await self.client.embeddings.create(
                input=text,
                model=self.model
            )
            
            embedding = response.data[0].embedding
            logger.debug(f"✅ 生成向量: type={content_type}, dim={len(embedding)}")
            
            return embedding
            
        except Exception as e:
            logger.error(f"❌ OpenAI 向量生成失败: {e}")
            raise
    
    async def get_embeddings_batch(
        self, 
        texts: List[str], 
        content_type: str = "text",
        batch_size: int = 100
    ) -> List[List[float]]:
        """
        批量生成向量
        
        Args:
            texts: 文本列表
            content_type: 内容类型（用于日志）
            batch_size: 批次大小（OpenAI 限制每次最多 2048 个）
            
        Returns:
            向量列表
        """
        if not texts:
            return []
        
        try:
            all_embeddings = []
            
            # 分批处理
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                
                response = await self.client.embeddings.create(
                    input=batch,
                    model=self.model
                )
                
                batch_embeddings = [item.embedding for item in response.data]
                all_embeddings.extend(batch_embeddings)
                
                logger.debug(f"✅ 批量生成向量: batch={i//batch_size + 1}, count={len(batch)}")
            
            logger.info(f"✅ 批量生成 {len(all_embeddings)} 个向量: type={content_type}")
            return all_embeddings
            
        except Exception as e:
            logger.error(f"❌ OpenAI 批量向量生成失败: {e}")
            raise


# 全局单例
_openai_embedding_service: Optional[OpenAIEmbeddingService] = None


async def get_openai_embedding_service() -> OpenAIEmbeddingService:
    """获取 OpenAI 向量服务单例"""
    global _openai_embedding_service
    
    if _openai_embedding_service is None:
        # 从环境变量获取配置
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY 未配置")
        
        base_url = os.getenv("OPENAI_BASE_URL")  # 可选
        model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        
        _openai_embedding_service = OpenAIEmbeddingService(
            api_key=api_key,
            base_url=base_url,
            model=model
        )
    
    return _openai_embedding_service
