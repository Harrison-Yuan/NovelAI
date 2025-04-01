from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
import logging
from ...db.database import get_db
from ...models.user import User
from ...schemas.auth import LoginRequest, TokenResponse
from ...core.security import create_access_token, verify_password
from ...utils.recaptcha import ReCaptchaVerifier

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """
    用户登录
    """
    logger.info(f"Login attempt for email: {request.email}")
    
    # 验证reCAPTCHA
    is_human, score, error_msg = ReCaptchaVerifier.verify(request.recaptcha_token, "login")
    
    # 记录验证结果
    logger.info(f"reCAPTCHA verification result: success={is_human}, score={score}")
    
    if not is_human:
        logger.warning(f"reCAPTCHA verification failed for {request.email}: {error_msg}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"人机验证失败 (score: {score})"
        )
    
    # 查找用户
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        logger.warning(f"Login failed: User not found for email {request.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误"
        )
        
    # 验证密码
    if not verify_password(request.password, user.hashed_password):
        logger.warning(f"Login failed: Incorrect password for {request.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误"
        )
    
    # 生成访问令牌
    logger.info(f"Login successful for {request.email}")
    access_token = create_access_token(data={"sub": user.email})
    
    return {
        "access_token": access_token, 
        "token_type": "bearer",
        "recaptcha_success": True,
        "recaptcha_score": score
    } 