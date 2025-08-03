# 人物塑造模块后端API设计

## 1. 数据结构设计

### 1.1 Character模型扩展

基于前端人物塑造的完整数据结构，需要扩展现有的Character模型，将详细的人物塑造数据存储在`character_extra`字段中。

```python
# 现有Character模型字段：
# - id: Integer (主键)
# - name: String(255) (角色名称)
# - work_id: String(6) (所属作品ID)
# - description: Text (角色描述)
# - personality: Text (性格特征)
# - background: Text (背景故事)
# - character_extra: JSON (扩展字段) - 存储完整人物塑造数据
# - user_id: Integer (用户ID)
# - created_at: DateTime
# - updated_at: DateTime
```

### 1.2 character_extra字段结构

```json
{
  "character_profile": {
    "motivation": {
      "core_desire": "string",
      "deepest_fear": "string",
      "driving_force": "string",
      "motivation_description": "string"
    },
    "personality": {
      "primary_traits": ["string"],
      "secondary_traits": ["string"],
      "behavior_patterns": ["string"],
      "speech_style": "string",
      "emotional_response": "string"
    },
    "arc": {
      "starting_point": "string",
      "growth_direction": "string",
      "key_transformations": ["string"],
      "final_state": "string",
      "growth_catalyst": "string"
    },
    "identity": {
      "name": "string",
      "age": "number",
      "gender": "string",
      "occupation": "string",
      "social_status": "string",
      "family_background": "string",
      "growth_experience": "string",
      "special_encounters": ["string"]
    },
    "pain_and_desire": {
      "pain_points": ["string"],
      "core_wound": "string",
      "unresolved_issues": ["string"],
      "desires": ["string"],
      "ultimate_goal": "string"
    },
    "tags_and_abilities": {
      "unique_tags": ["string"],
      "memorable_traits": ["string"],
      "core_abilities": ["string"],
      "special_talents": ["string"],
      "golden_fingers": ["string"]
    },
    "action_and_conflict": {
      "typical_actions": ["string"],
      "decision_patterns": ["string"],
      "conflict_responses": ["string"],
      "moral_choices": ["string"],
      "crisis_behaviors": ["string"]
    },
    "dialogue_and_relations": {
      "speaking_style": "string",
      "catchphrases": ["string"],
      "vocabulary_style": "string",
      "relationship_patterns": {
        "with_allies": "string",
        "with_enemies": "string",
        "with_lovers": "string",
        "with_family": "string"
      }
    },
    "highs_and_lows": {
      "highlight_moments": [
        {
          "description": "string",
          "impact": "string",
          "reader_emotion": "string"
        }
      ],
      "low_valley_moments": [
        {
          "description": "string",
          "growth_trigger": "string",
          "recovery_method": "string"
        }
      ],
      "emotional_curve": "string"
    },
    "transformation": {
      "growth_completion": "string",
      "pain_resolution": "string",
      "desire_fulfillment": "string",
      "character_changes": [
        {
          "before": "string",
          "after": "string",
          "evidence": "string"
        }
      ],
      "final_realization": "string"
    },
    "version": "number"
  },
  "metadata": {
    "completion_status": {
      "motivation": "boolean",
      "personality": "boolean",
      "arc": "boolean",
      "identity": "boolean",
      "pain_and_desire": "boolean",
      "tags_and_abilities": "boolean",
      "action_and_conflict": "boolean",
      "dialogue_and_relations": "boolean",
      "highs_and_lows": "boolean",
      "transformation": "boolean"
    },
    "completeness_score": "number",
    "last_edited_section": "string",
    "ai_generation_history": [
      {
        "section": "string",
        "generated_at": "datetime",
        "prompt_used": "string"
      }
    ]
  }
}
```

## 2. API接口设计

### 2.1 现有接口扩展

#### 2.1.1 创建角色 (扩展)
```
POST /api/characters/create
```

**请求体：**
```json
{
  "name": "角色名称",
  "work_id": "作品ID（可选）",
  "description": "角色描述（可选）",
  "character_profile": {
    // 完整的人物塑造数据结构（可选，支持部分创建）
  }
}
```

**响应：**
```json
{
  "success": true,
  "message": "创建角色成功",
  "data": {
    "id": "角色ID",
    "name": "角色名称",
    "created_at": "创建时间"
  }
}
```

#### 2.1.2 获取角色详情 (扩展)
```
GET /api/characters/{character_id}
```

**响应：**
```json
{
  "success": true,
  "message": "获取角色详情成功",
  "data": {
    "id": "角色ID",
    "name": "角色名称",
    "work_id": "作品ID",
    "description": "角色描述",
    "personality": "性格特征",
    "background": "背景故事",
    "character_profile": {
      // 完整的人物塑造数据结构
    },
    "completion_status": {
      // 各部分完成状态
    },
    "completeness_score": 85,
    "created_at": "创建时间",
    "updated_at": "更新时间"
  }
}
```

#### 2.1.3 更新角色 (扩展)
```
PUT /api/characters/{character_id}
```

**请求体：**
```json
{
  "name": "角色名称（可选）",
  "description": "角色描述（可选）",
  "character_profile": {
    // 要更新的人物塑造数据（支持部分更新）
  }
}
```

### 2.2 新增接口

#### 2.2.1 更新角色特定部分
```
PATCH /api/characters/{character_id}/section/{section_name}
```

**路径参数：**
- `character_id`: 角色ID
- `section_name`: 部分名称 (motivation, personality, arc, identity, pain_and_desire, tags_and_abilities, action_and_conflict, dialogue_and_relations, highs_and_lows, transformation)

**请求体：**
```json
{
  "data": {
    // 该部分的完整数据
  }
}
```

**响应：**
```json
{
  "success": true,
  "message": "更新角色部分成功",
  "data": {
    "section": "部分名称",
    "updated_at": "更新时间",
    "completeness_score": 90
  }
}
```

#### 2.2.2 获取角色分析
```
GET /api/characters/{character_id}/analysis
```

**响应：**
```json
{
  "success": true,
  "message": "获取角色分析成功",
  "data": {
    "completeness_score": 85,
    "consistency_check": {
      "motivation_personality": true,
      "personality_actions": true,
      "actions_growth": false
    },
    "missing_elements": ["核心渴望", "成长方向"],
    "strength_points": ["性格鲜明", "动机清晰"],
    "improvement_suggestions": [
      "建议完善角色的成长弧光",
      "增加更多行动与冲突的细节"
    ]
  }
}
```

#### 2.2.3 获取角色配置模板
```
GET /api/characters/config
```

**响应：**
```json
{
  "success": true,
  "message": "获取配置成功",
  "data": {
    "character_types": [
      {
        "id": "hero",
        "name": "英雄型",
        "description": "正义、勇敢、有责任感的主角类型",
        "typical_motivations": ["拯救世界", "保护他人"],
        "common_traits": ["勇敢", "正义", "坚强"]
      }
    ],
    "driving_forces": [
      {
        "id": "fame",
        "name": "名声",
        "description": "渴望被认可、被记住、被敬仰"
      }
    ],
    "personality_traits": {
      "positive": ["勇敢", "善良", "智慧"],
      "negative": ["胆怯", "狡诈", "愚蠢"],
      "neutral": ["冷静", "热情", "内向"]
    },
    "speech_styles": [
      {
        "id": "verbose",
        "name": "话痨型",
        "description": "喜欢长篇大论，表达详细"
      }
    ]
  }
}
```

#### 2.2.4 AI生成角色内容
```
POST /api/characters/{character_id}/generate
```

**请求体：**
```json
{
  "section": "要生成的部分名称",
  "context": {
    "work_info": {
      "genre": "玄幻",
      "style": "热血",
      "title": "作品标题"
    },
    "existing_data": {
      // 已有的角色数据，用于保持一致性
    },
    "requirements": "特殊要求（可选）"
  }
}
```

**响应：**
```json
{
  "success": true,
  "message": "生成角色内容成功",
  "data": {
    "generated_content": {
      // 生成的该部分数据
    },
    "suggestions": [
      "建议1",
      "建议2"
    ],
    "next_steps": [
      "下一步建议1",
      "下一步建议2"
    ]
  }
}
```

## 3. 数据验证规则

### 3.1 必填字段验证
- `name`: 角色名称必填，长度1-255字符
- `identity.name`: 如果提供identity，name字段必填
- `identity.age`: 如果提供，必须为0-200之间的数字

### 3.2 数据一致性验证
- `name`字段与`identity.name`字段应保持一致
- 数组字段不能包含空字符串或null值
- 嵌套对象的必填字段验证

### 3.3 业务逻辑验证
- 角色必须属于当前用户
- 如果指定work_id，作品必须存在且属于当前用户
- 更新操作不能修改user_id和created_at

## 4. 性能优化考虑

### 4.1 数据库索引
- 在`name`字段上添加索引，支持角色名称搜索
- 在`work_id`和`user_id`组合上添加复合索引

### 4.2 缓存策略
- 角色配置数据（character_types, driving_forces等）使用Redis缓存
- 角色详情数据根据访问频率进行缓存

### 4.3 分页和过滤
- 角色列表接口支持按名称、作品、创建时间等字段过滤
- 支持按完整度、更新时间等排序

## 5. 安全考虑

### 5.1 数据隔离
- 严格的用户数据隔离，确保用户只能访问自己的角色
- 通过中间件验证资源所有权

### 5.2 输入验证
- 对所有输入进行严格的数据类型和长度验证
- 防止JSON注入和XSS攻击

### 5.3 API限流
- 对AI生成接口进行限流，防止滥用
- 记录API调用日志，便于监控和审计

## 6. 错误处理

### 6.1 标准错误响应
```json
{
  "success": false,
  "message": "错误描述",
  "code": "错误代码",
  "details": {
    "field": "具体错误信息"
  }
}
```

### 6.2 常见错误代码
- `CHARACTER_NOT_FOUND`: 角色不存在
- `INVALID_SECTION`: 无效的角色部分
- `VALIDATION_ERROR`: 数据验证失败
- `PERMISSION_DENIED`: 权限不足
- `AI_GENERATION_FAILED`: AI生成失败

这个设计确保了：
1. 与前端数据结构完全兼容
2. 支持渐进式填写和部分更新
3. 提供完整的配置查询接口，支持数据回显
4. 遵循AINovel项目的API设计规范
5. 保证数据安全和用户隔离