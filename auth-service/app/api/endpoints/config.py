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


@router.get("/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "ok",
        "service": "auth-service",
        "version": VERSION,
        "environment": ENV
    }

