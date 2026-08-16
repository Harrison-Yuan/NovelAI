"""
API 依赖注入 - 本地 JWT 认证（自建标准认证）

所有认证验证本地完成（HS256 验签 + DB 用户查询），零远程调用。
替代旧的 Casdoor / auth-service 远程验证。
"""
from typing import Generator, Optional
from dataclasses import dataclass
from fastapi import Depends, HTTPException, status, Request, Query
from jose import JWTError
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import User
from app.services.auth.security import decode_access_token, hash_password
from app.core.settings import ENV


@dataclass
class TokenUser:
    """从 JWT token 中解析的用户信息（轻量级，不查询数据库）"""
    id: str  # 用户ID字符串（兼容 auth-service UUID 格式）
    email: Optional[str] = None
    name: Optional[str] = None
    is_admin: bool = False

    def __post_init__(self):
        """验证用户ID格式"""
        self.id = str(self.id)
        if not self.id:
            raise ValueError("用户ID不能为空")

# 导出 TokenUser 以便向后兼容
__all__ = [
    "get_db",
    "get_current_user",
    "get_optional_current_user",
    "get_current_user_id",
    "get_current_user_from_token_param",
    "TokenUser",
]

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="无效的身份验证凭据",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_db() -> Generator:
    """
    获取数据库会话依赖
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _verify_token(token: str, db: Session) -> User:
    """本地验证 JWT access token 并加载用户"""
    # 本地模式（桌面端本地后端，ENV=development）：单机场景，token 存在即信任，
    # 映射到本地镜像用户（email 固定，首次自动创建）。不解析云端签名——
    # 本地后端无服务器密钥，且本地数据本机可访问，无需强鉴权。
    if ENV == "development":
        local_user = db.query(User).filter(User.email == "local@local.dev").first()
        if local_user is None:
            local_user = User(
                email="local@local.dev",
                password=hash_password("local-only"),
                name="本地用户",
            )
            db.add(local_user)
            db.commit()
            db.refresh(local_user)
        return local_user

    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub", ""))
    except (JWTError, ValueError, TypeError):
        raise _UNAUTHORIZED

    user = db.get(User, user_id)
    if not user:
        raise _UNAUTHORIZED
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """
    获取当前登录用户（本地 JWT 验证，零远程调用）

    返回 User ORM 对象：id 为 Integer，与数据库外键/业务代码天然兼容
    """
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise _UNAUTHORIZED
    token = authorization[7:].strip()
    if not token:
        raise _UNAUTHORIZED
    return _verify_token(token, db)


def get_optional_current_user(
    request: Request, db: Session = Depends(get_db)
) -> Optional[User]:
    """获取当前可选登录用户（未登录返回 None，不报错）"""
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


def get_current_user_id(current_user: User = Depends(get_current_user)) -> int:
    """获取当前用户 ID（Integer）"""
    return current_user.id


def get_current_user_from_token_param(
    token: Optional[str] = Query(None), db: Session = Depends(get_db)
) -> User:
    """从 URL 参数获取 token 并验证用户（用于 SSE/WebSocket）"""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少认证 token",
        )
    return _verify_token(token, db)
