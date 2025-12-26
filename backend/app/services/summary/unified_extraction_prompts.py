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


def build_unified_extraction_prompt(chapter_text: str, chapter_title: str) -> Tuple[str, List[Dict]]:
    """
    构建优化的统一提取 Prompt（优化缓存命中）
    
    核心理念：重骨架、轻血肉
    - 只提取导航数据，不提取渲染数据
    - 聚焦逻辑流转、状态变更、伏笔追踪
    - 每个数据项必须包含chunk_id和chunk_hash（原文坐标）
    
    优化策略：
    - 固定指令在前（可被 DeepSeek 缓存，节省 90% 成本）
    - 可变内容在后（每次不同）
    
    Args:
        chapter_text: 章节正文
        chapter_title: 章节标题
        
    Returns:
        (prompt, chunk_map): Prompt文本和段落映射表
    """
    
    # 1. 标准化并分段
    paragraphs = normalize_and_split(chapter_text)
    
    # 2. 生成chunk_map（段落映射表）
    chunk_map = []
    numbered_lines = []
    
    for i, para in enumerate(paragraphs):
        # 计算8位哈希（足够唯一，节省Token）
        para_hash = hashlib.md5(para.encode()).hexdigest()[:8]
        
        # 保存映射
        chunk_map.append({
            "index": i,
            "hash": para_hash,
            "preview": para[:50],  # 用于模糊匹配
            "length": len(para)
        })
        
        # 构建编号文本（格式：[编号|哈希] 内容）
        numbered_lines.append(f"[{i}|{para_hash}] {para}")
    
    # 3. 构建带编号的文本
    numbered_text = '\n\n'.join(numbered_lines)
    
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
- type: 事件类型（Climax高潮/Setup铺垫/Daily日常）
- caused_by: 前置事件ID（因果关系，如果是第一个事件则为null）
- participants: 参与者列表（所有关键角色名字）
- importance: 重要性（6-10，必须>=6）
- chunk_ids: 原文段落号列表（从[0], [1], [2]...中选择）
- chunk_hashes: 对应的哈希列表（从段落标记中复制，如[0|a1b2c3d4]则复制"a1b2c3d4"）

**提取标准（严格）**：
✅ **必须提取**：
  - 推动剧情发展的关键事件（无论谁参与）
  - 重要角色的关键行动和决策
  - 角色间的重要互动和冲突
  - 改变故事走向的转折点
  - 重要信息的揭示或发现
  - 影响后续情节的伏笔事件

❌ **不要提取**：
  - 纯粹的世界观背景讲述（如历史回顾、设定说明）
  - 与情节无关的环境描写
  - 不影响剧情的日常琐事
  - 重复性的描写（如多次类似的对话）
  - 纯粹的心理活动（除非导致行动）

**判断标准**：
问自己："如果删除这个事件，后续情节会受影响吗？"
- 如果答案是"是" → 提取 ✅
- 如果答案是"否" → 不提取 ❌

**示例对比**：
- ❌ 错误："RR病毒全球爆发" → 历史背景讲述
- ✅ 正确："罗峰决定参加武者考核" → 推动情节的决策
- ❌ 错误："大涅槃时期人类艰难求生" → 世界观说明
- ✅ 正确："江年劝说罗峰加入极限武馆" → 影响主线的互动
- ✅ 正确："张昊白与罗峰对峙" → 角色冲突，影响关系

**重要**：
- 每章提取3-7个核心事件
- 聚焦情节推动，不限于主角
- 确保每个事件都有明确的 `caused_by` 关系（除第一个事件外）
- 包含所有参与该事件的关键角色
- **chunk_ids必须准确**：从段落标记中选择正确的编号

### 2. 状态变更（只记录变化）

每个变更包含：
- entity: 实体名（人物/物品）
- attr: 属性名（等级/装备/关系/位置）
- old: 旧值
- new: 新值
- reason: 变化原因（10字内）
- chunk_ids: 原文段落号
- chunk_hashes: 对应的哈希列表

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
- chunk_ids: 原文段落号
- chunk_hashes: 对应的哈希列表

**提取标准**：
✅ 未解决的冲突
✅ 神秘道具、未知身份
✅ 未完成的任务
❌ 已解决的小问题

### 2. 摘要数据

**summary**: 章节摘要
- core_conflict: 核心冲突（20字内，聚焦主角）
- plot_flow: 剧情流程（100字内，强调因果逻辑）
- keywords: 关键词（5个）

### 3. 实体数据（必须提取！）

**entities**: 实体列表（从events的participants中提取）
- name: 实体名称（从events的participants中提取）
- type: 类型（Person/Location/Item/Organization）
- role: 角色定位（主角/配角/反派/路人）
- importance: 重要性（1-10）
- first_mention_event: 首次出现的事件ID

**重要**：必须从events的participants中提取所有人物作为entities！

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
      "importance": 8,
      "chunk_ids": [10, 11],
      "chunk_hashes": ["a1b2c3d4", "e5f6g7h8"]
    }}
  ],
  "state_changes": [
    {{
      "entity": "罗峰",
      "attr": "身份",
      "old": "高中生",
      "new": "准武者",
      "reason": "决定参加考核",
      "chunk_ids": [46],
      "chunk_hashes": ["c9d0e1f2"]
    }}
  ],
  "open_loops": [
    {{
      "id": "loop_001",
      "desc": "武者考核结果未知",
      "status": "Active",
      "chunk_ids": [47],
      "chunk_hashes": ["g3h4i5j6"]
    }}
  ],
  "summary": {{
    "core_conflict": "罗峰在高考失利后寻求武者之路",
    "plot_flow": "高考失利→与好友交流→遇到对手→决定参加考核",
    "keywords": ["罗峰", "高考失利", "武者考核", "张昊白", "决心"]
  }},
  "entities": [
    {{
      "name": "罗峰",
      "type": "Person",
      "role": "主角",
      "importance": 10,
      "first_mention_event": "evt_001"
    }},
    {{
      "name": "魏文",
      "type": "Person",
      "role": "配角",
      "importance": 7,
      "first_mention_event": "evt_002"
    }},
    {{
      "name": "张昊白",
      "type": "Person",
      "role": "反派",
      "importance": 6,
      "first_mention_event": "evt_003"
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
- role: 主角、配角、反派、路人
- importance: 1-10，基于出现频率和重要性
- first_mention_event: 首次出现的事件ID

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
3. **chunk_ids和chunk_hashes必须准确**
4. **relations必须关联event_id**
5. **严格JSON格式**，不要添加注释

---

## 待分析章节

"""
    
    # ========== 可变部分（不可缓存，每次不同）==========
    variable_content = f"""标题：{chapter_title}

正文（格式：[段落编号|段落哈希] 段落内容）：
{numbered_text}

请输出JSON："""
    
    return FIXED_INSTRUCTION + variable_content, chunk_map



def build_unified_extraction_prompt_legacy(chapter_text: str, chapter_title: str) -> str:
    """
    旧版完整提取 Prompt（保留备用）
    
    包含所有详细字段，用于需要完整细节的场景
    """
    return f"""你是专业的小说分析助手。请从章节中提取完整的图数据和摘要信息。

## 章节内容
标题：{chapter_title}
正文：
{chapter_text}

## 提取原则
**只提取对故事发展、人物关系、事件描述有重要作用的内容**
- 聚焦于人物、关键道具和世界观概念
- 地点作为事件的属性描述
- 避免提取装饰性物品和通用概念
- 宁缺毋滥，不确定的不要提取

## 提取要求

请严格按照以下 JSON 格式输出，包含两部分：图数据 + 摘要数据。

### 第一部分：图数据（用于细节查询）

#### 1. 实体提取

**persons**: 人物列表
- name: 人物名（必须是具体名字或重要称谓）
- gender: 性别（男/女/未知）
- description: 描述（20字内，身份、关系或重要特征）
- importance: 重要性（1-10，10最重要）

**提取标准**：
✅ 有具体名字的角色
✅ 对主角有重要关系的角色
✅ 推动情节的关键角色
❌ 路人甲、群众等无名配角

**items**: 物品列表
- name: 物品名
- type: 类型（武器/宝物/道具/系统/金手指/其他）
- importance: 重要性（1-10）

**提取标准**：
✅ 武器、宝物等关键道具
✅ 系统、金手指等特殊物品
✅ 推动情节的重要物品
❌ 日常用品、环境装饰

**concepts**: 概念列表
- name: 概念名
- category: 类别（势力/等级体系/世界观/规则/其他）
- description: 描述（50字内）
- importance: 重要性（1-10）

**提取标准**：
✅ 组织、势力
✅ 等级、称号
✅ 世界观设定
✅ 重要规则或制度
❌ 日常概念、通用活动

#### 2. 事件提取

**events**: 事件列表

**基础信息**：
- event_name: 事件名称（简短，10字内）
- description: 事件描述（30字内）
- location: 发生地点（具体地点名称）
- importance: 重要性（1-10）
- temporal_order: 时间顺序（整数，1表示最早）
- time_indicator: 时间指示词（如："早上"、"三天后"、"回忆"）

**因果分析**：
- precondition: 前置条件/原因（30字内）
- consequence: 后果/影响（30字内）

**参与者角色**：
- participants: 参与者列表
  - name: 人物名称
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
✅ 地点描述具体
❌ 日常琐事

#### 3. 关系提取

**relationships**: 人物关系列表
- source: 源人物名（必须是已提取的人物）
- target: 目标人物名（必须是已提取的人物）
- relation_type: 关系类型（family/friend/enemy/mentor/lover/other）
- strength: 关系强度（1-10）
- description: 关系描述（30字内）
- is_new: 是否新建立（true/false）
- is_changed: 是否发生变化（true/false）
- change_in_chapter: 本章关系变化（如："从陌生到敌对"，如无变化则为空字符串）

**提取标准**：
✅ 主要人物之间的关系
✅ 关系有明确变化的
✅ 对情节有影响的关系
❌ 路人之间的关系

#### 4. 因果链

**causality_chain**: 事件因果关系
- from_event: 源事件名称（必须与events中的event_name一致）
- to_event: 目标事件名称（必须与events中的event_name一致）
- causality_type: 因果类型（导致/触发/影响/并行）
- description: 因果关系描述（20字内）

**判断标准**：
1. 直接因果：A 直接导致 B
2. 间接影响：A 影响了 B 的发生
3. 触发：A 触发了 B
4. 并行：A 和 B 同时发生，互相影响

#### 5. 冲突

**conflicts**: 矛盾冲突列表
- conflict_type: 冲突类型（内心矛盾/情感矛盾/人际冲突/势力冲突/理念冲突/世界观冲突）
- parties: 冲突参与方（人物或势力名称列表）
- description: 冲突描述（30字内）
- intensity: 冲突强度（1-10）
- related_events: 相关事件名称列表（必须与events中的event_name一致）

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

#### 6. 人物状态

**person_states**: 人物状态快照（主要人物在本章的状态）
- person_name: 人物名（必须是已提取的人物）
- level: 实力等级/修为（如："斗之气三段"）
- personality: 性格特征（如："隐忍、坚韧"）
- abilities: 能力列表（如：["基础炼药术", "玄阶斗技"]）
- mental_state: 心理状态（如："愤怒、屈辱、坚定"）
- goals: 目标列表（如：["三年后复仇", "恢复实力"]）
- emotions: 情感状态（如："愤怒"）
- changes: 本章重要变化（30字内，如："实力从九段跌落至三段，性格变得隐忍"）
- growth_direction: 成长方向（变强/变弱/心态转变/无变化）

**提取标准**：
✅ 主要角色
✅ 在本章有重要戏份的角色
✅ 状态有明显变化的角色
❌ 路人角色

### 第二部分：摘要数据（用于快速定位）

**summary**: 章节摘要
- core_conflict: 核心冲突（50字内）
- plot_flow: 剧情流程（200字内，必须包含因果逻辑：起因→冲突→高潮→结果）

**key_events_summary**: 关键事件摘要（列表，每个10字内）

**state_updates**: 状态变更摘要（列表）
- 格式："人物A：等级X → 等级Y"
- 格式："人物B获得：物品Z"
- 格式："人物A与人物B：关系变化描述"

**cliffhanger**: 章节结尾悬念（30字内，如果没有则为空字符串）

**keywords**: 关键词列表（用于检索，5-10个）

## 输出格式示例

```json
{{
  "graph_data": {{
    "entities": {{
      "persons": [...],
      "items": [...],
      "concepts": [...]
    }},
    "events": [...],
    "relationships": [...],
    "causality_chain": [...],
    "conflicts": [...],
    "person_states": [...]
  }},
  "summary_data": {{
    "summary": {{
      "core_conflict": "...",
      "plot_flow": "..."
    }},
    "key_events_summary": [...],
    "state_updates": [...],
    "cliffhanger": "...",
    "keywords": [...]
  }}
}}
```

## 重要提示

1. **完整性**：图数据必须完整，包含所有重要实体、关系、事件
2. **准确性**：importance 评分要准确（用于后续聚合过滤）
3. **因果逻辑**：plot_flow 必须包含清晰的因果关系（起因→冲突→高潮→结果）
4. **状态变更**：state_updates 是续写的关键，务必准确
5. **名称一致性**：causality_chain 和 conflicts 中的事件名称必须与 events 中的 event_name 完全一致
6. **只输出JSON**：不要添加任何解释或额外文字
7. **宁缺毋滥**：不确定是否重要的内容，不要提取
8. **聚焦情节**：只提取对理解故事有帮助的内容
9. 如果某类内容不存在，返回空数组 []

请输出完整的JSON：
"""
