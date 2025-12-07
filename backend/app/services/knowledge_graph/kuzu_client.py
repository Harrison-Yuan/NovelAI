"""
Kuzu图数据库客户端服务

职责:
1. 管理Kuzu数据库连接
2. 初始化图数据库Schema
3. 提供实体节点CRUD操作
4. 提供关系边CRUD操作(支持时间区间)
5. 实现Close-Open策略(关系变更)

注意: 这是独立的Kuzu实例,不影响Cognee的Kuzu集成
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
import kuzu

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class KuzuGraphClient:
    """Kuzu图数据库客户端(用于章节提取)"""
    
    def __init__(self, db_path: str = None):
        """
        初始化Kuzu客户端
        
        Args:
            db_path: 数据库路径,默认为 ./data/kuzu_novel_graph
        """
        if db_path is None:
            # 使用独立的数据库路径,不与Cognee冲突
            db_path = os.path.join(os.getcwd(), "data", "kuzu_novel_graph")
        
        self.db_path = db_path
        self.db: Optional[kuzu.Database] = None
        self.conn: Optional[kuzu.Connection] = None
        
        logger.info(f"📊 Kuzu图数据库路径: {self.db_path}")
    
    async def initialize(self):
        """初始化数据库连接和Schema"""
        try:
            # 确保父目录存在
            parent_dir = os.path.dirname(self.db_path)
            os.makedirs(parent_dir, exist_ok=True)
            
            # 创建数据库连接(Kuzu会自己创建数据库目录)
            self.db = kuzu.Database(self.db_path)
            self.conn = kuzu.Connection(self.db)
            
            logger.info("✅ Kuzu数据库连接成功")
            
            # 初始化Schema
            await self._create_schema()
            
            logger.info("✅ Kuzu图数据库初始化完成")
            
        except Exception as e:
            logger.error(f"❌ Kuzu数据库初始化失败: {e}", exc_info=True)
            raise
    
    async def _create_schema(self):
        """创建图数据库Schema"""
        logger.info("📋 开始创建Kuzu Schema...")
        
        # 节点表定义
        node_tables = [
            # 1. 人物实体
            """
            CREATE NODE TABLE IF NOT EXISTS Person(
                name STRING,
                gender STRING,
                description STRING,
                first_appearance_chapter STRING,
                PRIMARY KEY(name)
            )
            """,
            
            # 2. 地点实体
            """
            CREATE NODE TABLE IF NOT EXISTS Location(
                name STRING,
                type STRING,
                description STRING,
                PRIMARY KEY(name)
            )
            """,
            
            # 3. 物品实体
            """
            CREATE NODE TABLE IF NOT EXISTS Item(
                name STRING,
                type STRING,
                description STRING,
                PRIMARY KEY(name)
            )
            """,
            
            # 4. 事件节点(时间脊柱)
            """
            CREATE NODE TABLE IF NOT EXISTS Event(
                id STRING,
                summary STRING,
                chapter_id STRING,
                chronological_order INT64,
                importance INT64,
                PRIMARY KEY(id)
            )
            """,
            
            # 5. 抽象概念
            """
            CREATE NODE TABLE IF NOT EXISTS Concept(
                name STRING,
                description STRING,
                category STRING,
                PRIMARY KEY(name)
            )
            """,
            
            # 6. 矛盾节点(多种类型)
            """
            CREATE NODE TABLE IF NOT EXISTS Conflict(
                id STRING,
                name STRING,
                type STRING,
                description STRING,
                start_chapter STRING,
                current_status STRING,
                importance INT64,
                PRIMARY KEY(id)
            )
            """
        ]
        
        # 关系表定义(带时间区间)
        rel_tables = [
            # 1. 人际关系(核心动态关系)
            """
            CREATE REL TABLE IF NOT EXISTS Interact(
                FROM Person TO Person,
                type STRING,
                summary STRING,
                start_chapter STRING,
                end_chapter STRING,
                intensity INT64
            )
            """,
            
            # 2. 空间位置(人物移动轨迹)
            """
            CREATE REL TABLE IF NOT EXISTS LocatedAt(
                FROM Person TO Location,
                start_chapter STRING,
                end_chapter STRING
            )
            """,
            
            # 3. 物品持有
            """
            CREATE REL TABLE IF NOT EXISTS HasItem(
                FROM Person TO Item,
                start_chapter STRING,
                end_chapter STRING,
                how_obtained STRING
            )
            """,
            
            # 4. 事件链(叙述顺序)
            """
            CREATE REL TABLE IF NOT EXISTS NEXT(
                FROM Event TO Event,
                narrative_gap INT64
            )
            """,
            
            # 5. 事件因果
            """
            CREATE REL TABLE IF NOT EXISTS CAUSED(
                FROM Event TO Event,
                causality_type STRING
            )
            """,
            
            # 6. 人物参与事件
            """
            CREATE REL TABLE IF NOT EXISTS PARTICIPATED(
                FROM Person TO Event,
                role STRING
            )
            """,
            
            # 7. 概念关联
            """
            CREATE REL TABLE IF NOT EXISTS BelongsTo(
                FROM Person TO Concept,
                start_chapter STRING,
                end_chapter STRING
            )
            """,
            
            # 8. 矛盾涉及人物
            """
            CREATE REL TABLE IF NOT EXISTS ConflictInvolvesPerson(
                FROM Conflict TO Person,
                role STRING,
                stance STRING
            )
            """,
            
            # 9. 矛盾涉及势力
            """
            CREATE REL TABLE IF NOT EXISTS ConflictInvolvesConcept(
                FROM Conflict TO Concept,
                role STRING
            )
            """,
            
            # 10. 矛盾因果关系
            """
            CREATE REL TABLE IF NOT EXISTS ConflictCauses(
                FROM Conflict TO Conflict,
                causality_type STRING
            )
            """,
            
            # 11. 矛盾演变事件
            """
            CREATE REL TABLE IF NOT EXISTS ConflictEvolution(
                FROM Conflict TO Event,
                evolution_type STRING
            )
            """
        ]
        
        # 执行节点表创建
        for i, query in enumerate(node_tables, 1):
            try:
                self.conn.execute(query)
                logger.info(f"   ✅ 节点表 {i}/5 创建成功")
            except Exception as e:
                logger.warning(f"   ⚠️  节点表 {i}/5 已存在或创建失败: {e}")
        
        # 执行关系表创建
        for i, query in enumerate(rel_tables, 1):
            try:
                self.conn.execute(query)
                logger.info(f"   ✅ 关系表 {i}/7 创建成功")
            except Exception as e:
                logger.warning(f"   ⚠️  关系表 {i}/7 已存在或创建失败: {e}")
        
        logger.info("✅ Schema创建完成")
    
    # ==================== 实体节点操作 ====================
    
    async def merge_person(
        self,
        name: str,
        gender: str = "未知",
        description: str = "",
        chapter_id: str = None
    ) -> bool:
        """
        合并人物节点(如果存在则更新,不存在则创建)
        
        Args:
            name: 人物名称
            gender: 性别
            description: 描述
            chapter_id: 首次出现章节ID
            
        Returns:
            是否成功
        """
        try:
            query = """
            MERGE (p:Person {name: $name})
            ON CREATE SET 
                p.gender = $gender,
                p.description = $description,
                p.first_appearance_chapter = $chapter_id
            ON MATCH SET
                p.description = $description
            RETURN p
            """
            
            self.conn.execute(query, {
                "name": name,
                "gender": gender,
                "description": description,
                "chapter_id": chapter_id or ""
            })
            
            logger.debug(f"   ✅ 人物节点: {name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并人物节点失败: {name}, 错误: {e}")
            return False
    
    async def merge_location(
        self,
        name: str,
        location_type: str = "",
        description: str = ""
    ) -> bool:
        """合并地点节点"""
        try:
            query = """
            MERGE (l:Location {name: $name})
            ON CREATE SET 
                l.type = $type,
                l.description = $description
            ON MATCH SET
                l.description = $description
            RETURN l
            """
            
            self.conn.execute(query, {
                "name": name,
                "type": location_type,
                "description": description
            })
            
            logger.debug(f"   ✅ 地点节点: {name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并地点节点失败: {name}, 错误: {e}")
            return False
    
    async def merge_item(
        self,
        name: str,
        item_type: str = "",
        description: str = ""
    ) -> bool:
        """合并物品节点"""
        try:
            query = """
            MERGE (i:Item {name: $name})
            ON CREATE SET 
                i.type = $type,
                i.description = $description
            ON MATCH SET
                i.description = $description
            RETURN i
            """
            
            self.conn.execute(query, {
                "name": name,
                "type": item_type,
                "description": description
            })
            
            logger.debug(f"   ✅ 物品节点: {name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并物品节点失败: {name}, 错误: {e}")
            return False
    
    async def create_event(
        self,
        event_id: str,
        summary: str,
        chapter_id: str,
        chronological_order: int = 0,
        importance: int = 5
    ) -> bool:
        """创建事件节点"""
        try:
            query = """
            CREATE (e:Event {
                id: $id,
                summary: $summary,
                chapter_id: $chapter_id,
                chronological_order: $chronological_order,
                importance: $importance
            })
            RETURN e
            """
            
            self.conn.execute(query, {
                "id": event_id,
                "summary": summary,
                "chapter_id": chapter_id,
                "chronological_order": chronological_order,
                "importance": importance
            })
            
            logger.debug(f"   ✅ 事件节点: {summary[:30]}...")
            return True
            
        except Exception as e:
            logger.error(f"❌ 创建事件节点失败: {summary[:30]}, 错误: {e}")
            return False
    
    # ==================== 关系边操作 ====================
    
    async def update_relationship(
        self,
        from_person: str,
        to_person: str,
        rel_type: str,
        summary: str,
        chapter_id: str,
        is_new: bool,
        is_changed: bool,
        old_type: Optional[str] = None,
        intensity: int = 5
    ) -> bool:
        """
        更新关系(实现Close-Open策略)
        
        Args:
            from_person: 源人物
            to_person: 目标人物
            rel_type: 关系类型(Friend/Enemy/Teacher/Lover/Rival)
            summary: 关系描述
            chapter_id: 当前章节ID
            is_new: 是否是新建立的关系
            is_changed: 是否是关系变化
            old_type: 如果是变化,之前的关系类型
            intensity: 关系强度(1-10)
            
        Returns:
            是否成功
        """
        try:
            if is_changed and old_type:
                # 关系变化: 关闭旧关系,创建新关系
                # 1. 关闭旧关系
                close_query = """
                MATCH (a:Person {name: $from})-[r:Interact]->(b:Person {name: $to})
                WHERE r.type = $old_type AND r.end_chapter IS NULL
                SET r.end_chapter = $chapter_id
                RETURN r
                """
                
                self.conn.execute(close_query, {
                    "from": from_person,
                    "to": to_person,
                    "old_type": old_type,
                    "chapter_id": chapter_id
                })
                
                logger.debug(f"   🔄 关闭旧关系: {from_person}-[{old_type}]->{to_person}")
                
                # 2. 创建新关系
                create_query = """
                MATCH (a:Person {name: $from}), (b:Person {name: $to})
                CREATE (a)-[r:Interact {
                    type: $type,
                    summary: $summary,
                    start_chapter: $chapter_id,
                    end_chapter: NULL,
                    intensity: $intensity
                }]->(b)
                RETURN r
                """
                
                self.conn.execute(create_query, {
                    "from": from_person,
                    "to": to_person,
                    "type": rel_type,
                    "summary": summary,
                    "chapter_id": chapter_id,
                    "intensity": intensity
                })
                
                logger.debug(f"   ✅ 创建新关系: {from_person}-[{rel_type}]->{to_person}")
            
            elif is_new:
                # 新关系: 直接创建
                create_query = """
                MATCH (a:Person {name: $from}), (b:Person {name: $to})
                CREATE (a)-[r:Interact {
                    type: $type,
                    summary: $summary,
                    start_chapter: $chapter_id,
                    end_chapter: NULL,
                    intensity: $intensity
                }]->(b)
                RETURN r
                """
                
                self.conn.execute(create_query, {
                    "from": from_person,
                    "to": to_person,
                    "type": rel_type,
                    "summary": summary,
                    "chapter_id": chapter_id,
                    "intensity": intensity
                })
                
                logger.debug(f"   ✅ 新关系: {from_person}-[{rel_type}]->{to_person}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ 更新关系失败: {from_person}->{to_person}, 错误: {e}")
            return False
    
    # ==================== 查询操作 ====================
    
    async def query_current_state(self, chapter_id: str) -> List[Dict[str, Any]]:
        """
        查询指定章节的当前状态(用于RAG)
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            当前有效的关系列表
        """
        try:
            query = """
            MATCH (p:Person)-[r:Interact]->(target:Person)
            WHERE r.start_chapter <= $chapter_id 
              AND (r.end_chapter IS NULL OR r.end_chapter > $chapter_id)
            RETURN p.name AS from_person, 
                   r.type AS relationship_type, 
                   target.name AS to_person, 
                   r.summary AS summary,
                   r.intensity AS intensity
            """
            
            result = self.conn.execute(query, {"chapter_id": chapter_id})
            
            # 转换为字典列表
            rows = []
            while result.has_next():
                row = result.get_next()
                rows.append({
                    "from_person": row[0],
                    "relationship_type": row[1],
                    "to_person": row[2],
                    "summary": row[3],
                    "intensity": row[4]
                })
            
            return rows
            
        except Exception as e:
            logger.error(f"❌ 查询当前状态失败: {e}")
            return []
    
    # ==================== 矛盾体系操作 ====================
    
    async def create_conflict(
        self,
        conflict_id: str,
        name: str,
        conflict_type: str,
        description: str,
        start_chapter: str,
        current_status: str = "萌芽",
        importance: int = 5
    ) -> bool:
        """
        创建矛盾节点
        
        Args:
            conflict_id: 矛盾ID
            name: 矛盾名称
            conflict_type: 矛盾类型(内心矛盾/情感矛盾/人际冲突/势力冲突/理念冲突/世界观冲突)
            description: 矛盾描述
            start_chapter: 开始章节
            current_status: 当前状态(萌芽/发展/激化/缓和/解决)
            importance: 重要性(1-10)
            
        Returns:
            是否成功
        """
        try:
            query = """
            CREATE (c:Conflict {
                id: $id,
                name: $name,
                type: $type,
                description: $description,
                start_chapter: $start_chapter,
                current_status: $current_status,
                importance: $importance
            })
            RETURN c
            """
            
            self.conn.execute(query, {
                "id": conflict_id,
                "name": name,
                "type": conflict_type,
                "description": description,
                "start_chapter": start_chapter,
                "current_status": current_status,
                "importance": importance
            })
            
            logger.debug(f"   ✅ 矛盾节点: {name} ({conflict_type})")
            return True
            
        except Exception as e:
            logger.error(f"❌ 创建矛盾节点失败: {name}, 错误: {e}")
            return False
    
    async def add_conflict_person(
        self,
        conflict_id: str,
        person_name: str,
        role: str,
        stance: str = ""
    ) -> bool:
        """添加矛盾涉及的人物"""
        try:
            query = """
            MATCH (c:Conflict {id: $conflict_id}), (p:Person {name: $person_name})
            CREATE (c)-[r:ConflictInvolvesPerson {
                role: $role,
                stance: $stance
            }]->(p)
            RETURN r
            """
            
            self.conn.execute(query, {
                "conflict_id": conflict_id,
                "person_name": person_name,
                "role": role,
                "stance": stance
            })
            
            logger.debug(f"   ✅ 矛盾涉及人物: {person_name} ({role})")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加矛盾人物失败: {e}")
            return False
    
    async def add_conflict_causality(
        self,
        cause_conflict_id: str,
        effect_conflict_id: str,
        causality_type: str
    ) -> bool:
        """添加矛盾因果关系"""
        try:
            query = """
            MATCH (c1:Conflict {id: $cause_id}), (c2:Conflict {id: $effect_id})
            CREATE (c1)-[r:ConflictCauses {
                causality_type: $causality_type
            }]->(c2)
            RETURN r
            """
            
            self.conn.execute(query, {
                "cause_id": cause_conflict_id,
                "effect_id": effect_conflict_id,
                "causality_type": causality_type
            })
            
            logger.debug(f"   ✅ 矛盾因果: {causality_type}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加矛盾因果失败: {e}")
            return False
    
    async def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()
        if self.db:
            self.db.close()
        logger.info("✅ Kuzu数据库连接已关闭")


# 全局单例
_kuzu_client: Optional[KuzuGraphClient] = None


async def get_kuzu_client() -> KuzuGraphClient:
    """获取Kuzu客户端单例"""
    global _kuzu_client
    
    if _kuzu_client is None:
        _kuzu_client = KuzuGraphClient()
        await _kuzu_client.initialize()
    
    return _kuzu_client
