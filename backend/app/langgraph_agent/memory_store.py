"""
对话历史持久化存储
使用 SQLite 数据库替代内存存储，支持多进程共享和数据持久化
"""
from typing import List, Dict, Any
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Text, DateTime, Integer, Index, desc
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import asyncio
import os

# 创建独立的数据库连接（避免与主应用冲突）
DB_PATH = os.path.join(os.getcwd(), "data", "conversation_history.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class ConversationMessage(Base):
    """对话消息表"""
    __tablename__ = "conversation_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(6), nullable=False, index=True)
    work_id = Column(String(36), nullable=False, index=True)
    session_id = Column(String(6), nullable=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    __table_args__ = (
        Index('idx_user_work', 'user_id', 'work_id'),
        Index('idx_user_work_time', 'user_id', 'work_id', 'timestamp'),
    )


# 创建表
Base.metadata.create_all(bind=engine)


async def append_message(
    user_id: str,
    work_id: str,
    role: str,
    content: str,
    session_id: str | None = None,
    timestamp: str | None = None
) -> None:
    """
    添加消息到数据库（异步）
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
        role: 角色 (user/assistant)
        content: 消息内容
        session_id: 会话ID（可选）
        timestamp: 时间戳（可选）
    """
    if not user_id or not work_id or not role:
        return
    
    loop = asyncio.get_running_loop()
    
    def _save():
        db = SessionLocal()
        try:
            msg = ConversationMessage(
                user_id=user_id,
                work_id=work_id,
                session_id=session_id,
                role=role,
                content=content,
                timestamp=datetime.fromisoformat(timestamp) if timestamp else datetime.utcnow()
            )
            db.add(msg)
            db.commit()
        finally:
            db.close()
    
    # 在线程池中执行，避免阻塞
    await loop.run_in_executor(None, _save)


async def get_history(
    user_id: str,
    work_id: str,
    session_id: str | None = None,
    limit: int | None = 10
) -> List[Dict[str, Any]]:
    """
    从数据库获取历史（异步）
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
        session_id: 会话ID（可选，如果提供则只返回该会话的历史）
        limit: 限制返回的消息数量
        
    Returns:
        消息列表
    """
    loop = asyncio.get_running_loop()
    
    def _query():
        db = SessionLocal()
        try:
            query = db.query(ConversationMessage).filter(
                ConversationMessage.user_id == user_id,
                ConversationMessage.work_id == work_id
            )
            
            # 如果提供了 session_id，则过滤
            if session_id:
                query = query.filter(ConversationMessage.session_id == session_id)
            
            query = query.order_by(desc(ConversationMessage.timestamp))
            
            if limit and limit > 0:
                query = query.limit(limit)
            
            messages = query.all()
            return [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(),
                    "session_id": msg.session_id
                }
                for msg in reversed(messages)  # 反转，最旧的在前
            ]
        finally:
            db.close()
    
    return await loop.run_in_executor(None, _query)


async def clear_work_history(user_id: str, work_id: str) -> None:
    """
    清空指定作品的历史（异步）
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
    """
    loop = asyncio.get_running_loop()
    
    def _delete():
        db = SessionLocal()
        try:
            db.query(ConversationMessage).filter(
                ConversationMessage.user_id == user_id,
                ConversationMessage.work_id == work_id
            ).delete()
            db.commit()
        finally:
            db.close()
    
    await loop.run_in_executor(None, _delete)


async def clear_user_history(user_id: str) -> None:
    """
    清空指定用户的所有历史（异步）
    
    Args:
        user_id: 用户ID
    """
    loop = asyncio.get_running_loop()
    
    def _delete():
        db = SessionLocal()
        try:
            db.query(ConversationMessage).filter(
                ConversationMessage.user_id == user_id
            ).delete()
            db.commit()
        finally:
            db.close()
    
    await loop.run_in_executor(None, _delete)


async def get_sessions(
    user_id: str,
    work_id: str
) -> List[Dict[str, Any]]:
    """
    获取作品的所有会话列表（异步）
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
        
    Returns:
        会话列表，每个会话包含:
        - session_id: 会话ID
        - created_at: 创建时间
        - updated_at: 最后更新时间
        - message_count: 消息数量
    """
    loop = asyncio.get_running_loop()
    
    def _query():
        db = SessionLocal()
        try:
            from sqlalchemy import func
            
            # 按 session_id 分组统计
            sessions = db.query(
                ConversationMessage.session_id,
                func.min(ConversationMessage.timestamp).label('created_at'),
                func.max(ConversationMessage.timestamp).label('updated_at'),
                func.count(ConversationMessage.id).label('message_count')
            ).filter(
                ConversationMessage.user_id == user_id,
                ConversationMessage.work_id == work_id,
                ConversationMessage.session_id.isnot(None)  # 排除空 session_id
            ).group_by(
                ConversationMessage.session_id
            ).order_by(
                desc('updated_at')
            ).all()
            
            return [
                {
                    "session_id": s.session_id,
                    "created_at": s.created_at.isoformat(),
                    "updated_at": s.updated_at.isoformat(),
                    "message_count": s.message_count
                }
                for s in sessions
            ]
        finally:
            db.close()
    
    return await loop.run_in_executor(None, _query)


# 保留旧的 API 兼容性（已废弃）
def clear_session(session_id: str) -> None:
    """已废弃：使用 clear_work_history 代替"""
    pass