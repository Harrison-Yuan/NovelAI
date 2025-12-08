#!/usr/bin/env python3
"""
测试三阶段提取逻辑
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import sqlite3

async def test_three_stage_extraction():
    print("=" * 80)
    print("测试三阶段提取逻辑")
    print("=" * 80)
    
    # 1. 获取测试章节
    db_path = "/Users/harrison/.novelai/novelai.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT id, content FROM chapters WHERE title = '罗峰' LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        print("❌ 未找到测试章节")
        return
    
    chapter_id, content = row
    print(f"\n📖 章节ID: {chapter_id}")
    print(f"📖 章节长度: {len(content)} 字符\n")
    
    # 2. 初始化提取器
    from app.services.knowledge_graph.dual_channel_extractor import DualChannelExtractor
    
    extractor = DualChannelExtractor()
    await extractor.initialize()
    
    print("✅ 提取器初始化完成\n")
    
    # 3. 执行提取
    print("🚀 开始三阶段提取...\n")
    
    try:
        result = await extractor.extract_chapter(
            chapter_id=chapter_id,
            chapter_text=content,
            chapter_order=1,
            work_id="test_work",
            user_id=1
        )
        
        print("\n" + "=" * 80)
        print("✅ 提取完成！")
        print("=" * 80)
        print(f"\n📊 提取结果统计:")
        print(f"   实体总数: {result.get('entities_count', 0)}")
        print(f"   人物关系: {result.get('relationships_count', 0)}")
        print(f"   事件数量: {result.get('events_count', 0)}")
        print(f"   冲突数量: {result.get('conflicts_count', 0)}")
        print(f"   文风切片: {result.get('chunks_count', 0)}")
        
        # 4. 验证数据
        print(f"\n🔍 验证KuzuDB数据...")
        
        from app.services.knowledge_graph.kuzu_client import get_kuzu_client
        kuzu_client = await get_kuzu_client()
        
        # 查询事件
        events_query = """
        MATCH (e:Event)
        RETURN e.id, e.summary, e.temporal_order, e.time_indicator, e.location_text
        ORDER BY e.temporal_order
        LIMIT 10
        """
        events_result = kuzu_client.conn.execute(events_query)
        events = []
        while events_result.has_next():
            row = events_result.get_next()
            events.append({
                "id": row[0],
                "summary": row[1],
                "temporal_order": row[2],
                "time_indicator": row[3],
                "location_text": row[4]
            })
        
        print(f"\n📅 事件列表（按时间顺序）:")
        for i, event in enumerate(events, 1):
            print(f"   {i}. [{event['temporal_order']}] {event['summary'][:30]}...")
            if event['time_indicator']:
                print(f"      ⏱️  时间: {event['time_indicator']}")
            if event['location_text']:
                print(f"      📍 地点: {event['location_text']}")
        
        print("\n✅ 测试完成！")
        
    except Exception as e:
        print(f"\n❌ 提取失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_three_stage_extraction())
