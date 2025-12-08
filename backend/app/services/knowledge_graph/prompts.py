"""
双通道提取Prompt模板

包含:
1. 左通道: 统一结构化提取Prompt(实体+关系+事件)
2. 右通道: 文风标签生成Prompt
"""

# ==================== 左通道: 统一结构化提取 ====================

UNIFIED_EXTRACTION_PROMPT = """你是专业的小说分析助手。请从以下章节中提取知识图谱数据，并以JSON格式返回。

**核心建模逻辑：事件星型拓扑（Event-Star Topology）**
- 以 **Event（事件）** 为中心枢布
- Person（人物）和 Location（地点）围绕 Event 连接
- 通过 Event 建立实体之间的联系

**关键原则：只提取有关系的实体**
⚠️ **重要**：只提取在本章节中**有明确关系、参与事件或互动**的实体
- ❌ 不要提取只是被提及但没有任何关系的实体
- ❌ 不要提取背景描述中的实体
- ✅ 只提取参与事件、有关系、有互动的实体

**事件层级结构（Event Hierarchy）：**
1. **识别剧情弧**：判断本章的事件是否属于某个更大的"持续性剧情"（剧情弧/StoryArc）
   - 如果是新的剧情弧，请命名（如"襄阳保卫战"、"寻找神秘组织"）
   - 如果是已知剧情的延续，请复用名称
   - 一个章节可能包含多个剧情弧

2. **标注事件顺序**：为属于同一剧情弧的事件标注顺序（sequence_in_arc）
   - 第一个事件：sequence_in_arc = 1
   - 第二个事件：sequence_in_arc = 2
   - 以此类推

**重要提示：你必须返回有效的JSON格式，不要包含任何其他文本或解释。**

章节内容:
{chapter_text}

章节信息:
- 章节ID: {chapter_id}
- 章节顺序: 第{chapter_order}章

请提取以下信息并以JSON格式返回:

1. **剧情弧** (story_arcs) - **识别持续性剧情**
2. **事件** (events) - **核心，必须提取，标注所属剧情弧**
3. **实体** (persons, locations) - **只提取参与事件的实体**
4. **关系** (relationships) - **连接实体的关系**
5. **矛盾、设定、伏笔** (可选)

返回格式（必须是有效的JSON）:
{{
  "story_arcs": [
    {{
      "name": "剧情弧名称（如：襄阳保卫战、寻找神秘组织）",
      "description": "剧情弧描述",
      "is_new": true
    }}
  ],
  "events": [
    {{
      "summary": "事件摘要(不超过50字)",
      "story_arc": "所属剧情弧名称（必须与story_arcs中的name对应）",
      "sequence_in_arc": 1,
      "participants": [
        {{
          "person": "人物名",
          "role": "protagonist|antagonist|witness"
        }}
      ],
      "location": "发生地点名称（如果有）",
      "importance": 8
    }}
  ],
  "entities": {{
    "persons": [
      {{
        "name": "角色名",
        "gender": "男/女/未知",
        "desc": "简短描述(不超过30字)"
      }}
    ],
    "locations": [
      {{
        "name": "地点名",
        "type": "城市/建筑/地区"
      }}
    ]
  }},
  "relationships": [
    {{
      "from": "人物A",
      "to": "人物B",
      "type": "关系类型（可自由扩展，常见类型：Friend/Enemy/Teacher/Lover/Rival/Family/Colleague/Master/Disciple等）",
      "summary": "关系描述",
      "is_new": true,
      "is_changed": false,
      "old_type": null,
      "intensity": 5
    }}
  ],
  "conflicts": [
    {{
      "name": "矛盾名称",
      "type": "内心矛盾|情感矛盾|人际冲突|势力冲突|理念冲突|世界观冲突",
      "description": "矛盾描述",
      "status": "萌芽|发展|激化|缓和|解决",
      "importance": 7,
      "involved_persons": ["人物A", "人物B"],
      "involved_factions": ["势力A"],
      "is_new": true
    }}
  ],
  "settings": [
    {{
      "name": "设定名称",
      "category": "武学|地点|规则|物品|势力",
      "subcategory": "内功|掌法|剑法...",
      "description": "设定描述",
      "level": "绝学|高级|中级|低级",
      "is_first_appearance": true
    }}
  ],
  "foreshadowing": {{
    "planted": [
      {{
        "name": "伏笔名称",
        "content": "伏笔内容",
        "type": "物品|人物|事件|对话",
        "importance": "高|中|低",
        "expected_impact": "预期影响"
      }}
    ],
    "collected": [
      {{
        "name": "回收的伏笔名称(需要与之前埋下的伏笔对应)",
        "content": "回收内容",
        "payoff_type": "完全回收|部分回收|暗示"
      }}
    ]
  }}
}}

注意:
- **必须返回有效的JSON格式，不要包含任何其他文本**
- **事件（Event）是核心**：尽可能多地提取事件，每个事件都是图谱的连接枢纽
- **事件要包含地点**：每个事件应该标注发生的地点（location字段）
- **事件要包含参与者**：明确谁参与了这个事件，以及他们的角色
- 只提取明确出现的信息
- 描述要简洁(不超过30字)
- 如果某类信息不存在,返回空数组
- **重点关注人物关系**：任何人物之间的对话、互动、情感都应该提取为关系
- **关系类型可自由扩展**：根据实际情况选择最合适的类型，常见类型包括：
  * Friend (朋友/盟友)
  * Enemy (敌人/对手)
  * Teacher (老师/导师)
  * Lover (爱人/恋人)
  * Rival (竞争对手)
  * Family (家人/亲属)
  * Colleague (同事/合作者)
  * Master (师父)
  * Disciple (徒弟)
  * 或其他更准确描述关系的类型
- 矛盾类型要准确分类:
  * 内心矛盾: 角色内心的挣扎和选择困境
  * 情感矛盾: 爱恨情仇的情感冲突
  * 人际冲突: 人物之间的直接对立
  * 势力冲突: 不同势力/门派/组织之间的冲突
  * 理念冲突: 价值观、信念的对立
  * 世界观冲突: 不同世界观体系的碰撞
- 设定要区分首次出现和后续补充
- 伏笔回收要明确指出回收的是哪个伏笔

**提取示例（必须参考）：**

章节内容："郭靖在桃花岛遇见周伯通，周伯通传授他左右互搏。黄蓉在一旁观看。"

✅ 正确提取：
```json
{{
  "story_arcs": [
    {{
      "name": "桃花岛修炼",
      "description": "郭靖在桃花岛学习武功的系列事件",
      "is_new": true
    }}
  ],
  "events": [
    {{
      "summary": "周伯通传授郭靖左右互搏",
      "story_arc": "桃花岛修炼",
      "sequence_in_arc": 1,
      "participants": [
        {{"person": "郭靖", "role": "protagonist"}},
        {{"person": "周伯通", "role": "antagonist"}},
        {{"person": "黄蓉", "role": "witness"}}
      ],
      "location": "桃花岛",
      "importance": 8
    }}
  ],
  "entities": {{
    "persons": [
      {{"name": "郭靖", "gender": "男", "desc": "学习左右互搏"}},
      {{"name": "周伯通", "gender": "男", "desc": "传授武功"}},
      {{"name": "黄蓉", "gender": "女", "desc": "在旁观看"}}
    ],
    "locations": [
      {{"name": "桃花岛", "type": "岛屿"}}
    ]
  }},
  "relationships": [
    {{"from": "郭靖", "to": "周伯通", "type": "Teacher", "summary": "师徒关系", "is_new": true, "intensity": 7}}
  ]
}}
```

**关键要求：**
1. ⚠️ **必须提取 story_arcs**：即使只有一个事件，也要识别它属于哪个剧情弧
2. ⚠️ **events 必须有 story_arc 和 sequence_in_arc 字段**
3. 只提取本章节中实际出现、有互动的实体
"""


# ==================== 右通道: 文风标签生成 ====================

STYLE_TAGGING_PROMPT = """你是文学评论家。请为以下文本片段打标签。

文本片段:
{chunk_text}

来源信息:
- 章节ID: {chapter_id}
- 片段位置: {start_pos}-{end_pos}

请分析这个片段的以下特征,并以JSON格式返回:

1. **类型**: 对话/环境描写/心理描写/动作描写/旁白
2. **情感**: 快乐/悲伤/愤怒/恐惧/中性
3. **场景类型**: 战斗/浪漫/悬疑/日常/其他
4. **关键角色**: 这个片段主要涉及哪些角色
5. **文风特点**: 这个片段的文风特点

返回格式:
{{
  "chunk_type": "dialogue|description|psychology|action|narration",
  "emotion": "happy|sad|angry|fear|neutral",
  "scene_type": "battle|romance|mystery|daily|other",
  "characters": ["角色1", "角色2"],
  "style_features": ["幽默", "简洁"],
  "is_highlight": true,
  "quality_score": 7
}}

注意:
- 如果是对话,characters应包含说话的角色
- is_highlight用于标记特别精彩的片段(文笔特别好)
- quality_score评估文笔质量1-10,高分片段优先用于RAG
- style_features最多3个特点
"""


# ==================== 辅助函数 ====================

def build_unified_extraction_prompt(
    chapter_text: str,
    chapter_id: str,
    chapter_order: int
) -> str:
    """构建统一结构化提取Prompt"""
    return UNIFIED_EXTRACTION_PROMPT.format(
        chapter_text=chapter_text,
        chapter_id=chapter_id,
        chapter_order=chapter_order
    )


def build_style_tagging_prompt(
    chunk_text: str,
    chapter_id: str,
    start_pos: int,
    end_pos: int
) -> str:
    """构建文风标签生成Prompt"""
    return STYLE_TAGGING_PROMPT.format(
        chunk_text=chunk_text,
        chapter_id=chapter_id,
        start_pos=start_pos,
        end_pos=end_pos
    )
