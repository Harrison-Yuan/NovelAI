#!/usr/bin/env python3
"""
调试分段场景拆分
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import sqlite3
import os

from app.services.qwen_service import get_qwen_service
from app.services.knowledge_graph.scene_prompts import build_scene_split_prompt

async def debug_chunked_split():
    # 从数据库获取罗峰章节
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT content FROM chapters
        WHERE title = '罗峰' AND content IS NOT NULL
        LIMIT 1
    """)
    
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        print("未找到章节")
        return
    
    chapter_text = row[0]
    print(f"章节长度: {len(chapter_text)} 字符\n")
    
    # 分段
    MAX_CHUNK_SIZE = 2000
    paragraphs = chapter_text.split('\n\n')
    
    chunks = []
    current_chunk = ""
    current_start = 0
    
    for para in paragraphs:
        if len(current_chunk) + len(para) > MAX_CHUNK_SIZE and current_chunk:
            chunks.append({
                "text": current_chunk.strip(),
                "start_pos": current_start,
                "end_pos": current_start + len(current_chunk)
            })
            current_start += len(current_chunk)
            current_chunk = para + "\n\n"
        else:
            current_chunk += para + "\n\n"
    
    if current_chunk.strip():
        chunks.append({
            "text": current_chunk.strip(),
            "start_pos": current_start,
            "end_pos": current_start + len(current_chunk)
        })
    
    print(f"分为 {len(chunks)} 个块\n")
    
    # 测试第一个块
    qwen_service = await get_qwen_service()
    
    for i, chunk in enumerate(chunks[:1]):  # 只测试第一个块
        print(f"=" * 80)
        print(f"测试块 {i+1}")
        print(f"=" * 80)
        print(f"长度: {len(chunk['text'])} 字符")
        print(f"内容预览: {chunk['text'][:200]}...")
        print()
        
        prompt = build_scene_split_prompt(chunk["text"])
        print(f"Prompt 长度: {len(prompt)} 字符\n")
        
        print("调用 Qwen...")
        response = await qwen_service.generate(
            prompt=prompt,
            temperature=0.3,
            max_new_tokens=1500
        )
        
        print("\n" + "=" * 80)
        print("Qwen 响应:")
        print("=" * 80)
        print(response)
        print("=" * 80)
        print(f"\n响应长度: {len(response)} 字符")

if __name__ == "__main__":
    asyncio.run(debug_chunked_split())
