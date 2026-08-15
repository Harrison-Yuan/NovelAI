"""
认证安全模块：密码哈希 + JWT access token 签发/验证

- 密码：argon2id（passlib，与历史 auth-service 格式兼容）
- access token：HS256 JWT，短期，本地验证，零远程调用
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import jwt, JWTError
from passlib.context import CryptContext

from app.core.settings import SECRET_KEY, ACCESS_TOKEN_EXPIRE_MINUTES

# 自建认证固定使用 HS256（对称密钥本地签发/验证，不依赖外部公钥）
_ALGORITHM = "HS256"

# 密码哈希上下文（argon2id，与历史 auth-service 兼容）
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(password: str) -> str:
    """生成密码哈希"""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """验证密码；哈希格式不兼容（如旧 SHA1）时返回 False"""
    try:
        return pwd_context.verify(plain, hashed)
    except Exception:
        return False


def create_access_token(user, expires_minutes: Optional[int] = None) -> str:
    """签发短期 JWT access token（HS256，本地验证）"""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """本地验证并解码 access token；无效/过期抛 JWTError"""
    return jwt.decode(token, SECRET_KEY, algorithms=[_ALGORITHM])
