"""
综合提取 Prompt - 合并物品、概念、事件、关系、状态
"""

from typing import List

def build_comprehensive_extraction_prompt(
    content: str,
    entities_summary: str,
    persons_names: List[str],
    chapter_id: str
) -> str:
    """
    构建综合提取 Prompt
    
    合并以下提取任务为一次 API 调用:
    1. 物品和概念提取
    2. 增强版事件提取（含因果链）
    3. 人物关系提取
    4. 人物状态提取
    """
    persons_list = "、".join(persons_names) if persons_names else "无"
    
    return f"""你是一个专业的小说分析助手。请对该章节进行全面分析，提取物品、概念、事件、关系和人物状态。

## 章节内容
{content}

## {entities_summary}

## 已知人物
{persons_list}

---

# 提取任务

## 1. 物品和概念 ⭐

### 1.1 物品 (Items)
提取对情节有重要作用的物品:
- name: 物品名称
- type: 类型 (武器/宝物/道具/系统/金手指/其他)
- description: 描述 (30字内)
- importance: 重要性 (高/中/低)
- owner: 当前拥有者 (人物名称，如果有)
- how_obtained: 获得方式

**提取标准**:
✅ 武器、宝物等关键道具
✅ 系统、金手指等特殊物品
✅ 推动情节的重要物品
❌ 日常用品、环境装饰

### 1.2 概念 (Concepts)
提取世界观、规则、势力等抽象概念:
- name: 概念名称
- category: 类别 (势力/规则/等级体系/世界观/其他)
- description: 描述 (50字内)
- importance: 重要性 (高/中/低)
- related_persons: 相关人物列表
- rules: 相关规则

**提取标准**:
✅ 组织、势力
✅ 等级、称号
✅ 世界观设定
✅ 重要规则或制度
❌ 日常概念、通用活动

---

## 2. 事件和因果 ⭐⭐⭐ 核心

### 2.1 事件提取 (Events)
对于每个事件，提取:

**基础信息**:
- event_name: 事件名称 (简短，10字内)
- description: 事件描述 (30字内)
- location: 发生地点 (必须是已提取的地点实体)
- importance: 重要性 (高/中/低)
- temporal_order: 时间顺序 (整数，1表示最早)
- time_indicator: 时间指示词

**因果分析**:
- precondition: 前置条件/原因 (30字内)
- consequence: 后果/影响 (30字内)
- causality_type: 因果类型 (直接因果/间接影响/并行事件)

**参与者角色**:
- participants: 参与者列表
  - name: 人物名称
  - role: 角色类型 (主动方/被动方/旁观者/受益者/受害者)
  - motivation: 动机 (20字内)

**冲突分析** (新增):
- conflict_type: 冲突类型 (combat/emotion/survival/intrigue/other)
- conflict_intensity: 冲突强度 (1-10)
- tags: 标签列表 (如: ["高潮", "转折", "铺垫"])

**提取标准**:
✅ 推动情节发展的事件
✅ 有明确的因果关系
✅ 参与者角色清晰
❌ 日常琐事

### 2.2 因果链 (Causality Chain)
分析事件之间的因果关系:
- from_event: 源事件名称
- to_event: 目标事件名称
- causality_type: 因果类型 (导致/触发/影响/并行)
- description: 因果关系描述 (20字内)

---

## 3. 人物关系 ⭐

提取人物之间的关系:
- source: 源人物 (必须是已提取的人物)
- target: 目标人物 (必须是已提取的人物)
- relation_type: 关系类型 (family/friend/enemy/mentor/lover/other)
- strength: 关系强度 (1-10)
- description: 关系描述 (30字内)
- change_in_chapter: 本章关系变化 (如: "从陌生到敌对")

**提取标准**:
✅ 主要人物之间的关系
✅ 关系有明确变化的
✅ 对情节有影响的关系
❌ 路人之间的关系

---

## 4. 人物状态 ⭐

提取主要人物在本章的状态快照:
- person_name: 人物名称 (必须是已提取的人物)
- chapter_id: 章节ID (固定为 "{chapter_id}")
- level: 实力等级/修为
- personality: 性格特征
- abilities: 能力列表
- mental_state: 心理状态
- goals: 目标列表
- emotions: 情感状态
- changes: 与上一章相比的重要变化
- growth_direction: 成长方向 (变强/变弱/心态转变/无变化)

**提取标准**:
✅ 主要角色
✅ 在本章有重要戏份的角色
✅ 状态有明显变化的角色
❌ 路人角色

---

# 输出格式

严格按照以下 JSON 格式输出:

```json
{{
  "items": [
    {{
      "name": "系统",
      "type": "金手指",
      "description": "主角的金手指系统",
      "importance": "高",
      "owner": "萧炎",
      "how_obtained": "穿越时获得"
    }}
  ],
  "concepts": [
    {{
      "name": "云岚宗",
      "category": "势力",
      "description": "加玛帝国最强宗门",
      "importance": "高",
      "related_persons": ["纳兰嫣然"],
      "rules": "宗门弟子不得私斗"
    }}
  ],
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
      "conflict_intensity": 8,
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
  "relationships": [
    {{
      "source": "萧炎",
      "target": "纳兰嫣然",
      "relation_type": "enemy",
      "strength": 8,
      "description": "退婚导致的仇恨",
      "change_in_chapter": "从婚约到敌对"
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
      "changes": "实力从九段跌落至三段",
      "growth_direction": "变弱但心态转变"
    }}
  ]
}}
```

---

# 重要提示

1. **全面性**: 一次性提取所有信息，确保完整性
2. **关联性**: 注意事件、关系、状态之间的关联
3. **准确性**: 所有信息必须在文本中有明确依据
4. **因果分析**: 重点分析事件的前因后果
5. **上下文一致性**: 在同一上下文中理解全文
6. 如果某类内容不存在，返回空数组 []
7. 只输出 JSON，不要添加任何解释

请输出 JSON:
"""
