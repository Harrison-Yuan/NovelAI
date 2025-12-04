"""
AINovel Auth Service SDK
统一的认证服务接入SDK，支持最简单的配置方式
"""
from .auth_validator import (
    AuthValidator,
    TokenUser,
    create_auth_validator_from_env
)

# 导出主要接口
__all__ = [
    "AuthValidator",
    "TokenUser", 
    "create_auth_validator_from_env",
    "get_auth_validator",  # 新增：全局单例
]

# 全局单例（延迟初始化）
_auth_validator_instance = None

def get_auth_validator() -> AuthValidator:
    """
    获取全局认证验证器实例（单例模式）
    
    使用方式：
    ```python
    from ainovel_auth_sdk import get_auth_validator
    
    @app.get("/protected")
    async def protected_route(
        current_user: TokenUser = Depends(get_auth_validator().get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    
    配置要求：
    只需一个环境变量：AINOVEL_AUTH_SERVICE_URL
    例如：AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
    """
    global _auth_validator_instance
    if _auth_validator_instance is None:
        _auth_validator_instance = create_auth_validator_from_env()
    return _auth_validator_instance
