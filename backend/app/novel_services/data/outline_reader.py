"""大纲数据读取器 - 纯IO，无业务逻辑"""

from typing import List, Optional
from sqlalchemy.orm import Session
from app.models import Outline, Work
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class OutlineReader:
    """大纲数据读取器
    
    职责：
    - 查询大纲数据
    - 不包含任何业务逻辑
    - 不进行数据格式化
    """
    
    @staticmethod
    def get_outlines_by_user(db: Session, user_id: int) -> List[Outline]:
        """查询用户所有大纲
        
        Args:
            db: 数据库会话
            user_id: 用户ID
            
        Returns:
            大纲列表（ORM对象）
        """
        try:
            outlines = db.query(Outline).filter(
                Outline.user_id == user_id
            ).order_by(Outline.updated_at.desc()).all()
            
            logger.debug(f"查询用户大纲: user_id={user_id}, count={len(outlines)}")
            return outlines
        except Exception as e:
            logger.error(f"查询用户大纲失败: {e}")
            return []
    
    @staticmethod
    def get_outlines_by_work(db: Session, work_id: str, user_id: int) -> List[Outline]:
        """查询作品的所有大纲
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            大纲列表（ORM对象）
        """
        try:
            outlines = db.query(Outline).filter(
                Outline.work_id == work_id,
                Outline.user_id == user_id
            ).order_by(Outline.created_at.desc()).all()
            
            logger.debug(f"查询作品大纲: work_id={work_id}, count={len(outlines)}")
            return outlines
        except Exception as e:
            logger.error(f"查询作品大纲失败: {e}")
            return []
    
    @staticmethod
    def get_outline_by_id(db: Session, outline_id: str, user_id: int) -> Optional[Outline]:
        """查询大纲详情
        
        Args:
            db: 数据库会话
            outline_id: 大纲ID
            user_id: 用户ID
            
        Returns:
            大纲对象，不存在返回 None
        """
        try:
            outline = db.query(Outline).filter(
                Outline.id == outline_id,
                Outline.user_id == user_id
            ).first()
            
            if outline:
                logger.debug(f"查询大纲详情: outline_id={outline_id}")
            else:
                logger.warning(f"大纲不存在或无权限: outline_id={outline_id}, user_id={user_id}")
            
            return outline
        except Exception as e:
            logger.error(f"查询大纲详情失败: {e}")
            return None
    
    @staticmethod
    def get_outlines_by_title(db: Session, title: str, user_id: int) -> List[Outline]:
        """通过标题模糊查询大纲
        
        Args:
            db: 数据库会话
            title: 大纲标题（模糊匹配）
            user_id: 用户ID
            
        Returns:
            匹配的大纲列表
        """
        try:
            outlines = db.query(Outline).filter(
                Outline.user_id == user_id,
                Outline.title.contains(title)
            ).all()
            
            logger.debug(f"通过标题查询大纲: title={title}, count={len(outlines)}")
            return outlines
        except Exception as e:
            logger.error(f"通过标题查询大纲失败: {e}")
            return []
    
    @staticmethod
    def get_work_by_id(db: Session, work_id: str, user_id: int) -> Optional[Work]:
        """查询作品信息
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            作品对象，不存在返回 None
        """
        try:
            work = db.query(Work).filter(
                Work.id == work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                logger.warning(f"作品不存在或无权限: work_id={work_id}, user_id={user_id}")
            
            return work
        except Exception as e:
            logger.error(f"查询作品失败: {e}")
            return None
    
    @staticmethod
    def get_template_outlines(db: Session, user_id: int, category: Optional[str] = None) -> List[Outline]:
        """查询模板大纲
        
        Args:
            db: 数据库会话
            user_id: 用户ID
            category: 模板分类（可选）
            
        Returns:
            模板大纲列表
        """
        try:
            from app.core.settings import DATABASE_TYPE
            
            # 兼容 SQLite 和 PostgreSQL
            if DATABASE_TYPE == "sqlite":
                # SQLite: 获取所有大纲，然后在 Python 中过滤
                all_outlines = db.query(Outline).filter(
                    Outline.user_id == user_id
                ).order_by(Outline.id).all()
                # 过滤出包含 'source' 字段的模板
                outlines = [o for o in all_outlines if o.generation_context and 'source' in o.generation_context]
            else:
                # PostgreSQL: 使用 JSONB 操作符
                from sqlalchemy import cast
                from sqlalchemy.dialects.postgresql import JSONB
                query = db.query(Outline).filter(
                    Outline.user_id == user_id,
                    cast(Outline.generation_context, JSONB).op('?')('source')
                )
                outlines = query.order_by(Outline.id).all()
            
            logger.debug(f"查询模板大纲: count={len(outlines)}")
            return outlines
        except Exception as e:
            logger.error(f"查询模板大纲失败: {e}")
            return []
    
    @staticmethod
    def get_work_by_name(db: Session, work_name: str, user_id: int) -> Optional[Work]:
        """通过作品名称查询作品
        
        Args:
            db: 数据库会话
            work_name: 作品名称
            user_id: 用户ID
            
        Returns:
            作品对象，不存在返回 None
        """
        try:
            work = db.query(Work).filter(
                Work.user_id == user_id,
                Work.work_name == work_name
            ).first()
            
            return work
        except Exception as e:
            logger.error(f"通过名称查询作品失败: {e}")
            return None
