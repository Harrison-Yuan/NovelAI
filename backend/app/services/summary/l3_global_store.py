"""
L3 全局大纲存储

存储全局图数据摘要和总纲
"""

import sqlite3
import json
from typing import Dict, Optional
from pathlib import Path

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class L3GlobalStore:
    """L3 全局大纲存储"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.db_path = self._get_db_path(work_id)
        self._init_db()
    
    def _get_db_path(self, work_id: str) -> str:
        """获取数据库路径"""
        base_dir = Path("data/global_index")
        base_dir.mkdir(parents=True, exist_ok=True)
        return str(base_dir / f"{work_id}_l3.db")
    
    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建 L3 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS global_outline_l3 (
                work_id TEXT PRIMARY KEY,
                
                -- 图数据统计
                global_event_count INTEGER,
                core_person_count INTEGER,
                
                -- 摘要数据（JSON）
                main_plotline TEXT,
                milestone_events TEXT,
                major_state_changes TEXT,
                
                -- 元数据
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
        
        logger.info(f"✅ L3 数据库初始化完成: {self.db_path}")
    
    def save_l3(self, l3_data: Dict):
        """
        保存 L3 数据
        
        Args:
            l3_data: L3 数据，包含 global_graph 和 global_summary
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            global_graph = l3_data["global_graph"]
            global_summary = l3_data["global_summary"]
            
            cursor.execute("""
                INSERT OR REPLACE INTO global_outline_l3 (
                    work_id,
                    global_event_count, core_person_count,
                    main_plotline, milestone_events, major_state_changes,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                self.work_id,
                len(global_graph["global_events"]),
                len(global_graph["core_persons"]),
                global_summary["main_plotline"],
                json.dumps(global_summary["milestone_events"], ensure_ascii=False),
                json.dumps(global_summary["major_state_changes"], ensure_ascii=False)
            ))
            
            conn.commit()
            conn.close()
            
            logger.info(f"✅ L3 数据保存成功: {self.work_id}")
            
        except Exception as e:
            logger.error(f"❌ L3 数据保存失败: {e}", exc_info=True)
            raise
    
    def get_l3(self) -> Optional[Dict]:
        """获取 L3 数据"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM global_outline_l3 WHERE work_id = ?
        """, (self.work_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            "work_id": row["work_id"],
            "global_summary": {
                "main_plotline": row["main_plotline"],
                "milestone_events": json.loads(row["milestone_events"]),
                "major_state_changes": json.loads(row["major_state_changes"])
            },
            "statistics": {
                "global_event_count": row["global_event_count"],
                "core_person_count": row["core_person_count"]
            },
            "updated_at": row["updated_at"]
        }
    
    def exists(self) -> bool:
        """检查是否已存在 L3 数据"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT COUNT(*) FROM global_outline_l3 WHERE work_id = ?
        """, (self.work_id,))
        
        count = cursor.fetchone()[0]
        conn.close()
        
        return count > 0
