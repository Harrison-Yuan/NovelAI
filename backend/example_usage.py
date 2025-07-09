#!/usr/bin/env python3
"""
ORM使用和环境变量配置示例
展示如何正确使用SQLAlchemy ORM进行数据库操作
"""

import os
import sys
from datetime import datetime

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.db.session import SessionLocal
from app.models import Work, WorkWorldBuilding, User

def demonstrate_orm_operations():
    """展示正确的ORM操作方法"""
    print("=== ORM操作示例 ===\n")
    
    session = SessionLocal()
    try:
        # ✅ 正确做法1: 使用ORM查询
        print("1. 查询操作 (ORM):")
        works_count = session.query(Work).count()
        recent_works = session.query(Work).order_by(Work.created_at.desc()).limit(3).all()
        
        print(f"   总作品数: {works_count}")
        print(f"   最近3个作品:")
        for work in recent_works:
            print(f"     - {work.work_name} ({work.novel_genre}, {work.writing_style})")
        
        # ✅ 正确做法2: 条件查询
        print("\n2. 条件查询 (ORM):")
        scifi_works = session.query(Work).filter(Work.novel_genre == '科幻').all()
        print(f"   科幻作品数: {len(scifi_works)}")
        
        # ✅ 正确做法3: 联表查询
        print("\n3. 联表查询 (ORM):")
        works_with_worldbuilding = session.query(Work).join(WorkWorldBuilding, 
                                                   Work.id == WorkWorldBuilding.work_id).all()
        print(f"   有世界观构建的作品数: {len(works_with_worldbuilding)}")
        
        # ✅ 正确做法4: 创建记录
        print("\n4. 创建操作 (ORM):")
        if works_count > 0:  # 有用户存在才创建
            # 找一个现有用户
            existing_user = session.query(User).first()
            if existing_user:
                new_work = Work(
                    work_name="ORM示例作品",
                    novel_genre="示例类型",
                    writing_style="示例风格",
                    basic_info_extra={"tags": ["示例", "ORM"]},
                    user_id=existing_user.id
                )
                
                # 同时创建世界观构建
                new_worldbuilding = WorkWorldBuilding(
                    work_id=new_work.id,
                    environment_setting="ORM示例世界",
                    social_structure="示例社会结构",
                    rule_system="示例规则",
                    historical_background="示例历史",
                    worldbuilding_extra={"theme": "ORM学习"},
                    user_id=existing_user.id
                )
                
                session.add(new_work)
                session.add(new_worldbuilding)
                session.commit()
                
                print(f"   ✅ 创建成功: {new_work.work_name} (ID: {new_work.id})")
                
                # ✅ 正确做法5: 更新记录
                print("\n5. 更新操作 (ORM):")
                new_work.work_name = "ORM示例作品(已更新)"
                new_work.updated_at = datetime.utcnow()
                session.commit()
                print(f"   ✅ 更新成功: {new_work.work_name}")
                
                # ✅ 正确做法6: 删除记录（级联删除）
                print("\n6. 删除操作 (ORM):")
                session.delete(new_work)  # 会自动级联删除关联的worldbuilding
                session.commit()
                print(f"   ✅ 删除成功（包含级联删除）")
            else:
                print("   ⚠️  没有找到用户，跳过创建示例")
        else:
            print("   ⚠️  数据库为空，跳过创建示例")
            
    except Exception as e:
        session.rollback()
        print(f"   ❌ 操作失败: {e}")
    finally:
        session.close()

def demonstrate_environment_config():
    """展示环境变量配置"""
    print("\n=== 环境变量配置示例 ===\n")
    
    from app.core.settings import (
        DATABASE_URL, DATABASE_TYPE,
        POSTGRES_SERVER, POSTGRES_USER, POSTGRES_DB, POSTGRES_PORT,
        SQLITE_DB_PATH
    )
    
    print("当前配置:")
    print(f"  数据库类型: {DATABASE_TYPE}")
    print(f"  数据库URL: {DATABASE_URL}")
    
    if DATABASE_TYPE.lower() == "postgresql":
        print(f"  PostgreSQL配置:")
        print(f"    服务器: {POSTGRES_SERVER}:{POSTGRES_PORT}")
        print(f"    数据库: {POSTGRES_DB}")
        print(f"    用户: {POSTGRES_USER}")
    elif DATABASE_TYPE.lower() == "sqlite":
        print(f"  SQLite配置:")
        print(f"    文件路径: {SQLITE_DB_PATH}")
    
    print("\n切换示例:")
    print("开发环境 (SQLite):")
    print("  export AINOVEL_DATABASE_TYPE=sqlite")
    print("  export AINOVEL_SQLITE_DB_PATH='./dev_db.db'")
    
    print("\n生产环境 (PostgreSQL):")
    print("  export AINOVEL_DATABASE_TYPE=postgresql")
    print("  export AINOVEL_POSTGRES_SERVER='prod-server.com'")
    print("  export AINOVEL_POSTGRES_USER='prod_user'")
    print("  export AINOVEL_POSTGRES_PASSWORD='secure_password'")
    print("  export AINOVEL_POSTGRES_DB='ainovel_prod'")

def demonstrate_bad_practices():
    """展示错误的做法（仅作为反面教材）"""
    print("\n=== ❌ 错误做法示例（请勿使用）===\n")
    
    print("❌ 不要使用原生SQL:")
    print('   session.execute(text("SELECT * FROM works WHERE user_id = :id"), {"id": 1})')
    print()
    
    print("❌ 不要字符串拼接SQL:")
    print('   query = f"SELECT * FROM works WHERE user_id = {user_id}"')
    print('   session.execute(text(query))')
    print()
    
    print("❌ 不要忽略事务:")
    print('   work.work_name = "新名称"')
    print('   # 忘记调用 session.commit()')
    print()
    
    print("✅ 正确做法:")
    print("   works = session.query(Work).filter(Work.user_id == user_id).all()")
    print("   work.work_name = '新名称'")
    print("   session.commit()")

def main():
    """主函数"""
    print("SQLAlchemy ORM使用和环境变量配置示例\n")
    print("=" * 50)
    
    # 展示环境配置
    demonstrate_environment_config()
    
    # 展示ORM操作
    demonstrate_orm_operations()
    
    # 展示错误做法
    demonstrate_bad_practices()
    
    print("\n" + "=" * 50)
    print("🎉 示例完成！")
    print("\n查看更多信息:")
    print("  - 数据库配置: README_DATABASE.md")
    print("  - 测试脚本: python test_db_config.py")

if __name__ == "__main__":
    main() 