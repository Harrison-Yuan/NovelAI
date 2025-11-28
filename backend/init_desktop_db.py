"""
初始化桌面端数据库

创建 SQLite 数据库和所有表
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.settings import USER_DATA_DIR, DATABASE_URL, DATABASE_TYPE
from app.core.paths import ensure_all_dirs
from app.db.session import engine, init_db
from app.models import Base

def main():
    print("🚀 初始化桌面端数据库\n")
    
    # 1. 显示配置
    print(f"📁 用户数据目录: {USER_DATA_DIR}")
    print(f"💾 数据库类型: {DATABASE_TYPE}")
    print(f"🔗 数据库URL: {DATABASE_URL}\n")
    
    # 2. 确保所有目录存在
    print("📂 创建目录结构...")
    ensure_all_dirs()
    print("✅ 目录结构已创建\n")
    
    # 3. 创建数据库表
    print("🗄️  创建数据库表...")
    try:
        Base.metadata.create_all(bind=engine)
        print("✅ 数据库表创建成功\n")
        
        # 显示创建的表
        print("📋 已创建的表:")
        for table in Base.metadata.sorted_tables:
            print(f"   - {table.name}")
        
        print(f"\n🎉 初始化完成！")
        print(f"\n数据库位置: {DATABASE_URL}")
        print(f"你可以开始使用桌面端应用了。")
        
    except Exception as e:
        print(f"❌ 创建数据库表失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
