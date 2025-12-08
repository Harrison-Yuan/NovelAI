"""
测试 graph_relationships API
"""
import asyncio
import json
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

async def test_api():
    print("=" * 80)
    print("测试 Graph Relationships API")
    print("=" * 80)
    
    kuzu_client = await get_kuzu_client()
    
    # 1. 查询所有节点
    print("\n📊 查询节点...")
    
    # Person
    persons_query = "MATCH (p:Person) RETURN p.name, p.gender, p.description"
    persons_result = kuzu_client.conn.execute(persons_query)
    persons = []
    while persons_result.has_next():
        row = persons_result.get_next()
        persons.append({"name": row[0], "gender": row[1], "desc": row[2]})
    print(f"   Person: {len(persons)} 个")
    for p in persons:
        print(f"      - {p['name']}")
    
    # Location
    locations_query = "MATCH (l:Location) RETURN l.name, l.type, l.description"
    locations_result = kuzu_client.conn.execute(locations_query)
    locations = []
    while locations_result.has_next():
        row = locations_result.get_next()
        locations.append({"name": row[0], "type": row[1], "desc": row[2]})
    print(f"   Location: {len(locations)} 个")
    for l in locations:
        print(f"      - {l['name']}")
    
    # Event
    events_query = "MATCH (e:Event) RETURN e.id, e.summary, e.chapter_id"
    events_result = kuzu_client.conn.execute(events_query)
    events = []
    while events_result.has_next():
        row = events_result.get_next()
        events.append({"id": row[0], "summary": row[1], "chapter_id": row[2]})
    print(f"   Event: {len(events)} 个")
    for e in events:
        print(f"      - {e['id']}: {e['summary']}")
    
    # 2. 查询所有边
    print("\n📊 查询边...")
    
    # Interact
    interact_query = """
    MATCH (a:Person)-[r:Interact]->(b:Person)
    RETURN a.name, b.name, r.type
    """
    interact_result = kuzu_client.conn.execute(interact_query)
    interact_edges = []
    while interact_result.has_next():
        row = interact_result.get_next()
        interact_edges.append({"from": row[0], "to": row[1], "type": row[2]})
    print(f"   Interact: {len(interact_edges)} 条")
    
    # PARTICIPATED
    participated_query = """
    MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
    RETURN p.name, e.id, r.role
    """
    participated_result = kuzu_client.conn.execute(participated_query)
    participated_edges = []
    while participated_result.has_next():
        row = participated_result.get_next()
        participated_edges.append({"person": row[0], "event": row[1], "role": row[2]})
    print(f"   PARTICIPATED: {len(participated_edges)} 条")
    for edge in participated_edges:
        print(f"      - {edge['person']} -> {edge['event']}")
    
    # HAPPENED_AT
    happened_at_query = """
    MATCH (e:Event)-[r:HAPPENED_AT]->(l:Location)
    RETURN e.id, l.name
    """
    happened_at_result = kuzu_client.conn.execute(happened_at_query)
    happened_at_edges = []
    while happened_at_result.has_next():
        row = happened_at_result.get_next()
        happened_at_edges.append({"event": row[0], "location": row[1]})
    print(f"   HAPPENED_AT: {len(happened_at_edges)} 条")
    for edge in happened_at_edges:
        print(f"      - {edge['event']} -> {edge['location']}")
    
    print(f"\n总计:")
    print(f"   节点: {len(persons) + len(locations) + len(events)}")
    print(f"   边: {len(interact_edges) + len(participated_edges) + len(happened_at_edges)}")

if __name__ == "__main__":
    asyncio.run(test_api())
