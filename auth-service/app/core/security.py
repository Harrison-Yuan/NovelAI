from datetime import datetime, timedelta
from typing import Optional, Union
from jose import JWTError, jwt
from passlib.context import CryptContext
from cryptography.hazmat.primitives.asymmetric import rsa
from app.core.settings import (
    SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS,
    PRIVATE_KEY_PATH, PUBLIC_KEY_PATH
)
from app.core.rsa_keys import get_or_create_key_pair, get_public_key_pem

# 配置密码上下文，禁用 bcrypt 的自动检测以避免初始化错误
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__default_rounds=12,
    bcrypt__default_ident="2b"  # 使用 2b 版本，避免 wrap bug 检测
)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码"""
    # bcrypt 限制密码长度为 72 字节，按字节截断
    password_bytes = plain_password.encode('utf-8')
    if len(password_bytes) > 72:
        plain_password = password_bytes[:72].decode('utf-8', errors='ignore')
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """生成密码哈希"""
    # bcrypt 限制密码长度为 72 字节，按字节截断
    password_bytes = password.encode('utf-8')
    if len(password_bytes) > 72:
        password = password_bytes[:72].decode('utf-8', errors='ignore')
    return pwd_context.hash(password)

# 全局RSA密钥对（延迟加载）
_private_key: Optional[rsa.RSAPrivateKey] = None
_public_key: Optional[rsa.RSAPublicKey] = None

def get_private_key() -> Union[str, rsa.RSAPrivateKey]:
    """
    获取签名密钥（私钥或SECRET_KEY）
    
    Returns:
        如果使用RS256，返回RSA私钥对象
        如果使用HS256，返回SECRET_KEY字符串
    """
    global _private_key
    
    if ALGORITHM == "RS256":
        if _private_key is None:
            if PRIVATE_KEY_PATH:
                from app.core.rsa_keys import load_private_key
                _private_key = load_private_key(PRIVATE_KEY_PATH)
                if _private_key is None:
                    # 密钥不存在，自动生成
                    _private_key, _ = get_or_create_key_pair(PRIVATE_KEY_PATH, PUBLIC_KEY_PATH)
            else:
                raise ValueError("使用RS256算法需要配置PRIVATE_KEY_PATH")
        return _private_key
    else:
        return SECRET_KEY

def get_public_key_pem_string() -> str:
    """
    获取公钥PEM字符串（供其他服务使用）
    
    Returns:
        PEM格式的公钥字符串
    """
    global _public_key
    
    if ALGORITHM != "RS256":
        raise ValueError("只有RS256算法支持公钥验证")
    
    if _public_key is None:
        if PRIVATE_KEY_PATH:
            private_key, _public_key = get_or_create_key_pair(PRIVATE_KEY_PATH, PUBLIC_KEY_PATH)
        else:
            raise ValueError("使用RS256算法需要配置PRIVATE_KEY_PATH")
    
    return get_public_key_pem(_public_key)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    创建访问令牌
    
    根据ALGORITHM配置自动选择：
    - RS256: 使用RSA私钥签名
    - HS256: 使用SECRET_KEY签名
    """
    to_encode = data.copy()
    
    # 默认有效期
    if expires_delta is None:
        expires_delta = timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
    
    # 设置过期时间
    expire = datetime.utcnow() + expires_delta
    to_encode.update({"exp": expire})
    
    # 获取签名密钥
    signing_key = get_private_key()
    
    # 创建JWT令牌
    encoded_jwt = jwt.encode(to_encode, signing_key, algorithm=ALGORITHM)
    return encoded_jwt

def create_refresh_token(data: dict) -> str:
    """
    创建刷新令牌
    
    根据ALGORITHM配置自动选择：
    - RS256: 使用RSA私钥签名
    - HS256: 使用SECRET_KEY签名
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=int(REFRESH_TOKEN_EXPIRE_DAYS))
    to_encode.update({"exp": expire})
    
    # 获取签名密钥
    signing_key = get_private_key()
    
    encoded_jwt = jwt.encode(to_encode, signing_key, algorithm=ALGORITHM)
    return encoded_jwt

def decode_token(token: str) -> Optional[dict]:
    """
    解码 JWT token（仅用于auth-service内部验证）
    
    注意：其他服务应该使用公钥验证，而不是调用此函数
    
    Args:
        token: JWT token
        
    Returns:
        解码后的 payload，如果失败返回 None
    """
    try:
        if ALGORITHM == "RS256":
            # RS256: 使用公钥验证（正确的方式）
            # 从私钥获取公钥，然后使用公钥验证
            private_key = get_private_key()
            if isinstance(private_key, rsa.RSAPrivateKey):
                # 从私钥获取公钥
                public_key = private_key.public_key()
                # 将公钥序列化为PEM格式字符串（jose库需要字符串格式）
                from app.core.rsa_keys import get_public_key_pem
                signing_key = get_public_key_pem(public_key)
            else:
                # 如果获取失败，返回None
                return None
        else:
            # HS256: 使用SECRET_KEY验证
            signing_key = SECRET_KEY
        
        payload = jwt.decode(token, signing_key, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None 