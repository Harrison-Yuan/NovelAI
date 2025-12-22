"""
L1 章节索引存储

存储章节的图数据摘要和文本摘要
"""

import sqlite3
import json
from typing import Dict, List, Optional
from pathlib import Path

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class L1IndexStore:
    """L1 章节索引存储"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.db_path = self._get_db_path(work_id)
        self._init_db()
    
    def _get_db_path(self, work_id: str) -> str:
        """获取数据库路径"""
        base_dir = Path("data/global_index")
        base_dir.mkdir(parents=True, exist_ok=True)
        return str(base_dir / f"{work_id}_l1.db")
    
    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建 L1 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chapter_index_l1 (
                chapter_id TEXT PRIMARY KEY,
                chapter_order INTEGER,
                chapter_title TEXT,
                
                -- 摘要数据（JSON）
                core_conflict TEXT,
                plot_flow TEXT,
                key_events_summary TEXT,
                state_updates TEXT,
                cliffhanger TEXT,
                keywords TEXT,
                
                -- 图数据统计
                entity_count INTEGER,
                event_count INTEGER,
                relationship_count INTEGER,
                
                -- Chunk定位数据（新增）
                chunk_map TEXT,
                text_hash TEXT,
                
                -- 元数据
                extracted_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_chapter_order 
            ON chapter_index_l1(chapter_order)
        """)
        
        conn.commit()
        conn.close()
        
        logger.info(f"✅ L1 数据库初始化完成: {self.db_path}")
    
    def save_l1(self, l1_data: Dict):
        """
        保存 L1 数据
        
        Args:
            l1_data: L1 数据（优化后的骨架结构）
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 新结构：扁平化的 events, state_changes, open_loops, summary
            summary = l1_data.get("summary", {})
            events = l1_data.get("events", [])
            state_changes = l1_data.get("state_changes", [])
            open_loops = l1_data.get("open_loops", [])
            
            # 统计数据
            entity_count = 0  # 简化版不单独统计实体
            event_count = len(events)
            relationship_count = 0  # 简化版不单独统计关系
            
            # 构建 state_updates（从 state_changes 转换）
            state_updates = []
            for change in state_changes:
                entity = change.get("entity", "")
                attr = change.get("attr", "")
                old = change.get("old", "")
                new = change.get("new", "")
                state_updates.append(f"{entity}：{attr} {old} → {new}")
            
            cursor.execute("""
                INSERT OR REPLACE INTO chapter_index_l1 (
                    chapter_id, chapter_order, chapter_title,
                    core_conflict, plot_flow, key_events_summary, state_updates,
                    cliffhanger, keywords,
                    entity_count, event_count, relationship_count,
                    chunk_map, text_hash,
                    extracted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                l1_data["chapter_id"],
                l1_data["chapter_order"],
                l1_data["chapter_title"],
                summary.get("core_conflict", ""),
                summary.get("plot_flow", ""),
                json.dumps([e.get("summary", "") for e in events], ensure_ascii=False),
                json.dumps(state_updates, ensure_ascii=False),
                "",  # cliffhanger 简化版不提取
                json.dumps(summary.get("keywords", []), ensure_ascii=False),
                entity_count,
                event_count,
                relationship_count,
                json.dumps(l1_data.get("chunk_map", []), ensure_ascii=False),
                l1_data.get("text_hash", ""),
                l1_data.get("extracted_at")
            ))
            
            conn.commit()
            conn.close()
            
            logger.info(f"✅ L1 数据保存成功: {l1_data['chapter_id']}")
            
        except Exception as e:
            logger.error(f"❌ L1 数据保存失败: {e}", exc_info=True)
            raise
    
    def get_l1(self, chapter_id: str) -> Optional[Dict]:
        """获取 L1 数据"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM chapter_index_l1 WHERE chapter_id = ?
        """, (chapter_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            "chapter_id": row["chapter_id"],
            "chapter_order": row["chapter_order"],
            "chapter_title": row["chapter_title"],
            "summary_data": {
                "summary": {
                    "core_conflict": row["core_conflict"],
                    "plot_flow": row["plot_flow"]
                },
                "key_events_summary": json.loads(row["key_events_summary"]),
                "state_updates": json.loads(row["state_updates"]),
                "cliffhanger": row["cliffhanger"],
                "keywords": json.loads(row["keywords"])
            },
            "statistics": {
                "entity_count": row["entity_count"],
                "event_count": row["event_count"],
                "relationship_count": row["relationship_count"]
            },
            "chunk_map": json.loads(row["chunk_map"]) if "chunk_map" in row.keys() and row["chunk_map"] else [],
            "text_hash": row["text_hash"] if "text_hash" in row.keys() and row["text_hash"] else ""
        }
    
    def get_l1_batch(self, chapter_ids: List[str]) -> List[Dict]:
        """批量获取 L1 数据"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        placeholders = ','.join('?' * len(chapter_ids))
        cursor.execute(f"""
            SELECT * FROM chapter_index_l1 
            WHERE chapter_id IN ({placeholders})
            ORDER BY chapter_order
        """, chapter_ids)
        
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            results.append({
                "chapter_id": row["chapter_id"],
                "chapter_order": row["chapter_order"],
                "chapter_title": row["chapter_title"],
                "summary_data": {
                    "summary": {
                        "core_conflict": row["core_conflict"],
                        "plot_flow": row["plot_flow"]
                    },
                    "key_events_summary": json.loads(row["key_events_summary"]),
                    "state_updates": json.loads(row["state_updates"]),
                    "cliffhanger": row["cliffhanger"],
                    "keywords": json.loads(row["keywords"])
                }
            })
        
        return results
    
    def get_all_chapter_ids(self) -> List[str]:
        """获取所有章节ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT chapter_id FROM chapter_index_l1 ORDER BY chapter_order
        """)
        
        rows = cursor.fetchall()
        conn.close()
        
        return [row[0] for row in rows]
    
    def get_indexed_count(self) -> int:
        """获取已索引的章节数"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM chapter_index_l1")
        count = cursor.fetchone()[0]
        
        conn.close()
        return count
