"""
LangGraph Runtime Context Schema
用于传递运行时依赖（如数据库连接、用户对象）
"""
from dataclasses import dataclass
from typing import Optional, Any
from sqlalchemy.orm import Session
from app.api.deps import TokenUser


@dataclass
class AgentContext:
    """
    Agent 运行时上下文
    
    通过 LangGraph 的 Runtime Context 机制传递，
    不会被序列化到 checkpoint 中
    
    注意：user 现在使用 TokenUser（从 token 中解析，不查询数据库），
    因为用户数据在独立的 auth-service 数据库中。
    """
    db: Session
    user: TokenUser  # 从 token 中解析的用户信息，不查询数据库
    session_id: str
