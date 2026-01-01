def _build_l2_prompt_from_markdown(
        self,
        markdown_text: str,
        arc_id: str
    ) -> str:
        """
        从 Markdown 数据构建 L2 提取 prompt
        
        Args:
            markdown_text: Markdown 格式的剧情弧数据
            arc_id: 剧情弧 ID
            
        Returns:
            L2 提取 prompt
        """
        prompt = f"""你是小说分析助手。请对以下剧情弧数据（10 章内容）进行整合和精炼。

{markdown_text}

**任务目标**：
将 10 章的详细数据整合为精炼的剧情弧数据。这不是筛选，而是整合和精炼：
- 合并重复内容（去重）
- 提炼语言表达（更简洁）
- 补充因果关系（更完整）
- 从整体视角重新评估（重要性）

请按以下策略整合数据（JSON 格式）：

---

## 1. 事件整合（events）

**策略**：
- 按时间线排序所有事件
- 合并重复或相似事件（例如：多章的"修炼" → "持续修炼"）
- 构建完整的因果链（每个事件标注前因后果）
- 用简洁语言重新表达
- 从剧情弧整体视角重新评估重要性

**数量控制**：15-30 个事件（L1 有 50-100 个，压缩 60-70%）

**输出格式**：
```json
"events": [
  {{
    "id": "arc_001_evt_001",
    "summary": "事件概括（简洁，10字内）",
    "type": "Climax/Plot/Setup",
    "importance": 8,
    "participants": ["人物1", "人物2"],
    "chapter_range": [1, 2],
    "caused_by": ["前置事件ID"],
    "leads_to": ["后续事件ID"]
  }}
]
```

---

## 2. 实体整合（entities）

**策略**：
- 按 name 去重合并
- 取最高重要性（或平均值）
- 统计出现次数和章节
- 从剧情弧整体视角重新定位角色
- 补充实体的背景和特征描述

**数量控制**：10-20 个实体（L1 有 50-100 个，压缩 70-80%）

**输出格式**：
```json
"entities": [
  {{
    "name": "人物名",
    "type": "Person/Organization/Location/Item",
    "role": "角色定位（从剧情弧整体视角）",
    "importance": 9,
    "appearance_chapters": [1, 2, 3],
    "appearance_count": 3,
    "description": "背景和特征描述（简洁）"
  }}
]
```

---

## 3. 关系整合（relationships）

**策略**：
- 按 source + target + type 去重
- 取最高强度（关系最强时）
- 记录关系的演化过程
- 补充关系的背景和发展

**数量控制**：8-15 个关系（L1 有 30-50 个，压缩 60-70%）

**输出格式**：
```json
"relationships": [
  {{
    "source": "人物1",
    "target": "人物2",
    "type": "关系类型",
    "strength": 0.9,
    "description": "关系背景和发展",
    "evolution": [
      {{"chapter": 1, "strength": 0.5, "status": "初识"}},
      {{"chapter": 5, "strength": 0.9, "status": "深化"}}
    ]
  }}
]
```

---

## 4. 冲突整合（conflicts）

**策略**：
- 分类：主要冲突（贯穿剧情弧）vs 次要冲突
- 合并相似冲突
- 记录冲突的发展和解决过程
- 提炼核心矛盾

**数量控制**：3-5 个冲突（L1 有 10-20 个，压缩 70-80%）

**输出格式**：
```json
"conflicts": [
  {{
    "description": "冲突描述",
    "type": "内部冲突/外部冲突/人物冲突/环境冲突",
    "participants": ["人物1"],
    "status": "进行中/已解决/部分解决",
    "resolution": "解决方案（如果已解决）",
    "chapter_range": [2, 3, 4],
    "evolution": [
      {{"chapter": 2, "status": "出现", "description": "冲突开始"}},
      {{"chapter": 4, "status": "缓解", "description": "部分解决"}}
    ]
  }}
]
```

---

## 5. 状态变化整合（state_changes）

**策略**：
- 合并相似的状态变化
- 保留关键的状态转换
- 记录变化的原因

**数量控制**：5-10 个状态变化

**输出格式**：
```json
"state_changes": [
  {{
    "entity": "实体名",
    "attribute": "属性",
    "old_value": "旧值",
    "new_value": "新值",
    "chapter": 3,
    "reason": "变化原因"
  }}
]
```

---

## 6. 伏笔整合（open_loops）

**策略**：
- 合并相关伏笔
- 记录伏笔的状态（未解决/已解决）

**数量控制**：3-5 个伏笔

**输出格式**：
```json
"open_loops": [
  {{
    "description": "伏笔描述",
    "status": "未解决/已解决/部分解决",
    "introduced_chapter": 2,
    "resolved_chapter": 8,
    "resolution": "解决方式（如果已解决）"
  }}
]
```

---

## 7. 摘要（summary）

**输出格式**：
```json
"summary": {{
  "brief": "简短摘要（50字）",
  "detailed": "详细摘要（200字）",
  "themes": ["主题1", "主题2"],
  "key_turning_points": [
    {{"point": "转折点", "chapter": 3, "impact": "影响"}}
  ]
}}
```

---

**完整输出格式**：

```json
{{
  "events": [...],
  "entities": [...],
  "relationships": [...],
  "conflicts": [...],
  "state_changes": [...],
  "open_loops": [...],
  "summary": {{...}}
}}
```

**重要提示**：
- 保留所有关键信息，不要丢失
- 合并重复内容，不要筛选
- 语言精炼，但信息完整
- 从剧情弧整体视角进行整合
- 严格按照 JSON 格式输出，不要添加任何注释或额外内容

请开始整合。
"""
        return prompt
