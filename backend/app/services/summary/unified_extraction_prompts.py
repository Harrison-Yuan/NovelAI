"""
优化的统一提取 Prompt（重骨架、轻血肉）

聚焦4类核心数据：
1. 事件骨架（因果链）
2. 状态变更（Diff Log）
3. 伏笔追踪
4. 坐标锚点（chunk_id + hash）
"""

from typing import Dict, Any, List, Tuple
import hashlib
from app.services.summary.extraction_models import get_all_relation_types


def normalize_and_split(text: str) -> List[str]:
    """
    标准化并分段
    
    使用双换行分段，更稳定可靠
    
    Args:
        text: 原始文本
        
    Returns:
        段落列表
    """
    # 1. 统一换行符
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    
    # 2. 按双换行分段
    paragraphs = []
    for p in text.split('\n\n'):
        p = p.strip()
        if p:
            paragraphs.append(p)
    
    return paragraphs


def build_unified_extraction_prompt(chapter_text: str, chapter_title: str) -> str:
    """
    构建优化的统一提取 Prompt（优化缓存命中）
    
    核心理念：重骨架、轻血肉
    - 只提取导航数据，不提取渲染数据
    - 聚焦逻辑流转、状态变更、伏笔追踪
    
    优化策略：
    - 固定指令在前（可被 DeepSeek 缓存，节省 90% 成本）
    - 可变内容在后（每次不同）
    
    Args:
        chapter_text: 章节正文
        chapter_title: 章节标题
        
    Returns:
        prompt: Prompt文本
    """
    
    # ========== 固定部分（可缓存，约 2500 tokens）==========
    # 注意：这部分内容在所有章节提取时都相同，会被 DeepSeek 缓存
    FIXED_INSTRUCTION = """你是小说分析助手。提取章节的核心骨架数据（用于导航定位，非详细描写）。

## 提取要求

请严格按照以下 JSON 格式输出，包含两部分：图数据 + 摘要数据。

### 第一部分：图数据（用于细节查询）

#### 1. 事件提取

**核心原则：只提取推动故事情节发展的核心事件**

**events**: 事件列表

每个事件包含：
- id: 事件ID（evt_001）
- summary: 10字内概括
- type: 事件类型（Climax高潮/Setup铺垫/Resolution结局）
- caused_by: 前置事件ID（因果关系，如果是第一个事件则为null）
- participants: 参与者列表（所有关键角色名字）
- importance: 重要性（6-10，必须>=6）

**提取标准（严格）**：
✅ **必须提取**：
  - 推动剧情发展的关键事件（无论谁参与）
  - 重要角色的关键行动和决策
  - 角色间的重要互动和冲突
  - 改变故事走向的转折点
  - 重要信息的揭示或发现
  - 影响后续情节的伏笔事件

❌ **不要提取**：
  - 与情节无关的环境描写
  - 不影响剧情的日常琐事
  - 重复性的描写（如多次类似的对话）
  - 纯粹的心理活动（除非导致行动）

**判断标准**：
问自己："如果删除这个事件，后续情节会受影响吗？"
- 如果答案是"是" → 提取 ✅
- 如果答案是"否" → 不提取 ❌

**示例对比**：
- ✅ 正确："罗峰决定参加武者考核" → 推动情节的决策
- ✅ 正确："江年劝说罗峰加入极限武馆" → 影响主线的互动
- ✅ 正确："张昊白与罗峰对峙" → 角色冲突，影响关系
- ✅ 正确："介绍武者等级体系" → 重要世界观设定（提取到concepts）
- ❌ 错误："罗峰走在街上" → 不影响剧情的日常行为

**重要**：
- 每章提取3-7个核心事件
- 聚焦情节推动，不限于主角
- 确保每个事件都有明确的 `caused_by` 关系（除第一个事件外）
- 包含所有参与该事件的关键角色

### 2. 状态变更（只记录变化）

每个变更包含：
- entity: 实体名（人物/物品）
- attr: 属性名（等级/装备/关系/位置）
- old: 旧值
- new: 新值
- reason: 变化原因（10字内）

**提取标准**：
✅ 等级提升、装备获得
✅ 关系变化（敌对→友好）
✅ 重要位置变更
❌ 未变化的属性
❌ 微小的情绪波动

### 3. 伏笔与未解之谜

每个伏笔包含：
- id: 伏笔ID（loop_001）
- desc: 描述（20字内）
- status: 状态（Active进行中/Resolved已解决）

**提取标准**：
✅ 未解决的冲突
✅ 神秘道具、未知身份
✅ 未完成的任务
❌ 已解决的小问题

### 2. 摘要数据

**summary**: 章节摘要
- plot_flow: 剧情流程（100字内，强调因果逻辑）

### 3. 冲突数据（L1 记录，L2 聚合）

**conflicts**: 冲突列表
- id: 冲突ID（conflict_001）
- type: 冲突类型（Internal内心/Interpersonal人际/Environmental环境）
- desc: 冲突描述（20字内）
- participants: 涉及的人物
- status: 状态（Active进行中/Resolved已解决）

**提取标准**：
✅ 内心矛盾（价值观冲突、选择困境）
✅ 人际冲突（对抗、误解、竞争）
✅ 环境冲突（与规则、势力、自然的对抗）
❌ 微小的情绪波动
❌ 已完全解决的小摩擦

### 4. 概念数据（规则设定）

**concepts**: 概念列表
- name: 概念名称
- category: 类别（势力/等级体系/世界观/规则/其他）
- description: 描述（50字内）
- importance: 重要性（1-10）

**提取标准**：
✅ 组织、势力（如"极限武馆"、"雷电武馆"）
✅ 等级、称号（如"武者"、"战神"、"行星级"）
✅ 世界观设定（如"大涅槃时期"、"RR病毒"）
✅ 重要规则或制度（如"武者考核制度"、"基因原能修炼法"）
✅ 能力体系（如"精神念师"、"拳力测试"）
❌ 日常概念、通用活动
❌ 一次性的普通物品

**重要**：
- 只提取本章首次出现或重点描述的概念
- description 要简洁但有信息量
- importance 反映该概念对世界观的重要性

### 5. 实体数据（必须提取！）

**entities**: 实体列表（从events的participants中提取，并补充道具、地点等）
- name: 实体名称
- type: 类型（Person人物/Item道具/Location地点/Organization组织）
- description: 描述（20字内，身份、关系或重要特征）

**提取标准**：
✅ **人物（Person）**：所有在events中出现的人物
  - description: 身份、关系（如"主角的好友"、"武馆教官"）
✅ **道具（Item）**：重要物品、武器、宝物
  - description: 用途、特征（如"武者考核证"、"家传宝剑"）
✅ **地点（Location）**：重要场景、建筑
  - description: 位置、作用（如"武者考核场地"、"主角家"）
✅ **组织（Organization）**：势力、团体
  - description: 性质、影响（如"极限武馆"、"政府机构"）

❌ 不要提取：通用概念、装饰性物品、一次性场景

**重要**：
1. 必须从events的participants中提取所有人物
2. 补充重要的道具、地点、组织
3. description 必须简洁（20字内）且有信息量

### 4. 关系数据（必须提取！）

**relations**: 关系列表（从events中推导人物互动）
- source: 源实体（必须是entities中的name）
- target: 目标实体（必须是entities中的name）
- relation_type: 关系类型（TALKS_TO/FIGHTS/HELPS/LOVES/MEETS/TEACHES/FOLLOWS/CONFLICTS_WITH）
- event_id: 关联的事件ID
- sentiment: 情感倾向（-1.0到1.0）

**重要**：必须从events中推导人物关系！如果一个event有多个participants，就建立他们之间的关系！

## 输出格式

严格JSON，平铺结构，不要嵌套过深：

```json
{{
  "events": [
    {{
      "id": "evt_001",
      "summary": "罗峰高考失利",
      "type": "Setup",
      "caused_by": null,
      "participants": ["罗峰"],
      "importance": 8
    }}
  ],
  "state_changes": [
    {{
      "entity": "罗峰",
      "attr": "身份",
      "old": "高中生",
      "new": "准武者",
      "reason": "决定参加考核"
    }}
  ],
  "open_loops": [
    {{
      "id": "loop_001",
      "desc": "武者考核结果未知",
      "status": "Active"
    }}
  ],
    "conflicts": [
        {
            "id": "conflict_001",
            "type": "Interpersonal",
            "desc": "张昊白与罗峰的对抗",
            "participants": ["张昊白", "罗峰"],
            "status": "Active"
        }
    ],
    "concepts": [
        {
            "name": "武者",
            "category": "等级体系",
            "description": "通过基因原能修炼，拥有超凡力量的人类",
            "importance": 9
        },
        {
            "name": "极限武馆",
            "category": "势力",
            "description": "全球两大武馆之一，负责培养武者",
            "importance": 8
        },
        {
            "name": "基因原能",
            "category": "能力体系",
            "description": "宇宙能量，武者修炼的核心",
            "importance": 9
        }
    ],
    "summary": {{
    "plot_flow": "高考失利→与好友交流→遇到对手→决定参加考核"
  }},
  "entities": [
    {{
      "name": "罗峰",
      "type": "Person",
      "description": "主角，高考失利后决心成为武者"
    }},
    {{
      "name": "魏文",
      "type": "Person",
      "description": "罗峰的好友，鼓励他参加考核"
    }},
    {{
      "name": "张昊白",
      "type": "Person",
      "description": "罗峰的对手，激发其斗志"
    }},
    {{
      "name": "极限武馆",
      "type": "Organization",
      "description": "武者培训机构"
    }}
  ],
  "relations": [
    {{
      "source": "罗峰",
      "target": "魏文",
      "type": "对话",
      "event_id": "evt_002",
      "sentiment": 0.8
    }},
    {{
      "source": "罗峰",
      "target": "张昊白",
      "type": "冲突",
      "event_id": "evt_003",
      "sentiment": -0.6
    }}
  ]
}}
```

## 提取标准

### entities（实体）
- 提取所有重要人物、地点、物品、组织
- type: Person（人物）、Location（地点）、Item（物品）、Organization（组织）

### relations（关系）
- 从events中提取人物之间的互动关系
- relation_type类型：
  - TALKS_TO: 对话、交谈
  - FIGHTS: 战斗、对抗
  - HELPS: 帮助、支援
  - LOVES: 爱情、喜欢
  - MEETS: 初次相遇
  - TEACHES: 教导、指导
  - FOLLOWS: 跟随、追随
  - CONFLICTS_WITH: 冲突
- sentiment: -1.0到1.0，负数表示敌对，正数表示友好
- event_id: 必须关联到具体的事件

## 重要提示

1. **平铺结构**：不要嵌套过深，方便LLM生成
2. **entities和relations是新增的**：基于events提取
3. **relations必须关联event_id**
4. **严格JSON格式**，不要添加注释

---

## 待分析章节

"""
    
    # ========== 可变部分（不可缓存，每次不同）==========
    variable_content = f"""标题：{chapter_title}

正文：
{chapter_text}

请输出JSON："""
    
    return FIXED_INSTRUCTION + variable_content

