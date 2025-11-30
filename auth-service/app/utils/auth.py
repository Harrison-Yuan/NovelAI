from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.models import User
from app.core.settings import SECRET_KEY, ALGORITHM
from app.core.logging_config import get_logger
import re

logger = get_logger(__name__)

# 使用 argon2 作为主要方案，bcrypt 作为备选
# argon2 没有 72 字节限制，更安全
pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    deprecated="auto",
    argon2__memory_cost=65536,  # 64 MB
    argon2__time_cost=3,
    argon2__parallelism=4,
    bcrypt__default_rounds=12,
    bcrypt__default_ident="2b"  # 使用 2b 版本，避免 wrap bug 检测
)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    验证密码
    
    Args:
        plain_password: 明文密码
        hashed_password: 哈希密码
        
    Returns:
        密码是否匹配
        
    Raises:
        ValueError: 密码为空或过长
    """
    if not plain_password:
        raise ValueError("密码不能为空")
    
    # bcrypt 限制密码长度为 72 字节，截断过长的密码
    password_bytes = plain_password.encode('utf-8')
    if len(password_bytes) > 72:
        plain_password = password_bytes[:72].decode('utf-8', errors='ignore')
    
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception as e:
        logger.error(f"密码验证失败: {str(e)}")
        return False

def get_password_hash(password: str) -> str:
    """
    生成密码哈希
    
    Args:
        password: 明文密码
        
    Returns:
        哈希密码
        
    Raises:
        ValueError: 密码为空或过长
    """
    if not password:
        raise ValueError("密码不能为空")
    
    password_bytes = password.encode('utf-8')
    password_length = len(password_bytes)
    
    logger.debug(f"密码长度: {password_length} 字节")
    
    # bcrypt 限制为 72 字节，自动截断
    if password_length > 72:
        logger.warning(f"密码长度 {password_length} 字节超过 bcrypt 限制 72 字节，将自动截断")
        password = password_bytes[:72].decode('utf-8', errors='ignore')
    
    try:
        hashed = pwd_context.hash(password)
        logger.debug(f"密码哈希成功，哈希长度: {len(hashed)}")
        return hashed
    except Exception as e:
        logger.error(f"密码哈希失败: {str(e)}")
        raise ValueError(f"密码处理失败: {str(e)}")

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """创建访问令牌"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(
        to_encode, 
        SECRET_KEY, 
        algorithm=ALGORITHM
    )
    return encoded_jwt

def get_user(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()

def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    user = get_user(db, email)
    if not user:
        return None
    if not verify_password(password, user.password):
        return None
    return user

def validate_email(email: str) -> bool:
    """验证邮箱格式"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))

def validate_password(password: str) -> bool:
    """验证密码：至少6个字符"""
    return len(password) >= 6 