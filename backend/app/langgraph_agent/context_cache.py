"""上下文缓存模块

用于缓存频繁访问的上下文，避免重复加载：
- 核心规则（memory-bank/core）
- 领域知识（memory-bank/domains）
- 项目上下文（World Bible）

修复记录:
- 2026-02-26: 修复 TTL Bug - 改为在 set() 时计算 expire_at，get() 不再接受 ttl 参数到逻辑，确保缓存过期时间与写入时一致
"""

import time
from typing import Dict, Tuple, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ContextCache:
    """上下文缓存（避免重复加载）
    
    内部存储格式: {key: (content, expire_at)}
    expire_at = 写入时 time.time() + ttl，在 set() 时确定，get() 不接受覆盖 TTL
    """
    
    def __init__(self):
        self.cache: Dict[str, Tuple[str, float]] = {}
        self.hit_count = 0
        self.miss_count = 0
    
    def get(self, key: str, ttl: int = 300) -> Optional[str]:
        """获取缓存
        
        Args:
            key: 缓存键
            ttl: 保留参数（向后兼容），但实际过期时间由 set() 时决定，此参数已不生效
            
        Returns:
            缓存内容，如果不存在或过期返回 None
        """
        if key in self.cache:
            content, expire_at = self.cache[key]
            if time.time() < expire_at:
                self.hit_count += 1
                logger.debug(f"✅ 缓存命中: {key} (剩余 {expire_at - time.time():.0f}s)")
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
                 ⚠️ TTL 在 set() 时确定（存储 expire_at），get() 调用的 ttl 参数不会覆盖此值
        """
        expire_at = time.time() + ttl
        self.cache[key] = (content, expire_at)
        logger.debug(f"💾 缓存设置: {key} ({len(content)} 字符, TTL={ttl}s, expire_at={expire_at:.0f})")
    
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

