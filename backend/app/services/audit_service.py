"""
审计日志服务
用于记录和查询用户操作
"""
import json
from fastapi import Request, Depends
from sqlalchemy.orm import Session
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta

from app.core.logging_config import get_logger
from app.db.session import get_db
from app.models import User, AuditLog, ActionType, ResourceType

logger = get_logger(__name__)

class AuditService:
    """
    审计日志服务
    负责记录和查询用户操作
    """
    
    def __init__(self, db: Session = None):
        """
        初始化审计日志服务
        
        Args:
            db: 数据库会话，如不提供则每次操作创建新会话
        """
        self.db = db
    
    def log_action(
        self,
        user_id: int,
        action: Union[str, ActionType],
        resource_type: Union[str, ResourceType],
        resource_id: Optional[Union[int, str]] = None,
        details: Optional[Dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        db: Optional[Session] = None
    ) -> AuditLog:
        """
        记录用户操作
        
        Args:
            user_id: 用户ID
            action: 操作类型，使用ActionType枚举
            resource_type: 资源类型，使用ResourceType枚举
            resource_id: 资源ID，整数或字符串
            details: 详细信息，字典格式
            ip_address: IP地址
            user_agent: User-Agent
            db: 数据库会话，如不提供则使用初始化时的会话或创建新会话
            
        Returns:
            创建的审计日志记录
        """
        # 获取数据库会话
        session = db or self.db
        if not session:
            # 如果没有提供会话，则创建新的会话
            session_factory = get_db()
            session = next(session_factory)
            close_session = True
        else:
            close_session = False
            
        try:
            # 创建日志记录
            log_entry = AuditLog(
                user_id=user_id,
                action=action.value if isinstance(action, ActionType) else action,
                resource_type=resource_type.value if isinstance(resource_type, ResourceType) else resource_type,
                resource_id=str(resource_id) if resource_id is not None else None,
                details=details,
                ip_address=ip_address,
                user_agent=user_agent
            )
            
            # 添加到数据库
            session.add(log_entry)
            session.commit()
            session.refresh(log_entry)
            
            return log_entry
            
        except Exception as e:
            session.rollback()
            logger.error(f"记录审计日志失败: {str(e)}")
            # 不抛出异常，避免影响主要业务流程
            return None
            
        finally:
            # 如果是此方法创建的会话，则关闭它
            if close_session:
                session.close()
    
    def get_user_logs(
        self,
        user_id: int,
        action: Optional[Union[str, ActionType]] = None,
        resource_type: Optional[Union[str, ResourceType]] = None,
        resource_id: Optional[Union[int, str]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
        db: Optional[Session] = None
    ) -> List[AuditLog]:
        """
        获取用户操作日志
        
        Args:
            user_id: 用户ID
            action: 操作类型过滤
            resource_type: 资源类型过滤
            resource_id: 资源ID过滤
            start_date: 开始日期
            end_date: 结束日期
            limit: 结果限制数量
            offset: 结果偏移量
            db: 数据库会话
            
        Returns:
            审计日志记录列表
        """
        # 获取数据库会话
        session = db or self.db
        if not session:
            session_factory = get_db()
            session = next(session_factory)
            close_session = True
        else:
            close_session = False
            
        try:
            # 构建查询
            query = session.query(AuditLog).filter(AuditLog.user_id == user_id)
            
            # 添加过滤条件
            if action:
                action_value = action.value if isinstance(action, ActionType) else action
                query = query.filter(AuditLog.action == action_value)
                
            if resource_type:
                resource_type_value = resource_type.value if isinstance(resource_type, ResourceType) else resource_type
                query = query.filter(AuditLog.resource_type == resource_type_value)
                
            if resource_id:
                query = query.filter(AuditLog.resource_id == str(resource_id))
                
            if start_date:
                query = query.filter(AuditLog.created_at >= start_date)
                
            if end_date:
                query = query.filter(AuditLog.created_at <= end_date)
                
            # 按时间降序排序
            query = query.order_by(AuditLog.created_at.desc())
            
            # 分页
            logs = query.offset(offset).limit(limit).all()
            
            return logs
            
        finally:
            # 如果是此方法创建的会话，则关闭它
            if close_session:
                session.close()

# 创建全局单例
audit_service = AuditService() 