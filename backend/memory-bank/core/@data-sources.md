# 数据来源规范

## 核心原则

**所有数据都来自本地文件系统，不依赖数据库或网络API**

## 章节数据

### 存储位置
```
{project_path}/chapters/*.md
```

### 文件格式
- **格式**：Markdown
- **命名规范**：`chapter_001.md`, `chapter_002.md`
- **内容结构**：首行为标题（# 标题），后续为正文

### 访问方式
```python
project_path = project_context.get_project_path()
chapter_file = project_path / "chapters" / f"chapter_{order:03d}.md"
```

### 不依赖
- ❌ 数据库
- ❌ work_id
- ❌ 网络API

## L1 索引数据

### 存储位置
```
{project_path}/.novelai/l1_index/{chapter_id}.json
```

### 可选性
- ✅ L1 索引是**可选的**
- ✅ 如果不存在，直接读取原文
- ❌ **绝对不能因为L1不存在就编造数据**

## 向量索引

### 存储位置
```
~/.novelai/index/faiss/
```

### 可选性
- ✅ 向量索引是**可选的**
- ✅ 如果不存在，降级为文本搜索

## 任务规划文档 🆕

### 存储位置
```
{project_path}/.novelai/task/{session_id}_{timestamp}.md
```

### 文件格式
- **格式**：Markdown
- **命名规范**：`{session_id}_{YYYYMMDD}_{HHMMSS}.md`
- **内容结构**：任务规划模板（见 @task-planning.md）

### 用途
- Agent 回溯历史任务
- 用户查看执行记录
- 调试和分析

### 访问方式
```python
project_path = project_context.get_project_path()
task_dir = project_path / ".novelai" / "task"
```

## 重要规则

### ✅ 必须遵守
1. 所有返回的数据必须标明来源（`source` 字段）
2. 文件不存在时返回明确错误
3. **绝对不编造数据**

### ❌ 绝对禁止
1. 禁止编造数据
2. 禁止假设数据库
3. 禁止网络请求
