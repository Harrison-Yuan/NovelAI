"""
反向索引测试
测试构建、查询和缓存
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.inverted_index_builder import InvertedIndexBuilder
from app.services.summary.inverted_index_query import InvertedIndexQuery
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def test_inverted_index():
    """测试反向索引"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("反向索引测试")
    print("=" * 80)
    print()
    
    # 1. 构建索引
    print("Step 1: 构建反向索引...")
    builder = InvertedIndexBuilder(work_id)
    index = builder.build_inverted_index()
    
    print(f"✅ 索引构建完成")
    print(f"   - 总章节: {index['statistics']['total_chapters']}")
    print(f"   - 关键词: {index['statistics']['total_keywords']}")
    print(f"   - 实体: {index['statistics']['total_entities']}")
    print(f"   - 事件类型: {index['statistics']['total_event_types']}")
    print(f"   - 关系类型: {index['statistics']['total_relation_types']}")
    print()
    
    # 2. 测试查询
    print("Step 2: 测试查询...")
    query = InvertedIndexQuery(work_id)
    
    # 2.1 关键词查询
    print("\n【关键词查询】")
    keywords = query.get_all_keywords()[:5]
    for keyword in keywords:
        chapters = query.search_by_keyword(keyword)
        print(f"  '{keyword}': 出现在章节 {chapters[:5]}...")
    
    # 2.2 实体查询
    print("\n【实体查询】")
    entities = query.get_all_entities()[:3]
    for entity_name in entities:
        entity_info = query.search_by_entity(entity_name)
        if entity_info:
            print(f"  {entity_name}:")
            print(f"    - 角色: {entity_info['role']}")
            print(f"    - 重要性: {entity_info['importance']}")
            print(f"    - 出现章节: {len(entity_info['chapters'])}章")
            print(f"    - 关键事件: {len(entity_info['key_events'])}个")
    
    # 2.3 时间线查询
    print("\n【时间线查询】")
    if entities:
        timeline = query.get_entity_timeline(entities[0])
        print(f"  {entities[0]}的时间线:")
        for event in timeline[:3]:
            print(f"    - 第{event['chapter']}章: {event['summary']}")
    
    # 2.4 章节摘要查询
    print("\n【章节摘要查询】")
    chapter_summary = query.get_chapter_summary(1)
    if chapter_summary:
        print(f"  第{chapter_summary['chapter_num']}章: {chapter_summary['title']}")
        print(f"    摘要: {chapter_summary['summary'][:100]}...")
        print(f"    关键词: {', '.join(chapter_summary['keywords'][:5])}")
    
    # 3. 缓存统计
    print("\n" + "=" * 80)
    print("📊 缓存统计")
    print("=" * 80)
    cache_stats = query.get_cache_stats()
    print(f"  缓存项数: {cache_stats['items']}")
    print(f"  内存占用: {cache_stats['memory_mb']:.2f}MB / {cache_stats['max_memory_mb']:.2f}MB")
    print(f"  使用率: {cache_stats['usage_percent']:.1f}%")
    print()
    
    print("=" * 80)
    print("🎉 测试完成！")
    print("=" * 80)


if __name__ == "__main__":
    test_inverted_index()
