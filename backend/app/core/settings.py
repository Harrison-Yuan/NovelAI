import os
import json
from pathlib import Path
from functools import lru_cache
from typing import Any, Dict, List, Optional, Union, TypeVar, Generic, cast
from dotenv import load_dotenv

# 在开始之前加载.env文件
# 使用绝对路径定位 .env，确保无论 CWD 如何都能找到
_env_path = Path(__file__).resolve().parent.parent.parent / '.env'
if _env_path.exists():
    load_dotenv(_env_path)
else:
    # 兼容旧行为：尝试 CWD 的 .env
    load_dotenv('.env')

# 延迟导入 logger 以避免循环导入
def _get_settings_logger():
    """延迟获取logger，避免循环导入"""
    try:
        from app.core.logging_config import get_logger
        return get_logger(__name__)
    except ImportError:
        # 如果logging_config还未初始化，使用简单的print
        class SimpleLogger:
            def warning(self, msg): print(f"WARNING: {msg}")
            def info(self, msg): print(f"INFO: {msg}")
        return SimpleLogger()

# 泛型类型变量，用于类型安全的配置获取
T = TypeVar('T')

class AppSettings:
    """应用配置类，提供类型安全的配置访问方式"""
    
    def __init__(self):
        """初始化配置，直接从环境变量加载，保持原始变量名"""
        self._settings: Dict[str, Any] = {}
        self._cache: Dict[str, Any] = {}
        
        # 从环境变量加载配置
        self._load_from_env()
        
    def _load_from_env(self) -> None:
        """直接从环境变量加载配置，保持原始变量名，处理字符串值中的引号"""
        for key, value in os.environ.items():
            # 如果是字符串且包含引号，去除引号
            if isinstance(value, str):
                value = value.strip('"\'')
            self._settings[key] = value
            self._cache[key] = value
    
    def _parse_value(self, value: Any, type_hint: type) -> Any:
        """将值按指定类型解析"""
        if value is None:
            return None
            
        if type_hint == bool:
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "y", "t")
            return bool(value)
            
        if type_hint == int:
            if isinstance(value, int):
                return value
            try:
                return int(value)
            except (ValueError, TypeError):
                _get_settings_logger().warning(f"无法将值 '{value}' 转换为整数")
                return 0
                
        if type_hint == float:
            if isinstance(value, float):
                return value
            try:
                return float(value)
            except (ValueError, TypeError):
                _get_settings_logger().warning(f"无法将值 '{value}' 转换为浮点数")
                return 0.0
                
        if type_hint == list or type_hint == List:
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    _get_settings_logger().warning(f"无法将值 '{value}' 解析为JSON列表")
                    return []
            return []
            
        if type_hint == Dict or type_hint == dict:
            if isinstance(value, dict):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    _get_settings_logger().warning(f"无法将值 '{value}' 解析为JSON对象")
                    return {}
            return {}
            
        # 默认返回原值
        return value
    
    def get(self, key: str, default: Optional[T] = None, type_hint: Optional[type] = None) -> T:
        """
        获取配置值，支持类型指定
        :param key: 配置键名
        :param default: 默认值
        :param type_hint: 期望的类型
        :return: 配置值，按指定类型转换
        """
        # 从缓存获取
        if key in self._cache:
            value = self._cache[key]
        else:
            # 从设置获取
            value = self._settings.get(key)
            # 缓存结果
            self._cache[key] = value
            
        # 如果值不存在，返回默认值
        if value is None:
            return cast(T, default)
            
        # 如果指定了类型，尝试转换
        if type_hint is not None:
            value = self._parse_value(value, type_hint)
            # 更新缓存
            self._cache[key] = value
            
        return cast(T, value if value is not None else default)

# 创建单例
@lru_cache(maxsize=1)
def get_settings():
    """获取设置单例"""
    _get_settings_logger().info("创建应用配置单例")
    return AppSettings()

settings = get_settings()

# 直接使用原始环境变量名
# 环境相关常量
ENV = settings.get("ENV", "development", str)
if ENV == "dev":
    ENV = "development"
DEBUG = settings.get("AINOVEL_DEBUG", ENV == "development", bool)

# 项目基本信息
PROJECT_NAME = settings.get("AINOVEL_PROJECT_NAME", "Novel Creation Assistant", str)
VERSION = settings.get("AINOVEL_VERSION", "1.0.0", str)
DESCRIPTION = settings.get("AINOVEL_DESCRIPTION", "An AI-powered novel creation platform", str)
API_V1_STR = settings.get("AINOVEL_API_V1_STR", "/api", str)

# 安全配置
# Auth-Service 接入配置（推荐使用RS256公钥/私钥方案）
AINOVEL_AUTH_SERVICE_URL = settings.get("AINOVEL_AUTH_SERVICE_URL", "http://localhost:8887", str)
AINOVEL_ALGORITHM = settings.get("AINOVEL_ALGORITHM", "RS256", str)  # 默认使用RS256（推荐）
AINOVEL_PUBLIC_KEY = settings.get("AINOVEL_PUBLIC_KEY", None, str)  # 可选，会自动从auth-service获取

# ==================== Casdoor IAM 配置 ====================
# Casdoor 服务地址
CASDOOR_ENDPOINT = settings.get("CASDOOR_ENDPOINT", "https://auth.cosvast.com", str)
# Casdoor 应用配置
CASDOOR_CLIENT_ID = settings.get("CASDOOR_CLIENT_ID", "ea7cb262ed69e145eb37", str)
CASDOOR_CLIENT_SECRET = settings.get("CASDOOR_CLIENT_SECRET", "c1846d7dd4a185e7d6618ed133947c3d7c6ea58f", str)
# Casdoor 组织名称（在 Casdoor 后台创建的组织）
CASDOOR_ORG_NAME = settings.get("CASDOOR_ORG_NAME", "novelai", str)
# Casdoor 应用名称
CASDOOR_APP_NAME = settings.get("CASDOOR_APP_NAME", "application_novelai", str)
# 是否启用 Casdoor（设置为 True 后使用 Casdoor 替代原有 auth-service）
CASDOOR_ENABLED = settings.get("CASDOOR_ENABLED", False, bool)

# 兼容旧配置（不推荐，仅用于HS256算法）
SECRET_KEY = settings.get("AINOVEL_SECRET_KEY", "dev-secret-key-123", str)
ALGORITHM = AINOVEL_ALGORITHM  # 使用新的配置名

ACCESS_TOKEN_EXPIRE_MINUTES = settings.get("AINOVEL_ACCESS_TOKEN_EXPIRE_MINUTES", 60, int)  # 短期 access token（默认 1 小时）
REFRESH_TOKEN_EXPIRE_DAYS = settings.get("AINOVEL_REFRESH_TOKEN_EXPIRE_DAYS", 30, int)  # 长期 refresh token（默认 30 天）
SECURITY_PASSWORD_SALT = settings.get("SECURITY_PASSWORD_SALT", "dev-password-salt", str)

# 数据库配置 - 默认使用 PostgreSQL
# ==================== 用户数据目录配置 ====================

def get_user_data_dir() -> str:
    """获取用户数据目录（跨平台）"""
    import os
    from pathlib import Path
    
    # 优先使用环境变量
    if 'USER_DATA_DIR' in os.environ:
        data_dir = os.environ['USER_DATA_DIR']
    else:
        # 根据操作系统选择默认目录
        if os.name == 'nt':  # Windows
            base_dir = os.environ.get('APPDATA', os.path.expanduser('~'))
        elif os.name == 'posix':  # macOS/Linux
            base_dir = os.path.expanduser('~')
        else:
            base_dir = os.path.expanduser('~')
        
        data_dir = os.path.join(base_dir, '.novelai')
    
    # 确保目录存在
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    return data_dir

USER_DATA_DIR = get_user_data_dir()

# ==================== 数据库配置 ====================

# 数据库类型：sqlite（桌面端） 或 postgresql（服务器端）
DATABASE_TYPE = settings.get("AINOVEL_DATABASE_TYPE", "sqlite", str)

# SQLite 配置（桌面端默认）
if DATABASE_TYPE == "sqlite":
    DATABASE_PATH = os.path.join(USER_DATA_DIR, "novelai.db")
    DATABASE_URL = f"sqlite:///{DATABASE_PATH}"
else:
    # PostgreSQL 配置（服务器端）
    POSTGRES_SERVER = settings.get("AINOVEL_POSTGRES_SERVER", "localhost", str)
    POSTGRES_USER = settings.get("AINOVEL_POSTGRES_USER", "ainovel", str)
    POSTGRES_PASSWORD = settings.get("AINOVEL_POSTGRES_PASSWORD", "password", str)
    POSTGRES_DB = settings.get("AINOVEL_POSTGRES_DB", "ainovel", str)
    POSTGRES_PORT = settings.get("AINOVEL_POSTGRES_PORT", 5432, int)
    
    # 自动构建数据库URL
    DATABASE_URL = settings.get(
        "AINOVEL_DATABASE_URL",
        f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_SERVER}:{POSTGRES_PORT}/{POSTGRES_DB}",
        str
    )

# CORS配置
CORS_ORIGINS = settings.get("AINOVEL_CORS_ORIGINS", [
    "http://localhost:5888", 
    "http://127.0.0.1:5888", 
    "http://localhost:5173", 
    "http://127.0.0.1:5173", 
    "http://localhost:8888", 
    "app://.",
    "file://"
], list)
CORS_ALLOW_CREDENTIALS = settings.get("AINOVEL_CORS_ALLOW_CREDENTIALS", True, bool)
CORS_ALLOW_METHODS = settings.get("AINOVEL_CORS_ALLOW_METHODS", ["*"], list)
CORS_ALLOW_HEADERS = settings.get("AINOVEL_CORS_ALLOW_HEADERS", ["*"], list)
CORS_EXPOSE_HEADERS = settings.get("AINOVEL_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# CORS配置 - 生产环境
PROD_CORS_ORIGINS = settings.get("PROD_CORS_ORIGINS", ["https://yourdomain.com"], list)
PROD_CORS_ALLOW_CREDENTIALS = settings.get("PROD_CORS_ALLOW_CREDENTIALS", False, bool)
PROD_CORS_ALLOW_METHODS = settings.get("PROD_CORS_ALLOW_METHODS", ["GET", "POST", "PUT", "DELETE"], list)
PROD_CORS_ALLOW_HEADERS = settings.get("PROD_CORS_ALLOW_HEADERS", ["Authorization", "Content-Type"], list)
PROD_CORS_EXPOSE_HEADERS = settings.get("PROD_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# 当前环境的CORS配置
CORS_ORIGINS = CORS_ORIGINS if ENV == "development" else PROD_CORS_ORIGINS
CORS_ALLOW_CREDENTIALS = CORS_ALLOW_CREDENTIALS if ENV == "development" else PROD_CORS_ALLOW_CREDENTIALS
CORS_ALLOW_METHODS = CORS_ALLOW_METHODS if ENV == "development" else PROD_CORS_ALLOW_METHODS
CORS_ALLOW_HEADERS = CORS_ALLOW_HEADERS if ENV == "development" else PROD_CORS_ALLOW_HEADERS
CORS_EXPOSE_HEADERS = CORS_EXPOSE_HEADERS if ENV == "development" else PROD_CORS_EXPOSE_HEADERS

# 邮件配置
SMTP_SERVER = settings.get("AINOVEL_SMTP_SERVER", "smtp.gmail.com", str)
SMTP_PORT = settings.get("AINOVEL_SMTP_PORT", 587, int)
SMTP_USERNAME = settings.get("AINOVEL_SMTP_USERNAME", "user@example.com", str)
SMTP_PASSWORD = settings.get("AINOVEL_SMTP_PASSWORD", "password", str)
EMAIL_FROM = settings.get("AINOVEL_MAIL_FROM", "noreply@email.cosvast.cn", str)
EMAIL_FROM_NAME = settings.get("AINOVEL_EMAIL_FROM_NAME", "Novel AI", str)
MOCK_EMAIL = settings.get("AINOVEL_MOCK_EMAIL", False, bool)

# 日志配置
LOG_LEVEL = settings.get("AINOVEL_LOG_LEVEL", "WARNING", str)
LOG_FORMAT = settings.get("AINOVEL_LOG_FORMAT", "%(asctime)s - %(name)s - %(levelname)s - %(message)s", str)
LOG_FILE = settings.get("AINOVEL_LOG_FILE", "logs/app.log", str)

# 缓存配置
CACHE_TTL = settings.get("CACHE_TTL", 300, int)  # 缓存有效期5分钟

# 前端URL配置
FRONTEND_URL = settings.get("AINOVEL_FRONTEND_URL", "http://localhost:5888", str)

# 支付宝配置
ALIPAY_APP_ID = settings.get("AINOVEL_ALIPAY_APP_ID", "", str)
ALIPAY_APP_PRIVATE_KEY = settings.get("AINOVEL_ALIPAY_APP_PRIVATE_KEY", "", str)
ALIPAY_ALIPAY_PUBLIC_KEY = settings.get("AINOVEL_ALIPAY_ALIPAY_PUBLIC_KEY", "", str)
ALIPAY_NOTIFY_URL = settings.get("AINOVEL_ALIPAY_NOTIFY_URL", "", str)
ALIPAY_RETURN_URL = settings.get("AINOVEL_ALIPAY_RETURN_URL", "", str)
ALIPAY_SANDBOX = settings.get("AINOVEL_ALIPAY_SANDBOX", True, bool)

# 微信开放平台配置（用于扫码登录）
WECHAT_APP_ID = settings.get("AINOVEL_WECHAT_APP_ID", "", str)
WECHAT_APP_SECRET = settings.get("AINOVEL_WECHAT_APP_SECRET", "", str)

# 微信支付配置
WECHAT_MCH_ID = settings.get("AINOVEL_WECHAT_MCH_ID", "", str)
WECHAT_MCH_PRIVATE_KEY = settings.get("AINOVEL_WECHAT_MCH_PRIVATE_KEY", "", str)
WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER = settings.get("AINOVEL_WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER", "", str)
WECHAT_API_V3_KEY = settings.get("AINOVEL_WECHAT_API_V3_KEY", "", str)
WECHAT_NOTIFY_URL = settings.get("AINOVEL_WECHAT_NOTIFY_URL", "", str)
WECHAT_RETURN_URL = settings.get("AINOVEL_WECHAT_RETURN_URL", "", str)
WECHAT_SANDBOX = settings.get("AINOVEL_WECHAT_SANDBOX", True, bool)
WECHAT_DEBUG = settings.get("AINOVEL_WECHAT_DEBUG", True, bool)

# 订阅计划价格配置
PLAN_PRICES = settings.get("AINOVEL_PLAN_PRICES", {
    "free": {"monthly": 0, "yearly": 0},
    "pro": {"monthly": 39.99, "yearly": 399.99},
    "enterprise": {"monthly": 99.99, "yearly": 999.99}
}, dict)

# Elasticsearch 配置
ELASTICSEARCH_URL = settings.get("ELASTICSEARCH_URL", "http://localhost:9200", str)
ELASTICSEARCH_INDEX_PREFIX = settings.get("ELASTICSEARCH_INDEX_PREFIX", "ainovel", str)
ELASTICSEARCH_ENABLED = settings.get("ELASTICSEARCH_ENABLED", True, bool)  # 是否启用索引

# Qdrant 配置
QDRANT_HOST = settings.get("QDRANT_HOST", "localhost", str)
QDRANT_PORT = settings.get("QDRANT_PORT", 6333, int)
QDRANT_COLLECTION_PREFIX = settings.get("QDRANT_COLLECTION_PREFIX", "ainovel", str)
QDRANT_ENABLED = settings.get("QDRANT_ENABLED", True, bool)  # 是否启用向量索引

# DeepSeek API 配置（2026 年 V4 模型矩阵，来源 api-docs.deepseek.com）
# deepseek-v4-flash  = V4 Flash, 1M ctx, 384K max out, $0.14/$0.28
# deepseek-v4-pro    = V4 Pro,   1M ctx, 384K max out, $0.435/$0.87（限时 2.5 折至 2026/05/31）
DEEPSEEK_API_KEY = settings.get("DEEPSEEK_API_KEY", "", str)
DEEPSEEK_API_BASE = settings.get("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1", str)
DEEPSEEK_V4_FLASH_MODEL = settings.get("DEEPSEEK_V4_FLASH_MODEL", "deepseek-v4-flash", str)
DEEPSEEK_V4_PRO_MODEL = settings.get("DEEPSEEK_V4_PRO_MODEL", "deepseek-v4-pro", str)
DEEPSEEK_EMBEDDING_MODEL = settings.get("DEEPSEEK_EMBEDDING_MODEL", "deepseek-embedding", str)
DEEPSEEK_ENABLED = settings.get("DEEPSEEK_ENABLED", True, bool)

# OpenAI Embedding 配置
OPENAI_EMBEDDING_API_KEY = settings.get("OPENAI_API_KEY", "", str)  # 复用 OPENAI_API_KEY
OPENAI_EMBEDDING_BASE_URL = settings.get("OPENAI_BASE_URL", "https://api.openai.com/v1", str)
OPENAI_EMBEDDING_MODEL = settings.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small", str)
OPENAI_EMBEDDING_ENABLED = settings.get("OPENAI_EMBEDDING_ENABLED", False, bool)

# BGE-M3 本地向量模型配置
EMBEDDING_PROVIDER = settings.get("EMBEDDING_PROVIDER", "openai", str)  # "openai" or "bge-m3"
BGE_M3_MODEL_PATH = settings.get("BGE_M3_MODEL_PATH", "./models/bge-m3-onnx", str)
BGE_M3_DIMENSION = 1024  # BGE-M3 向量维度