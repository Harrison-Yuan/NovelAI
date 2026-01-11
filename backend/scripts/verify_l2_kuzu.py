#!/usr/bin/env python3
"""
验证 L2 关系数据写入 KuzuDB
"""

import asyncio
import json
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


async def test_l2_relationships_to_kuzu(project_path: str):
    """
    测试从 L2 读取 relationships 并写入 KuzuDB
    """
    path = Path(project_path)
    
    # 1. 读取 L2 数据
    ln_dir = StorageConfig.get_ln_index_dir(path)
    l2_dir = ln_dir / "L2"
    
    if not l2_dir.exists():
        print(f"❌ L2 目录不存在: {l2_dir}")
        return
    
    # 收集所有 L2 relationships
    all_relationships = []
    for l2_file in sorted(l2_dir.glob("*.json")):
        with open(l2_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        graph_data = data.get("graph_data", {})
        relationships = graph_data.get("relationships", [])
        
        print(f"📖 {l2_file.name}: {len(relationships)} 条关系")
        all_relationships.extend(relationships)
    
    print(f"\n📊 总计: {len(all_relationships)} 条关系")
    
    # 2. 写入 KuzuDB
    from app.services.knowledge_graph.kuzu_client import get_kuzu_client
    
    kuzu_client = await get_kuzu_client(path)
    
    success_count = 0
    for rel in all_relationships:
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
                success_count += 1
                print(f"  ✅ {source} --[{rel_type}]--> {target}")
            except Exception as e:
                print(f"  ❌ {source} --[{rel_type}]--> {target}: {e}")
    
    print(f"\n✅ 成功写入: {success_count}/{len(all_relationships)} 条关系")
    
    # 3. 查询验证
    print("\n🔍 查询 KuzuDB 中的关系...")
    try:
        results = await kuzu_client.execute_query("""
            MATCH (a:Person)-[r:Interact]->(b:Person)
            RETURN a.name, r.type, b.name
            LIMIT 20
        """)
        print(f"📊 KuzuDB 中共 {len(results)} 条关系（显示前20条）:")
        for row in results[:20]:
            print(f"   {row['a.name']} --[{row['r.type']}]--> {row['b.name']}")
    except Exception as e:
        print(f"❌ 查询失败: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python verify_l2_kuzu.py <project_path>")
        sys.exit(1)
    
    asyncio.run(test_l2_relationships_to_kuzu(sys.argv[1]))
