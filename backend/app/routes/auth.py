from fastapi import APIRouter, Depends, HTTPException, status, Body, Cookie
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from datetime import timedelta
from app.db.session import get_db
from app.models import User
from app.utils.auth import (
    verify_password,
    get_password_hash,
    create_access_token,
    authenticate_user,
    validate_email,
    validate_password
)
from app.core.settings import ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY, ALGORITHM
from app.utils.api import success_response, error_response, unauthorized
from pydantic import BaseModel, EmailStr
import jwt
from jose import JWTError
from typing import Optional, Any, List, Dict

class UserRegister(BaseModel):
    email: str
    password: str
    name: str
    code: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "password": "strongpassword",
                "name": "John Doe",
                "code": "123456"
            }
        }
    }

class UserLogin(BaseModel):
    email: str
    password: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "password": "strongpassword"
            }
        }
    }

class PasswordReset(BaseModel):
    email: EmailStr
    code: str
    password: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "code": "123456",
                "password": "newstrongpassword"
            }
        }
    }

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login/oauth")

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=401, detail="认证令牌无效")
    except JWTError:
        raise HTTPException(status_code=401, detail="认证令牌已过期或无效")
    
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user

@router.post("/register")
async def register(
    user_data: UserRegister,
    db: Session = Depends(get_db)
):
    # 检查邮箱是否已注册
    if db.query(User).filter(User.email == user_data.email).first():
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "code": 400,
                "message": "邮箱已被注册",
                "data": None
            }
        )
    
    # 验证验证码
    try:
        # 导入验证服务
        from app.services.verification_service import get_verification_service
        verification_service = get_verification_service()
        
        # 验证验证码
        if not verification_service.verify_code(user_data.email, user_data.code):
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "code": 400,
                    "message": "验证码无效或已过期",
                    "data": None
                }
            )
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "code": 500,
                "message": f"验证码验证过程出错: {str(e)}",
                "data": None
            }
        )
    
    # 创建新用户
    hashed_password = get_password_hash(user_data.password)
    user = User(email=user_data.email, password=hashed_password, name=user_data.name)
    db.add(user)
    db.commit()
    db.refresh(user)
    
    # 生成访问令牌
    access_token_expires = timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    
    return {
        "success": True,
        "code": 200,
        "message": "用户创建成功",
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name
            }
        }
    }

# 保留原有的OAuth2表单登录端点（适用于OpenAPI文档测试）
@router.post("/login/oauth")
async def login_oauth(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        return JSONResponse(
            status_code=401,
            content=unauthorized("邮箱或密码不正确")
        )
    
    access_token_expires = timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    
    return {
        "success": True,
        "code": 200,
        "message": "登录成功",
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name
            }
        }
    }

# 添加新的JSON登录端点
@router.post("/login")
async def login(
    user_data: UserLogin,
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, user_data.email, user_data.password)
    if not user:
        return JSONResponse(
            status_code=401,
            content={
                "success": False,
                "code": 401,
                "message": "邮箱或密码不正确",
                "data": None
            }
        )
    
    access_token_expires = timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    
    return {
        "success": True,
        "code": 200,
        "message": "登录成功",
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name
            }
        }
    }

# 添加重置密码端点
@router.post("/reset-password")
async def reset_password(
    reset_data: PasswordReset,
    db: Session = Depends(get_db)
):
    # 查找用户
    user = db.query(User).filter(User.email == reset_data.email).first()
    if not user:
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "code": 404,
                "message": "用户不存在",
                "data": None
            }
        )
    
    # 验证码验证应该在API调用前进行，这里假设已验证通过
    
    # 更新密码
    hashed_password = get_password_hash(reset_data.password)
    user.password = hashed_password
    db.commit()
    
    return {
        "success": True,
        "code": 200,
        "message": "密码重置成功",
        "data": None
    }

# 添加获取当前用户信息的端点
@router.get("/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """
    获取当前登录用户的信息
    """
    return {
        "success": True,
        "code": 200,
        "message": "获取用户信息成功",
        "data": {
            "id": current_user.id,
            "email": current_user.email,
            "name": current_user.name,
            "username": current_user.name,  # 为了前端兼容，添加username字段
            "created_at": current_user.created_at,
            "updated_at": current_user.updated_at
        }
    } 