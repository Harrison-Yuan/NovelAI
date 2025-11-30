from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, EmailStr
from typing import Any, Dict, Optional, List
from datetime import datetime
from sqlalchemy.orm import Session
import uuid

from app.core.logging_config import get_logger
# 注意：验证码和邮件服务已迁移到 auth-service
# from app.services.verification_service import get_verification_service
# from app.services.email_service import get_email_service
from app.models import User
# 注意：密码相关函数已不再使用，但保留导入以防其他地方引用
# from app.utils.auth import get_password_hash, verify_password
from app.api.deps import get_db, get_current_user, get_optional_current_user, TokenUser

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

# ===================== 已迁移到 auth-service =====================
# 以下 Pydantic 模型已不再使用（登录、注册、密码重置等功能已迁移）
# =====================

# ===================== 已迁移到 auth-service =====================
# 以下登录、注册、密码重置等认证相关端点已迁移到独立的 auth-service 服务
# 业务后端只保留用户信息查询和登出等基础端点
# =====================

@router.post("/register", response_model=ApiResponse, status_code=status.HTTP_410_GONE)
async def register_user(body: Dict = Depends(get_request_body), db: Session = Depends(get_db)) -> Any:
    """
    注册新用户（已迁移到 auth-service）
    """
    logger.warning("注册端点已迁移到 auth-service，请使用独立的认证服务")
    return ErrorResponse(
        success=False,
        message="注册功能已迁移到独立的认证服务，请使用 auth-service 的注册接口",
        code=410
    )

@router.post("/login", response_model=ApiResponse, status_code=status.HTTP_410_GONE)
async def login_user(body: Dict = Depends(get_request_body), db: Session = Depends(get_db)) -> Any:
    """
    用户登录（已迁移到 auth-service）
    """
    logger.warning("登录端点已迁移到 auth-service，请使用独立的认证服务")
    return ErrorResponse(
        success=False,
        message="登录功能已迁移到独立的认证服务，请使用 auth-service 的登录接口",
        code=410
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
    current_user: TokenUser = Depends(get_current_user),
) -> dict:
    """
    获取当前登录用户信息（从 token 中解析）
    
    注意：用户数据现在在独立的 auth-service 数据库中，
    这里只返回 token 中包含的基本信息。
    如需完整用户信息，请调用 auth-service 的 /api/users/me 接口。
    """
    logger.info(f"获取用户信息: user_id={current_user.id}, email={current_user.email}")
    
    # 只返回 token 中可用的信息
    user_data = {
        "id": current_user.id,
        "email": current_user.email,
        "name": current_user.name,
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

# ===================== 微信扫码登录（已迁移到 auth-service）=====================

@router.post("/wechat/qrcode", response_model=ApiResponse, status_code=status.HTTP_410_GONE)
async def create_wechat_qrcode(db: Session = Depends(get_db)) -> dict:
    """
    创建微信登录二维码（已迁移到 auth-service）
    """
    logger.warning("微信登录端点已迁移到 auth-service，请使用独立的认证服务")
    return ErrorResponse(
        success=False,
        message="微信登录功能已迁移到独立的认证服务，请使用 auth-service 的微信登录接口",
        code=410
    )

@router.get("/wechat/status/{session_id}", response_model=ApiResponse, status_code=status.HTTP_410_GONE)
async def get_wechat_login_status(session_id: str, db: Session = Depends(get_db)) -> dict:
    """
    获取微信登录状态（已迁移到 auth-service）
    """
    logger.warning("微信登录端点已迁移到 auth-service，请使用独立的认证服务")
    return ErrorResponse(
        success=False,
        message="微信登录功能已迁移到独立的认证服务，请使用 auth-service 的微信登录接口",
        code=410
    )

@router.get("/wechat/callback", status_code=status.HTTP_410_GONE)
async def wechat_login_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    微信登录回调接口（已迁移到 auth-service）
    """
    from fastapi.responses import HTMLResponse
    logger.warning("微信登录端点已迁移到 auth-service，请使用独立的认证服务")
    return HTMLResponse(
        content="<html><body><h1>微信登录功能已迁移</h1><p>请使用独立的认证服务（auth-service）</p></body></html>",
        status_code=410
    )

@router.post("/wechat/confirm", response_model=ApiResponse, status_code=status.HTTP_410_GONE)
async def confirm_wechat_login(
    body: Dict = Depends(get_request_body),
    db: Session = Depends(get_db)
) -> dict:
    """
    确认微信登录（已迁移到 auth-service）
    """
    logger.warning("微信登录端点已迁移到 auth-service，请使用独立的认证服务")
    return ErrorResponse(
        success=False,
        message="微信登录功能已迁移到独立的认证服务，请使用 auth-service 的微信登录接口",
        code=410
    )