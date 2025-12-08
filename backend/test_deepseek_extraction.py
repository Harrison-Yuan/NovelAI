#!/usr/bin/env python3
"""
优化的三阶段提取 - 使用 DeepSeek
第一阶段：代码切割为10份（带上下文）
第二阶段：DeepSeek 实体提取（1+9策略）→ Python整合
第三阶段：DeepSeek 关系提取
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
import sqlite3
import json
import os
from typing import List, Dict

def split_into_chunks(text: str, num_chunks: int = 3, context_overlap: int = 200) -> List[Dict]:
    """
    将文本切割为指定数量的片段，每个片段包含上下文重叠
    
    Args:
        text: 原始文本
        num_chunks: 目标片段数量（默认3份）
        context_overlap: 上下文重叠字符数
    
    Returns:
        片段列表
    """
    # 统一换行符
    normalized_text = text.replace('\r\n', '\n').replace('\r', '\n')
    
    # 计算每个片段的目标大小
    total_length = len(normalized_text)
    chunk_size = total_length // num_chunks
    
    # 按段落分割
    paragraphs = normalized_text.split('\n\n')
    
    chunks = []
    current_chunk = ""
    previous_context = ""
    chunk_id = 1
    current_start = 0
    
    for para in paragraphs:
        para_with_break = para + "\n\n"
        
        # 如果当前片段达到目标大小
        if len(current_chunk) >= chunk_size and current_chunk and chunk_id < num_chunks:
            # 保存当前片段（包含上下文）
            chunk_with_context = (previous_context + current_chunk).strip()
            chunks.append({
                "chunk_id": chunk_id,
                "content": chunk_with_context,
                "start_pos": current_start,
                "end_pos": current_start + len(current_chunk),
                "length": len(chunk_with_context)
            })
            
            # 提取上下文
            previous_context = current_chunk[-context_overlap:] if len(current_chunk) > context_overlap else current_chunk
            
            chunk_id += 1
            current_start += len(current_chunk)
            current_chunk = para_with_break
        else:
            current_chunk += para_with_break
    
    # 添加最后一个片段
    if current_chunk.strip():
        chunk_with_context = (previous_context + current_chunk).strip()
        chunks.append({
            "chunk_id": chunk_id,
            "content": chunk_with_context,
            "start_pos": current_start,
            "end_pos": current_start + len(current_chunk),
            "length": len(chunk_with_context)
        })
    
    return chunks

async def extract_entities_with_deepseek(deepseek_service, chunk: Dict, chunk_id: int) -> Dict:
    """使用 DeepSeek 提取实体"""
    try:
        # 构建实体提取 Prompt - 优化版，聚焦故事相关实体
        prompt = f"""你是一个专业的小说实体提取助手。请从以下文本中提取**对理解故事情节有意义**的实体。

## 文本内容
{chunk['content']}

## 提取原则
**只提取对故事发展、人物关系、事件描述有重要作用的实体**
- 避免提取场景装饰性物品（如：玻璃、路灯、垃圾箱）
- 避免提取通用概念（如：汽车、电能）
- 聚焦于推动情节、建立关系的关键元素

## 提取要求

### 1. 人物（Person）⭐ 重点
提取**有名字或重要角色**的人物：
- name: 角色名称（必须是具体名字或重要称谓）
- gender: 性别（男/女/未知）
- desc: 角色在故事中的身份、关系或重要特征（20字内）

**提取标准**：
✅ 有具体名字的角色（如：罗峰、张昊白）
✅ 对主角有重要关系的角色（如：死党、暗恋对象）
✅ 推动情节的关键角色
❌ 路人甲、群众等无名配角
❌ 仅作为背景的人物

### 2. 地点（Location）⭐ 重点
提取**故事发生的关键场所**：
- name: 地点名称
- type: 类型（城市/建筑/地区）

**提取标准**：
✅ 故事主要发生地（如：宜安区第三高中、武馆）
✅ 重要事件发生地（如：比武台）
✅ 角色常去的地方
❌ 路过的街道、人行道等过场地点
❌ 通用场所（如：马路、十字路口）

### 3. 物品（Item）
提取**对情节有重要作用的物品**：
- name: 物品名称
- type: 类型（武器/宝物/道具/其他）

**提取标准**：
✅ 武器、宝物等关键道具
✅ 推动情节的重要物品
✅ 角色的标志性物品
❌ 日常用品（如：书籍、衣服）
❌ 环境装饰（如：玻璃、路灯）

### 4. 概念（Concept）
提取**世界观、规则、势力等抽象概念**：
- name: 概念名称
- category: 类别（势力/规则/世界观）

**提取标准**：
✅ 组织、势力（如：武馆、军队）
✅ 等级、称号（如：武者、高级学员）
✅ 世界观设定（如：怪兽、准武者）
✅ 重要规则或制度
❌ 日常概念（如：高考、暗恋）
❌ 通用活动（如：文化学习）

## 输出格式
严格按照以下 JSON 格式输出：

```json
{{
  "persons": [
    {{"name": "罗峰", "gender": "男", "desc": "主角，宜安区第三高中学生"}},
    {{"name": "魏文", "gender": "男", "desc": "罗峰的死党"}}
  ],
  "locations": [
    {{"name": "宜安区第三高中", "type": "建筑"}},
    {{"name": "武馆", "type": "建筑"}}
  ],
  "items": [
    {{"name": "克罗合金战刀", "type": "武器"}}
  ],
  "concepts": [
    {{"name": "武馆高级学员", "category": "规则"}},
    {{"name": "黑冠金雕", "category": "世界观"}}
  ]
}}
```

## 重要提示
1. **宁缺毋滥**：不确定是否重要的实体，不要提取
2. **聚焦情节**：只提取对理解故事有帮助的实体
3. **避免冗余**：同类实体只保留最重要的
4. 如果某类实体不存在，返回空数组 []
5. 只输出 JSON，不要添加任何解释

请输出 JSON：
"""
        
        # 使用 call_deepseek_async 方法（messages 格式）
        response = await deepseek_service.call_deepseek_async(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2000
        )
        
        # 调试：打印响应
        if chunk_id == 1:
            print(f"\n   📝 DeepSeek 响应示例（片段1）:\n{response[:500]}...\n")
        
        # 解析 JSON - 改进的解析逻辑
        import re
        
        # 尝试多种 JSON 提取方式
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', response, re.DOTALL)
        if not json_match:
            json_match = re.search(r'```\s*(\{.*?\})\s*```', response, re.DOTALL)
        if not json_match:
            json_match = re.search(r'(\{[^{}]*"persons"[^{}]*\})', response, re.DOTALL)
        if not json_match:
            # 最后尝试：找到第一个完整的 JSON 对象
            json_match = re.search(r'(\{(?:[^{}]|(?:\{[^{}]*\}))*\})', response, re.DOTALL)
        
        if json_match:
            try:
                json_str = json_match.group(1)
                # 尝试修复常见的 JSON 错误
                json_str = json_str.replace("'", '"')  # 单引号转双引号
                json_str = re.sub(r',\s*}', '}', json_str)  # 移除尾随逗号
                json_str = re.sub(r',\s*]', ']', json_str)  # 移除数组尾随逗号
                
                result = json.loads(json_str)
                return {
                    "chunk_id": chunk_id,
                    "success": True,
                    "entities": result
                }
            except json.JSONDecodeError as e:
                print(f"   ⚠️  片段 {chunk_id} JSON 解析失败: {e}")
                if chunk_id == 1:
                    print(f"   原始 JSON: {json_str[:200]}...")
                return {
                    "chunk_id": chunk_id,
                    "success": False,
                    "entities": {"persons": [], "locations": [], "items": [], "concepts": []}
                }
        else:
            print(f"   ⚠️  片段 {chunk_id} 未找到 JSON")
            if chunk_id == 1:
                print(f"   完整响应: {response}")
            return {
                "chunk_id": chunk_id,
                "success": False,
                "entities": {"persons": [], "locations": [], "items": [], "concepts": []}
            }
            
    except Exception as e:
        print(f"   ⚠️  片段 {chunk_id} 提取失败: {e}")
        import traceback
        if chunk_id == 1:
            traceback.print_exc()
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
    print("优化的三阶段提取测试 - DeepSeek")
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
    
    # ========== 第一阶段：切割为3份 ==========
    print("📍 第一阶段：代码切割为3份（带上下文）")
    print("-" * 80)
    
    chunks = split_into_chunks(content, num_chunks=3, context_overlap=200)
    
    with open(f"{output_dir}/1_切割片段.json", "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 切割完成: {len(chunks)} 个片段")
    for i, chunk in enumerate(chunks, 1):
        print(f"   片段 {i}: {chunk['length']} 字符")
    print(f"✅ 已保存: {output_dir}/1_切割片段.json\n")
    
    # ========== 第二阶段：DeepSeek 实体提取（1+2策略）==========
    print("📍 第二阶段：DeepSeek 实体提取（1+2策略利用缓存）")
    print("-" * 80)
    
    from app.services.deepseek_service import get_deepseek_service
    from app.db.session import get_db
    
    # 创建数据库会话
    db_gen = get_db()
    db = next(db_gen)
    
    try:
        deepseek_service = get_deepseek_service(db)
        
        # 1+2 策略：第一个串行，后面并行
        print(f"   🔄 处理第 1 个片段（串行，建立缓存）...")
        first_result = await extract_entities_with_deepseek(deepseek_service, chunks[0], 1)
        all_results = [first_result]
        
        if first_result["success"]:
            print(f"   ✅ 片段 1 提取成功")
        
        # 并行处理剩余片段（利用缓存）
        if len(chunks) > 1:
            print(f"   🔄 并行处理剩余 {len(chunks)-1} 个片段（利用缓存）...")

            
            tasks = []
            for i, chunk in enumerate(chunks[1:], 2):
                task = extract_entities_with_deepseek(deepseek_service, chunk, i)
                tasks.append(task)
            
            remaining_results = await asyncio.gather(*tasks)
            all_results.extend(remaining_results)
        
        # 保存每个片段的提取结果
        with open(f"{output_dir}/2_片段实体.json", "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        
        print(f"   ✅ DeepSeek 提取完成: {len(all_results)} 个片段")
        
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
        
        # ========== 第三阶段：DeepSeek 关系提取 ==========
        print("\n📍 第三阶段：DeepSeek 提取实体关系")
        print("-" * 80)
        
        # 构建关系提取 Prompt
        entities_summary = f"""
已提取的实体：

**人物** ({len(merged_entities['persons'])} 个)：
{', '.join([p['name'] for p in merged_entities['persons']])}

**地点** ({len(merged_entities['locations'])} 个)：
{', '.join([l['name'] for l in merged_entities['locations']])}

**物品** ({len(merged_entities['items'])} 个)：
{', '.join([i['name'] for i in merged_entities['items']])}

**概念** ({len(merged_entities['concepts'])} 个)：
{', '.join([c['name'] for c in merged_entities['concepts']])}
"""
        
        relationship_prompt = f"""你是一个专业的小说关系提取助手。基于已提取的实体，从章节中提取人物关系、事件和冲突。

## 章节内容
{content}

## {entities_summary}

## 提取要求

### 1. 人物关系（Relationships）
提取人物之间的关系：
- source: 源人物名称
- target: 目标人物名称
- relation_type: 关系类型（朋友/敌人/师徒/亲人/同学/暗恋等）
- description: 关系描述（简短，20字内）

**提取标准**：
✅ 明确的人物关系
✅ 对情节有影响的关系
❌ 模糊或不确定的关系

### 2. 事件（Events）⭐ 核心 - 舞台模型
提取章节中的重要事件，并**明确关联发生地点**：

- event_name: 事件名称（简短）
- participants: 参与者列表（人物名称，必须是已提取的人物）
- location: 发生地点名称（**必须是已提取的地点实体**）
- description: 事件描述（30字内）
- importance: 重要性（高/中/低）

**关键原则 - 地点作为舞台**：
1. 每个事件**必须**有明确的地点（从已提取的地点中选择）
2. 地点是事件发生的"舞台"，人物是"演员"
3. 不要提取没有明确地点的事件
4. 如果文中没有明确地点，可以推断（如"在学校"、"在家"）

**提取标准**：
✅ 推动情节发展的事件
✅ 角色成长或转折点
✅ 重要的对话或决定
✅ 必须有明确地点
❌ 日常琐事
❌ 地点不明确的事件

### 3. 冲突（Conflicts）
提取章节中的冲突或矛盾：
- conflict_type: 冲突类型（人物冲突/内心冲突/环境冲突）
- parties: 冲突双方
- description: 冲突描述（30字内）

**提取标准**：
✅ 明确的对抗或矛盾
✅ 角色的内心挣扎
❌ 轻微的分歧

## 输出格式
严格按照以下 JSON 格式输出：

```json
{{
  "relationships": [
    {{"source": "罗峰", "target": "魏文", "relation_type": "朋友", "description": "从小一起长大的死党"}},
    {{"source": "罗峰", "target": "徐欣", "relation_type": "暗恋", "description": "罗峰暗恋徐欣"}}
  ],
  "events": [
    {{"event_name": "武馆成名战", "participants": ["罗峰", "张昊白"], "location": "武馆", "description": "罗峰在武馆比武台连挑三名高级学员", "importance": "高"}},
    {{"event_name": "指导请求", "participants": ["罗峰", "壮硕男生"], "location": "宜安区第三高中", "description": "壮硕男生请求罗峰指导出拳发劲", "importance": "中"}},
    {{"event_name": "怪兽袭击", "participants": ["神秘武者强者"], "location": "城市", "description": "黑冠金雕袭击城市，被武者击杀", "importance": "高"}}
  ],
  "conflicts": [
    {{"conflict_type": "内心冲突", "parties": ["罗峰"], "description": "罗峰在学业和武道之间的选择"}},
    {{"conflict_type": "环境冲突", "parties": ["人类", "怪兽"], "description": "人类与怪兽的生存斗争"}}
  ]
}}
```

## 重要提示
1. **基于实体**：只提取涉及已识别实体的关系和事件
2. **准确性**：确保关系和事件在文本中有明确依据
3. **完整性**：尽可能提取所有重要关系和事件
4. **地点关联**：每个事件必须关联一个已提取的地点（舞台模型核心）
5. 如果某类内容不存在，返回空数组 []
6. 只输出 JSON，不要添加任何解释

## 舞台模型示例
输入："张无忌在光明顶力战六大派。"
输出：
```json
{{
  "events": [
    {{
      "event_name": "决战光明顶",
      "participants": ["张无忌"],
      "location": "光明顶",
      "description": "张无忌力战六大派",
      "importance": "高"
    }}
  ]
}}
```

请输出 JSON：
"""
        
        print("   🔄 调用 DeepSeek 提取关系...")
        
        try:
            response = await deepseek_service.call_deepseek_async(
                messages=[{"role": "user", "content": relationship_prompt}],
                temperature=0.3,
                max_tokens=3000
            )
            
            # 解析 JSON
            import re
            json_match = re.search(r'```json\s*(\{.*?\})\s*```', response, re.DOTALL)
            if not json_match:
                json_match = re.search(r'```\s*(\{.*?\})\s*```', response, re.DOTALL)
            if not json_match:
                json_match = re.search(r'(\{[^{}]*"relationships"[^{}]*\})', response, re.DOTALL)
            if not json_match:
                json_match = re.search(r'(\{(?:[^{}]|(?:\{[^{}]*\}))*\})', response, re.DOTALL)
            
            if json_match:
                json_str = json_match.group(1)
                # 修复常见错误
                json_str = json_str.replace("'", '"')
                json_str = re.sub(r',\s*}', '}', json_str)
                json_str = re.sub(r',\s*]', ']', json_str)
                
                relationships_result = json.loads(json_str)
                
                with open(f"{output_dir}/4_关系提取.json", "w", encoding="utf-8") as f:
                    json.dump(relationships_result, f, ensure_ascii=False, indent=2)
                
                print(f"\n✅ 关系提取完成")
                print(f"   人物关系: {len(relationships_result.get('relationships', []))} 条")
                print(f"   事件: {len(relationships_result.get('events', []))} 个")
                print(f"   冲突: {len(relationships_result.get('conflicts', []))} 个")
                print(f"✅ 已保存: {output_dir}/4_关系提取.json\n")
                
                # 显示部分结果
                if relationships_result.get('relationships'):
                    print("🔗 人物关系示例:")
                    for rel in relationships_result['relationships'][:5]:
                        print(f"   - {rel.get('source')} → {rel.get('target')}: {rel.get('relation_type')}")
                
                if relationships_result.get('events'):
                    print("\n📅 事件示例:")
                    for event in relationships_result['events'][:5]:
                        print(f"   - {event.get('event_name')}: {event.get('description')}")
                
            else:
                print("   ⚠️  未找到有效的 JSON 响应")
                print(f"   响应内容: {response[:500]}...")
                
        except Exception as e:
            print(f"   ❌ 关系提取失败: {e}")
            import traceback
            traceback.print_exc()

        
    finally:
        db.close()
    
    print("=" * 80)
    print(f"✅ 测试完成！结果已保存到: {output_dir}")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
