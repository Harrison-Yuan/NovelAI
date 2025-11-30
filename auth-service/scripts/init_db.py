#!/usr/bin/env python3
"""
Backend-Server 数据库初始化脚本
用于创建数据库表结构
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import init_db, engine
from app.models import Base, User
from app.core.logging_config import get_logger

logger = get_logger(__name__)

def main():
    """初始化数据库"""
    try:
        logger.info("开始初始化数据库...")
        logger.info(f"数据库URL: {engine.url}")
        
        # 创建所有表
        Base.metadata.create_all(bind=engine)
        
        logger.info("✓ 数据库表创建成功")
        logger.info("数据库初始化完成！")
        
        # 验证表是否创建成功
        from sqlalchemy import inspect
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        logger.info(f"已创建的表: {', '.join(tables)}")
        
        return 0
    except Exception as e:
        logger.error(f"✗ 数据库初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())

