# 工具契约定义

> 版本：v2.0
> 更新时间：2026-01-04

## 📋 工具分类概览

| 类别 | 工具数量 | 用途 |
|------|---------|------|
| 本地化章节层 | 7 | 章节文件的CRUD操作 |
| 章节查询层 | 1 | 一站式章节详情查询 |
| 图查询层 | 5 | KuzuDB知识图谱查询 |
| 语义搜索层 | 1 | 向量索引语义搜索 |
| 辅助层 | 2 | 网络搜索、代码执行 |
| 编辑器API层 | 1 | 前端编辑器API调用 |

---

## 🗂️ 本地化章节层 (7个工具)

### get_chapter_tree

**功能**: 获取章节树形结构

**输入参数**: 无

**数据来源**: 
- `{project_path}/chapters/chapter_*.md` (扫描文件名)

**输出格式**:
```python
ToolResult(
    success=True,
    data={
        'volumes': [
            {
                'id': str,
                'title': str,
                'chapters': [
                    {'id': str, 'order': int, 'title': str}
                ]
            }
        ],
        'total_chapters': int
    },
    extractable_values={
        'TOTAL_CHAPTERS': int,
        'LAST_CHAPTER_ORDER': int
    }
)
```

**⚠️ 重要**: 返回的 `extractable_values` 用于后续任务参数占位符解析

---

### get_chapter_content

**功能**: 获取章节完整内容

**输入参数**:
- `chapter_order: int` - 章节序号 (1-based，必需)

**数据来源**: 
- `{project_path}/chapters/chapter_{order:03d}.md`

**输出格式**:
```python
ToolResult(
    success=True,
    data={
        'content': str,
        'title': str,
        'word_count': int
    }
)
```

---

### create_chapter

**功能**: 创建新章节

**输入参数**:
- `title: str` - 章节标题 (必需)
- `content: str` - 章节内容 (可选，默认空)

**⚠️ 高风险操作**: 需要 Human-in-the-Loop 确认

---

### update_chapter_content

**功能**: 更新章节内容

**输入参数**:
- `chapter_order: int` - 章节序号 (必需)
- `content: str` - 新内容 (必需)

**⚠️ 高风险操作**: 需要 Human-in-the-Loop 确认

---

### delete_chapter

**功能**: 删除章节

**输入参数**:
- `chapter_order: int` - 章节序号 (必需)

**⚠️ 高风险操作**: 删除不可恢复，必须 Human-in-the-Loop 确认

---

### move_chapter

**功能**: 移动章节位置

**输入参数**:
- `source_order: int` - 源位置 (必需)
- `target_order: int` - 目标位置 (必需)

---

### generate_chapter_content

**功能**: AI生成章节内容

**输入参数**:
- `chapter_id: str` - 章节ID (必需)
- `prompt: str` - 生成提示 (可选)
- `style: str` - 写作风格 (可选)

---

## 📖 章节查询层 (1个工具)

### get_chapter_detail

**功能**: 一站式获取章节详细信息

**输入参数**:
- `chapter_order: int` - 章节序号 (必需之一)
- `chapter_id: str` - 章节ID (可选)
- `include_content: bool` - 是否包含摘要 (默认 True)
- `include_entities: bool` - 是否包含实体 (默认 True)

**数据来源优先级**:
1. L1索引: `{project_path}/.novelai/l1_index/{chapter_id}.json`
2. 原始文件: `{project_path}/chapters/chapter_{order:03d}.md`

**输出格式**:
```python
ToolResult(
    success=True,
    data={
        'title': str,
        'summary': str,
        'word_count': int,
        'entities': [
            {'name': str, 'type': str, 'description': str}
        ],
        'events': [
            {'name': str, 'description': str, 'entities': {...}}
        ],
        'source': 'l1_index' | 'raw_file'
    }
)
```

**降级处理**:
- L1索引不存在 → 自动触发L1提取 → 返回提取结果
- 提取失败 → 返回原文摘要，`source='raw_file'`

---

## 🔍 图查询层 (5个工具)

### query_entities

**功能**: 查询实体信息

**输入参数**:
- `entity_type: str` - 实体类型 (可选: Person/Location/Item/Organization)
- `entity_name: str` - 实体名称 (可选，模糊匹配)
- `chapter_id: str` - 限定章节ID (可选)
- `limit: int` - 返回数量 (默认 10)

**数据来源**: L1索引优先，KuzuDB图数据库补充

---

### query_relationships

**功能**: 查询人物关系网络

**输入参数**:
- `person_name: str` - 人物名称 (可选)
- `relationship_type: str` - 关系类型 (可选)
- `chapter_order: int` - 限定章节 (可选)
- `limit: int` - 返回数量 (默认 20)

**数据来源**: KuzuDB 图数据库

---

### query_events

**功能**: 查询事件信息

**输入参数**:
- `keyword: str` - 关键词 (可选)
- `participant: str` - 参与者名称 (可选)
- `chapter_order: int` - 限定章节 (可选)
- `limit: int` - 返回数量 (默认 20)

**数据来源**: KuzuDB 图数据库

---

### query_graph_conflicts

**功能**: 查询矛盾/冲突信息

**输入参数**:
- `keyword: str` - 关键词 (可选)
- `chapter_order: int` - 限定章节 (可选)
- `limit: int` - 返回数量 (默认 20)

**数据来源**: KuzuDB 图数据库

---

### query_chapter_l1_data

**功能**: 查询章节级L1图数据

**输入参数**:
- `chapter_order: int` - 章节序号 (必需)
- `data_type: str` - 数据类型 (可选: entities/events/relationships/causality/conflicts/states)

**数据来源**: 
- L1索引 + KuzuDB

---

## 🔎 语义搜索层 (1个工具)

### search_chapters_semantic

**功能**: 语义搜索章节

**输入参数**:
- `query: str` - 搜索查询 (必需)
- `limit: int` - 返回数量 (默认 5)

**数据来源**:
1. 向量索引: `~/.novelai/index/faiss/`
2. 降级: 文本搜索

**输出格式**:
```python
ToolResult(
    success=True,
    data={
        'results': [
            {
                'chapter_id': str,
                'chapter_title': str,
                'chapter_order': int,
                'relevance_score': float,
                'summary': str
            }
        ],
        'source': 'vector_index' | 'text_search'
    }
)
```

---

## 🌐 辅助层 (2个工具)

### web_search

**功能**: 网络搜索

**输入参数**:
- `query: str` - 搜索查询 (必需)
- `limit: int` - 返回数量 (默认 5)

### code_interpreter

**功能**: 执行Python代码

**输入参数**:
- `code: str` - Python代码 (必需)

**⚠️ 安全限制**: 沙箱执行，禁止网络和文件系统访问

---

## 🖥️ 编辑器 API 层 (1个工具)

### editor_api

**功能**: 调用编辑器API

**输入参数**:
- `action: str` - 操作类型 (必需: create_chapter/delete_chapter/update_chapter/create_volume)
- `params: dict` - 操作参数 (根据action不同)

**⚠️ 高风险操作**: 与前端使用相同逻辑

---

## ✅ 通用契约规则

### 所有工具必须

1. ✅ 返回 `ToolResult` 对象
2. ✅ 标明数据来源 (`source` 字段)
3. ✅ 失败时明确说明原因
4. ✅ 记录详细日志
5. ✅ 提供 `extractable_values` (如果后续任务需要)

### 所有工具禁止

1. ❌ 编造数据
2. ❌ 静默失败
3. ❌ 跳过来源验证
4. ❌ 直接访问数据库 (需通过 query 层)

### 高风险工具清单

| 工具 | 风险级别 | 需要确认 |
|------|---------|---------|
| delete_chapter | 🔴 高 | 必须 |
| update_chapter_content | 🟠 中 | 推荐 |
| create_chapter | 🟠 中 | 推荐 |
| editor_api | 🟠 中 | 根据action |
