#!/usr/bin/env python3
"""
测试章节提取 - 输出完整的 LLM 响应
"""
import sys
import os
import asyncio
import sqlite3

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.core.logging_config import get_logger

logger = get_logger(__name__)

async def test_with_debug():
    """测试并输出完整响应"""
    print("=" * 80)
    print("测试章节提取 - 调试模式")
    print("=" * 80)
    
    # 获取章节
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT id, title, work_id, content, "order"
            FROM chapters
            WHERE content IS NOT NULL AND content != ''
            LIMIT 1
        """)
        
        row = cursor.fetchone()
        if not row:
            print("❌ 没有找到章节")
            return
        
        chapter_id, title, work_id, content, chapter_order = row
        
        print(f"\n📖 章节: {title}")
        print(f"   内容长度: {len(content)} 字符")
        print()
        
        # 初始化提取器
        extractor = await get_dual_channel_extractor()
        await extractor.initialize()
        
        # 手动调用 LLM
        from app.services.knowledge_graph.prompts import build_unified_extraction_prompt
        
        prompt = build_unified_extraction_prompt(
            chapter_text=content,
            chapter_id=chapter_id,
            chapter_order=chapter_order or 1
        )
        
        print("📝 Prompt 长度:", len(prompt))
        print()
        print("🤖 调用 LLM...")
        
        response = await extractor.llm_service.call_deepseek_async(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=4000
        )
        
        print("\n" + "=" * 80)
        print("LLM 完整响应:")
        print("=" * 80)
        print(response)
        print("=" * 80)
        print(f"\n响应长度: {len(response)} 字符")
        
        # 尝试解析
        import json
        try:
            data = json.loads(response)
            print("\n✅ JSON 解析成功!")
            print(f"   - entities.persons: {len(data.get('entities', {}).get('persons', []))}")
            print(f"   - relationships: {len(data.get('relationships', []))}")
            print(f"   - events: {len(data.get('events', []))}")
        except Exception as e:
            print(f"\n❌ JSON 解析失败: {e}")
        
    finally:
        conn.close()

if __name__ == "__main__":
    asyncio.run(test_with_debug())
