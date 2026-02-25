"""上下文缓存模块

用于缓存频繁访问的上下文，避免重复加载：
- 核心规则（memory-bank/core）
- 领域知识（memory-bank/domains）
- 项目上下文（World Bible）
"""

import time
from typing import Dict, Tuple, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ContextCache:
    """上下文缓存（避免重复加载）"""
    
    def __init__(self):
        self.cache: Dict[str, Tuple[str, float]] = {}
        self.hit_count = 0
        self.miss_count = 0
    
    def get(self, key: str, ttl: int = 300) -> Optional[str]:
        """获取缓存
        
        Args:
            key: 缓存键
            ttl: 过期时间（秒），默认 5 分钟
            
        Returns:
            缓存内容，如果不存在或过期返回 None
        """
        if key in self.cache:
            content, timestamp = self.cache[key]
            if time.time() - timestamp < ttl:
                self.hit_count += 1
                logger.debug(f"✅ 缓存命中: {key}")
                return content
            else:
                # 过期，删除
                del self.cache[key]
                logger.debug(f"⏰ 缓存过期: {key}")
        
        self.miss_count += 1
        logger.debug(f"❌ 缓存未命中: {key}")
        return None
    
    def set(self, key: str, content: str, ttl: int = 300):
        """设置缓存
        
        Args:
            key: 缓存键
            content: 缓存内容
            ttl: 过期时间（秒），默认 5 分钟
        """
        self.cache[key] = (content, time.time())
        logger.debug(f"💾 缓存设置: {key} ({len(content)} 字符)")
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()
        self.hit_count = 0
        self.miss_count = 0
        logger.info("🗑️ 上下文缓存已清空")
    
    def get_stats(self) -> Dict[str, int]:
        """获取缓存统计"""
        total = self.hit_count + self.miss_count
        hit_rate = (self.hit_count / total * 100) if total > 0 else 0
        
        return {
            "hit_count": self.hit_count,
            "miss_count": self.miss_count,
            "hit_rate": round(hit_rate, 2),
            "cached_items": len(self.cache)
        }


# 全局实例
_context_cache = ContextCache()


def get_context_cache() -> ContextCache:
    """获取全局上下文缓存实例"""
    return _context_cache

