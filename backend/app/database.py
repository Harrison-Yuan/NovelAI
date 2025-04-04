# 已废弃: 此文件将被移除，请使用 app/db/session.py
# 为了兼容性保留此文件，但不再推荐使用

import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

# 配置日志
logger = logging.getLogger(__name__)
logger.warning("使用SQLite数据库")
logger.warning("警告: database.py 已废弃，请使用 app.db.session")

# 从新模块导入设置
try:
    from app.db.session import engine, SessionLocal, init_db
    from app.models import Base
except ImportError:
    logger.error("无法导入 app.db.session")
    
    # 兼容性后备
    SQLALCHEMY_DATABASE_URL = "sqlite:///./sqlite_db.db"
    
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL, 
        connect_args={"check_same_thread": False}
    )
    
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base = declarative_base()
    
    def init_db():
        Base.metadata.create_all(bind=engine)

# 为兼容性保留常用函数
def get_db():
    """获取数据库会话(兼容旧代码)"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close() 