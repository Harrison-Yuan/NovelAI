#!/usr/bin/env python3
"""
简化测试 - 不使用 KuzuDB，直接测试三阶段提取
"""
import sys
import os
import asyncio
import sqlite3
import json
from datetime import datetime

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

async def test_simple_extraction():
    """简化的三阶段提取测试"""
    
    # 创建输出目录
    output_dir = "/Users/harrison/myDocument/novelai/backend/extraction_results"
    os.makedirs(output_dir, exist_ok=True)
    
    print("=" * 80)
    print("三阶段章节提取测试 - 罗峰")
    print("=" * 80)
    print()
    
    # 从数据库获取章节
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT id, title, work_id, content, "order"
        FROM chapters
        WHERE title = '罗峰' AND content IS NOT NULL
        LIMIT 1
    """)
    
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        print("❌ 未找到章节")
        return
    
    chapter_id, title, work_id, content, chapter_order = row
    
    print(f"📖 章节: {title}")
    print(f"   长度: {len(content)} 字符\n")
    
    # 第一阶段：代码切割
    print("📍 第一阶段：代码切割为80字片段")
    print("-" * 80)
    
    from app.services.knowledge_graph.dual_channel_extractor import DualChannelExtractor
    
    # 创建临时提取器（不初始化 KuzuDB）
    extractor = DualChannelExtractor()
    
    # 初始化 Qwen 服务
    from app.services.qwen_service import get_qwen_service
    extractor.qwen_service = await get_qwen_service()
    
    # 初始化 DeepSeek 服务
    from app.services.deepseek_service import get_deepseek_service
    from app.core.database import get_db
    
    # 创建数据库会话
    db_gen = get_db()
    db = next(db_gen)
    
    try:
        extractor.deepseek_service = await get_deepseek_service(db)
    finally:
        db.close()


    
    # 执行切割
    chunks = await extractor._split_scenes(content)
    
    with open(f"{output_dir}/1_切割片段.json", "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 切割完成: {len(chunks)} 个片段")
    print(f"✅ 已保存: {output_dir}/1_切割片段.json\n")
    
    # 第二阶段：实体提取
    print("📍 第二阶段：Qwen3 提取实体")
    print("-" * 80)
    
    all_entities = {
        "persons": [],
        "locations": [],
        "items": [],
        "concepts": []
    }
    
    chunk_entities_list = []
    for i, chunk in enumerate(chunks[:10], 1):  # 只处理前10个片段作为示例
        print(f"   处理片段 {i}/{min(10, len(chunks))}...")
        chunk_entities = await extractor._extract_scene_entities(chunk)
        chunk_entities_list.append({
            "chunk_id": i,
            "chunk_summary": chunk.get('summary'),
            "entities": chunk_entities
        })
        
        # 合并实体
        extractor._merge_entities(all_entities, chunk_entities)
        
        print(f"   ✅ 提取: {len(chunk_entities.get('persons', []))} 人物, "
              f"{len(chunk_entities.get('locations', []))} 地点")
    
    with open(f"{output_dir}/2_片段实体.json", "w", encoding="utf-8") as f:
        json.dump(chunk_entities_list, f, ensure_ascii=False, indent=2)
    
    with open(f"{output_dir}/3_合并实体.json", "w", encoding="utf-8") as f:
        json.dump(all_entities, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 实体提取完成")
    print(f"   总计: {len(all_entities['persons'])} 人物, "
          f"{len(all_entities['locations'])} 地点, "
          f"{len(all_entities['items'])} 物品")
    print(f"✅ 已保存: {output_dir}/2_片段实体.json")
    print(f"✅ 已保存: {output_dir}/3_合并实体.json\n")
    
    # 第三阶段：关系提取
    print("📍 第三阶段：DeepSeek 提取关系")
    print("-" * 80)
    
    relationships_result = await extractor._extract_relationships(
        chapter_text=content,
        all_entities=all_entities,
        chapter_id=chapter_id,
        chapter_order=chapter_order or 1
    )
    
    with open(f"{output_dir}/4_关系提取.json", "w", encoding="utf-8") as f:
        json.dump(relationships_result, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 关系提取完成")
    print(f"   关系: {len(relationships_result.get('relationships', []))} 条")
    print(f"   事件: {len(relationships_result.get('events', []))} 个")
    print(f"✅ 已保存: {output_dir}/4_关系提取.json\n")
    
    print("=" * 80)
    print(f"✅ 所有结果已保存到: {output_dir}")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(test_simple_extraction())
