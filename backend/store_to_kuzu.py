#!/usr/bin/env python3
"""
将提取结果存入 KuzuDB
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import json
import os

async def store_to_kuzu():
    """将提取结果存入 KuzuDB"""
    
    print("=" * 80)
    print("存储提取结果到 KuzuDB")
    print("=" * 80)
    
    # 读取提取结果
    results_dir = "/Users/harrison/myDocument/novelai/backend/extraction_results"
    
    with open(f"{results_dir}/3_合并实体.json", "r", encoding="utf-8") as f:
        entities = json.load(f)
    
    with open(f"{results_dir}/4_关系提取.json", "r", encoding="utf-8") as f:
        relationships_data = json.load(f)
    
    print(f"\n📊 读取数据:")
    print(f"   人物: {len(entities['persons'])} 个")
    print(f"   地点: {len(entities['locations'])} 个")
    print(f"   物品: {len(entities['items'])} 个")
    print(f"   概念: {len(entities['concepts'])} 个")
    print(f"   关系: {len(relationships_data['relationships'])} 条")
    print(f"   事件: {len(relationships_data['events'])} 个")
    print(f"   冲突: {len(relationships_data['conflicts'])} 个\n")
    
    # 初始化 KuzuDB 客户端
    from app.services.knowledge_graph.kuzu_client import get_kuzu_client
    
    kuzu_client = await get_kuzu_client()
    
    # 章节 ID（示例）
    chapter_id = "kXRYra"
    
    # ⭐ 重要：先删除该章节的旧数据，避免数据累积
    print("\n🗑️  删除章节旧数据")
    print("-" * 80)
    try:
        await kuzu_client.delete_chapter_data(chapter_id)
        print("✅ 旧数据删除完成\n")
    except Exception as e:
        print(f"⚠️  删除旧数据失败（可能是首次存储）: {e}\n")
    
    print("📍 第一步：存储实体节点")
    print("-" * 80)
    
    # 1. 存储人物
    print(f"   存储 {len(entities['persons'])} 个人物...")
    for person in entities['persons']:
        try:
            await kuzu_client.merge_person(
                name=person['name'],
                gender=person.get('gender', '未知'),
                description=person.get('desc', ''),
                chapter_id=chapter_id
            )
            print(f"   ✅ {person['name']}")
        except Exception as e:
            print(f"   ❌ {person['name']}: {e}")
    
    # 2. 存储地点
    print(f"\n   存储 {len(entities['locations'])} 个地点...")
    for location in entities['locations']:
        try:
            await kuzu_client.merge_location(
                name=location['name'],
                location_type=location.get('type', ''),
                description=''
            )
            print(f"   ✅ {location['name']}")
        except Exception as e:
            print(f"   ❌ {location['name']}: {e}")
    
    # 3. 存储物品
    print(f"\n   存储 {len(entities['items'])} 个物品...")
    for item in entities['items']:
        try:
            await kuzu_client.merge_item(
                name=item['name'],
                item_type=item.get('type', ''),
                description=''
            )
            print(f"   ✅ {item['name']}")
        except Exception as e:
            print(f"   ❌ {item['name']}: {e}")
    
    # 4. 存储概念（使用 Item 表暂存，因为没有独立的 Concept 表）
    print(f"\n   存储 {len(entities['concepts'])} 个概念...")
    for concept in entities['concepts']:
        try:
            await kuzu_client.merge_item(
                name=concept['name'],
                item_type=concept.get('category', '概念'),
                description=''
            )
            print(f"   ✅ {concept['name']}")
        except Exception as e:
            print(f"   ❌ {concept['name']}: {e}")
    
    print(f"\n✅ 实体节点存储完成\n")
    
    # 第二步：存储关系边
    print("📍 第二步：存储关系边")
    print("-" * 80)
    
    # 1. 存储人物关系
    print(f"   存储 {len(relationships_data['relationships'])} 条人物关系...")
    for rel in relationships_data['relationships']:
        try:
            await kuzu_client.update_relationship(
                from_person=rel['source'],
                to_person=rel['target'],
                rel_type=rel['relation_type'],
                summary=rel.get('description', ''),
                chapter_id=chapter_id,
                is_new=True,
                is_changed=False,
                intensity=5
            )
            print(f"   ✅ {rel['source']} → {rel['target']}: {rel['relation_type']}")
        except Exception as e:
            print(f"   ❌ {rel['source']} → {rel['target']}: {e}")
    
    # 2. 存储事件
    print(f"\n   存储 {len(relationships_data['events'])} 个事件...")
    
    # 定义重要地标（这些会创建 HAPPENED_AT 关系）
    important_locations = {
        "宜安区第三高中", "武馆", "宜安区", "南岸小区", "比武台"
        # 可以根据实际情况扩展
    }
    
    for i, event in enumerate(relationships_data['events'], 1):
        try:
            event_id = f"{chapter_id}_event_{i}"
            importance_map = {"高": 8, "中": 5, "低": 3}
            importance = importance_map.get(event.get('importance', '中'), 5)
            
            # 获取地点信息
            location = event.get('location', '')
            is_important_location = location in important_locations
            
            # 创建事件节点
            await kuzu_client.create_event(
                event_id=event_id,
                summary=event.get('description', event['event_name']),
                chapter_id=chapter_id,
                location_text=location if not is_important_location else "",  # 普通地点存为文本
                chronological_order=i,
                importance=importance
            )
            print(f"   ✅ {event['event_name']}")
            
            # 只为重要地标创建 HAPPENED_AT 关系
            if is_important_location and location:
                try:
                    await kuzu_client.add_event_location(
                        event_id=event_id,
                        location_name=location,
                        chapter_id=chapter_id
                    )
                    print(f"      🏛️ 重要地标: {location}")
                except Exception as e:
                    print(f"      ⚠️  地标关联失败: {e}")
            elif location:
                print(f"      📍 普通地点: {location} (存为文本)")
            
            # ⭐ 添加事件参与者关系
            for participant in event.get('participants', []):
                try:
                    await kuzu_client.add_event_participant(
                        event_id=event_id,
                        person_name=participant,
                        role="参与者"
                    )
                    print(f"      👤 参与者: {participant}")
                except Exception as e:
                    print(f"      ⚠️  参与者关联失败: {e}")
                    
        except Exception as e:
            print(f"   ❌ {event['event_name']}: {e}")
    
    # 3. 存储冲突
    print(f"\n   存储 {len(relationships_data['conflicts'])} 个冲突...")
    for i, conflict in enumerate(relationships_data['conflicts'], 1):
        try:
            conflict_id = f"{chapter_id}_conflict_{i}"
            
            await kuzu_client.create_conflict(
                conflict_id=conflict_id,
                name=f"{conflict['conflict_type']}_{i}",
                conflict_type=conflict['conflict_type'],
                description=conflict.get('description', ''),
                start_chapter=chapter_id,
                current_status="进行中",
                importance=7
            )
            print(f"   ✅ {conflict['conflict_type']}")
            
            # 添加冲突涉及的人物
            for party in conflict.get('parties', []):
                try:
                    await kuzu_client.add_conflict_person(
                        conflict_id=conflict_id,
                        person_name=party,
                        role="参与者",
                        stance=""
                    )
                except Exception as e:
                    pass
                    
        except Exception as e:
            print(f"   ❌ {conflict['conflict_type']}: {e}")
    
    print(f"\n✅ 关系边存储完成\n")
    
    # 第三步：查询验证
    print("📍 第三步：查询验证")
    print("-" * 80)
    
    try:
        current_state = await kuzu_client.query_current_state(chapter_id)
        print(f"   当前章节有效关系: {len(current_state)} 条")
        
        # 显示前5条关系
        for rel in current_state[:5]:
            print(f"   - {rel}")
            
    except Exception as e:
        print(f"   ❌ 查询失败: {e}")
    
    print("\n" + "=" * 80)
    print("✅ 数据存储完成！")
    print("=" * 80)
    print("\n💡 提示：")
    print("   - 数据已存储到 KuzuDB")
    print("   - 前端可以通过 API 查询并使用 G6 展示")
    print("   - 数据库路径: ./data/kuzu_novel_graph")

if __name__ == "__main__":
    asyncio.run(store_to_kuzu())
