"""`wechat_bound`：这个账号绑过微信没有 —— 决定界面上还要不要出现「绑定微信」。

三个方向都钉住：
· 微信扫码新建的账号（伪邮箱 `wx_<openid>@wechat.local`）⇒ True；
· 普通邮箱账号后来扫码绑定过微信 ⇒ 也是 True（只看邮箱会把这一类读成「没绑定」）；
· 没绑过 / 绑的是别的平台 ⇒ False。
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.endpoints.auth import _user_payload
from app.models import Base, User, UserOAuthBinding
from app.services.auth import has_wechat_binding


@pytest.fixture
def db():
    """独立内存库（不碰 SessionLocal 指向的那份）"""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _user(db, email: str, name: str = "某人") -> User:
    user = User(email=email, password="x", name=name)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _bind(db, user: User, provider: str = "wechat") -> None:
    db.add(
        UserOAuthBinding(
            user_id=user.id,
            provider=provider,
            provider_user_id=f"openid-{provider}-{user.id}",
        )
    )
    db.commit()


def test_unbound_account_is_false(db):
    user = _user(db, "plain@example.com")
    assert has_wechat_binding(db, user.id) is False
    assert _user_payload(db, user)["wechat_bound"] is False


def test_wechat_scan_account_is_true(db):
    user = _user(db, "wx_openid123@wechat.local", "微信用户")
    _bind(db, user)
    assert _user_payload(db, user)["wechat_bound"] is True


def test_email_account_bound_later_is_also_true(db):
    """先用邮箱登录、后来扫码绑定微信：邮箱看不出痕迹，判据必须看绑定表。"""
    user = _user(db, "plain@example.com")
    _bind(db, user)
    assert _user_payload(db, user)["wechat_bound"] is True


def test_other_provider_does_not_count(db):
    user = _user(db, "plain@example.com")
    _bind(db, user, provider="qq")
    assert has_wechat_binding(db, user.id) is False


def test_payload_keeps_the_existing_fields(db):
    """加一格不许把别的用户字段顺手改掉（登录/刷新/设备授权共用这一份形状）。"""
    user = _user(db, "plain@example.com", "作者甲")
    payload = _user_payload(db, user)
    assert payload["id"] == user.id
    assert payload["email"] == "plain@example.com"
    assert payload["name"] == "作者甲"
    assert payload["is_admin"] == user.is_admin
