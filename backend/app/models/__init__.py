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
    
    # 作品基本信息三个核心字段
    work_name = Column(String(255), nullable=False, comment="作品名称")
    novel_genre = Column(String(50), nullable=False, comment="小说类型") 
    writing_style = Column(String(50), nullable=False, comment="写作风格")
    
    # 扩展信息字段(JSON格式，支持未来扩展)
    basic_info_extra = Column(JSON, default={}, comment="基本信息扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    user = relationship("User", back_populates="works")
    worldbuilding = relationship("WorkWorldBuilding", back_populates="work", uselist=False, cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        """
        初始化作品模型，自动生成哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)

class WorkWorldBuilding(Base):
    """作品世界观构建模型"""
    __tablename__ = "work_worldbuilding"

    id = Column(Integer, primary_key=True, index=True)
    work_id = Column(String(6), ForeignKey("works.id"), nullable=False, unique=True, index=True)
    
    # 四个核心世界观字段
    environment_setting = Column(Text, comment="环境设定")
    social_structure = Column(Text, comment="社会结构")
    rule_system = Column(Text, comment="规则体系")
    historical_background = Column(Text, comment="历史背景")
    
    # 扩展字段(JSON格式，支持未来添加更多世界观要素)
    worldbuilding_extra = Column(JSON, default={}, comment="世界观扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    work = relationship("Work", back_populates="worldbuilding")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self):
        return f"<WorkWorldBuilding(id={self.id}, work_id={self.work_id})>"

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

# ===================== DeepSeek 相关模型 =====================

class CallType(str, enum.Enum):
    """DeepSeek调用类型枚举"""
    INSPIRATION = "inspiration"          # 小说灵感生成
    WORLDBUILDING_INSPIRATION = "worldbuilding_inspiration"  # 世界观灵感生成
    OUTLINE_MAIN = "outline_main"        # 主大纲生成  
    OUTLINE_CHAPTER = "outline_chapter"  # 章节细纲生成
    CHARACTER_CREATE = "character_create"  # 角色创建
    CHARACTER_DEVELOP = "character_develop"  # 角色发展
    WORLDBUILDING = "worldbuilding"      # 世界观构建
    WRITING_ASSIST = "writing_assist"    # 写作辅助
    PLOT_DEVELOP = "plot_develop"        # 情节发展
    DIALOGUE = "dialogue"                # 对话生成
    OTHER = "other"                      # 其他类型

class PromptTemplate(Base):
    """提示词模板配置表"""
    __tablename__ = "prompt_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    call_type = Column(Enum(CallType), nullable=False, unique=True, index=True)
    name = Column(String(100), nullable=False, comment="模板名称")
    description = Column(String(500), comment="模板描述")
    system_prompt = Column(Text, nullable=False, comment="系统提示词")
    user_prompt_template = Column(Text, nullable=False, comment="用户提示词模板，可使用{user_input}等占位符")
    max_tokens = Column(Integer, default=2048, comment="最大token数")
    temperature = Column(Float, default=0.7, comment="温度参数")
    is_active = Column(Boolean, default=True, comment="是否启用")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    def __repr__(self):
        return f"<PromptTemplate(call_type={self.call_type}, name={self.name})>"

class DeepSeekSession(Base):
    """DeepSeek会话管理表，用于保持上下文连续性"""
    __tablename__ = "deepseek_sessions"
    
    id = Column(String(32), primary_key=True, index=True)  # 使用UUID作为会话ID
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    call_type = Column(Enum(CallType), nullable=False, index=True)
    session_name = Column(String(200), comment="会话名称，用户可自定义")
    context_data = Column(JSON, comment="会话上下文数据")
    is_active = Column(Boolean, default=True, comment="会话是否活跃")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    calls = relationship("DeepSeekCall", back_populates="session", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        """初始化会话，自动生成会话ID"""
        if 'id' not in kwargs:
            import uuid
            kwargs['id'] = uuid.uuid4().hex
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<DeepSeekSession(id={self.id}, user_id={self.user_id}, call_type={self.call_type})>"

class DeepSeekCall(Base):
    """DeepSeek API调用历史记录表"""
    __tablename__ = "deepseek_calls"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(32), ForeignKey("deepseek_sessions.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    call_type = Column(Enum(CallType), nullable=False, index=True)
    user_input = Column(Text, nullable=False, comment="用户输入内容")
    system_prompt = Column(Text, comment="使用的系统提示词")
    final_prompt = Column(Text, comment="发送给DeepSeek的最终提示词")
    response = Column(Text, comment="DeepSeek API响应内容")
    tokens_used = Column(Integer, comment="使用的token数量")
    cost = Column(Float, comment="调用成本")
    error_message = Column(Text, comment="错误信息（如果有）")
    is_success = Column(Boolean, default=True, comment="调用是否成功")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # 关系
    session = relationship("DeepSeekSession", back_populates="calls")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self):
        return f"<DeepSeekCall(id={self.id}, session_id={self.session_id}, call_type={self.call_type})>" 