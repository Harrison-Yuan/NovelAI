"""
FastAPI 依赖函数 - 最简单的接入方式
提供开箱即用的依赖注入函数
"""
from typing import Optional
from fastapi import Request, Depends
from .auth_validator import TokenUser, get_auth_validator

async def get_current_user(
    request: Request
) -> TokenUser:
    """
    获取当前登录用户（FastAPI 依赖）
    
    使用方式：
    ```python
    from ainovel_auth_sdk.deps import get_current_user
    
    @app.get("/protected")
    async def protected_route(
        current_user: TokenUser = Depends(get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    
    配置要求：
    只需设置环境变量：AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
    """
    auth_validator = get_auth_validator()
    return await auth_validator.get_current_user(request)

async def get_optional_current_user(
    request: Request
) -> Optional[TokenUser]:
    """
    获取当前可选的登录用户（用于同时支持登录和未登录访问的API）
    
    使用方式：
    ```python
    from ainovel_auth_sdk.deps import get_optional_current_user
    
    @app.get("/public-or-protected")
    async def public_route(
        current_user: Optional[TokenUser] = Depends(get_optional_current_user)
    ):
        if current_user:
            return {"user_id": current_user.id, "authenticated": True}
        return {"authenticated": False}
    ```
    """
    auth_validator = get_auth_validator()
    return await auth_validator.get_optional_current_user(request)

def get_current_user_id(
    current_user: TokenUser = Depends(get_current_user)
) -> str:
    """
    获取当前用户ID（FastAPI 依赖）
    
    使用方式：
    ```python
    from ainovel_auth_sdk.deps import get_current_user_id
    
    @app.get("/user-resource")
    async def user_resource(
        user_id: str = Depends(get_current_user_id)
    ):
        return {"user_id": user_id}
    ```
    """
    return current_user.id

