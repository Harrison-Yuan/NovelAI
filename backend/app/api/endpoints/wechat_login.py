"""
微信开放平台扫码登录端点（标准 OAuth 流程）

流程（前端保持在本页，不整页跳转）：
1. POST /qrcode                 → 后端创建登录会话，返回微信授权二维码 URL
2. 用户用微信"扫一扫"扫描二维码并确认授权
3. 微信携带 code & state 回调   GET /callback → 后端换取 access_token/openid，
                                查询/创建本地用户并将会话标记为 confirmed
4. 前端轮询                     GET /status/{session_id} → 已确认则返回 token 完成登录

安全要点：
- state 即会话标识，回调时校验存在且未过期（防 CSRF）
- code 一次性使用，由微信侧保证；openid 作为第三方唯一标识
- 回调只记录日志，不向前端泄露 code/openid 等敏感信息
"""
import secrets
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.core.logging_config import get_logger
from app.core.settings import WECHAT_APP_ID, WECHAT_APP_SECRET
from app.models import User, UserOAuthBinding, WechatLoginSession
from app.schemas.base import ApiResponse
from app.services.auth import create_access_token, hash_password, issue_refresh_token

logger = get_logger(__name__)

router = APIRouter()

# 微信开放平台接口
_QR_CONNECT_URL = "https://open.weixin.qq.com/connect/qrconnect"  # 二维码授权页
_TOKEN_URL = "https://api.weixin.qq.com/sns/oauth2/access_token"   # code 换 token
_USERINFO_URL = "https://api.weixin.qq.com/sns/userinfo"           # 获取用户信息

_SESSION_TTL_SECONDS = 300  # 二维码有效期 5 分钟
_ACCESS_TOKEN_EXPIRE_SECONDS = 60 * 60

# 微信常见错误码 → 用户可读提示（详细日志留服务端）
_WECHAT_ERROR_MESSAGES = {
    40029: "授权码无效或已过期",
    40163: "授权码已被使用",
    40125: "AppSecret 配置错误",
    41008: "缺少授权码",
    40030: "刷新令牌无效",
}


def _wechat_error_message(data: dict) -> str:
    """将微信返回的错误码映射为用户可读信息"""
    errcode = data.get("errcode")
    if errcode in _WECHAT_ERROR_MESSAGES:
        return _WECHAT_ERROR_MESSAGES[errcode]
    return f"微信服务返回错误（errcode={errcode}）"


def _redirect_uri(request: Request) -> str:
    """回调地址：按外部访问地址自动推导（兼容 Nginx 等反代的转发头）"""
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    return f"{scheme}://{host}/api/auth/wechat/callback"


def _find_or_create_user(db: Session, openid: str, nickname: str) -> User:
    """根据微信 openid 查找本地用户，不存在则创建（含第三方绑定）"""
    binding = (
        db.query(UserOAuthBinding)
        .filter(
            UserOAuthBinding.provider == "wechat",
            UserOAuthBinding.provider_user_id == openid,
        )
        .first()
    )
    if binding:
        user = db.get(User, binding.user_id)
        if user is not None:
            # 微信昵称有变化时顺带更新
            if nickname and user.name != nickname:
                user.name = nickname[:255]
                db.commit()
            return user

    # 微信用户没有邮箱，用 openid 生成唯一伪邮箱
    email = f"wx_{openid}@wechat.local"
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            email=email,
            password=hash_password(secrets.token_urlsafe(32)),  # 随机密码，仅用于第三方登录
            name=(nickname or "微信用户")[:255],
        )
        db.add(user)
        db.flush()

    db.add(
        UserOAuthBinding(
            user_id=user.id,
            provider="wechat",
            provider_user_id=openid,
            provider_username=(nickname or "")[:255],
        )
    )
    db.commit()
    return user


@router.post("/qrcode")
def create_qrcode(request: Request, db: Session = Depends(get_db)):
    """创建微信扫码登录会话，返回授权二维码 URL"""
    if not WECHAT_APP_ID or not WECHAT_APP_SECRET:
        raise HTTPException(
            status_code=400,
            detail="微信登录未配置，请设置 AINOVEL_WECHAT_APP_ID / AINOVEL_WECHAT_APP_SECRET",
        )
    return _create_wechat_session(request, db, mode="login")


@router.post("/bind/qrcode")
def create_bind_qrcode(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """已登录用户创建微信绑定会话（扫码后将 openid 绑定到当前账号）"""
    if not WECHAT_APP_ID or not WECHAT_APP_SECRET:
        raise HTTPException(
            status_code=400,
            detail="微信登录未配置，请设置 AINOVEL_WECHAT_APP_ID / AINOVEL_WECHAT_APP_SECRET",
        )
    # 已绑定微信则拒绝重复绑定
    existing = (
        db.query(UserOAuthBinding)
        .filter(
            UserOAuthBinding.provider == "wechat",
            UserOAuthBinding.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="该账号已绑定微信，请先解绑")
    return _create_wechat_session(request, db, mode="bind", user_id=current_user.id)


def _create_wechat_session(
    request: Request, db: Session, mode: str, user_id: Optional[int] = None
) -> ApiResponse:
    """创建微信扫码会话（登录或绑定），返回二维码 URL"""
    state = secrets.token_urlsafe(24)
    session = WechatLoginSession(
        state=state,
        mode=mode,
        user_id=user_id,
        status="pending",
        expires_at=datetime.utcnow() + timedelta(seconds=_SESSION_TTL_SECONDS),
    )
    db.add(session)
    db.commit()

    qr_url = (
        f"{_QR_CONNECT_URL}?"
        + urlencode(
            {
                "appid": WECHAT_APP_ID,
                "redirect_uri": _redirect_uri(request),
                "response_type": "code",
                "scope": "snsapi_login",
                "state": state,
            }
        )
        + "#wechat_redirect"
    )
    logger.info(f"🔐 创建微信{mode}会话: {state[:8]}...")

    return ApiResponse(
        success=True,
        message="获取二维码成功",
        data={
            "session_id": state,
            "appid": WECHAT_APP_ID,
            "redirect_uri": _redirect_uri(request),
            "qr_code_url": qr_url,
            "expires_in": _SESSION_TTL_SECONDS,
        },
    )


@router.get("/callback", response_class=HTMLResponse)
async def wechat_callback(
    code: str = Query("", description="微信授权码"),
    state: str = Query("", description="会话状态（创建二维码时生成）"),
    db: Session = Depends(get_db),
):
    """微信扫码后的回调：校验会话、换取 openid、查/建用户"""
    login_session = (
        db.query(WechatLoginSession).filter(WechatLoginSession.state == state).first()
    )

    def _page(title: str, message: str, ok: bool = True) -> HTMLResponse:
        color = "#059669" if ok else "#dc2626"
        return HTMLResponse(
            content=f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title><style>
body {{ font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
  background: #f5f7fa; display: flex; align-items: center; justify-content: center;
  min-height: 100vh; margin: 0; }}
.card {{ background: #fff; border-radius: 16px; padding: 40px; width: 340px; max-width: 90vw;
  text-align: center; box-shadow: 0 10px 30px rgba(0,0,0,.08); }}
.icon {{ font-size: 52px; }}
h1 {{ font-size: 18px; margin: 16px 0 8px; color: #1f2937; }}
p {{ font-size: 14px; color: #6b7280; margin: 0; line-height: 1.6; }}
</style></head>
<body><div class="card">
  <div class="icon">{'✅' if ok else '❌'}</div>
  <h1 style="color:{color}">{title}</h1><p>{message}</p>
</div></body></html>""",
            status_code=200 if ok else 400,
        )

    if not code:
        return _page("授权失败", "未获取到微信授权码", ok=False)
    if login_session is None:
        logger.warning(f"⚠️ 微信回调 state 无效: {state[:16]}...")
        return _page("授权失败", "会话无效，请重新发起登录", ok=False)
    if login_session.expires_at < datetime.utcnow():
        login_session.status = "expired"
        db.commit()
        return _page("授权失败", "二维码已过期，请重新发起登录", ok=False)
    if login_session.status in ("confirmed", "used"):
        action = "绑定" if login_session.mode == "bind" else "登录"
        return _page(f"{action}成功", f"已完成{action}，请返回应用继续操作")

    # code 换取 access_token + openid
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_resp = await client.get(
                _TOKEN_URL,
                params={
                    "appid": WECHAT_APP_ID,
                    "secret": WECHAT_APP_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                },
            )
            token_data = token_resp.json()
            if token_data.get("errcode"):
                logger.error(
                    f"❌ 微信 code 换 token 失败: errcode={token_data.get('errcode')} "
                    f"errmsg={token_data.get('errmsg')}"
                )
                return _page("授权失败", _wechat_error_message(token_data), ok=False)

            openid = token_data.get("openid", "")
            if not openid:
                return _page("授权失败", "未获取到微信 openid", ok=False)

            # 获取用户信息（昵称）
            nickname = "微信用户"
            try:
                userinfo_resp = await client.get(
                    _USERINFO_URL,
                    params={
                        "access_token": token_data.get("access_token", ""),
                        "openid": openid,
                        "lang": "zh_CN",
                    },
                )
                userinfo = userinfo_resp.json()
                if userinfo.get("nickname"):
                    nickname = userinfo["nickname"]
            except Exception as e:
                logger.warning(f"获取微信用户信息失败: {e}")
    except httpx.RequestError as e:
        logger.error(f"连接微信服务失败: {e}")
        return _page("授权失败", "微信服务暂时不可用，请稍后重试", ok=False)

    # bind 模式：将 openid 绑定到会话预填的目标用户（需校验 openid 未被其他账号占用）
    if login_session.mode == "bind":
        if not login_session.user_id:
            login_session.status = "expired"
            db.commit()
            return _page("绑定失败", "绑定会话无效，请重新发起绑定", ok=False)
        target_user = db.get(User, login_session.user_id)
        if target_user is None:
            login_session.status = "expired"
            db.commit()
            return _page("绑定失败", "目标账号不存在，请重新登录后绑定", ok=False)

        # openid 已被其他账号绑定 → 拒绝（避免账号混淆）
        occupied = (
            db.query(UserOAuthBinding)
            .filter(
                UserOAuthBinding.provider == "wechat",
                UserOAuthBinding.provider_user_id == openid,
            )
            .first()
        )
        if occupied and occupied.user_id != target_user.id:
            return _page("绑定失败", "该微信已被其他账号绑定，请先解绑后再操作", ok=False)
        if occupied is None:
            db.add(
                UserOAuthBinding(
                    user_id=target_user.id,
                    provider="wechat",
                    provider_user_id=openid,
                    provider_username=(nickname or "")[:255],
                )
            )
        login_session.status = "confirmed"
        db.commit()
        logger.info(f"✅ 微信绑定成功: user={target_user.email}, openid={openid[:12]}...")
        return _page("绑定成功", "微信已绑定到当前账号，以后可直接扫码登录")

    # login 模式：查/建用户并标记会话已确认
    user = _find_or_create_user(db, openid, nickname)
    login_session.user_id = user.id
    login_session.status = "confirmed"
    db.commit()
    logger.info(f"✅ 微信扫码登录成功: user={user.email}, openid={openid[:12]}...")

    return _page("登录成功", "授权成功，请返回应用继续操作")


@router.get("/status/{session_id}")
def get_login_status(session_id: str, db: Session = Depends(get_db)):
    """前端轮询登录状态；已确认则签发 token（一次性换发）"""
    login_session = (
        db.query(WechatLoginSession).filter(WechatLoginSession.state == session_id).first()
    )
    if login_session is None or login_session.expires_at < datetime.utcnow():
        return ApiResponse(success=True, data={"status": "expired"})

    if login_session.status == "pending":
        return ApiResponse(success=True, data={"status": "pending"})

    # bind 模式：绑定成功即返回（不发 token——用户本就已登录，仅确认绑定结果）
    if login_session.mode == "bind":
        if login_session.status in ("confirmed", "used") and login_session.user_id:
            login_session.status = "used"
            db.commit()
            return ApiResponse(success=True, message="绑定成功", data={"status": "success"})
        return ApiResponse(success=True, data={"status": "expired"})

    if login_session.status in ("confirmed", "used") and login_session.user_id:
        user = db.get(User, login_session.user_id)
        if user is None:
            return ApiResponse(success=True, data={"status": "expired"})
        # 换发后标记 used；重复轮询（如响应丢失）可重新签发直到会话过期
        login_session.status = "used"
        db.commit()
        refresh = issue_refresh_token(db, user)
        return ApiResponse(
            success=True,
            message="登录成功",
            data={
                "status": "success",
                "access_token": create_access_token(user),
                "refresh_token": refresh,
                "token_type": "bearer",
                "expires_in": _ACCESS_TOKEN_EXPIRE_SECONDS,
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "is_admin": user.is_admin,
                    # 扫码登录走到这里时，这一条 openid 的绑定必然已经存在
                    # （`_find_or_create_user` 只返回查到的或刚建的绑定用户）。
                    # 界面上的「绑定微信」入口靠这一格消失。
                    "wechat_bound": True,
                },
            },
        )

    return ApiResponse(success=True, data={"status": "expired"})
