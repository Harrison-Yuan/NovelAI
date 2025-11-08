import random
import string
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
import time
import threading

from app.core.logging_config import get_logger

logger = get_logger(__name__)

class VerificationService:
    def __init__(self):
        self._codes: Dict[str, Tuple[str, float]] = {}
        self._code_expiry_seconds = 600  # 10 minutes in seconds
        self._cleanup_interval = 3600  # 每小时清理一次过期验证码
        self._lock = threading.Lock()  # 线程锁保证线程安全
        self._last_cleanup = time.time()
        logger.info("初始化验证服务")
        
    def _cleanup_expired_codes(self):
        """清理过期的验证码，减少内存占用"""
        now = time.time()
        # 如果距离上次清理不足清理间隔，则跳过
        if now - self._last_cleanup < self._cleanup_interval:
            return
            
        with self._lock:
            # 查找过期的验证码
            expired_emails = [
                email for email, (_, expiry) in self._codes.items()
                if now > expiry
            ]
            
            # 删除过期的验证码
            for email in expired_emails:
                del self._codes[email]
                
            if expired_emails:
                logger.info(f"已清理 {len(expired_emails)} 个过期验证码")
                
            self._last_cleanup = now

    def generate_code(self, email: str) -> str:
        """
        为指定邮箱生成6位数字验证码，使用时间戳代替datetime减少CPU使用
        """
        try:
            # 定期清理过期验证码
            self._cleanup_expired_codes()
            
            # 生成验证码
            code = ''.join(random.choices(string.digits, k=6))
            expiry = time.time() + self._code_expiry_seconds
            
            # 线程安全地更新验证码
            with self._lock:
                self._codes[email] = (code, expiry)
                
            logger.info(f"为邮箱 {email} 生成验证码")
            return code
        except Exception as e:
            logger.error(f"生成验证码失败: {str(e)}")
            raise

    def verify_code(self, email: str, code: str) -> bool:
        """
        验证邮箱验证码是否正确且未过期，使用时间戳代替datetime减少CPU使用
        """
        try:
            # 检查邮箱是否有验证码
            if email not in self._codes:
                logger.warning(f"邮箱 {email} 没有关联的验证码")
                return False
            
            # 线程安全地检查验证码
            with self._lock:
                if email not in self._codes:
                    return False
                    
                stored_code, expiry = self._codes[email]
                
                # 检查是否过期
                if time.time() > expiry:
                    logger.warning(f"邮箱 {email} 的验证码已过期")
                    del self._codes[email]
                    return False
                
                # 检查验证码是否匹配
                if code != stored_code:
                    logger.warning(f"邮箱 {email} 提供的验证码不匹配")
                    return False
                
                # 验证成功，删除验证码
                logger.info(f"邮箱 {email} 验证码验证成功")
                del self._codes[email]
                return True
                
        except Exception as e:
            logger.error(f"验证码验证过程中出错: {str(e)}")
            return False

# 使用单例模式
verification_service: Optional[VerificationService] = None
_lock = threading.Lock()

def get_verification_service() -> VerificationService:
    """获取验证服务的单例实例，线程安全"""
    global verification_service
    
    if verification_service is None:
        with _lock:
            if verification_service is None:
                logger.info("创建新的验证服务实例")
                verification_service = VerificationService()
                
    return verification_service 