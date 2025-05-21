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
        # 从环境变量获取API密钥，移除可能的引号
        raw_key = api_key or os.environ.get("AINOVEL_RESEND_API_KEY", "")
        # 处理环境变量中可能包含的引号
        self.api_key = raw_key.strip('"\'')
        
        if not self.api_key:
            logger.error("未提供Resend API密钥，邮件发送将失败")
        
        self.url = "https://api.resend.com/emails"
        self._headers = None
        
        # 确保始终使用真实邮件发送
        self.mock_mode = False
        
        # 邮件模板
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
        
        logger.info(f"初始化邮件服务，已禁用模拟模式，使用实际邮件发送")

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
            logger.info(f"正在发送验证邮件到: {email}, 验证码: {verification_code}")
            
            # 检查API密钥是否有效
            if not self.api_key:
                logger.error(f"无法发送邮件：未配置有效的API密钥")
                return False
            
            # 确认API密钥格式正确
            logger.info(f"使用API密钥（前10位）: {self.api_key[:10]}..., 长度: {len(self.api_key)}")
            
            # 检查邮件发送者配置
            logger.info(f"邮件发送配置 - FROM(原始): {EMAIL_FROM}, NAME(原始): {EMAIL_FROM_NAME}")
            
            # 验证邮件格式是否符合标准
            if not ('@' in EMAIL_FROM) and not ('<' in EMAIL_FROM and '>' in EMAIL_FROM):
                logger.error(f"邮件地址格式错误: {EMAIL_FROM}，应为 'email@example.com' 或 'Name <email@example.com>' 格式")
                # 尝试修正格式，假设是"Novel AI <email.cosvast.cn>"格式的错误
                corrected_email = EMAIL_FROM
                if "email.cosvast.cn" in EMAIL_FROM:
                    corrected_email = EMAIL_FROM.replace("email.cosvast.cn", "email@cosvast.cn")
                    logger.warning(f"已尝试修正邮件地址: {EMAIL_FROM} -> {corrected_email}")
                return False
            
            # 使用格式化方法减少字符串拼接开销
            html_content = self._verification_template.format(verification_code)
            logger.info(f"已生成HTML内容，准备发送到 {email}")
            
            # 处理EMAIL_FROM和EMAIL_FROM_NAME，去除可能的引号
            from_email = EMAIL_FROM.strip('"\'')
            
            # 检查并修正常见的邮件地址格式错误
            if "email.cosvast.cn" in from_email:
                from_email = from_email.replace("email.cosvast.cn", "email@cosvast.cn")
                logger.warning(f"已自动修正邮件地址格式: {EMAIL_FROM} -> {from_email}")
            
            from_name = EMAIL_FROM_NAME.strip('"\'')
            
            # 构建请求数据
            data = {
                "from": from_email,
                "to": [str(email)],
                "subject": f"{from_name} - 验证您的邮箱地址",
                "html": html_content
            }
            logger.info(f"请求数据准备完成: from={from_email}, to={email}")
            
            # 发送HTTP请求
            try:
                # 设置超时减少等待时间
                logger.info("开始发送HTTP请求到Resend API")
                response = requests.post(
                    self.url, 
                    headers=self.headers, 
                    json=data,
                    timeout=5.0  # 5秒超时
                )
                
                # 仅记录必要信息
                logger.info(f"Resend API 状态码: {response.status_code}, 响应: {response.text}")
                
                if response.status_code == 200:
                    logger.info(f"邮件发送成功到: {email}")
                    return True
                else:
                    logger.error(f"发送邮件失败: 状态码={response.status_code}, 响应={response.text}, API密钥前10位: {self.api_key[:10] if self.api_key and len(self.api_key) > 10 else '无效密钥'}")
                    return False
            except requests.RequestException as e:
                logger.error(f"HTTP请求发送失败: {str(e)}", exc_info=True)
                return False

        except Exception as e:
            logger.error(f"发送邮件时发生异常: {str(e)}", exc_info=True)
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
                # 确保从环境变量获取正确的API密钥
                api_key = os.environ.get("AINOVEL_RESEND_API_KEY", "")
                api_key = api_key.strip('"\'') if api_key else ""
                
                logger.info(f"初始化邮件服务单例，API密钥长度: {len(api_key)}")
                email_service = EmailService(api_key=api_key)
    
    return email_service 