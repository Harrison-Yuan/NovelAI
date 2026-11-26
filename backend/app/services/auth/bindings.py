"""第三方账号绑定（目前只有微信）的查询。

「绑定微信」入口要不要出现，判据是**这个账号有没有微信绑定**，不是邮箱长什么样。
微信扫码新建的账号恰好用 `wx_<openid>@wechat.local` 当伪邮箱，但先用设备授权登录、
之后扫码绑定微信的账号邮箱是正常的 —— 只看邮箱会把「已绑定」读成「没绑定」，
再点一次只会收到后端那句「该账号已绑定微信，请先解绑」。
"""

from sqlalchemy.orm import Session

from app.models import UserOAuthBinding

WECHAT = "wechat"


def has_wechat_binding(db: Session, user_id: int) -> bool:
    """这个账号是否绑过微信。"""
    return (
        db.query(UserOAuthBinding)
        .filter(
            UserOAuthBinding.provider == WECHAT,
            UserOAuthBinding.user_id == user_id,
        )
        .first()
        is not None
    )
