from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm import Session
import sys
import os
from typing import Generator, Optional

# 添加父目录到路径，确保能够导入app模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.settings import (
    DATABASE_URL, DATABASE_TYPE, ENV
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 导出用于 Alembic 迁移
SQLALCHEMY_DATABASE_URL = DATABASE_URL

logger.info(f"数据库类型: {DATABASE_TYPE}")
logger.info(f"数据库URL: {DATABASE_URL}")

# 根据数据库类型配置引擎参数
if DATABASE_TYPE == "sqlite":
    # SQLite 配置（桌面端优化）
    from sqlalchemy.pool import StaticPool
    
    engine_kwargs = {
        "connect_args": {
            "check_same_thread": False,  # 允许多线程访问
            "timeout": 30  # 锁超时时间
        },
        "poolclass": StaticPool,  # 使用静态连接池（单连接）
        "echo": False,
    }
    logger.info(f"使用 SQLite 数据库（桌面端模式）: {DATABASE_URL}")
else:
    # PostgreSQL 配置（服务器端优化）
    engine_kwargs = {
        "pool_size": 20,  # 连接池大小
        "max_overflow": 30,  # 允许的溢出连接数
        "pool_recycle": 3600,  # 连接回收时间(秒)
        "pool_pre_ping": True,  # 连接前ping测试，确保连接有效
        "pool_timeout": 30,  # 获取连接的超时时间
        "echo": False,  # 禁用SQL输出
        "echo_pool": False,  # 禁用连接池日志
    }
    logger.info(f"使用 PostgreSQL 数据库（服务器端模式）: {DATABASE_URL}")

# 创建SQLAlchemy引擎
engine = create_engine(DATABASE_URL, **engine_kwargs)

# 创建会话
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 获取数据库会话的依赖函数
def get_db() -> Generator[Session, None, None]:
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 获取用户作用域的数据库会话
def get_user_db(user_id: Optional[str] = None) -> Generator[Session, None, None]:
    """
    获取带用户作用域的数据库会话
    
    Args:
        user_id: 用户ID（6位UUID字符串），如果提供则自动过滤查询结果
    """
    from app.db.query_filters import get_user_scoped_session
    
    db = get_user_scoped_session(SessionLocal, user_id) if user_id else SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 确保所有表存在
def init_db():
    """初始化数据库，创建所有表"""
    # 导入Base需要放在这里，避免循环导入
    from app.models import Base
    Base.metadata.create_all(bind=engine)
    logger.info("数据库表初始化完成") 