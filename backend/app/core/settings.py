import os
import json
import logging
from functools import lru_cache
from typing import Any, Dict, List, Optional, Union, TypeVar, Generic, cast

# 配置日志
logger = logging.getLogger(__name__)
logger.setLevel(logging.WARNING)

# 泛型类型变量，用于类型安全的配置获取
T = TypeVar('T')

class AppSettings:
    """应用配置类，提供类型安全的配置访问方式"""
    
    def __init__(self):
        """初始化配置，优先从环境变量加载"""
        self._settings: Dict[str, Any] = {}
        self._cache: Dict[str, Any] = {}
        
        # 从环境变量加载配置
        self._load_from_env()
        
    def _load_from_env(self) -> None:
        """从环境变量加载配置，使用AINOVEL_前缀"""
        for key, value in os.environ.items():
            if key.startswith("AINOVEL_"):
                setting_key = key[8:]  # 移除前缀
                self._settings[setting_key] = value
                self._cache[setting_key] = value
    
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
                logger.warning(f"无法将值 '{value}' 转换为整数")
                return 0
                
        if type_hint == float:
            if isinstance(value, float):
                return value
            try:
                return float(value)
            except (ValueError, TypeError):
                logger.warning(f"无法将值 '{value}' 转换为浮点数")
                return 0.0
                
        if type_hint == list or type_hint == List:
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    logger.warning(f"无法将值 '{value}' 解析为JSON列表")
                    return []
            return []
            
        if type_hint == Dict or type_hint == dict:
            if isinstance(value, dict):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    logger.warning(f"无法将值 '{value}' 解析为JSON对象")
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
    logger.warning("创建应用配置单例")
    return AppSettings()

settings = get_settings()

# 环境相关常量
ENV = settings.get("ENV", "development", str)
DEBUG = settings.get("DEBUG", ENV == "development", bool)

# 项目基本信息
PROJECT_NAME = settings.get("PROJECT_NAME", "Novel Creation Assistant", str)
VERSION = settings.get("VERSION", "1.0.0", str)
DESCRIPTION = settings.get("DESCRIPTION", "An AI-powered novel creation platform", str)
API_V1_STR = settings.get("API_V1_STR", "/api", str)

# 安全配置
SECRET_KEY = settings.get("SECRET_KEY", "dev-secret-key-123", str)
ALGORITHM = settings.get("ALGORITHM", "HS256", str)
ACCESS_TOKEN_EXPIRE_MINUTES = settings.get("ACCESS_TOKEN_EXPIRE_MINUTES", 30, int)
REFRESH_TOKEN_EXPIRE_DAYS = settings.get("REFRESH_TOKEN_EXPIRE_DAYS", 7, int)
SECURITY_PASSWORD_SALT = settings.get("SECURITY_PASSWORD_SALT", "dev-password-salt", str)

# 数据库配置
DATABASE_URL = settings.get("DATABASE_URL", f"sqlite:///./sqlite_db.db", str)

# CORS配置 - 开发环境
DEV_CORS_ORIGINS = settings.get("DEV_CORS_ORIGINS", ["http://localhost:5173", "http://127.0.0.1:5173"], list)
DEV_CORS_ALLOW_CREDENTIALS = settings.get("DEV_CORS_ALLOW_CREDENTIALS", True, bool)
DEV_CORS_ALLOW_METHODS = settings.get("DEV_CORS_ALLOW_METHODS", ["*"], list)
DEV_CORS_ALLOW_HEADERS = settings.get("DEV_CORS_ALLOW_HEADERS", ["*"], list)
DEV_CORS_EXPOSE_HEADERS = settings.get("DEV_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# CORS配置 - 生产环境
PROD_CORS_ORIGINS = settings.get("PROD_CORS_ORIGINS", ["https://yourdomain.com"], list)
PROD_CORS_ALLOW_CREDENTIALS = settings.get("PROD_CORS_ALLOW_CREDENTIALS", False, bool)
PROD_CORS_ALLOW_METHODS = settings.get("PROD_CORS_ALLOW_METHODS", ["GET", "POST", "PUT", "DELETE"], list)
PROD_CORS_ALLOW_HEADERS = settings.get("PROD_CORS_ALLOW_HEADERS", ["Authorization", "Content-Type"], list)
PROD_CORS_EXPOSE_HEADERS = settings.get("PROD_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# 当前环境的CORS配置
CORS_ORIGINS = DEV_CORS_ORIGINS if ENV == "development" else PROD_CORS_ORIGINS
CORS_ALLOW_CREDENTIALS = DEV_CORS_ALLOW_CREDENTIALS if ENV == "development" else PROD_CORS_ALLOW_CREDENTIALS
CORS_ALLOW_METHODS = DEV_CORS_ALLOW_METHODS if ENV == "development" else PROD_CORS_ALLOW_METHODS
CORS_ALLOW_HEADERS = DEV_CORS_ALLOW_HEADERS if ENV == "development" else PROD_CORS_ALLOW_HEADERS
CORS_EXPOSE_HEADERS = DEV_CORS_EXPOSE_HEADERS if ENV == "development" else PROD_CORS_EXPOSE_HEADERS

# 邮件配置
SMTP_SERVER = settings.get("SMTP_SERVER", "smtp.example.com", str)
SMTP_PORT = settings.get("SMTP_PORT", 587, int)
SMTP_USERNAME = settings.get("SMTP_USERNAME", "user@example.com", str)
SMTP_PASSWORD = settings.get("SMTP_PASSWORD", "password", str)
EMAIL_FROM = settings.get("EMAIL_FROM", "noreply@ainovel.com", str)
EMAIL_FROM_NAME = settings.get("EMAIL_FROM_NAME", "AINovel", str)

# 日志配置
LOG_LEVEL = settings.get("LOG_LEVEL", "WARNING", str)  # 默认使用WARNING级别
LOG_FORMAT = settings.get("LOG_FORMAT", "%(asctime)s - %(name)s - %(levelname)s - %(message)s", str)
LOG_FILE = settings.get("LOG_FILE", "logs/app.log", str)

# 缓存配置
CACHE_TTL = settings.get("CACHE_TTL", 300, int)  # 缓存有效期5分钟 