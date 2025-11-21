"""
Redis 客户端
用于缓存和会话管理
"""

import redis.asyncio as redis
from typing import Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# Redis 配置
REDIS_URL = "redis://localhost:6379/0"

# 全局 Redis 客户端
_redis_client: Optional[redis.Redis] = None


async def get_redis_client() -> Optional[redis.Redis]:
    """获取 Redis 客户端"""
    global _redis_client
    
    if _redis_client is None:
        try:
            _redis_client = redis.from_url(REDIS_URL, decode_responses=True)
            # 测试连接
            await _redis_client.ping()
            logger.info("✅ Redis 连接成功")
        except Exception as e:
            logger.warning(f"⚠️ Redis 连接失败: {e}，将使用内存缓存")
            _redis_client = None
    
    return _redis_client


async def close_redis_client():
    """关闭 Redis 连接"""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
        logger.info("Redis 连接已关闭")
