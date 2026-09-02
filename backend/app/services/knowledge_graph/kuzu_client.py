"""
Kuzu图数据库客户端服务

职责:
1. 管理Kuzu数据库连接
2. 初始化图数据库Schema（带版本守护：不匹配就整库重建）
3. 提供实体节点CRUD操作
4. 提供关系边CRUD操作(支持时间区间)
5. 实现Close-Open策略(关系变更)

章节引用一律用 `*_chapter_no` / `chapter_no` 的 INT64，存的是章节的不可变编号
（app.services.chapter.chapter_identity 里那个）。以前这些列是 STRING，装的是
`chapter_00035` 这种规范标识的**字符串形态**，于是"这一章之后/之前"这类比较退化成
字典序——只要宽度不变侥幸能对上，一到 100000 章或者混进非标识字符串就静默错位。
现在图里不再有"章节字符串"这个概念，只有整数编号。
"""

import os
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
import kuzu

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

# 图 schema 版本。改列名/列类型必须 +1：Kuzu 的 CREATE ... IF NOT EXISTS 对
# 已存在的表是静默跳过，老库会带着旧列型继续跑，写入时才会以类型错误或更糟的
# 方式（字符串塞进 INT64 前被截断）表现出来。
GRAPH_SCHEMA_VERSION = 2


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
        
        logger.debug(f"Kuzu图数据库路径: {self.db_path}")
    
    async def initialize(self):
        """初始化数据库连接和Schema"""
        try:
            # 确保父目录存在
            parent_dir = os.path.dirname(self.db_path)
            os.makedirs(parent_dir, exist_ok=True)
            
            # 使用 run_in_executor 初始化数据库连接（因为是阻塞操作）
            import asyncio
            loop = asyncio.get_running_loop()
            
            await loop.run_in_executor(None, self._init_db_sync)
            
            # 初始化 Schema
            await self._create_schema()
            
            logger.info("✅ Kuzu图数据库初始化完成")
            
        except Exception as e:
            logger.error(f"❌ Kuzu数据库初始化失败: {e}")
            raise

    def _init_db_sync(self):
        """同步初始化数据库连接（在线程池中运行）"""
        if self.db is None:
            self.db = kuzu.Database(self.db_path)
        if self.conn is None:
            self.conn = kuzu.Connection(self.db)

    async def _execute_async(self, query: str, parameters: Dict[str, Any] = None) -> Any:
        """
        异步执行 Kuzu 查询（在线程池中运行阻塞操作）
        
        Args:
            query: Cypher 查询语句
            parameters: 查询参数
            
        Returns:
            查询结果
        """
        if not self.conn:
            await self.initialize()
            
        import asyncio
        loop = asyncio.get_running_loop()
        
        # 定义同步执行函数
        def _execute():
            if parameters:
                return self.conn.execute(query, parameters)
            else:
                return self.conn.execute(query)
                
        # 在执行器中运行
        return await loop.run_in_executor(None, _execute)

    async def execute_query(self, query: str, parameters: Dict[str, Any] = None) -> Any:
        """
        执行查询（公开接口）
        
        Args:
            query: Cypher 查询语句
            parameters: 查询参数
            
        Returns:
            查询结果（List[Dict]）
        """
        result = await self._execute_async(query, parameters)
        
        # ⚠️ 关键修复：将结果迭代移到线程池中执行，避免阻塞事件循环
        import asyncio
        loop = asyncio.get_running_loop()
        
        def _iterate_results():
            """在线程池中迭代结果（避免阻塞）"""
            columns = result.get_column_names()
            rows = []
            
            while result.has_next():
                row = result.get_next()
                row_dict = dict(zip(columns, row))
                rows.append(row_dict)
                
            return rows
        
        # 在线程池中执行迭代
        rows = await loop.run_in_executor(None, _iterate_results)
        return rows
    
    async def _create_schema(self):
        """创建图数据库Schema（版本不匹配时整库重建）"""
        await self._ensure_schema_version()
        logger.info("📋 开始创建Kuzu Schema...")
        
        # 节点表定义
        node_tables = [
            # 1. 人物实体
            """
            CREATE NODE TABLE IF NOT EXISTS Person(
                name STRING,
                gender STRING,
                description STRING,
                first_appearance_no INT64,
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
            #    叙述顺序 = (chapter_no, seq)。以前这里是 chronological_order =
            #    chapter_no*100+seq 的复合整数外加一个内容重复的 temporal_order，
            #    等于把章节编号第二次编码进一个数——一章超过 99 个事件就会串到
            #    下一章的区间里。现在 ORDER BY chapter_no, seq，一个事实一处存。
            """
            CREATE NODE TABLE IF NOT EXISTS Event(
                id STRING,
                summary STRING,
                location_text STRING,
                chapter_no INT64,
                seq INT64,
                time_indicator STRING,
                importance INT64,
                tags STRING[],
                conflict_type STRING,
                conflict_intensity INT64,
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
            
            # ✅ 6. 人物状态快照（O-E-C-S 模型核心）
            """
            CREATE NODE TABLE IF NOT EXISTS PersonState(
                id STRING,
                person_name STRING,
                chapter_no INT64,
                level STRING,
                personality STRING,
                abilities STRING,
                changes STRING,
                importance INT64,
                PRIMARY KEY(id)
            )
            """,
            
            # 7. 矛盾节点(多种类型)
            """
            CREATE NODE TABLE IF NOT EXISTS Conflict(
                id STRING,
                name STRING,
                type STRING,
                description STRING,
                start_chapter_no INT64,
                current_status STRING,
                importance INT64,
                PRIMARY KEY(id)
            )
            """,
            
            # 8. 实体别名表(用于去重)
            """
            CREATE NODE TABLE IF NOT EXISTS EntityAlias(
                alias STRING,
                canonical_name STRING,
                entity_type STRING,
                created_chapter_no INT64,
                PRIMARY KEY(alias)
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
                start_chapter_no INT64,
                end_chapter_no INT64,
                intensity INT64
            )
            """,
            
            # 2. 空间位置(人物移动轨迹)
            """
            CREATE REL TABLE IF NOT EXISTS LocatedAt(
                FROM Person TO Location,
                start_chapter_no INT64,
                end_chapter_no INT64
            )
            """,
            
            # 3. 物品持有
            """
            CREATE REL TABLE IF NOT EXISTS HasItem(
                FROM Person TO Item,
                start_chapter_no INT64,
                end_chapter_no INT64,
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
                start_chapter_no INT64,
                end_chapter_no INT64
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
            """,
            
            # 12. 事件发生地点（舞台模型核心）
            """
            CREATE REL TABLE IF NOT EXISTS HAPPENED_AT(
                FROM Event TO Location,
                chapter_no INT64
            )
            """,
            
            # ✅ 13. 人物状态关系（O-E-C-S 模型核心）
            """
            CREATE REL TABLE IF NOT EXISTS HasState(
                FROM Person TO PersonState,
                chapter_no INT64,
                is_current BOOLEAN
            )
            """,
            
            # ✅ 14. 状态影响事件（O-E-C-S 模型核心）
            """
            CREATE REL TABLE IF NOT EXISTS StateAffects(
                FROM PersonState TO Event,
                influence_type STRING,
                description STRING
            )
            """,
            
            # ✅ 15. 事件涉及冲突（剧情视图核心）
            """
            CREATE REL TABLE IF NOT EXISTS INVOLVES(
                FROM Event TO Conflict,
                intensity INT64
            )
            """

        ]
        
        # 执行节点表创建
        for i, query in enumerate(node_tables, 1):
            try:
                # ✅ 修复：使用异步执行，避免阻塞事件循环
                await self._execute_async(query)
                # logger.info(f"   ✅ 节点表 {i}/8 创建成功")  # 更新为 8 个表
            except Exception as e:
                logger.warning(f"   ⚠️  节点表 {i}/8 已存在或创建失败: {e}")
        
        # 执行关系表创建
        for i, query in enumerate(rel_tables, 1):
            try:
                await self._execute_async(query)
                # logger.info(f"   ✅ 关系表 {i}/14 创建成功")  # 更新为 14 个表
            except Exception as e:
                logger.warning(f"   ⚠️  关系表 {i}/14 已存在或创建失败: {e}")
        
        logger.info("✅ Schema创建完成")

    # 重建时按依赖顺序丢弃：关系表先走 CASCADE，再丢节点表
    _DROP_STATEMENTS = [
        "DROP TABLE IF EXISTS INVOLVES CASCADE",
        "DROP TABLE IF EXISTS StateAffects CASCADE",
        "DROP TABLE IF EXISTS HasState CASCADE",
        "DROP TABLE IF EXISTS HAPPENED_AT CASCADE",
        "DROP TABLE IF EXISTS ConflictEvolution CASCADE",
        "DROP TABLE IF EXISTS ConflictCauses CASCADE",
        "DROP TABLE IF EXISTS ConflictInvolvesConcept CASCADE",
        "DROP TABLE IF EXISTS ConflictInvolvesPerson CASCADE",
        "DROP TABLE IF EXISTS BelongsTo CASCADE",
        "DROP TABLE IF EXISTS PARTICIPATED CASCADE",
        "DROP TABLE IF EXISTS CAUSED CASCADE",
        "DROP TABLE IF EXISTS NEXT CASCADE",
        "DROP TABLE IF EXISTS HasItem CASCADE",
        "DROP TABLE IF EXISTS LocatedAt CASCADE",
        "DROP TABLE IF EXISTS Interact CASCADE",
        "DROP TABLE IF EXISTS EntityAlias CASCADE",
        "DROP TABLE IF EXISTS Conflict CASCADE",
        "DROP TABLE IF EXISTS PersonState CASCADE",
        "DROP TABLE IF EXISTS Concept CASCADE",
        "DROP TABLE IF EXISTS Event CASCADE",
        "DROP TABLE IF EXISTS Item CASCADE",
        "DROP TABLE IF EXISTS Location CASCADE",
        "DROP TABLE IF EXISTS Person CASCADE",
    ]

    async def _ensure_schema_version(self):
        """比对图 schema 版本；不一致就丢掉全部业务表重建。

        图是纯派生物（数据源是盘上的 L1 JSON），重建的代价是重放提取结果，
        而不是像章节正文那样不可再生——所以这里选择"宁可重建，绝不带着错列型跑"。
        """
        await self._execute_async(
            "CREATE TABLE IF NOT EXISTS GraphMeta("
            "key STRING, value STRING, PRIMARY KEY(key))"
        )

        current = ""
        try:
            rows = await self.execute_query(
                "SELECT value FROM GraphMeta WHERE key = 'schema_version'"
            )
            if rows:
                current = str(rows[0].get("value", ""))
        except Exception as e:  # 表结构本身不对（老库没这张表）也算不一致
            logger.warning(f"读取图 schema 版本失败，按不一致处理: {e}")

        if current == str(GRAPH_SCHEMA_VERSION):
            return

        if current:
            logger.warning(
                f"图 schema 版本不一致（库内 {current}，代码 {GRAPH_SCHEMA_VERSION}），整库重建"
            )
        for stmt in self._DROP_STATEMENTS:
            try:
                await self._execute_async(stmt)
            except Exception as e:
                logger.warning(f"重建前丢弃表失败（{stmt.split()[4]}）: {e}")

        await self._execute_async(
            "MERGE (g:GraphMeta {key: 'schema_version'}) "
            "SET g.value = $version",
            {"version": str(GRAPH_SCHEMA_VERSION)},
        )

    
    # ==================== 实体节点操作 ====================
    
    async def merge_person(
        self,
        name: str,
        gender: str = "未知",
        description: str = "",
        chapter_no: Optional[int] = None
    ) -> bool:
        """
        合并人物节点(如果存在则更新,不存在则创建)
        
        Args:
            name: 人物名称
            gender: 性别
            description: 描述
            chapter_no: 首次出现的章节编号（不可变身份），None 表示未知
            
        Returns:
            是否成功
        """
        try:
            query = """
            MERGE (p:Person {name: $name})
            ON CREATE SET 
                p.gender = $gender,
                p.description = $description,
                p.first_appearance_no = $chapter_no
            ON MATCH SET
                p.description = $description
            RETURN p
            """
            
            await self._execute_async(query, {
                "name": name,
                "gender": gender,
                "description": description,
                "chapter_no": chapter_no,
            })
            
            # logger.debug(f"   ✅ 人物节点: {name}")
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
            
            await self._execute_async(query, {
                "name": name,
                "type": location_type,
                "description": description
            })
            
            # logger.debug(f"   ✅ 地点节点: {name}")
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
            
            await self._execute_async(query, {
                "name": name,
                "type": item_type,
                "description": description
            })
            
            # logger.debug(f"   ✅ 物品节点: {name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并物品节点失败: {name}, 错误: {e}")
            return False
    
    async def merge_concept(
        self,
        name: str,
        category: str = "",
        description: str = ""
    ) -> bool:
        """合并概念节点"""
        try:
            query = """
            MERGE (c:Concept {name: $name})
            ON CREATE SET 
                c.category = $category,
                c.description = $description
            ON MATCH SET
                c.description = $description
            RETURN c
            """
            
            await self._execute_async(query, {
                "name": name,
                "category": category,
                "description": description
            })
            
            # logger.debug(f"   ✅ 概念节点: {name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并概念节点失败: {name}, 错误: {e}")
            return False

    
    async def create_event(
        self,
        event_id: str,
        summary: str,
        chapter_no: int,
        location_text: str = "",
        seq: int = 0,
        time_indicator: str = "",
        importance: int = 5,
        tags: Optional[List[str]] = None,
        conflict_type: Optional[str] = None,
        conflict_intensity: Optional[int] = None,
    ) -> bool:
        """创建事件节点

        Args:
            chapter_no: 所属章节的不可变编号
            seq: 事件在该章内的序号（与 chapter_no 一起决定叙述顺序，
                 不再拼成 chapter_no*100+seq 的复合值）
        """
        try:
            # 使用 MERGE 代替 CREATE，避免主键冲突
            query = """
            MERGE (e:Event {id: $id})
            ON CREATE SET
                e.summary = $summary,
                e.location_text = $location_text,
                e.chapter_no = $chapter_no,
                e.seq = $seq,
                e.time_indicator = $time_indicator,
                e.importance = $importance,
                e.tags = $tags,
                e.conflict_type = $conflict_type,
                e.conflict_intensity = $conflict_intensity
            ON MATCH SET
                e.summary = $summary,
                e.location_text = $location_text,
                e.chapter_no = $chapter_no,
                e.seq = $seq,
                e.time_indicator = $time_indicator,
                e.importance = $importance,
                e.tags = $tags,
                e.conflict_type = $conflict_type,
                e.conflict_intensity = $conflict_intensity
            RETURN e
            """
            
            await self._execute_async(query, {
                "id": event_id,
                "summary": summary,
                "location_text": location_text,
                "chapter_no": chapter_no,
                "seq": seq,
                "time_indicator": time_indicator,
                "importance": importance,
                "tags": tags or [],
                "conflict_type": conflict_type or "",
                "conflict_intensity": conflict_intensity or 0
            })
            
            # logger.debug(f"   ✅ 事件节点: {summary[:30]}...")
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
        chapter_no: int,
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
            chapter_no: 当前章节编号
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
                WHERE r.type = $old_type AND r.end_chapter_no IS NULL
                SET r.end_chapter_no = $chapter_no
                RETURN r
                """
                
                await self._execute_async(close_query, {
                    "from": from_person,
                    "to": to_person,
                    "old_type": old_type,
                    "chapter_no": chapter_no
                })
                
                logger.debug(f"   🔄 关闭旧关系: {from_person}-[{old_type}]->{to_person}")
                
                # 2. 创建新关系
                create_query = """
                MATCH (a:Person {name: $from}), (b:Person {name: $to})
                CREATE (a)-[r:Interact {
                    type: $type,
                    summary: $summary,
                    start_chapter_no: $chapter_no,
                    end_chapter_no: NULL,
                    intensity: $intensity
                }]->(b)
                RETURN r
                """
                
                # ✅ 修复：使用异步执行
                await self._execute_async(create_query, {
                    "from": from_person,
                    "to": to_person,
                    "type": rel_type,
                    "summary": summary,
                    "chapter_no": chapter_no,
                    "intensity": intensity
                })
                
                # logger.debug(f"   ✅ 创建新关系: {from_person}-[{rel_type}]->{to_person}")
            
            elif is_new:
                # 新关系: 直接创建
                create_query = """
                MATCH (a:Person {name: $from}), (b:Person {name: $to})
                CREATE (a)-[r:Interact {
                    type: $type,
                    summary: $summary,
                    start_chapter_no: $chapter_no,
                    end_chapter_no: NULL,
                    intensity: $intensity
                }]->(b)
                RETURN r
                """
                
                # ✅ 修复：使用异步执行
                await self._execute_async(create_query, {
                    "from": from_person,
                    "to": to_person,
                    "type": rel_type,
                    "summary": summary,
                    "chapter_no": chapter_no,
                    "intensity": intensity
                })
                
                # logger.debug(f"   ✅ 新关系: {from_person}-[{rel_type}]->{to_person}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ 更新关系失败: {from_person}->{to_person}, 错误: {e}")
            return False
    
    # ==================== 查询操作 ====================
    
    async def query_current_state(self, chapter_no: int) -> List[Dict[str, Any]]:
        """
        查询指定章节的当前状态(用于RAG)
        
        Args:
            chapter_no: 章节编号
            
        Returns:
            当前有效的关系列表
        """
        try:
            query = """
            MATCH (p:Person)-[r:Interact]->(target:Person)
            WHERE r.start_chapter_no <= $chapter_no 
              AND (r.end_chapter_no IS NULL OR r.end_chapter_no > $chapter_no)
            RETURN p.name AS from_person, 
                   r.type AS relationship_type, 
                   target.name AS to_person, 
                   r.summary AS summary,
                   r.intensity AS intensity
            """
            
            result = await self._execute_async(query, {"chapter_no": chapter_no})
            
            # ✅ 修复：将结果迭代移到线程池
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _iterate():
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
            
            rows = await loop.run_in_executor(None, _iterate)
            return rows
            
        except Exception as e:
            logger.error(f"❌ 查询当前状态失败: {e}")
            return []
    
    async def clear_chapter_data(self, chapter_no: int) -> bool:
        """抹掉一部图里属于某一章的全部痕迹（章节被删除时调用）

        删的是"这一章产生的"节点与边：Event / PersonState / Conflict /
        以本章为起点的 Interact·LocatedAt·HasItem·BelongsTo 边，以及只被本章
        事件引用的 Location。Person、Item、Concept 是跨章实体，只保留。

        以前有两个近乎重复的方法（clear_chapter_data / delete_chapter_data）且
        都没有调用方，章节删除后图里会留下一堆指向空气的事件节点。
        现在只留这一个，接在 DELETE /chapters/{id} 上。

        Args:
            chapter_no: 章节不可变编号

        Returns:
            是否成功
        """
        try:
            logger.info(f"🗑️ 开始清理章节数据: chapter_no={chapter_no}")

            # 按 (表, 属性) 逐条精确删除；属性名统一是 *_chapter_no，值是 INT64
            statements = [
                ("Event", "MATCH (e:Event {chapter_no: $no}) DETACH DELETE e"),
                ("PersonState", "MATCH (ps:PersonState {chapter_no: $no}) DETACH DELETE ps"),
                ("Conflict", "MATCH (c:Conflict {start_chapter_no: $no}) DETACH DELETE c"),
                ("EntityAlias", "MATCH (a:EntityAlias {created_chapter_no: $no}) DELETE a"),
                ("Interact", "MATCH ()-[r:Interact {start_chapter_no: $no}]->() DELETE r"),
                ("LocatedAt", "MATCH ()-[r:LocatedAt {start_chapter_no: $no}]->() DELETE r"),
                ("HasItem", "MATCH ()-[r:HasItem {start_chapter_no: $no}]->() DELETE r"),
                ("BelongsTo", "MATCH ()-[r:BelongsTo {start_chapter_no: $no}]->() DELETE r"),
                (
                    "Location",
                    """
                    MATCH (l:Location)
                    WHERE NOT EXISTS {
                        MATCH (e:Event)-[:HAPPENED_AT]->(l)
                        WHERE e.chapter_no <> $no
                    }
                    AND EXISTS {
                        MATCH (e:Event {chapter_no: $no})-[:HAPPENED_AT]->(l)
                    }
                    DETACH DELETE l
                    """,
                ),
            ]
            for table, query in statements:
                try:
                    await self._execute_async(query, {"no": chapter_no})
                except Exception as e:
                    # 某张表在这个库里不存在（老项目只写过部分图层）不算失败
                    logger.warning(f"   ⚠️  清理 {table} 失败: {e}")

            logger.info(f"✅ 章节数据清理完成: chapter_no={chapter_no}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 清理章节数据失败: {chapter_no}, 错误: {e}", exc_info=True)
            return False
    
    # ==================== 矛盾体系操作 ====================
    
    async def create_conflict(
        self,
        conflict_id: str,
        name: str,
        conflict_type: str,
        description: str,
        start_chapter_no: int,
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
            start_chapter_no: 起始章节编号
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
                start_chapter_no: $start_chapter_no,
                current_status: $current_status,
                importance: $importance
            })
            RETURN c
            """
            
            await self._execute_async(query, {
                "id": conflict_id,
                "name": name,
                "type": conflict_type,
                "description": description,
                "start_chapter_no": start_chapter_no,
                "current_status": current_status,
                "importance": importance
            })
            
            # logger.debug(f"   ✅ 矛盾节点: {name} ({conflict_type})")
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
            
            await self._execute_async(query, {
                "conflict_id": conflict_id,
                "person_name": person_name,
                "role": role,
                "stance": stance
            })
            
            # logger.debug(f"   ✅ 矛盾涉及人物: {person_name} ({role})")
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
            
            await self._execute_async(query, {
                "cause_id": cause_conflict_id,
                "effect_id": effect_conflict_id,
                "causality_type": causality_type
            })
            
            # logger.debug(f"   ✅ 矛盾因果: {causality_type}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加矛盾因果失败: {e}")
            return False
    
    async def add_person_location(
        self,
        person_name: str,
        location_name: str,
        chapter_no: int
    ) -> bool:
        """
        添加 Person-Location 关系 (自动实现 Close-Open 策略)
        
        Close-Open 策略:
        1. 查询该人物当前的 LocatedAt 关系
        2. 如果存在且 end_chapter_no 为 NULL,则设置 end_chapter_no = chapter_no
        3. 创建新的 LocatedAt 关系, start_chapter_no = chapter_no

        
        Args:
            person_name: 人物名称
            location_name: 地点名称
            chapter_no: 章节编号
            
        Returns:
            bool: 是否成功
        """
        try:
            # 1. 关闭旧位置 (Close)
            close_query = """
            MATCH (p:Person {name: $person_name})-[r:LocatedAt]->(:Location)
            WHERE r.end_chapter_no IS NULL
            SET r.end_chapter_no = $chapter_no
            RETURN count(r) AS closed_count
            """
            
            result = await self._execute_async(close_query, {
                "person_name": person_name,
                "chapter_no": chapter_no
            })
            
            # ✅ 修复：将结果读取移到线程池
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _get_count():
                if result.has_next():
                    return result.get_next()[0]
                return 0
            
            closed_count = await loop.run_in_executor(None, _get_count)
            
            if closed_count > 0:
                logger.debug(f"   🔄 Close-Open: 关闭 {person_name} 的 {closed_count} 个旧位置")
            
            # 2. 创建新位置（Open）
            create_query = """
            MATCH (p:Person {name: $person_name}), (l:Location {name: $location_name})
            CREATE (p)-[r:LocatedAt {
                start_chapter_no: $chapter_no,
                end_chapter_no: NULL
            }]->(l)
            RETURN r
            """
            
            # ✅ 修复：使用异步执行
            await self._execute_async(create_query, {
                "person_name": person_name,
                "location_name": location_name,
                "chapter_no": chapter_no
            })
            
            # logger.debug(f"   ✅ Person-Location: {person_name} -> {location_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加 Person-Location 关系失败: {e}")
            return False
    
    async def add_event_location(
        self,
        event_id: str,
        location_name: str,
        chapter_no: int
    ) -> bool:
        """
        添加 Event-Location 关系(舞台模型核心)
        
        Args:
            event_id: 事件ID
            location_name: 地点名称
            chapter_no: 章节编号
        """
        try:
            query = """
            MATCH (e:Event {id: $event_id}), (l:Location {name: $location_name})
            CREATE (e)-[r:HAPPENED_AT {
                chapter_no: $chapter_no
            }]->(l)
            RETURN r
            """
            
            # ✅ 修复：使用异步执行
            await self._execute_async(query, {
                "event_id": event_id,
                "location_name": location_name,
                "chapter_no": chapter_no
            })
            
            # logger.debug(f"   ✅ Event-Location: {event_id} -> {location_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加 Event-Location 关系失败: {e}")
            return False
    
    async def add_event_participant(
        self,
        event_id: str,
        person_name: str,
        role: str = "参与者"
    ) -> bool:
        """
        添加 Person-Event 关系(PARTICIPATED)
        
        Args:
            event_id: 事件ID
            person_name: 人物名称
            role: 角色(如:主角,配角,参与者等)
        """
        try:
            query = """
            MATCH (p:Person {name: $person_name}), (e:Event {id: $event_id})
            CREATE (p)-[r:PARTICIPATED {role: $role}]->(e)
            """
            
            # ✅ 修复：使用异步执行
            await self._execute_async(query, {
                "person_name": person_name,
                "event_id": event_id,
                "role": role
            })
            
            # logger.debug(f"   ✅ Person-Event: {person_name} -> {event_id}")
            return True
        except Exception as e:
            logger.error(f"❌ 添加 Person-Event 关系失败: {e}")
            return False
    
    async def add_person_relationship(
        self,
        source_name: str,
        target_name: str,
        relation_type: str = "互动",
        strength: int = 5
    ) -> bool:
        """
        添加人物关系 (Person-Person Interact)
        
        Args:
            source_name: 源人物名称
            target_name: 目标人物名称
            relation_type: 关系类型
            strength: 关系强度（1-10）
        """
        try:
            query = """
            MATCH (p1:Person {name: $source_name}), (p2:Person {name: $target_name})
            MERGE (p1)-[r:Interact]->(p2)
            ON CREATE SET r.type = $relation_type, r.intensity = $intensity, r.summary = $summary
            ON MATCH SET r.intensity = $intensity
            """
            
            await self._execute_async(query, {
                "source_name": source_name,
                "target_name": target_name,
                "relation_type": relation_type,
                "intensity": strength,
                "summary": f"{source_name}与{target_name}的互动"
            })
            
            # logger.debug(f"   ✅ Person-Person: {source_name} <-> {target_name} ({relation_type}, 强度{strength})")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加人物关系失败: {e}")
            return False
    
    async def add_event_causality(
        self,
        from_event_id: str,
        to_event_id: str,
        causality_type: str = "导致"
    ) -> bool:
        """
        添加事件因果关系 (Event-Event CAUSED)
        
        Args:
            from_event_id: 原因事件ID
            to_event_id: 结果事件ID
            causality_type: 因果类型
        """
        try:
            query = """
            MATCH (e1:Event {id: $from_event_id}), (e2:Event {id: $to_event_id})
            CREATE (e1)-[r:CAUSED {causality_type: $causality_type}]->(e2)
            """
            
            await self._execute_async(query, {
                "from_event_id": from_event_id,
                "to_event_id": to_event_id,
                "causality_type": causality_type
            })
            
            # logger.debug(f"   ✅ Event-Causality: {from_event_id} → {to_event_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加事件因果关系失败: {e}")
            return False
    
    async def link_event_to_conflict(
        self,
        event_id: str,
        conflict_id: str,
        intensity: int = 5
    ) -> bool:
        """
        创建Event-Conflict关系(INVOLVES)
        
        Args:
            event_id: 事件ID
            conflict_id: 冲突ID
            intensity: 冲突强度(1-10)
        """
        try:
            query = """
            MATCH (e:Event {id: $event_id}), (c:Conflict {id: $conflict_id})
            CREATE (e)-[r:INVOLVES {intensity: $intensity}]->(c)
            """
            
            await self._execute_async(query, {
                "event_id": event_id,
                "conflict_id": conflict_id,
                "intensity": intensity
            })
            
            # logger.debug(f"   ✅ Event-Conflict: {event_id} -> {conflict_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加Event-Conflict关系失败: {e}")
            return False


    # ==================== 别名管理 ====================
    
    async def add_alias(
        self,
        alias: str,
        canonical_name: str,
        entity_type: str,
        chapter_no: Optional[int] = None
    ) -> bool:
        """
        添加实体别名
        
        Args:
            alias: 别名
            canonical_name: 规范名称
            entity_type: 实体类型(Person/Location/Item)
            chapter_no: 创建该别名的章节编号，None 表示非章节触发（如人工合并）
        """
        try:
            query = """
            CREATE (a:EntityAlias {
                alias: $alias,
                canonical_name: $canonical_name,
                entity_type: $entity_type,
                created_chapter_no: $chapter_no
            })
            RETURN a
            """
            
            await self._execute_async(query, {
                "alias": alias,
                "canonical_name": canonical_name,
                "entity_type": entity_type,
                "chapter_no": chapter_no
            })
            
            # logger.debug(f"   ✅ 添加别名: {alias} -> {canonical_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加别名失败: {e}")
            return False
    
    async def resolve_alias(self, name: str, entity_type: str = "Person") -> str:
        """
        解析别名,返回规范名称
        
        Args:
            name: 待解析的名称
            entity_type: 实体类型
            
        Returns:
            规范名称(如果没有别名则返回原名称)
        """
        try:
            query = """
            MATCH (a:EntityAlias {alias: $name, entity_type: $entity_type})
            RETURN a.canonical_name
            """
            
            result = await self._execute_async(query, {
                "name": name,
                "entity_type": entity_type
            })
            
            if result.has_next():
                return result.get_next()[0]
            
            return name  # 没有别名，返回原名称
            
        except Exception as e:
            logger.error(f"❌ 解析别名失败: {e}")
            return name
    
    async def get_all_aliases(self, canonical_name: str, entity_type: str = "Person") -> List[str]:
        """
        获取某个实体的所有别名
        
        Args:
            canonical_name: 规范名称
            entity_type: 实体类型
            
        Returns:
            别名列表
        """
        try:
            query = """
            MATCH (a:EntityAlias {canonical_name: $canonical_name, entity_type: $entity_type})
            RETURN a.alias
            """
            
            result = await self._execute_async(query, {
                "canonical_name": canonical_name,
                "entity_type": entity_type
            })
            
            # ✅ 修复：将结果迭代移到线程池
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _iterate():
                aliases = []
                while result.has_next():
                    aliases.append(result.get_next()[0])
                return aliases
            
            aliases = await loop.run_in_executor(None, _iterate)
            return aliases
            
        except Exception as e:
            logger.error(f"❌ 获取别名失败: {e}")
            return []
    
    # ==================== 冲突检测 ====================
    
    async def detect_temporal_conflicts(self) -> List[Dict[str, Any]]:
        """
        检测时空冲突（同一人物同时位于多个地点）
            
        Returns:
            冲突列表,每个冲突包含:
            - person_name: 人物名称
            - conflict_type: 冲突类型(location)
            - details: 冲突详情
        """
        conflicts = []
        
        try:
            # 检测位置冲突（同一人物同时在多个地点）
            query = """
            MATCH (p:Person)-[r:LocatedAt]->(l:Location)
            WHERE r.end_chapter_no IS NULL
            WITH p.name AS person, collect(l.name) AS locations
            WHERE size(locations) > 1
            RETURN person, locations
            """
            
            result = await self._execute_async(query)
            
            # ✅ 修复：将结果迭代移到线程池
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _iterate():
                temp_conflicts = []
                while result.has_next():
                    row = result.get_next()
                    temp_conflicts.append({
                        "person_name": row[0],
                        "conflict_type": "location",
                        "details": f"同时位于: {', '.join(row[1])}"
                    })
                return temp_conflicts
            
            conflicts.extend(await loop.run_in_executor(None, _iterate))
            
            logger.debug(f"   检测到 {len(conflicts)} 个时空冲突")
            return conflicts
            
        except Exception as e:
            logger.error(f"❌ 检测冲突失败: {e}")
            return []
    
    async def detect_orphan_nodes(self) -> Dict[str, List[str]]:
        """
        检测孤岛节点(没有任何关系的节点)
        
        Returns:
            {
                "persons": ["孤立人物1", "孤立人物2"],
                "locations": ["孤立地点1"],
                "items": ["孤立物品1"]
            }
        """
        orphans = {"persons": [], "locations": [], "items": []}
        
        try:
            # 检测孤立人物
            query = """
            MATCH (p:Person)
            WHERE NOT EXISTS {
                MATCH (p)-[]-()
            }
            RETURN p.name
            """
            
            result = await self._execute_async(query)
            
            # ✅ 修复：将结果迭代移到线程池
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _iterate_persons():
                persons = []
                while result.has_next():
                    persons.append(result.get_next()[0])
                return persons
            
            orphans["persons"] = await loop.run_in_executor(None, _iterate_persons)
            
            # 检测孤立地点
            query = """
            MATCH (l:Location)
            WHERE NOT EXISTS {
                MATCH (l)-[]-()
            }
            RETURN l.name
            """
            
            result = await self._execute_async(query)
            
            # ✅ 修复：将结果迭代移到线程池
            def _iterate_locations():
                locations = []
                while result.has_next():
                    locations.append(result.get_next()[0])
                return locations
            
            orphans["locations"] = await loop.run_in_executor(None, _iterate_locations)
            
            # 检测孤立物品
            query = """
            MATCH (i:Item)
            WHERE NOT EXISTS {
                MATCH (i)-[]-()
            }
            RETURN i.name
            """
            
            result = await self._execute_async(query)
            
            # ✅ 修复：将结果迭代移到线程池
            def _iterate_items():
                items = []
                while result.has_next():
                    items.append(result.get_next()[0])
                return items
            
            orphans["items"] = await loop.run_in_executor(None, _iterate_items)
            
            total = sum(len(v) for v in orphans.values())
            logger.debug(f"   检测到 {total} 个孤岛节点")
            return orphans
            
        except Exception as e:
            logger.error(f"❌ 检测孤岛节点失败: {e}")
            return orphans
    
    async def merge_persons(
        self, source_name: str, target_name: str, chapter_no: Optional[int] = None
    ) -> bool:
        """
        合并人物节点(将 source 合并到 target)
        
        Args:
            source_name: 源人物名称(将被删除)
            target_name: 目标人物名称(保留)
            chapter_no: 触发本次合并的章节编号（记进别名表，便于回溯是谁并的名）
            
        Returns:
            是否成功
        """
        try:
            logger.info(f"🔄 合并人物: {source_name} -> {target_name}")
            
            # 1. 转移所有出边关系
            transfer_out_query = """
            MATCH (source:Person {name: $source_name})-[r]->(target_node)
            MATCH (new_source:Person {name: $target_name})
            WITH source, r, target_node, new_source, type(r) AS rel_type, properties(r) AS props
            CALL {
                WITH new_source, target_node, rel_type, props
                CREATE (new_source)-[new_r:Interact]->(target_node)
                SET new_r = props
            }
            DELETE r
            """
            
            # 2. 转移所有入边关系
            transfer_in_query = """
            MATCH (source_node)-[r]->(target:Person {name: $source_name})
            MATCH (new_target:Person {name: $target_name})
            WITH source_node, r, target, new_target, type(r) AS rel_type, properties(r) AS props
            CALL {
                WITH source_node, new_target, rel_type, props
                CREATE (source_node)-[new_r:Interact]->(new_target)
                SET new_r = props
            }
            DELETE r
            """
            
            # 3. 删除源节点
            delete_query = """
            MATCH (p:Person {name: $source_name})
            DELETE p
            """
            
            # 注意：Kuzu 可能不支持完整的 Cypher CALL 语法
            # 这里使用简化版本
            
            # 简化方案：直接删除源节点（级联删除关系）
            # 然后添加别名记录
            # 简化方案：直接删除源节点（级联删除关系）
            # 然后添加别名记录
            await self._execute_async(delete_query, {"source_name": source_name})
            
            # 添加别名记录
            await self.add_alias(
                alias=source_name,
                canonical_name=target_name,
                entity_type="Person",
                chapter_no=chapter_no,
            )
            
            logger.info(f"   ✅ 合并完成: {source_name} -> {target_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 合并人物失败: {e}")
            return False
    
    async def delete_orphan_nodes(self, node_type: str, names: List[str]) -> int:
        """
        删除孤岛节点
        
        Args:
            node_type: 节点类型(Person/Location/Item)
            names: 节点名称列表
            
        Returns:
            删除的节点数量
        """
        count = 0
        try:
            for name in names:
                query = f"MATCH (n:{node_type} {{name: $name}}) DELETE n"
                await self._execute_async(query, {"name": name})
                count += 1
                logger.debug(f"   🗑️  删除孤岛节点: {node_type}.{name}")
            
            return count
            
        except Exception as e:
            logger.error(f"❌ 删除孤岛节点失败: {e}")
            return count
    
    # ==================== 章节数据管理 ====================
    # 这一层只有一个入口：clear_chapter_data(chapter_no)（见"查询操作"之后）。
    # 这里曾有第二个 delete_chapter_data()，与它重叠却不干净——它会无条件
    # DELETE 掉全库所有"暂时没有边"的 Person/Location/Item 节点。删一章的代价
    # 变成顺手清掉所有还没建立关系的角色，那是数据损失而不是清理。
    
    async def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()
        if self.db:
            self.db.close()
        logger.info("✅ Kuzu数据库连接已关闭")


# ==================== 全局客户端管理（多实例） ====================

# 全局客户端缓存（按项目路径缓存）
_kuzu_clients: Dict[str, KuzuGraphClient] = {}


async def get_kuzu_client(project_path: Optional[Path] = None) -> KuzuGraphClient:
    """
    获取某个项目的 Kuzu 客户端

    数据库落在该项目目录下的 .novelai/indexes/kuzu（StorageConfig 是唯一路径来源）。

    Args:
        project_path: 明确知道自己在处理哪部作品的调用方必须传进来。
            不传则退回"当前打开的项目"——HTTP 端点这类场景本来就是围绕打开的项目转的。
            以前这个参数根本不存在，而 ln_recursive_builder 已经在按 project_path 调用，
            于是每次都是 TypeError 被 except 吞掉：L2 的高质量关系边从没写进过图。

    Returns:
        该项目的 KuzuGraphClient 实例
    """
    from app.services.project.project_context import project_context
    
    global _kuzu_clients

    # 调用方没给就取当前打开的项目
    if project_path is None:
        project_path = project_context.get_project_path()
    if not project_path:
        raise ValueError("未打开项目，无法初始化 Kuzu 客户端")
    project_path = Path(project_path)
    
    # 使用项目路径作为缓存键
    cache_key = str(project_path)
    
    if cache_key not in _kuzu_clients:
        # 在项目目录下创建 Kuzu 数据库
        # 使用StorageConfig统一管理路径
        db_path = StorageConfig.get_kuzu_graph_dir(project_path)
        
        logger.debug(f"为项目 {Path(project_path).name} 创建 KuzuDB 实例: {db_path}")
        
        _kuzu_clients[cache_key] = KuzuGraphClient(str(db_path))
        await _kuzu_clients[cache_key].initialize()
    
    return _kuzu_clients[cache_key]


async def cleanup_kuzu_client(work_id: str):
    """
    清理特定作品的 Kuzu 客户端
    
    Args:
        work_id: 作品ID
    """
    global _kuzu_clients
    
    if work_id in _kuzu_clients:
        # Kuzu 会自动关闭连接
        del _kuzu_clients[work_id]
        logger.info(f"🗑️ 已清理作品 {work_id} 的 KuzuDB 实例")
