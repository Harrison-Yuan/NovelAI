"""
统一的认证验证器 - 从 auth-service 接入
用于验证来自 auth-service 的 JWT token
"""
from typing import Optional
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import ValidationError
from dataclasses import dataclass

from app.core.settings import SECRET_KEY, ALGORITHM, ENV
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class TokenUser:
    """从 JWT token 中解析的用户信息（轻量级，不查询数据库）"""
    id: str  # 6位UUID字符串
    email: Optional[str] = None
    name: Optional[str] = None
    
    def __post_init__(self):
        """验证用户ID格式"""
        self.id = str(self.id)
        if len(self.id) != 6:
            raise ValueError(f"用户ID长度不正确: {self.id} (长度: {len(self.id)}, 期望: 6)")


class AuthValidator:
    """
    统一的认证验证器
    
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
    
    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        enable_dev_token: bool = False,
        dev_token: str = "dev_test_token_for_development"
    ):
        """
        初始化认证验证器
        
        Args:
            secret_key: JWT 密钥（必须与 auth-service 一致）
            algorithm: JWT 算法（默认 HS256）
            enable_dev_token: 是否启用开发模式测试 token
            dev_token: 开发模式测试 token 值
        """
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.enable_dev_token = enable_dev_token
        self.dev_token = dev_token
        
        # 创建 HTTPBearer 实例（用于从 Header 提取 token）
        self.security = HTTPBearer(
            auto_error=False,  # 不自动抛出错误，由我们控制
            scheme_name="Bearer"
        )
    
    def verify_token(self, token: str) -> TokenUser:
        """
        验证 token 并返回用户信息
        
        Args:
            token: JWT token 字符串
            
        Returns:
            TokenUser: 从 token 中解析的用户信息
            
        Raises:
            HTTPException: Token 无效或格式错误
        """
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            # 开发模式：支持测试 token
            if self.enable_dev_token and token == self.dev_token:
                logger.info("开发模式：使用测试 token")
                return TokenUser(id="000000", email="test@example.com", name="Test User")
            
            # 检查 token 是否已被撤销（Redis 黑名单）
            # 注意：在同步上下文中检查异步操作，如果失败则降级处理
            # 如果 Redis 不可用，跳过黑名单检查（降级处理）
            try:
                import asyncio
                
                # 尝试获取当前事件循环
                try:
                    loop = asyncio.get_running_loop()
                    # 如果已经有运行中的循环，创建任务（但无法等待）
                    # 这种情况下，我们跳过黑名单检查（降级处理）
                    if ENV == "development":
                        logger.debug("检测到运行中的事件循环，跳过 token 撤销检查（降级处理）")
                except RuntimeError:
                    # 没有运行中的循环，可以安全使用 run_until_complete
                    try:
                        loop = asyncio.get_event_loop()
                    except RuntimeError:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                    
                    is_revoked = loop.run_until_complete(self._check_token_revoked(token))
                    if is_revoked:
                        logger.warning(f"Token 已被撤销: {token[:20]}...")
                        raise credentials_exception
            except ImportError:
                # Redis 模块未安装，跳过黑名单检查
                if ENV == "development":
                    logger.debug("Redis 模块未安装，跳过 token 撤销检查")
            except RuntimeError as e:
                # 事件循环问题，跳过黑名单检查（降级处理）
                if ENV == "development":
                    logger.debug(f"事件循环问题，跳过 token 撤销检查: {str(e)}")
            except Exception as e:
                # Redis 不可用或检查失败，记录调试信息但继续验证 token
                if ENV == "development":
                    logger.debug(f"Token 撤销检查失败（可能 Redis 不可用）: {str(e)}")
            
            # 解码 JWT
            try:
                payload = jwt.decode(
                    token, 
                    self.secret_key, 
                    algorithms=[self.algorithm]
                )
            except JWTError as e:
                logger.error(f"Token 解码失败: {str(e)}")
                raise credentials_exception from e
            
            # 从 token 中提取用户信息
            sub = payload.get("sub")
            if sub is None:
                logger.error("Token 中缺少 sub 字段")
                raise credentials_exception
            
            # 用户ID必须是6位UUID字符串（由 auth-service 使用 nanoid 生成）
            user_id = str(sub)
            
            # 严格验证ID格式：必须是6位字符
            if len(user_id) != 6:
                logger.error(f"用户ID格式不正确: {user_id} (长度: {len(user_id)}, 期望: 6)")
                logger.error("请重新登录获取新格式的 token（用户ID为6位UUID）")
                # 抛出更明确的错误消息，让前端可以识别并自动清除旧token
                error_detail = "Token格式已过期，请重新登录获取新格式的token（用户ID为6位UUID）"
                logger.error(f"🔴 抛出HTTPException，detail: {error_detail}")
                # 直接抛出异常，不使用 credentials_exception
                exc = HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=error_detail,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                logger.error(f"🔴 HTTPException对象: status_code={exc.status_code}, detail={exc.detail}")
                raise exc
            
            # 提取其他用户信息
            email = payload.get("email")
            name = payload.get("name")
            
            # 创建 TokenUser 对象
            token_user = TokenUser(id=user_id, email=email, name=name)
            
            if ENV == "development":
                logger.info(f"✅ Token验证成功: user_id={token_user.id}, email={token_user.email}")
            
            return token_user
            
        except (JWTError, ValidationError, ValueError) as e:
            if isinstance(e, HTTPException):
                raise
            logger.error(f"Token验证失败: {str(e)}")
            raise credentials_exception from e
    
    async def _check_token_revoked(self, token: str) -> bool:
        """
        检查 token 是否已被撤销（异步）
        
        Args:
            token: 要检查的 token
            
        Returns:
            bool: token 是否已被撤销
        """
        try:
            from app.core.redis_client import get_redis_client
            
            redis_client = await get_redis_client()
            if redis_client:
                exists = await redis_client.exists(f"blacklist:token:{token}")
                return exists > 0
            return False
        except ImportError:
            # Redis 模块未安装
            return False
        except Exception as e:
            logger.debug(f"检查 token 撤销状态失败: {str(e)}")
            return False
    
    async def get_current_user(
        self,
        request: Request,
        credentials: Optional[HTTPAuthorizationCredentials] = None
    ) -> TokenUser:
        """
        FastAPI 依赖：获取当前登录用户
        
        使用方式：
        ```python
        @app.get("/protected")
        async def protected_route(
            current_user: TokenUser = Depends(auth_validator.get_current_user)
        ):
            return {"user_id": current_user.id}
        ```
        """
        # 优先从 Authorization header 获取
        if credentials:
            token = credentials.credentials
        else:
            # 尝试从 header 手动提取
            authorization = request.headers.get("Authorization")
            if not authorization:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="缺少认证 token",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            
            # 提取 Bearer token
            parts = authorization.split()
            if len(parts) != 2 or parts[0].lower() != "bearer":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="认证格式错误，应为: Bearer <token>",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            
            token = parts[1]
        
        return self.verify_token(token)
    
    async def get_optional_current_user(
        self,
        request: Request,
        credentials: Optional[HTTPAuthorizationCredentials] = None
    ) -> Optional[TokenUser]:
        """
        FastAPI 依赖：获取当前可选的登录用户（用于同时支持登录和未登录访问的API）
        
        使用方式：
        ```python
        @app.get("/public-or-protected")
        async def public_route(
            current_user: Optional[TokenUser] = Depends(auth_validator.get_optional_current_user)
        ):
            if current_user:
                return {"user_id": current_user.id, "authenticated": True}
            return {"authenticated": False}
        ```
        """
        try:
            return await self.get_current_user(request, credentials)
        except HTTPException:
            return None
    
    def get_current_user_id(self, current_user: TokenUser) -> str:
        """
        FastAPI 依赖：获取当前用户ID
        
        使用方式：
        ```python
        @app.get("/user-resource")
        async def user_resource(
            user_id: str = Depends(auth_validator.get_current_user_id)
        ):
            return {"user_id": user_id}
        ```
        """
        return current_user.id


# 创建全局认证验证器实例
def create_auth_validator() -> AuthValidator:
    """
    从环境变量创建认证验证器
    
    环境变量：
    - AINOVEL_SECRET_KEY: JWT 密钥（必须）
    - AINOVEL_ALGORITHM: JWT 算法（默认 HS256）
    - ENV: 环境（development/production）
    """
    from app.core.settings import SECRET_KEY, ALGORITHM, ENV
    
    if not SECRET_KEY:
        raise ValueError("AINOVEL_SECRET_KEY 环境变量未设置")
    
    return AuthValidator(
        secret_key=SECRET_KEY,
        algorithm=ALGORITHM,
        enable_dev_token=(ENV == "development")
    )


# 全局认证验证器实例
auth_validator = create_auth_validator()

# 导出 TokenUser 以便其他模块使用
__all__ = ["AuthValidator", "TokenUser", "auth_validator", "create_auth_validator"]

