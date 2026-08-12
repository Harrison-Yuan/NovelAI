"""
这个文件用于帮助Dynaconf加载环境变量
"""
from dynaconf.utils.parse_conf import parse_conf_data

# 默认环境变量
DEFAULT_SETTINGS = {
    'ENV': 'development',
    'DEBUG': True,
    'PROJECT_NAME': 'Novel Creation Assistant',
    'VERSION': '1.0.0',
    'DESCRIPTION': 'An AI-powered novel creation platform',
    'API_V1_STR': '/api',
    
    # 数据库配置
    'DATABASE_URL': 'postgresql://bq_yuan:bq_yuan@localhost:5432/novel_db',
    
    # JWT配置
    'SECRET_KEY': 'dev-secret-key-123',
    'ALGORITHM': 'HS256',
    'ACCESS_TOKEN_EXPIRE_MINUTES': 30,
    
    # CORS配置
    'CORS_ORIGINS': ['http://localhost:5888', 'http://localhost:5173'],
    'CORS_ALLOW_CREDENTIALS': True,
    'CORS_ALLOW_METHODS': ['*'],
    'CORS_ALLOW_HEADERS': ['*'],
}

# 解析配置数据
dynaconf_settings = parse_conf_data(DEFAULT_SETTINGS) 