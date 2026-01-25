# SqliteSaver 实施进度总结

## 已完成的工作

### 1. 依赖安装 ✅
- 已安装 `langgraph-checkpoint-sqlite>=3.0.0`
- 已安装 `aiosqlite==0.22.1`（AsyncSqliteSaver 的依赖）
- 已更新 `pyproject.toml`

### 2. 配置统一 ✅
- 在 `StorageConfig` 中添加了 `get_checkpoints_dir()` 和 `get_checkpoint_db_path()` 方法
- 路径：`{project_path}/.novelai/agent/checkpoints/agent.db`

### 3. 代码修改 ✅
- 修改了 `graph.py` 的导入：从 `MemorySaver` 改为 `AsyncSqliteSaver`
- 添加了 `get_checkpoint_conn_string()` 函数
- 添加了 `get_checkpointer_sync()` 函数

## 当前问题

### AsyncSqliteSaver 的 Context Manager 问题

`AsyncSqliteSaver.from_conn_string()` 返回一个 **async context manager**，而不是直接的实例。

```python
# 错误的用法
checkpointer = AsyncSqliteSaver.from_conn_string(db_path)  # 返回 context manager
compiled_graph = workflow.compile(checkpointer=checkpointer)  # ❌ 不工作

# 正确的用法（需要在 async 上下文中）
async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
    compiled_graph = workflow.compile(checkpointer=checkpointer)  # ✅ 工作
```

但是，`create_agent_graph()` 是一个**同步函数**，无法使用 `async with`。

## 解决方案选项

### 方案 A：使用 MemorySaver（回退）⚠️
- 最简单，但不解决核心问题
- 进程重启后状态仍然丢失

### 方案 B：修改架构使用 async ⭐ 推荐
- 将 `create_agent_graph()` 改为 async 函数
- 在需要时使用 `async with` 管理 checkpointer
- 需要修改调用链

### 方案 C：使用同步 SqliteSaver
- LangGraph 也提供同步版本的 `SqliteSaver`
- 但我们的代码是 async 的，会有兼容性问题

### 方案 D：手动管理连接生命周期
- 在应用启动时创建连接
- 在应用关闭时清理连接
- 需要修改应用生命周期管理

## 推荐实施方案：方案 B

### 实施步骤

1. **修改 `create_agent_graph()` 为 async**
   ```python
   async def create_agent_graph() -> CompiledStateGraph:
       conn_string = get_checkpoint_conn_string()
       
       async with AsyncSqliteSaver.from_conn_string(conn_string) as checkpointer:
           workflow = StateGraph(...)
           # ... 添加节点和边 ...
           
           compiled_graph = workflow.compile(
               checkpointer=checkpointer,
               interrupt_before=[...],
               debug=True
           )
           
           return compiled_graph
   ```

2. **修改 `get_agent_graph()` 为 async**
   ```python
   async def get_agent_graph() -> CompiledStateGraph:
       global _agent_graph
       if _agent_graph is None:
           _agent_graph = await create_agent_graph()
       return _agent_graph
   ```

3. **修改所有调用点**
   - `ws_agent.py` 中的 `graph = get_agent_graph()` 改为 `graph = await get_agent_graph()`
   - 其他使用 graph 的地方

### 问题：Context Manager 的生命周期

如果使用 `async with`，checkpointer 会在退出 context 时关闭连接。但我们需要 checkpointer 在整个应用生命周期中保持活跃。

**解决方法**：
- 不使用 `async with`，而是手动管理连接
- 在应用启动时创建连接
- 在应用关闭时清理连接

## 最终推荐方案：方案 D（手动管理）

### 实施代码

```python
# graph.py
import aiosqlite

_checkpointer_conn = None
_checkpointer = None

async def initialize_checkpointer():
    """应用启动时调用"""
    global _checkpointer_conn, _checkpointer
    
    conn_string = get_checkpoint_conn_string()
    
    # 创建异步连接
    _checkpointer_conn = await aiosqlite.connect(conn_string)
    
    # 创建 checkpointer
    _checkpointer = AsyncSqliteSaver(_checkpointer_conn)
    
    # 初始化数据库表
    await _checkpointer.setup()
    
    logger.info(f"✅ AsyncSqliteSaver 初始化完成: {conn_string}")

async def cleanup_checkpointer():
    """应用关闭时调用"""
    global _checkpointer_conn, _checkpointer
    
    if _checkpointer_conn:
        await _checkpointer_conn.close()
        _checkpointer_conn = None
        _checkpointer = None
        logger.info("✅ AsyncSqliteSaver 已清理")

def get_checkpointer_sync() -> AsyncSqliteSaver:
    """获取 checkpointer 实例"""
    global _checkpointer
    if _checkpointer is None:
        raise RuntimeError("Checkpointer 未初始化，请先调用 initialize_checkpointer()")
    return _checkpointer
```

```python
# main.py
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时
    await initialize_checkpointer()
    yield
    # 关闭时
    await cleanup_checkpointer()

app = FastAPI(lifespan=lifespan)
```

## 下一步行动

1. 实施方案 D（手动管理连接生命周期）
2. 修改 `main.py` 添加 lifespan 管理
3. 测试功能
4. 验证进程重启后状态保留

## 时间估算

- 实施方案 D：1-2 小时
- 测试验证：30 分钟
- 总计：1.5-2.5 小时

## 备注

当前已经完成了大部分准备工作：
- ✅ 依赖安装
- ✅ 配置统一
- ✅ 基本代码结构

只需要解决 context manager 的生命周期管理问题即可完成。

