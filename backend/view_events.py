"""
查看 LLM 提取的事件数据
"""
import asyncio
from app.db.session import SessionLocal
from app.models import Chapter
from app.services.deepseek_service import DeepSeekService
from app.services.knowledge_graph.prompts import build_unified_extraction_prompt
import json

async def view_events():
    db = SessionLocal()
    
    try:
        # 查找第一章
        first_chapter = db.query(Chapter).filter(
            Chapter.work_id == "Ckl67j"
        ).order_by(Chapter.order).first()
        
        if not first_chapter:
            print("❌ 未找到第一章")
            return
        
        print(f"📖 章节: {first_chapter.title}\n")
        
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
            
            events = result.get("events", [])
            print(f"📅 提取了 {len(events)} 个事件:\n")
            
            for i, event in enumerate(events, 1):
                print(f"{i}. {event.get('summary')}")
                print(f"   地点: {event.get('location', '❌ 无地点')}")
                print(f"   参与者: {[p.get('person') for p in event.get('participants', [])]}")
                print()
            
            # 统计有地点的事件
            events_with_location = [e for e in events if e.get('location')]
            print(f"\n统计:")
            print(f"  - 总事件数: {len(events)}")
            print(f"  - 有地点的事件: {len(events_with_location)}")
            print(f"  - 无地点的事件: {len(events) - len(events_with_location)}")
            
        except json.JSONDecodeError as e:
            print(f"❌ JSON 解析失败: {e}")
            
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(view_events())
