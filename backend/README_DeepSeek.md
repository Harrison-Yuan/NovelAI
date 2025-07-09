# DeepSeek API 模块

本模块为AINovel项目提供DeepSeek V3 API集成，支持多类型调用、会话管理和上下文连续性。

## 功能特性

### 🚀 核心功能
- **多类型调用**: 支持小说灵感、大纲生成、角色创建等多种调用类型
- **会话管理**: 自动管理上下文连续性，确保相关调用保持连贯
- **智能隔离**: 不同功能模块的调用相互独立，避免上下文混淆
- **提示词模板**: 可配置的提示词系统，支持动态参数替换
- **成本追踪**: 详细的token使用量和成本统计
- **错误处理**: 完善的错误处理和重试机制

### 📊 调用类型
- `inspiration` - 小说灵感生成
- `outline_main` - 主大纲生成
- `outline_chapter` - 章节细纲生成
- `character_create` - 角色创建
- `character_develop` - 角色发展
- `worldbuilding` - 世界观构建
- `writing_assist` - 写作辅助
- `plot_develop` - 情节发展
- `dialogue` - 对话生成
- `other` - 其他类型

## 环境配置

### 必需的环境变量
```bash
# DeepSeek API配置
DEEPSEEK_API_KEY=your_deepseek_api_key_here
DEEPSEEK_API_BASE_URL=https://api.deepseek.com  # 可选，默认值
DEEPSEEK_MODEL_NAME=deepseek-chat  # 可选，默认值

# 价格配置（可选，有默认值）
DEEPSEEK_INPUT_PRICE_1K=0.00014   # 每1K输入token价格（美元）
DEEPSEEK_OUTPUT_PRICE_1K=0.00028  # 每1K输出token价格（美元）
```

### 安装依赖
```bash
pip install httpx>=0.25.0
```

## 数据库迁移

```bash
# 运行数据库迁移
cd backend
alembic upgrade head

# 初始化默认提示词模板
python init_deepseek_templates.py
```

## API 接口

### 基础路径
所有DeepSeek相关的API都在 `/api/deepseek` 路径下。

### 1. 调用DeepSeek API

**POST** `/api/deepseek/call`

```json
{
  "call_type": "inspiration",
  "user_input": "我想写一个关于时间旅行的科幻小说",
  "session_id": "optional_session_id",
  "session_name": "时间旅行小说创作",
  "context_data": {
    "genre": "sci-fi",
    "target_length": "long"
  }
}
```

**响应示例:**
```json
{
  "success": true,
  "message": "DeepSeek API调用成功",
  "data": {
    "call_id": 123,
    "session_id": "abc123def456",
    "response": "这是一个关于时间旅行的绝妙构思...",
    "tokens_used": 256,
    "cost": 0.001
  }
}
```

### 2. 获取会话列表

**GET** `/api/deepseek/sessions`

参数:
- `call_type` (可选): 筛选特定类型的会话
- `is_active` (可选): 筛选活跃/非活跃会话
- `limit` (可选): 返回数量限制 (1-100)
- `offset` (可选): 偏移量

### 3. 获取会话历史

**GET** `/api/deepseek/sessions/{session_id}/history`

### 4. 停用会话

**PATCH** `/api/deepseek/sessions/{session_id}/deactivate`

### 5. 获取使用统计

**GET** `/api/deepseek/stats?days=30`

### 6. 提示词模板管理 (需要管理员权限)

- **GET** `/api/deepseek/templates` - 获取所有模板
- **POST** `/api/deepseek/templates` - 创建新模板
- **PUT** `/api/deepseek/templates/{call_type}` - 更新模板
- **DELETE** `/api/deepseek/templates/{call_type}` - 删除模板

## 使用示例

### 基础调用
```python
import httpx

# 1. 生成小说灵感
response = await client.post("/api/deepseek/call", json={
    "call_type": "inspiration",
    "user_input": "一个关于AI觉醒的故事"
})

# 2. 基于灵感生成大纲（使用相同会话保持连续性）
session_id = response.json()["data"]["session_id"]
response = await client.post("/api/deepseek/call", json={
    "call_type": "outline_main",
    "user_input": "请基于前面的灵感创建详细大纲",
    "session_id": session_id
})

# 3. 生成章节细纲
response = await client.post("/api/deepseek/call", json={
    "call_type": "outline_chapter", 
    "user_input": "第一章：AI的诞生",
    "session_id": session_id
})
```

### 独立功能调用
```python
# 角色创建（独立会话）
response = await client.post("/api/deepseek/call", json={
    "call_type": "character_create",
    "user_input": "创建一个神秘的科学家角色",
    "session_name": "角色设计会话"
})

# 世界观构建（另一个独立会话）
response = await client.post("/api/deepseek/call", json={
    "call_type": "worldbuilding",
    "user_input": "2045年的赛博朋克世界",
    "session_name": "世界观设计"
})
```

## 提示词模板系统

### 模板结构
每个提示词模板包含：
- `system_prompt`: 系统提示词，定义AI的角色和能力
- `user_prompt_template`: 用户提示词模板，支持变量替换
- `max_tokens`: 最大token数限制
- `temperature`: 创造性参数

### 变量替换
模板支持以下变量：
- `{user_input}`: 用户输入内容
- `{context_data}`: 会话上下文数据（自动展开）
- 自定义变量通过 `context_data` 传入

### 示例模板
```python
{
    "call_type": "inspiration",
    "system_prompt": "你是一位创作指导师...",
    "user_prompt_template": """
    用户需求：{user_input}
    创作类型：{genre}
    
    请生成详细的创作构思...
    """,
    "max_tokens": 2048,
    "temperature": 0.8
}
```

## 会话管理

### 会话生命周期
1. **创建**: 首次调用时自动创建会话
2. **使用**: 后续调用使用 `session_id` 保持连续性
3. **停用**: 可手动停用不再使用的会话

### 上下文隔离
- 每个会话维护独立的上下文
- 不同 `call_type` 的会话自然隔离
- 支持手动创建多个相同类型的会话

### 最佳实践
1. **连续性任务**: 大纲生成 → 章节细纲 → 内容创作
2. **独立任务**: 角色创建、世界观构建使用单独会话
3. **命名规范**: 为重要会话设置有意义的名称

## 成本管理

### 计费方式
- 按实际使用的token数量计费
- 输入和输出token分别计价
- 自动计算每次调用的成本

### 统计功能
- 总调用次数和成功率
- Token使用量统计
- 成本追踪和分析
- 调用类型分布

## 错误处理

### 常见错误
- `400`: 请求参数错误
- `401`: 身份验证失败
- `403`: 权限不足（模板管理需要管理员权限）
- `404`: 会话或模板不存在
- `500`: API调用失败或系统错误

### 错误恢复
- API调用失败会记录错误信息
- 支持查看失败的调用历史
- 可重试失败的调用

## 安全考虑

### 数据隔离
- 严格的用户数据隔离
- 会话和调用记录按用户隔离
- 支持数据导出和清理

### 权限控制
- 普通用户只能管理自己的会话
- 提示词模板管理需要管理员权限
- API密钥安全存储

## 性能优化

### 数据库索引
- 用户ID + 创建时间索引
- 会话ID + 时间索引
- 调用类型 + 时间索引

### 缓存策略
- 提示词模板缓存
- 会话信息缓存
- 统计数据缓存

## 监控和日志

### 审计日志
- 所有API调用都会记录审计日志
- 包含用户ID、操作类型、时间戳等
- 支持按用户和时间范围查询

### 性能监控
- API响应时间监控
- 成功率统计
- 资源使用情况跟踪

## 开发和扩展

### 添加新的调用类型
1. 在 `CallType` 枚举中添加新类型
2. 创建对应的提示词模板
3. 运行数据库迁移
4. 更新前端调用逻辑

### 自定义提示词模板
1. 通过API创建新模板
2. 支持变量替换和动态参数
3. 可设置不同的temperature和max_tokens参数

## 故障排除

### 常见问题
1. **API密钥未配置**: 设置 `DEEPSEEK_API_KEY` 环境变量
2. **模板不存在**: 运行初始化脚本创建默认模板
3. **数据库连接失败**: 检查数据库配置和迁移状态

### 调试工具
- 查看API调用日志
- 检查会话和调用历史
- 使用统计接口分析使用情况

---

**注意**: 请确保正确配置API密钥和数据库，并定期备份重要数据。 

# DeepSeek API 自定义响应格式指南

## 📋 概述

DeepSeek API 现在支持自定义响应格式，允许您控制返回的 JSON 数据结构，以更好地匹配前端需求。

## 🎯 支持的格式类型

### 1. 完整格式 (`full`) - 默认
返回 AI 生成的完整 JSON 内容，包含所有字段。

### 2. 详情格式 (`detail_only`)
只返回 `detail` 部分，格式为 `{detail: {...}}`。

### 3. 自定义格式 (`custom`)
根据配置进行灵活的字段映射和结构转换。

## 📝 使用示例

### 前端调用示例

```typescript
import { callBackendDeepSeek, CallType } from '../api/deepseek';

// 1. 使用完整格式（默认）
const fullResult = await callBackendDeepSeek(
  "生成一个魔法世界的环境设定",
  CallType.WORLDBUILDING
);

// 2. 只返回详情部分
const detailResult = await callBackendDeepSeek(
  "生成一个魔法世界的环境设定",
  CallType.WORLDBUILDING,
  undefined, // promptTemplate
  undefined, // sessionId
  undefined, // sessionName
  { response_format: 'detail_only' }
);

// 3. 自定义格式：字段映射
const mappedResult = await callBackendDeepSeek(
  "生成角色设定",
  CallType.CHARACTER_CREATE,
  undefined,
  undefined,
  undefined,
  {
    response_format: 'custom',
    custom_format_config: {
      field_mapping: {
        'character_name': 'name',
        'character_age': 'age',
        'character_skills': 'abilities'
      }
    }
  }
);

// 4. 自定义格式：嵌套结构
const nestedResult = await callBackendDeepSeek(
  "生成世界观设定",
  CallType.WORLDBUILDING,
  undefined,
  undefined,
  undefined,
  {
    response_format: 'custom',
    custom_format_config: {
      nested_structure: {
        'detail': ['environment', 'society', 'history'],
        'metadata': ['title', 'summary', 'keywords']
      }
    }
  }
);

// 5. 自定义格式：过滤字段
const filteredResult = await callBackendDeepSeek(
  "生成内容",
  CallType.WRITING_ASSIST,
  undefined,
  undefined,
  undefined,
  {
    response_format: 'custom',
    custom_format_config: {
      include_fields: ['title', 'content', 'summary'],
      exclude_fields: ['metadata', 'debug_info']
    }
  }
);
```

### 便捷函数

```typescript
import { callBackendDeepSeekDetailOnly } from '../api/deepseek';

// 直接获取详情格式
const detailOnlyResult = await callBackendDeepSeekDetailOnly(
  "生成魔法系统设定",
  CallType.WORLDBUILDING
);
```

## 🔧 自定义格式配置详解

### `field_mapping`
重新映射字段名称：
```typescript
{
  field_mapping: {
    'original_field': 'new_field_name',
    'character_info': 'profile'
  }
}
```

### `nested_structure`
将多个字段组织到嵌套对象中：
```typescript
{
  nested_structure: {
    'detail': ['environment', 'society', 'rules'],
    'summary': ['title', 'description']
  }
}
```

### `include_fields`
只包含指定字段：
```typescript
{
  include_fields: ['title', 'content', 'keywords']
}
```

### `exclude_fields`
排除指定字段：
```typescript
{
  exclude_fields: ['debug_info', 'internal_data']
}
```

## 📊 响应格式对比

### 原始 AI 响应
```json
{
  "title": "魔法森林",
  "summary": "一个充满魔法的神秘森林",
  "details": {
    "environment": "古老的橡树和发光的蘑菇",
    "creatures": "精灵和独角兽",
    "magic": "自然魔法盛行"
  },
  "features": ["神秘", "美丽", "危险"],
  "keywords": ["魔法", "森林", "自然"]
}
```

### `detail_only` 格式
```json
{
  "detail": {
    "environment": "古老的橡树和发光的蘑菇",
    "creatures": "精灵和独角兽",
    "magic": "自然魔法盛行"
  }
}
```

### `custom` 格式示例
```typescript
// 配置
{
  response_format: 'custom',
  custom_format_config: {
    nested_structure: {
      'detail': ['environment', 'creatures', 'magic'],
      'info': ['title', 'summary']
    }
  }
}

// 结果
{
  "detail": {
    "environment": "古老的橡树和发光的蘑菇",
    "creatures": "精灵和独角兽", 
    "magic": "自然魔法盛行"
  },
  "info": {
    "title": "魔法森林",
    "summary": "一个充满魔法的神秘森林"
  }
}
```

## 🚀 在 Hook 中使用

更新您的世界观生成 Hook：

```typescript
// useAIGeneration.ts
const generateWorldContent = async (type: string, customPrompt: string) => {
  // 使用 detail_only 格式，只获取详情部分
  const result = await callBackendDeepSeek(
    enhancedPrompt,
    CallType.WORLDBUILDING,
    undefined,
    undefined,
    undefined,
    { response_format: 'detail_only' }  // 只返回 {detail: {...}}
  );

  if (result.success && result.data?.parsed_content) {
    // 现在 parsed_content 就是 {detail: {...}} 格式
    return result.data.parsed_content;
  }
};
```

## ⚡ 性能优化建议

1. **使用 `detail_only`** 当您只需要核心内容时
2. **使用 `custom` 字段过滤** 减少不必要的数据传输
3. **合理嵌套结构** 便于前端组件直接使用

## 🔍 调试与日志

后端会记录格式转换的详细日志：
- 原始 JSON 解析结果
- 格式转换配置
- 最终输出结果

检查后端日志以调试自定义格式配置。 

## 🎯 针对您的需求：只返回 `parsed_content: {detail: {...}}`

如果您希望 API 只返回简化的格式，而不包含其他元数据，这里是完整的实现方案：

### 后端调用示例

```python
# 在 API 端点中
from app.schemas.deepseek import DeepSeekCallRequest

request = DeepSeekCallRequest(
    call_type=CallType.WORLDBUILDING,
    user_input="生成一个魔法世界的环境设定",
    response_format="detail_only"  # 关键配置
)

result = await deepseek_service.process_call(user_id, request)
# result.parsed_content 现在是 {detail: {...}} 格式
```

### 前端 Hook 完整示例

```typescript
// useAIGeneration.ts - 针对您的需求优化
const generateWorldContent = async (type: string, customPrompt: string) => {
  // 第一阶段：流式生成
  const streamResult = await callBackendDeepSeekStream(/* ... 流式参数 */);
  
  // 第二阶段：获取结构化的 detail_only 格式
  const structuredResult = await callBackendDeepSeek(
    enhancedPrompt,
    CallType.WORLDBUILDING,
    undefined,
    undefined,
    undefined,
    { response_format: 'detail_only' }  // 🎯 这里！
  );

  if (structuredResult.success && structuredResult.data?.parsed_content) {
    // 现在 parsed_content 就是您想要的 {detail: {...}} 格式
    console.log('简化格式:', structuredResult.data.parsed_content);
    // 输出: {detail: {environment: "...", society: "...", rules: "..."}}
    
    return structuredResult.data.parsed_content;
  }
};
```

### 响应格式对比

**之前的完整格式:**
```json
{
  "call_id": 123,
  "session_id": "abc123",
  "content": "原始AI回复...",
  "parsed_content": {
    "title": "魔法世界",
    "summary": "一个充满魔法的奇幻世界",
    "details": {
      "environment": "古老森林和水晶洞穴",
      "society": "精灵王国和人类联盟", 
      "rules": "元素魔法体系"
    },
    "features": ["魔法", "奇幻", "冒险"],
    "keywords": ["魔法", "精灵", "冒险"]
  },
  "tokens_used": 256,
  "cost": 0.001,
  "success": true
}
```

**现在的 detail_only 格式:**
```json
{
  "call_id": 123,
  "session_id": "abc123", 
  "content": "原始AI回复...",
  "parsed_content": {
    "detail": {
      "environment": "古老森林和水晶洞穴",
      "society": "精灵王国和人类联盟",
      "rules": "元素魔法体系"
    }
  },
  "tokens_used": 256,
  "cost": 0.001,
  "success": true
}
```

### 在组件中使用

```typescript
// WorldSettingsTabs.tsx
const { parsed_content } = result.data;

// 现在可以直接使用 detail 对象
if (parsed_content?.detail) {
  const detailData = parsed_content.detail;
  
  // 渲染为卡片
  <JSONResultDisplay 
    data={detailData}  // 直接传入 detail 对象
    color={currentTab.color}
  />
}
```

这样，您就可以获得更简洁的数据结构，前端处理起来更加方便！ 