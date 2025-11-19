# Code Interpreter 工具使用指南

## 快速开始

1. 获取 E2B API Key：https://e2b.dev/dashboard
2. 配置环境变量：`echo "E2B_API_KEY=your-key" >> .env`
3. 测试工具：`uv run python test_code_interpreter.py`
4. 启动服务：`./start-dev.sh`

## 概述

Code Interpreter 是一个强大的工具，允许 AI Agent 在安全的沙箱环境中执行 Python 代码，用于处理小说创作场景中的复杂数据操作。

## 核心特性

- ✅ **安全隔离**：使用 E2B Sandbox，完全隔离的云端执行环境
- ✅ **自动注入**：自动注入小说相关的数据访问函数
- ✅ **Token 节省**：避免将大量数据传给 LLM，只返回处理结果
- ✅ **灵活处理**：支持复杂的数据统计、过滤、分析等操作

## 适用场景

### ✅ 推荐使用场景

1. **复杂数据统计**
   ```python
   # 用户："统计每个卷的平均字数，找出字数最少的3章"
   volumes = get_volumes()
   for vol in volumes:
       chapters = get_chapters(vol['id'])
       avg = sum(c['word_count'] for c in chapters) / len(chapters)
       print(f"{vol['title']}: 平均 {avg:.0f} 字")
   
   all_chapters = get_chapters()
   shortest = sorted(all_chapters, key=lambda c: c['word_count'])[:3]
   print(f"最短章节: {[c['title'] for c in shortest]}")
   ```

2. **数据过滤和排序**
   ```python
   # 用户："找出所有超过5000字的章节"
   chapters = get_chapters()
   long_chapters = [c for c in chapters if c['word_count'] > 5000]
   print(f"超过5000字的章节: {len(long_chapters)}个")
   for ch in long_chapters:
       print(f"- {ch['title']}: {ch['word_count']}字")
   ```

3. **批量数据处理**
   ```python
   # 用户："计算每个卷的完成度（有内容的章节占比）"
   volumes = get_volumes()
   for vol in volumes:
       chapters = get_chapters(vol['id'])
       completed = sum(1 for c in chapters if c['has_content'])
       rate = completed / len(chapters) * 100 if chapters else 0
       print(f"{vol['title']}: {completed}/{len(chapters)} ({rate:.1f}%)")
   ```

4. **数据分析**
   ```python
   # 用户："分析章节字数的分布情况"
   chapters = get_chapters()
   word_counts = [c['word_count'] for c in chapters]
   
   import statistics
   print(f"总章节数: {len(chapters)}")
   print(f"平均字数: {statistics.mean(word_counts):.0f}")
   print(f"中位数: {statistics.median(word_counts):.0f}")
   print(f"标准差: {statistics.stdev(word_counts):.0f}")
   print(f"最小值: {min(word_counts)}")
   print(f"最大值: {max(word_counts)}")
   ```

### ❌ 不推荐使用场景

1. **简单 CRUD 操作**
   ```python
   # ❌ 不要用 Code Interpreter
   # 用户："创建一个新章节"
   
   # ✅ 应该用专门的工具
   create_chapter_tool(work_id, volume_id, title)
   ```

2. **内容生成**
   ```python
   # ❌ 不要用 Code Interpreter
   # 用户："续写当前章节"
   
   # ✅ 应该用生成工具
   generate_content_tool(work_id, instruction)
   ```

3. **需要复杂业务逻辑的操作**
   ```python
   # ❌ 不要用 Code Interpreter
   # 用户："发布作品"
   
   # ✅ 应该用专门的 API
   ```

## 可用函数

在沙箱中，以下函数会被自动注入：

### 1. `get_work_info()` → dict

获取作品基本信息

```python
work = get_work_info()
print(work)
# 输出: {'id': 'work_123', 'title': '我的小说', 'genre': '玄幻'}
```

### 2. `get_volumes()` → list

获取所有卷信息

```python
volumes = get_volumes()
for vol in volumes:
    print(f"{vol['title']} (order: {vol['order']})")
# 输出:
# 第一卷 起源 (order: 1)
# 第二卷 崛起 (order: 2)
```

### 3. `get_chapters(volume_id=None)` → list

获取章节信息（可选择指定卷）

```python
# 获取所有章节
all_chapters = get_chapters()

# 获取指定卷的章节
vol1_chapters = get_chapters(volume_id=1)

# 章节数据结构
for ch in all_chapters:
    print(f"{ch['title']}: {ch['word_count']}字")
```

**章节数据结构**：
```python
{
    'id': 123,
    'title': '第一章 开端',
    'volume_id': 1,
    'order': 1,
    'word_count': 3000,
    'has_content': True
}
```

### 4. `get_statistics()` → dict

获取作品统计信息

```python
stats = get_statistics()
print(stats)
# 输出:
# {
#     'total_chapters': 50,
#     'total_words': 150000,
#     'avg_words_per_chapter': 3000
# }
```

## 使用示例

### 示例 1：统计分析

**用户请求**："帮我分析一下各卷的写作进度"

**Agent 调用**：
```json
{
  "tool": "code_interpreter",
  "args": {
    "code": "volumes = get_volumes()\nfor vol in volumes:\n    chapters = get_chapters(vol['id'])\n    completed = sum(1 for c in chapters if c['has_content'])\n    total_words = sum(c['word_count'] for c in chapters)\n    print(f\"{vol['title']}:\")\n    print(f\"  章节: {completed}/{len(chapters)}\")\n    print(f\"  字数: {total_words}\")\n    print()"
  }
}
```

**输出**：
```
第一卷 起源:
  章节: 10/10
  字数: 30000

第二卷 崛起:
  章节: 5/10
  字数: 15000
```

### 示例 2：数据过滤

**用户请求**："找出所有还没写内容的章节"

**Agent 调用**：
```json
{
  "tool": "code_interpreter",
  "args": {
    "code": "chapters = get_chapters()\nempty = [c for c in chapters if not c['has_content']]\nprint(f'未完成章节: {len(empty)}个')\nfor ch in empty:\n    print(f\"- {ch['title']} (卷{ch['volume_id']})\")"
  }
}
```

**输出**：
```
未完成章节: 5个
- 第六章 试炼 (卷1)
- 第七章 突破 (卷2)
- 第八章 对决 (卷2)
```

### 示例 3：复杂计算

**用户请求**："计算每个卷的平均章节长度，并找出最长和最短的章节"

**Agent 调用**：
```json
{
  "tool": "code_interpreter",
  "args": {
    "code": "import statistics\n\nvolumes = get_volumes()\nfor vol in volumes:\n    chapters = get_chapters(vol['id'])\n    if chapters:\n        words = [c['word_count'] for c in chapters]\n        avg = statistics.mean(words)\n        print(f\"{vol['title']}: 平均 {avg:.0f} 字\")\n\nall_chapters = get_chapters()\nlongest = max(all_chapters, key=lambda c: c['word_count'])\nshortest = min(all_chapters, key=lambda c: c['word_count'])\n\nprint(f\"\\n最长章节: {longest['title']} ({longest['word_count']}字)\")\nprint(f\"最短章节: {shortest['title']} ({shortest['word_count']}字)\")"
  }
}
```

## 安全限制

为了保护用户数据和系统安全，Code Interpreter 有以下限制：

1. **只读访问**：只能读取数据，不能修改数据库
2. **无网络访问**：沙箱内无法访问外部网络
3. **资源限制**：执行时间和内存有限制
4. **不返回完整内容**：章节内容不会完整返回，避免数据过大

## 配置

### 1. 获取 E2B API Key

1. 访问 https://e2b.dev/docs
2. 注册账号
3. 获取 API Key

### 2. 配置环境变量

在 `.env` 文件中添加：

```bash
E2B_API_KEY=your-e2b-api-key
```

### 3. 免费额度

E2B 提供免费额度：
- 100,000 秒/月（约 27 小时）
- 足够开发和测试使用

## 成本估算

### Token 节省示例

**场景**：统计所有章节字数

**不用 Code Interpreter**：
```
获取所有章节数据 → 50K tokens
LLM 分析数据 → 10K tokens
总计：60K tokens × $0.03/1K = $1.8
```

**用 Code Interpreter**：
```
生成代码 → 200 tokens
执行代码 → $0.0003 × 0.2秒 = $0.00006
返回结果 → 50 tokens
总计：250 tokens × $0.03/1K + $0.00006 = $0.0076
节省：$1.8 - $0.0076 = $1.79 (节省 99.6%)
```

## 故障排查

### 问题 1：E2B_API_KEY not found

**原因**：环境变量未配置

**解决**：
```bash
# 检查 .env 文件
cat .env | grep E2B_API_KEY

# 如果没有，添加
echo "E2B_API_KEY=your-api-key" >> .env

# 重启服务
```

### 问题 2：Code execution failed

**原因**：代码语法错误或运行时错误

**解决**：
- 检查代码语法
- 确保使用了正确的函数名
- 查看错误信息中的详细堆栈

### 问题 3：Sandbox timeout

**原因**：代码执行时间过长

**解决**：
- 优化代码逻辑
- 减少数据处理量
- 使用更高效的算法

## 最佳实践

1. **优先使用专门工具**
   - Code Interpreter 是兜底方案
   - 简单操作用专门的工具更快

2. **打印清晰的输出**
   ```python
   # ✅ 好的输出
   print(f"总章节: {total}")
   print(f"平均字数: {avg:.0f}")
   
   # ❌ 不好的输出
   print(total, avg)
   ```

3. **处理空数据**
   ```python
   # ✅ 处理空列表
   chapters = get_chapters()
   if chapters:
       avg = sum(c['word_count'] for c in chapters) / len(chapters)
   else:
       avg = 0
   ```

4. **使用标准库**
   ```python
   # 可用的标准库
   import statistics
   import json
   import math
   import datetime
   ```

## 监控和日志

工具执行会记录以下日志：

```
INFO: Executing code in sandbox: work_id=work_123, user_id=1
DEBUG: Code to execute:
chapters = get_chapters()
print(len(chapters))
INFO: Code executed successfully. Output length: 2
```

## 总结

Code Interpreter 是一个强大的工具，适合处理复杂的数据分析和统计任务。合理使用可以：

- ✅ 大幅减少 Token 消耗
- ✅ 提高数据处理灵活性
- ✅ 保持系统安全性

但要注意：
- ⚠️ 不要用于简单操作
- ⚠️ 不要用于内容生成
- ⚠️ 注意成本控制
