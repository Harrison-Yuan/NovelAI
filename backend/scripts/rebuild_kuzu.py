#!/usr/bin/env python3
"""
基于现有 L1/L2 数据重建 KuzuDB 并生成 relations.json

用途：迁移 KuzuDB 到新位置后，重建图数据（不需要重新提取 L1/L2）
"""

import asyncio
import json
import sys
from pathlib import Path

# 添加项目根目录
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from app.services.summary.l1_index_store import L1IndexStore

logger = get_logger(__name__)


async def rebuild_kuzu_from_existing_data(project_path: str):
    """
    基于现有 L1/L2 数据重建 KuzuDB
    
    流程：
    1. 从 L1 数据写入节点（Events/Persons）
    2. 从 L2 数据写入关系边
    3. 导出到 relations.json
    """
    path = Path(project_path)
    
    print(f"📂 项目路径: {path}")
    print(f"📂 新 KuzuDB 路径: {StorageConfig.get_kuzu_graph_dir(path)}")
    
    # 1. 获取 KuzuDB 客户端（会在新位置创建）
    from app.services.knowledge_graph.kuzu_client import get_kuzu_client
    kuzu_client = await get_kuzu_client(path)
    
    print("\n" + "="*50)
    print("📖 阶段 1: 从 L1 数据写入节点")
    print("="*50)
    
    # 读取 L1 数据
    l1_store = L1IndexStore(path)
    l1_list = l1_store.get_all_l1()
    
    if not l1_list:
        print("❌ 没有找到 L1 数据")
        return
    
    print(f"📚 加载了 {len(l1_list)} 个 L1 单元")
    
    # 写入节点
    event_count = 0
    person_count = 0
    persons_seen = set()
    
    for l1 in l1_list:
        metadata = l1.get("metadata", {})
        chapter_id = metadata.get("chapter_id", "")
        chapter_order = metadata.get("chapter_num", 0)
        
        # 从 tree_data 或 graph_data 获取事件
        tree_data = l1.get("tree_data", {})
        graph_data = l1.get("graph_data", {})
        events = graph_data.get("events", tree_data.get("events", []))
        
        for idx, event in enumerate(events):
            event_id = event.get("id", f"evt_{chapter_id}_{idx+1:02d}")
            
            # 获取参与者
            entities = event.get("entities", {})
            participants = entities.get("persons", event.get("participants", []))
            
            # 写入事件
            try:
                await kuzu_client.create_event(
                    event_id=event_id,
                    summary=event.get("summary", ""),
                    chapter_id=chapter_id,
                    location_text=entities.get("location", ""),
                    chronological_order=chapter_order * 100 + idx,
                    temporal_order=idx + 1,
                    importance=event.get("importance", 5),
                    tags=entities.get("items", []),
                    conflict_type=event.get("type", "")
                )
                event_count += 1
            except Exception as e:
                pass  # 忽略重复
            
            # 写入人物并建立参与关系
            for person_name in participants:
                if person_name not in persons_seen:
                    try:
                        await kuzu_client.merge_person(
                            name=person_name,
                            gender="未知",
                            description="",
                            chapter_id=chapter_id
                        )
                        persons_seen.add(person_name)
                        person_count += 1
                    except Exception as e:
                        pass
                
                try:
                    await kuzu_client.add_event_participant(
                        event_id=event_id,
                        person_name=person_name,
                        role="参与者"
                    )
                except Exception as e:
                    pass
    
    print(f"✅ 写入节点完成: {event_count} 个事件, {person_count} 个人物")
    
    print("\n" + "="*50)
    print("📖 阶段 2: 从 L2 数据写入关系边")
    print("="*50)
    
    # 读取 L2 数据
    ln_dir = StorageConfig.get_ln_index_dir(path)
    l2_dir = ln_dir / "L2"
    
    if not l2_dir.exists():
        print(f"❌ L2 目录不存在: {l2_dir}")
        return
    
    relationship_count = 0
    
    for l2_file in sorted(l2_dir.glob("*.json")):
        with open(l2_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        graph_data = data.get("graph_data", {})
        relationships = graph_data.get("relationships", [])
        
        for rel in relationships:
            source = rel.get("source", "")
            target = rel.get("target", "")
            rel_type = rel.get("relation_type", "互动")
            
            if source and target:
                try:
                    # 确保节点存在
                    await kuzu_client.merge_person(name=source, gender="未知", description="")
                    await kuzu_client.merge_person(name=target, gender="未知", description="")
                    
                    # 写入关系
                    await kuzu_client.add_person_relationship(
                        source_name=source,
                        target_name=target,
                        relation_type=rel_type,
                        strength=5
                    )
                    relationship_count += 1
                    print(f"  ✅ {source} --[{rel_type}]--> {target}")
                except Exception as e:
                    print(f"  ⚠️ {source} --[{rel_type}]--> {target}: {e}")
    
    print(f"\n✅ 写入关系边完成: {relationship_count} 条")
    
    print("\n" + "="*50)
    print("📖 阶段 3: 导出到 relations.json")
    print("="*50)
    
    # 查询并导出
    try:
        results = await kuzu_client.execute_query("""
            MATCH (a:Person)-[r:Interact]->(b:Person)
            RETURN a.name AS source, b.name AS target, r.type AS type, r.intensity AS strength
        """)
        
        # 构建 JSON
        edges = []
        for row in results:
            edges.append({
                "source": row.get("source", ""),
                "target": row.get("target", ""),
                "type": row.get("type", "互动"),
                "strength": row.get("strength", 5)
            })
        
        # 写入 World Bible
        from app.services.world_bible import WorldBibleStore
        from app.services.world_bible.models import Relations, RelationEdge
        
        store = WorldBibleStore(str(path))
        wb = store.load()
        
        if wb:
            wb.relations = Relations(edges=[
                RelationEdge(
                    source=e["source"],
                    target=e["target"],
                    type=e["type"],
                    frequency=1,
                    sentiment=0.0
                ) for e in edges
            ])
            store.save(wb)
            print(f"✅ 导出 {len(edges)} 条关系到 relations.json")
        
    except Exception as e:
        print(f"❌ 导出失败: {e}")
    
    print("\n" + "="*50)
    print("🎉 重建完成!")
    print("="*50)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python rebuild_kuzu.py <project_path>")
        print("示例: python rebuild_kuzu.py '/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net'")
        sys.exit(1)
    
    asyncio.run(rebuild_kuzu_from_existing_data(sys.argv[1]))
