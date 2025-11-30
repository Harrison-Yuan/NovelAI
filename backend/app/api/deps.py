"""
API 依赖注入 - 使用新的 auth-service 认证系统

所有认证相关功能已迁移到 app.core.auth_validator
"""
from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.core.auth_validator import auth_validator, TokenUser

# 导出 TokenUser 以便向后兼容
__all__ = [
    "get_db",
    "get_current_user",
    "get_optional_current_user",
    "get_current_user_id",
    "get_current_user_from_token_param",
    "TokenUser",
]

def get_db() -> Generator:
    """
    获取数据库会话依赖
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(
    current_user: TokenUser = Depends(auth_validator.get_current_user)
) -> TokenUser:
    """
    获取当前登录用户（使用新的 auth-service 认证系统）
    
    注意：此函数现在只是一个简单的包装，实际验证逻辑在 auth_validator 中
    """
    return current_user

def get_optional_current_user(
    current_user: Optional[TokenUser] = Depends(auth_validator.get_optional_current_user)
) -> Optional[TokenUser]:
    """
    获取当前可选的登录用户（用于同时支持登录和未登录访问的API）
    
    使用新的 auth-service 认证系统
    """
    return current_user

def get_current_user_id(
    user_id: str = Depends(auth_validator.get_current_user_id)
) -> str:
    """
    获取当前登录用户的ID（6位UUID字符串）
    
    使用新的 auth-service 认证系统
    """
    return user_id 

def get_current_user_from_token_param(
    token: Optional[str] = Query(None)
) -> TokenUser:
    """
    从 URL 参数获取 token 并验证用户（用于 SSE/WebSocket）
    
    使用新的 auth-service 认证系统
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少认证 token",
        )
    
    # 使用 auth_validator 验证 token
    return auth_validator.verify_token(token)