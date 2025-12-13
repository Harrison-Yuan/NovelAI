"""
基于Kuzu图数据库的角色提及检测服务

替代旧的CharacterMentionDetector,使用Kuzu图数据库
"""

from typing import List
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.models import Character

logger = get_logger(__name__)


class KuzuCharacterMentionDetector:
    """基于Kuzu的角色提及检测器"""
    
    def __init__(self, db: Session):
        self.db = db
        self.kuzu_client = None
    
    async def detect_and_update(
        self,
        chapter_id: str,
        content: str,
        work_id: str,
        user_id: int
    ) -> List[str]:
        """
        检测章节中提及的角色并更新
        
        Args:
            chapter_id: 章节ID
            content: 章节内容
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            提及的角色ID列表
        """
        try:
            # 获取Kuzu客户端
            if not self.kuzu_client:
                self.kuzu_client = await get_kuzu_client(work_id)
            
            # 从Kuzu查询该章节提及的所有角色
            mentioned_persons = await self._query_mentioned_persons(chapter_id)
            
            if not mentioned_persons:
                return []
            
            # 获取数据库中的角色列表
            characters = self.db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id
            ).all()
            
            # 创建角色名称到ID的映射
            character_name_to_id = {char.name: char.id for char in characters}
            
            # 匹配Kuzu中的角色名称到数据库角色ID
            mentioned_character_ids = []
            for person_name in mentioned_persons:
                if person_name in character_name_to_id:
                    mentioned_character_ids.append(character_name_to_id[person_name])
            
            logger.info(
                f"✅ [Kuzu角色提及] 章节 {chapter_id}: "
                f"Kuzu提取 {len(mentioned_persons)} 个角色, "
                f"匹配数据库 {len(mentioned_character_ids)} 个"
            )
            
            return mentioned_character_ids
            
        except Exception as e:
            logger.error(f"❌ Kuzu角色提及检测失败: {e}", exc_info=True)
            return []
    
    async def _query_mentioned_persons(self, chapter_id: str) -> List[str]:
        """
        从Kuzu查询章节中提及的角色
        
        查询逻辑:
        1. 查询在该章节首次出现的角色
        2. 查询在该章节参与事件的角色
        3. 查询在该章节有关系变化的角色
        """
        try:
            mentioned_persons = set()
            
            # 1. 查询首次出现的角色
            query1 = """
            MATCH (p:Person)
            WHERE p.first_appearance_chapter = $chapter_id
            RETURN p.name AS name
            """
            
            result1 = await self.kuzu_client.execute_query(query1, {"chapter_id": chapter_id})
            while result1.has_next():
                row = result1.get_next()
                mentioned_persons.add(row[0])
            
            # 2. 查询参与事件的角色
            query2 = """
            MATCH (p:Person)-[:PARTICIPATED]->(e:Event)
            WHERE e.chapter_id = $chapter_id
            RETURN DISTINCT p.name AS name
            """
            
            result2 = await self.kuzu_client.execute_query(query2, {"chapter_id": chapter_id})
            while result2.has_next():
                row = result2.get_next()
                mentioned_persons.add(row[0])
            
            # 3. 查询在该章节有关系变化的角色
            query3 = """
            MATCH (p1:Person)-[r:Interact]->(p2:Person)
            WHERE r.start_chapter = $chapter_id
            RETURN DISTINCT p1.name AS name
            UNION
            MATCH (p1:Person)-[r:Interact]->(p2:Person)
            WHERE r.start_chapter = $chapter_id
            RETURN DISTINCT p2.name AS name
            """
            
            result3 = await self.kuzu_client.execute_query(query3, {"chapter_id": chapter_id})
            while result3.has_next():
                row = result3.get_next()
                mentioned_persons.add(row[0])
            
            return list(mentioned_persons)
            
        except Exception as e:
            logger.error(f"❌ Kuzu查询角色失败: {e}")
            return []
