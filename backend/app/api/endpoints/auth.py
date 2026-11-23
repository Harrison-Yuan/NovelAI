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
    has_wechat_binding,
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
    email: str = Field(..., description="邮箱（唯一账号标识）")
    password: str = Field(..., min_length=6, max_length=128, description="密码")
    name: Optional[str] = Field(None, max_length=64, description="昵称（可选，默认取邮箱前缀）")


class LoginRequest(BaseModel):
    email: str = Field(..., description="邮箱")
    password: str = Field(..., description="密码")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="刷新令牌")


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., description="刷新令牌")


# ==================== 工具函数 ====================

def _user_payload(db: Session, user: User) -> dict:
    """用户信息的唯一形状：登录 / 刷新 / 设备授权 / me 共用，免得某一格少一个字段。

    `wechat_bound` 决定界面上的「绑定微信」入口要不要出现 —— 微信扫码登录的用户
    本来就已绑定，不该再被要求绑一次。
    """
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "is_admin": user.is_admin,
        "wechat_bound": has_wechat_binding(db, user.id),
    }


def _auth_response(db: Session, user: User, refresh_token: str, message: str) -> ApiResponse:
    """构造登录/刷新成功响应（只返回必要字段）"""
    return ApiResponse(
        success=True,
        message=message,
        data={
            "access_token": create_access_token(user),
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": 60 * 60,  # 与 access token 默认有效期一致（秒）
            "user": _user_payload(db, user),
        },
    )


# ==================== 认证端点 ====================

@router.post("/register")
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    """注册新用户（邮箱为唯一账号，重复注册返回 400）"""
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="邮箱格式不正确")

    # 邮箱（账号）唯一性检查：重复注册直接拒绝
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="该邮箱已被注册，请直接登录")

    user = User(
        email=email,
        password=hash_password(body.password),
        name=(body.name or "").strip() or email.split("@")[0],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info(f"✅ 新用户注册: {email}")

    refresh = issue_refresh_token(db, user)
    return _auth_response(db, user, refresh, "注册成功")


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
    return _auth_response(db, user, refresh, "登录成功")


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
    return _auth_response(db, user, new_refresh, "刷新成功")


@router.post("/logout")
def logout(body: LogoutRequest, db: Session = Depends(get_db)):
    """登出：吊销 refresh token"""
    revoke_refresh_token(db, body.refresh_token)
    return ApiResponse(success=True, message="已登出")


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """当前用户信息"""
    return ApiResponse(success=True, data=_user_payload(db, user))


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
        return _auth_response(db, user, refresh, "登录成功")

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
  .sub { color: #6b7280; font-size: 14px; margin-bottom: 16px; }
  .code { font-size: 26px; font-weight: 700; letter-spacing: 3px; text-align: center;
          background: #f3f4f6; border-radius: 10px; padding: 14px; margin: 16px 0 20px;
          font-variant-numeric: tabular-nums; }
  label { display: block; font-size: 13px; color: #374151; margin: 12px 0 6px; }
  input { width: 100%; padding: 10px 12px; border: 1px solid #d1d5db; border-radius: 8px;
          font-size: 14px; outline: none; }
  input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,.15); }
  button { width: 100%; margin-top: 16px; padding: 11px; background: #4f46e5; color: #fff;
           border: none; border-radius: 8px; font-size: 15px; font-weight: 500; cursor: pointer; }
  button:hover { background: #4338ca; }
  button:disabled { background: #a5b4fc; cursor: not-allowed; }
  button.secondary { background: #fff; color: #4f46e5; border: 1px solid #d1d5db; }
  button.secondary:hover { background: #f5f5ff; }
  .msg { margin-top: 16px; font-size: 14px; text-align: center; }
  .ok { color: #059669; }
  .err { color: #dc2626; }
  .hidden { display: none; }
  .user { display: flex; align-items: center; gap: 10px; padding: 12px; border: 1px solid #e5e7eb;
          border-radius: 10px; margin-bottom: 16px; }
  .avatar { width: 36px; height: 36px; border-radius: 50%; background: linear-gradient(135deg,#6366f1,#a855f7);
            color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 600; }
  .tabs { display: flex; gap: 8px; margin-bottom: 4px; }
  .tab { flex: 1; padding: 8px; text-align: center; border-radius: 8px; font-size: 14px;
         cursor: pointer; color: #6b7280; background: #f9fafb; border: none; }
  .tab.active { background: #eef2ff; color: #4f46e5; font-weight: 500; }
</style>
</head>
<body>
<div class="card">
  <h1>授权桌面应用登录</h1>
  <p class="sub">确认后，桌面应用将自动完成登录</p>
  <div class="code" id="userCode">------</div>

  <!-- 已登录视图 -->
  <div id="loggedInView" class="hidden">
    <div class="user">
      <div class="avatar" id="avatar">?</div>
      <div>
        <div id="userName" style="font-weight:500"></div>
        <div id="userEmail" style="font-size:12px;color:#6b7280"></div>
      </div>
    </div>
    <button id="authorizeBtn" onclick="authorize()">确认授权</button>
    <button class="secondary" onclick="logout()">切换账号</button>
  </div>

  <!-- 未登录视图 -->
  <div id="loginView">
    <div class="tabs">
      <button class="tab active" id="tabLogin" onclick="switchForm('login')">登录</button>
      <button class="tab" id="tabRegister" onclick="switchForm('register')">注册</button>
    </div>

    <div id="loginForm">
      <label>邮箱</label>
      <input type="email" id="email" placeholder="you@example.com" autocomplete="username">
      <label>密码</label>
      <input type="password" id="password" placeholder="密码" autocomplete="current-password">
      <button id="submitBtn" onclick="confirmAuth()">登录并授权</button>
    </div>

    <div id="registerForm" class="hidden">
      <label>邮箱</label>
      <input type="email" id="regEmail" placeholder="you@example.com" autocomplete="username">
      <label>用户名</label>
      <input type="text" id="regName" placeholder="用户名">
      <label>密码</label>
      <input type="password" id="regPassword" placeholder="密码（至少 6 位）" autocomplete="new-password">
      <button id="submitBtn2" onclick="confirmRegister()">注册并授权</button>
    </div>
  </div>

  <!-- 成功视图 -->
  <div id="successView" class="hidden">
    <div style="font-size:48px;text-align:center;margin:12px 0">✅</div>
    <p style="text-align:center;color:#059669;font-weight:500">授权成功</p>
    <p class="sub" style="text-align:center">请返回桌面应用，登录将自动完成</p>
  </div>

  <div class="msg hidden" id="msg"></div>
</div>

<script>
const TOKEN_KEY = 'ainovel_web_token';
const params = new URLSearchParams(location.search);
const userCode = (params.get('user_code') || '').toUpperCase();
document.getElementById('userCode').textContent = userCode || '------';

const $ = id => document.getElementById(id);

function showMsg(text, isErr) {
  const msg = $('msg');
  msg.textContent = text;
  msg.className = 'msg ' + (isErr ? 'err' : 'ok');
  if (!isErr) setTimeout(() => msg.className = 'msg hidden', 3000);
}

function setLoading(on) {
  $('submitBtn').disabled = on;
  $('submitBtn2').disabled = on;
  $('authorizeBtn').disabled = on;
}

// ============ 登录态识别 ============
async function checkSession() {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) { $('loginView').className = ''; return; }
  try {
    const res = await fetch('/api/auth/me', { headers: { 'Authorization': 'Bearer ' + token } });
    const data = await res.json();
    if (data.success && data.data) {
      const u = data.data;
      $('userName').textContent = u.name || u.email;
      $('userEmail').textContent = u.email;
      $('avatar').textContent = (u.name || u.email || '?').charAt(0).toUpperCase();
      $('loginView').className = 'hidden';
      $('loggedInView').className = '';
      return;
    }
  } catch (e) {}
  localStorage.removeItem(TOKEN_KEY);
  $('loginView').className = '';
}

// ============ 登录 / 注册 ============
function switchForm(form) {
  $('tabLogin').className = 'tab' + (form === 'login' ? ' active' : '');
  $('tabRegister').className = 'tab' + (form === 'register' ? ' active' : '');
  $('loginForm').className = form === 'login' ? '' : 'hidden';
  $('registerForm').className = form === 'register' ? '' : 'hidden';
  $('msg').className = 'msg hidden';
}

async function confirmAuth() {
  const email = $('email').value.trim();
  const password = $('password').value;
  setLoading(true);
  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (!data.success || !data.data) throw new Error(data.message || '登录失败');
    localStorage.setItem(TOKEN_KEY, data.data.access_token);
    await doAuthorize(data.data.access_token);
  } catch (e) {
    showMsg(e.message || '登录失败', true);
  } finally {
    setLoading(false);
  }
}

async function confirmRegister() {
  const email = $('regEmail').value.trim();
  const name = $('regName').value.trim();
  const password = $('regPassword').value;
  setLoading(true);
  try {
    const res = await fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, name }),
    });
    const data = await res.json();
    if (!data.success || !data.data) throw new Error(data.message || '注册失败');
    localStorage.setItem(TOKEN_KEY, data.data.access_token);
    await doAuthorize(data.data.access_token);
  } catch (e) {
    showMsg(e.message || '注册失败', true);
  } finally {
    setLoading(false);
  }
}

// ============ 确认授权 ============
async function doAuthorize(token) {
  const res = await fetch('/api/auth/device/authorize', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer ' + token,
    },
    body: JSON.stringify({ user_code: userCode }),
  });
  const data = await res.json();
  if (!data.success) {
    throw new Error(data.message || data.detail || '授权失败');
  }
  $('loggedInView').className = 'hidden';
  $('loginView').className = 'hidden';
  $('successView').className = '';
}

async function authorize() {
  const token = localStorage.getItem(TOKEN_KEY);
  setLoading(true);
  try {
    await doAuthorize(token);
  } catch (e) {
    showMsg(e.message || '授权失败', true);
    setLoading(false);
  }
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  $('loggedInView').className = 'hidden';
  $('loginView').className = '';
  $('email').value = '';
  $('password').value = '';
}

checkSession();
</script>
</body>
</html>"""


@page_router.get("/device", response_class=HTMLResponse)
def device_page():
    """设备授权网页（浏览器打开 http://localhost:18888/device?user_code=XXXX-XXXX）"""
    return HTMLResponse(content=_DEVICE_PAGE_HTML)
