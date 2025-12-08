#!/usr/bin/env python3
"""
测试章节提取功能
直接调用 dual_channel_extractor 提取章节数据
"""
import sys
import os
import asyncio
import sqlite3

# 添加项目路径
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.core.logging_config import get_logger

logger = get_logger(__name__)

async def test_chapter_extraction():
    """测试章节提取"""
    print("=" * 80)
    print("测试章节提取功能")
    print("=" * 80)
    
    # 直接从 SQLite 获取章节数据
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 查询一个有内容的章节
        cursor.execute("""
            SELECT id, title, work_id, content, "order"
            FROM chapters
            WHERE content IS NOT NULL AND content != ''
            LIMIT 1
        """)
        
        row = cursor.fetchone()
        if not row:
            print("❌ 没有找到可用的章节")
            return
        
        chapter_id, title, work_id, content, chapter_order = row
        
        print(f"\n📖 找到章节:")
        print(f"   ID: {chapter_id}")
        print(f"   标题: {title}")
        print(f"   作品ID: {work_id}")
        print(f"   内容长度: {len(content)} 字符")
        print(f"   内容预览: {content[:200]}...")
        print()
        
        # 获取提取器
        print("🔧 初始化提取器...")
        extractor = await get_dual_channel_extractor()
        await extractor.initialize()
        print("✅ 提取器初始化完成")
        print()
        
        # 执行提取
        print("🚀 开始提取章节...")
        print("-" * 80)
        
        try:
            result = await extractor.extract_chapter(
                chapter_id=chapter_id,
                chapter_text=content,
                chapter_order=chapter_order or 1,
                work_id=work_id,
                user_id=1  # 测试用户ID
            )
            
            print("-" * 80)
            print("✅ 提取完成！")
            print()
            
            # 分析结果
            print("📊 提取结果分析:")
            print("=" * 80)
            
            # 实体
            entities = result.get('entities', {})
            print(f"\n1️⃣  实体 (Entities):")
            print(f"   - 人物: {len(entities.get('persons', []))} 个")
            for person in entities.get('persons', []):
                print(f"     • {person.get('name')} ({person.get('gender', '未知')})")
            
            print(f"   - 地点: {len(entities.get('locations', []))} 个")
            for loc in entities.get('locations', []):
                print(f"     • {loc.get('name')} ({loc.get('type', '')})")
            
            print(f"   - 物品: {len(entities.get('items', []))} 个")
            for item in entities.get('items', []):
                print(f"     • {item.get('name')}")
            
            # 关系 - 重点检查
            relationships = result.get('relationships', [])
            print(f"\n2️⃣  关系 (Relationships): {len(relationships)} 条")
            if relationships:
                for i, rel in enumerate(relationships, 1):
                    print(f"   {i}. {rel.get('from')} --[{rel.get('type')}]--> {rel.get('to')}")
                    print(f"      描述: {rel.get('summary', '')}")
                    print(f"      是否新建: {rel.get('is_new', False)}")
                    print(f"      是否变化: {rel.get('is_changed', False)}")
                    print(f"      强度: {rel.get('intensity', 5)}")
            else:
                print("   ⚠️  没有提取到任何关系！")
            
            # 事件
            events = result.get('events', [])
            print(f"\n3️⃣  事件 (Events): {len(events)} 个")
            for i, event in enumerate(events[:3], 1):
                print(f"   {i}. {event.get('summary', '')[:50]}...")
            
            # 矛盾
            conflicts = result.get('conflicts', [])
            print(f"\n4️⃣  矛盾 (Conflicts): {len(conflicts)} 个")
            for conflict in conflicts:
                print(f"   • {conflict.get('name')} ({conflict.get('type')})")
            
            print("\n" + "=" * 80)
            
            # 如果没有关系，输出警告
            if not relationships:
                print("\n⚠️  关系数据为空，这可能是因为:")
                print("   1. LLM 没有识别出人物关系")
                print("   2. 章节内容中确实没有明确的关系")
                print("   3. Prompt 需要优化")
                print()
                print("💡 建议:")
                print("   - 检查章节内容是否包含人物互动")
                print("   - 优化 Prompt 以更好地提取关系")
                print("   - 增加关系提取的示例")
            
        except Exception as e:
            print(f"\n❌ 提取失败: {e}")
            import traceback
            traceback.print_exc()
        
    finally:
        conn.close()
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(test_chapter_extraction())

