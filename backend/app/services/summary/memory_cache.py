"""
内存安全的缓存系统
LRU缓存 + 内存限制 + 自动清理
"""

import sys
import json
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False
    import logging
    logging.warning("⚠️  psutil未安装，内存监控功能将被禁用")
import threading
import time
from pathlib import Path
from collections import OrderedDict
from typing import Any, Optional, Dict
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class MemoryLimitedCache:
    """内存限制的LRU缓存"""
    
    def __init__(self, max_memory_mb: int = 30):
        """
        Args:
            max_memory_mb: 最大内存占用（MB），默认30MB
        """
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.cache = OrderedDict()  # LRU缓存
        self.current_memory = 0
        
        logger.info(f"💾 初始化内存缓存: 最大{max_memory_mb}MB")
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存（LRU）"""
        if key not in self.cache:
            return None
        
        # 移到最后（最近使用）
        self.cache.move_to_end(key)
        return self.cache[key]['data']
    
    def set(self, key: str, value: Any):
        """设置缓存（自动清理）"""
        # 计算数据大小
        value_size = sys.getsizeof(json.dumps(value)) if isinstance(value, dict) else sys.getsizeof(value)
        
        # 如果单个数据超过限制，不缓存
        if value_size > self.max_memory_bytes:
            logger.warning(f"⚠️  数据过大({value_size/1024/1024:.1f}MB)，不缓存: {key}")
            return
        
        # 如果key已存在，先删除
        if key in self.cache:
            self.current_memory -= self.cache[key]['size']
            del self.cache[key]
        
        # 清理旧数据直到有足够空间
        while self.current_memory + value_size > self.max_memory_bytes:
            if not self.cache:
                break
            
            # 删除最旧的数据（FIFO）
            oldest_key, oldest_value = self.cache.popitem(last=False)
            self.current_memory -= oldest_value['size']
            logger.debug(f"🗑️  清理缓存: {oldest_key} ({oldest_value['size']/1024:.1f}KB)")
        
        # 添加新数据
        self.cache[key] = {
            'data': value,
            'size': value_size
        }
        self.current_memory += value_size
        
        logger.debug(f"💾 缓存已更新: {key} ({value_size/1024:.1f}KB), 总占用: {self.current_memory/1024/1024:.1f}MB")
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()
        self.current_memory = 0
        logger.info("🗑️  内存缓存已清空")
    
    def partial_clear(self, ratio: float = 0.5):
        """部分清理（保留热数据）"""
        items_to_remove = int(len(self.cache) * ratio)
        
        for _ in range(items_to_remove):
            if self.cache:
                oldest_key, oldest_value = self.cache.popitem(last=False)
                self.current_memory -= oldest_value['size']
        
        logger.info(f"🗑️  清理了{ratio*100:.0f}%的缓存")
    
    def get_stats(self) -> Dict:
        """获取缓存统计"""
        return {
            "items": len(self.cache),
            "memory_mb": self.current_memory / 1024 / 1024,
            "max_memory_mb": self.max_memory_bytes / 1024 / 1024,
            "usage_percent": (self.current_memory / self.max_memory_bytes) * 100 if self.max_memory_bytes > 0 else 0
        }


class MemoryMonitor:
    """内存监控器（自动清理）"""
    
    def __init__(self, cache: MemoryLimitedCache, threshold_percent: float = 80.0):
        """
        Args:
            cache: 缓存实例
            threshold_percent: 系统内存占用阈值（%），超过则清理
        """
        self.cache = cache
        self.threshold_percent = threshold_percent
        self.is_monitoring = False
        self.monitor_thread = None
    
    def start(self):
        """启动监控"""
        if self.is_monitoring:
            return
        
        self.is_monitoring = True
        self.monitor_thread = threading.Thread(
            target=self._monitor_loop,
            daemon=True
        )
        self.monitor_thread.start()
        logger.info(f"👀 内存监控已启动（阈值: {self.threshold_percent}%）")
    
    def stop(self):
        """停止监控"""
        self.is_monitoring = False
        logger.info("👀 内存监控已停止")
    
    def _monitor_loop(self):
        """监控循环"""
        while self.is_monitoring:
            # 每10秒检查一次
            time.sleep(10)
            
            try:
                # 获取系统内存使用率
                if not HAS_PSUTIL:
                    continue
                memory_percent = psutil.virtual_memory().percent
                
                # 获取缓存统计
                cache_stats = self.cache.get_stats()
                
                logger.debug(f"📊 内存监控: 系统{memory_percent:.1f}%, 缓存{cache_stats['usage_percent']:.1f}%")
                
                # 如果系统内存占用过高，清理缓存
                if memory_percent > self.threshold_percent:
                    logger.warning(f"⚠️  系统内存占用过高({memory_percent:.1f}%)，清理缓存...")
                    self.cache.clear()
                
                # 如果缓存占用过高，部分清理
                elif cache_stats['usage_percent'] > 90:
                    logger.warning(f"⚠️  缓存占用过高({cache_stats['usage_percent']:.1f}%)，清理部分缓存...")
                    self.cache.partial_clear(ratio=0.5)
            
            except Exception as e:
                logger.error(f"❌ 内存监控异常: {e}")
