"""图查询服务 - 纯业务逻辑，无IO操作"""

from typing import List, Dict, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class GraphQueryService:
    """图查询服务
    
    职责：
    - 查询图数据（优先从 World Bible，回退到 KuzuDB）
    - 格式化查询结果
    - 不直接进行IO操作
    """
    
    def __init__(self, project_path: Optional[str] = None):
        """初始化
        
        Args:
            project_path: 项目路径（用于从 World Bible 读取数据）
        """
        self.project_path = project_path
        self.graph_reader = None
        self._use_world_bible = False
    
    async def initialize(self) -> bool:
        """初始化数据读取器
        
        优先使用 World Bible，回退到 KuzuDB
        
        Returns:
            是否初始化成功
        """
        # 1. 尝试使用 World Bible
        if self.project_path:
            try:
                from app.novel_tools.data.world_bible_reader import WorldBibleReader
                wb_reader = WorldBibleReader(self.project_path)
                if await wb_reader.initialize():
                    self.graph_reader = wb_reader
                    self._use_world_bible = True
                    logger.info(f"✅ 使用 World Bible 数据源: {self.project_path}")
                    return True
            except Exception as e:
                logger.warning(f"World Bible 初始化失败，回退到 KuzuDB: {e}")
        
        # 2. 回退到 KuzuDB
        try:
            from app.novel_tools.data.graph_reader import GraphReader
            self.graph_reader = GraphReader()
            if await self.graph_reader.initialize():
                self._use_world_bible = False
                logger.info("✅ 使用 KuzuDB 数据源")
                return True
        except Exception as e:
            logger.error(f"KuzuDB 初始化失败: {e}")
        
        return False
    
    
    async def query_entities(
        self,
        entity_type: Optional[str] = None,
        entity_name: Optional[str] = None,
        limit: int = 10
    ) -> Dict:
        """查询实体
        
        Args:
            entity_type: 实体类型
            entity_name: 实体名称
            limit: 返回数量限制
            
        Returns:
            查询结果
        """
        results = await self.graph_reader.query_entities(entity_type, entity_name, limit)
        
        return {
            "entity_type": entity_type,
            "entity_name": entity_name,
            "results": results,
            "total": len(results),
            "source": "world_bible" if self._use_world_bible else "graph_db"
        }
    
    async def query_relationships(
        self,
        person_name: Optional[str] = None,
        relationship_type: Optional[str] = None,
        limit: int = 10
    ) -> Dict:
        """查询人物关系
        
        Args:
            person_name: 人物名称
            relationship_type: 关系类型
            limit: 返回数量限制
            
        Returns:
            查询结果
        """
        results = await self.graph_reader.query_relationships(person_name, relationship_type, limit)
        
        return {
            "person_name": person_name,
            "relationship_type": relationship_type,
            "results": results,
            "total": len(results),
            "source": "world_bible" if self._use_world_bible else "graph_db"
        }
    
    async def query_events(
        self,
        event_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        chapter_range: Optional[int] = None,
        limit: int = 10
    ) -> Dict:
        """查询事件
        
        Args:
            event_type: 事件类型
            participant: 参与者名称
            chapter_id: 章节ID
            chapter_range: 查询前N章的事件
            limit: 返回数量限制
            
        Returns:
            查询结果
        """
        # 如果指定了 chapter_range，需要获取前N章的chapter_id列表
        chapter_ids = None
        if chapter_range:
            from app.db.session import SessionLocal
            from app.models import Chapter
            
            db = SessionLocal()
            try:
                chapters = db.query(Chapter).filter(
                    Chapter.work_id == self.work_id
                ).order_by(Chapter.order).limit(chapter_range).all()
                
                chapter_ids = [ch.id for ch in chapters]
                logger.info(f"📋 查询前{chapter_range}章的事件: {chapter_ids}")
            finally:
                db.close()
        
        results = await self.graph_reader.query_events(
            event_type=event_type,
            participant=participant,
            chapter_id=chapter_id,
            chapter_ids=chapter_ids,
            limit=limit
        )
        
        return {
            "event_type": event_type,
            "participant": participant,
            "chapter_id": chapter_id,
            "chapter_range": chapter_range,
            "results": results,
            "total": len(results),
            "source": "world_bible" if self._use_world_bible else "graph_db"
        }
    
    async def query_conflicts(
        self,
        conflict_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        limit: int = 10
    ) -> Dict:
        """查询矛盾/冲突
        
        Args:
            conflict_type: 矛盾类型
            participant: 参与者名称
            chapter_id: 章节ID
            limit: 返回数量限制
            
        Returns:
            查询结果
        """
        results = await self.graph_reader.query_conflicts(
            conflict_type=conflict_type,
            participant=participant,
            chapter_id=chapter_id,
            limit=limit
        )
        
        return {
            "conflict_type": conflict_type,
            "participant": participant,
            "chapter_id": chapter_id,
            "results": results,
            "total": len(results),
            "source": "world_bible" if self._use_world_bible else "graph_db"
        }
    
    def format_entity_results(self, data: Dict, entity_type: Optional[str] = None) -> str:
        """格式化实体查询结果
        
        Args:
            data: 查询结果数据
            entity_type: 实体类型
            
        Returns:
            格式化的文本
        """
        results = data.get("results", [])
        
        if not results:
            return "未找到匹配的实体"
        
        lines = [f"找到 {len(results)} 个{entity_type or '实体'}：\n"]
        
        for i, entity in enumerate(results, 1):
            if entity_type == "Person":
                lines.append(f"{i}. {entity.get('name', '未知')}")
                if entity.get('gender'):
                    lines.append(f"   - 性别：{entity['gender']}")
                if entity.get('description'):
                    lines.append(f"   - 描述：{entity['description'][:100]}")
                if entity.get('first_chapter'):
                    lines.append(f"   - 首次出现：{entity['first_chapter']}")
            
            elif entity_type == "Location":
                lines.append(f"{i}. {entity.get('name', '未知')}")
                if entity.get('description'):
                    lines.append(f"   - 描述：{entity['description'][:100]}")
                if entity.get('first_chapter'):
                    lines.append(f"   - 首次出现：{entity['first_chapter']}")
            
            elif entity_type == "Item":
                lines.append(f"{i}. {entity.get('name', '未知')}")
                if entity.get('description'):
                    lines.append(f"   - 描述：{entity['description'][:100]}")
                if entity.get('first_chapter'):
                    lines.append(f"   - 首次出现：{entity['first_chapter']}")
            
            else:
                entity_type_str = entity.get('type', '未知类型')
                lines.append(f"{i}. {entity.get('name', '未知')} ({entity_type_str})")
                if entity.get('description'):
                    lines.append(f"   - 描述：{entity['description'][:100]}")
            
            lines.append("")
        
        return "\n".join(lines)
    
    def format_relationship_results(self, data: Dict) -> str:
        """格式化关系查询结果
        
        Args:
            data: 查询结果数据
            
        Returns:
            格式化的文本
        """
        results = data.get("results", [])
        person_name = data.get("person_name")
        
        if not results:
            return f"{person_name}没有关系记录" if person_name else "未找到关系记录"
        
        title = f"{person_name}的关系：\n" if person_name else f"找到 {len(results)} 个关系：\n"
        lines = [title]
        
        for i, rel in enumerate(results, 1):
            from_person = rel.get('from_person', '?')
            to_entity = rel.get('to_entity', '?')
            rel_type = rel.get('rel_type', '未知')
            
            lines.append(f"{i}. {from_person} → {to_entity} ({rel_type})")
            if rel.get('description'):
                lines.append(f"   - 描述：{rel['description']}")
            if rel.get('chapter_id'):
                lines.append(f"   - 章节：{rel['chapter_id']}")
            lines.append("")
        
        return "\n".join(lines)
    
    def format_event_results(self, data: Dict) -> str:
        """格式化事件查询结果
        
        Args:
            data: 查询结果数据
            
        Returns:
            格式化的文本
        """
        results = data.get("results", [])
        participant = data.get("participant")
        chapter_range = data.get("chapter_range")
        
        if not results:
            if chapter_range:
                return f"前{chapter_range}章没有事件记录"
            return f"{participant}没有参与事件" if participant else "未找到事件记录"
        
        if chapter_range:
            title = f"前{chapter_range}章的事件(共{len(results)}个)：\n"
        elif participant:
            title = f"{participant}参与的事件：\n"
        else:
            title = f"找到 {len(results)} 个事件：\n"
        
        lines = [title]
        
        for i, event in enumerate(results, 1):
            lines.append(f"{i}. {event.get('event_name', '未知事件')}")
            if event.get('event_type'):
                lines.append(f"   - 类型:{event['event_type']}")
            if event.get('description'):
                lines.append(f"   - 描述:{event['description'][:100]}")
            if event.get('chapter_id'):
                lines.append(f"   - 章节:{event['chapter_id']}")
            lines.append("")
        
        return "\n".join(lines)
    
    def format_conflict_results(self, data: Dict) -> str:
        """格式化矛盾查询结果
        
        Args:
            data: 查询结果数据
            
        Returns:
            格式化的文本
        """
        results = data.get("results", [])
        participant = data.get("participant")
        
        if not results:
            return f"{participant}没有相关矛盾" if participant else "未找到矛盾记录"
        
        title = f"{participant}相关的矛盾：\n" if participant else f"找到 {len(results)} 个矛盾：\n"
        lines = [title]
        
        for i, conflict in enumerate(results, 1):
            lines.append(f"{i}. {conflict.get('conflict_name', '未知矛盾')}")
            if conflict.get('conflict_type'):
                lines.append(f"   - 类型：{conflict['conflict_type']}")
            if conflict.get('description'):
                lines.append(f"   - 描述：{conflict['description'][:100]}")
            if conflict.get('status'):
                lines.append(f"   - 状态：{conflict['status']}")
            if conflict.get('chapter_id'):
                lines.append(f"   - 章节：{conflict['chapter_id']}")
            lines.append("")
        
        return "\n".join(lines)
