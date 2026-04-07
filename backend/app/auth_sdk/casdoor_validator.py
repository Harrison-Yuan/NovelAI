"""
Casdoor 认证验证器
使用 Casdoor IAM 平台进行用户认证
"""
import httpx
from typing import Optional
from dataclasses import dataclass
from fastapi import Request, HTTPException, status
from jose import jwt, JWTError
import logging

logger = logging.getLogger(__name__)


@dataclass
class CasdoorUser:
    """Casdoor 用户信息"""
    id: str
    name: str
    email: Optional[str] = None
    display_name: Optional[str] = None
    avatar: Optional[str] = None
    is_admin: bool = False
    owner: Optional[str] = None  # 所属组织


class CasdoorValidator:
    """
    Casdoor 认证验证器
    
    使用方式:
    ```python
    from app.auth_sdk.casdoor_validator import CasdoorValidator
    
    validator = CasdoorValidator(
        endpoint="http://122.51.116.32:8100",
        client_id="your_client_id",
        client_secret="your_client_secret",
        org_name="built-in",
        app_name="app-built-in"
    )
    
    @app.get("/protected")
    async def protected_route(
        current_user: CasdoorUser = Depends(validator.get_current_user)
    ):
        return {"user_id": current_user.id}
    ```
    """
    
    def __init__(
        self,
        endpoint: str,
        client_id: str,
        client_secret: str,
        org_name: str = "built-in",
        app_name: str = "app-built-in",
        certificate: Optional[str] = None,
        skip_ssl_verify: bool = False,
    ):
        """
        初始化 Casdoor 验证器
        
        Args:
            endpoint: Casdoor 服务地址 (如 http://122.51.116.32:8100)
            client_id: 应用 Client ID
            client_secret: 应用 Client Secret
            org_name: 组织名称
            app_name: 应用名称
            certificate: JWT 验证证书 (PEM 格式，可选，会自动获取)
            skip_ssl_verify: 是否跳过 SSL 证书验证（证书过期时开启，仅开发环境）
        """
        self.endpoint = endpoint.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.org_name = org_name
        self.app_name = app_name
        self._certificate = certificate
        self._jwks = None
        self.skip_ssl_verify = skip_ssl_verify
        if skip_ssl_verify:
            logger.warning("⚠️ Casdoor SSL 验证已禁用（CASDOOR_SKIP_SSL_VERIFY=true），仅用于开发环境！")
    
    @property
    def certificate(self) -> str:
        """获取 JWT 验证证书"""
        if self._certificate is None:
            self._certificate = self._fetch_certificate()
        return self._certificate
    
    def _fetch_certificate(self) -> str:
        """从 Casdoor 获取 JWT 验证证书"""
        ssl_verify = not self.skip_ssl_verify
        try:
            # 尝试从 JWKS 端点获取
            jwks_url = f"{self.endpoint}/.well-known/jwks"
            response = httpx.get(jwks_url, timeout=10.0, verify=ssl_verify)
            if response.status_code == 200:
                self._jwks = response.json()
                logger.info(f"✅ 从 {jwks_url} 获取 JWKS 成功")
                return ""  # 使用 JWKS 验证，不需要证书
            
            # 尝试获取应用证书
            cert_url = f"{self.endpoint}/api/get-application?id={self.org_name}/{self.app_name}"
            response = httpx.get(cert_url, timeout=10.0, verify=ssl_verify)
            if response.status_code == 200:
                data = response.json()
                if data.get("data") and data["data"].get("cert"):
                    cert = data["data"]["cert"]
                    logger.info(f"✅ 获取应用证书成功")
                    return cert
            
            logger.warning("无法获取 Casdoor 证书，将使用 API 验证模式")
            return ""
        except Exception as e:
            logger.error(f"获取 Casdoor 证书失败: {e}")
            return ""
    
    def verify_token(self, token: str) -> CasdoorUser:
        """
        验证 JWT Token 并返回用户信息
        
        Args:
            token: JWT Token
            
        Returns:
            CasdoorUser: 用户信息
            
        Raises:
            HTTPException: Token 无效
        """
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            # 方式 1: 使用 JWKS 验证
            if self._jwks:
                return self._verify_with_jwks(token)
            
            # 方式 2: 使用证书验证
            if self.certificate:
                return self._verify_with_certificate(token)
            
            # 方式 3: 调用 Casdoor API 验证
            return self._verify_with_api(token)
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Token 验证失败: {e}")
            raise credentials_exception
    
    def _verify_with_jwks(self, token: str) -> CasdoorUser:
        """使用 JWKS 验证 Token"""
        from jose import jwk
        from jose.utils import base64url_decode
        
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            # 解析 Token header 获取 kid
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            
            # 查找对应的公钥
            public_key = None
            for key in self._jwks.get("keys", []):
                if key.get("kid") == kid or kid is None:
                    public_key = jwk.construct(key)
                    break
            
            if public_key is None:
                raise credentials_exception
            
            # 验证 Token
            payload = jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=self.client_id,
                options={"verify_aud": False}  # Casdoor 可能不设置 aud
            )
            
            return self._payload_to_user(payload)
            
        except JWTError as e:
            logger.error(f"JWKS 验证失败: {e}")
            raise credentials_exception
    
    def _verify_with_certificate(self, token: str) -> CasdoorUser:
        """使用证书验证 Token"""
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            payload = jwt.decode(
                token,
                self.certificate,
                algorithms=["RS256"],
                options={"verify_aud": False}
            )
            return self._payload_to_user(payload)
        except JWTError as e:
            logger.error(f"证书验证失败: {e}")
            raise credentials_exception
    
    def _verify_with_api(self, token: str) -> CasdoorUser:
        """通过 Casdoor API 验证 Token"""
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的身份验证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            # 调用 userinfo 端点
            userinfo_url = f"{self.endpoint}/api/userinfo"
            response = httpx.get(
                userinfo_url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=10.0,
                verify=not self.skip_ssl_verify,
            )
            
            if response.status_code == 200:
                data = response.json()
                return CasdoorUser(
                    id=data.get("sub", data.get("id", "")),
                    name=data.get("name", ""),
                    email=data.get("email"),
                    display_name=data.get("displayName", data.get("preferred_username")),
                    avatar=data.get("picture", data.get("avatar")),
                    is_admin=data.get("isAdmin", False),
                    owner=data.get("owner")
                )
            
            logger.error(f"Casdoor API 验证失败: {response.status_code} {response.text}")
            raise credentials_exception
            
        except httpx.RequestError as e:
            logger.error(f"无法连接 Casdoor: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="认证服务暂时不可用"
            )
    
    def _payload_to_user(self, payload: dict) -> CasdoorUser:
        """将 JWT payload 转换为用户对象"""
        # 从多个字段尝试获取用户 ID
        user_id = (
            payload.get("sub") or 
            payload.get("id") or 
            payload.get("name") or 
            payload.get("preferred_username") or
            "unknown"
        )
        logger.debug(f"Casdoor payload: sub={payload.get('sub')}, id={payload.get('id')}, name={payload.get('name')}")
        
        return CasdoorUser(
            id=user_id,
            name=payload.get("name", ""),
            email=payload.get("email"),
            display_name=payload.get("displayName", payload.get("preferred_username")),
            avatar=payload.get("picture", payload.get("avatar")),
            is_admin=payload.get("isAdmin", False),
            owner=payload.get("owner")
        )
    
    async def get_current_user(self, request: Request) -> CasdoorUser:
        """
        FastAPI 依赖：获取当前登录用户
        
        使用方式:
        ```python
        @app.get("/protected")
        async def protected_route(
            current_user: CasdoorUser = Depends(validator.get_current_user)
        ):
            return {"user_id": current_user.id}
        ```
        """
        # 从 Authorization header 提取 token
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
    
    async def get_optional_current_user(self, request: Request) -> Optional[CasdoorUser]:
        """
        FastAPI 依赖：获取当前可选的登录用户
        """
        try:
            return await self.get_current_user(request)
        except HTTPException:
            return None
    
    def get_login_url(self, redirect_uri: str, state: str = "") -> str:
        """
        获取 Casdoor 登录 URL
        
        Args:
            redirect_uri: 登录成功后的回调地址
            state: 状态参数（用于防止 CSRF）
            
        Returns:
            登录 URL
        """
        from urllib.parse import urlencode
        
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid profile email",
            "state": state
        }
        return f"{self.endpoint}/login/oauth/authorize?{urlencode(params)}"
    
    def get_token_by_code(self, code: str, redirect_uri: str) -> dict:
        """
        使用授权码获取 Token
        
        Args:
            code: 授权码
            redirect_uri: 回调地址（必须与获取授权码时一致）
            
        Returns:
            Token 信息 (access_token, refresh_token, id_token 等)
        """
        token_url = f"{self.endpoint}/api/login/oauth/access_token"
        
        response = httpx.post(
            token_url,
            data={
                "grant_type": "authorization_code",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "redirect_uri": redirect_uri
            },
            timeout=10.0,
            verify=not self.skip_ssl_verify,
        )
        
        if response.status_code == 200:
            return response.json()
        
        logger.error(f"获取 Token 失败: {response.status_code} {response.text}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取 Token 失败: {response.text}"
        )
    
    def refresh_token(self, refresh_token: str) -> dict:
        """
        刷新 Token
        
        Args:
            refresh_token: 刷新令牌
            
        Returns:
            新的 Token 信息
        """
        token_url = f"{self.endpoint}/api/login/oauth/access_token"
        
        response = httpx.post(
            token_url,
            data={
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": refresh_token
            },
            timeout=10.0,
            verify=not self.skip_ssl_verify,
        )
        
        if response.status_code == 200:
            return response.json()
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="刷新 Token 失败"
        )


def create_casdoor_validator_from_env() -> CasdoorValidator:
    """从环境变量创建 Casdoor 验证器"""
    import os
    from app.core.settings import (
        CASDOOR_ENDPOINT,
        CASDOOR_CLIENT_ID,
        CASDOOR_CLIENT_SECRET,
        CASDOOR_ORG_NAME,
        CASDOOR_APP_NAME
    )
    
    # 🔥 支持通过环境变量跳过 SSL 验证（证书过期时的临时解决方案）
    skip_ssl = os.getenv("CASDOOR_SKIP_SSL_VERIFY", "false").lower() in ("true", "1", "yes")
    
    return CasdoorValidator(
        endpoint=CASDOOR_ENDPOINT,
        client_id=CASDOOR_CLIENT_ID,
        client_secret=CASDOOR_CLIENT_SECRET,
        org_name=CASDOOR_ORG_NAME,
        app_name=CASDOOR_APP_NAME,
        skip_ssl_verify=skip_ssl,
    )
