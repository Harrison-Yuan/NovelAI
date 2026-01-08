"""
实体提取的中文 Prompt 模板（用于 Qwen3）
"""

from typing import Optional


def build_entity_extraction_prompt(
    scene_content: str,
    scene_summary: str,
    scene_location: Optional[str] = None
) -> str:
    """
    构建实体提取的中文 Prompt（用于 Qwen3）
    
    Args:
        scene_content: 场景内容
        scene_summary: 场景摘要
        scene_location: 场景地点（可选）
        
    Returns:
        实体提取的 Prompt
    """
    
    location_hint = f"场景地点：{scene_location}" if scene_location else ""
    
    return f"""你是一个专业的小说实体提取助手。请从以下场景中提取所有实体。

## 场景信息
场景摘要：{scene_summary}
{location_hint}

## 场景内容
{scene_content}

## 提取要求

### 1. 人物（Person）
提取所有出现的人物角色：
- name: 角色名称（如：罗峰、张三、李四）
- gender: 性别（男/女/未知）
- desc: 简短描述（如：主角、主角的朋友）

### 2. 地点（Location）⭐ 重点提取
提取所有地点，包括：
- 城市/地区（如：宜安区、江南市）
- 建筑物（如：第三高中、武馆、校门口）
- 具体场所（如：教学楼、人行道、十字路口）
- name: 地点名称
- type: 类型（城市/建筑/地区/其他）

### 3. 物品（Item）
提取重要物品：
- name: 物品名称
- type: 类型（武器/宝物/道具/其他）

### 4. 概念（Concept）
提取组织、势力、规则等：
- name: 概念名称
- category: 类别（势力/规则/其他）

## 输出格式
严格按照以下 JSON 格式输出，只输出一次：

```json
{{
  "persons": [
    {{"name": "罗峰", "gender": "男", "desc": "主角"}}
  ],
  "locations": [
    {{"name": "宜安区第三高中", "type": "建筑"}},
    {{"name": "武馆", "type": "建筑"}}
  ],
  "items": [
    {{"name": "青铜剑", "type": "武器"}}
  ],
  "concepts": [
    {{"name": "武馆高级学员", "category": "规则"}}
  ]
}}
```

## 重要提示
1. **地点是重点**：仔细查找所有地点，包括城市、建筑、场所
2. 只提取明确出现的实体，不要推测
3. 人物名称要准确，避免代词（他、她）
4. 如果某类实体不存在，返回空数组 []
5. **只输出 JSON，不要添加任何解释或重复输出**

请输出 JSON：
"""
