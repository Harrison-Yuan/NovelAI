"""
模型包初始化
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float, Enum, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from sqlalchemy.sql import func
import enum
from sqlalchemy.ext.declarative import declarative_base
from app.utils.id_generator import generate_unique_hash_id

# 定义枚举类型
class ActionType(str, Enum):
    """操作类型枚举"""
    CREATE = "create"     # 创建资源
    READ = "read"         # 读取资源
    UPDATE = "update"     # 更新资源
    DELETE = "delete"     # 删除资源
    LOGIN = "login"       # 用户登录
    LOGOUT = "logout"     # 用户登出
    REGISTER = "register" # 用户注册
    UPLOAD = "upload"     # 上传文件
    DOWNLOAD = "download" # 下载文件
    OTHER = "other"       # 其他操作

class ResourceType(str, Enum):
    """资源类型枚举"""
    USER = "user"         # 用户
    WORK = "work"         # 作品
    CHARACTER = "character" # 角色
    OUTLINE = "outline"   # 大纲
    MATERIAL = "material" # 素材
    WORLDBUILDING = "worldbuilding" # 世界观
    FILE = "file"         # 文件
    PAYMENT = "payment"   # 支付
    SUBSCRIPTION = "subscription" # 订阅
    OTHER = "other"       # 其他资源

# 使用本地Base
Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)
    name = Column(String(255))
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    works = relationship("Work", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")

class Work(Base):
    __tablename__ = "works"

    id = Column(String(6), primary_key=True, index=True)  # 使用6位字符串作为ID
    title = Column(String(255), nullable=False)
    type = Column(String(50), nullable=False)
    style = Column(String(50), nullable=False)
    concept = Column(Text)
    outline = Column(Text)
    content = Column(Text)
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="works")
    
    def __init__(self, **kwargs):
        """
        初始化作品模型，自动生成哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)

class PaymentStatus(enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"

class PaymentMethod(enum.Enum):
    ALIPAY = "alipay"
    WECHAT = "wechat"

class SubscriptionPlan(enum.Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"

class BillingCycle(enum.Enum):
    MONTHLY = "monthly"
    YEARLY = "yearly"

class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    payment_method = Column(Enum(PaymentMethod))
    amount = Column(Float, nullable=False)
    transaction_id = Column(String(128), nullable=True, unique=True)
    order_id = Column(String(128), nullable=False, unique=True)
    status = Column(Enum(PaymentStatus), default=PaymentStatus.PENDING)
    callback_data = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    plan = Column(Enum(SubscriptionPlan), default=SubscriptionPlan.FREE)
    billing_cycle = Column(Enum(BillingCycle), default=BillingCycle.MONTHLY)
    start_date = Column(DateTime(timezone=True), server_default=func.now())
    end_date = Column(DateTime(timezone=True), nullable=False)
    is_active = Column(Boolean, default=True)
    auto_renew = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class AuditLog(Base):
    """审计日志模型"""
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(50), nullable=False)  # 操作类型，使用ActionType的值
    resource_type = Column(String(50), nullable=False)  # 资源类型，使用ResourceType的值
    resource_id = Column(String(50), nullable=True)  # 资源ID，可能是整数或UUID
    details = Column(JSON, nullable=True)  # 详细信息，JSON格式
    ip_address = Column(String(50), nullable=True)  # IP地址
    user_agent = Column(String(255), nullable=True)  # User-Agent
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # 与用户的关系
    user = relationship("User", back_populates="audit_logs")
    
    def __repr__(self):
        return f"<AuditLog(id={self.id}, user_id={self.user_id}, action={self.action}, resource_type={self.resource_type})>" 