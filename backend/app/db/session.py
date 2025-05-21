import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm import Session
import sys
import os
from typing import Generator, Optional

# 添加父目录到路径，确保能够导入app模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.settings import (
    DATABASE_URL, ENV
)

# 配置日志
logger = logging.getLogger(__name__)
logger.setLevel(logging.WARNING)

# 创建SQLAlchemy引擎
logger.info(f"数据库URL: {DATABASE_URL}")

# 使用SQLite数据库
sqlite_url = "sqlite:///./sqlite_db.db"
# 导出用于 Alembic 迁移
SQLALCHEMY_DATABASE_URL = sqlite_url

logger.info(f"使用SQLite数据库: {sqlite_url}")
engine = create_engine(
    sqlite_url,
    connect_args={
        "check_same_thread": False,  # 允许多线程访问
    },
    echo=False  # 开发环境也禁用SQL输出，减少日志量
)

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
def get_user_db(user_id: Optional[int] = None) -> Generator[Session, None, None]:
    """
    获取带用户作用域的数据库会话
    
    Args:
        user_id: 用户ID，如果提供则自动过滤查询结果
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