"""
SQLite数据访问层 - 设定系统和伏笔回收

提供设定和伏笔数据的CRUD操作
"""

import uuid
from typing import List, Dict, Any, Optional
from datetime import datetime
from sqlalchemy import text

from app.db.session import SessionLocal
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class SettingsDAO:
    """设定系统数据访问对象"""
    
    @staticmethod
    async def create_setting(
        work_id: str,
        name: str,
        category: str,
        subcategory: str = "",
        description: str = "",
        level: str = "",
        chapter_id: str = None
    ) -> str:
        """创建设定"""
        db = SessionLocal()
        try:
            setting_id = str(uuid.uuid4())
            
            query = text("""
            INSERT INTO world_settings 
            (id, work_id, name, category, subcategory, description, level, first_appearance_chapter)
            VALUES (:id, :work_id, :name, :category, :subcategory, :description, :level, :chapter_id)
            """)
            
            db.execute(query, {
                "id": setting_id,
                "work_id": work_id,
                "name": name,
                "category": category,
                "subcategory": subcategory,
                "description": description,
                "level": level,
                "chapter_id": chapter_id
            })
            
            db.commit()
            logger.debug(f"   ✅ 创建设定: {name} ({category})")
            return setting_id
            
        except Exception as e:
            db.rollback()
            logger.error(f"❌ 创建设定失败: {e}")
            return None
        finally:
            db.close()
    
    @staticmethod
    async def get_settings_by_work(work_id: str) -> List[Dict[str, Any]]:
        """查询作品的所有设定"""
        db = SessionLocal()
        try:
            query = text("""
            SELECT * FROM world_settings
            WHERE work_id = :work_id
            ORDER BY category, name
            """)
            
            result = db.execute(query, {"work_id": work_id})
            rows = [dict(row._mapping) for row in result]
            return rows
            
        finally:
            db.close()


class ForeshadowingDAO:
    """伏笔回收数据访问对象"""
    
    @staticmethod
    async def plant_foreshadowing(
        work_id: str,
        name: str,
        chapter_id: str,
        content: str,
        foreshadowing_type: str = "",
        importance: str = "中",
        expected_impact: str = ""
    ) -> str:
        """埋下伏笔"""
        db = SessionLocal()
        try:
            foreshadowing_id = str(uuid.uuid4())
            
            query = text("""
            INSERT INTO foreshadowing 
            (id, work_id, name, plant_chapter_id, plant_content, type, importance, expected_impact)
            VALUES (:id, :work_id, :name, :chapter_id, :content, :type, :importance, :expected_impact)
            """)
            
            db.execute(query, {
                "id": foreshadowing_id,
                "work_id": work_id,
                "name": name,
                "chapter_id": chapter_id,
                "content": content,
                "type": foreshadowing_type,
                "importance": importance,
                "expected_impact": expected_impact
            })
            
            db.commit()
            logger.debug(f"   ✅ 埋下伏笔: {name}")
            return foreshadowing_id
            
        except Exception as e:
            db.rollback()
            logger.error(f"❌ 埋下伏笔失败: {e}")
            return None
        finally:
            db.close()
    
    @staticmethod
    async def collect_foreshadowing(
        work_id: str,
        foreshadowing_name: str,
        chapter_id: str,
        content: str,
        payoff_type: str = "完全回收"
    ) -> bool:
        """回收伏笔"""
        db = SessionLocal()
        try:
            # 1. 查找伏笔
            query = text("""
            SELECT id FROM foreshadowing
            WHERE work_id = :work_id AND name = :name
            LIMIT 1
            """)
            
            result = db.execute(query, {
                "work_id": work_id,
                "name": foreshadowing_name
            }).fetchone()
            
            if not result:
                logger.warning(f"   ⚠️  未找到伏笔: {foreshadowing_name}")
                return False
            
            foreshadowing_id = result[0]
            
            # 2. 创建回收记录
            payoff_id = str(uuid.uuid4())
            query = text("""
            INSERT INTO foreshadowing_payoffs
            (id, foreshadowing_id, payoff_chapter_id, payoff_content, payoff_type)
            VALUES (:id, :foreshadowing_id, :chapter_id, :content, :payoff_type)
            """)
            
            db.execute(query, {
                "id": payoff_id,
                "foreshadowing_id": foreshadowing_id,
                "chapter_id": chapter_id,
                "content": content,
                "payoff_type": payoff_type
            })
            
            # 3. 更新伏笔状态
            if payoff_type == "完全回收":
                status = "已回收"
            else:
                status = "部分回收"
            
            query = text("""
            UPDATE foreshadowing
            SET status = :status, updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """)
            
            db.execute(query, {
                "status": status,
                "id": foreshadowing_id
            })
            
            db.commit()
            logger.debug(f"   ✅ 回收伏笔: {foreshadowing_name} ({payoff_type})")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"❌ 回收伏笔失败: {e}")
            return False
        finally:
            db.close()
    
    @staticmethod
    async def get_uncollected_foreshadowing(work_id: str) -> List[Dict[str, Any]]:
        """查询未回收的伏笔"""
        db = SessionLocal()
        try:
            query = text("""
            SELECT * FROM foreshadowing
            WHERE work_id = :work_id AND status = '未回收'
            ORDER BY importance DESC, plant_chapter_id
            """)
            
            result = db.execute(query, {"work_id": work_id})
            rows = [dict(row._mapping) for row in result]
            return rows
            
        finally:
            db.close()
