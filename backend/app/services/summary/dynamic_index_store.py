"""
动态索引存储层

支持任意层数的节点存储和ROOT存储
"""

import sqlite3
import json
from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class DynamicIndexStore:
    """动态索引存储器"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.db_path = self._get_db_path(work_id)
        self._init_db()
    
    def _get_db_path(self, work_id: str) -> Path:
        """获取数据库路径"""
        db_dir = Path("data/dynamic_index")
        db_dir.mkdir(parents=True, exist_ok=True)
        return db_dir / f"{work_id}_dynamic.db"
    
    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 节点表（支持任意层数）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS nodes (
                node_id TEXT PRIMARY KEY,
                layer INTEGER,
                node_type TEXT,
                data TEXT,
                children TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # ROOT表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS root (
                work_id TEXT PRIMARY KEY,
                total_layers INTEGER,
                total_chapters INTEGER,
                themes TEXT,
                outline TEXT,
                characters TEXT,
                plot_analysis TEXT,
                statistics TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_layer ON nodes(layer)")
        
        conn.commit()
        conn.close()
    
    def save_node(self, node: Dict):
        """保存节点"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO nodes (
                node_id, layer, node_type, data, children
            ) VALUES (?, ?, ?, ?, ?)
        """, (
            node["node_id"],
            node["layer"],
            node["type"],
            json.dumps(node["data"], ensure_ascii=False),
            json.dumps(node.get("children", []), ensure_ascii=False)
        ))
        
        conn.commit()
        conn.close()
    
    def save_layer(self, layer: int, nodes: Dict):
        """批量保存一层的所有节点"""
        for node in nodes.values():
            self.save_node(node)
        
        logger.info(f"保存Layer {layer}: {len(nodes)}个节点")
    
    def save_root(self, root: Dict):
        """保存ROOT节点"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO root (
                work_id, total_layers, total_chapters,
                themes, outline, characters, plot_analysis,
                statistics, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            root["work_id"],
            root["total_layers"],
            root["total_chapters"],
            json.dumps(root.get("themes", {}), ensure_ascii=False),
            json.dumps(root.get("outline", {}), ensure_ascii=False),
            json.dumps(root.get("characters", {}), ensure_ascii=False),
            json.dumps(root.get("plot_analysis", {}), ensure_ascii=False),
            json.dumps(root.get("statistics", {}), ensure_ascii=False),
            root.get("created_at")
        ))
        
        conn.commit()
        conn.close()
        
        logger.info(f"保存ROOT: {root['total_layers']}层, {root['total_chapters']}章")
    
    def get_root(self) -> Optional[Dict]:
        """获取ROOT节点"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM root WHERE work_id = ?", (self.work_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            "work_id": row["work_id"],
            "total_layers": row["total_layers"],
            "total_chapters": row["total_chapters"],
            "themes": json.loads(row["themes"]),
            "outline": json.loads(row["outline"]),
            "characters": json.loads(row["characters"]),
            "plot_analysis": json.loads(row["plot_analysis"]),
            "statistics": json.loads(row["statistics"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"]
        }
    
    def get_layer(self, layer: int) -> Dict:
        """获取某一层的所有节点"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM nodes WHERE layer = ?", (layer,))
        rows = cursor.fetchall()
        conn.close()
        
        nodes = {}
        for row in rows:
            nodes[row["node_id"]] = {
                "node_id": row["node_id"],
                "layer": row["layer"],
                "type": row["node_type"],
                "data": json.loads(row["data"]),
                "children": json.loads(row["children"]),
                "created_at": row["created_at"]
            }
        
        return nodes
    
    def get_node(self, node_id: str) -> Optional[Dict]:
        """获取单个节点"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            "node_id": row["node_id"],
            "layer": row["layer"],
            "type": row["node_type"],
            "data": json.loads(row["data"]),
            "children": json.loads(row["children"]),
            "created_at": row["created_at"]
        }
