from pydantic_settings import BaseSettings
from typing import List, Optional
from functools import lru_cache

class Settings(BaseSettings):
    # 项目基本信息
    PROJECT_NAME: str = "Novel Creation Assistant"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "An AI-powered novel creation platform"
    API_V1_STR: str = "/api"
    DEBUG: bool = False

    # 数据库配置
    DATABASE_URL: str = "postgresql://bq_yuan:bq_yuan@localhost:5432/novel_db"
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30

    # Redis配置（可选）
    REDIS_URL: Optional[str] = None
    REDIS_MAX_CONNECTIONS: int = 10
    
    # JWT配置
    SECRET_KEY: str = "dev-secret-key-123"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Resend邮件配置
    RESEND_API_KEY: str
    MAIL_FROM: str = "Novel AI <verification@cosvast.cn>"
    
    # AI服务配置
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4"
    OPENAI_TEMPERATURE: float = 0.7
    OPENAI_MAX_TOKENS: int = 2000
    
    # 文件上传配置
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE: int = 5 * 1024 * 1024  # 5MB
    ALLOWED_EXTENSIONS: List[str] = ["jpg", "jpeg", "png", "gif"]
    
    # CORS配置
    CORS_ORIGINS: List[str] = ["http://localhost:5173"]
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: List[str] = ["*"]
    CORS_ALLOW_HEADERS: List[str] = ["*"]
    
    # 缓存配置
    CACHE_TYPE: str = "memory"  # 默认使用内存缓存
    CACHE_DEFAULT_TIMEOUT: int = 300
    CACHE_KEY_PREFIX: str = "novel_cache:"
    
    # 安全配置
    SECURITY_PASSWORD_SALT: str = "dev-password-salt"
    SECURITY_PASSWORD_HASH: str = "bcrypt"
    SECURITY_TOKEN_AUTHENTICATION_HEADER: str = "Authorization"
    SECURITY_TOKEN_AUTHENTICATION_KEY: str = "Bearer"
    
    # 日志配置
    LOG_LEVEL: str = "DEBUG"
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    LOG_FILE: str = "logs/app.log"
    LOG_MAX_BYTES: int = 10 * 1024 * 1024  # 10MB
    LOG_BACKUP_COUNT: int = 5

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"

@lru_cache()
def get_settings() -> Settings:
    return Settings()

settings = get_settings() 