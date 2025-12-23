"""
反向索引查询服务
提供多维度查询接口
"""

from typing import List, Dict, Optional

from app.core.logging_config import get_logger
from app.services.summary.tiered_cache import TieredCache

logger = get_logger(__name__)


class InvertedIndexQuery:
    """反向索引查询"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.cache = TieredCache(work_id, max_memory_mb=30)
    
    def _get_index(self) -> Optional[Dict]:
        """获取反向索引（使用缓存）"""
        return self.cache.get("inverted_index")
    
    def search_by_keyword(self, keyword: str) -> List[int]:
        """
        通过关键词查找章节
        
        Args:
            keyword: 关键词
            
        Returns:
            章节号列表
        """
        index = self._get_index()
        if not index:
            logger.warning("⚠️  反向索引不存在")
            return []
        
        if keyword in index['keywords']:
            chapters = index['keywords'][keyword]['chapters']
            logger.info(f"🔍 关键词'{keyword}'出现在{len(chapters)}章")
            return chapters
        
        return []
    
    def search_by_entity(self, entity_name: str) -> Optional[Dict]:
        """
        通过实体查找信息
        
        Args:
            entity_name: 实体名称
            
        Returns:
            实体信息字典
        """
        index = self._get_index()
        if not index:
            return None
        
        if entity_name in index['entities']:
            entity_info = index['entities'][entity_name]
            logger.info(f"🔍 实体'{entity_name}': {entity_info['role']}, 出现{len(entity_info['chapters'])}章")
            return entity_info
        
        return None
    
    def search_by_event_type(self, event_type: str) -> List[Dict]:
        """
        通过事件类型查找事件
        
        Args:
            event_type: 事件类型
            
        Returns:
            事件列表
        """
        index = self._get_index()
        if not index:
            return []
        
        if event_type in index['events']:
            events = index['events'][event_type]
            logger.info(f"🔍 事件类型'{event_type}': {len(events)}个事件")
            return events
        
        return []
    
    def search_by_relation(self, relation_type: str) -> List[Dict]:
        """
        通过关系类型查找关系
        
        Args:
            relation_type: 关系类型
            
        Returns:
            关系列表
        """
        index = self._get_index()
        if not index:
            return []
        
        if relation_type in index['relations']:
            relations = index['relations'][relation_type]
            logger.info(f"🔍 关系类型'{relation_type}': {len(relations)}个关系")
            return relations
        
        return []
    
    def get_entity_timeline(self, entity_name: str) -> List[Dict]:
        """
        获取实体的时间线
        
        Args:
            entity_name: 实体名称
            
        Returns:
            时间线事件列表
        """
        entity_info = self.search_by_entity(entity_name)
        if not entity_info:
            return []
        
        # 返回该实体的关键事件（按章节排序）
        timeline = sorted(entity_info['key_events'], key=lambda x: x['chapter'])
        logger.info(f"🔍 实体'{entity_name}'的时间线: {len(timeline)}个关键事件")
        return timeline
    
    def get_chapter_summary(self, chapter_num: int) -> Optional[Dict]:
        """
        获取章节摘要
        
        Args:
            chapter_num: 章节号
            
        Returns:
            章节摘要
        """
        l1_data = self.cache.get(f"l1_{chapter_num}")
        if not l1_data:
            return None
        
        return {
            "chapter_num": chapter_num,
            "title": l1_data['metadata']['chapter_title'],
            "summary": l1_data['tree_data']['detailed_summary'],
            "keywords": l1_data['tree_data']['keywords'],
            "event_count": l1_data['tree_data']['event_count']
        }
    
    def get_all_keywords(self) -> List[str]:
        """获取所有关键词"""
        index = self._get_index()
        if not index:
            return []
        
        return list(index['keywords'].keys())
    
    def get_all_entities(self) -> List[str]:
        """获取所有实体"""
        index = self._get_index()
        if not index:
            return []
        
        return list(index['entities'].keys())
    
    def get_statistics(self) -> Optional[Dict]:
        """获取索引统计信息"""
        index = self._get_index()
        if not index:
            return None
        
        return index['statistics']
    
    def get_cache_stats(self) -> Dict:
        """获取缓存统计"""
        return self.cache.get_memory_stats()
