from typing import Optional
import logging
import os
import requests
from fastapi import HTTPException
from pydantic import EmailStr

# 配置日志
logger = logging.getLogger(__name__)

class EmailService:
    def __init__(self, api_key: str = None):
        # 如果未提供API密钥，尝试从环境变量获取
        self.api_key = api_key or os.environ.get("RESEND_API_KEY")
        if not self.api_key:
            logger.warning("未提供Resend API密钥，邮件服务将使用模拟模式")
        
        self.url = "https://api.resend.com/emails"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}" if self.api_key else "",
            "Content-Type": "application/json"
        }
        
        # 检查模拟模式环境变量
        self.mock_mode = (
            os.environ.get("MOCK_EMAIL", "false").lower() == "true" or
            not self.api_key  # 无API密钥时也使用模拟模式
        )
        
        logger.info(f"初始化邮件服务，API密钥长度: {len(self.api_key) if self.api_key else 0}, 模拟模式: {self.mock_mode}")

    async def send_verification_email(self, email: EmailStr, verification_code: str) -> bool:
        try:
            logger.info(f"正在发送验证邮件到: {email}")
            html_content = f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #333;">验证您的邮箱地址</h2>
                <p style="color: #666; font-size: 16px;">感谢您注册 Novel AI。请输入以下验证码完成邮箱验证：</p>
                <div style="background-color: #f5f5f5; padding: 20px; border-radius: 8px; text-align: center; margin: 20px 0;">
                    <span style="font-size: 24px; font-weight: bold; letter-spacing: 4px; color: #333;">{verification_code}</span>
                </div>
                <p style="color: #666; font-size: 14px;">验证码有效期为 10 分钟。如果您没有注册 Novel AI，请忽略此邮件。</p>
            </div>
            """
            
            # 模拟模式下，直接返回成功，并记录验证码
            if self.mock_mode:
                logger.info(f"模拟模式: 发送邮件到 {email}, 验证码: {verification_code}")
                return True
            
            # 如果没有API密钥，直接返回成功
            if not self.api_key:
                logger.warning("未配置Resend API密钥，跳过实际邮件发送")
                return True
            
            logger.info(f"使用Resend API发送邮件")
            
            # 构建请求数据
            data = {
                "from": "Novel AI <email@cosvast.cn>",
                "to": [str(email)],  # 确保转换为字符串
                "subject": "Novel AI - 验证您的邮箱地址",
                "html": html_content
            }
            
            # 发送HTTP请求
            try:
                response = requests.post(self.url, headers=self.headers, json=data)
                logger.info(f"Resend API 状态码: {response.status_code}")
                logger.info(f"Resend API 响应: {response.text}")
                
                if response.status_code == 200:
                    response_data = response.json()
                    logger.info(f"邮件发送成功，ID: {response_data.get('id')}")
                    return True
                else:
                    error_msg = f"发送邮件失败: 状态码={response.status_code}, 响应={response.text}"
                    logger.error(error_msg)
                    return False  # 返回False而不是引发异常，让调用者决定如何处理
            except requests.RequestException as e:
                logger.error(f"HTTP请求发送失败: {str(e)}")
                return False

        except Exception as e:
            error_msg = f"发送邮件时发生异常: {str(e)}"
            logger.error(error_msg)
            return False  # 返回失败而不是异常

email_service: Optional[EmailService] = None

def get_email_service() -> EmailService:
    """获取邮件服务的单例实例，如果配置加载失败则使用备用配置"""
    global email_service
    if email_service is None:
        try:
            from app.core.config import settings
            api_key = settings.RESEND_API_KEY if hasattr(settings, 'RESEND_API_KEY') else None
            logger.info(f"从配置获取 RESEND_API_KEY: {api_key[:4]}...{api_key[-4:] if api_key and len(api_key) > 8 else ''}")
            email_service = EmailService(api_key)
        except Exception as e:
            logger.error(f"加载配置失败，使用环境变量或模拟模式: {str(e)}")
            email_service = EmailService()  # 使用默认配置或环境变量
    return email_service 