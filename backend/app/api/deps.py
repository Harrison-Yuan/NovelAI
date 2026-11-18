"""
API 依赖注入 - 本地 JWT 认证（自建标准认证）

所有认证验证本地完成（HS256 验签 + DB 用户查询），零远程调用。
替代旧的 Casdoor / auth-service 远程验证。
"""
from typing import Generator, Optional
from dataclasses import dataclass
from fastapi import Depends, HTTPException, status, Request, Query
from jose import JWTError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import User
from app.services.auth.security import decode_access_token, hash_password
from app.core.settings import ENV
from app.core.gateway import bearer_from_authorization
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 桌面端（ENV=development）的本地镜像用户：单机场景，token 存在即映射到它。
# 常量只有这一处定义，启动播种与请求路径共用同一个判据。
LOCAL_USER_EMAIL = "local@local.dev"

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
    "ensure_local_user",
    "LOCAL_USER_EMAIL",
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


def ensure_local_user(db: Session) -> User:
    """拿到本地镜像用户，没有就建一个。并发/多进程下也必须成功。

    "先查后插"本身是竞态的（SELECT 与 INSERT 之间还夹着一次 ~100ms 的 argon2 哈希，
    窗口宽得很：前端开机那一瞬往往同时打开发布给好几个鉴权请求）。竞态的代价绝不能是
    500 —— users.email 上有 UNIQUE 索引，第二个写入者撞上去是**正常结果**，
    它要的就是第一个写入者建好的那一行。所以：撞了 → 回滚 → 把现成的那份读回来。

    实测过的坏样子（2026-09-03 01:22:49）：`UNIQUE constraint failed: users.email`
    从依赖里抛出，`POST /api/project/open` 直接 500，用户看到的是"作品打不开"。
    """
    local_user = db.query(User).filter(User.email == LOCAL_USER_EMAIL).first()
    if local_user is not None:
        return local_user

    try:
        local_user = User(
            email=LOCAL_USER_EMAIL,
            password=hash_password("local-only"),  # 本地模式不参与验签，占位即可
            name="本地用户",
        )
        db.add(local_user)
        db.commit()
        db.refresh(local_user)
        return local_user
    except IntegrityError:
        db.rollback()
        existing = db.query(User).filter(User.email == LOCAL_USER_EMAIL).first()
        if existing is None:
            # 冲突却读不到：这不是竞态，是数据本身不对（例如索引与表内容不符），必须炸得明白
            raise RuntimeError(
                f"本地用户 {LOCAL_USER_EMAIL} 建冲突却又查不到，数据库状态不一致"
            ) from None
        logger.info(f"🔑 本地用户已由并发请求建好，直接复用: id={existing.id}")
        return existing


def _verify_token(token: str, db: Session) -> User:
    """本地验证 JWT access token 并加载用户"""
    # 本地模式（桌面端本地后端，ENV=development）：单机场景，token 存在即信任，
    # 映射到本地镜像用户（首次自动创建）。不解析云端签名——
    # 本地后端无服务器密钥，且本地数据本机可访问，无需强鉴权。
    if ENV == "development":
        return ensure_local_user(db)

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

    本地形态（ENV=development）下**没有 token 也算本地用户**：桌面端单机单用户，
    没登录时稿子照样得能写。这与 `_verify_token` 是同一档信任（那边"token 存在即信任"），
    否则本地未登录会一条一条地 401 —— 作品接口修好了，大纲/世界书又各报一次。
    """
    authorization = request.headers.get("Authorization", "")
    # 剥 "Bearer " 的规则只写一处（`app/core/gateway.py`）：
    # 两处各写一遍迟早会漂成"一处认一处不认"（那前缀大小写并不敏感）。
    token = bearer_from_authorization(authorization)
    if not token:
        if ENV == "development":
            return ensure_local_user(db)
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
