"""
测试L1增强提取（原子单元格式）
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.chapter_service import get_chapters_by_work_id
import json
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_l1_enhanced():
    """测试L1增强提取"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("L1增强提取测试（原子单元格式）")
    print("=" * 80)
    print()
    
    # 1. 获取章节
    print("Step 1: 获取章节数据...")
    chapters = await get_chapters_by_work_id(work_id)
    
    # 测试第1章
    test_chapter = chapters[0]
    print(f"✅ 测试章节: 第{test_chapter['order']}章 - {test_chapter['title']}")
    print()
    
    # 2. 初始化提取器
    print("Step 2: 初始化提取器...")
    extractor = UnifiedIndexExtractor(work_id)
    await extractor.initialize()
    print("✅ 初始化完成")
    print()
    
    # 3. 提取增强版L1
    print("Step 3: 提取增强版L1（原子单元格式）...")
    atomic_unit = await extractor.extract_chapter_l1(
        chapter_id=test_chapter['id'],
        chapter_text=test_chapter['content'],
        chapter_title=test_chapter['title'],
        chapter_order=test_chapter['order']
    )
    print("✅ 提取完成")
    print()
    
    # 4. 展示结果
    print("=" * 80)
    print("📊 原子单元数据结构")
    print("=" * 80)
    print()
    
    print("【元数据】")
    print(f"  unit_id: {atomic_unit['unit_id']}")
    print(f"  章节号: {atomic_unit['metadata']['chapter_num']}")
    print(f"  标题: {atomic_unit['metadata']['chapter_title']}")
    print(f"  字数: {atomic_unit['metadata']['word_count']}")
    print()
    
    print("【索引树数据 (tree_data)】")
    tree_data = atomic_unit['tree_data']
    print(f"  一句话摘要: {tree_data['one_line_summary']}")
    print(f"  详细摘要: {tree_data['detailed_summary']}")
    print(f"  关键词: {', '.join(tree_data['keywords'])}")
    print(f"  事件数: {tree_data['event_count']}个 (高潮: {tree_data['climax_count']}个)")
    print(f"  关键事件:")
    for i, event in enumerate(tree_data['events'][:5], 1):
        print(f"    {i}. {event['summary']} ({event['type']}, 重要性:{event['importance']})")
    print()
    
    print("【知识图谱数据 (graph_data)】")
    graph_data = atomic_unit['graph_data']
    print(f"  实体数: {len(graph_data['entities'])}个")
    for entity in graph_data['entities'][:5]:
        print(f"    - {entity['name']} ({entity['type']}, {entity['role']}) - 重要性:{entity['importance']}")
    print()
    
    print(f"  关系数: {len(graph_data['relations'])}个")
    for rel in graph_data['relations'][:5]:
        print(f"    - {rel['source']} --[{rel['relation_type']}]--> {rel['target']} (情感: {rel['sentiment']})")
    print()
    
    print(f"  状态变更: {len(graph_data['state_changes'])}个")
    for change in graph_data['state_changes'][:3]:
        print(f"    - {change['entity']}: {change['attr']} {change['old']} → {change['new']}")
    print()
    
    print(f"  伏笔追踪: {len(graph_data['open_loops'])}个")
    for loop in graph_data['open_loops'][:3]:
        print(f"    - {loop['desc']} ({loop['status']})")
    print()
    
    print("【原文层】")
    print(f"  chunk_map: {len(atomic_unit['chunk_map'])}个段落")
    print()
    
    # 5. 保存结果
    output_file = Path("extraction_results") / work_id / "atomic_unit_demo.json"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(atomic_unit, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 结果已保存: {output_file}")
    print()
    
    print("=" * 80)
    print("🎉 测试完成！")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_l1_enhanced())
