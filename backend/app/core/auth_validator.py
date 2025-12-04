"""
统一的认证验证器 - 从 auth-service 接入
使用新的 auth-service SDK 进行 token 验证

已迁移到使用 app.auth_sdk，支持 RS256 公钥/私钥方案
"""
from app.auth_sdk import (
    AuthValidator as BaseAuthValidator,
    TokenUser,
    get_auth_validator as get_sdk_auth_validator
)

# 导出 TokenUser 以便向后兼容
__all__ = ["AuthValidator", "TokenUser", "auth_validator", "create_auth_validator"]

# 使用 SDK 的 AuthValidator
AuthValidator = BaseAuthValidator

# 创建全局认证验证器实例（使用 SDK）
def create_auth_validator() -> AuthValidator:
    """
    从环境变量创建认证验证器
    
    环境变量：
    - AINOVEL_AUTH_SERVICE_URL: auth-service 的 URL（推荐，例如: http://localhost:8887）
    - AINOVEL_ALGORITHM: JWT 算法（默认 RS256，推荐使用公钥验证）
    - AINOVEL_PUBLIC_KEY: RSA公钥（可选，会自动从auth-service获取）
    - ENV: 环境（development/production）
    
    使用方式：
    ```python
    from app.core.auth_validator import auth_validator
    
    @app.get("/protected")
    async def protected_route(
        current_user: TokenUser = Depends(auth_validator.get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    """
    return get_sdk_auth_validator()

# 全局认证验证器实例（延迟初始化，避免启动时失败）
_auth_validator_instance = None

def get_auth_validator_instance() -> AuthValidator:
    """获取全局认证验证器实例（延迟初始化）"""
    global _auth_validator_instance
    if _auth_validator_instance is None:
        try:
            import logging
            logger = logging.getLogger(__name__)
            logger.info("正在初始化认证验证器...")
            _auth_validator_instance = create_auth_validator()
            # 记录初始化信息
            logger.info(f"✅ 认证验证器初始化成功: 算法={_auth_validator_instance.algorithm}, 验证模式={_auth_validator_instance.verify_mode}")
            if _auth_validator_instance.algorithm == "RS256":
                logger.info(f"公钥已设置: {_auth_validator_instance.public_key is not None}")
                if _auth_validator_instance.public_key:
                    logger.info(f"公钥长度: {len(_auth_validator_instance.public_key)} 字符")
        except Exception as e:
            import logging
            import traceback
            logger = logging.getLogger(__name__)
            logger.error(f"❌ 认证验证器初始化失败: {e}")
            logger.error(f"完整异常堆栈:\n{traceback.format_exc()}")
            raise
    return _auth_validator_instance

# 为了向后兼容，提供一个属性访问方式
class AuthValidatorProxy:
    """认证验证器代理，延迟初始化"""
    def __getattr__(self, name):
        return getattr(get_auth_validator_instance(), name)

auth_validator = AuthValidatorProxy()
