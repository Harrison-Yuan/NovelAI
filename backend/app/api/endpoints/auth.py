"""
认证端点（自建标准 JWT 认证，替代 Casdoor / auth-service）

- 注册 / 登录：签发短期 access token + 长期 refresh token
- 刷新：refresh token rotation + reuse detection
- 登出：吊销 refresh token
- 设备授权：RFC 8628 Device Authorization Grant（网页登录 → 桌面应用授权）
- 验证：本地 JWT 验签（deps.get_current_user），零远程调用
"""
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import DeviceAuthSession, User
from app.schemas.base import ApiResponse
from app.services.auth import (
    create_access_token,
    hash_password,
    issue_refresh_token,
    rotate_refresh_token,
    revoke_refresh_token,
    verify_password,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()
# 设备授权网页（浏览器直接访问，无需 /api 前缀）
page_router = APIRouter()


# ==================== Request Models ====================

class RegisterRequest(BaseModel):
    email: str = Field(..., description="邮箱")
    password: str = Field(..., min_length=6, max_length=128, description="密码")
    name: str = Field("", max_length=64, description="昵称")


class LoginRequest(BaseModel):
    email: str = Field(..., description="邮箱")
    password: str = Field(..., description="密码")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="刷新令牌")


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., description="刷新令牌")


# ==================== 工具函数 ====================

def _auth_response(user: User, refresh_token: str, message: str) -> ApiResponse:
    """构造登录/刷新成功响应（只返回必要字段）"""
    return ApiResponse(
        success=True,
        message=message,
        data={
            "access_token": create_access_token(user),
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": 60 * 60,  # 与 access token 默认有效期一致（秒）
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "is_admin": user.is_admin,
            },
        },
    )


# ==================== 认证端点 ====================

@router.post("/register")
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    """注册新用户"""
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="邮箱格式不正确")

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="该邮箱已被注册")

    user = User(
        email=email,
        password=hash_password(body.password),
        name=body.name.strip() or email.split("@")[0],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info(f"✅ 新用户注册: {email}")

    refresh = issue_refresh_token(db, user)
    return _auth_response(user, refresh, "注册成功")


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    """邮箱密码登录，签发 token 对"""
    email = body.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    logger.info(f"✅ 用户登录: {email}")
    refresh = issue_refresh_token(db, user)
    return _auth_response(user, refresh, "登录成功")


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    """刷新 token（rotation：旧 refresh token 作废并换发新 token）"""
    result = rotate_refresh_token(db, body.refresh_token)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="刷新令牌无效或已过期，请重新登录",
        )
    user, new_refresh = result
    return _auth_response(user, new_refresh, "刷新成功")


@router.post("/logout")
def logout(body: LogoutRequest, db: Session = Depends(get_db)):
    """登出：吊销 refresh token"""
    revoke_refresh_token(db, body.refresh_token)
    return ApiResponse(success=True, message="已登出")


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    """当前用户信息"""
    return ApiResponse(
        success=True,
        data={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "is_admin": user.is_admin,
        },
    )


# ==================== 设备授权（RFC 8628）====================

# 用户码字母表：去掉易混淆的 0/O/1/I
_USER_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_DEVICE_TTL_SECONDS = 600  # 10 分钟
_MAX_ATTEMPTS = 5


def _generate_user_code() -> str:
    """生成 8 位用户码：XXXX-XXXX（大写字母数字，防混淆）"""
    return "-".join(
        "".join(secrets.choice(_USER_CODE_ALPHABET) for _ in range(4)) for _ in range(2)
    )


def _hash_device_code(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class DeviceTokenRequest(BaseModel):
    device_code: str = Field(..., description="设备码")


class DeviceAuthorizeRequest(BaseModel):
    user_code: str = Field(..., description="用户在网页看到的授权码")


@router.post("/device")
def create_device_session(db: Session = Depends(get_db)):
    """桌面端请求设备授权，返回 user_code 与 device_code"""
    device_code = secrets.token_urlsafe(32)
    session = DeviceAuthSession(
        device_code_hash=_hash_device_code(device_code),
        user_code=_generate_user_code(),
        status="pending",
        expires_at=datetime.utcnow() + timedelta(seconds=_DEVICE_TTL_SECONDS),
    )
    db.add(session)
    db.commit()
    return ApiResponse(
        success=True,
        data={
            "device_code": device_code,
            "user_code": session.user_code,
            "verification_uri": "/device",
            "expires_in": _DEVICE_TTL_SECONDS,
            "interval": 5,
        },
    )


@router.post("/device/token")
def poll_device_token(body: DeviceTokenRequest, db: Session = Depends(get_db)):
    """桌面端轮询授权状态；已授权则一次性换发 token"""
    session = (
        db.query(DeviceAuthSession)
        .filter(DeviceAuthSession.device_code_hash == _hash_device_code(body.device_code))
        .first()
    )
    if session is None or session.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="设备授权已过期，请重新发起")

    if session.status == "pending":
        return ApiResponse(success=True, data={"status": "pending"})

    if session.status == "authorized" and session.user_id:
        # 一次性：换发后标记 used，防止重放
        session.status = "used"
        db.commit()
        user = db.get(User, session.user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="授权用户不存在")
        refresh = issue_refresh_token(db, user)
        return _auth_response(user, refresh, "登录成功")

    if session.status == "used":
        raise HTTPException(status_code=410, detail="授权码已使用，请重新发起")

    raise HTTPException(status_code=400, detail="设备授权状态异常")


@router.post("/device/authorize")
def authorize_device(body: DeviceAuthorizeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """网页端：登录用户在浏览器确认授权（授权者 = 登录者）"""
    user_code = body.user_code.strip().upper()
    session = db.query(DeviceAuthSession).filter(DeviceAuthSession.user_code == user_code).first()
    if session is None:
        raise HTTPException(status_code=400, detail="授权码无效")
    if session.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="授权码已过期，请在桌面端重新发起")

    # 防暴力猜测
    session.attempts += 1
    if session.attempts > _MAX_ATTEMPTS:
        session.status = "denied"
        db.commit()
        raise HTTPException(status_code=400, detail="尝试次数过多，授权码已失效")

    if session.status != "pending":
        db.commit()
        raise HTTPException(status_code=400, detail="授权码已被处理")

    session.user_id = user.id
    session.status = "authorized"
    session.authorized_at = datetime.utcnow()
    db.commit()
    logger.info(f"✅ 设备授权成功: user={user.email}, user_code={user_code}")
    return ApiResponse(success=True, message="授权成功，请返回桌面应用")


# ==================== 设备授权网页（浏览器打开）====================

_DEVICE_PAGE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>桌面应用授权</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         background: #f5f7fa; display: flex; align-items: center; justify-content: center;
         min-height: 100vh; color: #1f2937; }
  .card { background: #fff; border-radius: 16px; padding: 40px; width: 400px; max-width: 92vw;
          box-shadow: 0 10px 30px rgba(0,0,0,.08); }
  h1 { font-size: 20px; font-weight: 600; margin-bottom: 8px; }
  .sub { color: #6b7280; font-size: 14px; margin-bottom: 24px; }
  .code { font-size: 28px; font-weight: 700; letter-spacing: 3px; text-align: center;
          background: #f3f4f6; border-radius: 10px; padding: 16px; margin: 16px 0 24px;
          font-variant-numeric: tabular-nums; }
  label { display: block; font-size: 13px; color: #374151; margin: 12px 0 6px; }
  input { width: 100%; padding: 10px 12px; border: 1px solid #d1d5db; border-radius: 8px;
          font-size: 14px; outline: none; }
  input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,.15); }
  button { width: 100%; margin-top: 20px; padding: 11px; background: #4f46e5; color: #fff;
           border: none; border-radius: 8px; font-size: 15px; font-weight: 500; cursor: pointer; }
  button:hover { background: #4338ca; }
  button:disabled { background: #a5b4fc; cursor: not-allowed; }
  .msg { margin-top: 16px; font-size: 14px; text-align: center; }
  .ok { color: #059669; }
  .err { color: #dc2626; }
  .hidden { display: none; }
</style>
</head>
<body>
<div class="card">
  <h1>授权桌面应用登录</h1>
  <p class="sub">请在桌面应用中确认此授权码，或直接完成登录以授权</p>
  <div class="code" id="userCode">------</div>

  <div id="loginForm">
    <label>邮箱</label>
    <input type="email" id="email" placeholder="you@example.com" autocomplete="username">
    <label>密码</label>
    <input type="password" id="password" placeholder="密码" autocomplete="current-password">
    <button id="confirmBtn" onclick="confirmAuth()">登录并授权</button>
  </div>

  <div class="msg hidden" id="msg"></div>
</div>

<script>
const params = new URLSearchParams(location.search);
const userCode = (params.get('user_code') || '').toUpperCase();
document.getElementById('userCode').textContent = userCode || '------';

async function confirmAuth() {
  const email = document.getElementById('email').value.trim();
  const password = document.getElementById('password').value;
  const btn = document.getElementById('confirmBtn');
  const msg = document.getElementById('msg');
  btn.disabled = true;
  msg.className = 'msg hidden';
  try {
    const loginRes = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const loginData = await loginRes.json();
    if (!loginData.success || !loginData.data) {
      throw new Error(loginData.message || '登录失败');
    }
    const authRes = await fetch('/api/auth/device/authorize', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + loginData.data.access_token,
      },
      body: JSON.stringify({ user_code: userCode }),
    });
    const authData = await authRes.json();
    if (!authData.success) {
      throw new Error(authData.message || authData.detail || '授权失败');
    }
    msg.textContent = authData.message || '授权成功，请返回桌面应用';
    msg.className = 'msg ok';
    document.getElementById('loginForm').className = 'hidden';
  } catch (e) {
    msg.textContent = e.message || '操作失败';
    msg.className = 'msg err';
  } finally {
    btn.disabled = false;
  }
}
</script>
</body>
</html>"""


@page_router.get("/device", response_class=HTMLResponse)
def device_page():
    """设备授权网页（浏览器打开 localhost:8888/device?user_code=XXXX-XXXX）"""
    return HTMLResponse(content=_DEVICE_PAGE_HTML)
