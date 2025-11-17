"""
LangGraph Runtime Context Schema
用于传递运行时依赖（如数据库连接、用户对象）
"""
from dataclasses import dataclass
from typing import Optional
from sqlalchemy.orm import Session
from app.models import User


@dataclass
class AgentContext:
    """
    Agent 运行时上下文
    
    通过 LangGraph 的 Runtime Context 机制传递，
    不会被序列化到 checkpoint 中
    """
    db: Session
    user: User
    session_id: str
