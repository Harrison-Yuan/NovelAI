#!/usr/bin/env python3
"""
测试 L1 ESM 模型提取
直接调用提取逻辑，不依赖 kuzu
"""

import asyncio
import sys
import json
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

async def test_l1_esm_extraction():
    """测试 L1 ESM 提取"""
    from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
    
    # 项目路径
    project_path = Path("/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net")
    
    print("=" * 60)
    print("测试 L1 ESM 模型提取（第一章）")
    print("=" * 60)
    
    # 初始化提取器（max_concurrency=1 避免并发问题）
    extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
    
    # 初始化（kuzu 初始化失败不影响 L1 提取）
    try:
        await extractor.initialize()
    except Exception as e:
        print(f"⚠️  Kuzu 初始化失败（预期）: {e}")
        print("继续进行 L1 提取...")
    
    # 读取第一章（需要找到正确的文件路径）
    # 尝试几个可能的路径
    possible_paths = [
        project_path / "content" / "第一卷 地球篇" / "第一章 罗峰.txt",
        project_path / "第一卷 地球篇" / "第一章 罗峰.txt",
        project_path / "第一章 罗峰.txt",
    ]
    
    chapter_file = None
    for path in possible_paths:
        if path.exists():
            chapter_file = path
            break
    
    if not chapter_file:
        print(f"❌ 未找到第一章文件")
        print(f"尝试的路径:")
        for p in possible_paths:
            print(f"  - {p}")
        return
    
    print(f"\n找到章节文件: {chapter_file}")
    
    with open(chapter_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    print(f"章节内容: {len(content)} 字符")
    
    # 提取
    print("\n开始提取...")
    try:
        result = await extractor.extract_chapter(
            chapter_id="chapter_0001_罗峰",
            chapter_order=1,
            chapter_title="罗峰",
            chapter_content=content
        )
        
        print(f"\n✅ 提取完成！")
        
        # 验证 ESM 数据
        tree_data = result.get("tree_data", {})
        graph_data = result.get("graph_data", {})
        
        events = tree_data.get("events", [])
        
        print(f"\n事件数量: {len(events)}")
        
        if events:
            print(f"\n检查前 3 个事件的 ESM 字段:")
            for i, event in enumerate(events[:3], 1):
                print(f"\n事件 {i}:")
                print(f"  - ID: {event.get('id')}")
                print(f"  - 摘要: {event.get('summary')}")
                print(f"  - preconditions: {len(event.get('preconditions', []))} 个")
                print(f"  - motivations: {len(event.get('motivations', []))} 个")
                print(f"  - effects: {len(event.get('effects', []))} 个")
                
                # 显示详细内容
                if event.get('motivations'):
                    print(f"    动机示例:")
                    for m in event['motivations'][:1]:
                        print(f"      {m}")
        
        # 检查 Graph 数据
        nodes = graph_data.get("nodes", [])
        edges = graph_data.get("edges", [])
        
        print(f"\nGraph 数据:")
        print(f"  - 节点: {len(nodes)} 个")
        print(f"  - 边: {len(edges)} 条")
        
        # 边类型统计
        edge_types = {}
        for edge in edges:
            label = edge.get('label', 'UNKNOWN')
            edge_types[label] = edge_types.get(label, 0) + 1
        
        print(f"\n  边类型统计:")
        for label, count in sorted(edge_types.items()):
            print(f"    - {label}: {count} 条")
        
        # 保存结果
        output_file = project_path / ".novelai" / "l1_index" / "chapter_0001_罗峰.json"
        print(f"\n保存位置: {output_file}")
        
        # 显示部分 Graph 边示例
        print(f"\nGraph 边示例（前 5 条）:")
        for edge in edges[:5]:
            print(f"  - {edge.get('from')} --[{edge.get('label')}]--> {edge.get('to')}")
        
        print(f"\n{'='*60}")
        print(f"✅ 测试完成！")
        print(f"请检查文件: {output_file}")
        print(f"{'='*60}")
        
    except Exception as e:
        print(f"\n❌ 提取失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_l1_esm_extraction())
