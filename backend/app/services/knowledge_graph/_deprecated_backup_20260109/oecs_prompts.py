"""
O-E-C-S 模型提取 Prompt 模板

基于 Object-Event-Causality-State 模型的增强版提取 Prompt
新增功能:
1. 事件因果分析
2. 人物状态快照
3. 动机分析
4. 前因后果提取
"""

from typing import List

def build_enhanced_event_extraction_prompt(content: str, entities_summary: str, chapter_id: str) -> str:
    """构建增强版事件提取 Prompt (包含因果分析)"""
    return f"""你是一个专业的小说事件分析助手。请从章节中提取事件，并分析事件的因果关系、参与者角色和动机。

## 章节内容
{content}

## {entities_summary}

## 提取要求

### 1. 事件提取 (Events) ⭐ 核心

对于每个事件，提取以下信息:

**基础信息**:
- event_name: 事件名称 (简短，10字内)
- description: 事件描述 (30字内)
- location: 发生地点 (必须是已提取的地点实体)
- importance: 重要性 (高/中/低)
- temporal_order: 时间顺序 (整数，1表示最早)
- time_indicator: 时间指示词 (如: "早上"、"三天后"、"回忆")

**✅ 新增: 因果分析**:
- precondition: 前置条件/原因 (为什么会发生这个事件？30字内)
- consequence: 后果/影响 (这个事件导致了什么？30字内)
- causality_type: 因果类型 (直接因果/间接影响/并行事件)

**✅ 新增: 参与者角色**:
- participants: 参与者列表，每个参与者包含:
  - name: 人物名称 (必须是已提取的人物)
  - role: 角色类型 (主动方/被动方/旁观者/受益者/受害者)
  - motivation: 动机 (该人物为什么参与？20字内)

**提取标准**:
✅ 推动情节发展的事件
✅ 有明确的因果关系
✅ 参与者角色清晰
✅ 必须有明确地点
❌ 日常琐事
❌ 因果关系不明的事件

### 2. 因果链 (Causality Chain)

分析事件之间的因果关系:
- from_event: 源事件名称
- to_event: 目标事件名称
- causality_type: 因果类型 (导致/触发/影响/并行)
- description: 因果关系描述 (20字内)

**判断标准**:
1. 直接因果: A 直接导致 B (如: 退婚导致立誓复仇)
2. 间接影响: A 影响了 B 的发生 (如: 实力下降影响了被退婚)
3. 触发: A 触发了 B (如: 获得宝物触发了追杀)
4. 并行: A 和 B 同时发生，互相影响

## 输出格式

严格按照以下 JSON 格式输出:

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
      "precondition": "主角实力下降，无法匹配纳兰嫣然的身份",
      "consequence": "主角受辱，立誓三年后复仇",
      "causality_type": "直接因果",
      "participants": [
        {{
          "name": "萧炎",
          "role": "被动方",
          "motivation": "被迫接受退婚"
        }},
        {{
          "name": "纳兰嫣然",
          "role": "主动方",
          "motivation": "家族利益考量，不愿下嫁废柴"
        }}
      ]
    }},
    {{
      "event_name": "订立三年之约",
      "description": "主角立誓三年后上云岚宗挑战",
      "location": "萧家",
      "importance": "高",
      "temporal_order": 2,
      "time_indicator": "紧接着",
      "precondition": "受到退婚羞辱，激发斗志",
      "consequence": "主角开始刻苦修炼，故事主线确立",
      "causality_type": "直接因果",
      "participants": [
        {{
          "name": "萧炎",
          "role": "主动方",
          "motivation": "洗刷耻辱，证明自己"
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
  ]
}}
```

## 重要提示

1. **因果分析**: 每个事件必须分析前因后果
2. **角色标注**: 明确每个参与者的角色 (主动/被动)
3. **动机分析**: 分析参与者的动机
4. **因果链**: 分析事件之间的因果关系
5. **准确性**: 确保分析在文本中有明确依据
6. 如果某类内容不存在，返回空数组 []
7. 只输出 JSON，不要添加任何解释

请输出 JSON:
"""


def build_person_state_extraction_prompt(content: str, persons: List[str], chapter_id: str) -> str:
    """构建人物状态提取 Prompt"""
    persons_list = "、".join(persons) if persons else "无"
    
    return f"""你是一个专业的小说人物分析助手。请提取本章中主要人物的状态快照。

## 章节内容
{content}

## 已知人物
{persons_list}

## 提取要求

### 人物状态快照 (Person State)

对于每个重要人物，提取其在本章的状态:

**基础信息**:
- person_name: 人物名称 (必须是已提取的人物)
- chapter_id: 章节ID (固定为 "{chapter_id}")

**✅ 状态属性**:
- level: 实力等级/修为 (如: "斗之气三段"、"筑基期"、"普通高中生")
- personality: 性格特征 (如: "隐忍"、"冷酷"、"天真")
- abilities: 能力列表 (如: ["基础炼药术", "火球术"])
- mental_state: 心理状态 (如: "愤怒"、"绝望"、"坚定")

**✅ 变化追踪**:
- changes: 与上一章相比的重要变化 (如: "实力从九段跌落至三段"、"性格变得冷酷")
- growth_direction: 成长方向 (变强/变弱/心态转变/无变化)

**提取标准**:
✅ 主要角色 (主角、重要配角)
✅ 在本章有重要戏份的角色
✅ 状态有明显变化的角色
❌ 路人甲等无关紧要的角色
❌ 没有出场的角色

## 输出格式

严格按照以下 JSON 格式输出:

```json
{{
  "person_states": [
    {{
      "person_name": "萧炎",
      "chapter_id": "{chapter_id}",
      "level": "斗之气三段",
      "personality": "隐忍、坚韧",
      "abilities": ["基础炼药术"],
      "mental_state": "愤怒、屈辱、坚定",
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
      "changes": "无明显变化",
      "growth_direction": "无变化"
    }}
  ]
}}
```

## 重要提示

1. **聚焦主要角色**: 只提取对故事有重要作用的角色
2. **状态准确**: 确保状态描述在文本中有依据
3. **追踪变化**: 重点关注角色的成长和变化
4. **心理状态**: 关注角色的情绪和心理变化
5. 如果某个角色在本章没有出场，不要提取
6. 如果没有任何角色状态可提取，返回空数组 []
7. 只输出 JSON，不要添加任何解释

请输出 JSON:
"""


def build_item_concept_extraction_prompt(content: str) -> str:
    """构建物品和概念提取 Prompt (增强版)"""
    return f"""你是一个专业的小说世界观分析助手。请从文本中提取关键物品和概念。

## 文本内容
{content}

## 提取要求

### 1. 物品 (Items) ⭐ 重点

提取对情节有重要作用的物品:

**基础信息**:
- name: 物品名称
- type: 类型 (武器/宝物/道具/系统/金手指/其他)
- description: 描述 (30字内)

**✅ 新增属性**:
- importance: 重要性 (高/中/低)
- owner: 当前拥有者 (人物名称，如果有)
- how_obtained: 获得方式 (如: "捡到"、"继承"、"购买")

**提取标准**:
✅ 武器、宝物等关键道具
✅ 系统、金手指等特殊物品
✅ 推动情节的重要物品
✅ 角色的标志性物品
❌ 日常用品 (如: 书籍、衣服)
❌ 环境装饰 (如: 玻璃、路灯)

### 2. 概念 (Concepts) ⭐ 重点

提取世界观、规则、势力等抽象概念:

**基础信息**:
- name: 概念名称
- category: 类别 (势力/规则/等级体系/世界观/其他)
- description: 描述 (50字内)

**✅ 新增属性**:
- importance: 重要性 (高/中/低)
- related_persons: 相关人物列表 (如果有)
- rules: 相关规则 (如: "炼气期打不过筑基期")

**提取标准**:
✅ 组织、势力 (如: 武馆、云岚宗)
✅ 等级、称号 (如: 武者、斗者)
✅ 世界观设定 (如: 怪兽、修仙体系)
✅ 重要规则或制度
❌ 日常概念 (如: 高考、暗恋)
❌ 通用活动 (如: 文化学习)

## 输出格式

严格按照以下 JSON 格式输出:

```json
{{
  "items": [
    {{
      "name": "系统",
      "type": "金手指",
      "description": "主角的金手指系统，可以提升修炼速度",
      "importance": "高",
      "owner": "萧炎",
      "how_obtained": "穿越时获得"
    }},
    {{
      "name": "克罗合金战刀",
      "type": "武器",
      "description": "高级武器，锋利无比",
      "importance": "中",
      "owner": "罗峰",
      "how_obtained": "购买"
    }}
  ],
  "concepts": [
    {{
      "name": "云岚宗",
      "category": "势力",
      "description": "加玛帝国最强宗门，纳兰嫣然所在宗门",
      "importance": "高",
      "related_persons": ["纳兰嫣然"],
      "rules": "宗门弟子不得私斗"
    }},
    {{
      "name": "斗气等级",
      "category": "等级体系",
      "description": "修炼体系: 斗之气 -> 斗者 -> 斗师 -> ...",
      "importance": "高",
      "related_persons": [],
      "rules": "等级越高实力越强"
    }}
  ]
}}
```

## 重要提示

1. **聚焦重要性**: 只提取对故事有重要作用的物品和概念
2. **世界观**: 重点关注世界观设定和规则
3. **准确性**: 确保描述在文本中有依据
4. **关联性**: 标注物品的拥有者和概念的相关人物
5. 如果某类内容不存在，返回空数组 []
6. 只输出 JSON，不要添加任何解释

请输出 JSON:
"""
