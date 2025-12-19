"""
L2 剧情弧索引存储

存储剧情弧的图数据摘要和文本摘要
"""

import sqlite3
import json
from typing import Dict, List, Optional
from pathlib import Path

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class L2ArcStore:
    """L2 剧情弧索引存储"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.db_path = self._get_db_path(work_id)
        self._init_db()
    
    def _get_db_path(self, work_id: str) -> str:
        """获取数据库路径"""
        base_dir = Path("data/global_index")
        base_dir.mkdir(parents=True, exist_ok=True)
        return str(base_dir / f"{work_id}_l2.db")
    
    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建 L2 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS story_arcs_l2 (
                arc_id TEXT PRIMARY KEY,
                chapter_range_start TEXT,
                chapter_range_end TEXT,
                chapter_count INTEGER,
                
                -- 图数据（JSON）
                graph_key_events TEXT,
                graph_core_persons TEXT,
                graph_relationships TEXT,
                graph_causality_chain TEXT,
                
                -- 图数据统计
                key_event_count INTEGER,
                core_person_count INTEGER,
                relationship_count INTEGER,
                
                -- 摘要数据（JSON）
                arc_conflict TEXT,
                key_events TEXT,
                state_updates TEXT,
                keywords TEXT,
                
                -- 元数据
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_arc_chapter_range 
            ON story_arcs_l2(chapter_range_start, chapter_range_end)
        """)
        
        conn.commit()
        conn.close()
        
        logger.info(f"✅ L2 数据库初始化完成: {self.db_path}")
    
    def save_l2(self, l2_data: Dict):
        """
        保存 L2 数据
        
        Args:
            l2_data: L2 数据，包含 graph_summary 和 text_summary
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            graph_summary = l2_data["graph_summary"]
            text_summary = l2_data["text_summary"]
            
            cursor.execute("""
                INSERT OR REPLACE INTO story_arcs_l2 (
                    arc_id, chapter_range_start, chapter_range_end, chapter_count,
                    graph_key_events, graph_core_persons, graph_relationships, graph_causality_chain,
                    key_event_count, core_person_count, relationship_count,
                    arc_conflict, key_events, state_updates, keywords
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                l2_data["arc_id"],
                l2_data["chapter_range"][0],
                l2_data["chapter_range"][1],
                l2_data["chapter_count"],
                json.dumps(graph_summary.get("key_events", []), ensure_ascii=False),
                json.dumps(graph_summary.get("core_persons", []), ensure_ascii=False),
                json.dumps(graph_summary.get("relationships", []), ensure_ascii=False),
                json.dumps(graph_summary.get("causality_chain", []), ensure_ascii=False),
                len(graph_summary.get("key_events", [])),
                len(graph_summary.get("core_persons", [])),
                len(graph_summary.get("relationships", [])),
                text_summary["arc_conflict"],
                json.dumps(text_summary["key_events"], ensure_ascii=False),
                json.dumps(text_summary["state_updates"], ensure_ascii=False),
                json.dumps(text_summary["keywords"], ensure_ascii=False)
            ))
            
            conn.commit()
            conn.close()
            
            logger.info(f"✅ L2 数据保存成功: {l2_data['arc_id']}")
            
        except Exception as e:
            logger.error(f"❌ L2 数据保存失败: {e}", exc_info=True)
            raise
    
    def get_l2(self, arc_id: str) -> Optional[Dict]:
        """获取 L2 数据"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM story_arcs_l2 WHERE arc_id = ?
        """, (arc_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            "arc_id": row["arc_id"],
            "chapter_range": (row["chapter_range_start"], row["chapter_range_end"]),
            "chapter_count": row["chapter_count"],
            "graph_summary": {
                "key_events": json.loads(row["graph_key_events"]),
                "core_persons": json.loads(row["graph_core_persons"]),
                "relationships": json.loads(row["graph_relationships"]),
                "causality_chain": json.loads(row["graph_causality_chain"])
            },
            "text_summary": {
                "arc_conflict": row["arc_conflict"],
                "key_events": json.loads(row["key_events"]),
                "state_updates": json.loads(row["state_updates"]),
                "keywords": json.loads(row["keywords"])
            },
            "statistics": {
                "key_event_count": row["key_event_count"],
                "core_person_count": row["core_person_count"],
                "relationship_count": row["relationship_count"]
            }
        }
    
    def get_all_arc_ids(self) -> List[str]:
        """获取所有剧情弧ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT arc_id FROM story_arcs_l2 ORDER BY chapter_range_start
        """)
        
        rows = cursor.fetchall()
        conn.close()
        
        return [row[0] for row in rows]
    
    def get_indexed_count(self) -> int:
        """获取已索引的剧情弧数"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM story_arcs_l2")
        count = cursor.fetchone()[0]
        
        conn.close()
        return count
