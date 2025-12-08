#!/usr/bin/env python3
"""
直接查询 KùzuDB 数据库检查数据
"""
import sys
import os

# 添加项目路径
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import kuzu

async def check_kuzu_data():
    """检查 KùzuDB 中的数据"""
    db_path = "/Users/harrison/myDocument/novelai/backend/data/kuzu_novel_graph"
    
    print("=" * 70)
    print("检查 KùzuDB 数据库")
    print("=" * 70)
    print(f"数据库路径: {db_path}")
    print()
    
    # 连接数据库
    db = kuzu.Database(db_path)
    conn = kuzu.Connection(db)
    
    # 1. 查询所有 Person 节点（不去重）
    print("1️⃣  查询所有 Person 节点（不去重）:")
    print("-" * 70)
    query = "MATCH (p:Person) RETURN p.name, p.gender, p.description"
    result = conn.execute(query)
    
    persons = []
    while result.has_next():
        row = result.get_next()
        persons.append(row[0])
        print(f"  - {row[0]} ({row[1]})")
    
    print(f"\n总计: {len(persons)} 条记录")
    print(f"唯一人物: {len(set(persons))} 个")
    if len(persons) != len(set(persons)):
        print(f"⚠️  发现重复！重复的人物: {[p for p in set(persons) if persons.count(p) > 1]}")
    print()
    
    # 2. 查询所有 Person 节点（去重）
    print("2️⃣  查询所有 Person 节点（DISTINCT）:")
    print("-" * 70)
    query = "MATCH (p:Person) RETURN DISTINCT p.name"
    result = conn.execute(query)
    
    distinct_persons = []
    while result.has_next():
        row = result.get_next()
        distinct_persons.append(row[0])
        print(f"  - {row[0]}")
    
    print(f"\n总计: {len(distinct_persons)} 个唯一人物")
    print()
    
    # 3. 查询所有 Location 节点
    print("3️⃣  查询所有 Location 节点:")
    print("-" * 70)
    query = "MATCH (l:Location) RETURN l.name, l.type"
    result = conn.execute(query)
    
    locations = []
    while result.has_next():
        row = result.get_next()
        locations.append(row[0])
        print(f"  - {row[0]} ({row[1]})")
    
    print(f"\n总计: {len(locations)} 条记录")
    print(f"唯一地点: {len(set(locations))} 个")
    print()
    
    # 4. 查询所有 Event 节点
    print("4️⃣  查询所有 Event 节点:")
    print("-" * 70)
    query = "MATCH (e:Event) RETURN e.id, e.summary LIMIT 10"
    result = conn.execute(query)
    
    events = []
    while result.has_next():
        row = result.get_next()
        events.append(row[0])
        print(f"  - {row[0]}: {row[1][:50]}...")
    
    print(f"\n总计: {len(events)} 条记录")
    print()
    
    # 5. 查询所有 Interact 关系
    print("5️⃣  查询所有 Interact 关系:")
    print("-" * 70)
    query = """
    MATCH (a:Person)-[r:Interact]->(b:Person)
    RETURN a.name, b.name, r.type, r.end_chapter
    """
    result = conn.execute(query)
    
    count = 0
    while result.has_next():
        row = result.get_next()
        count += 1
        status = "有效" if row[3] is None or row[3] == '' else f"已结束({row[3]})"
        print(f"  {count}. {row[0]} --[{row[2]}]--> {row[1]} ({status})")
    
    print(f"\n总计: {count} 条关系")
    print()
    
    # 6. 查询当前有效的关系
    print("6️⃣  查询当前有效的 Interact 关系 (end_chapter IS NULL OR end_chapter = ''):")
    print("-" * 70)
    query = """
    MATCH (a:Person)-[r:Interact]->(b:Person)
    WHERE r.end_chapter IS NULL OR r.end_chapter = ''
    RETURN a.name, b.name, r.type
    """
    result = conn.execute(query)
    
    count = 0
    while result.has_next():
        row = result.get_next()
        count += 1
        print(f"  {count}. {row[0]} --[{row[2]}]--> {row[1]}")
    
    print(f"\n总计: {count} 条有效关系")
    print()
    
    print("=" * 70)
    print("检查完成")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(check_kuzu_data())
