"""
认证端点（自建标准 JWT 认证，替代 Casdoor / auth-service）

- 注册 / 登录：签发短期 access token + 长期 refresh token
- 刷新：refresh token rotation + reuse detection
- 登出：吊销 refresh token
- 验证：本地 JWT 验签（deps.get_current_user），零远程调用
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import User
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
