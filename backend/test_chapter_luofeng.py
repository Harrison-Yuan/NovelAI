#!/usr/bin/env python3
"""
测试三阶段提取 - 使用数据库中的"第一章罗锋"
输出每个阶段的详细结果到文件
"""
import sys
import os
import asyncio
import sqlite3
import json
from datetime import datetime

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor

async def test_chapter_extraction():
    """测试章节提取并保存每个阶段的结果"""
    
    # 创建输出目录
    output_dir = "/Users/harrison/myDocument/novelai/backend/extraction_results"
    os.makedirs(output_dir, exist_ok=True)
    
    print("=" * 80)
    print("三阶段章节提取测试 - 第一章罗锋")
    print("=" * 80)
    print()
    
    # 从数据库获取章节
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 查询"罗峰"章节
        cursor.execute("""
            SELECT id, title, work_id, content, "order"
            FROM chapters
            WHERE title = '罗峰' AND content IS NOT NULL AND content != ''
            LIMIT 1
        """)
        
        row = cursor.fetchone()
        if not row:
            print("❌ 未找到'第一章罗锋'章节")
            return
        
        chapter_id, title, work_id, content, chapter_order = row
        
        print(f"📖 找到章节:")
        print(f"   ID: {chapter_id}")
        print(f"   标题: {title}")
        print(f"   作品ID: {work_id}")
        print(f"   内容长度: {len(content)} 字符")
        print(f"   内容预览: {content[:200]}...")
        print()
        
        # 保存原始章节内容
        with open(f"{output_dir}/0_原始章节.txt", "w", encoding="utf-8") as f:
            f.write(f"章节ID: {chapter_id}\n")
            f.write(f"标题: {title}\n")
            f.write(f"作品ID: {work_id}\n")
            f.write(f"章节顺序: {chapter_order}\n")
            f.write(f"内容长度: {len(content)} 字符\n")
            f.write("=" * 80 + "\n\n")
            f.write(content)
        print(f"✅ 已保存: {output_dir}/0_原始章节.txt")
        
        # 获取提取器
        print("\n🔧 初始化提取器...")
        extractor = await get_dual_channel_extractor()
        print("✅ 提取器初始化完成\n")
        
        # 手动执行三阶段提取
        print("🚀 开始三阶段提取...")
        print("=" * 80)
        
        # 第一阶段：场景拆分
        print("\n📍 第一阶段：场景拆分")
        print("-" * 80)
        scenes = await extractor._split_scenes(content)
        
        with open(f"{output_dir}/1_场景拆分结果.json", "w", encoding="utf-8") as f:
            json.dump(scenes, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 场景拆分完成: {len(scenes)} 个场景")
        print(f"✅ 已保存: {output_dir}/1_场景拆分结果.json")
        
        # 显示场景摘要
        for i, scene in enumerate(scenes, 1):
            print(f"\n   场景 {i}:")
            print(f"   - 摘要: {scene.get('summary', 'N/A')}")
            print(f"   - 地点: {scene.get('location', 'N/A')}")
            print(f"   - 角色: {', '.join(scene.get('main_characters', []))}")
        
        # 第二阶段：实体提取
        print("\n\n📍 第二阶段：实体提取")
        print("-" * 80)
        
        all_entities = {
            "persons": [],
            "locations": [],
            "items": [],
            "concepts": []
        }
        
        scene_entities_list = []
        for i, scene in enumerate(scenes, 1):
            print(f"\n   处理场景 {i}/{len(scenes)}...")
            scene_entities = await extractor._extract_scene_entities(scene)
            scene_entities_list.append({
                "scene_id": i,
                "scene_summary": scene.get('summary'),
                "entities": scene_entities
            })
            
            # 合并实体
            extractor._merge_entities(all_entities, scene_entities)
            
            print(f"   ✅ 提取: {len(scene_entities.get('persons', []))} 人物, "
                  f"{len(scene_entities.get('locations', []))} 地点, "
                  f"{len(scene_entities.get('items', []))} 物品")
        
        # 保存场景级实体
        with open(f"{output_dir}/2_场景实体提取.json", "w", encoding="utf-8") as f:
            json.dump(scene_entities_list, f, ensure_ascii=False, indent=2)
        
        # 保存合并后的实体
        with open(f"{output_dir}/3_合并后实体.json", "w", encoding="utf-8") as f:
            json.dump(all_entities, f, ensure_ascii=False, indent=2)
        
        print(f"\n✅ 实体提取完成")
        print(f"   总计: {len(all_entities['persons'])} 人物, "
              f"{len(all_entities['locations'])} 地点, "
              f"{len(all_entities['items'])} 物品, "
              f"{len(all_entities['concepts'])} 概念")
        print(f"✅ 已保存: {output_dir}/2_场景实体提取.json")
        print(f"✅ 已保存: {output_dir}/3_合并后实体.json")
        
        # 第三阶段：关系提取
        print("\n\n📍 第三阶段：关系提取（DeepSeek）")
        print("-" * 80)
        
        relationships_result = await extractor._extract_relationships(
            chapter_text=content,
            all_entities=all_entities,
            chapter_id=chapter_id,
            chapter_order=chapter_order or 1
        )
        
        with open(f"{output_dir}/4_关系提取结果.json", "w", encoding="utf-8") as f:
            json.dump(relationships_result, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 关系提取完成")
        print(f"   关系: {len(relationships_result.get('relationships', []))} 条")
        print(f"   事件: {len(relationships_result.get('events', []))} 个")
        print(f"   矛盾: {len(relationships_result.get('conflicts', []))} 个")
        print(f"   设定: {len(relationships_result.get('settings', []))} 个")
        print(f"✅ 已保存: {output_dir}/4_关系提取结果.json")
        
        # 生成总结报告
        print("\n\n📊 生成总结报告...")
        report = f"""三阶段章节提取测试报告
{'=' * 80}

章节信息:
  ID: {chapter_id}
  标题: {title}
  内容长度: {len(content)} 字符

第一阶段 - 场景拆分:
  场景数量: {len(scenes)}
  
第二阶段 - 实体提取:
  人物: {len(all_entities['persons'])} 个
  地点: {len(all_entities['locations'])} 个
  物品: {len(all_entities['items'])} 个
  概念: {len(all_entities['concepts'])} 个

第三阶段 - 关系提取:
  关系: {len(relationships_result.get('relationships', []))} 条
  事件: {len(relationships_result.get('events', []))} 个
  矛盾: {len(relationships_result.get('conflicts', []))} 个
  设定: {len(relationships_result.get('settings', []))} 个

详细结果文件:
  0_原始章节.txt - 原始章节内容
  1_场景拆分结果.json - 场景拆分详情
  2_场景实体提取.json - 每个场景的实体
  3_合并后实体.json - 合并去重后的实体
  4_关系提取结果.json - 关系、事件、矛盾等

生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        
        with open(f"{output_dir}/5_总结报告.txt", "w", encoding="utf-8") as f:
            f.write(report)
        
        print(report)
        print(f"✅ 已保存: {output_dir}/5_总结报告.txt")
        
        print("\n" + "=" * 80)
        print(f"✅ 所有结果已保存到: {output_dir}")
        print("=" * 80)
        
    finally:
        conn.close()

if __name__ == "__main__":
    asyncio.run(test_chapter_extraction())
