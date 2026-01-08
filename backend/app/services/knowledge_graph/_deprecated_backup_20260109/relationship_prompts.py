"""
关系提取的中文 Prompt 模板（用于 DeepSeek，基于已提取的实体）
"""

from typing import Dict, Any


def build_relationship_extraction_prompt(
    chapter_text: str,
    all_entities: Dict[str, Any],
    chapter_order: int
) -> str:
    """
    构建关系提取的中文 Prompt（用于 DeepSeek，基于已有实体）
    
    Args:
        chapter_text: 章节文本
        all_entities: 已提取的所有实体
        chapter_order: 章节顺序
        
    Returns:
        关系提取的 Prompt
    """
    
    # 格式化已提取的实体列表
    persons_list = [p["name"] for p in all_entities.get("persons", [])]
    locations_list = [l["name"] for l in all_entities.get("locations", [])]
    items_list = [i["name"] for i in all_entities.get("items", [])]
    concepts_list = [c["name"] for c in all_entities.get("concepts", [])]
    
    return f"""你是一个专业的小说知识图谱构建助手。基于已提取的实体，请分析章节中的关系、事件和矛盾。

## 章节信息
章节顺序：第 {chapter_order} 章

## 已提取的实体
### 人物
{', '.join(persons_list) if persons_list else '无'}

### 地点
{', '.join(locations_list) if locations_list else '无'}

### 物品
{', '.join(items_list) if items_list else '无'}

### 概念
{', '.join(concepts_list) if concepts_list else '无'}

## 章节内容
{chapter_text}

## 提取要求

### 1. 人物关系（Relationships）
基于已提取的人物，分析他们之间的关系：
- from: 源人物名（必须在上述人物列表中）
- to: 目标人物名（必须在上述人物列表中）
- type: 关系类型（Friend/Enemy/Teacher/Lover/Rival/Family/Colleague等）
- summary: 关系描述
- is_new: 是否是新建立的关系
- is_changed: 是否是关系变化
- intensity: 关系强度（1-10）

### 2. 事件（Events）
- summary: 事件摘要（不超过50字）
- participants: 参与者列表
  - person: 人物名（必须在上述人物列表中）
  - role: 角色（protagonist/antagonist/witness）
- location: 发生地点（如果在上述地点列表中）
- importance: 重要性（1-10）

### 3. 矛盾冲突（Conflicts）
- name: 矛盾名称
- type: 类型（内心矛盾/情感矛盾/人际冲突/势力冲突/理念冲突/世界观冲突）
- description: 矛盾描述
- status: 状态（萌芽/发展/激化/缓和/解决）
- involved_persons: 涉及的人物列表
- is_new: 是否是新矛盾

### 4. 设定（Settings）
- name: 设定名称
- category: 类别（武学/地点/规则/物品/势力）
- description: 设定描述
- is_first_appearance: 是否首次出现

### 5. 伏笔（Foreshadowing）
- planted: 埋下的伏笔列表
  - name: 伏笔名称
  - content: 伏笔内容
  - type: 类型（物品/人物/事件/对话）
- collected: 回收的伏笔列表
  - name: 回收的伏笔名称
  - content: 回收内容

## 输出格式
请以 JSON 格式输出（必须严格遵循 ChapterExtractionResult 模型）：
{{
  "story_arcs": [],
  "entities": {{"persons": [], "locations": [], "items": [], "concepts": []}},
  "relationships": [...],
  "events": [...],
  "conflicts": [...],
  "settings": [...],
  "foreshadowing": {{"planted": [], "collected": []}}
}}

## 重要提示
1. relationships 中的 from 和 to 必须是已提取的人物名称
2. events 中的 participants.person 必须是已提取的人物名称
3. events 中的 location 应该是已提取的地点名称（如果存在）
4. 不要创建新的实体，只使用已提取的实体
5. entities 字段返回空对象即可，因为实体已在第二阶段提取

请开始分析：
"""
