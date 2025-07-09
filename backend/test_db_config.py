#!/usr/bin/env python3
"""
数据库配置测试脚本
用于验证不同环境下的数据库连接配置
"""

import os
import sys
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def test_database_config():
    """测试数据库配置"""
    print("=== 数据库配置测试 ===\n")
    
    # 导入配置
    try:
        from app.core.settings import (
            DATABASE_URL, DATABASE_TYPE, 
            POSTGRES_SERVER, POSTGRES_USER, POSTGRES_DB, POSTGRES_PORT,
            SQLITE_DB_PATH
        )
        print(f"✅ 配置导入成功")
        print(f"数据库类型: {DATABASE_TYPE}")
        print(f"数据库URL: {DATABASE_URL}")
        
        if DATABASE_TYPE.lower() == "postgresql":
            print(f"PostgreSQL服务器: {POSTGRES_SERVER}:{POSTGRES_PORT}")
            print(f"数据库名: {POSTGRES_DB}")
            print(f"用户名: {POSTGRES_USER}")
        elif DATABASE_TYPE.lower() == "sqlite":
            print(f"SQLite文件路径: {SQLITE_DB_PATH}")
        
    except ImportError as e:
        print(f"❌ 配置导入失败: {e}")
        return False
    
    print("\n=== 数据库连接测试 ===")
    
    # 测试数据库连接
    try:
        if DATABASE_TYPE.lower() == "sqlite":
            # SQLite配置
            engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
        elif DATABASE_TYPE.lower() == "postgresql":
            # PostgreSQL配置
            engine = create_engine(
                DATABASE_URL,
                pool_size=5,
                pool_recycle=3600,
                pool_pre_ping=True
            )
        else:
            engine = create_engine(DATABASE_URL)
        
        # 测试连接
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1 as test_connection"))
            test_value = result.scalar()
            
            if test_value == 1:
                print(f"✅ 数据库连接成功!")
                
                # 检查表是否存在
                if DATABASE_TYPE.lower() == "sqlite":
                    tables_query = "SELECT name FROM sqlite_master WHERE type='table'"
                else:
                    tables_query = "SELECT tablename FROM pg_tables WHERE schemaname='public'"
                
                result = conn.execute(text(tables_query))
                tables = [row[0] for row in result.fetchall()]
                
                print(f"数据库中的表: {', '.join(tables) if tables else '无'}")
                
                # 检查works表结构
                if 'works' in tables:
                    if DATABASE_TYPE.lower() == "sqlite":
                        columns_query = "PRAGMA table_info(works)"
                    else:
                        columns_query = """
                        SELECT column_name, data_type, is_nullable 
                        FROM information_schema.columns 
                        WHERE table_name = 'works'
                        ORDER BY ordinal_position
                        """
                    
                    result = conn.execute(text(columns_query))
                    columns = result.fetchall()
                    print(f"\nworks表结构:")
                    for col in columns:
                        if DATABASE_TYPE.lower() == "sqlite":
                            print(f"  - {col[1]}: {col[2]} (NOT NULL: {col[3]})")
                        else:
                            print(f"  - {col[0]}: {col[1]} (NULL: {col[2]})")
                
                return True
            else:
                print(f"❌ 数据库连接测试失败")
                return False
                
    except SQLAlchemyError as e:
        print(f"❌ 数据库连接失败: {e}")
        return False
    except Exception as e:
        print(f"❌ 未知错误: {e}")
        return False

def test_orm_operations():
    """测试ORM操作"""
    print("\n=== ORM操作测试 ===")
    
    try:
        from app.db.session import SessionLocal, engine
        from app.models import Base, Work, WorkWorldBuilding
        
        # 创建表（如果不存在）
        Base.metadata.create_all(bind=engine)
        print("✅ 表创建/检查完成")
        
        # 测试ORM操作
        session = SessionLocal()
        try:
            # 测试查询
            works_count = session.query(Work).count()
            worldbuilding_count = session.query(WorkWorldBuilding).count()
            
            print(f"✅ ORM查询成功")
            print(f"作品数量: {works_count}")
            print(f"世界观构建记录数量: {worldbuilding_count}")
            
            return True
            
        except Exception as e:
            print(f"❌ ORM操作失败: {e}")
            return False
        finally:
            session.close()
            
    except ImportError as e:
        print(f"❌ ORM模块导入失败: {e}")
        return False

def main():
    """主函数"""
    print("开始数据库配置测试...\n")
    
    # 显示当前环境变量
    print("=== 环境变量 ===")
    db_env_vars = [key for key in os.environ.keys() if 'DATABASE' in key or 'POSTGRES' in key or 'SQLITE' in key]
    for var in sorted(db_env_vars):
        print(f"{var}: {os.environ[var]}")
    
    if not db_env_vars:
        print("未发现数据库相关环境变量，将使用默认配置")
    
    print()
    
    # 运行测试
    config_ok = test_database_config()
    
    if config_ok:
        orm_ok = test_orm_operations()
        
        if orm_ok:
            print(f"\n🎉 所有测试通过！数据库配置正常。")
            return 0
    
    print(f"\n❌ 测试失败，请检查数据库配置。")
    return 1

if __name__ == "__main__":
    sys.exit(main()) 