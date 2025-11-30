from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from pydantic import ValidationError

from app.core.settings import (
    SECRET_KEY, ALGORITHM, API_V1_STR, ENV
)
from app.db.session import SessionLocal
from app.schemas.token import TokenPayload
from app.models import User

# OAuth2密码流认证
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{API_V1_STR}/users/login"
)

def get_db() -> Generator:
    """
    获取数据库会话依赖
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(
    db: Session = Depends(get_db), 
    token: str = Depends(oauth2_scheme)
) -> User:
    """
    获取当前登录用户
    """
    from app.core.logging_config import get_logger
    logger = get_logger(__name__)
    
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的身份验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        # 开发模式：支持测试 token
        if ENV == "development" and token == "dev_test_token_for_development":
            logger.info("开发模式：使用测试 token")
            # 返回或创建测试用户（使用固定的6位测试ID）
            test_user = db.query(User).filter(User.email == "test@example.com").first()
            if not test_user:
                # 创建测试用户
                try:
                    from app.core.security import get_password_hash
                    test_user = User(
                        id="000000",  # 固定的测试用户ID
                        email="test@example.com",
                        name="Test User",
                        password=get_password_hash("test123")
                    )
                    db.add(test_user)
                    db.commit()
                    db.refresh(test_user)
                    logger.info(f"创建测试用户: id={test_user.id}")
                except Exception as e:
                    logger.error(f"创建测试用户失败: {e}")
                    db.rollback()
                    # 使用简单密码哈希作为后备
                    import hashlib
                    test_user = User(
                        id="000000",  # 固定的测试用户ID
                        email="test@example.com",
                        name="Test User",
                        password=hashlib.sha256("test123".encode()).hexdigest()
                    )
                    db.add(test_user)
                    db.commit()
                    db.refresh(test_user)
            return test_user
        
        # 检查 token 是否已被撤销（黑名单检查）
        from app.services.token_service import TokenService
        import asyncio
        
        # 同步调用异步函数（在同步上下文中）
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        is_revoked = loop.run_until_complete(TokenService.is_token_revoked(token))
        if is_revoked:
            logger.warning(f"Token 已被撤销: {token[:20]}...")
            raise credentials_exception
        
        # 解码JWT
        logger.info(f"开始解码token: {token[:20]}...")
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM]
        )
        logger.info(f"Token解码成功，payload: {payload}")
        
        # 从令牌获取用户标识（sub字段）- 使用 6 位 UUID
        sub = payload.get("sub")
        if sub is None:
            raise credentials_exception
        
        # 用户 ID 现在是 6 位 UUID 字符串
        user_id = str(sub)
        
        # 验证 ID 格式（6 位字符）
        if len(user_id) != 6:
            logger.warning(f"用户 ID 格式不正确: {user_id} (长度: {len(user_id)})")
            raise credentials_exception
        
        # 按 ID 查找用户
        logger.info(f"按ID查找用户: {user_id}")
        user = db.query(User).filter(User.id == user_id).first()
            
        if user is None:
            logger.warning(f"未找到用户: user_id={user_id}")
            raise credentials_exception
        
        logger.info(f"找到用户: id={user.id}, email={user.email}")
            
        token_data = TokenPayload(sub=sub, exp=payload.get("exp"))
    except (JWTError, ValidationError) as e:
        logger.error(f"Token解码失败: {str(e)}")
        raise credentials_exception
    
    return user

def get_optional_current_user(
    db: Session = Depends(get_db),
    token: Optional[str] = Depends(oauth2_scheme)
) -> Optional[User]:
    """
    获取当前可选的登录用户，用于同时支持登录和未登录访问的API
    """
    if not token:
        return None
        
    try:
        # 解码JWT
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM]
        )
        
        # 从令牌获取用户邮箱（sub字段）
        email: str = payload.get("sub")
        if email is None:
            return None
    except (JWTError, ValidationError):
        return None
    
    # 从数据库获取用户
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        return None
        
    return user

def get_current_user_id(
    current_user: User = Depends(get_current_user),
) -> int:
    """
    获取当前登录用户的ID
    """
    return current_user.id 

def get_current_user_from_token_param(
    db: Session = Depends(get_db),
    token: Optional[str] = Query(None)
) -> User:
    """
    从 URL 参数获取 token 并验证用户（用于 SSE）
    """
    from app.core.logging_config import get_logger
    logger = get_logger(__name__)
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少认证 token",
        )
    
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的身份验证凭据",
    )
    
    try:
        # 开发模式：支持测试 token
        if ENV == "development" and token == "dev_test_token_for_development":
            logger.info("开发模式：使用测试 token")
            # 返回或创建测试用户（使用固定的6位测试ID）
            test_user = db.query(User).filter(User.email == "test@example.com").first()
            if not test_user:
                from app.core.security import get_password_hash
                test_user = User(
                    id="000000",  # 固定的测试用户ID
                    email="test@example.com",
                    name="Test User",
                    password=get_password_hash("test123"),
                    is_admin=False
                )
                db.add(test_user)
                db.commit()
                db.refresh(test_user)
            return test_user
        
        # 解析 JWT token
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        
        # 验证 ID 格式（6 位 UUID）
        if len(str(user_id)) != 6:
            raise credentials_exception
        
        token_data = TokenPayload(sub=user_id)
    except (JWTError, ValidationError):
        raise credentials_exception
    
    user = db.query(User).filter(User.id == token_data.sub).first()
    if user is None:
        raise credentials_exception
    
    return user