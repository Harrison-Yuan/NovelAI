from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, EmailStr
from typing import Any, Dict, Optional, List
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.verification_service import get_verification_service
from app.services.email_service import get_email_service
from app.models import User
from app.utils.auth import get_password_hash, verify_password
from app.api.deps import get_db, get_current_user, get_optional_current_user

logger = get_logger(__name__)
router = APIRouter()

# 依赖函数：从请求中获取JSON请求体
async def get_request_body(request: Request) -> Dict:
    """
    从请求中获取JSON请求体。
    如果请求体无法解析，则返回空字典。
    """
    try:
        # 尝试从state获取解析好的JSON
        if hasattr(request.state, 'json_body'):
            return request.state.json_body
        
        # 如果中间件未能解析，则自己解析请求体
        body = await request.json()
        return body
    except Exception as e:
        logger.error(f"获取请求体失败: {str(e)}")
        return {}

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

class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com"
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
async def request_email_verification(request: EmailVerificationRequest, db: Session = Depends(get_db)) -> Any:
    """
    请求发送邮箱验证码
    """
    try:
        logger.info(f"收到验证码请求: {request.email}")
        # 新增：校验邮箱是否已注册
        from app.models import User
        if db.query(User).filter(User.email == request.email).first():
            logger.warning(f"邮箱已注册: {request.email}")
            return ErrorResponse(
                success=False,
                message="该邮箱已注册，请使用其他邮箱或直接登录",
                code=400
            )
        verification_service = get_verification_service()
        verification_code = verification_service.generate_code(request.email)
        logger.info(f"已生成验证码: {request.email}, 验证码长度: {len(verification_code)}")
        
        # 发送验证码邮件
        email_service = get_email_service()
        logger.info(f"准备发送邮件到: {request.email}")
        success = await email_service.send_verification_email(request.email, verification_code)
        
        if not success:
            logger.error(f"邮件发送失败: {request.email}")
            error_response = ErrorResponse(
                success=False,
                message="邮件发送失败，请稍后重试",
                code=500
            )
            logger.info(f"返回错误响应: {error_response}")
            return error_response
        
        logger.info(f"验证码发送成功: {request.email}")
        success_response = ApiResponse(
            success=True,
            message="验证码已发送，请查收邮件",
            data={"email": request.email}
        )
        logger.info(f"返回成功响应: {success_response}")
        return success_response
    except Exception as e:
        logger.error(f"发送验证码过程中出错: {str(e)}", exc_info=True)
        error_response = ErrorResponse(
            message=f"发送验证码失败: {str(e)}",
            code=500
        )
        logger.info(f"返回异常响应: {error_response}")
        return error_response

@router.post("/forgot-password", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)) -> Any:
    """
    忘记密码 - 发送重置密码验证码
    """
    try:
        logger.info(f"收到忘记密码请求: {request.email}")
        
        # 检查用户是否存在
        user = db.query(User).filter(User.email == request.email).first()
        if not user:
            logger.warning(f"忘记密码失败，用户不存在: {request.email}")
            return ErrorResponse(
                message="该邮箱未注册，请先注册账户",
                code=404
            )
        
        # 生成验证码
        verification_service = get_verification_service()
        verification_code = verification_service.generate_code(request.email)
        logger.info(f"已生成重置密码验证码: {request.email}, 验证码长度: {len(verification_code)}")
        
        # 发送重置密码邮件
        email_service = get_email_service()
        logger.info(f"准备发送重置密码邮件到: {request.email}")
        success = await email_service.send_reset_password_email(request.email, verification_code)
        
        if not success:
            logger.error(f"重置密码邮件发送失败: {request.email}")
            return ErrorResponse(
                message="邮件发送失败，请稍后重试",
                code=500
            )
        
        logger.info(f"重置密码验证码发送成功: {request.email}")
        return ApiResponse(
            success=True,
            message="重置密码验证码已发送，请查收邮件",
            data={"email": request.email}
        )
    except Exception as e:
        logger.error(f"忘记密码过程中出错: {str(e)}")
        return ErrorResponse(
            message=f"发送重置密码验证码失败: {str(e)}",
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
async def register_user(body: Dict = Depends(get_request_body), db: Session = Depends(get_db)) -> Any:
    """
    注册新用户
    """
    try:
        # 解析请求参数
        email = body.get("email")
        code = body.get("code")
        password = body.get("password")
        name = body.get("name")
        
        logger.info(f"收到注册请求，参数: email={bool(email)}, code={bool(code)}, password={bool(password)}, name={bool(name)}")
        
        # 检查必要参数
        if not all([email, code, password, name]):
            logger.warning("注册失败，缺少必要参数")
            return ErrorResponse(
                message="请提供邮箱、验证码、密码和用户名",
                code=400
            )
            
        logger.info(f"收到注册请求: {email}")
        verification_service = get_verification_service()
        
        # 验证验证码
        if not verification_service.verify_code(email, code):
            logger.warning(f"注册失败，验证码无效: {email}")
            return ErrorResponse(
                message="验证码无效或已过期",
                code=400
            )
        
        # 检查邮箱是否已注册
        if db.query(User).filter(User.email == email).first():
            logger.warning(f"注册失败，邮箱已存在: {email}")
            return ErrorResponse(
                message="该邮箱已注册",
                code=400
            )
        
        # 验证密码
        try:
            if not password:
                logger.warning(f"注册失败，密码为空: {email}")
                return ErrorResponse(
                    message="密码不能为空",
                    code=400
                )
            
            password_bytes = password.encode('utf-8')
            password_length = len(password_bytes)
            
            if password_length > 1000:
                logger.warning(f"注册失败，密码过长: {email}, 长度: {password_length} 字节")
                return ErrorResponse(
                    message="密码过长，请输入不超过 1000 字节的密码",
                    code=400
                )
            
            logger.debug(f"密码验证通过: {email}, 长度: {password_length} 字节")
        except Exception as e:
            logger.error(f"密码验证异常: {email}, {str(e)}")
            return ErrorResponse(
                message="密码验证失败",
                code=400
            )
        
        # 创建新用户
        try:
            hashed_password = get_password_hash(password)
        except ValueError as e:
            logger.warning(f"注册失败，密码处理错误: {email}, {str(e)}")
            return ErrorResponse(
                message=str(e),
                code=400
            )
        except Exception as e:
            logger.error(f"注册失败，未知错误: {email}, {str(e)}")
            return ErrorResponse(
                message="密码处理失败，请重试",
                code=500
            )
        
        new_user = User(
            email=email,
            password=hashed_password,
            name=name
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        
        # 生成访问令牌
        from app.core.security import create_access_token
        from datetime import timedelta
        from app.core.settings import ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
        
        # 使用类型安全的配置值
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        
        # 创建访问令牌
        access_token = create_access_token(
            data={"sub": str(new_user.id)}, expires_delta=access_token_expires
        )
        
        # 创建刷新令牌
        refresh_token = create_access_token(
            data={"sub": str(new_user.id), "refresh": True}, 
            expires_delta=refresh_token_expires
        )
        
        logger.info(f"用户注册成功: {email}")
        return ApiResponse(
            success=True,
            message="注册成功",
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # 转换为秒
                "refresh_token": refresh_token,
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
async def login_user(body: Dict = Depends(get_request_body), db: Session = Depends(get_db)) -> Any:
    """
    用户登录
    """
    try:
        # 解析请求参数
        email = body.get("email")
        password = body.get("password")
        
        logger.info(f"收到登录请求，参数: email={bool(email)}, password={bool(password)}")
        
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
        logger.error(f"用户登录过程中出错: {str(e)}", exc_info=True)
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