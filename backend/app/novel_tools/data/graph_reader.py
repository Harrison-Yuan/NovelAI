"""图数据库读取器 - 纯IO，封装 KuzuDB 调用"""

from typing import List, Dict, Optional, Any
from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

logger = get_logger(__name__)


class GraphReader:
    """图数据库读取器
    
    职责：
    - 封装 KuzuDB 客户端调用
    - 执行 Cypher 查询
    - 不包含业务逻辑
    """
    
    def __init__(self, work_id: str):
        """初始化
        
        Args:
            work_id: 作品ID
        """
        self.work_id = work_id
        self.kuzu_client = None
    
    async def initialize(self) -> bool:
        """初始化 KuzuDB 客户端
        
        Returns:
            是否初始化成功
        """
        try:
            self.kuzu_client = await get_kuzu_client(self.work_id)
            return True
        except Exception as e:
            logger.error(f"初始化 KuzuDB 客户端失败: {e}")
            return False
    
    async def execute_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict]:
        """执行 Cypher 查询
        
        Args:
            query: Cypher 查询语句
            parameters: 查询参数
            
        Returns:
            查询结果列表
        """
        try:
            if not self.kuzu_client:
                logger.error("KuzuDB 客户端未初始化")
                return []
            
            results = await self.kuzu_client.execute_query(query, parameters)
            return results
        
        except Exception as e:
            logger.error(f"执行查询失败: {e}")
            return []
    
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
        if entity_type == "Person":
            if entity_name:
                query = f"""
                MATCH (p:Person)
                WHERE p.name CONTAINS '{entity_name}'
                RETURN p.name AS name, p.gender AS gender, p.description AS description, 
                       p.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (p:Person)
                RETURN p.name AS name, p.gender AS gender, p.description AS description,
                       p.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
        
        elif entity_type == "Location":
            if entity_name:
                query = f"""
                MATCH (l:Location)
                WHERE l.name CONTAINS '{entity_name}'
                RETURN l.name AS name, l.description AS description,
                       l.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (l:Location)
                RETURN l.name AS name, l.description AS description,
                       l.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
        
        elif entity_type == "Item":
            if entity_name:
                query = f"""
                MATCH (i:Item)
                WHERE i.name CONTAINS '{entity_name}'
                RETURN i.name AS name, i.description AS description,
                       i.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
            else:
                query = f"""
                MATCH (i:Item)
                RETURN i.name AS name, i.description AS description,
                       i.first_appearance_chapter AS first_chapter
                LIMIT {limit}
                """
        
        else:
            # 查询所有类型
            query = f"""
            MATCH (n)
            WHERE n.name CONTAINS '{entity_name or ""}'
            RETURN labels(n)[0] AS type, n.name AS name, n.description AS description
            LIMIT {limit}
            """
        
        return await self.execute_query(query)
    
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
        if person_name:
            query = f"""
            MATCH (p1:Person {{name: '{person_name}'}})-[r]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif relationship_type:
            query = f"""
            MATCH (p1)-[r:{relationship_type}]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        else:
            query = f"""
            MATCH (p1)-[r]->(p2)
            RETURN p1.name AS from_person, type(r) AS rel_type, p2.name AS to_entity,
                   r.description AS description, r.chapter_id AS chapter_id
            LIMIT {limit}
            """
        
        return await self.execute_query(query)
    
    async def query_events(
        self,
        event_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        chapter_ids: Optional[List[str]] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询事件
        
        Args:
            event_type: 事件类型
            participant: 参与者名称
            chapter_id: 章节ID
            chapter_ids: 章节ID列表（用于批量查询）
            limit: 返回数量限制
            
        Returns:
            事件列表
        """
        if chapter_ids:
            # 批量查询章节事件
            query = """
            MATCH (e:Event)
            WHERE e.chapter_id IN $chapter_ids
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            ORDER BY e.chapter_id
            """
            return await self.execute_query(query, {'chapter_ids': chapter_ids})
        
        elif participant:
            query = f"""
            MATCH (p:Person {{name: '{participant}'}})-[:PARTICIPATED]->(e:Event)
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif event_type:
            query = f"""
            MATCH (e:Event)
            WHERE e.time_indicator = '{event_type}'
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        elif chapter_id:
            query = f"""
            MATCH (e:Event {{chapter_id: '{chapter_id}'}})
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        else:
            query = f"""
            MATCH (e:Event)
            RETURN e.summary AS event_name, e.time_indicator AS event_type, e.summary AS description,
                   e.chapter_id AS chapter_id
            LIMIT {limit}
            """
        
        return await self.execute_query(query)
    
    async def query_conflicts(
        self,
        conflict_type: Optional[str] = None,
        participant: Optional[str] = None,
        chapter_id: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """查询矛盾/冲突
        
        Args:
            conflict_type: 矛盾类型
            participant: 参与者名称
            chapter_id: 章节ID
            limit: 返回数量限制
            
        Returns:
            矛盾列表
        """
        # 构建查询条件
        conditions = []
        if chapter_id:
            conditions.append(f"c.start_chapter = '{chapter_id}'")
        if conflict_type:
            conditions.append(f"c.type = '{conflict_type}'")
        
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        
        if participant:
            query = f"""
            MATCH (p:Person {{name: '{participant}'}})-[:InvolvedIn]->(c:Conflict)
            {where_clause}
            RETURN c.name AS conflict_name, c.type AS conflict_type, c.description AS description,
                   c.current_status AS status, c.start_chapter AS chapter_id
            LIMIT {limit}
            """
        else:
            query = f"""
            MATCH (c:Conflict)
            {where_clause}
            RETURN c.name AS conflict_name, c.type AS conflict_type, c.description AS description,
                   c.current_status AS status, c.start_chapter AS chapter_id
            LIMIT {limit}
            """
        
        return await self.execute_query(query)
