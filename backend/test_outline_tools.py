"""
测试大纲工具
"""
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import User
from app.novel_tools.outline_tools import (
    get_work_outlines_tool,
    get_outline_detail_tool,
    search_outline_chapters_tool
)
from app.core.settings import DATABASE_URL

# 创建数据库连接
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


async def test_outline_tools():
    """测试大纲工具"""
    db = SessionLocal()
    
    try:
        # 获取测试用户
        user = db.query(User).first()
        if not user:
            print("❌ 没有找到测试用户")
            return
        
        print(f"✅ 使用用户: {user.username} (ID: {user.id})")
        
        # 测试1: 获取作品大纲列表
        print("\n" + "="*50)
        print("测试1: 获取作品大纲列表")
        print("="*50)
        
        # 需要一个真实的work_id，这里使用示例
        work_id = "ABC123"  # 替换为实际的work_id
        
        result1 = await get_work_outlines_tool(
            work_id=work_id,
            db=db,
            user=user
        )
        
        print(f"结果: {result1.success}")
        print(f"消息: {result1.message}")
        if result1.data:
            print(f"大纲数量: {len(result1.data)}")
            for outline in result1.data:
                print(f"  - {outline['title']} (ID: {outline['id']}, 章节数: {outline['total_chapters']})")
        
        # 测试2: 获取大纲详情
        if result1.data and len(result1.data) > 0:
            print("\n" + "="*50)
            print("测试2: 获取大纲详情")
            print("="*50)
            
            outline_id = result1.data[0]['id']
            
            result2 = await get_outline_detail_tool(
                outline_id=outline_id,
                db=db,
                user=user
            )
            
            print(f"结果: {result2.success}")
            print(f"消息: {result2.message}")
            if result2.data:
                print(f"大纲标题: {result2.data['title']}")
                print(f"作品ID: {result2.data['work_id']}")
                structure = result2.data.get('structure', {})
                print(f"叙事结构: {structure.get('narrative_structure')}")
                print(f"总章节数: {structure.get('total_chapters')}")
                print(f"目标字数: {structure.get('target_word_count')}")
                
                chapters = structure.get('chapters', [])
                if chapters:
                    print(f"\n前3章预览:")
                    for chapter in chapters[:3]:
                        print(f"  第{chapter['chapter_number']}章: {chapter['title']}")
                        print(f"    概要: {chapter['summary'][:50]}...")
            
            # 测试3: 搜索章节
            print("\n" + "="*50)
            print("测试3: 搜索章节")
            print("="*50)
            
            result3 = await search_outline_chapters_tool(
                outline_id=outline_id,
                keyword="主角",
                db=db,
                user=user
            )
            
            print(f"结果: {result3.success}")
            print(f"消息: {result3.message}")
            if result3.data:
                print(f"找到 {len(result3.data)} 个匹配章节")
                for chapter in result3.data[:3]:
                    print(f"  第{chapter['chapter_number']}章: {chapter['title']}")
            
            # 测试4: 按范围搜索
            print("\n" + "="*50)
            print("测试4: 按范围搜索章节（1-10章）")
            print("="*50)
            
            result4 = await search_outline_chapters_tool(
                outline_id=outline_id,
                start_chapter=1,
                end_chapter=10,
                db=db,
                user=user
            )
            
            print(f"结果: {result4.success}")
            print(f"消息: {result4.message}")
            if result4.data:
                print(f"找到 {len(result4.data)} 个章节")
        
        print("\n" + "="*50)
        print("✅ 所有测试完成")
        print("="*50)
        
    except Exception as e:
        print(f"\n❌ 测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        db.close()


if __name__ == "__main__":
    print("开始测试大纲工具...")
    asyncio.run(test_outline_tools())
