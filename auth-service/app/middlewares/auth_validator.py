"""
统一的认证验证中间件
可以被其他服务复用，用于验证来自 auth-service 的 JWT token
"""
from typing import Optional, Callable
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import ValidationError
from dataclasses import dataclass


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
    from app.middlewares.auth_validator import AuthValidator
    
    # 初始化（通常在应用启动时）
    auth_validator = AuthValidator(
        secret_key="your-secret-key",
        algorithm="HS256"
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
        secret_key: str,
        algorithm: str = "HS256",
        token_url: Optional[str] = None,
        enable_dev_token: bool = False,
        dev_token: str = "dev_test_token_for_development"
    ):
        """
        初始化认证验证器
        
        Args:
            secret_key: JWT 密钥（必须与 auth-service 一致）
            algorithm: JWT 算法（默认 HS256）
            token_url: Token URL（用于 OAuth2PasswordBearer，可选）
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
        
        # 如果需要，创建 OAuth2PasswordBearer（用于 Swagger UI）
        if token_url:
            from fastapi.security import OAuth2PasswordBearer
            self.oauth2_scheme = OAuth2PasswordBearer(tokenUrl=token_url)
        else:
            self.oauth2_scheme = None
    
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
            
            # 解码 JWT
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
            raise credentials_exception from e
    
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


def create_auth_validator_from_env() -> AuthValidator:
    """
    从环境变量创建认证验证器（推荐方式）
    
    环境变量：
    - AINOVEL_SECRET_KEY: JWT 密钥（必须）
    - AINOVEL_ALGORITHM: JWT 算法（默认 HS256）
    - AINOVEL_API_V1_STR: API 前缀（可选，用于 token_url）
    - ENV: 环境（development/production）
    
    使用方式：
    ```python
    from app.middlewares.auth_validator import create_auth_validator_from_env
    
    auth_validator = create_auth_validator_from_env()
    ```
    """
    import os
    from dotenv import load_dotenv
    
    # 加载环境变量
    load_dotenv()
    
    secret_key = os.getenv("AINOVEL_SECRET_KEY")
    if not secret_key:
        raise ValueError("AINOVEL_SECRET_KEY 环境变量未设置")
    
    algorithm = os.getenv("AINOVEL_ALGORITHM", "HS256")
    env = os.getenv("ENV", "production")
    api_v1_str = os.getenv("AINOVEL_API_V1_STR", "/api")
    
    return AuthValidator(
        secret_key=secret_key,
        algorithm=algorithm,
        token_url=f"{api_v1_str}/users/login" if api_v1_str else None,
        enable_dev_token=(env == "development")
    )

