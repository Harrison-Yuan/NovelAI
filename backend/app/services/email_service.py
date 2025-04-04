from typing import Optional
import logging
import os
import requests
from fastapi import HTTPException
from pydantic import EmailStr
import threading
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr
from typing import Dict, List, Any, Optional
from pathlib import Path
import random
import string

from app.core.settings import (
    SMTP_SERVER, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD,
    EMAIL_FROM, EMAIL_FROM_NAME
)

# 配置日志
logger = logging.getLogger(__name__)

class EmailService:
    def __init__(self, api_key: str = None):
        # 如果未提供API密钥，尝试从环境变量获取
        self.api_key = api_key or os.environ.get("RESEND_API_KEY")
        if not self.api_key:
            logger.warning("未提供Resend API密钥，邮件服务将使用模拟模式")
        
        self.url = "https://api.resend.com/emails"
        # 延迟创建headers，减少不必要的内存分配
        self._headers = None
        
        # 检查模拟模式环境变量
        self.mock_mode = (
            os.environ.get("MOCK_EMAIL", "false").lower() == "true" or
            not self.api_key  # 无API密钥时也使用模拟模式
        )
        
        # 预先创建邮件模板减少每次创建的开销
        self._verification_template = """
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #333;">验证您的邮箱地址</h2>
            <p style="color: #666; font-size: 16px;">感谢您注册 Novel AI。请输入以下验证码完成邮箱验证：</p>
            <div style="background-color: #f5f5f5; padding: 20px; border-radius: 8px; text-align: center; margin: 20px 0;">
                <span style="font-size: 24px; font-weight: bold; letter-spacing: 4px; color: #333;">{}</span>
            </div>
            <p style="color: #666; font-size: 14px;">验证码有效期为 10 分钟。如果您没有注册 Novel AI，请忽略此邮件。</p>
        </div>
        """
        
        logger.info(f"初始化邮件服务，模拟模式: {self.mock_mode}")

    @property
    def headers(self):
        """延迟初始化headers，减少内存占用"""
        if self._headers is None:
            self._headers = {
                "Authorization": f"Bearer {self.api_key}" if self.api_key else "",
                "Content-Type": "application/json"
            }
        return self._headers
        
    async def send_verification_email(self, email: EmailStr, verification_code: str) -> bool:
        """发送验证邮件，优化以减少资源使用"""
        try:
            logger.info(f"正在发送验证邮件到: {email}")
            
            # 模拟模式下，直接返回成功，并记录验证码
            if self.mock_mode:
                logger.info(f"模拟模式: 发送邮件到 {email}")
                return True
            
            # 如果没有API密钥，直接返回成功
            if not self.api_key:
                logger.warning("未配置Resend API密钥，跳过实际邮件发送")
                return True
            
            # 使用格式化方法减少字符串拼接开销
            html_content = self._verification_template.format(verification_code)
            
            # 构建请求数据
            data = {
                "from": "Novel AI <email@cosvast.cn>",
                "to": [str(email)],  # 确保转换为字符串
                "subject": "Novel AI - 验证您的邮箱地址",
                "html": html_content
            }
            
            # 发送HTTP请求
            try:
                # 设置超时减少等待时间
                response = requests.post(
                    self.url, 
                    headers=self.headers, 
                    json=data,
                    timeout=5.0  # 5秒超时
                )
                
                # 仅记录必要信息
                logger.info(f"Resend API 状态码: {response.status_code}")
                
                if response.status_code == 200:
                    logger.info("邮件发送成功")
                    return True
                else:
                    logger.error(f"发送邮件失败: 状态码={response.status_code}")
                    return False
            except requests.RequestException as e:
                logger.error(f"HTTP请求发送失败: {str(e)}")
                return False

        except Exception as e:
            logger.error(f"发送邮件时发生异常: {str(e)}")
            return False

# 单例模式全局变量
email_service: Optional[EmailService] = None
_lock = threading.Lock()

def get_email_service() -> EmailService:
    """获取邮件服务的单例实例，线程安全实现"""
    global email_service
    
    if email_service is None:
        with _lock:
            if email_service is None:
                try:
                    # 从新的设置模块导入
                    from app.core.settings import SMTP_SERVER, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD
                    # 减少日志详细度避免不必要的处理
                    logger.info("从配置获取邮件服务设置")
                    email_service = EmailService()
                except Exception as e:
                    logger.error(f"加载配置失败，使用环境变量或模拟模式: {str(e)}")
                    email_service = EmailService()  # 使用默认配置或环境变量
    
    return email_service 