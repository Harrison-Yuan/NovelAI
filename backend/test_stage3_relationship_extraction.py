#!/usr/bin/env python3
"""
第三阶段测试：关系提取（使用 DeepSeek）
"""
import sys
import os
import asyncio
import sqlite3

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.deepseek_service import DeepSeekService
from app.services.knowledge_graph.relationship_prompts import build_relationship_extraction_prompt
from app.db.session import SessionLocal
import json
import re

async def test_relationship_extraction():
    """测试关系提取"""
    
    # 测试章节文本
    chapter_text = """雨点像是冰冷的子弹，密集地砸在陈默的雨衣上，发出沉闷的噼啪声。路灯在浓密的水幕中晕染开一圈圈昏黄的光斑，勉强照亮着脚下泥泞的小路。前方，那个佝偻、行为诡异的老人身影，在暴雨中显得如此不真实，仿佛随时会溶化在这片滂沱之中。

"……坐标确认偏移，能量读数异常……重复，异常……"老人嘶哑的声音穿透雨幕，断断续续，带着一种机械般的冰冷重复感，"警告……这里是坟墓……"

"坟墓？"陈默的心脏猛地一缩。他加快了脚步，雨水溅起的水花打湿了裤腿。老人突然停下，转过身来。

陈默看清了老人的脸——那是一张苍老而扭曲的脸，眼神空洞，嘴角挂着诡异的笑容。"""
    
    # 从前两阶段提取的实体
    all_entities = {
        "persons": [
            {"name": "陈默", "gender": "男", "desc": "主角，年轻侦探"}
        ],
        "locations": [
            {"name": "雨中小路", "type": "地点"}
        ],
        "items": [],
        "concepts": []
    }
    
    print("=" * 80)
    print("第三阶段测试：关系提取（DeepSeek）")
    print("=" * 80)
    print()
    
    print(f"📖 章节文本长度: {len(chapter_text)} 字符")
    print(f"👥 已提取实体: {len(all_entities['persons'])} 个人物")
    print()
    
    # 构建 Prompt
    prompt = build_relationship_extraction_prompt(
        chapter_text=chapter_text,
        all_entities=all_entities,
        chapter_order=1
    )
    print(f"📝 Prompt 长度: {len(prompt)} 字符")
    print()
    
    # 获取 DeepSeek 服务
    db = SessionLocal()
    llm_service = DeepSeekService(db)
    
    # 生成响应
    print("🤖 调用 DeepSeek API 进行关系提取...")
    try:
        response = await llm_service.call_deepseek_async(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=3000
        )
        
        print()
        print("=" * 80)
        print("✅ DeepSeek 原始响应:")
        print("=" * 80)
        print(response[:1000])
        if len(response) > 1000:
            print(f"... (响应太长，已截断，总长度: {len(response)} 字符)")
        print("=" * 80)
        print()
        
        # 解析 JSON
        print("📝 解析 JSON...")
        
        # 提取 JSON 代码块或直接解析
        match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response, re.DOTALL)
        if match:
            json_content = match.group(1).strip()
        else:
            # 尝试提取 {} 内容
            match = re.search(r'\{.*\}', response, re.DOTALL)
            if match:
                json_content = match.group(0)
            else:
                json_content = response
        
        try:
            result_dict = json.loads(json_content)
            print("✅ JSON 解析成功!")
            print()
            
            # 显示提取结果
            print("📊 提取到的结构化数据:")
            print("=" * 80)
            
            relationships = result_dict.get("relationships", [])
            print(f"🔗 关系: {len(relationships)} 条")
            for r in relationships[:3]:
                print(f"  - {r.get('from')} --[{r.get('type')}]--> {r.get('to')}")
                print(f"    {r.get('summary', '')}")
            if len(relationships) > 3:
                print(f"  ... 还有 {len(relationships) - 3} 条关系")
            print()
            
            events = result_dict.get("events", [])
            print(f"📅 事件: {len(events)} 个")
            for e in events[:3]:
                print(f"  - {e.get('summary', '')[:50]}...")
            if len(events) > 3:
                print(f"  ... 还有 {len(events) - 3} 个事件")
            print()
            
            conflicts = result_dict.get("conflicts", [])
            print(f"⚔️  矛盾: {len(conflicts)} 个")
            for c in conflicts:
                print(f"  - {c.get('summary', '')[:50]}...")
            print()
            
            print("=" * 80)
            print("✅ 第三阶段测试成功！")
            print("=" * 80)
            
        except Exception as e:
            print(f"❌ JSON 解析失败: {e}")
            import traceback
            traceback.print_exc()
            
    except Exception as e:
        print(f"❌ DeepSeek API 调用失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(test_relationship_extraction())
