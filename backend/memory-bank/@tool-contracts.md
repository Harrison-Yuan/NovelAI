# 工具契约定义

## get_chapter_detail

### 功能
获取章节的详细信息，包括标题、摘要、角色、事件等

### 输入参数
- `chapter_order: int` - 章节序号（1-based，必需之一）
- `chapter_id: str` - 章节ID（可选）
- `include_content: bool` - 是否包含内容摘要（默认 True）
- `include_entities: bool` - 是否包含实体信息（默认 True）

### 数据来源
1. **主要**：`{project_path}/chapters/chapter_{order:03d}.md`
2. **辅助**：`{project_path}/.novelai/l1_index/{chapter_id}.json`

### 输出格式
```python
ToolResult(
    success=True,
    data={
        'title': str,           # 章节标题
        'summary': str,         # 详细摘要
        'source': str,          # 数据来源：'l1_index' 或 'raw_file'
        'word_count': int,      # 字数
        'entities': [...],      # 实体列表（如果include_entities=True）
        'events': [...]         # 事件列表
    }
)
```

### 失败处理
- 文件不存在 → `success=False, error="章节文件不存在"`
- L1不存在 → 返回原文摘要，`source='raw_file'`
- **绝对不编造数据**

### 不依赖
- 数据库
- work_id
- 网络API

---

## search_chapters_semantic

### 功能
基于语义搜索章节

### 输入参数
- `query: str` - 搜索查询
- `limit: int` - 返回数量限制（默认 5）

### 数据来源
1. **主要**：`~/.novelai/index/faiss/` (向量索引)
2. **降级**：文本搜索

### 输出格式
```python
ToolResult(
    success=True,
    data={
        'results': [
            {
                'chapter_id': str,
                'chapter_title': str,
                'relevance_score': float,
                'summary': str
            }
        ],
        'source': 'vector_index' or 'text_search'
    }
)
```

### 失败处理
- 向量索引不存在 → 降级为文本搜索
- 查询失败 → `success=False, error="搜索失败"`
- **不编造搜索结果**

---

## 通用契约规则

### 所有工具必须
1. ✅ 返回 `ToolResult` 对象
2. ✅ 标明数据来源（`source` 字段）
3. ✅ 失败时明确说明原因
4. ✅ 记录详细日志

### 所有工具禁止
1. ❌ 编造数据
2. ❌ 假设数据库
3. ❌ 网络请求
4. ❌ 修改用户数据
