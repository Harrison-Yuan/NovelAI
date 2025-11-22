"""
检查数据库中的大纲数据
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Outline, Work, User
from app.core.settings import DATABASE_URL

# 创建数据库连接
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

def check_outlines():
    """检查大纲数据"""
    db = SessionLocal()
    
    try:
        # 获取所有用户
        users = db.query(User).all()
        print(f"📊 数据库中有 {len(users)} 个用户")
        
        # 获取所有作品
        works = db.query(Work).all()
        print(f"📚 数据库中有 {len(works)} 个作品")
        
        # 获取所有大纲
        outlines = db.query(Outline).all()
        print(f"📋 数据库中有 {len(outlines)} 个大纲")
        
        if outlines:
            print("\n大纲列表：")
            for outline in outlines:
                print(f"  - ID: {outline.id}")
                print(f"    标题: {outline.title}")
                print(f"    作品ID: {outline.work_id}")
                print(f"    用户ID: {outline.user_id}")
                print(f"    创建时间: {outline.created_at}")
                print()
        else:
            print("\n❌ 数据库中没有大纲数据")
            print("\n建议：")
            print("1. 检查是否已经生成过大纲")
            print("2. 使用前端的大纲生成功能创建大纲")
            print("3. 或者运行大纲生成 API 测试")
        
    finally:
        db.close()


if __name__ == "__main__":
    check_outlines()
