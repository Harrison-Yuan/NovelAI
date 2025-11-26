# 小说导入服务 - 架构设计文档

## 📋 概述

基于业界最佳实践重新设计的TXT小说导入系统，采用**三阶段异步流水线**架构，确保快速响应、资源隔离和状态透明。

## 🏗️ 架构设计

### 核心原则

1. **快速响应** - 文件上传后立即返回，不阻塞前端UI
2. **任务解耦** - 上传、解析、入库完全分离，互不影响
3. **状态透明** - 实时进度反馈，用户随时可查询
4. **错误恢复** - 支持失败重试，易于调试
5. **资源隔离** - 每个任务独立的数据库会话，避免竞态

### 三阶段流水线

```
┌─────────────────────────────────────────────────────────────┐
│                     阶段1: 文件上传 (同步)                    │
│  - 接收文件内容                                               │
│  - 保存到临时目录                                             │
│  - 创建任务记录                                               │
│  - 立即返回 task_id                     ⏱️ <1秒              │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    阶段2: 章节解析 (异步)                     │
│  - 检测文件编码                                               │
│  - 智能识别章节结构                                           │
│  - 拆分卷和章节                                               │
│  - 生成结构化数据                       ⏱️ 5-30秒            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    阶段3: 数据入库 (异步)                     │
│  - 创建作品记录                                               │
│  - 批量创建卷和章节                                           │
│  - 提交事务                                                   │
│  - 清理临时文件                         ⏱️ 10-60秒           │
└─────────────────────────────────────────────────────────────┘
```

## 📦 模块划分

### 1. `import_task_manager.py` - 任务管理器

**职责**：
- 管理导入任务的生命周期
- 协调三个阶段的执行
- 维护任务状态和进度

**核心类**：
- `ImportTask` - 任务数据模型
- `ImportTaskManager` - 任务管理器（单例）
- `ImportStage` - 任务阶段枚举

**关键方法**：
```python
# 阶段1: 创建上传任务
task_id = await import_task_manager.create_upload_task(
    user_id=user_id,
    filename=filename,
    file_content=content
)

# 阶段2+3: 执行完整流水线
await import_task_manager.execute_full_pipeline(
    task_id=task_id,
    work_name=work_name,
    options=options,
    parser_func=NovelParser.parse_txt_file,
    importer_func=NovelImporter.import_to_database
)

# 查询任务状态
task = import_task_manager.get_task(task_id)
```

### 2. `novel_parser.py` - 小说解析器

**职责**：
- 将TXT文件解析为结构化数据
- **智能编码检测和转换**
- **不涉及任何数据库操作**
- 纯函数式设计，易于测试

**编码支持**：
- ✅ UTF-8 (with/without BOM)
- ✅ GBK / GB2312 / GB18030 (简体中文)
- ✅ Big5 / Big5-HKSCS (繁体中文)
- ✅ UTF-16 (LE/BE)
- ✅ 自动检测（使用 chardet，如果可用）
- ✅ 中文字符验证
- ✅ 降级处理（忽略错误字符）

**输入**：
- `content: bytes` - 文件内容
- `work_name: str` - 作品名称
- `options: Dict` - 解析选项

**输出**：
```python
{
    "work_name": "作品名",
    "volumes": [
        {
            "title": "第一卷",
            "chapters": [
                {"title": "第一章", "content": "..."},
                {"title": "第二章", "content": "..."}
            ]
        }
    ],
    "total_chapters": 100,
    "total_words": 500000
}
```

### 3. `novel_importer.py` - 数据导入器

**职责**：
- 将解析后的结构化数据导入数据库
- 管理事务和错误回滚
- 独立的数据库会话

**输入**：
- `db: Session` - 独立的数据库会话
- `user_id: int` - 用户ID
- `parsed_data: Dict` - 解析结果

**输出**：
- `work_id: int` - 创建的作品ID

### 4. `novel_project_importer.py` - 原有导入器

**状态**：保留用于兼容性
- 章节拆分逻辑被 `NovelParser` 复用
- 逐步迁移到新架构

## 🔌 API 接口

### POST `/api/import/import-file`

上传TXT文件并启动导入任务

**请求**：
```typescript
FormData {
  file: File,
  work_name: string,
  options: string  // JSON字符串
}
```

**响应**：
```json
{
  "success": true,
  "message": "文件上传成功，后台正在处理",
  "data": {
    "task_id": "uuid-string"
  }
}
```

### GET `/api/import/task/{task_id}`

查询任务状态和进度

**响应**：
```json
{
  "success": true,
  "data": {
    "task_id": "uuid",
    "stage": "parsing",  // uploading/uploaded/parsing/parsed/importing/completed/failed
    "progress": 45,      // 0-100
    "message": "正在解析章节...",
    "work_id": null,     // 完成后返回
    "error": null,       // 失败时返回错误信息
    "created_at": "2024-01-01T00:00:00",
    "uploaded_at": "2024-01-01T00:00:01",
    "parsed_at": null,
    "completed_at": null
  }
}
```

## 🎯 进度映射

| 阶段 | 进度范围 | 说明 |
|------|---------|------|
| 上传中 | 0-10% | 接收和保存文件 |
| 已上传 | 10% | 文件保存成功 |
| 解析中 | 20-70% | 智能章节拆分 |
| 已解析 | 70% | 章节解析完成 |
| 入库中 | 75-95% | 创建作品、卷、章节 |
| 完成 | 100% | 导入成功 |

## 🔄 前端集成

### 1. 上传文件

```typescript
const response = await novelImportApi.importFile(file, workName, options)
const { task_id } = response.data

// 立即停止加载状态
setLoading(false)
```

### 2. 轮询进度

```typescript
const pollProgress = async (taskId: string) => {
  const interval = setInterval(async () => {
    const response = await api.get(`/api/import/task/${taskId}`)
    const task = response.data
    
    // 更新进度UI
    setProgress(task.progress)
    setMessage(task.message)
    
    // 检查完成状态
    if (task.stage === 'completed') {
      clearInterval(interval)
      onSuccess(task.work_id)
    } else if (task.stage === 'failed') {
      clearInterval(interval)
      onError(task.error)
    }
  }, 1000)  // 每秒查询一次
}
```

### 3. SSE 实时推送（可选）

```typescript
const eventSource = new EventSource(`/api/import/task/${taskId}/stream`)

eventSource.onmessage = (event) => {
  const task = JSON.parse(event.data)
  setProgress(task.progress)
  setMessage(task.message)
  
  if (task.stage === 'completed' || task.stage === 'failed') {
    eventSource.close()
  }
}
```

## ✅ 优势对比

### 旧架构问题

❌ 上传后前端长时间无响应  
❌ 数据库会话生命周期不清晰  
❌ 解析和入库耦合，难以调试  
❌ 日志过多，淹没关键信息  
❌ 无法查询历史任务  

### 新架构优势

✅ 上传后立即返回（<1秒）  
✅ 每个任务独立的数据库会话  
✅ 解析和入库完全解耦  
✅ 日志分级，关键信息清晰  
✅ 任务状态持久化，可查询  
✅ 支持失败重试和断点续传  

## 🧪 测试建议

### 单元测试

```python
# 测试解析器
async def test_parser():
    content = b"第一章\n内容..."
    result = await NovelParser.parse_txt_file(content, "测试", {})
    assert result["total_chapters"] == 1

# 测试导入器
async def test_importer():
    parsed_data = {"work_name": "测试", "volumes": [...]}
    work_id = await NovelImporter.import_to_database(db, user_id, parsed_data)
    assert work_id > 0
```

### 集成测试

```python
# 测试完整流程
async def test_full_pipeline():
    # 1. 上传
    task_id = await import_task_manager.create_upload_task(...)
    
    # 2. 执行流水线
    await import_task_manager.execute_full_pipeline(...)
    
    # 3. 验证结果
    task = import_task_manager.get_task(task_id)
    assert task.stage == ImportStage.COMPLETED
    assert task.work_id is not None
```

## 📝 迁移指南

### 从旧架构迁移

1. **前端改动最小**：只需修改进度查询API路径
2. **后端兼容**：保留旧的 `_import_file_background` 函数
3. **逐步迁移**：新功能使用新架构，旧功能保持不变

### 未来扩展

- [ ] 支持更多文件格式（EPUB、DOCX）
- [ ] 批量导入多个文件
- [ ] 导入任务队列和优先级
- [ ] 导入历史记录和统计
- [ ] 失败任务自动重试
- [ ] 导入模板和预设

## 🔧 配置选项

```python
# 在 settings.py 中配置
IMPORT_TEMP_DIR = "/tmp/novel_imports"  # 临时文件目录
IMPORT_MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
IMPORT_TASK_RETENTION = 7 * 24 * 3600  # 任务保留7天
IMPORT_PROGRESS_INTERVAL = 1.0  # 进度更新间隔（秒）
```

## 📚 参考资料

- [Celery 异步任务最佳实践](https://docs.celeryproject.org/)
- [FastAPI 后台任务](https://fastapi.tiangolo.com/tutorial/background-tasks/)
- [SQLAlchemy 会话管理](https://docs.sqlalchemy.org/en/14/orm/session_basics.html)
