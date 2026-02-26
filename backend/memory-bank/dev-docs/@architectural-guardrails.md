# 架构守护栏

> 版本：v1.0
> 更新时间：2025-12-29

## 🏗️ 核心原则

### 三层架构原则

**强制规则**：
- ✅ **data 层**：只做 IO 操作，不包含业务逻辑
- ✅ **query 层**：只做业务逻辑，不直接进行 IO
- ✅ **agent 层**：只做工具接口，调用 query 层
- ❌ **禁止**：跨层调用
- ❌ **禁止**：循环依赖

**示例**：
```python
# ✅ 正确
agent → query → data → 文件系统

# ❌ 错误
agent → data  # 跨层调用
query → agent  # 循环依赖
```

---

## 📊 数据流向约束

### 单向数据流

```
用户请求 → Agent → Query → Data → 本地文件
         ↓
      返回结果
```

**规则**：
- ✅ 数据流必须单向
- ✅ 每层只与相邻层通信
- ❌ 禁止 Data 层直接返回给 Agent
- ❌ 禁止跳过中间层

---

## 🛡️ 错误处理标准

### ToolResult 规范

**所有 Agent 工具必须**：
- ✅ 返回 `ToolResult` 对象
- ✅ 失败时提供 `error` 字段
- ✅ 成功时提供 `data` 字段
- ✅ 记录数据来源（`source` 字段）

**示例**：
```python
# ✅ 正确
return ToolResult(
    success=True,
    data={"chapter": chapter_data},
    message="成功获取章节",
    source="l1_index"  # 数据来源
)

# ✅ 失败处理
return ToolResult(
    success=False,
    error="章节不存在",
    message="未找到章节 ID: 123"
)

# ❌ 错误 - 缺少 source
return ToolResult(
    success=True,
    data={"chapter": chapter_data}
)
```

### 数据来源验证

**必须验证的来源**：
- `raw_file` - 原始文件
- `l1_index` - L1 索引
- `l2_index` - L2 索引
- `vector_index` - 向量索引
- `graph_db` - 图数据库

**规则**：
- ✅ 所有返回数据必须标注来源
- ✅ 来源不明确的数据拒绝使用
- ❌ 禁止编造数据
- ❌ 禁止静默失败

---

## 💻 代码质量标准

### 类型注解

**强制要求**：
```python
# ✅ 正确
def get_chapter(chapter_id: str, work_id: str) -> Dict[str, Any]:
    pass

# ❌ 错误 - 缺少类型注解
def get_chapter(chapter_id, work_id):
    pass
```

### 文档字符串

**强制要求**：
```python
# ✅ 正确
def get_chapter(chapter_id: str) -> Dict[str, Any]:
    """获取章节详情
    
    Args:
        chapter_id: 章节ID（6位UUID）
        
    Returns:
        包含章节详情的字典
        
    Raises:
        FileNotFoundError: 章节文件不存在
    """
    pass

# ❌ 错误 - 缺少文档
def get_chapter(chapter_id: str) -> Dict[str, Any]:
    pass
```

### 日志记录

**强制要求**：
```python
# ✅ 正确
logger.info(f"📂 读取章节: chapter_id={chapter_id}")
logger.error(f"❌ 读取失败: {e}", exc_info=True)

# ❌ 错误 - 没有日志
def get_chapter(chapter_id: str):
    chapter = read_file(chapter_id)
    return chapter
```

### 异常处理

**强制要求**：
```python
# ✅ 正确
try:
    chapter = read_file(chapter_id)
except FileNotFoundError as e:
    logger.error(f"章节文件不存在: {e}")
    return ToolResult(success=False, error=str(e))

# ❌ 错误 - 没有异常处理
def get_chapter(chapter_id: str):
    chapter = read_file(chapter_id)  # 可能抛出异常
    return chapter
```

---

## 📝 命名规范

### 文件和目录

- ✅ 文件名：`snake_case.py`
- ✅ 目录名：`snake_case/`
- ❌ 禁止：`camelCase.py`
- ❌ 禁止：`PascalCase.py`

### 代码命名

```python
# ✅ 类名：PascalCase
class ChapterReader:
    pass

# ✅ 函数名：snake_case
def get_chapter_detail():
    pass

# ✅ 变量名：snake_case
chapter_id = "123"

# ✅ 常量：UPPER_CASE
MAX_CHAPTERS = 1000

# ❌ 错误
class chapterReader:  # 应该是 PascalCase
    pass

def GetChapterDetail():  # 应该是 snake_case
    pass
```

---

## 🔗 依赖管理

### 导入规范

**顺序**：
```python
# 1. 标准库
import os
from typing import List, Dict

# 2. 第三方库
from fastapi import FastAPI
from pydantic import BaseModel

# 3. 本地模块
from app.models import Chapter
from app.tools.base import ToolResult
```

### 循环导入

**禁止**：
```python
# ❌ 错误 - 循环导入
# file_a.py
from file_b import function_b

# file_b.py
from file_a import function_a
```

**解决方案**：
```python
# ✅ 正确 - 使用类型注解的字符串形式
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from file_b import ClassB

def function_a(obj: 'ClassB'):
    pass
```

---

## 🎯 工具开发规范

### Agent 工具必须

1. **使用 @tool 装饰器**
```python
from app.tools.decorators import tool

@tool(
    name="get_chapter_detail",
    description="获取章节详细信息"
)
async def get_chapter_detail(...) -> ToolResult:
    pass
```

2. **在 tools_center.py 中注册**
```python
from app.novel_tools.agent.chapter_tools import get_chapter_detail

tool_functions = [
    get_chapter_detail,
    # ...
]
```

3. **返回 ToolResult**
```python
return ToolResult(
    success=True,
    data=result,
    message="成功",
    source="l1_index"
)
```

---

## 🚫 禁止事项

### 绝对禁止

1. **编造数据**
   - ❌ 禁止在没有数据时返回虚构内容
   - ✅ 必须明确告知用户数据不存在

2. **跳过验证**
   - ❌ 禁止跳过权限验证
   - ❌ 禁止跳过数据来源验证

3. **硬编码**
   - ❌ 禁止硬编码路径
   - ❌ 禁止硬编码配置
   - ✅ 使用配置文件或环境变量

4. **全局状态**
   - ❌ 禁止使用全局变量存储状态
   - ✅ 使用依赖注入

---

## ✅ 检查清单

### 提交代码前

- [ ] 所有函数有类型注解
- [ ] 所有函数有文档字符串
- [ ] 所有错误有日志记录
- [ ] 所有异常有处理
- [ ] 遵循命名规范
- [ ] 没有循环导入
- [ ] 工具已注册
- [ ] 返回 ToolResult
- [ ] 标注数据来源

---

## 📚 参考

- [三层架构设计](/@architecture.md)
- [数据来源规范](/@data-sources.md)
- [工具契约](/@tool-contracts.md)
- [Agent 行为规则](/@agent-rules.md)
