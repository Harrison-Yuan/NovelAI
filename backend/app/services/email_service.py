import os
import logging
import requests
from pydantic import EmailStr
import threading
from typing import Optional

from app.core.settings import EMAIL_FROM, EMAIL_FROM_NAME

logger = logging.getLogger(__name__)

class EmailService:
    """简化的邮件服务 - 使用Resend API"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("AINOVEL_RESEND_API_KEY", "")
        self.url = "https://api.resend.com/emails"
        
        if not self.api_key:
            logger.error("未配置Resend API密钥")
        
        # 邮件模板
        self.verification_template = """
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #333;">验证您的邮箱地址</h2>
            <p style="color: #666; font-size: 16px;">感谢您注册 Novel AI。请输入以下验证码完成邮箱验证：</p>
            <div style="background-color: #f5f5f5; padding: 20px; border-radius: 8px; text-align: center; margin: 20px 0;">
                <span style="font-size: 24px; font-weight: bold; letter-spacing: 4px; color: #333;">{}</span>
            </div>
            <p style="color: #666; font-size: 14px;">验证码有效期为 10 分钟。如果您没有注册，请忽略此邮件。</p>
        </div>
        """

    async def send_verification_email(self, email: EmailStr, verification_code: str) -> bool:
        """发送验证邮件"""
        if not self.api_key:
            logger.error("无法发送邮件：未配置API密钥")
            return False

        try:
            # 构建邮件数据
            data = {
                "from": f"{EMAIL_FROM_NAME} <{EMAIL_FROM}>",
                "to": [str(email)],
                "subject": "验证您的邮箱地址",
                "html": self.verification_template.format(verification_code)
            }
            
            # 发送请求
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            response = requests.post(
                self.url,
                headers=headers,
                json=data,
                timeout=10.0
            )
            
            if response.status_code == 200:
                logger.info(f"邮件发送成功: {email}")
                return True
            else:
                logger.error(f"邮件发送失败: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logger.error(f"发送邮件异常: {str(e)}")
            return False

# 全局实例
_email_service: Optional[EmailService] = None
_lock = threading.Lock()

def get_email_service() -> EmailService:
    """获取邮件服务单例"""
    global _email_service
    
    if _email_service is None:
        with _lock:
            if _email_service is None:
                api_key = os.getenv("AINOVEL_RESEND_API_KEY", "")
                _email_service = EmailService(api_key=api_key)
    
    return _email_service 