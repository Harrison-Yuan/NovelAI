import random
import string
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
import logging

# 配置日志
logger = logging.getLogger(__name__)

class VerificationService:
    def __init__(self):
        self._codes: Dict[str, Tuple[str, datetime]] = {}
        self._code_expiry = timedelta(minutes=10)
        logger.info("初始化验证服务")

    def generate_code(self, email: str) -> str:
        """
        为指定邮箱生成6位数字验证码
        """
        try:
            code = ''.join(random.choices(string.digits, k=6))
            expiry = datetime.now() + self._code_expiry
            self._codes[email] = (code, expiry)
            logger.info(f"为邮箱 {email} 生成验证码: {code}")
            return code
        except Exception as e:
            logger.error(f"生成验证码失败: {str(e)}")
            raise

    def verify_code(self, email: str, code: str) -> bool:
        """
        验证邮箱验证码是否正确且未过期
        """
        try:
            if email not in self._codes:
                logger.warning(f"邮箱 {email} 没有关联的验证码")
                return False
            
            stored_code, expiry = self._codes[email]
            if datetime.now() > expiry:
                logger.warning(f"邮箱 {email} 的验证码已过期")
                del self._codes[email]
                return False
            
            if code != stored_code:
                logger.warning(f"邮箱 {email} 提供的验证码不匹配: {code} != {stored_code}")
                return False
            
            # 验证成功，删除验证码
            logger.info(f"邮箱 {email} 验证码验证成功")
            del self._codes[email]
            return True
        except Exception as e:
            logger.error(f"验证码验证过程中出错: {str(e)}")
            return False

verification_service: Optional[VerificationService] = None

def get_verification_service() -> VerificationService:
    """获取验证服务的单例实例"""
    global verification_service
    if verification_service is None:
        logger.info("创建新的验证服务实例")
        verification_service = VerificationService()
    return verification_service 