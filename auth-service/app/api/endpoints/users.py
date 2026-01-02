from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, EmailStr
from typing import Any, Dict, Optional, List
from datetime import datetime
from sqlalchemy.orm import Session
import uuid
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

from app.core.logging_config import get_logger
from app.services.verification_service import get_verification_service
from app.services.email_service import get_email_service
from app.models import User
from app.utils.auth import get_password_hash, verify_password
from app.api.deps import get_db, get_current_user, get_optional_current_user

logger = get_logger(__name__)
router = APIRouter()

# 初始化速率限制器（使用请求的 IP 地址作为 key）
limiter = Limiter(key_func=get_remote_address)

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
@limiter.limit("1/minute")  # 每分钟最多 1 次
async def request_email_verification(
    request: Request,  # slowapi 需要 Request 对象（必须在第一位）
    request_data: EmailVerificationRequest,
    db: Session = Depends(get_db)
) -> Any:
    """
    请求发送邮箱验证码
    """
    try:
        logger.info(f"收到验证码请求: {request_data.email}")
        # 新增：校验邮箱是否已注册
        from app.models import User
        if db.query(User).filter(User.email == request_data.email).first():
            logger.warning(f"邮箱已注册: {request_data.email}")
            return ErrorResponse(
                success=False,
                message="该邮箱已注册，请使用其他邮箱或直接登录",
                code=400
            )
        verification_service = get_verification_service()
        verification_code = verification_service.generate_code(request_data.email)
        logger.info(f"已生成验证码: {request_data.email}, 验证码长度: {len(verification_code)}")
        
        # 发送验证码邮件
        email_service = get_email_service()
        logger.info(f"准备发送邮件到: {request_data.email}")
        success = await email_service.send_verification_email(request_data.email, verification_code)
        
        if not success:
            logger.error(f"邮件发送失败: {request_data.email}")
            error_response = ErrorResponse(
                success=False,
                message="邮件发送失败，请稍后重试",
                code=500
            )
            logger.info(f"返回错误响应: {error_response}")
            return error_response
        
        logger.info(f"验证码发送成功: {request_data.email}")
        success_response = ApiResponse(
            success=True,
            message="验证码已发送，请查收邮件",
            data={"email": request_data.email}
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
@limiter.limit("1/minute")  # 每分钟最多 1 次
async def forgot_password(
    request: Request,  # slowapi 需要 Request 对象（必须在第一位）
    request_data: ForgotPasswordRequest,
    db: Session = Depends(get_db)
) -> Any:
    """
    忘记密码 - 发送重置密码验证码
    """
    try:
        logger.info(f"收到忘记密码请求: {request_data.email}")
        
        # 检查用户是否存在
        user = db.query(User).filter(User.email == request_data.email).first()
        if not user:
            logger.warning(f"忘记密码失败，用户不存在: {request_data.email}")
            return ErrorResponse(
                message="该邮箱未注册，请先注册账户",
                code=404
            )
        
        # 生成验证码
        verification_service = get_verification_service()
        verification_code = verification_service.generate_code(request_data.email)
        logger.info(f"已生成重置密码验证码: {request_data.email}, 验证码长度: {len(verification_code)}")
        
        # 发送重置密码邮件
        email_service = get_email_service()
        logger.info(f"准备发送重置密码邮件到: {request_data.email}")
        success = await email_service.send_reset_password_email(request_data.email, verification_code)
        
        if not success:
            logger.error(f"重置密码邮件发送失败: {request_data.email}")
            return ErrorResponse(
                message="邮件发送失败，请稍后重试",
                code=500
            )
        
        logger.info(f"重置密码验证码发送成功: {request_data.email}")
        return ApiResponse(
            success=True,
            message="重置密码验证码已发送，请查收邮件",
            data={"email": request_data.email}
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
@limiter.limit("3/hour")  # 每小时最多 3 次
async def register_user(
    request: Request,  # slowapi 需要 Request 对象（必须在第一位）
    body: Dict = Depends(get_request_body), 
    db: Session = Depends(get_db)
) -> Any:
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
@limiter.limit("5/minute")  # 每分钟最多 5 次
async def login_user(
    request: Request,  # slowapi 需要 Request 对象（必须在第一位）
    body: Dict = Depends(get_request_body), 
    db: Session = Depends(get_db)
) -> Any:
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
async def logout_user(
    request: Request,
    current_user: User = Depends(get_current_user)
) -> dict:
    """
    用户登出
    
    撤销当前用户的 access token 和 refresh token
    """
    try:
        # 从请求头获取 token
        authorization = request.headers.get("Authorization", "")
        if authorization.startswith("Bearer "):
            token = authorization.replace("Bearer ", "")
            
            # 尝试撤销 token（如果 Redis 不可用，也不影响登出）
            try:
                from app.services.token_service import TokenService
                revoked = await TokenService.revoke_token(token)
                if revoked:
                    logger.info(f"用户登出: user_id={current_user.id}, token 已撤销")
                else:
                    logger.warning(f"用户登出: user_id={current_user.id}, token 撤销失败（可能 Redis 不可用）")
            except Exception as revoke_error:
                logger.warning(f"撤销 token 时出错: {str(revoke_error)}，但登出仍然成功")
        else:
            logger.warning("登出请求缺少 Authorization header")
        
        return ApiResponse(
            success=True,
            message="登出成功",
            data={}
        )
    except Exception as e:
        logger.error(f"登出失败: {str(e)}")
        # 即使出错，也返回成功（客户端已删除本地 token）
        return ApiResponse(
            success=True,
            message="登出成功",
            data={}
        )

@router.post("/refresh", response_model=ApiResponse, status_code=status.HTTP_200_OK)
async def refresh_token(
    body: Dict = Depends(get_request_body),
    db: Session = Depends(get_db)
) -> Any:
    """
    刷新 access token
    
    使用 refresh_token 获取新的 access_token 和 refresh_token
    """
    try:
        refresh_token_value = body.get("refresh_token")
        if not refresh_token_value:
            return ErrorResponse(
                success=False,
                message="缺少 refresh_token",
                code=400
            )
        
        from app.services.token_service import TokenService
        from app.core.settings import ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
        from datetime import timedelta
        
        # 验证 refresh_token
        payload = TokenService.decode_token(refresh_token_value)
        if not payload:
            return ErrorResponse(
                success=False,
                message="无效的 refresh_token",
                code=401
            )
        
        # 检查是否是 refresh token
        if not payload.get("refresh"):
            return ErrorResponse(
                success=False,
                message="不是有效的 refresh_token",
                code=401
            )
        
        # 检查 token 是否已被撤销
        if await TokenService.is_token_revoked(refresh_token_value):
            return ErrorResponse(
                success=False,
                message="refresh_token 已被撤销",
                code=401
            )
        
        # 获取用户 ID
        user_id = payload.get("sub")
        if not user_id:
            return ErrorResponse(
                success=False,
                message="无效的 refresh_token",
                code=401
            )
        
        # 验证用户是否存在
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return ErrorResponse(
                success=False,
                message="用户不存在",
                code=401
            )
        
        # 撤销旧的 refresh_token（token 轮换）
        await TokenService.revoke_token(refresh_token_value)
        
        # 生成新的 access_token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        new_access_token = TokenService.create_access_token(
            user_id=str(user.id),
            expires_delta=access_token_expires
        )
        
        # 生成新的 refresh_token（token 轮换）
        new_refresh_token = TokenService.create_refresh_token(str(user.id))
        
        logger.info(f"Token 刷新成功: user_id={user.id}")
        
        return ApiResponse(
            success=True,
            message="Token 刷新成功",
            data={
                "access_token": new_access_token,
                "refresh_token": new_refresh_token,  # 新的 refresh_token
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }
        )
    except Exception as e:
        logger.error(f"Token 刷新失败: {str(e)}", exc_info=True)
        return ErrorResponse(
            success=False,
            message=f"Token 刷新失败: {str(e)}",
            code=500
        )

# ===================== 微信扫码登录 =====================

@router.post("/wechat/qrcode", response_model=ApiResponse)
async def create_wechat_qrcode(db: Session = Depends(get_db)) -> dict:
    """
    创建微信登录二维码
    
    返回二维码token和二维码URL
    
    注意：
    - 需要配置 WECHAT_APP_ID 和 WECHAT_APP_SECRET
    - 回调地址需要配置为HTTPS（微信不支持localhost）
    - 回调域名需要在微信开放平台中配置
    """
    try:
        from app.services.wechat_login_service import wechat_login_service
        from app.core.settings import WECHAT_APP_ID
        
        result = wechat_login_service.create_login_session()
        
        # 检查是否为模拟模式
        is_mock = result.get("is_mock", False)
        if is_mock:
            logger.warning("使用模拟模式创建微信登录二维码，请配置 WECHAT_APP_ID")
            return ApiResponse(
                success=True,
                message="二维码创建成功（模拟模式，请配置微信AppID以使用真实登录）",
                data=result
            )
        
        if not WECHAT_APP_ID:
            logger.warning("未配置微信AppID，使用模拟模式")
            return ApiResponse(
                success=True,
                message="二维码创建成功（模拟模式）",
                data=result
            )
        
        logger.info(f"创建微信登录二维码: session_id={result['session_id']}")
        
        return ApiResponse(
            success=True,
            message="二维码创建成功",
            data=result
        )
    except Exception as e:
        logger.error(f"创建微信登录二维码失败: {str(e)}", exc_info=True)
        return ApiResponse(
            success=False,
            message=f"创建二维码失败: {str(e)}",
            data={}
        )

@router.get("/wechat/status/{session_id}", response_model=ApiResponse)
async def get_wechat_login_status(session_id: str, db: Session = Depends(get_db)) -> dict:
    """
    获取微信登录状态
    
    前端轮询此接口检查登录状态
    """
    try:
        from app.services.wechat_login_service import wechat_login_service
        
        status = wechat_login_service.get_session_status(session_id)
        
        if not status:
            return ApiResponse(
                success=False,
                message="会话不存在",
                data={"status": "not_found"}
            )
        
        # 如果状态是confirmed，尝试完成登录
        if status["status"] == wechat_login_service.STATUS_CONFIRMED:
            login_result = wechat_login_service.complete_login(session_id, db)
            if login_result:
                return ApiResponse(
                    success=True,
                    message="登录成功",
                    data={
                        "status": "success",
                        **login_result
                    }
                )
        
        return ApiResponse(
            success=True,
            message=status.get("message", ""),
            data=status
        )
    except Exception as e:
        logger.error(f"获取微信登录状态失败: {str(e)}", exc_info=True)
        return ApiResponse(
            success=False,
            message=f"获取状态失败: {str(e)}",
            data={"status": "error"}
        )

@router.get("/wechat/callback")
async def wechat_login_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    微信登录回调接口
    
    微信扫码后，会跳转到此接口，并携带 code 和 state 参数
    state 就是我们之前生成的 session_id
    
    验证流程：
    1. 验证 code 和 state 参数是否存在
    2. 验证 state (session_id) 是否有效且未过期
    3. 使用 code 换取 access_token 和用户信息
    4. 验证 openid 是否有效
    5. 查找或创建用户
    6. 更新会话状态
    """
    from fastapi.responses import HTMLResponse
    
    try:
        from app.services.wechat_login_service import wechat_login_service, _wechat_login_sessions
        
        # 1. 验证必要参数
        if not code or not state:
            logger.warning(f"微信回调缺少必要参数: code={bool(code)}, state={bool(state)}")
            return HTMLResponse(
                content="<html><body><h1>登录失败：缺少必要参数</h1><p>请重新扫描二维码</p></body></html>",
                status_code=400
            )
        
        # 2. 验证会话是否有效
        is_valid, error_msg = wechat_login_service.validate_session(state)
        if not is_valid:
            logger.warning(f"微信回调会话验证失败: session_id={state}, error={error_msg}")
            return HTMLResponse(
                content=f"<html><body><h1>登录失败：{error_msg}</h1><p>请重新扫描二维码</p></body></html>",
                status_code=400
            )
        
        # 3. 使用 code 换取 access_token 和用户信息
        token_data = wechat_login_service.exchange_code_for_token(code)
        if not token_data:
            logger.error(f"微信回调换取token失败: session_id={state}, code={code[:10]}...")
            return HTMLResponse(
                content="<html><body><h1>登录失败：换取 token 失败</h1><p>验证码可能已过期或已被使用，请重新扫描二维码</p></body></html>",
                status_code=400
            )
        
        openid = token_data.get("openid")
        user_info = token_data.get("user_info", {})
        
        # 4. 验证 openid 是否有效
        if not openid:
            logger.error(f"微信回调openid为空: session_id={state}")
            return HTMLResponse(
                content="<html><body><h1>登录失败：获取用户信息失败</h1><p>请重新扫描二维码</p></body></html>",
                status_code=400
            )
        
        # 5. 更新会话状态
        session = _wechat_login_sessions.get(state)
        if not session:
            logger.error(f"微信回调会话不存在: session_id={state}")
            return HTMLResponse(
                content="<html><body><h1>登录失败：会话不存在或已过期</h1><p>请重新扫描二维码</p></body></html>",
                status_code=400
            )
        
        # 6. 查找或创建用户
        try:
            user = db.query(User).filter(User.email == f"wechat_{openid}@wechat.local").first()
            if not user:
                user = User(
                    email=f"wechat_{openid}@wechat.local",
                    name=user_info.get("nickname", f"微信用户_{openid[:8]}"),
                    password=get_password_hash(str(uuid.uuid4())),
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                logger.info(f"创建新微信用户: user_id={user.id}, openid={openid[:10]}...")
            else:
                # 更新用户昵称（如果微信昵称有变化）
                if user_info.get("nickname") and user_info.get("nickname") != user.name:
                    user.name = user_info.get("nickname")
                    db.commit()
                    logger.info(f"更新微信用户昵称: user_id={user.id}, new_name={user_info.get('nickname')}")
            
            # 7. 更新会话状态
            session["status"] = wechat_login_service.STATUS_CONFIRMED
            session["wechat_openid"] = openid
            session["user_info"] = user_info
            session["user_id"] = user.id
            
            logger.info(f"微信登录回调成功: session_id={state}, user_id={user.id}")
            
            # 返回成功页面，提示前端轮询状态
            return HTMLResponse(
                content=f"""
                <html>
                <head>
                    <meta charset="UTF-8">
                    <title>登录成功</title>
                    <style>
                        body {{
                            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                            display: flex;
                            justify-content: center;
                            align-items: center;
                            height: 100vh;
                            margin: 0;
                            background: #f5f5f5;
                        }}
                        .container {{
                            text-align: center;
                            background: white;
                            padding: 40px;
                            border-radius: 8px;
                            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                        }}
                        h1 {{
                            color: #07c160;
                            margin-bottom: 20px;
                        }}
                        p {{
                            color: #666;
                            margin-bottom: 10px;
                        }}
                    </style>
                </head>
                <body>
                    <div class="container">
                        <h1>✓ 登录成功！</h1>
                        <p>请关闭此窗口，返回应用查看登录状态。</p>
                    </div>
                    <script>
                        // 尝试通知父窗口
                        if (window.opener) {{
                            window.opener.postMessage({{type: 'wechat_login_success', session_id: '{state}'}}, '*');
                        }}
                        setTimeout(() => {{
                            if (window.opener) {{
                                window.close();
                            }}
                        }}, 2000);
                    </script>
                </body>
                </html>
                """
            )
        except Exception as e:
            logger.error(f"创建或更新用户失败: {str(e)}", exc_info=True)
            db.rollback()
            return HTMLResponse(
                content=f"<html><body><h1>登录失败：创建用户失败</h1><p>{str(e)}</p></body></html>",
                status_code=500
            )
            
    except Exception as e:
        logger.error(f"处理微信回调失败: {str(e)}", exc_info=True)
        return HTMLResponse(
            content=f"<html><body><h1>登录失败：服务器错误</h1><p>请稍后重试</p></body></html>",
            status_code=500
        )

@router.post("/wechat/confirm", response_model=ApiResponse)
async def confirm_wechat_login(
    body: Dict = Depends(get_request_body),
    db: Session = Depends(get_db)
) -> dict:
    """
    确认微信登录（测试接口，实际应该通过微信开放平台回调触发）
    
    用于测试：手动触发登录确认
    """
    try:
        from app.services.wechat_login_service import wechat_login_service
        
        session_id = body.get("session_id")
        wechat_openid = body.get("wechat_openid", f"test_{uuid.uuid4().hex[:16]}")
        user_id = body.get("user_id")
        
        if not session_id:
            return ApiResponse(
                success=False,
                message="缺少session_id",
                data={}
            )
        
        result = wechat_login_service.confirm_login(session_id, db, wechat_openid, user_id)
        
        return ApiResponse(
            success=result["success"],
            message=result["message"],
            data={}
        )
    except Exception as e:
        logger.error(f"确认微信登录失败: {str(e)}", exc_info=True)
        return ApiResponse(
            success=False,
            message=f"确认登录失败: {str(e)}",
            data={}
        )