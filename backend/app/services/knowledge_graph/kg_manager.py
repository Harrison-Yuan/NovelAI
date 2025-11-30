"""
知识图谱管理服务

使用 NetworkX + SQLite 混合方案：
- SQLite：持久化存储
- NetworkX：内存图计算和查询
"""

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
import networkx as nx
from loguru import logger

from app.nst.schema import Entity, Relation, Event


class KnowledgeGraphManager:
    """知识图谱管理器"""
    
    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        """
        初始化知识图谱管理器
        
        Args:
            db_path: SQLite 数据库路径
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # NetworkX 图（内存）
        self.graph = nx.DiGraph()
        
        # 初始化数据库
        self._init_database()
        
        # 从数据库加载到内存
        self._load_from_database()
        
        logger.info(f"知识图谱管理器初始化完成: {self.db_path}")
    
    def _init_database(self):
        """初始化 SQLite 数据库表"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 节点表（实体）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT PRIMARY KEY,
                work_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                name TEXT NOT NULL,
                properties TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # 边表（关系）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                from_node TEXT NOT NULL,
                to_node TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                chapter_id TEXT,
                properties TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (from_node) REFERENCES nodes(id),
                FOREIGN KEY (to_node) REFERENCES nodes(id)
            )
        """)
        
        # 事件表（全局事件）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                work_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                participants TEXT,
                location TEXT,
                importance REAL,
                is_foreshadowing INTEGER DEFAULT 0,
                status TEXT DEFAULT 'unresolved',
                created_chapter_id TEXT NOT NULL,
                resolved_chapter_id TEXT,
                properties TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # 事件-章节关联表（多对多）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS event_chapter_mentions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                chapter_id TEXT NOT NULL,
                mention_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (event_id) REFERENCES events(id),
                UNIQUE(event_id, chapter_id)
            )
        """)
        
        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_nodes_work_user ON nodes(work_id, user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_work_user ON edges(work_id, user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_work_user ON events(work_id, user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_foreshadowing ON events(is_foreshadowing, resolves_foreshadowing)")
        
        conn.commit()
        conn.close()
    
    def _load_from_database(self):
        """从数据库加载图到内存"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 加载节点
        cursor.execute("SELECT id, type, name, properties FROM nodes")
        for row in cursor.fetchall():
            node_id, node_type, name, properties_json = row
            properties = json.loads(properties_json) if properties_json else {}
            self.graph.add_node(
                node_id,
                type=node_type,
                name=name,
                **properties
            )
        
        # 加载边
        cursor.execute("SELECT from_node, to_node, relation_type, chapter_id, properties FROM edges")
        for row in cursor.fetchall():
            from_node, to_node, relation_type, chapter_id, properties_json = row
            properties = json.loads(properties_json) if properties_json else {}
            self.graph.add_edge(
                from_node,
                to_node,
                relation_type=relation_type,
                chapter_id=chapter_id,
                **properties
            )
        
        conn.close()
        logger.info(f"从数据库加载图: {self.graph.number_of_nodes()} 节点, {self.graph.number_of_edges()} 边")
    
    # ==================== 实体管理 ====================
    
    def add_entity(
        self,
        work_id: str,
        user_id: int,
        entity: Entity
    ) -> str:
        """
        添加实体
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            entity: 实体对象
        
        Returns:
            实体ID
        """
        entity_id = f"{work_id}_{entity.name}"
        now = datetime.now().isoformat()
        
        # 添加到 NetworkX
        self.graph.add_node(
            entity_id,
            type=entity.type.value,
            name=entity.name,
            description=entity.description,
            aliases=entity.aliases,
            first_mention=entity.first_mention
        )
        
        # 持久化到 SQLite
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        properties = {
            "description": entity.description,
            "aliases": entity.aliases,
            "first_mention": entity.first_mention
        }
        
        cursor.execute("""
            INSERT OR REPLACE INTO nodes 
            (id, work_id, user_id, type, name, properties, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entity_id,
            work_id,
            user_id,
            entity.type.value,
            entity.name,
            json.dumps(properties),
            now,
            now
        ))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"添加实体: {entity_id}")
        return entity_id
    
    def add_relation(
        self,
        work_id: str,
        user_id: int,
        chapter_id: str,
        relation: Relation
    ):
        """
        添加关系
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            chapter_id: 章节ID
            relation: 关系对象
        """
        from_id = f"{work_id}_{relation.from_entity}"
        to_id = f"{work_id}_{relation.to_entity}"
        now = datetime.now().isoformat()
        
        # 添加到 NetworkX
        self.graph.add_edge(
            from_id,
            to_id,
            relation_type=relation.relation_type,
            description=relation.description,
            bidirectional=relation.bidirectional,
            chapter_id=chapter_id
        )
        
        # 如果是双向关系，添加反向边
        if relation.bidirectional:
            self.graph.add_edge(
                to_id,
                from_id,
                relation_type=relation.relation_type,
                description=relation.description,
                bidirectional=True,
                chapter_id=chapter_id
            )
        
        # 持久化到 SQLite
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        properties = {
            "description": relation.description,
            "bidirectional": relation.bidirectional
        }
        
        cursor.execute("""
            INSERT INTO edges 
            (work_id, user_id, from_node, to_node, relation_type, chapter_id, properties, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            work_id,
            user_id,
            from_id,
            to_id,
            relation.relation_type,
            chapter_id,
            json.dumps(properties),
            now
        ))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"添加关系: {from_id} -> {to_id} ({relation.relation_type})")
    
    def add_event(
        self,
        work_id: str,
        user_id: int,
        chapter_id: str,
        event: Event
    ) -> str:
        """
        添加或更新事件
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            chapter_id: 章节ID
            event: 事件对象
        
        Returns:
            事件ID
        """
        event_id = event.foreshadowing_id or f"{work_id}_event_{datetime.now().timestamp()}"
        now = datetime.now().isoformat()
        
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 检查事件是否已存在
        cursor.execute("SELECT id, status FROM events WHERE id = ?", (event_id,))
        existing = cursor.fetchone()
        
        if existing:
            # 事件已存在，更新状态
            if event.resolves_foreshadowing:
                # 这是解决伏笔的章节
                cursor.execute("""
                    UPDATE events 
                    SET status = 'resolved',
                        resolved_chapter_id = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (chapter_id, now, event.resolves_foreshadowing))
                
                # 添加章节关联
                cursor.execute("""
                    INSERT OR IGNORE INTO event_chapter_mentions 
                    (event_id, chapter_id, mention_type, created_at)
                    VALUES (?, ?, 'resolved', ?)
                """, (event.resolves_foreshadowing, chapter_id, now))
                
                logger.info(f"✅ 伏笔已解决: {event.resolves_foreshadowing} 在章节 {chapter_id}")
            else:
                # 这是提到伏笔的章节
                cursor.execute("""
                    INSERT OR IGNORE INTO event_chapter_mentions 
                    (event_id, chapter_id, mention_type, created_at)
                    VALUES (?, ?, 'mentioned', ?)
                """, (event_id, chapter_id, now))
                
                cursor.execute("""
                    UPDATE events 
                    SET status = 'mentioned',
                        updated_at = ?
                    WHERE id = ? AND status = 'unresolved'
                """, (now, event_id))
                
                logger.info(f"📌 伏笔被提到: {event_id} 在章节 {chapter_id}")
        else:
            # 新建事件
            properties = {
                "description": event.description,
                "participants": event.participants,
                "location": event.location,
                "importance": event.importance
            }
            
            status = 'unresolved' if event.is_foreshadowing else 'normal'
            
            cursor.execute("""
                INSERT INTO events 
                (id, work_id, user_id, description, participants, location, 
                 importance, is_foreshadowing, status, created_chapter_id, 
                 properties, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event_id,
                work_id,
                user_id,
                event.description,
                json.dumps(event.participants),
                event.location,
                event.importance,
                1 if event.is_foreshadowing else 0,
                status,
                chapter_id,
                json.dumps(properties),
                now,
                now
            ))
            
            # 添加首次出现的章节关联
            cursor.execute("""
                INSERT INTO event_chapter_mentions 
                (event_id, chapter_id, mention_type, created_at)
                VALUES (?, ?, 'created', ?)
            """, (event_id, chapter_id, now))
            
            logger.info(f"🆕 新建事件: {event_id} 在章节 {chapter_id}")
        
        conn.commit()
        conn.close()
        
        return event_id
    
    # ==================== 查询功能 ====================
    
    def get_entity_neighbors(
        self,
        work_id: str,
        entity_name: str
    ) -> List[Dict[str, Any]]:
        """
        获取实体的邻居（相关实体）
        
        Args:
            work_id: 作品ID
            entity_name: 实体名称
        
        Returns:
            邻居列表
        """
        entity_id = f"{work_id}_{entity_name}"
        
        if entity_id not in self.graph:
            return []
        
        neighbors = []
        for neighbor in self.graph.neighbors(entity_id):
            edge_data = self.graph[entity_id][neighbor]
            node_data = self.graph.nodes[neighbor]
            
            neighbors.append({
                "name": node_data.get("name"),
                "type": node_data.get("type"),
                "relation": edge_data.get("relation_type"),
                "description": edge_data.get("description"),
                "chapter_id": edge_data.get("chapter_id")
            })
        
        return neighbors
    
    def get_entity_network(
        self,
        work_id: str,
        entity_name: str,
        depth: int = 2
    ) -> Dict[str, Any]:
        """
        获取实体的关系网络（多层）
        
        Args:
            work_id: 作品ID
            entity_name: 实体名称
            depth: 深度
        
        Returns:
            网络数据
        """
        entity_id = f"{work_id}_{entity_name}"
        
        if entity_id not in self.graph:
            return {"nodes": [], "edges": []}
        
        # 使用 BFS 获取指定深度的子图
        nodes_in_network = {entity_id}
        current_level = {entity_id}
        
        for _ in range(depth):
            next_level = set()
            for node in current_level:
                neighbors = set(self.graph.neighbors(node))
                next_level.update(neighbors)
            nodes_in_network.update(next_level)
            current_level = next_level
        
        # 提取子图
        subgraph = self.graph.subgraph(nodes_in_network)
        
        # 转换为前端可用的格式
        nodes = []
        for node_id in subgraph.nodes():
            node_data = subgraph.nodes[node_id]
            nodes.append({
                "id": node_id,
                "name": node_data.get("name"),
                "type": node_data.get("type")
            })
        
        edges = []
        for from_node, to_node, edge_data in subgraph.edges(data=True):
            edges.append({
                "from": from_node,
                "to": to_node,
                "relation": edge_data.get("relation_type"),
                "chapter_id": edge_data.get("chapter_id")
            })
        
        return {
            "nodes": nodes,
            "edges": edges
        }
    
    def get_events(
        self,
        work_id: str,
        user_id: int,
        is_foreshadowing: Optional[bool] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取事件列表
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            is_foreshadowing: 是否只查询伏笔
            status: 状态过滤 (unresolved/mentioned/resolved/normal)
        
        Returns:
            事件列表
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        query = "SELECT * FROM events WHERE work_id = ? AND user_id = ?"
        params = [work_id, user_id]
        
        if is_foreshadowing is not None:
            query += " AND is_foreshadowing = ?"
            params.append(1 if is_foreshadowing else 0)
        
        if status:
            query += " AND status = ?"
            params.append(status)
        
        cursor.execute(query, params)
        
        events = []
        for row in cursor.fetchall():
            event_id = row[0]
            
            # 获取相关章节
            cursor.execute("""
                SELECT chapter_id, mention_type 
                FROM event_chapter_mentions 
                WHERE event_id = ?
                ORDER BY created_at
            """, (event_id,))
            mentions = cursor.fetchall()
            
            events.append({
                "id": event_id,
                "description": row[3],
                "participants": json.loads(row[4]) if row[4] else [],
                "location": row[5],
                "importance": row[6],
                "is_foreshadowing": bool(row[7]),
                "status": row[8],
                "created_chapter_id": row[9],
                "resolved_chapter_id": row[10],
                "mentioned_chapters": [
                    {"chapter_id": m[0], "type": m[1]} 
                    for m in mentions
                ]
            })
        
        conn.close()
        return events
    
    def get_event_timeline(
        self,
        work_id: str,
        user_id: int,
        event_id: str
    ) -> Dict[str, Any]:
        """
        获取事件的完整时间线
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            event_id: 事件ID
        
        Returns:
            事件时间线
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 获取事件基本信息
        cursor.execute("""
            SELECT * FROM events 
            WHERE id = ? AND work_id = ? AND user_id = ?
        """, (event_id, work_id, user_id))
        
        event_row = cursor.fetchone()
        if not event_row:
            conn.close()
            return {}
        
        # 获取所有相关章节
        cursor.execute("""
            SELECT chapter_id, mention_type, created_at 
            FROM event_chapter_mentions 
            WHERE event_id = ?
            ORDER BY created_at
        """, (event_id,))
        
        mentions = []
        for row in cursor.fetchall():
            mentions.append({
                "chapter_id": row[0],
                "type": row[1],
                "timestamp": row[2]
            })
        
        conn.close()
        
        return {
            "event_id": event_id,
            "description": event_row[3],
            "status": event_row[8],
            "created_chapter": event_row[9],
            "resolved_chapter": event_row[10],
            "timeline": mentions
        }
    
    def get_unresolved_foreshadowing(
        self,
        work_id: str,
        user_id: int
    ) -> List[Dict[str, Any]]:
        """
        获取所有未解决的伏笔
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
        
        Returns:
            未解决的伏笔列表
        """
        return self.get_events(
            work_id=work_id,
            user_id=user_id,
            is_foreshadowing=True,
            status='unresolved'
        ) + self.get_events(
            work_id=work_id,
            user_id=user_id,
            is_foreshadowing=True,
            status='mentioned'
        )
    
    def find_shortest_path(
        self,
        work_id: str,
        from_entity: str,
        to_entity: str
    ) -> Optional[List[str]]:
        """
        查找两个实体之间的最短路径
        
        Args:
            work_id: 作品ID
            from_entity: 起始实体
            to_entity: 目标实体
        
        Returns:
            路径（实体名称列表）
        """
        from_id = f"{work_id}_{from_entity}"
        to_id = f"{work_id}_{to_entity}"
        
        try:
            path = nx.shortest_path(self.graph, from_id, to_id)
            # 转换为实体名称
            return [self.graph.nodes[node_id]["name"] for node_id in path]
        except nx.NetworkXNoPath:
            return None
    
    # ==================== 批量更新 ====================
    
    def update_from_chapter(
        self,
        work_id: str,
        user_id: int,
        chapter_id: str,
        entities: List[Entity],
        relations: List[Relation],
        events: List[Event]
    ):
        """
        从章节的 NST 更新知识图谱
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            chapter_id: 章节ID
            entities: 实体列表
            relations: 关系列表
            events: 事件列表
        """
        # 添加实体
        for entity in entities:
            self.add_entity(work_id, user_id, entity)
        
        # 添加关系
        for relation in relations:
            self.add_relation(work_id, user_id, chapter_id, relation)
        
        # 添加事件
        for event in events:
            self.add_event(work_id, user_id, chapter_id, event)
        
        logger.info(f"更新知识图谱: {len(entities)} 实体, {len(relations)} 关系, {len(events)} 事件")


# 全局单例
_kg_manager: Optional[KnowledgeGraphManager] = None


def get_kg_manager() -> KnowledgeGraphManager:
    """获取知识图谱管理器单例"""
    global _kg_manager
    if _kg_manager is None:
        _kg_manager = KnowledgeGraphManager()
    return _kg_manager
