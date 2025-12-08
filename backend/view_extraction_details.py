"""
查看提取的详细数据
"""

import asyncio
from app.db.session import SessionLocal
from app.models import Chapter
from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.services.deepseek_service import DeepSeekService
from app.services.knowledge_graph.prompts import build_unified_extraction_prompt
import json

async def view_extraction_details():
    """查看提取的详细数据"""
    
    db = SessionLocal()
    
    try:
        # 查找第一章
        first_chapter = db.query(Chapter).filter(
            Chapter.work_id == "Ckl67j"
        ).order_by(Chapter.order).first()
        
        if not first_chapter:
            print("❌ 未找到第一章")
            return
        
        print(f"📖 章节: {first_chapter.title}")
        print(f"   内容长度: {len(first_chapter.content)} 字符\n")
        
        # 构建 Prompt
        prompt = build_unified_extraction_prompt(
            chapter_text=first_chapter.content,
            chapter_id=first_chapter.id,
            chapter_order=first_chapter.order
        )
        
        # 调用 LLM
        llm_service = DeepSeekService(db)
        response = await llm_service.call_deepseek_async(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=4000
        )
        
        # 解析 JSON
        try:
            result = json.loads(response)
            
            print("=" * 80)
            print("提取结果详情")
            print("=" * 80)
            
            # 事件
            events = result.get("events", [])
            print(f"\n📅 事件 ({len(events)} 个):")
            for i, event in enumerate(events, 1):
                print(f"\n  {i}. {event.get('summary')}")
                print(f"     地点: {event.get('location', '未知')}")
                print(f"     参与者:")
                for p in event.get('participants', []):
                    print(f"       - {p.get('person')} ({p.get('role')})")
            
            # 实体
            entities = result.get("entities", {})
            persons = entities.get("persons", [])
            locations = entities.get("locations", [])
            
            print(f"\n👥 人物 ({len(persons)} 个):")
            for p in persons:
                print(f"  - {p.get('name')}: {p.get('desc', '')}")
            
            print(f"\n📍 地点 ({len(locations)} 个):")
            for l in locations:
                print(f"  - {l.get('name')} ({l.get('type', '')})")
            
            # 关系
            relationships = result.get("relationships", [])
            print(f"\n🔗 关系 ({len(relationships)} 条):")
            for r in relationships:
                print(f"  - {r.get('from')} -> {r.get('to')}: {r.get('type')} ({r.get('summary', '')})")
            
            # 分析问题
            print("\n" + "=" * 80)
            print("问题分析")
            print("=" * 80)
            
            # 从事件中应该产生的关系
            print(f"\n从事件中应该产生的关系:")
            event_based_relationships = []
            for event in events:
                participants = event.get('participants', [])
                if len(participants) >= 2:
                    # 任意两个参与者之间应该有关系
                    for i, p1 in enumerate(participants):
                        for p2 in participants[i+1:]:
                            event_based_relationships.append(
                                f"  - {p1.get('person')} <-> {p2.get('person')} (通过事件: {event.get('summary')[:30]}...)"
                            )
            
            for rel in event_based_relationships:
                print(rel)
            
            print(f"\n应该有 {len(event_based_relationships)} 条关系，但实际只有 {len(relationships)} 条")
            
        except json.JSONDecodeError as e:
            print(f"❌ JSON 解析失败: {e}")
            print(f"响应内容: {response[:500]}...")
            
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(view_extraction_details())
