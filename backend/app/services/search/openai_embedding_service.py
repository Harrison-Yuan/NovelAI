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
from app.services.search.search_common import SearchError, SearchErrorCode, truncate_text_to_tokens

logger = get_logger(__name__)


class OpenAIEmbeddingService:
    """OpenAI Embedding API 服务"""

    # 模型 token 上限预留余量后的嵌入输入上限
    EMBEDDING_MAX_TOKENS = 8000

    def __init__(self):
        self.api_key = OPENAI_EMBEDDING_API_KEY
        self.base_url = OPENAI_EMBEDDING_BASE_URL
        self.model = OPENAI_EMBEDDING_MODEL
        self.enabled = OPENAI_EMBEDDING_ENABLED
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # 根据模型设置向量维度
        if "text-embedding-3-large" in self.model:
            self.dimension = 3072
        elif "text-embedding-3-small" in self.model:
            self.dimension = 1536
        elif "text-embedding-ada-002" in self.model:
            self.dimension = 1536
        else:
            self.dimension = 1536  # 默认维度

    def _assert_usable(self) -> None:
        """环境检查：未启用 / 未配置密钥时抛环境错误（而非静默返回 None）"""
        if not self.enabled:
            raise SearchError(SearchErrorCode.EMBEDDING_DISABLED, "OpenAI Embedding 服务未启用")
        if not self.api_key:
            raise SearchError(SearchErrorCode.EMBEDDING_API_KEY_MISSING, "OpenAI API Key 未配置")

    async def get_embedding(self, text: str, content_type: str = "general") -> Optional[List[float]]:
        """获取文本向量

        使用 OpenAI Embeddings API，输入按 token 截断（而非字符数）。

        Args:
            text: 输入文本
            content_type: 内容类型

        Returns:
            向量列表

        Raises:
            SearchError: EMBEDDING_DISABLED / EMBEDDING_API_KEY_MISSING / EMBEDDING_API_FAILED
        """
        self._assert_usable()

        truncated_text = truncate_text_to_tokens(text, self.EMBEDDING_MAX_TOKENS)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=self.headers,
                    json={
                        "model": self.model,
                        "input": truncated_text,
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
            raise SearchError(
                SearchErrorCode.EMBEDDING_API_FAILED,
                f"Embedding API 请求失败 [{e.response.status_code}]",
            ) from e
        except SearchError:
            raise
        except Exception as e:
            logger.error(f"获取向量失败: {type(e).__name__}: {e}", exc_info=True)
            raise SearchError(SearchErrorCode.EMBEDDING_API_FAILED, f"获取向量失败: {e}") from e

    async def get_embeddings_batch(
        self,
        texts: List[str],
        content_type: str = "general"
    ) -> Optional[List[List[float]]]:
        """批量获取文本向量

        Args:
            texts: 文本列表（最多2048个）
            content_type: 内容类型

        Returns:
            向量列表

        Raises:
            SearchError: EMBEDDING_DISABLED / EMBEDDING_API_KEY_MISSING / EMBEDDING_API_FAILED
        """
        self._assert_usable()

        if not texts:
            return []

        # 限制批量大小（OpenAI API 上限 2048）
        if len(texts) > 2048:
            logger.warning("批量请求超过限制，截断到2048个")
            texts = texts[:2048]

        # 每条按 token 截断（与单条 get_embedding 一致）
        compressed_texts = [truncate_text_to_tokens(t, self.EMBEDDING_MAX_TOKENS) for t in texts]

        try:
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

        except httpx.HTTPStatusError as e:
            logger.error(f"OpenAI API 请求失败 [{e.response.status_code}]: {e.response.text}")
            raise SearchError(
                SearchErrorCode.EMBEDDING_API_FAILED,
                f"Embedding API 请求失败 [{e.response.status_code}]",
            ) from e
        except SearchError:
            raise
        except Exception as e:
            logger.error(f"批量获取向量失败: {e}", exc_info=True)
            raise SearchError(SearchErrorCode.EMBEDDING_API_FAILED, f"批量获取向量失败: {e}") from e


# 全局单例
_openai_embedding_service = None


def get_openai_embedding_service() -> OpenAIEmbeddingService:
    """获取 OpenAI Embedding 服务单例"""
    global _openai_embedding_service
    if _openai_embedding_service is None:
        _openai_embedding_service = OpenAIEmbeddingService()
    return _openai_embedding_service
