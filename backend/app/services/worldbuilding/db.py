"""
世界观规则设定数据库操作

SQLite作为数据源，存储在项目目录 .novelai/worldbuilding.db
"""

import sqlite3
import json
import uuid as uuid_lib
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime
from contextlib import contextmanager

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


def generate_short_uuid() -> str:
    """生成6位短UUID"""
    return uuid_lib.uuid4().hex[:6]


class WorldbuildingDB:
    """世界观规则设定数据库"""
    
    def __init__(self, project_path: Optional[Path] = None):
        """
        初始化数据库
        
        Args:
            project_path: 项目路径，如果不提供则从project_context获取
        """
        if project_path:
            self.project_path = Path(project_path)
        else:
            self.project_path = project_context.get_project_path()
        
        if not self.project_path:
            raise ValueError("没有打开的项目")
        
        from app.services.summary.storage_config import StorageConfig
        
        # 数据库放在 worldbuilding/ 目录下
        wb_dir = StorageConfig.get_worldbuilding_dir(self.project_path)
        self.db_path = wb_dir / "worldbuilding.db"
        self._ensure_db()
    
    def _ensure_db(self):
        """确保数据库和表存在"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        with self._get_conn() as conn:
            # 创建表（如果不存在）
            conn.execute("""
                CREATE TABLE IF NOT EXISTS concepts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT UNIQUE,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT,
                    importance INTEGER DEFAULT 5,
                    parent_name TEXT,
                    source_chapters TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 迁移：如果表存在但没有uuid列，添加它
            try:
                conn.execute("SELECT uuid FROM concepts LIMIT 1")
            except sqlite3.OperationalError:
                logger.info("🔄 正在迁移数据库：添加uuid列...")
                conn.execute("ALTER TABLE concepts ADD COLUMN uuid TEXT")
                # 为现有记录生成uuid
                rows = conn.execute("SELECT id, name FROM concepts WHERE uuid IS NULL").fetchall()
                for row in rows:
                    new_uuid = generate_short_uuid()
                    conn.execute("UPDATE concepts SET uuid = ? WHERE id = ?", (new_uuid, row['id']))
                logger.info(f"✅ 已为 {len(rows)} 个记录生成uuid")
            
            conn.execute("CREATE INDEX IF NOT EXISTS idx_category ON concepts(category)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_importance ON concepts(importance)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_uuid ON concepts(uuid)")
            conn.commit()
        
        logger.info(f"📦 Worldbuilding数据库已初始化: {self.db_path}")
    
    @contextmanager
    def _get_conn(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def add_concept(self, concept: Dict[str, Any]) -> str:
        """
        添加concept
        
        Args:
            concept: {name, category, description, importance, parent_name, source_chapters}
            
        Returns:
            插入的uuid
        """
        concept_uuid = concept.get('uuid') or generate_short_uuid()
        with self._get_conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO concepts 
                (uuid, name, category, description, importance, parent_name, source_chapters, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                concept_uuid,
                concept['name'],
                concept.get('category', '其他'),
                concept.get('description', ''),
                concept.get('importance', 5),
                concept.get('parent_name'),
                json.dumps(concept.get('source_chapters', [])),
                datetime.now().isoformat()
            ))
            conn.commit()
            logger.debug(f"✅ 添加concept: {concept['name']} (uuid={concept_uuid})")
            return concept_uuid
    
    def bulk_insert(self, concepts: List[Dict[str, Any]]) -> int:
        """
        批量插入concepts
        
        Args:
            concepts: concept列表
            
        Returns:
            插入数量
        """
        count = 0
        with self._get_conn() as conn:
            for concept in concepts:
                try:
                    concept_uuid = concept.get('uuid') or generate_short_uuid()
                    conn.execute("""
                        INSERT OR REPLACE INTO concepts 
                        (uuid, name, category, description, importance, parent_name, source_chapters, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        concept_uuid,
                        concept['name'],
                        concept.get('category', '其他'),
                        concept.get('description', ''),
                        concept.get('importance', 5),
                        concept.get('parent_name'),
                        json.dumps(concept.get('source_chapters', [])),
                        datetime.now().isoformat()
                    ))
                    count += 1
                except Exception as e:
                    logger.warning(f"⚠️ 插入失败: {concept.get('name')} - {e}")
            conn.commit()
        
        logger.info(f"📥 批量插入 {count} 个concepts")
        return count
    
    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有concepts"""
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT * FROM concepts ORDER BY category, importance DESC
            """).fetchall()
            return [self._row_to_dict(row) for row in rows]
    
    def get_by_category(self, category: str) -> List[Dict[str, Any]]:
        """按分类获取"""
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT * FROM concepts WHERE category = ? ORDER BY importance DESC
            """, (category,)).fetchall()
            return [self._row_to_dict(row) for row in rows]
    
    def get_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """按名称获取"""
        with self._get_conn() as conn:
            row = conn.execute("""
                SELECT * FROM concepts WHERE name = ?
            """, (name,)).fetchone()
            return self._row_to_dict(row) if row else None
    
    def get_by_uuid(self, uuid: str) -> Optional[Dict[str, Any]]:
        """按uuid获取"""
        with self._get_conn() as conn:
            row = conn.execute("""
                SELECT * FROM concepts WHERE uuid = ?
            """, (uuid,)).fetchone()
            return self._row_to_dict(row) if row else None
    
    def update_concept(self, name: str, updates: Dict[str, Any]) -> bool:
        """更新concept"""
        allowed_fields = ['description', 'importance', 'parent_name', 'category']
        set_clauses = []
        values = []
        
        for field in allowed_fields:
            if field in updates:
                set_clauses.append(f"{field} = ?")
                values.append(updates[field])
        
        if 'source_chapters' in updates:
            set_clauses.append("source_chapters = ?")
            values.append(json.dumps(updates['source_chapters']))
        
        if not set_clauses:
            return False
        
        set_clauses.append("updated_at = ?")
        values.append(datetime.now().isoformat())
        values.append(name)
        
        with self._get_conn() as conn:
            cursor = conn.execute(f"""
                UPDATE concepts SET {', '.join(set_clauses)} WHERE name = ?
            """, values)
            conn.commit()
            return cursor.rowcount > 0
    
    def delete_concept(self, name: str) -> bool:
        """删除concept"""
        with self._get_conn() as conn:
            cursor = conn.execute("DELETE FROM concepts WHERE name = ?", (name,))
            conn.commit()
            return cursor.rowcount > 0
    
    def clear_all(self):
        """清空所有数据"""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM concepts")
            conn.commit()
        logger.info("🗑️ 已清空所有concepts")
    
    def get_categories(self) -> List[str]:
        """获取所有分类"""
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT DISTINCT category FROM concepts ORDER BY category
            """).fetchall()
            return [row['category'] for row in rows]
    
    def get_hierarchy(self, category: str = None) -> Dict[str, List[Dict]]:
        """
        获取层级结构
        
        Returns:
            {
                "武者": [{"name": "战将", ...}, {"name": "战神", ...}],
                ...
            }
        """
        concepts = self.get_by_category(category) if category else self.get_all()
        
        # 构建层级
        hierarchy = {}
        children_map = {}
        
        for concept in concepts:
            parent = concept.get('parent_name')
            if parent:
                if parent not in children_map:
                    children_map[parent] = []
                children_map[parent].append(concept)
            else:
                # 顶级节点
                hierarchy[concept['name']] = []
        
        # 填充子节点
        for name in hierarchy:
            if name in children_map:
                hierarchy[name] = children_map[name]
        
        return hierarchy
    
    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """将行转换为字典"""
        d = dict(row)
        if 'source_chapters' in d and d['source_chapters']:
            try:
                d['source_chapters'] = json.loads(d['source_chapters'])
            except:
                d['source_chapters'] = []
        return d
