"""
Opaque refresh token 服务：DB 存储（仅哈希）、rotation、reuse detection

- 明文只返回给客户端，服务端存 SHA256 哈希
- 每次刷新轮换：旧 token 标记 revoked + replaced_by_id
- 已轮换的旧 token 再次使用 → 判定泄露，吊销该用户全部 refresh token
"""
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.core.settings import REFRESH_TOKEN_EXPIRE_DAYS
from app.models import RefreshToken, User


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_refresh_token(db: Session, user: User, device_name: str = "") -> str:
    """签发新的 refresh token，返回明文（DB 只存哈希）"""
    raw = secrets.token_urlsafe(48)
    token = RefreshToken(
        user_id=user.id,
        token_hash=_hash(raw),
        device_name=device_name,
        expires_at=datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(token)
    db.commit()
    return raw


def rotate_refresh_token(
    db: Session, raw: str, new_device_name: str = ""
) -> Optional[Tuple[User, str]]:
    """验证并轮换 refresh token。

    返回 (user, 新 refresh token)；无效/过期/复用返回 None。
    检测到已轮换 token 重复使用 → 吊销该用户全部 refresh token。
    """
    token = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash(raw)).first()
    now = datetime.utcnow()
    if token is None or token.revoked_at is not None or token.expires_at < now:
        return None

    # reuse detection：被轮换的旧 token 再次出现 → 可能泄露，吊销全家
    if token.replaced_by_id is not None:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == token.user_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now})
        db.commit()
        return None

    user = db.get(User, token.user_id)
    if user is None:
        return None

    # 轮换：签发新 token，旧 token 标记 replaced_by_id（不设 revoked，
    # 保留可检测状态——再次使用即触发上面的 reuse detection）
    new_raw = secrets.token_urlsafe(48)
    new_token = RefreshToken(
        user_id=user.id,
        token_hash=_hash(new_raw),
        device_name=new_device_name or token.device_name,
        expires_at=datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(new_token)
    db.flush()
    token.replaced_by_id = new_token.id
    db.commit()
    return user, new_raw


def revoke_refresh_token(db: Session, raw: str) -> None:
    """登出：吊销指定 refresh token"""
    db.query(RefreshToken).filter(
        RefreshToken.token_hash == _hash(raw),
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": datetime.utcnow()})
    db.commit()
