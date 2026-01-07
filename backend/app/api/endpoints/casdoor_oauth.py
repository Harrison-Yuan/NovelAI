"""
Casdoor OAuth2 登录端点
提供 OAuth2 授权码流程的后端支持
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
import httpx

from app.core.settings import (
    CASDOOR_ENDPOINT,
    CASDOOR_CLIENT_ID,
    CASDOOR_CLIENT_SECRET,
    CASDOOR_ORG_NAME,
    CASDOOR_APP_NAME,
    CASDOOR_ENABLED,
    FRONTEND_URL
)
from app.core.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)


class TokenExchangeRequest(BaseModel):
    """授权码换取 Token 的请求"""
    code: str
    redirect_uri: str


class TokenResponse(BaseModel):
    """Token 响应"""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    refresh_token: Optional[str] = None
    id_token: Optional[str] = None


class OAuthConfigResponse(BaseModel):
    """OAuth 配置响应"""
    enabled: bool
    authorization_url: str
    client_id: str
    org_name: str
    app_name: str


@router.get("/config", response_model=OAuthConfigResponse)
async def get_oauth_config():
    """
    获取 OAuth2 配置信息（供前端使用）
    
    前端使用此配置构建授权 URL
    """
    return OAuthConfigResponse(
        enabled=CASDOOR_ENABLED,
        authorization_url=f"{CASDOOR_ENDPOINT}/login/oauth/authorize",
        client_id=CASDOOR_CLIENT_ID,
        org_name=CASDOOR_ORG_NAME,
        app_name=CASDOOR_APP_NAME
    )


@router.post("/token", response_model=TokenResponse)
async def exchange_token(request: TokenExchangeRequest):
    """
    用授权码换取 Token
    
    这是 OAuth2 授权码流程的第二步：
    1. 前端跳转到 Casdoor 授权页面
    2. 用户授权后，Casdoor 回调前端，携带 code
    3. 前端调用此接口，用 code 换取 access_token
    
    注意：client_secret 在后端使用，不暴露给前端
    """
    if not CASDOOR_ENABLED:
        raise HTTPException(
            status_code=400,
            detail="Casdoor 认证未启用"
        )
    
    token_url = f"{CASDOOR_ENDPOINT}/api/login/oauth/access_token"
    
    # 调试日志
    logger.info(f"🔐 Token 交换请求:")
    logger.info(f"   - token_url: {token_url}")
    logger.info(f"   - client_id: {CASDOOR_CLIENT_ID}")
    logger.info(f"   - redirect_uri: {request.redirect_uri}")
    logger.info(f"   - code: {request.code[:20]}..." if len(request.code) > 20 else f"   - code: {request.code}")
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                token_url,
                data={
                    "grant_type": "authorization_code",
                    "client_id": CASDOOR_CLIENT_ID,
                    "client_secret": CASDOOR_CLIENT_SECRET,
                    "code": request.code,
                    "redirect_uri": request.redirect_uri
                }
            )
            
            if response.status_code != 200:
                logger.error(f"Token 交换失败: {response.status_code} {response.text}")
                raise HTTPException(
                    status_code=400,
                    detail=f"Token 交换失败: {response.text}"
                )
            
            data = response.json()
            
            # 检查是否有错误
            if "error" in data:
                raise HTTPException(
                    status_code=400,
                    detail=data.get("error_description", data.get("error"))
                )
            
            return TokenResponse(
                access_token=data.get("access_token", ""),
                token_type=data.get("token_type", "Bearer"),
                expires_in=data.get("expires_in", 3600),
                refresh_token=data.get("refresh_token"),
                id_token=data.get("id_token")
            )
            
    except httpx.RequestError as e:
        logger.error(f"连接 Casdoor 失败: {e}")
        raise HTTPException(
            status_code=503,
            detail="认证服务暂时不可用"
        )


@router.post("/refresh")
async def refresh_token(refresh_token: str):
    """
    刷新 Token
    """
    if not CASDOOR_ENABLED:
        raise HTTPException(
            status_code=400,
            detail="Casdoor 认证未启用"
        )
    
    token_url = f"{CASDOOR_ENDPOINT}/api/login/oauth/access_token"
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                token_url,
                data={
                    "grant_type": "refresh_token",
                    "client_id": CASDOOR_CLIENT_ID,
                    "client_secret": CASDOOR_CLIENT_SECRET,
                    "refresh_token": refresh_token
                }
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail="Token 刷新失败"
                )
            
            data = response.json()
            return TokenResponse(
                access_token=data.get("access_token", ""),
                token_type=data.get("token_type", "Bearer"),
                expires_in=data.get("expires_in", 3600),
                refresh_token=data.get("refresh_token"),
                id_token=data.get("id_token")
            )
            
    except httpx.RequestError as e:
        logger.error(f"连接 Casdoor 失败: {e}")
        raise HTTPException(
            status_code=503,
            detail="认证服务暂时不可用"
        )


@router.get("/userinfo")
async def get_userinfo(token: str = Query(..., description="Access Token")):
    """
    获取用户信息（通过 Token）
    """
    if not CASDOOR_ENABLED:
        raise HTTPException(
            status_code=400,
            detail="Casdoor 认证未启用"
        )
    
    userinfo_url = f"{CASDOOR_ENDPOINT}/api/userinfo"
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                userinfo_url,
                headers={"Authorization": f"Bearer {token}"}
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail="获取用户信息失败"
                )
            
            return response.json()
            
    except httpx.RequestError as e:
        logger.error(f"连接 Casdoor 失败: {e}")
        raise HTTPException(
            status_code=503,
            detail="认证服务暂时不可用"
        )
