"""
动态索引构建器测试脚本

测试100章小说的动态索引构建（使用已有L1数据）
"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.dynamic_index_builder import DynamicIndexBuilderV2
from app.services.summary.dynamic_index_store import DynamicIndexStore
from app.services.summary.l1_index_store import L1IndexStore
import logging
import json

logger = logging.getLogger(__name__)


async def test_dynamic_builder():
    """测试动态索引构建器（使用已有L1数据）"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("动态索引构建器测试（使用已有L1数据）")
    print("=" * 80)
    print()
    
    # 1. 从L1数据库读取已有数据
    print("Step 1: 读取已有L1数据...")
    l1_store = L1IndexStore(work_id)
    
    # 获取所有L1数据（从JSON文件）
    all_l1_data = []
    extraction_dir = Path("extraction_results") / work_id
    
    # 读取所有JSON文件
    json_files = sorted(extraction_dir.glob("*.json"))
    
    for json_file in json_files[:100]:  # 最多100个
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                l1_data = json.load(f)
                if 'chapter_order' in l1_data:
                    all_l1_data.append(l1_data)
        except Exception as e:
            print(f"警告: 读取{json_file.name}失败: {e}")
    
    # 按章节顺序排序
    all_l1_data.sort(key=lambda x: x.get('chapter_order', 0))
    
    print(f"✅ 读取到{len(all_l1_data)}章L1数据")
    
    if len(all_l1_data) == 0:
        print("❌ 没有找到L1数据，请先运行L1提取")
        return
    
    print()
    
    # 2. 准备章节数据（模拟章节对象）
    test_chapters = []
    for l1 in all_l1_data:
        test_chapters.append({
            'id': l1['chapter_id'],
            'order': l1['chapter_order'],
            'title': l1.get('chapter_title', f"第{l1['chapter_order']}章"),
            'content': ''  # 不需要content，因为我们直接使用L1数据
        })
    
    # 3. 构建索引（跳过L1提取）
    print("Step 2: 构建动态索引（跳过L1提取）...")
    builder = DynamicIndexBuilderV2(work_id, test_chapters)
    
    # 手动设置L1节点（使用已有数据）
    builder.nodes[0] = {}
    for i, l1_data in enumerate(all_l1_data):
        node_id = f"L0_N{i:04d}"
        builder.nodes[0][node_id] = {
            "node_id": node_id,
            "layer": 0,
            "type": "chapter",
            "chapter_id": l1_data["chapter_id"],
            "chapter_order": l1_data["chapter_order"],
            "data": l1_data
        }
    
    builder.current_layer = 0
    
    # 初始化LLM服务
    await builder.l1_extractor.initialize()
    builder.llm_service = builder.l1_extractor.llm_service
    
    print(f"✅ 使用{len(builder.nodes[0])}个已有L1节点")
    print()
    
    # 4. 执行While循环聚合
    print("Step 3: 执行L2和ROOT聚合...")
    current_nodes = builder.nodes[0]
    
    iteration = 0
    max_iterations = 10
    
    try:
        while len(current_nodes) > 1:
            iteration += 1
            if iteration > max_iterations:
                logger.error(f"❌ 超过最大迭代次数({max_iterations})")
                break
            
            # 规划下一层
            plan = builder._plan_next_layer_v2(current_nodes)
            
            # 增加层级
            builder.current_layer += 1
            
            print(f"Layer {builder.current_layer} 规划: {plan['next_layer_size']}个节点, 分组={plan['grouping_factor']}, 策略={plan['prompt_strategy']}")
            
            # 构建下一层
            next_nodes = await builder._build_layer(current_nodes, plan)
            
            # 保存并更新
            builder.nodes[builder.current_layer] = next_nodes
            current_nodes = next_nodes
            
            print(f"✅ Layer {builder.current_layer}: 完成，{len(next_nodes)}个节点")
        
        # 5. 构建ROOT
        print()
        print("Step 4: 构建ROOT节点...")
        root = await builder._build_root(current_nodes)
        
        print()
        print("=" * 80)
        print("✅ 构建成功！")
        print("=" * 80)
        print()
        
        # 6. 显示结果
        print("📊 构建结果:")
        print(f"  总层数: {root['total_layers']}")
        print(f"  总章节: {root['total_chapters']}")
        print()
        
        print("🎯 主题思想:")
        if 'themes' in root:
            print(f"  核心主题: {root['themes'].get('core_theme', 'N/A')}")
            print(f"  次要主题: {len(root['themes'].get('sub_themes', []))}个")
            print(f"  哲学内核: {root['themes'].get('philosophical_core', 'N/A')}")
        print()
        
        print("📖 故事大纲:")
        if 'outline' in root:
            print(f"  故事结构: {root['outline'].get('story_structure', 'N/A')}")
            print(f"  分幕数: {len(root['outline'].get('acts', []))}幕")
            print(f"  高潮: {root['outline'].get('climax', 'N/A')}")
        print()
        
        print("👥 核心人物:")
        if 'characters' in root:
            chars = root['characters']
            protagonist = chars.get('protagonist', {})
            print(f"  主角: {protagonist.get('name', 'N/A')}")
            print(f"  主要角色: {len(chars.get('main_characters', []))}个")
            if chars.get('main_characters'):
                print("  角色列表:")
                for char in chars['main_characters'][:5]:
                    print(f"    - {char.get('name', 'N/A')}")
            print(f"  关系网络: {len(chars.get('relationships', []))}条关系")
        print()
        
        print("📈 统计数据:")
        if 'statistics' in root:
            stats = root['statistics']
            print(f"  总事件数: {stats.get('total_events', 0)}")
            print(f"  总角色数: {stats.get('total_characters', 0)}")
        print()
        
        # 7. 保存到存储
        print("Step 5: 保存到数据库...")
        store = DynamicIndexStore(work_id)
        
        # 保存所有层
        for layer, nodes in builder.nodes.items():
            store.save_layer(layer, nodes)
        
        # 保存ROOT
        store.save_root(root)
        
        print("✅ 保存完成")
        print()
        
        # 8. 导出JSON
        output_dir = Path("extraction_results") / work_id / "dynamic_index"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        output_file = output_dir / "root.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(root, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 导出ROOT: {output_file}")
        print()
        
        # 9. 层级统计
        print("📊 层级统计:")
        for layer in range(root['total_layers']):
            if layer in builder.nodes:
                node_count = len(builder.nodes[layer])
                print(f"  Layer {layer}: {node_count}个节点")
        
        print()
        print("=" * 80)
        print("🎉 测试完成！")
        print("=" * 80)
        
    except Exception as e:
        print()
        print("=" * 80)
        print(f"❌ 构建失败: {e}")
        print("=" * 80)
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_dynamic_builder())
