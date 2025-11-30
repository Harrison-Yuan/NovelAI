"""
Redis 客户端
用于缓存、会话管理和 token 撤销黑名单
"""

import redis.asyncio as redis
from typing import Optional
import os
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# Redis 配置（从环境变量读取）
REDIS_URL = os.getenv("REDIS_URL")
if not REDIS_URL:
    # 如果没有设置 REDIS_URL，则从单独配置构建
    # 默认使用 6380 端口，避免与系统 Redis (6379) 冲突
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6380"))
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
    REDIS_DB = int(os.getenv("REDIS_DB", "0"))
    
    # 构建 Redis URL
    if REDIS_PASSWORD:
        REDIS_URL = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
    else:
        REDIS_URL = f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"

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
