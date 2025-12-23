"""
反向索引构建器
从L1数据构建多维反向索引
"""

import json
from pathlib import Path
from typing import Dict, List
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.index_store import IndexStore

logger = get_logger(__name__)


class InvertedIndexBuilder:
    """反向索引构建器"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.index_store = IndexStore(work_id)
        self.index_path = Path.home() / ".novelai" / "works" / work_id / "indexes"
        self.index_path.mkdir(parents=True, exist_ok=True)
    
    def build_inverted_index(self) -> Dict:
        """
        构建完整的反向索引
        
        Returns:
            反向索引数据
        """
        logger.info("🔨 开始构建反向索引...")
        
        # 1. 读取所有L1
        all_l1 = self.index_store.get_all_l1()
        
        if not all_l1:
            logger.warning("⚠️  没有L1数据，跳过索引构建")
            return self._empty_index()
        
        # 2. 初始化索引结构
        inverted_index = {
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "statistics": {},
            "keywords": {},
            "entities": {},
            "events": {},
            "relations": {},
            "timeline": []
        }
        
        # 3. 遍历所有L1，构建索引
        for l1 in all_l1:
            chapter_num = l1['metadata']['chapter_num']
            
            self._index_keywords(inverted_index, l1, chapter_num)
            self._index_entities(inverted_index, l1, chapter_num)
            self._index_events(inverted_index, l1, chapter_num)
            self._index_relations(inverted_index, l1, chapter_num)
            self._index_timeline(inverted_index, l1, chapter_num)
        
        # 4. 统计信息
        inverted_index['statistics'] = {
            "total_chapters": len(all_l1),
            "total_keywords": len(inverted_index['keywords']),
            "total_entities": len(inverted_index['entities']),
            "total_event_types": len(inverted_index['events']),
            "total_relation_types": len(inverted_index['relations'])
        }
        
        # 5. 保存索引到磁盘
        self._save_index(inverted_index)
        
        logger.info(f"✅ 反向索引构建完成: {inverted_index['statistics']}")
        
        return inverted_index
    
    def _index_keywords(self, index: Dict, l1: Dict, chapter_num: int):
        """构建关键词索引"""
        keywords = l1['tree_data'].get('keywords', [])
        
        for keyword in keywords:
            if keyword not in index['keywords']:
                index['keywords'][keyword] = {
                    "chapters": [],
                    "frequency": 0
                }
            
            if chapter_num not in index['keywords'][keyword]['chapters']:
                index['keywords'][keyword]['chapters'].append(chapter_num)
            
            index['keywords'][keyword]['frequency'] += 1
    
    def _index_entities(self, index: Dict, l1: Dict, chapter_num: int):
        """构建实体索引"""
        entities = l1['graph_data'].get('entities', [])
        events = l1['tree_data'].get('events', [])
        
        for entity in entities:
            name = entity['name']
            
            if name not in index['entities']:
                index['entities'][name] = {
                    "type": entity.get('type', '人物'),
                    "role": entity.get('role', '配角'),
                    "importance": entity.get('importance', 5),
                    "first_appearance": chapter_num,
                    "last_appearance": chapter_num,
                    "chapters": [],
                    "key_events": []
                }
            
            if chapter_num not in index['entities'][name]['chapters']:
                index['entities'][name]['chapters'].append(chapter_num)
            
            index['entities'][name]['last_appearance'] = max(
                index['entities'][name]['last_appearance'],
                chapter_num
            )
            
            # 提取关键事件
            for event in events:
                if name in event.get('participants', []) and event.get('importance', 0) >= 7:
                    index['entities'][name]['key_events'].append({
                        "chapter": chapter_num,
                        "event_id": event['id'],
                        "summary": event['summary']
                    })
    
    def _index_events(self, index: Dict, l1: Dict, chapter_num: int):
        """构建事件索引"""
        events = l1['tree_data'].get('events', [])
        
        for event in events:
            summary = event['summary']
            event_type = self._extract_event_type(summary)
            
            if event_type not in index['events']:
                index['events'][event_type] = []
            
            index['events'][event_type].append({
                "chapter": chapter_num,
                "event_id": event['id'],
                "summary": summary,
                "participants": event.get('participants', []),
                "importance": event.get('importance', 5)
            })
    
    def _index_relations(self, index: Dict, l1: Dict, chapter_num: int):
        """构建关系索引"""
        relations = l1['graph_data'].get('relations', [])
        
        for relation in relations:
            rel_type = relation.get('type', '互动')
            
            if rel_type not in index['relations']:
                index['relations'][rel_type] = []
            
            # 查找是否已存在该关系
            existing = None
            for rel in index['relations'][rel_type]:
                if rel['source'] == relation['source'] and rel['target'] == relation['target']:
                    existing = rel
                    break
            
            if existing:
                if chapter_num not in existing['chapters']:
                    existing['chapters'].append(chapter_num)
            else:
                index['relations'][rel_type].append({
                    "source": relation['source'],
                    "target": relation['target'],
                    "chapters": [chapter_num],
                    "sentiment": relation.get('sentiment', 0.0)
                })
    
    def _index_timeline(self, index: Dict, l1: Dict, chapter_num: int):
        """构建时间线索引"""
        events = l1['tree_data'].get('events', [])
        
        for event in events:
            if event.get('importance', 0) >= 7:
                index['timeline'].append({
                    "chapter": chapter_num,
                    "event": event['summary'],
                    "event_id": event['id'],
                    "relative_time": chapter_num - 1
                })
    
    def _extract_event_type(self, summary: str) -> str:
        """从事件摘要提取事件类型"""
        keywords = {
            "成为": "成为",
            "失利": "失败",
            "战斗": "战斗",
            "对话": "对话",
            "相遇": "相遇",
            "决定": "决定",
            "修炼": "修炼",
            "突破": "突破"
        }
        
        for keyword, event_type in keywords.items():
            if keyword in summary:
                return event_type
        
        return "其他"
    
    def _save_index(self, index: Dict):
        """保存索引到磁盘"""
        filepath = self.index_path / "inverted_index.json"
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
        
        logger.info(f"💾 反向索引已保存: {filepath}")
    
    def _empty_index(self) -> Dict:
        """返回空索引"""
        return {
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "statistics": {
                "total_chapters": 0,
                "total_keywords": 0,
                "total_entities": 0,
                "total_event_types": 0,
                "total_relation_types": 0
            },
            "keywords": {},
            "entities": {},
            "events": {},
            "relations": {},
            "timeline": []
        }
