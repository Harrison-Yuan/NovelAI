import sys
import os
import logging
from sqlalchemy.orm import sessionmaker

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend'))

# 导入需要的模块
from backend.app.models import User, Work
from backend.app.db.session import SessionLocal
from backend.app.utils.auth import get_password_hash
from backend.app.core.security import create_access_token
from datetime import timedelta

def create_test_user():
    """创建测试用户并返回访问令牌"""
    
    # 获取数据库会话
    db = SessionLocal()
    
    try:
        email = "test@example.com"
        password = "testpassword123"
        name = "测试用户"
        
        # 检查用户是否已存在
        existing_user = db.query(User).filter(User.email == email).first()
        if existing_user:
            logger.info(f"用户已存在: {email}")
            user = existing_user
        else:
            # 创建新用户
            hashed_password = get_password_hash(password)
            user = User(
                email=email,
                password=hashed_password,
                name=name
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            logger.info(f"创建新用户: {email}")
        
        # 创建访问令牌
        access_token = create_access_token(
            data={"sub": str(user.id)},
            expires_delta=timedelta(hours=24)
        )
        
        # 检查是否有测试作品
        test_work = db.query(Work).filter(Work.user_id == user.id).first()
        if not test_work:
            # 创建测试作品
            test_work = Work(
                work_name="测试作品",
                novel_genre="fantasy",
                writing_style="modern",
                user_id=user.id
            )
            db.add(test_work)
            db.commit()
            db.refresh(test_work)
            logger.info(f"创建测试作品: {test_work.work_name}")
        
        logger.info(f"用户ID: {user.id}")
        logger.info(f"作品ID: {test_work.id}")
        logger.info(f"访问令牌: {access_token}")
        
        return {
            "user_id": user.id,
            "work_id": test_work.id,
            "access_token": access_token,
            "email": email
        }
        
    except Exception as e:
        logger.error(f"创建测试用户失败: {str(e)}")
        db.rollback()
        return None
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("开始创建测试用户")
    result = create_test_user()
    if result:
        logger.info("测试用户创建成功")
        print(f"USER_ID={result['user_id']}")
        print(f"WORK_ID={result['work_id']}")
        print(f"ACCESS_TOKEN={result['access_token']}")
        print(f"EMAIL={result['email']}")
    else:
        logger.error("测试用户创建失败")