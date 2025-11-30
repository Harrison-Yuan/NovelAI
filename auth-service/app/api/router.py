"""
API路由配置
只包含登录相关的路由
"""
from fastapi import APIRouter
from app.api.endpoints import users, config

api_router = APIRouter()

# 注册用户相关路由（登录、注册、微信登录等）
api_router.include_router(users.router, prefix="/users", tags=["users"])

# 注册配置相关路由（供其他服务获取配置信息）
api_router.include_router(config.router, prefix="/config", tags=["config"])

