"""
统一的认证验证器 SDK
可以被其他服务作为独立包使用
"""
from typing import Optional
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import ValidationError
from dataclasses import dataclass


@dataclass
class TokenUser:
    """从 JWT token 中解析的用户信息（轻量级，不查询数据库）"""
    id: str  # 用户ID字符串（auth-service 为6位UUID，Casdoor 为用户名或UUID）
    email: Optional[str] = None
    name: Optional[str] = None
    is_admin: bool = False
    
    def __post_init__(self):
        """验证用户ID格式"""
        self.id = str(self.id)
        # 注意：移除了6位限制以兼容 Casdoor
        if not self.id:
            raise ValueError("用户ID不能为空")


class AuthValidator:
    """
    统一的认证验证器
    
    支持两种验证模式：
    1. 本地验证（需要共享 SECRET_KEY）：直接使用 JWT 库验证 token
    2. API 验证（推荐，无需共享 SECRET_KEY）：通过调用 auth-service 的验证 API
    
    使用方式：
    ```python
    from ainovel_auth_sdk import AuthValidator
    
    # 方式1：本地验证（需要共享 SECRET_KEY）
    auth_validator = AuthValidator(
        secret_key="your-secret-key",
        algorithm="HS256"
    )
    
    # 方式2：API 验证（推荐，无需共享 SECRET_KEY）
    auth_validator = AuthValidator(
        auth_service_url="http://localhost:8887",
        verify_mode="api"  # 使用 API 验证模式
    )
    
    # 在依赖中使用
    @app.get("/protected")
    async def protected_route(
        current_user: TokenUser = Depends(auth_validator.get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    """
    
    def __init__(
        self,
        secret_key: Optional[str] = None,
        public_key: Optional[str] = None,
        algorithm: str = "RS256",
        token_url: Optional[str] = None,
        enable_dev_token: bool = False,
        dev_token: str = "dev_test_token_for_development",
        # 新增：API 验证模式
        auth_service_url: Optional[str] = None,
        verify_mode: str = "local",  # "local" 或 "api"
        auto_fetch_public_key: bool = True  # 是否自动从auth-service获取公钥
    ):
        """
        初始化认证验证器
        
        Args:
            secret_key: JWT 密钥（HS256算法需要，本地验证模式）
            public_key: RSA公钥（RS256算法需要，PEM格式）
            algorithm: JWT 算法（默认 RS256，推荐使用公钥验证）
            token_url: Token URL（用于 OAuth2PasswordBearer，可选）
            enable_dev_token: 是否启用开发模式测试 token
            dev_token: 开发模式测试 token 值
            auth_service_url: auth-service 的 URL（API验证模式或自动获取公钥）
            verify_mode: 验证模式，"local"（本地验证）或 "api"（API 验证，推荐）
            auto_fetch_public_key: 是否自动从auth-service获取公钥（RS256算法，verify_mode="local"时）
        """
        self.verify_mode = verify_mode
        self.algorithm = algorithm
        self.enable_dev_token = enable_dev_token
        self.dev_token = dev_token
        self.auth_service_url = auth_service_url.rstrip("/") if auth_service_url else None
        
        if verify_mode == "api":
            # API 验证模式：通过API验证，不需要密钥
            if not auth_service_url:
                raise ValueError("API 验证模式需要提供 auth_service_url")
            self.secret_key = None
            self.public_key = None
        else:
            # 本地验证模式：需要密钥
            import logging
            logger = logging.getLogger(__name__)
            if algorithm == "RS256":
                # RS256算法：使用公钥验证
                if public_key:
                    self.public_key = public_key
                elif auth_service_url and auto_fetch_public_key:
                    # 自动从auth-service获取公钥
                    logger.info(f"自动获取公钥: auth_service_url={auth_service_url}, auto_fetch={auto_fetch_public_key}")
                    self.public_key = self._fetch_public_key(auth_service_url)
                    logger.info(f"✅ 公钥获取完成，长度: {len(self.public_key)} 字符")
                else:
                    raise ValueError(
                        "RS256算法需要提供public_key，或设置auth_service_url和auto_fetch_public_key=True"
                    )
                self.secret_key = None
            else:
                # HS256算法：使用共享密钥
                if not secret_key:
                    raise ValueError("HS256算法需要提供secret_key")
                self.secret_key = secret_key
                self.public_key = None
        
        # 创建 HTTPBearer 实例（用于从 Header 提取 token）
        self.security = HTTPBearer(
            auto_error=False,  # 不自动抛出错误，由我们控制
            scheme_name="Bearer"
        )
        
        # 如果需要，创建 OAuth2PasswordBearer（用于 Swagger UI）
        if token_url:
            from fastapi.security import OAuth2PasswordBearer
            self.oauth2_scheme = OAuth2PasswordBearer(tokenUrl=token_url)
        else:
            self.oauth2_scheme = None
    
    def _fetch_public_key(self, auth_service_url: str) -> str:
        """
        从auth-service获取公钥
        
        Args:
            auth_service_url: auth-service的URL
            
        Returns:
            PEM格式的公钥字符串
        """
        import httpx
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            public_key_url = f"{auth_service_url}/api/config/public-key"
            logger.info(f"正在从 {public_key_url} 获取公钥...")
            response = httpx.get(public_key_url, timeout=5.0)
            
            if response.status_code == 200:
                data = response.json()
                public_key = data.get("public_key", "")
                if not public_key:
                    raise ValueError("公钥响应中未包含public_key字段")
                # 确保换行符正确（处理JSON中的转义）
                public_key = public_key.replace('\\n', '\n')
                logger.info(f"✅ 公钥获取成功，长度: {len(public_key)} 字符")
                return public_key
            else:
                error_msg = f"获取公钥失败: HTTP {response.status_code}"
                logger.error(f"{error_msg}, 响应: {response.text[:200]}")
                raise ValueError(error_msg)
        except httpx.RequestError as e:
            error_msg = f"无法连接到auth-service: {str(e)}"
            logger.error(error_msg)
            raise ValueError(error_msg)
        except Exception as e:
            error_msg = f"无法从auth-service获取公钥: {str(e)}"
            logger.error(error_msg)
            raise ValueError(error_msg)
    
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
                return TokenUser(id="000000", email="test@example.com", name="Test User")
            
            # API 验证模式：通过调用 auth-service 验证
            if self.verify_mode == "api":
                return self._verify_token_via_api(token)
            
            # 本地验证模式：使用JWT库验证
            if self.algorithm == "RS256":
                # RS256算法：使用公钥验证
                if not self.public_key:
                    raise ValueError("RS256算法需要提供public_key")
                
                try:
                    # 确保公钥格式正确（处理可能的转义字符）
                    public_key = self.public_key.replace('\\n', '\n')
                    payload = jwt.decode(
                        token,
                        public_key,
                        algorithms=["RS256"]
                    )
                except JWTError as e:
                    # 添加详细错误日志以便调试（使用 ERROR 级别确保输出）
                    import logging
                    logger = logging.getLogger(__name__)
                    error_msg = f"Token验证失败 (RS256): {str(e)}"
                    logger.error(error_msg)
                    logger.error(f"Token前20字符: {token[:20] if len(token) > 20 else token}...")
                    logger.error(f"公钥已设置: {self.public_key is not None}")
                    if self.public_key:
                        logger.error(f"公钥长度: {len(self.public_key)} 字符")
                        logger.error(f"公钥前100字符: {self.public_key[:100]}...")
                    # 打印完整异常信息
                    import traceback
                    logger.error(f"完整异常堆栈:\n{traceback.format_exc()}")
                    raise credentials_exception from e
            else:
                # HS256算法：使用共享密钥验证
                if not self.secret_key:
                    raise ValueError("HS256算法需要提供secret_key")
                
                try:
                    payload = jwt.decode(
                        token,
                        self.secret_key,
                        algorithms=[self.algorithm]
                    )
                except JWTError as e:
                    raise credentials_exception from e
            
            # 从 token 中提取用户信息
            sub = payload.get("sub")
            if sub is None:
                raise credentials_exception
            
            # 用户ID是6位UUID字符串
            user_id = str(sub)
            
            # 验证ID格式
            if len(user_id) != 6:
                raise credentials_exception
            
            # 提取其他用户信息
            email = payload.get("email")
            name = payload.get("name")
            
            # 创建 TokenUser 对象
            return TokenUser(id=user_id, email=email, name=name)
            
        except (JWTError, ValidationError, ValueError) as e:
            if isinstance(e, HTTPException):
                raise
            raise credentials_exception from e
    
    def _verify_token_via_api(self, token: str) -> TokenUser:
        """
        通过 API 验证 token（内部方法）
        
        Args:
            token: JWT token 字符串
            
        Returns:
            TokenUser: 从 API 响应中解析的用户信息
            
        Raises:
            HTTPException: Token 无效或 API 调用失败
        """
        import httpx
        
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            # 调用 auth-service 的验证 API
            verify_url = f"{self.auth_service_url}/api/users/verify-token"
            response = httpx.post(
                verify_url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=5.0  # 5秒超时
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get("success"):
                    user_data = data.get("data", {})
                    return TokenUser(
                        id=str(user_data.get("id", "")),
                        email=user_data.get("email"),
                        name=user_data.get("name")
                    )
            
            # API 返回错误
            raise credentials_exception
            
        except httpx.TimeoutException:
            # 超时：降级为本地验证（如果提供了 secret_key）
            # 或者抛出错误
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="认证服务暂时不可用",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except httpx.RequestError as e:
            # 网络错误
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"无法连接到认证服务: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception as e:
            raise credentials_exception from e
    
    async def get_current_user(
        self,
        request: Request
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
        import logging
        logger = logging.getLogger(__name__)
        
        # 从 Authorization header 提取 token
        authorization = request.headers.get("Authorization")
        if not authorization:
            logger.warning("缺少 Authorization header")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="缺少认证 token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # 提取 Bearer token
        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            logger.warning(f"Authorization 格式错误: {authorization[:50]}...")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="认证格式错误，应为: Bearer <token>",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        token = parts[1]
        logger.debug(f"从 header 提取 token: {token[:20]}...")
        
        # 验证 token
        logger.info(f"开始验证 token，算法: {self.algorithm}, 验证模式: {self.verify_mode}, 公钥已设置: {self.public_key is not None if self.algorithm == 'RS256' else 'N/A'}")
        try:
            result = self.verify_token(token)
            logger.info(f"Token验证成功: user_id={result.id}")
            return result
        except Exception as e:
            logger.error(f"Token验证过程出错: {type(e).__name__}: {str(e)}")
            raise
    
    async def get_optional_current_user(
        self,
        request: Request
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
            return await self.get_current_user(request)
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


def create_auth_validator_from_env() -> AuthValidator:
    """
    从环境变量创建认证验证器（推荐方式）
    
    支持两种认证后端：
    1. Casdoor（推荐）：设置 CASDOOR_ENABLED=true
    2. Auth-Service（原有）：设置 AINOVEL_AUTH_SERVICE_URL
    
    Casdoor 配置（推荐）：
    - CASDOOR_ENABLED=true
    - CASDOOR_ENDPOINT=http://122.51.116.32:8100
    - CASDOOR_CLIENT_ID=xxx
    - CASDOOR_CLIENT_SECRET=xxx
    
    Auth-Service 配置（原有）：
    - AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
    - AINOVEL_ALGORITHM=RS256
    
    使用方式：
    ```python
    from app.auth_sdk.auth_validator import create_auth_validator_from_env
    
    auth_validator = create_auth_validator_from_env()
    
    @app.get("/protected")
    async def protected_route(
        current_user: TokenUser = Depends(auth_validator.get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    """
    import os
    from dotenv import load_dotenv
    
    # 加载环境变量
    load_dotenv()
    
    # 检查是否启用 Casdoor
    casdoor_enabled = os.getenv("CASDOOR_ENABLED", "false").lower() in ("true", "1", "yes")
    
    if casdoor_enabled:
        # 使用 Casdoor 认证
        return _create_casdoor_adapter()
    else:
        # 使用原有 Auth-Service 认证
        return _create_auth_service_validator()


def _create_casdoor_adapter() -> AuthValidator:
    """
    创建 Casdoor 适配器（包装为 AuthValidator 接口）
    """
    import logging
    from app.auth_sdk.casdoor_validator import create_casdoor_validator_from_env
    
    logger = logging.getLogger(__name__)
    logger.info("🔐 使用 Casdoor 认证后端")
    
    # 获取 Casdoor 验证器
    casdoor = create_casdoor_validator_from_env()
    
    # 创建适配器类，将 Casdoor 包装为 AuthValidator 接口
    class CasdoorAdapter(AuthValidator):
        """Casdoor 适配器，兼容 AuthValidator 接口"""
        
        def __init__(self):
            # 不调用父类初始化，我们自己管理
            self.casdoor = casdoor
            self.verify_mode = "casdoor"
            self.algorithm = "RS256"
            self.enable_dev_token = False
            self.dev_token = ""
            # 兼容 AuthValidator 接口的属性
            self.public_key = "casdoor"  # 标记为使用 Casdoor
            self.secret_key = None
            self.auth_service_url = casdoor.endpoint
        
        def verify_token(self, token: str) -> TokenUser:
            """验证 token 并返回 TokenUser"""
            casdoor_user = self.casdoor.verify_token(token)
            # 确保 id 不为空
            user_id = casdoor_user.id or casdoor_user.name or casdoor_user.owner or "unknown"
            return TokenUser(
                id=user_id,
                email=casdoor_user.email,
                name=casdoor_user.display_name or casdoor_user.name,
                is_admin=casdoor_user.is_admin
            )
        
        async def get_current_user(self, request: Request) -> TokenUser:
            """获取当前用户"""
            casdoor_user = await self.casdoor.get_current_user(request)
            user_id = casdoor_user.id or casdoor_user.name or casdoor_user.owner or "unknown"
            return TokenUser(
                id=user_id,
                email=casdoor_user.email,
                name=casdoor_user.display_name or casdoor_user.name,
                is_admin=casdoor_user.is_admin
            )
        
        async def get_optional_current_user(self, request: Request) -> Optional[TokenUser]:
            """获取可选的当前用户"""
            casdoor_user = await self.casdoor.get_optional_current_user(request)
            if casdoor_user is None:
                return None
            user_id = casdoor_user.id or casdoor_user.name or casdoor_user.owner or "unknown"
            return TokenUser(
                id=user_id,
                email=casdoor_user.email,
                name=casdoor_user.display_name or casdoor_user.name,
                is_admin=casdoor_user.is_admin
            )
        
        def get_current_user_id(self, current_user: TokenUser) -> str:
            """获取当前用户ID"""
            return current_user.id
    
    return CasdoorAdapter()


def _create_auth_service_validator() -> AuthValidator:
    """
    创建原有的 Auth-Service 验证器
    """
    import os
    import logging
    
    logger = logging.getLogger(__name__)
    logger.info("🔐 使用 Auth-Service 认证后端")
    
    auth_service_url = os.getenv("AINOVEL_AUTH_SERVICE_URL")
    public_key = os.getenv("AINOVEL_PUBLIC_KEY")
    secret_key = os.getenv("AINOVEL_SECRET_KEY")
    algorithm = os.getenv("AINOVEL_ALGORITHM", "RS256")
    verify_mode = os.getenv("AINOVEL_VERIFY_MODE")
    env = os.getenv("ENV", "production")
    api_v1_str = os.getenv("AINOVEL_API_V1_STR", "/api")
    
    # 自动选择验证模式
    if verify_mode:
        pass  # 使用用户指定的模式
    elif auth_service_url:
        # 如果设置了auth_service_url，优先使用本地公钥验证（更高效）
        if algorithm == "RS256":
            verify_mode = "local"  # 使用公钥本地验证
        else:
            verify_mode = "api"  # HS256使用API验证
    elif secret_key:
        verify_mode = "local"
    else:
        raise ValueError(
            "必须设置以下环境变量之一：\n"
            "  1. CASDOOR_ENABLED=true (推荐，使用 Casdoor)\n"
            "  2. AINOVEL_AUTH_SERVICE_URL (例如: http://localhost:8887)\n"
            "  3. AINOVEL_PUBLIC_KEY (RS256算法)\n"
            "  4. AINOVEL_SECRET_KEY (HS256算法，不推荐)"
        )
    
    if verify_mode == "api":
        return AuthValidator(
            auth_service_url=auth_service_url,
            verify_mode="api",
            algorithm=algorithm,
            token_url=f"{api_v1_str}/users/login" if api_v1_str else None,
            enable_dev_token=(env == "development")
        )
    else:
        # 本地验证模式
        if algorithm == "RS256":
            return AuthValidator(
                public_key=public_key,  # 如果提供则使用，否则自动获取
                algorithm="RS256",
                auth_service_url=auth_service_url,  # 用于自动获取公钥
                auto_fetch_public_key=(public_key is None and auth_service_url is not None),
                token_url=f"{api_v1_str}/users/login" if api_v1_str else None,
                enable_dev_token=(env == "development"),
                verify_mode="local"
            )
        else:
            return AuthValidator(
                secret_key=secret_key,
                algorithm=algorithm,
                token_url=f"{api_v1_str}/users/login" if api_v1_str else None,
                enable_dev_token=(env == "development"),
                verify_mode="local"
            )


