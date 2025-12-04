"""
认证服务代理端点
前端统一通过 backend 访问认证接口，backend 转发到 auth-service
"""
import httpx
from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import Response, StreamingResponse
from typing import Optional, Dict, Any
from app.core.settings import AINOVEL_AUTH_SERVICE_URL
from app.core.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)

# 认证服务的基础URL
AUTH_SERVICE_BASE = AINOVEL_AUTH_SERVICE_URL.rstrip('/')

# 验证配置，防止代理到自己导致循环
def _validate_auth_service_url():
    """验证auth-service URL配置，防止循环代理"""
    from urllib.parse import urlparse
    
    # 解析auth-service URL
    parsed = urlparse(AUTH_SERVICE_BASE)
    auth_port = parsed.port
    if not auth_port:
        auth_port = 80 if parsed.scheme == "http" else 443
    
    # 检查是否指向backend端口（8888）
    # Backend默认在8888端口，auth-service应该在8887端口
    if parsed.hostname in ("localhost", "127.0.0.1", None) and auth_port == 8888:
        logger.error(
            f"⚠️  配置错误：AINOVEL_AUTH_SERVICE_URL 指向了backend端口 (8888)，"
            f"这会导致无限循环！\n"
            f"当前配置: {AUTH_SERVICE_BASE}\n"
            f"请设置正确的auth-service URL（应该是: http://localhost:8887）"
        )
        # 不抛出异常，允许应用启动，但记录严重错误

# 启动时验证配置
_validate_auth_service_url()


async def proxy_request(
    request: Request,
    path: str,
    method: str = "GET",
    include_auth: bool = True
) -> Response:
    """
    代理请求到 auth-service
    
    Args:
        request: FastAPI 请求对象
        path: 目标路径（相对于 auth-service 的 /api/users）
        method: HTTP 方法
        include_auth: 是否包含认证头（用于需要认证的接口）
    """
    try:
        # 构建目标URL
        target_url = f"{AUTH_SERVICE_BASE}/api/users/{path.lstrip('/')}"
        
        # 获取请求体
        # 优先使用中间件解析的请求体，避免重复读取
        body = None
        if method in ["POST", "PUT", "PATCH"]:
            try:
                # 优先使用中间件解析的请求体
                if hasattr(request.state, 'json_body'):
                    import json
                    body = json.dumps(request.state.json_body).encode('utf-8')
                else:
                    # 如果没有中间件解析的请求体，则直接读取
                    body = await request.body()
            except Exception as e:
                logger.warning(f"获取请求体失败: {str(e)}")
                body = None
        
        # 构建请求头（转发必要的头）
        headers = {}
        # 转发所有请求头（除了可能引起问题的）
        exclude_headers = {"host", "content-length", "connection", "transfer-encoding"}
        for header_name, header_value in request.headers.items():
            if header_name.lower() not in exclude_headers:
                headers[header_name] = header_value
        
        # 如果不需要认证，移除 authorization 头
        if not include_auth:
            headers.pop("authorization", None)
            headers.pop("Authorization", None)
        
        # 转发查询参数
        query_params = dict(request.query_params)
        
        # 记录请求信息
        logger.info(f"代理请求到 auth-service: {method} {target_url}")
        
        # 再次检查URL，防止循环代理
        from urllib.parse import urlparse
        parsed = urlparse(target_url)
        if parsed.hostname in ("localhost", "127.0.0.1", None) and parsed.port == 8888:
            logger.error(f"⚠️  检测到循环代理！目标URL指向backend自己: {target_url}")
            logger.error(f"请检查环境变量 AINOVEL_AUTH_SERVICE_URL，应该设置为 http://localhost:8887")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"配置错误：auth-service URL指向了backend自己（端口8888），导致循环代理。请设置 AINOVEL_AUTH_SERVICE_URL=http://localhost:8887"
            )
        
        # 发送请求到 auth-service
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method=method,
                url=target_url,
                headers=headers,
                content=body,
                params=query_params,
                follow_redirects=True
            )
            
            # 转发响应
            response_headers = dict(response.headers)
            # 移除可能引起问题的头
            response_headers.pop("content-encoding", None)
            response_headers.pop("transfer-encoding", None)
            response_headers.pop("content-length", None)  # 让 FastAPI 自动计算
            
            logger.debug(f"代理响应: {response.status_code} {target_url}")
            
            return Response(
                content=response.content,
                status_code=response.status_code,
                headers=response_headers,
                media_type=response.headers.get("content-type", "application/json")
            )
            
    except httpx.TimeoutException:
        logger.error(f"代理请求超时: {target_url}")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="认证服务响应超时"
        )
    except httpx.ConnectError:
        logger.error(f"无法连接到认证服务: {AUTH_SERVICE_BASE}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="认证服务暂时不可用"
        )
    except Exception as e:
        logger.error(f"代理请求失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"代理请求失败: {str(e)}"
        )


# ==================== 认证接口代理 ====================

@router.post("/login")
async def login_proxy(request: Request):
    """登录接口代理"""
    return await proxy_request(request, "login", method="POST", include_auth=False)


@router.post("/register")
async def register_proxy(request: Request):
    """注册接口代理"""
    return await proxy_request(request, "register", method="POST", include_auth=False)


@router.post("/forgot-password")
async def forgot_password_proxy(request: Request):
    """忘记密码接口代理"""
    return await proxy_request(request, "forgot-password", method="POST", include_auth=False)


@router.post("/verify-email")
async def verify_email_proxy(request: Request):
    """发送验证码接口代理"""
    return await proxy_request(request, "verify-email", method="POST", include_auth=False)


@router.get("/me")
async def get_current_user_proxy(request: Request):
    """获取当前用户信息接口代理"""
    return await proxy_request(request, "me", method="GET", include_auth=True)


@router.post("/logout")
async def logout_proxy(request: Request):
    """登出接口代理"""
    return await proxy_request(request, "logout", method="POST", include_auth=True)


@router.post("/refresh")
async def refresh_token_proxy(request: Request):
    """刷新token接口代理"""
    return await proxy_request(request, "refresh", method="POST", include_auth=False)


@router.get("/verify-token")
@router.post("/verify-token")
async def verify_token_proxy(request: Request):
    """验证token接口代理"""
    method = request.method
    return await proxy_request(request, "verify-token", method=method, include_auth=True)


# ==================== 微信登录接口代理 ====================

@router.post("/wechat/qrcode")
async def wechat_qrcode_proxy(request: Request):
    """微信登录：创建二维码接口代理"""
    return await proxy_request(request, "wechat/qrcode", method="POST", include_auth=False)


@router.get("/wechat/status/{session_id}")
async def wechat_status_proxy(request: Request, session_id: str):
    """微信登录：获取登录状态接口代理"""
    return await proxy_request(request, f"wechat/status/{session_id}", method="GET", include_auth=False)


@router.get("/wechat/callback")
async def wechat_callback_proxy(request: Request):
    """微信登录：回调接口代理"""
    return await proxy_request(request, "wechat/callback", method="GET", include_auth=False)

