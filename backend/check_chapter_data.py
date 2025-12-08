"""
检查数据库中第一章的数据
"""
import asyncio
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

async def check_chapter_data():
    """检查第一章的数据"""
    
    kuzu_client = await get_kuzu_client()
    
    chapter_id = "nnmqxt"  # 第一章ID
    
    print("=" * 80)
    print(f"检查章节 {chapter_id} 的数据")
    print("=" * 80)
    
    # 1. 检查 Person 节点
    print("\n1. Person 节点:")
    person_query = """
    MATCH (p:Person)
    RETURN p.name, p.gender, p.description
    """
    result = kuzu_client.conn.execute(person_query)
    persons = []
    while result.has_next():
        row = result.get_next()
        persons.append(row[0])
        print(f"   - {row[0]} ({row[1]}): {row[2]}")
    
    print(f"\n   总计: {len(persons)} 个 Person")
    
    # 2. 检查 Location 节点
    print("\n2. Location 节点:")
    location_query = """
    MATCH (l:Location)
    RETURN l.name, l.type
    """
    result = kuzu_client.conn.execute(location_query)
    locations = []
    while result.has_next():
        row = result.get_next()
        locations.append(row[0])
        print(f"   - {row[0]} ({row[1]})")
    
    print(f"\n   总计: {len(locations)} 个 Location")
    
    # 3. 检查 Event 节点
    print("\n3. Event 节点:")
    event_query = """
    MATCH (e:Event)
    RETURN e.id, e.summary, e.chapter_id
    """
    result = kuzu_client.conn.execute(event_query)
    events = []
    events_by_chapter = {}
    while result.has_next():
        row = result.get_next()
        event_id = row[0]
        chapter = row[2]
        events.append(event_id)
        if chapter not in events_by_chapter:
            events_by_chapter[chapter] = []
        events_by_chapter[chapter].append(row[1])
    
    print(f"\n   总计: {len(events)} 个 Event")
    print(f"\n   按章节分组:")
    for ch, evs in sorted(events_by_chapter.items()):
        print(f"     - {ch}: {len(evs)} 个事件")
        if ch == chapter_id:
            for ev in evs:
                print(f"       * {ev}")
    
    # 4. 检查 Person-Location 关系
    print("\n4. Person-Location 关系 (LocatedAt):")
    pl_query = """
    MATCH (p:Person)-[r:LocatedAt]->(l:Location)
    RETURN p.name, l.name
    """
    result = kuzu_client.conn.execute(pl_query)
    pl_relations = []
    while result.has_next():
        row = result.get_next()
        pl_relations.append((row[0], row[1]))
        print(f"   - {row[0]} -> {row[1]}")
    
    print(f"\n   总计: {len(pl_relations)} 条 Person-Location 关系")
    
    # 5. 检查 Person-Person 关系
    print("\n5. Person-Person 关系 (Interact):")
    pp_query = """
    MATCH (p1:Person)-[r:Interact]->(p2:Person)
    RETURN p1.name, p2.name, r.relationship_type
    """
    result = kuzu_client.conn.execute(pp_query)
    pp_relations = []
    while result.has_next():
        row = result.get_next()
        pp_relations.append((row[0], row[1]))
        print(f"   - {row[0]} -> {row[1]} ({row[2]})")
    
    print(f"\n   总计: {len(pp_relations)} 条 Person-Person 关系")
    
    # 6. 检查 Person-Event 关系
    print("\n6. Person-Event 关系 (PARTICIPATED):")
    pe_query = """
    MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
    WHERE e.chapter_id = $chapter_id
    RETURN p.name, e.summary
    """
    result = kuzu_client.conn.execute(pe_query, {"chapter_id": chapter_id})
    pe_relations = []
    while result.has_next():
        row = result.get_next()
        pe_relations.append((row[0], row[1]))
        print(f"   - {row[0]} -> {row[1][:50]}...")
    
    print(f"\n   总计: {len(pe_relations)} 条 Person-Event 关系（第一章）")
    
    # 7. 总结
    print("\n" + "=" * 80)
    print("数据总结")
    print("=" * 80)
    print(f"Person: {len(persons)}")
    print(f"Location: {len(locations)}")
    print(f"Event (全部): {len(events)}")
    print(f"Event (第一章): {len(events_by_chapter.get(chapter_id, []))}")
    print(f"Person-Location 关系: {len(pl_relations)}")
    print(f"Person-Person 关系: {len(pp_relations)}")
    print(f"Person-Event 关系 (第一章): {len(pe_relations)}")
    
    # 8. 问题诊断
    print("\n" + "=" * 80)
    print("问题诊断")
    print("=" * 80)
    
    if len(events_by_chapter) > 1:
        print(f"⚠️  发现多个章节的数据！章节数: {len(events_by_chapter)}")
        print("   可能原因：数据累积，没有清理旧数据")
    
    if len(pl_relations) == 0:
        print("⚠️  没有 Person-Location 关系！")
        print("   这就是为什么没有 Combo 的原因")
    
    if len(persons) > len(events_by_chapter.get(chapter_id, [])) * 2:
        print(f"⚠️  Person 数量({len(persons)})远多于第一章事件数({len(events_by_chapter.get(chapter_id, []))})")
        print("   可能原因：数据累积")

if __name__ == "__main__":
    asyncio.run(check_chapter_data())
