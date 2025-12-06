"""
测试manage_tasks工具和数据库集成
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import SessionLocal, init_db
from app.models.task_list import TaskList
from app.novel_tools.manage_tasks_tool import manage_tasks_tool
from app.models import User
import uuid


def test_manage_tasks():
    """测试manage_tasks工具"""
    print("=" * 60)
    print("测试manage_tasks工具")
    print("=" * 60)
    
    # 1. 初始化数据库
    print("\n1. 初始化数据库...")
    init_db()
    print("✅ 数据库初始化完成")
    
    # 2. 创建测试会话
    db = SessionLocal()
    
    try:
        # 3. 创建模拟用户
        print("\n2. 创建模拟用户...")
        user = User(id="test_user", email="test@example.com", name="Test User")
        
        # 4. 测试创建任务列表
        print("\n3. 测试创建任务列表...")
        session_id = str(uuid.uuid4())
        work_id = "test_work"
        
        result = await manage_tasks_tool(
            tasks=[
                "[ ] 设计世界观",
                "[ ] 创建主要角色",
                "[ ] 规划主线情节"
            ],
            merge=False,
            session_id=session_id,
            work_id=work_id,
            user=user,
            db=db
        )
        
        print(f"✅ 创建任务列表成功")
        print(f"结果: {result.message}")
        
        # 5. 测试更新任务进度
        print("\n4. 测试更新任务进度...")
        result = await manage_tasks_tool(
            tasks=[
                "[x] 设计世界观",
                "[/] 创建主要角色",
                "[ ] 规划主线情节"
            ],
            merge=False,
            session_id=session_id,
            work_id=work_id,
            user=user,
            db=db
        )
        
        print(f"✅ 更新任务进度成功")
        print(f"结果: {result.message}")
        
        # 6. 查询任务列表
        print("\n5. 查询任务列表...")
        task_list = db.query(TaskList).filter(
            TaskList.session_id == session_id
        ).first()
        
        if task_list:
            print(f"✅ 查询成功")
            print(f"任务数据: {task_list.to_dict()}")
        else:
            print("❌ 未找到任务列表")
        
        print("\n" + "=" * 60)
        print("测试完成!")
        print("=" * 60)
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_manage_tasks())
