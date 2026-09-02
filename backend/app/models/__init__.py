"""
模型包初始化
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float, Enum, JSON, UniqueConstraint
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

class RefreshToken(Base):
    """刷新令牌（服务端存储，支持吊销与轮换）

    服务端只存 SHA256 哈希，明文不落库；轮换时旧 token 记录 replaced_by_id，
    被轮换的旧 token 再次使用视为泄露，吊销该用户全部令牌（reuse detection）。
    """
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    device_name = Column(String(255), default="")
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    replaced_by_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


class DeviceAuthSession(Base):
    """设备授权会话（RFC 8628 Device Authorization Grant）

    桌面端请求设备授权后，用户在浏览器登录并确认，桌面端轮询换发 token。
    - device_code：仅存 SHA256 哈希（客户端凭证，换 token 用）
    - user_code：明文短码（用户在网页输入/URL 携带）
    - 10 分钟过期、一次性、attempts 防暴力猜测
    """
    __tablename__ = "device_auth_sessions"

    id = Column(Integer, primary_key=True, index=True)
    device_code_hash = Column(String(128), unique=True, nullable=False, index=True)
    user_code = Column(String(16), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(16), default="pending")  # pending/authorized/used/expired/denied
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    authorized_at = Column(DateTime, nullable=True)

    user = relationship("User", foreign_keys=[user_id])


class WechatLoginSession(Base):
    """微信扫码登录会话

    扫码登录采用 Casdoor 同款流程：
    - POST /auth/wechat/qrcode 创建会话（state 同时作为轮询标识）
    - 微信扫码确认后回调 /auth/wechat/callback，服务端换取 openid 并关联用户
    - 前端轮询 /auth/wechat/status/{session_id}，确认后换发 token
    """
    __tablename__ = "wechat_login_sessions"

    id = Column(Integer, primary_key=True, index=True)
    state = Column(String(64), unique=True, nullable=False, index=True)  # 微信 state（会话标识）
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # bind 模式预填目标用户；login 模式回调后填充
    mode = Column(String(8), default="login")  # login（扫码登录）/ bind（绑定到已登录账号）
    status = Column(String(16), default="pending")  # pending/confirmed/used/expired
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


class UserOAuthBinding(Base):
    """第三方登录绑定关系（微信 openid 等）

    支持一个用户绑定多个第三方账号；第三方用户唯一标识（provider + provider_user_id）不可重复。
    """
    __tablename__ = "user_oauth_bindings"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id", name="uq_oauth_provider_user"),
        UniqueConstraint("user_id", "provider", name="uq_oauth_user_provider"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    provider = Column(String(32), nullable=False, comment="第三方平台：wechat/qq 等")
    provider_user_id = Column(String(128), nullable=False, comment="第三方平台用户唯一ID（如微信 openid）")
    provider_username = Column(String(255), nullable=True, comment="第三方平台昵称")
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


class UserLocalProject(Base):
    """账号与本地作品的绑定（账号确认该账号可打开的本地项目）

    作品始终是本地文件系统项目（project_path 指向磁盘上的项目目录），
    账号只负责确认"该账号应该打开哪些本地作品"。打开/导入项目时自动绑定。
    """
    __tablename__ = "user_local_projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    project_path = Column(String(1024), nullable=False, index=True)
    work_id = Column(String(64), nullable=True)
    work_name = Column(String(255), nullable=True)
    last_opened_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])

class Work(Base):
    __tablename__ = "works"

    id = Column(String(6), primary_key=True, index=True)  # 使用6位字符串作为ID
    
    # 作品基本信息核心字段
    work_name = Column(String(255), nullable=False, comment="作品名称")
    novel_genre = Column(String(50), nullable=False, comment="小说类型") 
    writing_style = Column(String(50), nullable=False, comment="写作风格")
    core_selling_point = Column(String(500), nullable=True, comment="核心卖点")
    target_audience = Column(String(500), nullable=True, comment="目标读者")
    protagonist_archetype = Column(String(500), nullable=True, comment="主角原型")
    core_theme = Column(String(500), nullable=True, comment="核心主题")
    cover_image = Column(String(500), nullable=True, comment="封面图片URL")
    
    # 大纲模板关联（作品可以选择一个模板作为参考）
    outline_template_id = Column(String(6), ForeignKey("outlines.id"), nullable=True, comment="关联的大纲模板ID")
    
    # 扩展信息字段(JSON格式，支持未来扩展)
    basic_info_extra = Column(JSON, default={}, comment="基本信息扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    user = relationship("User", back_populates="works")
    worldbuilding = relationship("WorkWorldBuilding", back_populates="work", uselist=False, cascade="all, delete-orphan")
    volumes = relationship("Volume", back_populates="work", cascade="all, delete-orphan")
    chapters = relationship("Chapter", back_populates="work", cascade="all, delete-orphan")
    # 关联的大纲模板（多个作品可以使用同一个模板）
    outline_template = relationship("Outline", foreign_keys=[outline_template_id], uselist=False)
    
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
    work_id = Column(String(36), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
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
    """DeepSeek API调用类型枚举"""
    INSPIRATION = "inspiration"          # 小说灵感生成
    WORLDBUILDING_INSPIRATION = "worldbuilding_inspiration"  # 世界观灵感生成
    OUTLINE_MAIN = "outline_main"        # 主大纲生成  
    OUTLINE_CHAPTER = "outline_chapter"  # 章节细纲生成
    OUTLINE_STREAM = "outline_stream"    # 流式大纲生成
    OUTLINE_GENERATION = "outline_generation"  # 大纲生成（通用）
    CHARACTER_CREATE = "character_create"  # 角色创建
    CHARACTER_DEVELOP = "character_develop"  # 角色发展
    WORLDBUILDING = "worldbuilding"      # 世界观构建
    WRITING_ASSIST = "writing_assist"    # 写作辅助
    PLOT_DEVELOP = "plot_develop"        # 情节发展
    DIALOGUE = "dialogue"                # 对话生成
    WORK_TITLE = "work_title"            # 作品名称生成
    PROTAGONIST_ARCHETYPE = "protagonist_archetype"  # 主角原型生成
    CORE_THEME = "core_theme"            # 核心主题生成
    CORE_CONFLICT = "core_conflict"      # 核心冲突生成
    MAIN_PLOT_CONFLICT = "main_plot_conflict"  # 主线冲突生成
    EPISODIC_CONFLICT = "episodic_conflict"    # 情景冲突生成
    INTERNAL_CONFLICT = "internal_conflict"    # 内在冲突生成
    OTHER = "other"                      # 其他类型

class PromptTemplate(Base):
    """提示词模板配置表"""
    __tablename__ = "prompt_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    call_type = Column(Enum(CallType), nullable=False, index=True)
    name = Column(String(100), nullable=False, comment="模板名称")
    description = Column(String(500), comment="模板描述")
    system_prompt = Column(Text, nullable=False, comment="系统提示词")
    user_prompt_template = Column(Text, nullable=False, comment="用户提示词模板，可使用{user_input}等占位符")
    max_tokens = Column(Integer, default=2048, comment="最大token数")
    temperature = Column(Float, default=0.7, comment="温度参数")
    is_active = Column(Boolean, default=True, comment="是否启用")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True, comment="用户ID，为空表示系统默认模板")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # 添加用户关系
    user = relationship("User", foreign_keys=[user_id])
    
    # 添加复合唯一约束：同一用户的同一类型只能有一个模板
    __table_args__ = (
        # 对于用户模板，call_type + user_id 必须唯一
        # 对于系统模板（user_id为NULL），call_type 必须唯一
        # 这里我们使用数据库级别的约束来处理
    )
    
    def __repr__(self):
        return f"<PromptTemplate(call_type={self.call_type}, name={self.name}, user_id={self.user_id})>"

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

# ===================== 角色、大纲、素材模型 =====================

class CharacterCategory(Base):
    """角色分类模型"""
    __tablename__ = "character_categories"
    
    id = Column(String(6), primary_key=True, index=True)  # 6位哈希ID
    name = Column(String(255), nullable=False, comment="分类名称")
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=True, index=True, comment="所属作品ID")
    order = Column(Integer, default=0, comment="排序顺序")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    characters = relationship("Character", back_populates="category", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<CharacterCategory(id={self.id}, name={self.name}, user_id={self.user_id})>"

class Character(Base):
    """角色模型"""
    __tablename__ = "characters"
    
    id = Column(String(6), primary_key=True, index=True)  # 6位哈希ID
    name = Column(String(255), nullable=False, comment="角色名称")
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=True, index=True, comment="所属作品ID")
    category_id = Column(String(6), ForeignKey("character_categories.id"), nullable=True, index=True, comment="所属分类ID")
    
    # 角色基本信息
    description = Column(Text, comment="角色描述")
    personality = Column(Text, comment="性格特征")
    background = Column(Text, comment="背景故事")
    appearance = Column(Text, comment="外貌特征")
    other = Column(Text, comment="其他信息")
    
    # 角色元数据
    character_relationship = Column(String(50), comment="与主角的关系: Mentor, Enemy, Family, Lover等")
    character_status = Column(String(50), comment="当前状态: Alive, Deceased, Missing")
    
    # 扩展字段(JSON格式，支持未来扩展)
    character_extra = Column(JSON, default={}, comment="角色扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    category = relationship("CharacterCategory", foreign_keys=[category_id], back_populates="characters")
    chapter_mentions = relationship("ChapterCharacter", back_populates="character", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        """
        初始化角色模型，自动生成6位哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Character(id={self.id}, name={self.name}, user_id={self.user_id})>"

class CharacterRelationship(Base):
    """已退役：手填角色关系的唯一存储是世界圣经的角色条目
    （Character.relationships，API 在 app/api/endpoints/characters_new.py）。

    这张表留着只会诱使有人再挂一条读端上来 —— 图谱读不到它、面板写不进圣经，
    两条线各自空转了很久。表本身仍在数据库里（不迁移历史数据），但 ORM 模型
    与端点已删除。
    """

    __tablename__ = "character_relationships"
    
    id = Column(String(6), primary_key=True, index=True)  # 6位哈希ID
    work_id = Column(String(6), ForeignKey("works.id"), nullable=False, index=True, comment="所属作品ID")
    
    # 关系双方
    source_character_id = Column(String(6), ForeignKey("characters.id"), nullable=False, index=True, comment="源角色ID")
    target_character_id = Column(String(6), ForeignKey("characters.id"), nullable=False, index=True, comment="目标角色ID")
    
    # 关系类型和描述
    relationship_type = Column(String(50), comment="关系类型: family, friend, enemy, mentor, lover, other")
    relationship_label = Column(String(100), comment="关系标签，如：父子、师徒、情侣")
    description = Column(Text, comment="关系详细描述")
    
    # 关系属性
    strength = Column(Integer, default=5, comment="关系强度 1-10")
    is_bidirectional = Column(Boolean, default=True, comment="是否双向关系")
    
    # AI 自动识别标记
    is_auto_detected = Column(Boolean, default=False, comment="是否由AI自动识别")
    confidence_score = Column(Float, comment="AI识别的置信度 0-1")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    source_character = relationship("Character", foreign_keys=[source_character_id])
    target_character = relationship("Character", foreign_keys=[target_character_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<CharacterRelationship(id={self.id}, source={self.source_character_id}, target={self.target_character_id})>"

class Outline(Base):
    """大纲模板模型（独立存在，不属于任何作品）"""
    __tablename__ = "outlines"
    
    id = Column(String(6), primary_key=True, index=True)  # 使用6位字符串作为ID
    title = Column(String(255), nullable=False, comment="大纲标题")
    
    # 大纲结构数据
    structure = Column(JSON, nullable=False, comment="大纲结构数据")
    generation_prompt = Column(Text, comment="生成提示词")
    generation_context = Column(JSON, default={}, comment="生成上下文数据")
    
    # 扩展字段(JSON格式，支持未来扩展)
    outline_extra = Column(JSON, default={}, comment="大纲扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Outline(id={self.id}, title='{self.title}')>"

class Material(Base):
    """素材模型"""
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, comment="素材名称")
    work_id = Column(String(36), ForeignKey("works.id", ondelete="CASCADE"), nullable=True, index=True, comment="所属作品ID")
    
    # 素材内容
    content = Column(Text, comment="素材内容")
    type = Column(String(50), comment="素材类型")
    tags = Column(JSON, default=[], comment="标签列表")
    
    # 扩展字段
    material_extra = Column(JSON, default={}, comment="素材扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    
    def __repr__(self):
        return f"<Material(id={self.id}, name={self.name}, user_id={self.user_id})>"


class Volume(Base):
    """卷模型"""
    __tablename__ = "volumes"
    
    id = Column(String(6), primary_key=True, index=True)  # 使用6位字符串作为ID
    work_id = Column(String(36), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, index=True, comment="所属作品ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="所有者用户ID")
    title = Column(String(255), nullable=False, comment="卷标题")
    order = Column(Integer, nullable=False, comment="卷顺序")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    work = relationship("Work", back_populates="volumes", foreign_keys=[work_id])
    user = relationship("User", foreign_keys=[user_id])
    chapters = relationship("Chapter", back_populates="volume", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        """
        初始化卷模型，自动生成哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Volume(id={self.id}, work_id={self.work_id}, title={self.title})>"

class Chapter(Base):
    """章节模型"""
    __tablename__ = "chapters"
    
    id = Column(String(6), primary_key=True, index=True)  # 使用6位字符串作为ID
    work_id = Column(String(36), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, index=True, comment="所属作品ID")
    volume_id = Column(String(6), ForeignKey("volumes.id"), nullable=True, index=True, comment="所属卷ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="所有者用户ID")
    title = Column(String(255), nullable=False, comment="章节标题")
    content = Column(Text, default="", comment="章节内容")
    order = Column(Integer, nullable=False, comment="章节在全书中的顺序")
    order_in_volume = Column(Integer, nullable=False, default=1, comment="章节在卷内的顺序")
    word_count = Column(Integer, default=0, comment="字数统计")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    work = relationship("Work", back_populates="chapters", foreign_keys=[work_id])
    volume = relationship("Volume", back_populates="chapters", foreign_keys=[volume_id])
    user = relationship("User", foreign_keys=[user_id])
    character_mentions = relationship("ChapterCharacter", back_populates="chapter", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        """
        初始化章节模型，自动生成哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Chapter(id={self.id}, work_id={self.work_id}, title={self.title})>"

class ChapterCharacter(Base):
    """章节-角色关联模型（记录角色在哪些章节中出现）"""
    __tablename__ = "chapter_characters"
    
    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(String(6), ForeignKey("chapters.id"), nullable=False, index=True, comment="章节ID")
    character_id = Column(String(6), ForeignKey("characters.id"), nullable=False, index=True, comment="角色ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # 关系
    chapter = relationship("Chapter", back_populates="character_mentions")
    character = relationship("Character", back_populates="chapter_mentions")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self):
        return f"<ChapterCharacter(chapter_id={self.chapter_id}, character_id={self.character_id})>"


# ======================== 矛盾体系模型 ========================

class Conflict(Base):
    """矛盾模型"""
    __tablename__ = "conflicts"
    
    id = Column(String(6), primary_key=True, index=True)
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    
    # 基本信息
    name = Column(String(255), nullable=False, comment="矛盾名称")
    type = Column(String(20), nullable=False, comment="矛盾类型: main/sub/micro")
    category = Column(String(50), comment="矛盾分类: person_vs_person等")
    
    # 矛盾内容
    description = Column(Text, comment="矛盾描述")
    root_cause = Column(Text, comment="根本原因")
    stakes = Column(Text, comment="利害关系")
    goal_a = Column(Text, comment="一方的目标")
    goal_b = Column(Text, comment="另一方的目标")
    
    # 参与方 (JSON格式)
    participants = Column(JSON, default={"character_ids": [], "faction_ids": []}, comment="参与方")
    
    # 状态
    intensity = Column(Integer, default=5, comment="强度等级 1-10")
    status = Column(String(20), default="brewing", comment="状态: brewing/active/escalating/resolving/resolved")
    
    # 时间线
    introduced_at = Column(String(6), comment="引入章节ID")
    resolved_at = Column(String(6), comment="解决章节ID")
    resolution = Column(Text, comment="解决方式")
    
    # 关联
    parent_conflict_id = Column(String(6), comment="父矛盾ID")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Conflict(id={self.id}, name={self.name}, user_id={self.user_id})>"


class ConflictMoment(Base):
    """矛盾关键时刻模型"""
    __tablename__ = "conflict_moments"
    
    id = Column(String(6), primary_key=True, index=True)
    conflict_id = Column(String(6), ForeignKey("conflicts.id"), nullable=False, index=True)
    chapter_id = Column(String(6), ForeignKey("chapters.id"), nullable=False, index=True)
    
    # 事件信息
    event_description = Column(Text, comment="事件描述")
    intensity_before = Column(Integer, comment="之前强度")
    intensity_after = Column(Integer, comment="之后强度")
    is_turning_point = Column(Boolean, default=False, comment="是否转折点")
    
    # 内容定位 (JSON格式)
    content_blocks = Column(JSON, comment="内容块定位")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # 关系
    conflict = relationship("Conflict", foreign_keys=[conflict_id])
    chapter = relationship("Chapter", foreign_keys=[chapter_id])
    user = relationship("User", foreign_keys=[user_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<ConflictMoment(id={self.id}, conflict_id={self.conflict_id})>"


class ConflictRelationship(Base):
    """矛盾关系模型"""
    __tablename__ = "conflict_relationships"
    
    id = Column(String(6), primary_key=True, index=True)
    conflict_a_id = Column(String(6), ForeignKey("conflicts.id"), nullable=False, index=True)
    conflict_b_id = Column(String(6), ForeignKey("conflicts.id"), nullable=False, index=True)
    relationship_type = Column(String(20), nullable=False, comment="关系类型: triggers/contains/conflicts_with/supports")
    strength = Column(Integer, default=5, comment="关系强度 1-10")
    description = Column(Text, comment="关系描述")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # 关系
    conflict_a = relationship("Conflict", foreign_keys=[conflict_a_id])
    conflict_b = relationship("Conflict", foreign_keys=[conflict_b_id])
    user = relationship("User", foreign_keys=[user_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<ConflictRelationship(id={self.id}, type={self.relationship_type})>"


# ======================== 情节体系模型 ========================

class Plot(Base):
    """情节线模型"""
    __tablename__ = "plots"
    
    id = Column(String(6), primary_key=True, index=True)
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    
    # 基本信息
    name = Column(String(255), nullable=False, comment="情节线名称")
    type = Column(String(20), nullable=False, comment="情节类型: main/sub/background")
    description = Column(Text, comment="情节描述")
    
    # 情节状态
    status = Column(String(20), default="planning", comment="状态: planning/ongoing/completed")
    
    # 时间线
    start_chapter_id = Column(String(6), comment="开始章节ID")
    end_chapter_id = Column(String(6), comment="结束章节ID")
    
    # 涉及元素 (JSON格式)
    characters = Column(JSON, default=[], comment="涉及角色ID列表")
    locations = Column(JSON, default=[], comment="涉及地点ID列表")
    
    # 关联矛盾 (JSON格式)
    drives_conflicts = Column(JSON, default=[], comment="推动的矛盾ID列表")
    resolves_conflicts = Column(JSON, default=[], comment="解决的矛盾ID列表")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Plot(id={self.id}, name={self.name}, user_id={self.user_id})>"


class PlotEvent(Base):
    """情节事件模型"""
    __tablename__ = "plot_events"
    
    id = Column(String(6), primary_key=True, index=True)
    plot_id = Column(String(6), ForeignKey("plots.id"), nullable=False, index=True)
    chapter_id = Column(String(6), ForeignKey("chapters.id"), nullable=False, index=True)
    
    # 事件信息
    event_description = Column(Text, comment="事件描述")
    event_type = Column(String(20), comment="事件类型: introduction/development/climax/resolution")
    is_turning_point = Column(Boolean, default=False, comment="是否转折点")
    
    # 关联矛盾 (JSON格式)
    related_conflicts = Column(JSON, default=[], comment="相关矛盾ID列表")
    conflict_actions = Column(JSON, default=[], comment="对矛盾的影响")
    
    # 内容定位 (JSON格式)
    content_blocks = Column(JSON, comment="内容块定位")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # 关系
    plot = relationship("Plot", foreign_keys=[plot_id])
    chapter = relationship("Chapter", foreign_keys=[chapter_id])
    user = relationship("User", foreign_keys=[user_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<PlotEvent(id={self.id}, plot_id={self.plot_id})>"


class PlotConflictAssociation(Base):
    """情节-矛盾关联模型"""
    __tablename__ = "plot_conflict_associations"
    
    id = Column(String(6), primary_key=True, index=True)
    plot_id = Column(String(6), ForeignKey("plots.id"), nullable=False, index=True)
    conflict_id = Column(String(6), ForeignKey("conflicts.id"), nullable=False, index=True)
    association_type = Column(String(20), nullable=False, comment="关联类型: drives/resolves/affected_by")
    strength = Column(Integer, default=5, comment="关联强度 1-10")
    description = Column(Text, comment="关联描述")
    
    # 时间范围
    start_chapter_id = Column(String(6), comment="开始章节ID")
    end_chapter_id = Column(String(6), comment="结束章节ID")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # 关系
    plot = relationship("Plot", foreign_keys=[plot_id])
    conflict = relationship("Conflict", foreign_keys=[conflict_id])
    user = relationship("User", foreign_keys=[user_id])
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<PlotConflictAssociation(id={self.id}, type={self.association_type})>"

class WorkConflictSystem(Base):
    """作品矛盾体系模型"""
    __tablename__ = "work_conflict_systems"
    
    id = Column(Integer, primary_key=True, index=True)
    work_id = Column(String(36), ForeignKey("works.id", ondelete="CASCADE"), nullable=False, unique=True, index=True, comment="所属作品ID")
    
    # 核心冲突
    core_conflict = Column(Text, comment="核心冲突描述")
    core_conflict_theme = Column(String(50), comment="核心冲突主题")
    
    # 主线冲突
    main_plot_conflicts = Column(JSON, default=[], comment="主线冲突列表")
    
    # 情景冲突
    episodic_conflicts = Column(JSON, default=[], comment="情景冲突列表")
    
    # 内在冲突
    internal_conflicts = Column(JSON, default=[], comment="内在冲突列表")
    
    # 故事结构中的冲突设置
    story_structure = Column(JSON, default={}, comment="故事结构冲突设置")
    
    # 矛盾分布策略
    conflict_distribution = Column(JSON, default={}, comment="矛盾在章节中的分布策略")
    
    # 扩展字段
    conflict_extra = Column(JSON, default={}, comment="矛盾体系扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    work = relationship("Work", foreign_keys=[work_id])
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self):
        return f"<WorkConflictSystem(id={self.id}, work_id={self.work_id}, user_id={self.user_id})>"

# ===================== 设定模型 =====================

class SettingCategory(Base):
    """设定分类模型"""
    __tablename__ = "setting_categories"
    
    id = Column(String(6), primary_key=True, index=True)  # 6位哈希ID
    name = Column(String(255), nullable=False, comment="分类名称")
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=True, index=True, comment="所属作品ID")
    order = Column(Integer, default=0, comment="排序顺序")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    settings = relationship("Setting", back_populates="category", cascade="all, delete-orphan")
    
    def __init__(self, **kwargs):
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<SettingCategory(id={self.id}, name={self.name}, user_id={self.user_id})>"

class Setting(Base):
    """设定模型"""
    __tablename__ = "settings"
    
    id = Column(String(6), primary_key=True, index=True)  # 6位哈希ID
    name = Column(String(255), nullable=False, comment="设定名称")
    work_id = Column(String(6), ForeignKey("works.id", ondelete="CASCADE"), nullable=True, index=True, comment="所属作品ID")
    category_id = Column(String(6), ForeignKey("setting_categories.id"), nullable=True, index=True, comment="所属分类ID")
    
    # 设定内容
    content = Column(Text, comment="设定内容")
    
    # 扩展字段(JSON格式，支持未来扩展)
    setting_extra = Column(JSON, default={}, comment="设定扩展字段")
    
    # 元数据
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    user = relationship("User", foreign_keys=[user_id])
    work = relationship("Work", foreign_keys=[work_id])
    category = relationship("SettingCategory", foreign_keys=[category_id], back_populates="settings")
    
    def __init__(self, **kwargs):
        """
        初始化设定模型，自动生成6位哈希ID
        
        Args:
            **kwargs: 模型属性
        """
        if 'id' not in kwargs:
            kwargs['id'] = generate_unique_hash_id()
        super().__init__(**kwargs)
    
    def __repr__(self):
        return f"<Setting(id={self.id}, name={self.name}, user_id={self.user_id})>"
# ===================== 圈子（创作者社区）模型 =====================

class CommunityPost(Base):
    """圈子帖子（创作者社区：交流/反馈/建议）

    - category: chat（交流）/ feedback（反馈）/ suggestion（建议）
    - status: 仅 feedback/suggestion 使用，pending → adopted/fixed（产品反馈闭环）
    """
    __tablename__ = "community_posts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    category = Column(String(16), nullable=False, index=True, comment="chat/feedback/suggestion")
    title = Column(String(120), nullable=False, comment="标题")
    content = Column(Text, nullable=False, comment="正文")
    extra = Column(JSON, default={}, comment="补充字段（反馈的期望/复现步骤/截图等）")

    # 反馈闭环状态（仅 feedback/suggestion）
    status = Column(String(16), default="pending", comment="pending/adopted/fixed")

    # 冗余计数（避免每次 count 查询）
    like_count = Column(Integer, default=0, comment="点赞数")
    comment_count = Column(Integer, default=0, comment="评论数")

    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


class CommunityComment(Base):
    """圈子帖子评论"""
    __tablename__ = "community_comments"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("community_posts.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    post = relationship("CommunityPost", foreign_keys=[post_id])
    user = relationship("User", foreign_keys=[user_id])


class CommunityPostLike(Base):
    """圈子帖子点赞（唯一约束防重复赞）"""
    __tablename__ = "community_post_likes"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("community_posts.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("post_id", "user_id", name="uq_community_post_like"),
    )


# 任务列表模型
from app.models.task_list import TaskList

__all__ = ['Base', 'User', 'Work', 'TaskList']
