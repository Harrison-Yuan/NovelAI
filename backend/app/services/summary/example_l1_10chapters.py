"""
测试10章L1增强提取（原子单元格式）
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


async def test_10_chapters():
    """测试10章L1增强提取"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("10章L1增强提取测试（原子单元格式）")
    print("=" * 80)
    print()
    
    # 1. 获取章节
    print("Step 1: 获取章节数据...")
    chapters = await get_chapters_by_work_id(work_id)
    
    # 测试前10章
    test_chapters = chapters[:10]
    print(f"✅ 获取{len(test_chapters)}章用于测试")
    print()
    
    # 2. 初始化提取器
    print("Step 2: 初始化提取器...")
    extractor = UnifiedIndexExtractor(work_id, max_concurrency=5)
    await extractor.initialize()
    print("✅ 初始化完成")
    print()
    
    # 3. 并发提取10章
    print("Step 3: 并发提取10章L1（原子单元格式）...")
    print()
    
    tasks = []
    for chapter in test_chapters:
        task = extractor.extract_chapter_l1(
            chapter_id=chapter['id'],
            chapter_text=chapter['content'],
            chapter_title=chapter['title'],
            chapter_order=chapter['order']
        )
        tasks.append(task)
    
    # 并发执行
    atomic_units = await asyncio.gather(*tasks)
    
    print()
    print(f"✅ 提取完成：{len(atomic_units)}章")
    print()
    
    # 4. 统计分析
    print("=" * 80)
    print("📊 提取结果统计")
    print("=" * 80)
    print()
    
    total_entities = 0
    total_relations = 0
    total_events = 0
    total_state_changes = 0
    all_entities = set()
    
    for unit in atomic_units:
        total_entities += len(unit['graph_data']['entities'])
        total_relations += len(unit['graph_data']['relations'])
        total_events += len(unit['tree_data']['events'])
        total_state_changes += len(unit['graph_data']['state_changes'])
        
        # 收集所有实体名
        for entity in unit['graph_data']['entities']:
            all_entities.add(entity['name'])
    
    print(f"总计:")
    print(f"  章节数: {len(atomic_units)}")
    print(f"  实体数: {total_entities}个 (去重后: {len(all_entities)}个)")
    print(f"  关系数: {total_relations}个")
    print(f"  事件数: {total_events}个")
    print(f"  状态变更: {total_state_changes}个")
    print()
    
    print(f"平均每章:")
    print(f"  实体: {total_entities/len(atomic_units):.1f}个")
    print(f"  关系: {total_relations/len(atomic_units):.1f}个")
    print(f"  事件: {total_events/len(atomic_units):.1f}个")
    print()
    
    # 5. 展示前3章的详细数据
    print("=" * 80)
    print("📖 前3章详细数据")
    print("=" * 80)
    print()
    
    for i, unit in enumerate(atomic_units[:3], 1):
        print(f"【第{i}章：{unit['metadata']['chapter_title']}】")
        print()
        
        # tree_data
        tree_data = unit['tree_data']
        print(f"  摘要: {tree_data['one_line_summary']}")
        print(f"  关键词: {', '.join(tree_data['keywords'][:5])}")
        print(f"  事件数: {tree_data['event_count']}个 (高潮: {tree_data['climax_count']}个)")
        for j, event in enumerate(tree_data['events'][:3], 1):
            print(f"    {j}. {event['summary']} ({event['type']})")
        print()
        
        # graph_data
        graph_data = unit['graph_data']
        print(f"  实体: {len(graph_data['entities'])}个")
        entity_names = [e['name'] for e in graph_data['entities'][:5]]
        print(f"    {', '.join(entity_names)}")
        print()
        
        print(f"  关系: {len(graph_data['relations'])}个")
        for j, rel in enumerate(graph_data['relations'][:3], 1):
            print(f"    {j}. {rel['source']} --[{rel['relation_type']}]--> {rel['target']}")
        print()
        
        print(f"  状态变更: {len(graph_data['state_changes'])}个")
        for j, change in enumerate(graph_data['state_changes'][:2], 1):
            print(f"    {j}. {change['entity']}: {change['attr']} {change['old']} → {change['new']}")
        print()
        
        print("-" * 80)
        print()
    
    # 6. 实体频率分析
    print("=" * 80)
    print("👥 高频实体TOP10")
    print("=" * 80)
    print()
    
    entity_freq = {}
    for unit in atomic_units:
        for entity in unit['graph_data']['entities']:
            name = entity['name']
            entity_freq[name] = entity_freq.get(name, 0) + 1
    
    sorted_entities = sorted(entity_freq.items(), key=lambda x: x[1], reverse=True)
    
    for i, (name, freq) in enumerate(sorted_entities[:10], 1):
        print(f"  {i}. {name}: 出现{freq}次")
    print()
    
    # 7. 关系类型统计
    print("=" * 80)
    print("🔗 关系类型统计")
    print("=" * 80)
    print()
    
    relation_types = {}
    for unit in atomic_units:
        for rel in unit['graph_data']['relations']:
            rel_type = rel['relation_type']
            relation_types[rel_type] = relation_types.get(rel_type, 0) + 1
    
    sorted_relations = sorted(relation_types.items(), key=lambda x: x[1], reverse=True)
    
    for rel_type, count in sorted_relations:
        print(f"  {rel_type}: {count}次")
    print()
    
    # 8. 保存结果
    print("=" * 80)
    print("💾 保存结果")
    print("=" * 80)
    print()
    
    output_dir = Path("extraction_results") / work_id / "atomic_units_10chapters"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 保存每章数据
    for unit in atomic_units:
        chapter_num = unit['metadata']['chapter_num']
        output_file = output_dir / f"chapter_{chapter_num:04d}.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(unit, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 已保存{len(atomic_units)}章数据到: {output_dir}")
    
    # 保存统计摘要
    summary = {
        "total_chapters": len(atomic_units),
        "total_entities": total_entities,
        "unique_entities": len(all_entities),
        "total_relations": total_relations,
        "total_events": total_events,
        "total_state_changes": total_state_changes,
        "top_entities": sorted_entities[:20],
        "relation_types": sorted_relations
    }
    
    summary_file = output_dir / "summary.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 统计摘要已保存: {summary_file}")
    print()
    
    print("=" * 80)
    print("🎉 测试完成！")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_10_chapters())
