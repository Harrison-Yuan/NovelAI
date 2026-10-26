"""
优化的统一提取 Prompt

聚焦4类核心数据：
1. 事件骨架（因果链）
2. 状态变更（Diff Log）
3. 伏笔追踪
"""

from typing import List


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

#### 1. 事件提取（ESM 增强版）

**核心原则：提取推动故事的核心事件，并分析其叙事逻辑（物理因果 + 心理动机 + 状态变更）**

**events**: 事件列表

每个事件包含：

**基础信息**：
- id: 事件ID（evt_001）
- summary: 10字内概括
- type: 事件类型（Climax高潮/Setup铺垫/Resolution结局）
- importance: 重要性（6-10，必须>=6）

**🔥 关联实体（以事件为中心的完整信息）**：
- entities: 事件关联的所有实体
  - persons: 参与人物列表（所有关键角色名字）
  - location: 发生地点（具体场景，如"极限武馆宴会厅"）
  - time: 时间指示（相对时间，如"李耀逃跑后"、"清晨"）
  - items: 关键道具列表（如["洪荒级智能战机", "遁天梭"]）

**🔥 新增：前置条件（物理因果）**：
- preconditions: 前置条件列表（可为空）
  - event_id: 前置事件ID
  - relation: 关系类型（ENABLES/REQUIRES）
  - description: 如何导致（10字内）

**🔥 新增：心理动机（叙事核心 - 解释"为什么"）**：
- motivations: 动机列表（可为空）
  - source_event: 触发事件ID（可为null）
  - relation: 关系类型（DRIVEN_BY_DESIRE/MOTIVATED_BY_REVENGE/TRIGGERS_EMOTION/VIOLATES_VALUE）
  - description: 动机描述（20字内）
  - entity: 相关角色
  - emotion: 情感状态（恐惧/愤怒/决心/愧疚等，可选）

**🔥 新增：结果影响（状态变更）**：
- effects: 影响列表（可为空）
  - entity: 受影响实体
  - state_change: 状态变更
    - attribute: 属性（能力/心理状态/立场/关系/身份）
    - old_value: 旧值
    - new_value: 新值
    - description: 变化描述（10字内）

**提取标准（严格）**：

对于每个关键事件，必须分析三个维度：

1. **Trigger (触发器)**：是哪个之前的事件直接导致了这件事？（物理因果）
   - 填入 preconditions
   - 如果是第一个事件，preconditions 为空数组

2. **Motivation (动机)**：角色的内心状态发生了什么变化，驱使他做出这个行动？（心理因果）
   - 填入 motivations
   - 分析角色的情感、欲望、价值观
   - 如果没有明显动机，可为空数组

3. **Result (状态变更)**：这件事改变了人物的什么属性？（影响）
   - 填入 effects
   - 关注能力、身份、关系、心理状态的变化
   - 如果没有明显变化，可为空数组

**✅ 必须提取**：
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

**重要**：
- 每章提取3-7个核心事件
- 聚焦情节推动，不限于主角
- 必须分析 preconditions、motivations、effects（即使为空也要标注）
- 包含所有参与该事件的关键角色
- 🔥 状态变更统一在 effects 字段中，不再单独提取

### 2. 伏笔与未解之谜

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
- category: 分类（8选1，中文）：
  - 等级体系：境界、阶位、级别
  - 空间地理：地点、区域、地图
  - 势力组织：门派、国家、组织
  - 种族物种：人类、怪兽、异族
  - 物品装备：武器、丹药、材料
  - 能力系统：功法、技能、天赋
  - 自然法则：规则、禁忌、限制
  - 历史时代：时代背景、历史事件
- description: 描述（50字内）
- importance: 重要性（1-10）

**提取标准**：
✅ 组织、势力（如"极限武馆"）
✅ 等级、称号（如"武者"、"战神"）
✅ 世界观设定（如"大涅槃时期"）
✅ 能力体系（如"精神念师"）
✅ 物品装备（如"遁天梭"）
✅ 种族物种（如"星空巨兽"）
❌ 日常概念、一次性普通物品

### 5. 实体数据（必须提取！）

**entities**: 实体列表（三个字段：name、type、description）
- name: 实体名称
- type: 类型（Person人物/Item道具/Location地点/Organization组织）
- description: 详细描述（根据类型不同，内容要求不同）

**🔥 描述要求（按实体类型）**：

✅ **人物（Person）**：description 需包含以下维度（50-100字）：
   - **外貌特征**：如"光头和尚形象"、"身材魁梧"
   - **性格标签**：如"稳重威严"、"冷酷果断"
   - **身份职业**：如"极限武馆两大议员之一"
   - **能力等级**：如"行星级九阶强者"
   - **本章行为**：如"派遣弗拉基米尔支援罗峰"
   - **人物弧光**：如果本章有成长变化，描述"从XX到XX"
   
   示例：`"光头和尚形象，性格稳重威严。极限武馆两大议员之一，行星级九阶强者，是洪的左膀右臂。本章中派遣弗拉基米尔支援罗峰追杀李耀。"`

✅ **道具（Item）**：description 需包含（30-50字）：
   - **外观特征**：材质、颜色、形状
   - **功能用途**：做什么用的
   - **所属/来源**：谁的、从哪来
   
   示例：`"银白色飞梭，罗峰的秘密武器，速度极快可瞬移，本章用于追杀李耀"`

✅ **地点（Location）**：description 需包含（30-50字）：
   - **位置关系**：在哪里、归属
   - **环境特征**：什么样的地方
   - **剧情作用**：发生了什么
   
   示例：`"极限武馆全球总部内的宴会厅，议员们聚会的场所，本章中雷神在此接到李耀逃跑的消息"`

✅ **组织（Organization）**：description 需包含（30-50字）：
   - **性质定位**：什么类型的组织
   - **势力范围**：影响力大小
   - **与主角关系**：敌对/友善/中立
   
   示例：`"全球两大武馆之一，负责培养精英武者，罗峰所属势力，实力雄厚"`

❌ 不要提取：通用概念、装饰性物品、一次性路人

**重要**：
1. 必须从events的participants中提取所有人物
2. 补充重要的道具、地点、组织  
3. description 必须详细且有信息量，不要留空！

### 4. 关系数据（必须提取！）

**relations**: 关系列表（从events中推导人物互动）
- source: 源实体（必须是entities中的name）
- target: 目标实体（必须是entities中的name）
- type: 关系类型，**中文**，与下方示例同名同形（对话/冲突/帮助/战斗/相遇/爱慕/合作/背叛/保护/追随/师徒/互动）
- event_id: 关联的事件ID
- sentiment: 情感倾向（-1.0到1.0，负数敌对，正数友好）

⚠️ 键名必须与下面的 JSON 示例逐字一致（关系类型那个键就叫 `type`），不要另起同义名 ——
   少一个键会让整批 relations 被判不合法。

**重要**：必须从events中推导人物关系！如果一个event有多个participants，就建立他们之间的关系！

### 6. 文风特征（用于续写）

**style_features**: 本章的写作风格特征
- pov: 叙事人称（第一人称/第三人称/第二人称）
- perspective: 叙事视角（全知/限知/多视角）
- focus: 描写侧重（可多选）：战斗场景/心理描写/环境描写/对话交锋/日常生活/情感互动/修炼进阶
- tone: 情感基调（紧张/轻松/热血/悲伤/幽默/沉重/温馨）
- pace: 叙事节奏（快节奏/中节奏/慢节奏）

**提取标准**：
- 根据本章内容判断写作风格
- focus可多选，按主次排序
- 用于后续续写时保持风格一致
- **判不准的那一项留空（null），不要挑一个"看起来总不会错"的值填上**：下游把这里当
  测量值算整本书的众数，一个填出来的"第三人称/中节奏"会冒充一次真的观察

### 7. 情绪引擎（§E6：跨章情绪曲线与节奏读数的唯一数据源）

**emotional_engine**: 本章的情绪驱动力分析（用于续写时保持情绪一致）
- core_emotion: 本章主要制造的读者体验，四选一：**期待感**（想知道接下来会怎样）/
  **爽感**（压抑之后的兑现、逆袭、被认可）/ **危机感**（代价与威胁压在人物身上）/
  **代入感**（借这个人的眼睛在看）
- intensity: 情绪强度（1-10，1=平淡，10=极致）
- trigger_pattern: 触发模式（一句话概括本章的情绪触发方式，如"身份压制→暗中布局→当众打脸→全场震惊"）
- emotion_curve: 情绪曲线方向（上升/下降/波动/持平）
- reader_hook: 读者留存钩子（一句话概括本章为什么让读者想继续看下去）

⚠️ `core_emotion` 的四个取值**就是创作时的判据词表**（能力正文 `[情绪优先]` 那一节）：
"这一段有没有推动四感之一"是判断，"这一章主要给了哪一感"是对它的观测 ——
同一个概念必须用同一套词，否则给你的曲线读数和模型对作者说的话迟早对不上。
一章确实主导不了某一感时填 null，不要四项都点一遍凑数。

**提取标准**（与文风那一项同一条纪律）：
- **判不准的那一项填 null，不要挑一个"看起来总不会错"的值**：下游拿 `intensity` 算
  "高强度章节数""情绪平缓段""爽点间隔"，填出来的 `5` 会冒充一次真的观察 ——
  而"这一章没测到"和"这一章很平淡"在给作者的分析里是两件完全不同的事。
- 整章确实没有情绪驱动信息时，整个 `emotional_engine` 可以填 null，不要凑。

### 8. 故事状态账本（story_state，供长篇一致性引擎消费）

额外输出一章的"状态变化"，只提取对后续剧情有影响的事实（服务于长篇一致性，与 entities/open_loops 互补：entities 侧重"是什么"，story_state 侧重"现在状态是什么"）：

**story_state.characters**: 本提出场的角色及其状态变化（登场/升级/受伤/获得物品/情绪重大变化/死亡等）
- name: 正文中最常见的名字
- status: 一句话当前状态（如"受伤昏迷，被队友救走"）；无变化留空字符串
- aliases: 别名列表（可选，如"老王"）

**story_state.locations / story_state.items / story_state.organizations**: 新出现或状态变化的 地点 / 物品、功法、武器 / 势力、组织
- name: 名称
- status: 一句话当前状态；无变化留空字符串

**story_state.foreshadowing**: 本章 新埋设（planted）或 已回收（resolved）的伏笔
- description: 伏笔描述（回收时与之前埋设的描述保持语义一致，以便跨章匹配）
- status: planted（新埋设）/ resolved（已回收）

规则：
- 无变化的类别留空数组，不要编造
- 角色每章必须至少列出实际出场的核心角色（即使状态无变化也列出，status 留空）

## 输出格式

严格JSON，平铺结构，不要嵌套过深：

```json
{{
  "events": [
    {{
      "id": "evt_001",
      "summary": "罗峰高考失利",
      "type": "Setup",
      "importance": 8,
      
      "entities": {{
        "persons": ["罗峰"],
        "location": "江南市高中",
        "time": "高考成绩公布当天",
        "items": []
      }},
      
      "preconditions": [],
      "motivations": [
        {{
          "source_event": null,
          "relation": "DRIVEN_BY_DESIRE",
          "description": "渴望改变家庭命运",
          "entity": "罗峰",
          "emotion": "焦虑"
        }}
      ],
      "effects": [
        {{
          "entity": "罗峰",
          "state_change": {{
            "attribute": "心理状态",
            "old_value": "自信",
            "new_value": "迷茫",
            "description": "失去方向"
          }}
        }}
      ]
    }},
    {{
      "id": "evt_002",
      "summary": "雷神派遣援军",
      "type": "Setup",
      "importance": 7,
      
      "entities": {{
        "persons": ["雷神", "弗拉基米尔", "妖娆"],
        "location": "极限武馆总部宴会厅",
        "time": "李耀逃跑后",
        "items": ["洪荒级智能战机"]
      }},
      
      "preconditions": [
        {{
          "event_id": "evt_001",
          "relation": "ENABLES",
          "description": "李耀逃跑触发追杀"
        }}
      ],
      "motivations": [],
      "effects": []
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
  ],
  "style_features": {{
    "pov": "第三人称",
    "perspective": "限知视角",
    "focus": ["心理描写", "日常生活"],
    "tone": "温馨",
    "pace": "中节奏"
  }},
  "emotional_engine": {{
    "core_emotion": "期待感",
    "intensity": 7,
    "trigger_pattern": "高考失利→好友鼓励→对手挑衅→决心参加武者考核",
    "emotion_curve": "波动",
    "reader_hook": "罗峰能否在武者考核中逆袭成功"
  }},
  "story_state": {{
    "characters": [
      {{
        "name": "罗峰",
        "status": "决定参加武者考核",
        "aliases": []
      }}
    ],
    "locations": [],
    "items": [],
    "organizations": [],
    "foreshadowing": [
      {{
        "description": "罗峰能否通过武者考核",
        "status": "planted"
      }}
    ]
  }}
}}
```

## 提取标准

### entities（实体）
- 提取所有重要人物、地点、物品、组织
- type: Person（人物）、Location（地点）、Item（物品）、Organization（组织）

### relations（关系）
- 从events中提取人物之间的互动关系
- 键与取值以上面「4. 关系数据」和 JSON 示例为准：键名 `type`，值用中文
  （对话 / 战斗 / 帮助 / 爱慕 / 相遇 / 师徒 / 追随 / 冲突 / 互动）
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

