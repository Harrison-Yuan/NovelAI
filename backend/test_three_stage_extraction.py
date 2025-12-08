#!/usr/bin/env python3
"""
测试三阶段章节提取功能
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

async def test_three_stage_extraction():
    """测试三阶段提取"""
    print("=" * 80)
    print("测试三阶段章节提取功能")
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
        print("✅ 提取器初始化完成")
        print()
        
        # 执行提取
        print("🚀 开始三阶段提取...")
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
            
            # 关系
            relationships = result.get('relationships', [])
            print(f"\n2️⃣  关系 (Relationships): {len(relationships)} 条")
            if relationships:
                for i, rel in enumerate(relationships[:5], 1):
                    print(f"   {i}. {rel.get('from')} --[{rel.get('type')}]--> {rel.get('to')}")
                    print(f"      描述: {rel.get('summary', '')}")
            else:
                print("   ⚠️  没有提取到任何关系")
            
            # 事件
            events = result.get('events', [])
            print(f"\n3️⃣  事件 (Events): {len(events)} 个")
            for i, event in enumerate(events[:3], 1):
                print(f"   {i}. {event.get('summary', '')[:50]}...")
            
            print("\n" + "=" * 80)
            print("✅ 三阶段提取测试完成")
            
        except Exception as e:
            print(f"\n❌ 提取失败: {e}")
            import traceback
            traceback.print_exc()
        
    finally:
        conn.close()
    
    print("\n" + "=" * 80)

if __name__ == "__main__":
    asyncio.run(test_three_stage_extraction())
