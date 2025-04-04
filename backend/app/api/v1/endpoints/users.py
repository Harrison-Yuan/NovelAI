from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from typing import Any, Dict, Optional, List
import logging
from app.services.verification_service import get_verification_service
from app.services.email_service import get_email_service
from datetime import datetime
from app.database import get_db
from sqlalchemy.orm import Session
from app.models import User
from app.utils.auth import get_password_hash, verify_password
from app.api.deps import get_current_user, get_optional_current_user

# 配置日志
logger = logging.getLogger(__name__)
router = APIRouter()

class ApiResponse(BaseModel):
    """标准API响应格式"""
    success: bool
    message: str
    data: Dict = {}
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "操作成功",
                "data": {}
            }
        }
    }

class ErrorResponse(BaseModel):
    """标准错误响应格式"""
    success: bool = False
    message: str
    errors: Dict = {}
    code: int = 400
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": False,
                "message": "操作失败",
                "errors": {},
                "code": 400
            }
        }
    }

class EmailVerificationRequest(BaseModel):
    email: EmailStr
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com"
            }
        }
    }

class EmailVerificationCode(BaseModel):
    email: EmailStr
    code: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "code": "123456"
            }
        }
    }

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str
    password: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "code": "123456",
                "password": "newpassword"
            }
        }
    }

@router.post("/verify-email", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def request_email_verification(request: EmailVerificationRequest) -> Any:
    """
    请求发送邮箱验证码
    """
    try:
        logger.info(f"收到验证码请求: {request.email}")
        verification_service = get_verification_service()
        verification_code = verification_service.generate_code(request.email)
        
        # 发送验证码邮件
        email_service = get_email_service()
        success = await email_service.send_verification_email(request.email, verification_code)
        
        if not success:
            logger.error(f"邮件发送失败: {request.email}")
            return ErrorResponse(
                success=False,
                message="邮件发送失败，请稍后重试",
                code=500
            )
        
        logger.info(f"验证码发送成功: {request.email}")
        return ApiResponse(
            success=True,
            message="验证码已发送，请查收邮件",
            data={"email": request.email}
        )
    except Exception as e:
        logger.error(f"发送验证码过程中出错: {str(e)}")
        return ErrorResponse(
            message=f"发送验证码失败: {str(e)}",
            code=500
        )

@router.post("/verify-code", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def verify_email_code(verification: EmailVerificationCode) -> Any:
    """
    验证邮箱验证码
    """
    try:
        logger.info(f"收到验证码验证请求: {verification.email}")
        verification_service = get_verification_service()
        
        if verification_service.verify_code(verification.email, verification.code):
            logger.info(f"验证码验证成功: {verification.email}")
            return ApiResponse(
                success=True,
                message="验证成功",
                data={"email": verification.email}
            )
        else:
            logger.warning(f"验证码验证失败: {verification.email}")
            return ErrorResponse(
                message="验证码无效或已过期",
                code=400
            )
    except Exception as e:
        logger.error(f"验证码验证过程中出错: {str(e)}")
        return ErrorResponse(
            message=f"验证失败: {str(e)}",
            code=500
        )

@router.post("/reset-password", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)) -> Any:
    """
    重置用户密码
    """
    try:
        logger.info(f"收到密码重置请求: {request.email}")
        
        # 验证验证码
        verification_service = get_verification_service()
        if not verification_service.verify_code(request.email, request.code):
            logger.warning(f"密码重置失败，验证码无效: {request.email}")
            return ErrorResponse(
                message="验证码无效或已过期",
                code=400
            )
        
        # 查找用户
        user = db.query(User).filter(User.email == request.email).first()
        if not user:
            logger.warning(f"密码重置失败，用户不存在: {request.email}")
            return ErrorResponse(
                message="用户不存在",
                code=404
            )
        
        # 更新密码
        hashed_password = get_password_hash(request.password)
        user.password = hashed_password
        db.commit()
        
        logger.info(f"用户密码重置成功: {request.email}")
        return ApiResponse(
            success=True,
            message="密码重置成功",
            data={"email": request.email}
        )
    except Exception as e:
        logger.error(f"密码重置过程中出错: {str(e)}")
        return ErrorResponse(
            message=f"密码重置失败: {str(e)}",
            code=500
        )

@router.post("/register", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
async def register_user(registration: EmailVerificationCode, password: str, name: str, db: Session = Depends(get_db)) -> Any:
    """
    注册新用户
    """
    try:
        logger.info(f"收到注册请求: {registration.email}")
        verification_service = get_verification_service()
        
        # 验证验证码
        if not verification_service.verify_code(registration.email, registration.code):
            logger.warning(f"注册失败，验证码无效: {registration.email}")
            return ErrorResponse(
                message="验证码无效或已过期",
                code=400
            )
        
        # 检查邮箱是否已注册
        if db.query(User).filter(User.email == registration.email).first():
            logger.warning(f"注册失败，邮箱已存在: {registration.email}")
            return ErrorResponse(
                message="该邮箱已注册",
                code=400
            )
        
        # 创建新用户
        hashed_password = get_password_hash(password)
        new_user = User(
            email=registration.email,
            password=hashed_password,
            name=name
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        
        # 生成访问令牌
        from app.core.security import create_access_token
        from datetime import timedelta
        from app.core.config import settings
        
        access_token_expires = timedelta(minutes=int(settings.ACCESS_TOKEN_EXPIRE_MINUTES))
        access_token = create_access_token(
            data={"sub": new_user.email}, expires_delta=access_token_expires
        )
        
        logger.info(f"用户注册成功: {registration.email}")
        return ApiResponse(
            success=True,
            message="注册成功",
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "user": {
                    "id": new_user.id,
                    "email": new_user.email,
                    "name": new_user.name
                }
            }
        )
    except Exception as e:
        logger.error(f"用户注册过程中出错: {str(e)}")
        return ErrorResponse(
            message=f"注册失败: {str(e)}",
            code=500
        )

@router.post("/login", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def login_user(credentials: Dict[str, str], db: Session = Depends(get_db)) -> Any:
    """
    用户登录
    """
    try:
        email = credentials.get("email")
        password = credentials.get("password")
        
        if not email or not password:
            logger.warning("登录失败: 缺少必要的登录凭证")
            return ErrorResponse(
                success=False,
                message="缺少邮箱或密码"
            )
        
        # 查找用户
        user = db.query(User).filter(User.email == email).first()
        if not user:
            logger.warning(f"登录失败: 用户不存在 {email}")
            return ErrorResponse(
                success=False,
                message="邮箱或密码错误"
            )
        
        # 验证密码
        if not verify_password(password, user.password):
            logger.warning(f"登录失败: 密码错误 {email}")
            return ErrorResponse(
                success=False,
                message="邮箱或密码错误"
            )
        
        # 生成访问令牌
        from app.core.security import create_access_token
        from datetime import timedelta
        from app.core.settings import ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
        
        # 使用类型安全的配置值
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        
        # 创建访问令牌
        access_token = create_access_token(
            data={"sub": str(user.id)}, expires_delta=access_token_expires
        )
        
        # 创建刷新令牌
        refresh_token = create_access_token(
            data={"sub": str(user.id), "refresh": True}, 
            expires_delta=refresh_token_expires
        )
        
        logger.info(f"用户登录成功: {email}")
        return ApiResponse(
            success=True,
            message="登录成功",
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # 转换为秒
                "refresh_token": refresh_token,
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name
                }
            }
        )
    except Exception as e:
        logger.error(f"用户登录过程中出错: {str(e)}")
        return ErrorResponse(
            success=False,
            message=f"登录失败: {str(e)}"
        )

@router.get("/test", response_model=ApiResponse)
async def test_endpoint() -> Any:
    """
    测试API是否可以正常访问
    """
    logger.info("API测试端点被访问")
    return ApiResponse(
        success=True,
        message="API测试成功",
        data={"timestamp": str(datetime.now())}
    )

@router.get("/me", response_model=ApiResponse)
def get_current_user_info(
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    获取当前登录用户信息
    """
    logger.info(f"获取用户信息: {current_user.email}")
    
    # 处理可能缺失的字段
    user_data = {
        "id": current_user.id,
        "email": current_user.email,
        "name": current_user.name,
        "is_active": getattr(current_user, "is_active", True),  # 提供默认值，避免字段不存在的情况
        "created_at": current_user.created_at,
        "updated_at": current_user.updated_at,
    }
    
    return ApiResponse(
        success=True,
        message="获取用户信息成功",
        data=user_data
    )

@router.post("/logout", response_model=ApiResponse)
def logout_user() -> dict:
    """
    用户登出
    
    客户端应当删除本地存储的令牌
    服务端无需处理，只返回成功响应
    """
    logger.info("用户登出")
    return ApiResponse(
        success=True,
        message="登出成功",
        data={}
    ) 