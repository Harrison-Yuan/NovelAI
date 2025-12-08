#!/usr/bin/env python3
"""
三阶段提取测试 - 正确的逻辑
第一阶段：代码切割
第二阶段：并发提取实体 → Python整合
第三阶段：DeepSeek提取关系
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import sqlite3
import json
import os
from typing import List, Dict

async def extract_entity_from_chunk(qwen_service, chunk: Dict, chunk_id: int) -> Dict:
    """从单个片段提取实体"""
    from app.services.knowledge_graph.entity_prompts import build_entity_extraction_prompt
    import re
    
    try:
        prompt = build_entity_extraction_prompt(
            chunk["content"],
            f"片段 {chunk_id}",
            None
        )
        
        response = await qwen_service.generate(
            prompt=prompt,
            temperature=0.3,
            max_new_tokens=800
        )
        
        # 解析 JSON
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', response, re.DOTALL)
        if not json_match:
            json_match = re.search(r'(\{.*?\})', response, re.DOTALL)
        
        if json_match:
            result = json.loads(json_match.group(1))
            return {
                "chunk_id": chunk_id,
                "success": True,
                "entities": result
            }
        else:
            return {
                "chunk_id": chunk_id,
                "success": False,
                "entities": {"persons": [], "locations": [], "items": [], "concepts": []}
            }
            
    except Exception as e:
        print(f"   ⚠️  片段 {chunk_id} 提取失败: {e}")
        return {
            "chunk_id": chunk_id,
            "success": False,
            "entities": {"persons": [], "locations": [], "items": [], "concepts": []}
        }

def merge_entities(all_results: List[Dict]) -> Dict:
    """Python整合所有片段的实体，去重"""
    merged = {
        "persons": {},
        "locations": {},
        "items": {},
        "concepts": {}
    }
    
    for result in all_results:
        if not result["success"]:
            continue
        
        entities = result["entities"]
        
        # 合并人物（按name去重）
        for person in entities.get("persons", []):
            name = person.get("name")
            if name and name not in merged["persons"]:
                merged["persons"][name] = person
        
        # 合并地点
        for location in entities.get("locations", []):
            name = location.get("name")
            if name and name not in merged["locations"]:
                merged["locations"][name] = location
        
        # 合并物品
        for item in entities.get("items", []):
            name = item.get("name")
            if name and name not in merged["items"]:
                merged["items"][name] = item
        
        # 合并概念
        for concept in entities.get("concepts", []):
            name = concept.get("name")
            if name and name not in merged["concepts"]:
                merged["concepts"][name] = concept
    
    # 转换为列表
    return {
        "persons": list(merged["persons"].values()),
        "locations": list(merged["locations"].values()),
        "items": list(merged["items"].values()),
        "concepts": list(merged["concepts"].values())
    }

async def main():
    print("=" * 80)
    print("三阶段提取测试 - 完整流程")
    print("=" * 80)
    
    # 创建输出目录
    output_dir = "/Users/harrison/myDocument/novelai/backend/extraction_results"
    os.makedirs(output_dir, exist_ok=True)
    
    # 获取章节内容
    db_path = os.path.expanduser("~/.novelai/novelai.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT content FROM chapters WHERE title = '罗峰' LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        print("❌ 未找到章节")
        return
    
    content = row[0]
    print(f"\n📖 章节长度: {len(content)} 字符\n")
    
    # ========== 第一阶段：代码切割 ==========
    print("📍 第一阶段：代码切割为80字片段")
    print("-" * 80)
    
    CHUNK_SIZE = 80
    CONTEXT_SIZE = 30
    
    # 统一换行符
    normalized_text = content.replace('\r\n', '\n').replace('\r', '\n')
    
    # 按句子分割
    import re
    sentences = re.split(r'([。！？\n])', normalized_text)
    
    # 重新组合句子
    full_sentences = []
    for i in range(0, len(sentences) - 1, 2):
        if i + 1 < len(sentences):
            full_sentences.append(sentences[i] + sentences[i + 1])
    
    # 构建片段
    chunks = []
    current_chunk = ""
    previous_context = ""
    chunk_id = 1
    
    for sentence in full_sentences:
        if len(current_chunk) + len(sentence) > CHUNK_SIZE and current_chunk:
            chunk_with_context = (previous_context + current_chunk).strip()
            if chunk_with_context:
                chunks.append({
                    "id": chunk_id,
                    "content": chunk_with_context,
                    "length": len(chunk_with_context)
                })
                chunk_id += 1
            
            previous_context = current_chunk[-CONTEXT_SIZE:] if len(current_chunk) > CONTEXT_SIZE else current_chunk
            current_chunk = sentence
        else:
            current_chunk += sentence
    
    # 最后一个片段
    if current_chunk.strip():
        chunk_with_context = (previous_context + current_chunk).strip()
        chunks.append({
            "id": chunk_id,
            "content": chunk_with_context,
            "length": len(chunk_with_context)
        })
    
    with open(f"{output_dir}/1_切割片段.json", "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 切割完成: {len(chunks)} 个片段")
    print(f"✅ 已保存: {output_dir}/1_切割片段.json\n")
    
    # ========== 第二阶段：并发提取实体 + Python整合 ==========
    print("📍 第二阶段：Qwen3 并发提取实体 → Python整合")
    print("-" * 80)
    
    from app.services.qwen_service import get_qwen_service
    qwen_service = await get_qwen_service()
    
    # 并发处理所有片段（限制为前20个作为示例）
    print(f"   🔄 并发处理前 20 个片段...")
    
    tasks = []
    for i, chunk in enumerate(chunks[:20], 1):
        task = extract_entity_from_chunk(qwen_service, chunk, i)
        tasks.append(task)
    
    # 等待所有任务完成
    all_results = await asyncio.gather(*tasks)
    
    # 保存每个片段的提取结果
    with open(f"{output_dir}/2_片段实体.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    
    print(f"   ✅ 并发提取完成: {len(all_results)} 个片段")
    
    # Python整合去重
    print(f"   🔧 Python整合去重...")
    merged_entities = merge_entities(all_results)
    
    with open(f"{output_dir}/3_合并实体.json", "w", encoding="utf-8") as f:
        json.dump(merged_entities, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 实体整合完成")
    print(f"   人物: {len(merged_entities['persons'])} 个")
    print(f"   地点: {len(merged_entities['locations'])} 个")
    print(f"   物品: {len(merged_entities['items'])} 个")
    print(f"   概念: {len(merged_entities['concepts'])} 个")
    print(f"✅ 已保存: {output_dir}/2_片段实体.json")
    print(f"✅ 已保存: {output_dir}/3_合并实体.json\n")
    
    # 显示提取的实体
    if merged_entities["persons"]:
        print("👥 提取的人物:")
        for person in merged_entities["persons"][:10]:
            print(f"   - {person.get('name', '未知')}")
    
    if merged_entities["locations"]:
        print("\n📍 提取的地点:")
        for location in merged_entities["locations"][:10]:
            print(f"   - {location.get('name', '未知')}")
    
    # ========== 第三阶段：DeepSeek提取关系 ==========
    print("\n📍 第三阶段：DeepSeek 提取实体关系")
    print("-" * 80)
    
    # TODO: 添加 DeepSeek 关系提取
    print("   ⏭️  DeepSeek 关系提取待实现\n")
    
    print("=" * 80)
    print(f"✅ 测试完成！结果已保存到: {output_dir}")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
