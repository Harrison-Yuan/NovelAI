#!/usr/bin/env python
from app.models import Work, User
from app.db.session import SessionLocal
from sqlalchemy.orm import Session

# 主函数
def create_test_works():
    # 创建数据库会话
    db = SessionLocal()
    try:
        # 查找测试用户
        user1 = db.query(User).filter(User.email == '769062159@qq.com').first()
        user2 = db.query(User).filter(User.email == 'ybqin7777@gmail.com').first()
        
        # 清理现有作品
        print("清理现有作品...")
        db.query(Work).delete()
        db.commit()
        
        # 为用户1创建作品
        if user1:
            print(f"为用户1 ({user1.email}) 创建专属作品...")
            work1 = Work(
                title="用户1专属作品",
                user_id=user1.id,
                type="小说",
                style="奇幻",
                concept="这是769062159@qq.com的专属作品，只有登录这个账号才能看到"
            )
            db.add(work1)
            db.commit()
            print(f"已创建作品: {work1.title}")
        else:
            print("未找到用户1")
        
        # 为用户2创建作品
        if user2:
            print(f"为用户2 ({user2.email}) 创建专属作品...")
            work2 = Work(
                title="用户2专属作品",
                user_id=user2.id,
                type="小说",
                style="科幻",
                concept="这是ybqin7777@gmail.com的专属作品，只有登录这个账号才能看到"
            )
            db.add(work2)
            db.commit()
            print(f"已创建作品: {work2.title}")
        else:
            print("未找到用户2")
            
        # 打印所有作品
        works = db.query(Work).all()
        print("\n当前所有作品:")
        for work in works:
            user = db.query(User).filter(User.id == work.user_id).first()
            email = user.email if user else "未知用户"
            print(f"作品ID: {work.id}, 标题: {work.title}, 用户: {email}")
            
    finally:
        db.close()

if __name__ == "__main__":
    print("开始创建测试作品...")
    create_test_works()
    print("测试作品创建完成")