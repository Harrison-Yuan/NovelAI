# 数据来源规范

> 版本：v2.0
> 更新时间：2026-02-25

## 核心原则

**项目数据来自本地文件系统，系统数据使用 SQLite**

## 章节数据（本地文件）

### 存储位置
```
{project_path}/chapters/*.md
```

### 文件格式
- **格式**：Markdown
- **命名规范**：`chapter_00001.md`, `chapter_00002.md` (5位数字)
- **内容结构**：首行为标题（# 标题），后续为正文

### 访问方式
```python
from app.services.project.project_context import project_context

project_path = project_context.get_project_path()
chapter_file = project_path / "chapters" / f"chapter_{order:05d}.md"
```

### 元数据
- **work_id**: 从 `.novelai/project.json` 读取
- **章节映射**: `.novelai/chapter_registry.json`

## L1 索引数据（本地 JSON）

### 存储位置
```
{project_path}/.novelai/indexes/l1_index/chapter_*.json
```

### 数据结构
```json
{
  "metadata": {"chapter_id": "chapter_00201", "chapter_order": 201},
  "tree_data": {
    "summary": {"plot_flow": "..."},
    "events": [...],
    "characters": [...],
    "relationships": [...]
  },
  "open_loops": [...],
  "conflicts": [...]
}
```

### 可选性
- ✅ L1 索引是**可选的**
- ✅ 如果不存在，直接读取原文
- ❌ **绝对不能因为 L1 不存在就编造数据**

### 访问方式
```python
from app.services.summary.novel_context_service import NovelContextService

service = NovelContextService(project_path)
chapters = await service.get_recent_chapters(n=5)
```

## Ln 索引数据（本地 JSON）

### 存储位置
```
{project_path}/.novelai/indexes/ln_index/L2/*.json  # 剧情弧
{project_path}/.novelai/indexes/ln_index/L3/*.json  # 篇章
{project_path}/.novelai/indexes/ln_index/L4/*.json  # 全局
```

### 访问方式
```python
service = NovelContextService(project_path)
arcs = await service.get_arc_summaries(limit=10)
```

## 向量索引（LanceDB）

### 存储位置
```
{project_path}/.novelai/indexes/ln_vector/
```

### 可选性
- ✅ 向量索引是**可选的**
- ✅ 如果不存在，降级为文本搜索

## SQLite 数据库（系统级）

### 用途
- **Checkpoint**: Agent 状态持久化
  - 位置: `{project_path}/.novelai/agent/checkpoints.db`
- **用户认证**: 用户登录信息（如果启用）
  - 位置: 全局配置

### 不用于
- ❌ 章节内容存储
- ❌ 索引数据存储
- ❌ 项目元数据存储

## 会话历史（事件流，唯一事实源）

### 存储位置
```
{project_path}/.novelai/agent/events/{session_id}.jsonl
```

会话事件流是 append-only 的唯一事实源（对齐 dsh「模型可见即已记录」）：
- 对话消息（user/message、assistant/message）由 ws_agent → project_context 写入
- LLM 请求/响应（llm/request、llm/response）由 LLM 客户端层写入
- 工具调用/结果（tool/call、tool/result）由工具注册表写入
- 轮次生命周期（turn/start、turn/end）、会话标题（session/title）
- 派生视图：conversation / trajectory / token_stats / session_meta 全部从事件流计算

### 访问方式
```python
history = project_context.get_chat_history(session_id)
project_context.save_chat_message(session_id, message)
```

### 兼容
- 旧格式 `sessions/{session_id}.json` 仅作为历史数据回退读取，新数据一律写事件流
- `save_chat_history_full` 已废弃（事件流不支持覆盖）

## 重要规则

### ✅ 必须遵守
1. 所有返回的数据必须标明来源（`source` 字段）
2. 文件不存在时返回明确错误
3. **绝对不编造数据**
4. 使用 `project_context` 获取项目路径和 work_id

### ❌ 绝对禁止
1. 禁止编造数据
2. 禁止硬编码项目路径
3. 禁止跨项目访问
4. 禁止网络请求（除 LLM API）
