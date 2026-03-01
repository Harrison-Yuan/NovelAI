# 统一 Tool Calling 接口 - 实施指南

## 📋 快速开始

### 1. 应用启动时加载工具

在 `backend/app/main.py` 中添加：

```python
from app.tools.loader import auto_load_tools

@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    # 自动加载所有工具
    tool_count = auto_load_tools()
    logger.info(f"✅ 应用启动完成，加载了 {tool_count} 个工具")
```

### 2. 注册新工具

创建工具文件 `backend/app/tools/my_category/my_tool.py`：

```python
from app.tools.decorators import tool
from app.tools.base import ToolResult

@tool(
    name="my_tool",
    description="我的工具描述",
    category="my_category",
    parameters=[
        {
            "name": "param1",
            "type": "string",
            "description": "参数1",
            "required": True
        }
    ]
)
async def my_tool(param1: str) -> ToolResult:
    try:
        # 实现工具逻辑
        result = f"处理结果: {param1}"
        return ToolResult(success=True, data=result, message=result)
    except Exception as e:
        return ToolResult(success=False, error=str(e))
```

### 3. 配置工具权限

在 `backend/app/tools/permissions.py` 中添加：

```python
TOOL_PERMISSIONS = {
    "my_tool": {WorkerRole.LORE_KEEPER},  # 只允许 LoreKeeper 使用
}
```

### 4. 在 Subagent 中使用

```python
from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin

class MyAgentNodes(ToolCallingMixin):
    async def my_node(self, state):
        # 执行工具
        result = await self.execute_tool(
            tool_name="my_tool",
            parameters={"param1": "value"},
            worker_name="MyAgent"
        )
        
        return {"result": result}
```

---

## 🔄 迁移现有代码

### 迁移 LoreKeeper

**之前**：
```python
# 直接导入和调用工具
from app.tools.registry import get_tool_registry

registry = get_tool_registry()
tool = registry.get(tool_name)
result = await tool.execute(**parameters)
```

**之后**：
```python
# 使用 ToolCallingMixin
from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin

class LoreKeeperNodes(ToolCallingMixin):
    async def execute_tool_node(self, state):
        result = await self.execute_tool(
            tool_name=tool_name,
            parameters=parameters,
            worker_name="LoreKeeper"
        )
```

**优势**：
- ✅ 自动权限检查
- ✅ 自动日志记录
- ✅ 自动性能追踪

---

## 📊 监控和调试

### 查看工具使用统计

```python
from app.tools.tracing import get_tool_tracer

tracer = get_tool_tracer()

# 获取统计信息
stats = tracer.get_stats(tool_name="query_character")
print(f"总执行次数: {stats['total_executions']}")
print(f"成功率: {stats['success_rate']:.1%}")
print(f"平均耗时: {stats['avg_duration_ms']:.2f}ms")

# 获取使用最多的工具
top_tools = tracer.get_top_tools(limit=10)
for tool in top_tools:
    print(f"{tool['tool_name']}: {tool['count']} 次")
```

### 查看权限配置

```python
from app.tools.permissions import get_permission_summary

summary = get_permission_summary()
for worker, tools in summary.items():
    print(f"{worker}: {len(tools)} 个工具")
```

---

## 🧪 测试

### 单元测试示例

```python
import pytest
from app.tools.registry import get_tool_registry
from app.tools.permissions import WorkerRole, check_permission

@pytest.mark.asyncio
async def test_tool_permission():
    """测试工具权限控制"""
    registry = get_tool_registry()
    
    # 测试 LoreKeeper 可以使用 query_character
    result = await registry.execute(
        tool_name="query_character",
        parameters={"character_name": "张三"},
        worker="LoreKeeper"
    )
    assert result.success
    
    # 测试 Ghostwriter 不能使用 query_character
    result = await registry.execute(
        tool_name="query_character",
        parameters={"character_name": "张三"},
        worker="Ghostwriter"
    )
    assert not result.success
    assert "Permission denied" in result.error

@pytest.mark.asyncio
async def test_tool_execution():
    """测试工具执行"""
    from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin
    
    mixin = ToolCallingMixin()
    
    # 测试工具执行
    result = await mixin.execute_tool(
        tool_name="query_character",
        parameters={"character_name": "张三"},
        worker_name="LoreKeeper"
    )
    
    assert result.success
    assert result.data is not None
```

---

## 🚀 性能优化

### 1. 批量并发执行

```python
# 不推荐：串行执行
for tool_call in tool_calls:
    result = await self.execute_tool(...)

# 推荐：并发执行
results = await self.execute_tools_batch(
    tool_calls=tool_calls,
    worker_name="LoreKeeper"
)
```

### 2. 缓存工具 Schema

```python
# 在 Subagent 初始化时缓存
class LoreKeeperNodes(ToolCallingMixin):
    def __init__(self):
        self._tool_schemas = self.get_available_tools("LoreKeeper")
    
    async def plan_node(self, state):
        # 直接使用缓存的 schemas
        response = await llm.chat_with_tools(
            messages=messages,
            tools=self._tool_schemas
        )
```

---

## 🔧 故障排查

### 问题 1: 工具未加载

**症状**：`Tool not found: xxx`

**解决方案**：
1. 检查工具文件是否在 `app/tools/` 目录下
2. 检查是否使用了 `@tool` 装饰器
3. 检查应用启动时是否调用了 `auto_load_tools()`
4. 手动重新加载：`from app.tools.loader import reload_tools; reload_tools()`

### 问题 2: 权限拒绝

**症状**：`Permission denied: Worker cannot use tool`

**解决方案**：
1. 检查 `app/tools/permissions.py` 中的 `TOOL_PERMISSIONS` 配置
2. 确认 Worker 名称拼写正确（区分大小写）
3. 临时授予权限：`add_permission(tool_name, WorkerRole.XXX)`

### 问题 3: 工具执行慢

**症状**：工具执行时间过长

**解决方案**：
1. 查看追踪统计：`tracer.get_slowest_tools()`
2. 使用批量并发执行：`execute_tools_batch()`
3. 优化工具实现（添加缓存、减少 I/O）

---

## 📚 最佳实践

### 1. 工具命名规范

- ✅ 使用动词开头：`query_character`, `write_chapter`
- ✅ 使用下划线分隔：`query_character_emotions`
- ❌ 避免缩写：`qry_char` → `query_character`

### 2. 参数设计

- ✅ 必需参数放在前面
- ✅ 提供清晰的描述
- ✅ 使用合适的类型（string, integer, boolean）
- ✅ 提供默认值（可选参数）

### 3. 返回值设计

- ✅ 始终返回 `ToolResult`
- ✅ 成功时提供 `data` 和 `message`
- ✅ 失败时提供清晰的 `error` 信息
- ✅ 提供 `extractable_values`（用于任务依赖）

### 4. 错误处理

```python
@tool(name="my_tool", ...)
async def my_tool(param: str) -> ToolResult:
    try:
        # 参数验证
        if not param:
            return ToolResult(success=False, error="参数不能为空")
        
        # 执行逻辑
        result = do_something(param)
        
        # 返回成功
        return ToolResult(
            success=True,
            data=result,
            message=f"成功处理: {param}"
        )
    
    except ValueError as e:
        # 业务错误
        return ToolResult(success=False, error=f"参数错误: {e}")
    
    except Exception as e:
        # 系统错误
        logger.error(f"工具执行异常: {e}", exc_info=True)
        return ToolResult(success=False, error=f"系统错误: {e}")
```

### 5. 权限设计

- ✅ 遵循最小权限原则
- ✅ 只授予必要的权限
- ✅ 定期审查权限配置
- ❌ 避免给所有 Worker 授权

---

## 📈 后续扩展

### Phase 2: 工具组合

```python
# 支持工具依赖和组合
@tool(
    name="analyze_character_arc",
    dependencies=["query_character", "query_chapter"]
)
async def analyze_character_arc(...):
    # 自动执行依赖工具
    pass
```

### Phase 3: 工具版本管理

```python
@tool(
    name="query_character",
    version="2.0",
    deprecated_versions=["1.0"]
)
async def query_character_v2(...):
    pass
```

### Phase 4: 工具市场

- 支持第三方工具插件
- 工具评分和推荐
- 工具使用文档自动生成

---

## ✅ 检查清单

实施前检查：
- [ ] 已阅读设计文档 `TOOL_CALLING_UNIFIED_DESIGN.md`
- [ ] 已创建所有必需文件
- [ ] 已配置工具权限
- [ ] 已在应用启动时调用 `auto_load_tools()`

实施后检查：
- [ ] 所有工具都能正常加载
- [ ] 权限控制正常工作
- [ ] 工具执行追踪正常记录
- [ ] 单元测试通过
- [ ] 性能监控正常

---

## 🆘 获取帮助

- 查看示例代码：`backend/app/tools/examples.py`
- 查看设计文档：`backend/docs/TOOL_CALLING_UNIFIED_DESIGN.md`
- 查看架构评估：`backend/docs/ARCHITECTURE_EVALUATION.md`

