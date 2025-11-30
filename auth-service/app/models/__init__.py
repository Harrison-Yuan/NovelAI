"""
简化的模型定义 - 仅包含登录功能所需的User模型
使用 6 位 UUID 作为用户 ID
"""
from sqlalchemy import Column, String, DateTime, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from sqlalchemy.ext.declarative import declarative_base
from nanoid import generate

Base = declarative_base()

def generate_user_id() -> str:
    """生成 6 位用户 ID（使用 nanoid）"""
    # 使用自定义字符集，避免容易混淆的字符（0, O, I, l）
    # 生成 6 位 ID，使用 URL 安全的字符集
    return generate('0123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz', 6)

class User(Base):
    """用户模型 - 使用 6 位 UUID 作为主键"""
    __tablename__ = "users"

    id = Column(String(6), primary_key=True, default=generate_user_id, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)
    name = Column(String(255))
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

