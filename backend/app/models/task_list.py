"""
任务列表数据库模型
"""

from sqlalchemy import Column, String, JSON, DateTime, Integer, Boolean
from sqlalchemy.sql import func
from app.models import Base  # 从app.models导入Base


class TaskList(Base):
    """任务列表模型"""
    __tablename__ = "task_lists"
    
    id = Column(String, primary_key=True)
    session_id = Column(String, index=True, nullable=False, comment="会话ID")
    user_id = Column(String, index=True, nullable=False, comment="用户ID(6位UUID)")
    work_id = Column(String, index=True, nullable=True, comment="作品ID(可选)")
    
    # 任务数据
    tasks = Column(JSON, nullable=False, comment="任务列表JSON")
    total = Column(Integer, default=0, comment="总任务数")
    completed = Column(Integer, default=0, comment="已完成数")
    in_progress = Column(Integer, default=0, comment="进行中数")
    pending = Column(Integer, default=0, comment="待办数")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否激活")
    
    # 时间戳
    created_at = Column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")
    
    def __repr__(self):
        return f"<TaskList(id={self.id}, session={self.session_id}, total={self.total}, completed={self.completed})>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "work_id": self.work_id,
            "tasks": self.tasks,
            "total": self.total,
            "completed": self.completed,
            "in_progress": self.in_progress,
            "pending": self.pending,
            "progress_percentage": round(self.completed / self.total * 100, 1) if self.total > 0 else 0,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
