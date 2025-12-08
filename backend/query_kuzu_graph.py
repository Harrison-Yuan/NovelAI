"""
查询 KùzuDB 中的关系图谱数据
"""
import sys
import os
sys.path.insert(0, os.path.abspath('.'))

import asyncio
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

async def query_graph_data():
    """查询图谱数据"""
    client = await get_kuzu_client()
    
    print("=" * 60)
    print("查询 KùzuDB 关系图谱数据")
    print("=" * 60)
    print()
    
    # 1. 查询所有人物
    print("📊 人物节点:")
    print("-" * 60)
    try:
        query = "MATCH (p:Person) RETURN p.name, p.gender, p.description LIMIT 10"
        result = client.conn.execute(query)
        count = 0
        while result.has_next():
            row = result.get_next()
            count += 1
            print(f"  {count}. {row[0]} ({row[1]}) - {row[2][:50] if row[2] else ''}")
        print(f"总计: {count} 个人物")
    except Exception as e:
        print(f"  ❌ 查询失败: {e}")
    print()
    
    # 2. 查询所有关系
    print("🔗 人物关系:")
    print("-" * 60)
    try:
        query = """
        MATCH (a:Person)-[r:Interact]->(b:Person)
        RETURN a.name, r.type, b.name, r.summary, r.intensity, r.start_chapter, r.end_chapter
        LIMIT 20
        """
        result = client.conn.execute(query)
        count = 0
        while result.has_next():
            row = result.get_next()
            count += 1
            status = "当前有效" if row[6] is None else f"已结束({row[6]})"
            print(f"  {count}. {row[0]} --[{row[1]}]--> {row[2]}")
            print(f"      描述: {row[3][:50] if row[3] else ''}")
            print(f"      强度: {row[4]}, 开始: {row[5]}, 状态: {status}")
        print(f"总计: {count} 个关系")
    except Exception as e:
        print(f"  ❌ 查询失败: {e}")
    print()
    
    # 3. 查询当前有效的关系（用于图谱展示）
    print("✨ 当前有效关系 (end_chapter IS NULL):")
    print("-" * 60)
    try:
        query = """
        MATCH (a:Person)-[r:Interact]->(b:Person)
        WHERE r.end_chapter IS NULL
        RETURN a.name, r.type, b.name, r.summary, r.intensity
        """
        result = client.conn.execute(query)
        count = 0
        relationships = []
        while result.has_next():
            row = result.get_next()
            count += 1
            relationships.append({
                'source': row[0],
                'type': row[1],
                'target': row[2],
                'summary': row[3],
                'intensity': row[4]
            })
            print(f"  {count}. {row[0]} --[{row[1]}]--> {row[2]} (强度: {row[4]})")
        print(f"总计: {count} 个当前有效关系")
        print()
        
        # 输出 JSON 格式（用于前端）
        if relationships:
            print("📋 JSON 格式 (前端可用):")
            print("-" * 60)
            import json
            print(json.dumps(relationships, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"  ❌ 查询失败: {e}")
    print()
    
    print("=" * 60)
    print("查询完成")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(query_graph_data())
