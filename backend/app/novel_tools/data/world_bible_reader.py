"""
World Bible 读取器 - 替代 KuzuDB GraphReader

从 .novelai/world_bible/ 目录读取 entities 和 relations
"""

from typing import List, Dict, Optional, Any
from app.core.logging_config import get_logger
from app.services.world_bible import WorldBibleStore

logger = get_logger(__name__)


class WorldBibleReader:
    """
    World Bible 读取器
    
    职责：
    - 从 World Bible JSON 文件读取数据
    - 提供与 GraphReader 相同的接口
    - 替代 KuzuDB 数据源
    """
    
    def __init__(self, project_path: str):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.store = WorldBibleStore(project_path)
        self._wb = None
    
    async def initialize(self) -> bool:
        """加载 World Bible
        
        Returns:
            是否初始化成功
        """
        try:
            self._wb = self.store.load()
            if not self._wb:
                logger.warning("World Bible 不存在")
                return False
            return True
        except Exception as e:
            logger.error(f"初始化 WorldBibleReader 失败: {e}")
            return False
    
    async def query_entities(
        self,
        entity_type: Optional[str] = None,
        entity_name: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询实体
        
        Args:
            entity_type: 实体类型（Person/Location/Item）
            entity_name: 实体名称（模糊匹配）
            limit: 返回数量限制
            
        Returns:
            实体列表
        """
        if not self._wb:
            await self.initialize()
            if not self._wb:
                return []
        
        results = []
        for entity in self._wb.entities.items:
            # 类型过滤
            if entity_type:
                type_map = {
                    "Person": ["人物", "Person"],
                    "Location": ["地点", "Location"],
                    "Item": ["物品", "Item"]
                }
                if entity.type not in type_map.get(entity_type, [entity_type]):
                    continue
            
            # 名称模糊匹配
            if entity_name and entity_name.lower() not in entity.name.lower():
                continue
            
            results.append({
                "name": entity.name,
                "type": entity.type,
                "description": entity.description,
                "first_chapter": entity.first_appearance,
                "appearances": entity.appearances,
                "importance": entity.importance
            })
            
            if len(results) >= limit:
                break
        
        return results
    
    async def query_relationships(
        self,
        person_name: Optional[str] = None,
        relationship_type: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询人物关系
        
        Args:
            person_name: 人物名称
            relationship_type: 关系类型
            limit: 返回数量限制
            
        Returns:
            关系列表
        """
        if not self._wb:
            await self.initialize()
            if not self._wb:
                return []
        
        results = []
        for rel in self._wb.relations.edges:
            # 人物过滤
            if person_name:
                if person_name not in rel.source and person_name not in rel.target:
                    continue
            
            # 关系类型过滤
            if relationship_type and rel.type != relationship_type:
                continue
            
            results.append({
                "from_person": rel.source,
                "rel_type": rel.type,
                "to_entity": rel.target,
                "sentiment": rel.sentiment,
                "chapter_id": f"ch_{rel.chapter_num}" if rel.chapter_num else None,
                "frequency": rel.frequency
            })
            
            if len(results) >= limit:
                break
        
        return results
    
    async def query_events(
        self,
        event_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        chapter_ids: Optional[List[str]] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询事件（从 timeline.events）
        
        Returns:
            事件列表
        """
        if not self._wb:
            await self.initialize()
            if not self._wb:
                return []
        
        results = []
        for event in self._wb.timeline.events:
            # 类型过滤
            if event_type and event.type != event_type:
                continue
            
            # 参与者过滤
            if participant and participant not in event.participants:
                continue
            
            # 章节过滤
            if chapter_id:
                ch_num = int(chapter_id.replace("ch_", "")) if chapter_id.startswith("ch_") else 0
                if ch_num not in event.chapter_range:
                    continue
            
            results.append({
                "event_id": event.id,
                "event_name": event.summary[:50],
                "event_type": event.type,
                "description": event.summary,
                "importance": event.importance,
                "participants": event.participants,
                "chapter_range": event.chapter_range
            })
            
            if len(results) >= limit:
                break
        
        return results
    
    async def query_conflicts(
        self,
        conflict_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询矛盾/冲突（从 hooks.conflicts）
        
        Returns:
            矛盾列表
        """
        if not self._wb:
            await self.initialize()
            if not self._wb:
                return []
        
        results = []
        for conflict in self._wb.hooks.conflicts:
            # 类型过滤
            if conflict_type and conflict.type != conflict_type:
                continue
            
            # 参与者过滤
            if participant and participant not in conflict.participants:
                continue
            
            results.append({
                "conflict_id": conflict.id,
                "conflict_name": conflict.desc[:50],
                "conflict_type": conflict.type,
                "description": conflict.desc,
                "status": conflict.status,
                "participants": conflict.participants,
                "started_at": conflict.started_at_chapter,
                "resolved_at": conflict.resolved_at_chapter
            })
            
            if len(results) >= limit:
                break
        
        return results
    
    # ==================== 图谱可视化专用 ====================
    
    async def get_graph_data(self, limit: int = 100) -> Dict:
        """获取完整图谱数据（用于可视化）
        
        Returns:
            {
                "nodes": [{id, name, type, ...}],
                "edges": [{source, target, type, ...}]
            }
        """
        if not self._wb:
            await self.initialize()
            if not self._wb:
                return {"nodes": [], "edges": []}
        
        # 构建节点
        nodes = []
        for entity in self._wb.entities.items[:limit]:
            nodes.append({
                "id": entity.name,
                "name": entity.name,
                "type": entity.type,
                "description": entity.description,
                "importance": entity.importance
            })
        
        # 构建边
        edges = []
        node_names = {n["id"] for n in nodes}
        for rel in self._wb.relations.edges:
            # 只包含在节点集合中的边
            if rel.source in node_names and rel.target in node_names:
                edges.append({
                    "source": rel.source,
                    "target": rel.target,
                    "type": rel.type,
                    "sentiment": rel.sentiment,
                    "frequency": rel.frequency
                })
        
        return {
            "nodes": nodes,
            "edges": edges
        }
