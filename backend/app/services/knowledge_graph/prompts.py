"""
双通道提取Prompt模板

包含:
1. 左通道: 统一结构化提取Prompt(实体+关系+事件)
2. 右通道: 文风标签生成Prompt
"""

# ==================== 左通道: 统一结构化提取 ====================

UNIFIED_EXTRACTION_PROMPT = """你是专业的小说分析助手。请从以下章节中一次性提取所有信息。

章节内容:
{chapter_text}

章节信息:
- 章节ID: {chapter_id}
- 章节顺序: 第{chapter_order}章

请提取以下信息并以JSON格式返回:

1. **实体** (persons, locations, items, concepts)
2. **关系** (人物关系及变化)
3. **事件** (关键事件及因果)
4. **矛盾** (多种类型的矛盾冲突)
5. **设定** (世界观设定)
6. **伏笔** (埋下的伏笔和回收的伏笔)

返回格式:
{{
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
    ],
    "items": [
      {{
        "name": "物品名",
        "type": "武器/宝物/道具"
      }}
    ],
    "concepts": [
      {{
        "name": "概念名(势力/门派/组织)",
        "category": "势力/规则/其他"
      }}
    ]
  }},
  "relationships": [
    {{
      "from": "人物A",
      "to": "人物B",
      "type": "Friend|Enemy|Teacher|Lover|Rival",
      "summary": "关系描述",
      "is_new": true,
      "is_changed": false,
      "old_type": "Friend",
      "intensity": 5
    }}
  ],
  "events": [
    {{
      "summary": "事件摘要(不超过50字)",
      "participants": [
        {{
          "person": "人物名",
          "role": "protagonist|antagonist|witness"
        }}
      ],
      "importance": 5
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
- 只提取明确出现的信息
- 描述要简洁(不超过30字)
- 如果某类信息不存在,返回空数组
- 重点关注关系的**变化**(如朋友变敌人)
- 矛盾类型要准确分类:
  * 内心矛盾: 角色内心的挣扎和选择困境
  * 情感矛盾: 爱恨情仇的情感冲突
  * 人际冲突: 人物之间的直接对立
  * 势力冲突: 不同势力/门派/组织之间的冲突
  * 理念冲突: 价值观、信念的对立
  * 世界观冲突: 不同世界观体系的碰撞
- 设定要区分首次出现和后续补充
- 伏笔回收要明确指出回收的是哪个伏笔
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
