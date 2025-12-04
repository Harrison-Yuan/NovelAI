"""
配置端点 - 供其他服务获取鉴权配置信息
"""
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Optional

from app.core.settings import (
    SECRET_KEY, ALGORITHM, API_V1_STR, ENV, VERSION
)

router = APIRouter()


class AuthConfigResponse(BaseModel):
    """鉴权配置响应"""
    algorithm: str
    token_url: Optional[str] = None
    version: str
    environment: str
    # 注意：不返回 SECRET_KEY，这是敏感信息

class PublicKeyResponse(BaseModel):
    """公钥响应"""
    algorithm: str
    public_key: str  # PEM格式的公钥
    key_id: Optional[str] = None  # 密钥ID（用于密钥轮换）


@router.get("/config", response_model=AuthConfigResponse)
async def get_auth_config():
    """
    获取鉴权服务配置信息
    
    注意：此端点不返回 SECRET_KEY，各服务需要单独配置
    """
    return AuthConfigResponse(
        algorithm=ALGORITHM,
        token_url=f"{API_V1_STR}/users/login",
        version=VERSION,
        environment=ENV
    )


@router.get("/public-key", response_model=PublicKeyResponse)
async def get_public_key():
    """
    获取公钥（供接入平台使用）
    
    接入平台使用此公钥验证auth-service签发的token。
    公钥可以公开，无需保密。
    
    使用方式：
    1. 接入平台调用此API获取公钥
    2. 使用公钥验证token（RS256算法）
    3. 如果使用HS256算法，此端点返回错误
    """
    from app.core.settings import ALGORITHM
    from app.core.security import get_public_key_pem_string
    
    if ALGORITHM != "RS256":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前算法为{ALGORITHM}，不支持公钥验证。请使用RS256算法。"
        )
    
    try:
        public_key_pem = get_public_key_pem_string()
        return PublicKeyResponse(
            algorithm=ALGORITHM,
            public_key=public_key_pem
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取公钥失败: {str(e)}"
        )

@router.get("/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "ok",
        "service": "auth-service",
        "version": VERSION,
        "environment": ENV
    }

