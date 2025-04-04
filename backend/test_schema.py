from app.models import Work
from app.schemas.work import WorkDBModel
from app.db.session import SessionLocal
from app.models import User

def test_model_conversion():
    db = SessionLocal()
    try:
        print("创建数据库连接...")
        # 获取第一个用户
        user1 = db.query(User).filter(User.email == '769062159@qq.com').first()
        
        if not user1:
            print("未找到用户769062159@qq.com")
            return
            
        # 获取该用户的一个作品
        work = db.query(Work).filter(Work.user_id == user1.id).first()
        
        if not work:
            print(f"用户 {user1.email} 没有作品")
            return
            
        print(f'作品信息: ID={work.id}, 标题={work.title}')
        
        # 测试WorkDBModel序列化
        try:
            work_model = WorkDBModel.model_validate(work)
            print(f'转换成功！序列化后: {work_model.model_dump_json()}')
        except Exception as e:
            print(f"转换失败: {str(e)}")
    
    finally:
        db.close()

if __name__ == "__main__":
    print("开始测试模型转换...")
    test_model_conversion()
    print("测试完成")