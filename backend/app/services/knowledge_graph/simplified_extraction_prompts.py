"""
简化三步提取 Prompt 模块

架构：
1. 实体提取（全文，不切割）
2. 事件+因果+冲突提取
3. 关系+状态提取
"""

from typing import List


def build_entity_extraction_prompt(content: str) -> str:
    """
    步骤1: 实体提取（全文）
    
    提取：人物、地点、物品、概念
    """
    return f"""你是一个专业的小说实体提取助手。请从章节中提取对理解故事情节有意义的实体。

## 章节内容
{content}

## 提取原则
**只提取对故事发展、人物关系、事件描述有重要作用的实体**
- 避免提取场景装饰性物品（如：玻璃、路灯）
- 避免提取通用概念（如：汽车、电能）
- 聚焦于推动情节、建立关系的关键元素

## 提取要求

### 1. 人物（Person）⭐ 重点
- name: 角色名称（必须是具体名字或重要称谓）
- gender: 性别（男/女/未知）
- desc: 角色在故事中的身份、关系或重要特征（20字内）

**提取标准**：
✅ 有具体名字的角色
✅ 对主角有重要关系的角色
✅ 推动情节的关键角色
❌ 路人甲、群众等无名配角

### 2. 地点（Location）⭐ 重点
- name: 地点名称
- type: 类型（城市/建筑/地区）

**提取标准**：
✅ 故事主要发生地
✅ 重要事件发生地
❌ 路过的街道等过场地点

### 3. 物品（Item）
- name: 物品名称
- type: 类型（武器/宝物/道具/系统/金手指/其他）
- importance: 重要性（高/中/低）

**提取标准**：
✅ 武器、宝物等关键道具
✅ 系统、金手指等特殊物品
✅ 推动情节的重要物品
❌ 日常用品、环境装饰

### 4. 概念（Concept）
- name: 概念名称
- category: 类别（势力/规则/等级体系/世界观/其他）
- description: 描述（50字内）

**提取标准**：
✅ 组织、势力
✅ 等级、称号
✅ 世界观设定
✅ 重要规则或制度
❌ 日常概念、通用活动

## 输出格式

严格按照以下 JSON 格式输出：

```json
{{
  "persons": [
    {{"name": "萧炎", "gender": "男", "desc": "主角，萧家少爷"}},
    {{"name": "纳兰嫣然", "gender": "女", "desc": "云岚宗弟子，萧炎前未婚妻"}}
  ],
  "locations": [
    {{"name": "萧家", "type": "建筑"}},
    {{"name": "云岚宗", "type": "建筑"}}
  ],
  "items": [
    {{"name": "玄重尺", "type": "武器", "importance": "高"}},
    {{"name": "纳戒", "type": "道具", "importance": "高"}}
  ],
  "concepts": [
    {{"name": "斗气等级", "category": "等级体系", "description": "修炼体系：斗之气 -> 斗者 -> 斗师..."}},
    {{"name": "云岚宗", "category": "势力", "description": "加玛帝国最强宗门"}}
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


def build_event_causality_conflict_extraction_prompt(
    content: str,
    entities_summary: str,
    chapter_id: str
) -> str:
    """
    步骤2: 事件+因果+冲突提取
    
    提取：事件列表、因果链、矛盾冲突
    """
    return f"""你是一个专业的小说事件分析助手。请从章节中提取事件、因果关系和矛盾冲突。

## 章节内容
{content}

## {entities_summary}

## 提取要求

### 1. 事件提取（Events）⭐ 核心

对于每个事件，提取以下信息：

**基础信息**：
- event_name: 事件名称（简短，10字内）
- description: 事件描述（30字内）
- location: 发生地点（必须是已提取的地点实体）
- importance: 重要性（高/中/低）
- temporal_order: 时间顺序（整数，1表示最早）
- time_indicator: 时间指示词（如："早上"、"三天后"、"回忆"）

**因果分析**：
- precondition: 前置条件/原因（30字内）
- consequence: 后果/影响（30字内）
- causality_type: 因果类型（直接因果/间接影响/并行事件）

**参与者角色**：
- participants: 参与者列表
  - name: 人物名称（必须是已提取的人物）
  - role: 角色类型（主动方/被动方/旁观者/受益者/受害者）
  - motivation: 动机（20字内）

**冲突分析**：
- conflict_type: 冲突类型（combat/emotion/survival/intrigue/other）
- conflict_intensity: 冲突强度（1-10）
- tags: 标签列表（如：["高潮", "转折", "铺垫"]）

**提取标准**：
✅ 推动情节发展的事件
✅ 有明确的因果关系
✅ 参与者角色清晰
✅ 必须有明确地点
❌ 日常琐事

### 2. 因果链（Causality Chain）

分析事件之间的因果关系：
- from_event: 源事件名称
- to_event: 目标事件名称
- causality_type: 因果类型（导致/触发/影响/并行）
- description: 因果关系描述（20字内）

**判断标准**：
1. 直接因果：A 直接导致 B
2. 间接影响：A 影响了 B 的发生
3. 触发：A 触发了 B
4. 并行：A 和 B 同时发生，互相影响

### 3. 矛盾冲突（Conflicts）✅ 新增

提取章节中的矛盾冲突：
- conflict_type: 冲突类型（内心矛盾/情感矛盾/人际冲突/势力冲突/理念冲突/世界观冲突）
- parties: 冲突参与方（人物或势力名称）
- description: 冲突描述（30字内）
- intensity: 冲突强度（1-10）
- related_events: 相关事件名称列表

**冲突类型说明**：
1. **内心矛盾**：角色内心的挣扎和选择
2. **情感矛盾**：情感上的冲突（爱恨交织）
3. **人际冲突**：人物之间的直接对立
4. **势力冲突**：组织、家族之间的冲突
5. **理念冲突**：价值观、信念的冲突
6. **世界观冲突**：不同世界观的碰撞

**提取标准**：
✅ 明确的对抗或矛盾
✅ 角色的内心挣扎
✅ 势力之间的冲突
❌ 轻微的分歧

## 输出格式

严格按照以下 JSON 格式输出：

```json
{{
  "events": [
    {{
      "event_name": "家族退婚",
      "description": "纳兰嫣然上门退婚，主角受辱",
      "location": "萧家",
      "importance": "高",
      "temporal_order": 1,
      "time_indicator": "三年前",
      "precondition": "主角实力下降",
      "consequence": "主角立誓复仇",
      "causality_type": "直接因果",
      "conflict_type": "emotion",
      "conflict_intensity": 9,
      "tags": ["高潮", "转折"],
      "participants": [
        {{
          "name": "萧炎",
          "role": "被动方",
          "motivation": "被迫接受退婚"
        }},
        {{
          "name": "纳兰嫣然",
          "role": "主动方",
          "motivation": "家族利益考量"
        }}
      ]
    }}
  ],
  "causality_chain": [
    {{
      "from_event": "家族退婚",
      "to_event": "订立三年之约",
      "causality_type": "导致",
      "description": "退婚的羞辱直接导致主角立誓复仇"
    }}
  ],
  "conflicts": [
    {{
      "conflict_type": "内心矛盾",
      "parties": ["萧炎"],
      "description": "萧炎在复仇和保护家人之间的内心挣扎",
      "intensity": 7,
      "related_events": ["家族退婚", "订立三年之约"]
    }},
    {{
      "conflict_type": "人际冲突",
      "parties": ["萧炎", "纳兰嫣然"],
      "description": "退婚导致的仇恨和对立",
      "intensity": 9,
      "related_events": ["家族退婚"]
    }}
  ]
}}
```

## 重要提示

1. **因果分析**：每个事件必须分析前因后果
2. **角色标注**：明确每个参与者的角色（主动/被动）
3. **动机分析**：分析参与者的动机
4. **因果链**：分析事件之间的因果关系
5. **冲突提取**：重点提取矛盾冲突
6. **准确性**：确保分析在文本中有明确依据
7. 如果某类内容不存在，返回空数组 []
8. 只输出 JSON，不要添加任何解释

请输出 JSON：
"""


def build_relationship_state_extraction_prompt(
    content: str,
    entities_summary: str,
    events_summary: str,
    persons_names: List[str],
    chapter_id: str
) -> str:
    """
    步骤3: 关系+状态提取
    
    提取：人物关系、人物状态
    """
    persons_list = "、".join(persons_names) if persons_names else "无"
    
    return f"""你是一个专业的小说人物分析助手。请提取人物关系和人物状态。

## 章节内容
{content}

## {entities_summary}

## 已提取事件摘要
{events_summary}

## 已知人物
{persons_list}

## 提取要求

### 1. 人物关系（Relationships）

提取人物之间的关系：
- source: 源人物名称（必须是已提取的人物）
- target: 目标人物名称（必须是已提取的人物）
- relation_type: 关系类型（family/friend/enemy/mentor/lover/other）
- strength: 关系强度（1-10）
- description: 关系描述（30字内）
- change_in_chapter: 本章关系变化（如："从陌生到敌对"）

**提取标准**：
✅ 主要人物之间的关系
✅ 关系有明确变化的
✅ 对情节有影响的关系
❌ 路人之间的关系

### 2. 人物状态（Person States）

提取主要人物在本章的状态快照：
- person_name: 人物名称（必须是已提取的人物）
- chapter_id: 章节ID（固定为 "{chapter_id}"）
- level: 实力等级/修为（如："斗之气三段"）
- personality: 性格特征（如："隐忍、坚韧"）
- abilities: 能力列表（如：["基础炼药术"]）
- mental_state: 心理状态（如："愤怒、屈辱、坚定"）
- goals: 目标列表（如：["三年后复仇", "恢复实力"]）
- emotions: 情感状态（如："愤怒"）
- changes: 与上一章相比的重要变化（如："实力从九段跌落至三段"）
- growth_direction: 成长方向（变强/变弱/心态转变/无变化）

**提取标准**：
✅ 主要角色
✅ 在本章有重要戏份的角色
✅ 状态有明显变化的角色
❌ 路人角色

## 输出格式

严格按照以下 JSON 格式输出：

```json
{{
  "relationships": [
    {{
      "source": "萧炎",
      "target": "纳兰嫣然",
      "relation_type": "enemy",
      "strength": 9,
      "description": "退婚导致的仇恨",
      "change_in_chapter": "从婚约到敌对"
    }},
    {{
      "source": "萧炎",
      "target": "药老",
      "relation_type": "mentor",
      "strength": 10,
      "description": "师徒关系，药老指导萧炎修炼",
      "change_in_chapter": "建立师徒关系"
    }}
  ],
  "person_states": [
    {{
      "person_name": "萧炎",
      "chapter_id": "{chapter_id}",
      "level": "斗之气三段",
      "personality": "隐忍、坚韧",
      "abilities": ["基础炼药术"],
      "mental_state": "愤怒、屈辱、坚定",
      "goals": ["三年后复仇", "恢复实力"],
      "emotions": "愤怒",
      "changes": "实力从九段跌落至三段，性格变得更加隐忍",
      "growth_direction": "变弱但心态转变"
    }},
    {{
      "person_name": "纳兰嫣然",
      "chapter_id": "{chapter_id}",
      "level": "斗者",
      "personality": "骄傲、冷漠",
      "abilities": ["云岚宗剑法"],
      "mental_state": "冷静、理性",
      "goals": ["提升实力"],
      "emotions": "冷漠",
      "changes": "无明显变化",
      "growth_direction": "无变化"
    }}
  ]
}}
```

## 重要提示

1. **基于实体和事件**：利用已提取的实体和事件信息
2. **聚焦主要角色**：只提取对故事有重要作用的角色
3. **状态准确**：确保状态描述在文本中有依据
4. **追踪变化**：重点关注角色的成长和变化
5. **心理状态**：关注角色的情绪和心理变化
6. 如果某个角色在本章没有出场，不要提取
7. 如果没有任何角色状态可提取，返回空数组 []
8. 只输出 JSON，不要添加任何解释

请输出 JSON：
"""
