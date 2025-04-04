# 已废弃: 此文件将被移除，请使用 app/core/settings.py
# 为了兼容性保留此文件，但不再使用其中的配置

import os
import logging

# 配置日志
logger = logging.getLogger(__name__)
logger.warning("加载应用配置")
logger.warning("警告: config.py 已废弃，请使用 app.core.settings")

# 从新模块导入设置
try:
    from app.core.settings import (
        PROJECT_NAME, DESCRIPTION, VERSION, API_V1_STR,
        SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES,
        DATABASE_URL, CORS_ORIGINS, CORS_ALLOW_CREDENTIALS,
        CORS_ALLOW_METHODS, CORS_ALLOW_HEADERS
    )
except ImportError:
    logger.error("无法导入 app.core.settings")
    
    # 兼容性默认值
    PROJECT_NAME = "Novel Creation Assistant"
    DESCRIPTION = "An AI-powered novel creation platform"
    VERSION = "1.0.0"
    API_V1_STR = "/api"
    
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-123")
    ALGORITHM = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES = 30
    
    DATABASE_URL = "sqlite:///./sqlite_db.db"
    
    CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
    CORS_ALLOW_CREDENTIALS = True
    CORS_ALLOW_METHODS = ["*"]
    CORS_ALLOW_HEADERS = ["*"]