"""
章节服务辅助函数

为摘要索引提供章节数据访问
"""

from typing import List, Dict
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models import Chapter
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def get_all_chapter_ids(work_id: str) -> List[str]:
    """
    获取作品的所有章节ID
    
    Args:
        work_id: 作品ID
    
    Returns:
        章节ID列表
    """
    db = SessionLocal()
    try:
        chapters = db.query(Chapter.id).filter(
            Chapter.work_id == work_id
        ).order_by(Chapter.order).all()
        
        return [ch.id for ch in chapters]
        
    finally:
        db.close()


async def load_chapters_batch(chapter_ids: List[str]) -> List[Dict]:
    """
    批量加载章节内容
    
    Args:
        chapter_ids: 章节ID列表
    
    Returns:
        章节数据列表 [{"id": "ch_001", "text": "..."}, ...]
    """
    db = SessionLocal()
    try:
        chapters = db.query(Chapter).filter(
            Chapter.id.in_(chapter_ids)
        ).all()
        
        result = []
        for ch in chapters:
            result.append({
                "id": ch.id,
                "text": ch.content or "",
                "chapter_number": ch.order
            })
        
        return result
        
    finally:
        db.close()


async def get_chapter_content(chapter_id: str) -> str:
    """
    获取单个章节内容
    
    Args:
        chapter_id: 章节ID
    
    Returns:
        章节文本内容
    """
    db = SessionLocal()
    try:
        chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
        
        if chapter:
            return chapter.content or ""
        return ""
        
    finally:
        db.close()


async def get_chapter_by_id(chapter_id: str) -> Dict:
    """
    获取单个章节的完整信息
    
    Args:
        chapter_id: 章节ID
    
    Returns:
        章节数据字典
    """
    db = SessionLocal()
    try:
        chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
        
        if not chapter:
            return None
        
        return {
            "id": chapter.id,
            "title": chapter.title or "",
            "content": chapter.content or "",
            "order": chapter.order or 0
        }
        
    finally:
        db.close()


async def get_chapters_by_work_id(work_id: str) -> List[Dict]:
    """
    获取作品的所有章节（用于全局索引构建）
    
    Args:
        work_id: 作品ID
    
    Returns:
        章节列表 [{"id": "ch1", "title": "...", "content": "...", "order": 1}]
    """
    db = SessionLocal()
    try:
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id
        ).order_by(Chapter.order).all()
        
        result = []
        for ch in chapters:
            result.append({
                "id": ch.id,
                "title": ch.title or "",
                "content": ch.content or "",
                "order": ch.order or 0
            })
        
        return result
        
    finally:
        db.close()
