"""
动态索引构建器的Prompt策略

提供三种聚合策略:
1. arc_aggregation: L1章节 → L2剧情弧
2. section_synthesis: L2剧情弧 → L3篇章
3. root_synthesis: 最终层 → ROOT全局分析
"""

from typing import List, Dict


def build_prompt(strategy: str, nodes: List[Dict], total_chapters: int) -> str:
    """
    根据策略构建Prompt
    
    Args:
        strategy: 策略名称
        nodes: 节点列表
        total_chapters: 总章节数
        
    Returns:
        Prompt文本
    """
    if strategy == "arc_aggregation":
        return build_arc_aggregation_prompt(nodes)
    elif strategy == "section_synthesis":
        return build_section_synthesis_prompt(nodes)
    elif strategy == "root_synthesis":
        return build_root_synthesis_prompt(nodes, total_chapters)
    else:
        raise ValueError(f"Unknown strategy: {strategy}")


def build_arc_aggregation_prompt(nodes: List[Dict]) -> str:
    """
    剧情弧聚合Prompt (L1 → L2)
    
    从多个章节聚合为一个剧情弧
    使用之前验证过的L2 prompt逻辑
    """
    # 收集所有事件
    all_events = []
    summaries = []
    chapter_range = []
    
    for node in nodes:
        l1_data = node['data']
        
        # 收集摘要
        summary = l1_data.get('summary', {})
        core_conflict = summary.get('core_conflict', '')
        if core_conflict:
            summaries.append(core_conflict)
        
        # 收集章节范围
        chapter_order = l1_data.get('chapter_order', 0)
        chapter_range.append(chapter_order)
        
        # 收集事件
        events = l1_data.get('events', [])
        all_events.extend(events)
    
    # 格式化章节范围
    if chapter_range:
        chapter_range_str = f"第{min(chapter_range)}-{max(chapter_range)}章"
    else:
        chapter_range_str = f"{len(nodes)}章"
    
    # 格式化事件列表
    events_text = ""
    for i, evt in enumerate(all_events[:60], 1):  # 最多60个事件
        importance = evt.get('importance', 5)
        evt_type = evt.get('type', 'Unknown')
        summary = evt.get('summary', '')
        evt_id = evt.get('id', f'evt_{i}')
        participants = ', '.join(evt.get('participants', []))
        events_text += f"{i}. [{evt_id}] {summary} (重要性:{importance}, 类型:{evt_type}, 参与:{participants})\\n"
    
    # 格式化章节摘要
    summaries_text = "\\n".join([f"第{i+1}章: {s}" for i, s in enumerate(summaries)])
    
    return f"""你是专业的小说剧情分析师。任务：从{len(nodes)}章的详细数据中，提取**核心剧情信息**用于索引。

# 输入数据

## 章节范围
{chapter_range_str}

## 各章核心冲突
{summaries_text}

## 所有事件 ({len(all_events)}个)
{events_text}

---

# 任务要求

从上述数据中，智能提取：

1. **核心事件ID列表** (6-10个)
   - 选择真正推动主线剧情的事件
   - 优先选择：Climax类型、高重要性(8-10)、有因果关系的事件
   - 排除：Setup类型的低重要性事件

2. **核心人物** (3-5个)
   - 从事件参与者中统计出现频率
   - 选择对剧情有重大影响的角色

3. **剧情弧摘要**
   - 核心冲突：这{len(nodes)}章的主要矛盾（30字内）
   - 剧情发展：从开始到结束的变化（100字内）

4. **关键词** (5-8个)
   - 提取最能代表这个剧情弧的关键词

# 输出格式

严格JSON格式，不要任何markdown标记或解释：

{{
  "arc_conflict": "核心冲突描述",
  "plot_progression": "剧情发展脉络",
  "core_events": ["evt_001", "evt_005", "evt_007"],
  "core_persons": ["人物A", "人物B", "人物C"],
  "keywords": ["关键词1", "关键词2", ...]
}}

请输出JSON："""


def build_section_synthesis_prompt(nodes: List[Dict]) -> str:
    """
    篇章综合Prompt (L2 → L3)
    
    从多个剧情弧综合为一个篇章
    """
    # 收集剧情弧摘要
    arc_summaries = []
    for i, node in enumerate(nodes, 1):
        arc_data = node['data']
        
        arc_summaries.append(f"""
剧情弧{i}:
- 冲突: {arc_data.get('arc_conflict', '')}
- 发展: {arc_data.get('plot_progression', '')}
- 核心人物: {', '.join(arc_data.get('core_persons', []))}
- 关键词: {', '.join(arc_data.get('keywords', []))}
""")
    
    return f"""你是小说结构分析专家。从以下{len(nodes)}个剧情弧中综合篇章信息。

## 输入剧情弧
{''.join(arc_summaries)}

## 综合要求

请综合这些剧情弧，提取篇章级别的信息：

1. **篇章主题** (section_theme):
   - 这些剧情弧共同表达的主题
   - 30字内

2. **关键转折** (key_turning_points):
   - 最重要的3-5个剧情转折点
   - 每个转折点10字内描述

3. **人物成长** (character_arcs):
   - 主要角色的成长轨迹
   - 列出3-5个主要角色及其变化

4. **篇章定位** (section_role):
   - 在整体故事中的作用（起/承/转/合）
   - 20字内

5. **核心人物** (core_persons):
   - 这个篇章的核心人物（3-5个）

## 输出格式

严格JSON格式：

```json
{{
  "section_theme": "...",
  "key_turning_points": ["转折1", "转折2", ...],
  "character_arcs": [
    {{"name": "人物A", "arc": "成长轨迹"}},
    ...
  ],
  "section_role": "...",
  "core_persons": ["人物A", "人物B", ...]
}}
```
"""


def build_root_synthesis_prompt(nodes: List[Dict], total_chapters: int) -> str:
    """
    ROOT综合Prompt (最终层 → ROOT)
    
    从所有顶层节点生成完整的作品分析
    """
    # 收集节点摘要
    node_summaries = []
    all_characters = set()  # 收集所有人物名
    
    for i, node in enumerate(nodes, 1):
        node_data = node['data']
        
        # 收集人物名
        if 'core_persons' in node_data:
            all_characters.update(node_data['core_persons'])
        
        # 根据节点类型提取不同信息
        if 'section_theme' in node_data:
            # L3篇章节点
            summary = f"""
节点{i} (篇章):
- 主题: {node_data.get('section_theme', '')}
- 定位: {node_data.get('section_role', '')}
- 核心人物: {', '.join(node_data.get('core_persons', [])[:5])}
"""
        elif 'arc_conflict' in node_data:
            # L2剧情弧节点
            summary = f"""
节点{i} (剧情弧):
- 冲突: {node_data.get('arc_conflict', '')}
- 发展: {node_data.get('plot_progression', '')}
- 核心人物: {', '.join(node_data.get('core_persons', [])[:5])}
"""
        else:
            # 其他节点
            summary = f"""
节点{i}:
- 内容: {str(node_data)[:200]}...
"""
        
        node_summaries.append(summary)
    
    # 格式化人物列表
    characters_list = "、".join(sorted(all_characters)[:20]) if all_characters else "未识别"
    
    # 准备示例人物名（用于JSON示例）
    char_list = list(sorted(all_characters)) if all_characters else []
    example_protagonist = char_list[0] if char_list else "罗峰（示例）"
    example_char1 = char_list[1] if len(char_list) > 1 else "徐欣（示例）"
    example_char2 = char_list[2] if len(char_list) > 2 else "洪（示例）"
    
    return f"""你是资深小说评论家和结构分析专家。基于以下{len(nodes)}个部分的信息，对这部{total_chapters}章的小说进行全面分析。

## 输入数据
{''.join(node_summaries)}

## 识别到的人物名单
{characters_list}

**重要**: 在分析人物关系时，必须使用上述人物名单中的真实姓名，不要使用示例名、虚构名或"无法识别"等描述！

## 分析要求

请提供以下维度的深度分析：

### 1. 主题思想 (themes)

**核心主题** (core_theme):
- 用一句话概括作品的核心主题
- 示例："成长与抉择：在力量与责任间寻找平衡"

**次要主题** (sub_themes):
- 列出3-5个次要主题
- 每个主题一句话说明

**哲学内核** (philosophical_core):
- 作品想要传达的深层价值观
- 一句话精炼表达

### 2. 故事大纲 (outline)

**故事结构** (story_structure):
- 识别结构类型（三幕式/五幕式/英雄之旅等）

**分幕** (acts):
- 将故事分为2-4幕
- 每幕包含：
  - act: 幕数（1, 2, 3...）
  - name: 幕名称
  - chapters: 章节范围（如"1-300"）
  - summary: 内容摘要（50字内）
  - key_events: 关键事件（3-5个）
  - turning_point: 转折点

**高潮** (climax):
- 指出故事高潮（如"第950章：最终决战"）

**结局** (resolution):
- 故事如何收尾（30字内）

### 3. 核心人物关系 (characters)

**重要**: 必须使用"识别到的人物名单"中的真实姓名！

**主角** (protagonist):
- name: **必须从人物名单选择**（如：{characters_list.split('、')[0] if characters_list != '未识别' else '罗峰'}）
- role: 角色定位
- arc: 人物弧线（成长轨迹）
- key_traits: 核心特质（3-5个）

**主要角色** (main_characters):
- 从人物名单中选择5-10个主要角色
- 每个角色包含：
  - name: **必须从人物名单选择**（如：{', '.join(characters_list.split('、')[:3]) if characters_list != '未识别' else '徐欣、洪、雷神'}）
  - role: 角色定位
  - importance: 重要性评分（1-100）
  - relationship_to_protagonist: 与主角的关系
  - arc: 人物弧线

**关系网络** (relationships):
- 列出10-15个核心关系（必须使用人物名单中的真实姓名）
- 每个关系包含：
  - from: 起点角色（从人物名单选择）
  - to: 终点角色（从人物名单选择）
  - type: 关系类型（爱情/友情/敌对/师徒等）
  - strength: 关系强度（1-10）
  - evolution: 关系演变（如"暗恋 → 表白 → 结婚"）

**角色统计** (character_network):
- total_characters: 总角色数（估算）
- main_characters: 主要角色数
- supporting_characters: 次要角色数

### 4. 剧情分析 (plot_analysis)

**节奏** (pacing):
- 描述故事节奏（如"前期稳健，中期加速，后期高潮迭起"）

**冲突类型** (conflict_types):
- 列出主要冲突类型（3-5个）

**叙事技巧** (narrative_techniques):
- 识别使用的叙事手法（3-5个）

**世界观** (world_building):
- scope: 世界范围（地域/时间跨度）
- power_system: 力量体系（如有）
- organizations: 重要组织/势力（3-5个）

## 输出格式

严格JSON格式，确保数据完整、准确、有洞察力。

**示例**（必须使用人物名单中的真实姓名）：

```json
{{
  "themes": {{
    "core_theme": "...",
    "sub_themes": ["主题1", "主题2", ...],
    "philosophical_core": "..."
  }},
  "outline": {{
    "story_structure": "...",
    "acts": [
      {{
        "act": 1,
        "name": "...",
        "chapters": "...",
        "summary": "...",
        "key_events": [...],
        "turning_point": "..."
      }}
    ],
    "climax": "...",
    "resolution": "..."
  }},
  "characters": {{
    "protagonist": {{
      "name": "{example_protagonist}",
      "role": "...",
      "arc": "...",
      "key_traits": [...]
    }},
    "main_characters": [
      {{
        "name": "{example_char1}",
        "role": "...",
        "importance": 95,
        "relationship_to_protagonist": "...",
        "arc": "..."
      }}
    ],
    "relationships": [
      {{
        "from": "{example_protagonist}",
        "to": "{example_char2}",
        "type": "...",
        "strength": 10,
        "evolution": "..."
      }}
    ],
    "character_network": {{
      "total_characters": 150,
      "main_characters": 12,
      "supporting_characters": 45
    }}
  }},
  "plot_analysis": {{
    "pacing": "...",
    "conflict_types": [...],
    "narrative_techniques": [...],
    "world_building": {{
      "scope": "...",
      "power_system": "...",
      "organizations": [...]
    }}
  }}
}}
```

**再次强调**: protagonist.name 和 main_characters[].name 必须从"识别到的人物名单"中选择真实姓名！
"""
