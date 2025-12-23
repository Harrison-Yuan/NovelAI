"""
分层缓存系统
内存缓存 + 磁盘缓存 + 原始数据
"""

import json
import time
from pathlib import Path
from typing import Optional, Dict

from app.core.logging_config import get_logger
from app.services.summary.index_store import IndexStore
from app.services.summary.memory_cache import MemoryLimitedCache, MemoryMonitor
from app.services.summary.inverted_index_builder import InvertedIndexBuilder

logger = get_logger(__name__)


class TieredCache:
    """分层缓存（内存 + 磁盘 + 源数据）"""
    
    def __init__(self, work_id: str, max_memory_mb: int = 30):
        """
        Args:
            work_id: 作品ID
            max_memory_mb: 最大内存占用（MB）
        """
        self.work_id = work_id
        
        # L1: 内存缓存（热数据，最快）
        self.memory_cache = MemoryLimitedCache(max_memory_mb)
        
        # L2: 磁盘缓存（温数据，快）
        self.disk_cache_dir = Path.home() / ".novelai" / "works" / work_id / "cache"
        self.disk_cache_dir.mkdir(parents=True, exist_ok=True)
        
        # L3: 原始数据（冷数据，慢）
        self.index_store = IndexStore(work_id)
        
        # 启动内存监控
        self.monitor = MemoryMonitor(self.memory_cache, threshold_percent=80)
        self.monitor.start()
        
        logger.info(f"✅ 分层缓存初始化完成: {work_id}")
    
    def get(self, key: str, cache_type: str = "auto") -> Optional[Dict]:
        """
        获取数据（三级缓存）
        
        Args:
            key: 数据键
            cache_type: 缓存类型 (auto/memory/disk/source)
            
        Returns:
            数据字典
        """
        # L1: 内存缓存
        if cache_type in ["auto", "memory"]:
            data = self.memory_cache.get(key)
            if data is not None:
                logger.debug(f"✅ L1命中: {key}")
                return data
        
        # L2: 磁盘缓存
        if cache_type in ["auto", "disk"]:
            data = self._load_from_disk(key)
            if data is not None:
                logger.debug(f"✅ L2命中: {key}")
                
                # 提升到内存缓存（热数据）
                self.memory_cache.set(key, data)
                return data
        
        # L3: 原始数据
        if cache_type in ["auto", "source"]:
            data = self._load_from_source(key)
            if data is not None:
                logger.debug(f"✅ L3命中: {key}")
                
                # 保存到磁盘缓存
                self._save_to_disk(key, data)
                
                # 保存到内存缓存
                self.memory_cache.set(key, data)
                return data
        
        logger.debug(f"❌ 缓存未命中: {key}")
        return None
    
    def set(self, key: str, value: Dict):
        """设置缓存（同时写入内存和磁盘）"""
        # 写入内存
        self.memory_cache.set(key, value)
        
        # 写入磁盘
        self._save_to_disk(key, value)
    
    def _load_from_disk(self, key: str) -> Optional[Dict]:
        """从磁盘加载"""
        cache_file = self.disk_cache_dir / f"{key}.json"
        
        if not cache_file.exists():
            return None
        
        # 检查是否过期（24小时）
        if self._is_expired(cache_file, ttl_hours=24):
            cache_file.unlink()
            return None
        
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 磁盘缓存读取失败: {key}, {e}")
            return None
    
    def _save_to_disk(self, key: str, data: Dict):
        """保存到磁盘"""
        cache_file = self.disk_cache_dir / f"{key}.json"
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception as e:
            logger.error(f"❌ 磁盘缓存写入失败: {key}, {e}")
    
    def _load_from_source(self, key: str) -> Optional[Dict]:
        """从原始数据加载"""
        try:
            # 根据key类型加载不同数据
            if key.startswith("l1_"):
                chapter_num = int(key.split("_")[1])
                return self.index_store.get_l1(chapter_num)
            
            elif key.startswith("l2_"):
                arc_id = key.replace("l2_", "")
                return self.index_store.get_l2(arc_id)
            
            elif key.startswith("l3_"):
                section_id = key.replace("l3_", "")
                return self.index_store.get_l3(section_id)
            
            elif key == "inverted_index":
                # 构建反向索引
                builder = InvertedIndexBuilder(self.work_id)
                return builder.build_inverted_index()
            
            elif key == "root":
                return self.index_store.get_root()
            
            return None
        
        except Exception as e:
            logger.error(f"❌ 源数据加载失败: {key}, {e}")
            return None
    
    def _is_expired(self, cache_file: Path, ttl_hours: int = 24) -> bool:
        """检查缓存是否过期"""
        file_mtime = cache_file.stat().st_mtime
        current_time = time.time()
        
        # 超过TTL则过期
        return (current_time - file_mtime) > (ttl_hours * 3600)
    
    def get_memory_stats(self) -> Dict:
        """获取内存统计"""
        return self.memory_cache.get_stats()
    
    def clear_memory(self):
        """清空内存缓存"""
        self.memory_cache.clear()
    
    def clear_disk(self):
        """清空磁盘缓存"""
        for cache_file in self.disk_cache_dir.glob("*.json"):
            cache_file.unlink()
        logger.info("🗑️  磁盘缓存已清空")
    
    def clear_all(self):
        """清空所有缓存"""
        self.clear_memory()
        self.clear_disk()
        logger.info("🗑️  所有缓存已清空")
