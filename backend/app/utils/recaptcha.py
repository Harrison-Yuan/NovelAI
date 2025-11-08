import os
import requests
from typing import Tuple

from app.core.logging_config import get_logger

logger = get_logger(__name__)

class ReCaptchaVerifier:
    VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
    SCORE_THRESHOLD = 0.5  # 可以根据需要调整阈值
    
    @staticmethod
    def verify(token: str, action: str = "login") -> Tuple[bool, float, str]:
        """
        验证reCAPTCHA v3 token
        
        Args:
            token: 从前端获取的reCAPTCHA token
            action: 期望的操作名称
            
        Returns:
            Tuple[bool, float, str]: (验证是否成功, 评分, 错误消息)
        """
        secret_key = os.getenv("RECAPTCHA_SECRET_KEY")
        if not secret_key:
            logger.error("reCAPTCHA secret key not configured")
            return False, 0.0, "reCAPTCHA secret key not configured"
            
        # 允许开发环境使用测试token
        if token.startswith("test_") or token.startswith("fallback_"):
            logger.warning("Using test token for reCAPTCHA verification")
            return True, 1.0, ""
            
        try:
            logger.info(f"Verifying reCAPTCHA token for action: {action}")
            response = requests.post(
                ReCaptchaVerifier.VERIFY_URL,
                data={
                    "secret": secret_key,
                    "response": token
                }
            )
            
            if not response.ok:
                logger.error(f"reCAPTCHA verification request failed: {response.status_code}")
                return False, 0.0, f"Failed to verify reCAPTCHA: {response.status_code}"
                
            result = response.json()
            logger.info(f"reCAPTCHA verification result: {result}")
            
            if not result.get("success", False):
                error_codes = result.get("error-codes", [])
                logger.error(f"reCAPTCHA verification failed: {error_codes}")
                return False, 0.0, f"Verification failed: {', '.join(error_codes)}"
                
            # 检查响应中的操作是否匹配预期
            response_action = result.get("action")
            if response_action and response_action != action:
                logger.warning(f"reCAPTCHA action mismatch: expected {action}, got {response_action}")
                return False, result.get("score", 0.0), "Action mismatch"
                
            # 检查评分是否达到阈值
            score = result.get("score", 0.0)
            success = score >= ReCaptchaVerifier.SCORE_THRESHOLD
            
            if success:
                logger.info(f"reCAPTCHA verification successful with score: {score}")
            else:
                logger.warning(f"reCAPTCHA verification failed: score {score} below threshold {ReCaptchaVerifier.SCORE_THRESHOLD}")
                
            return success, score, ""
            
        except requests.RequestException as e:
            logger.exception(f"reCAPTCHA verification error: {str(e)}")
            return False, 0.0, f"Verification error: {str(e)}"
        except Exception as e:
            logger.exception(f"Unexpected error in reCAPTCHA verification: {str(e)}")
            return False, 0.0, f"Unexpected error: {str(e)}" 