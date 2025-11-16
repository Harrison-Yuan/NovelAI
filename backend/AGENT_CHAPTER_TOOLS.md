# Agent 章节管理工具使用指南

## 概述

为 Agent 添加了 5 个新工具，使其能够读取、创建和编辑章节内容。

## 工具列表

### 1. get_current_chapter - 获取当前章节

**功能**：读取当前正在编辑的章节内容

**参数**：
- `work_id` (string, 必需): 作品ID
- `chapter_id` (integer, 可选): 章节ID，如果不提供则返回最新章节

**返回**：
```json
{
  "success": true,
  "data": {
    "chapter_id": 123,
    "title": "第一章 开端",
    "content": "章节内容...",
    "word_count": 1500,
    "volume_id": 5,
    "volume_title": "第一卷",
    "order": 1,
    "created_at": "2024-01-01T12:00:00",
    "updated_at": "2024-01-02T15:30:00"
  },
  "message": "成功获取章节《第一章 开端》，共 1500 字"
}
```

**使用场景**：
- 用户询问"当前章节写了什么内容？"
- Agent 需要了解当前章节内容来提供建议
- 分析当前章节的写作风格

### 2. create_volume - 创建卷

**功能**：创建一个新的卷

**参数**：
- `work_id` (string, 必需): 作品ID
- `title` (string, 必需): 卷标题

**返回**：
```json
{
  "success": true,
  "data": {
    "volume_id": 10,
    "title": "第二卷 崛起",
    "order": 2,
    "created_at": "2024-01-03T10:00:00"
  },
  "message": "成功创建卷《第二卷 崛起》"
}
```

**使用场景**：
- 用户说"创建一个新卷叫'第二卷 崛起'"
- 生成大纲时需要创建多个卷

### 3. create_chapter - 创建章节

**功能**：在指定卷下创建一个新章节

**参数**：
- `work_id` (string, 必需): 作品ID
- `volume_id` (integer, 必需): 卷ID
- `title` (string, 必需): 章节标题
- `content` (string, 可选): 章节内容

**返回**：
```json
{
  "success": true,
  "data": {
    "chapter_id": 45,
    "title": "第五章 转折",
    "volume_id": 10,
    "volume_title": "第二卷 崛起",
    "content": "章节内容...",
    "word_count": 2000,
    "order": 5,
    "created_at": "2024-01-03T11:00:00"
  },
  "message": "成功在《第二卷 崛起》下创建章节《第五章 转折》"
}
```

**使用场景**：
- 用户说"在第二卷下创建一个新章节"
- Agent 根据大纲创建章节

### 4. create_volumes_and_chapters - 批量创建卷和章节

**功能**：批量创建多个卷和章节（用于大纲生成）

**参数**：
- `work_id` (string, 必需): 作品ID
- `volumes` (array, 必需): 卷和章节列表

**volumes 格式**：
```json
[
  {
    "title": "第一卷 起源",
    "chapters": [
      {
        "title": "第一章 觉醒",
        "content": "章节内容..."
      },
      {
        "title": "第二章 修炼",
        "content": "章节内容..."
      }
    ]
  },
  {
    "title": "第二卷 崛起",
    "chapters": [
      {
        "title": "第三章 突破",
        "content": "章节内容..."
      }
    ]
  }
]
```

**返回**：
```json
{
  "success": true,
  "data": {
    "volumes": [
      {"volume_id": 1, "title": "第一卷 起源", "order": 1},
      {"volume_id": 2, "title": "第二卷 崛起", "order": 2}
    ],
    "chapters": [
      {"chapter_id": 1, "title": "第一章 觉醒", "volume_id": 1, ...},
      {"chapter_id": 2, "title": "第二章 修炼", "volume_id": 1, ...},
      {"chapter_id": 3, "title": "第三章 突破", "volume_id": 2, ...}
    ],
    "total_volumes": 2,
    "total_chapters": 3
  },
  "message": "成功创建 2 个卷和 3 个章节"
}
```

**使用场景**：
- 用户说"根据这个大纲创建卷和章节"
- Agent 生成完整的小说结构
- 批量导入章节

### 5. update_chapter_content - 更新章节内容

**功能**：更新章节内容（替换或追加）

**参数**：
- `work_id` (string, 必需): 作品ID
- `chapter_id` (integer, 必需): 章节ID
- `content` (string, 必需): 新内容
- `mode` (string, 可选): 更新模式
  - `"replace"` (默认): 替换整个章节内容
  - `"append"`: 追加到章节末尾

**返回**：
```json
{
  "success": true,
  "data": {
    "chapter_id": 45,
    "title": "第五章 转折",
    "content": "更新后的内容...",
    "word_count": 3000,
    "mode": "replace",
    "old_word_count": 2000,
    "new_word_count": 3000
  },
  "message": "成功更新章节《第五章 转折》内容，字数: 2000 → 3000",
  "metadata": {
    "action": "update_chapter_content",
    "edit_operation": {
      "type": "replace",
      "chapter_id": 45,
      "old_content": "原内容...",
      "new_content": "新内容...",
      "confidence": 1.0
    }
  }
}
```

**使用场景**：
- 用户说"把这段内容写到当前章节"
- Agent 生成内容并更新到章节
- 追加新段落到章节末尾

## 使用示例

### 示例 1: 读取当前章节

**用户**: "当前章节写了什么？"

**Agent 调用**:
```json
{
  "tool_name": "get_current_chapter",
  "tool_args": {
    "work_id": "work_123"
  }
}
```

### 示例 2: 创建新卷和章节

**用户**: "创建第二卷，标题是'崛起之路'，并在下面创建第一章"

**Agent 调用**:
```json
// 步骤 1: 创建卷
{
  "tool_name": "create_volume",
  "tool_args": {
    "work_id": "work_123",
    "title": "第二卷 崛起之路"
  }
}

// 步骤 2: 创建章节（使用返回的 volume_id）
{
  "tool_name": "create_chapter",
  "tool_args": {
    "work_id": "work_123",
    "volume_id": 10,
    "title": "第一章 新的开始"
  }
}
```

### 示例 3: 根据大纲批量创建

**用户**: "根据这个大纲创建章节结构：第一卷包含3章，第二卷包含2章"

**Agent 调用**:
```json
{
  "tool_name": "create_volumes_and_chapters",
  "tool_args": {
    "work_id": "work_123",
    "volumes": [
      {
        "title": "第一卷 起源",
        "chapters": [
          {"title": "第一章 觉醒"},
          {"title": "第二章 修炼"},
          {"title": "第三章 突破"}
        ]
      },
      {
        "title": "第二卷 崛起",
        "chapters": [
          {"title": "第四章 挑战"},
          {"title": "第五章 胜利"}
        ]
      }
    ]
  }
}
```

### 示例 4: 生成并写入内容

**用户**: "帮我续写当前章节，添加一段主角遇到危险的情节"

**Agent 调用**:
```json
// 步骤 1: 获取当前章节
{
  "tool_name": "get_current_chapter",
  "tool_args": {
    "work_id": "work_123"
  }
}

// 步骤 2: 生成内容（使用 generate_content_tool）
{
  "tool_name": "generate_content",
  "tool_args": {
    "work_id": "work_123",
    "instruction": "生成一段主角遇到危险的情节",
    "context": "当前章节内容..."
  }
}

// 步骤 3: 追加到章节
{
  "tool_name": "update_chapter_content",
  "tool_args": {
    "work_id": "work_123",
    "chapter_id": 45,
    "content": "生成的新内容...",
    "mode": "append"
  }
}
```

### 示例 5: 替换章节内容

**用户**: "把当前章节的内容全部替换成这段新内容"

**Agent 调用**:
```json
{
  "tool_name": "update_chapter_content",
  "tool_args": {
    "work_id": "work_123",
    "chapter_id": 45,
    "content": "新的完整内容...",
    "mode": "replace"
  }
}
```

## 权限和安全

所有工具都包含以下安全检查：

1. **用户隔离**: 只能访问当前用户的数据
2. **所有权验证**: 验证作品、卷、章节的所有权
3. **数据库事务**: 失败时自动回滚
4. **错误处理**: 详细的错误信息和日志

## 前端集成

这些工具的执行结果会通过 WebSocket 返回给前端，前端需要监听以下事件：

### 1. tool_call 事件
```typescript
{
  type: "tool_call",
  content: {
    tool: "create_chapter",
    parameters: {...},
    status: "running"
  }
}
```

### 2. tool_result 事件
```typescript
{
  type: "tool_result",
  content: {
    tool: "create_chapter",
    success: true,
    data: {...},
    message: "成功创建章节"
  }
}
```

### 3. edit 事件（用于编辑器操作）
```typescript
{
  type: "edit",
  content: {
    action: "update_chapter_content",
    edit_operation: {
      type: "replace",
      chapter_id: 45,
      new_content: "...",
      confidence: 1.0
    }
  }
}
```

## 前端处理建议

当收到工具执行结果时，前端应该：

1. **创建卷/章节**: 刷新左侧章节列表
2. **更新章节内容**: 如果是当前章节，更新编辑器内容
3. **批量创建**: 显示进度提示，完成后刷新列表
4. **错误处理**: 显示友好的错误提示

## 注意事项

1. **work_id 自动注入**: 如果工具参数中没有 `work_id`，会自动从 context 中获取
2. **user_id 自动注入**: 会自动从 context 中获取当前用户ID
3. **db 和 user 对象**: 在工具执行时会自动注入数据库会话和用户对象
4. **异步执行**: 所有工具都是异步的，使用 `async/await`
5. **LangSmith 追踪**: 所有工具调用都会被 LangSmith 追踪

## 测试

可以使用以下方式测试工具：

```python
# 在 test_agent_api.py 中
test_message = {
    "type": "message",
    "content": "创建一个新卷叫'第二卷'，并在下面创建第一章",
    "context": {
        "work_id": "work_123",
        "current_chapter": 1
    }
}
```

Agent 会自动规划并执行相应的工具调用。
