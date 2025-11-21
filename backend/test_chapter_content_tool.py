"""
测试 get_chapter_content 工具
"""

import asyncio
from app.novel_tools.chapter_tools import get_chapter_content_tool
from app.db.session import get_db
from app.models import User

async def test_get_chapter_content():
    """测试获取章节内容工具"""
    
    # 模拟数据库会话和用户
    db = next(get_db())
    
    # 获取测试用户（假设 ID=1）
    user = db.query(User).filter(User.id == 1).first()
    
    if not user:
        print("❌ 未找到测试用户")
        return
    
    print(f"✅ 使用用户: {user.username} (ID: {user.id})")
    
    # 测试场景1: 通过章节标题查询（模糊匹配）
    print("\n" + "="*60)
    print("测试场景1: 通过章节标题查询")
    print("="*60)
    
    result = await get_chapter_content_tool(
        work_id="test_work_id",  # 替换为实际的 work_id
        chapter_title="第一章",
        db=db,
        user=user
    )
    
    print(f"\n结果: {result.success}")
    print(f"消息: {result.message}")
    if result.success and result.data:
        print(f"\n章节ID: {result.data['chapter_id']}")
        print(f"标题: {result.data['title']}")
        print(f"字数: {result.data['word_count']}")
        print(f"内容长度: {len(result.data['content'])} 字符")
    
    # 测试场景2: 通过章节ID查询
    print("\n" + "="*60)
    print("测试场景2: 通过章节ID查询")
    print("="*60)
    
    if result.success and result.data:
        chapter_id = result.data['chapter_id']
        
        result2 = await get_chapter_content_tool(
            work_id="test_work_id",
            chapter_id=chapter_id,
            db=db,
            user=user
        )
        
        print(f"\n结果: {result2.success}")
        print(f"消息: {result2.message}")
    
    # 测试场景3: 不提供参数，获取最新章节
    print("\n" + "="*60)
    print("测试场景3: 获取最新章节")
    print("="*60)
    
    result3 = await get_chapter_content_tool(
        work_id="test_work_id",
        db=db,
        user=user
    )
    
    print(f"\n结果: {result3.success}")
    print(f"消息: {result3.message}")
    
    db.close()

if __name__ == "__main__":
    asyncio.run(test_get_chapter_content())
