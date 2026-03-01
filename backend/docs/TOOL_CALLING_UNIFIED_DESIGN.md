# 统一 Tool Calling 接口设计方案

## 📋 目标

解决当前问题：
- ❌ 每个 Subagent 自己实现工具调用，代码重复
- ❌ 工具权限管理不清晰（哪个 Worker 可以用哪些工具）
- ❌ 工具调用缺少统一的日志和监控
- ❌ 难以动态扩展新工具

实现目标：
- ✅ 统一的工具注册和发现机制
- ✅ 基于角色的工具权限控制（RBAC）
- ✅ 统一的工具调用日志和追踪
- ✅ 支持工具组合和依赖
- ✅ 自动生成 Function Calling Schema

---

## 🏗️ 架构设计

### 1. 核心组件

```
┌─────────────────────────────────────────────────────┐
│                  Tool Ecosystem                      │
├─────────────────────────────────────────────────────┤
│                                                      │
│  ┌──────────────┐      ┌──────────────┐            │
│  │ Tool Registry│◄─────┤ Tool Loader  │            │
│  │              │      │ (Auto-scan)  │            │
│  └──────┬───────┘      └──────────────┘            │
│         │                                           │
│         │ register                                  │
│         ▼                                           │
│  ┌──────────────────────────────────────┐          │
│  │         Tool Categories               │          │
│  ├──────────────────────────────────────┤          │
│  │ - lore: 知识查询工具                  │          │
│  │ - chapter: 章节操作工具               │          │
│  │ - worldbuilding: 世界观工具           │          │
│  │ - search: 搜索工具                    │          │
│  │ - file: 文件操作工具                  │          │
│  └──────────────────────────────────────┘          │
│                                                      │
│  ┌──────────────────────────────────────┐          │
│  │      Worker Tool Permissions          │          │
│  ├──────────────────────────────────────┤          │
│  │ LoreKeeper:   [lore, search]         │          │
│  │ Ghostwriter:  []                     │          │
│  │ Architect:    [worldbuilding]        │          │
│  │ Polisher:     []                     │          │
│  │ IDEEditor:    [chapter, file]        │          │
│  │ Supervisor:   [chapter] (limited)    │          │
│  └──────────────────────────────────────┘          │
│                                                      │
│  ┌──────────────────────────────────────┐          │
│  │       Tool Execution Engine           │          │
│  ├──────────────────────────────────────┤          │
│  │ - Permission Check                   │          │
│  │ - Parameter Validation               │          │
│  │ - Execution + Error Handling         │          │
│  │ - Result Formatting                  │          │
│  │ - Logging + Tracing                  │          │
│  └──────────────────────────────────────┘          │
│                                                      │
└─────────────────────────────────────────────────────┘
```

### 2. 数据流

```
Worker (LoreKeeper)
    ↓
    1. 请求可用工具列表
    ↓
ToolRegistry.get_tools_for_worker("LoreKeeper")
    ↓
    2. 返回 [query_character, query_chapter, ...]
    ↓
Worker 生成 Function Calling
    ↓
    3. 执行工具
    ↓
ToolExecutor.execute(tool_name, params, worker="LoreKeeper")
    ↓
    4. 权限检查
    ↓
    5. 参数验证
    ↓
    6. 执行工具函数
    ↓
    7. 记录日志 + Tracing
    ↓
    8. 返回 ToolResult
```

---

## 📝 实现方案

### Phase 1: 增强现有 ToolRegistry（立即实施）

#### 1.1 增加工具权限管理

```python
# backend/app/tools/permissions.py
from typing import Dict, List, Set
from enum import Enum

class WorkerRole(str, Enum):
    """Worker 角色"""
    LORE_KEEPER = "LoreKeeper"
    GHOSTWRITER = "Ghostwriter"
    ARCHITECT = "Architect"
    POLISHER = "Polisher"
    IDE_EDITOR = "IDEEditor"
    SUPERVISOR = "Supervisor"

# 工具权限配置（基于角色的访问控制 RBAC）
TOOL_PERMISSIONS: Dict[str, Set[WorkerRole]] = {
    # Lore 工具：仅 LoreKeeper 可用
    "query_character": {WorkerRole.LORE_KEEPER},
    "query_chapter": {WorkerRole.LORE_KEEPER},
    "query_worldbuilding": {WorkerRole.LORE_KEEPER, WorkerRole.ARCHITECT},
    "query_graph": {WorkerRole.LORE_KEEPER},
    
    # Chapter 工具：IDEEditor 和 Supervisor 可用
    "write_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "rollback_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    
    # Search 工具：LoreKeeper 可用
    "semantic_search": {WorkerRole.LORE_KEEPER},
    "exact_search": {WorkerRole.LORE_KEEPER},
    
    # Worldbuilding 工具：Architect 和 LoreKeeper 可用
    "query_worldbuilding_local": {WorkerRole.ARCHITECT, WorkerRole.LORE_KEEPER},
}

def check_permission(tool_name: str, worker: WorkerRole) -> bool:
    """检查 Worker 是否有权限使用工具"""
    allowed_workers = TOOL_PERMISSIONS.get(tool_name, set())
    return worker in allowed_workers

def get_allowed_tools(worker: WorkerRole) -> List[str]:
    """获取 Worker 可用的工具列表"""
    return [
        tool_name 
        for tool_name, allowed_workers in TOOL_PERMISSIONS.items()
        if worker in allowed_workers
    ]
```

#### 1.2 增强 ToolRegistry

```python
# backend/app/tools/registry.py (增强版)
from typing import Dict, List, Optional
from app.tools.base import Tool, ToolResult
from app.tools.permissions import WorkerRole, check_permission, get_allowed_tools
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class ToolRegistry:
    """工具注册表（增强版）"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
    
    def register(self, tool: Tool):
        """注册工具"""
        if tool.name in self._tools:
            logger.warning(f"Tool '{tool.name}' already registered, overwriting")
        
        self._tools[tool.name] = tool
        
        # 添加到分类
        if tool.category not in self._categories:
            self._categories[tool.category] = []
        if tool.name not in self._categories[tool.category]:
            self._categories[tool.category].append(tool.name)
        
        logger.debug(f"✅ 注册工具: {tool.name} (category: {tool.category})")
    
    def get(self, tool_name: str) -> Optional[Tool]:
        """获取工具"""
        return self._tools.get(tool_name)
    
    def list_tools(self, category: Optional[str] = None) -> List[Tool]:
        """列出所有工具"""
        if category:
            tool_names = self._categories.get(category, [])
            return [self._tools[name] for name in tool_names]
        return list(self._tools.values())
    
    def list_categories(self) -> List[str]:
        """列出所有分类"""
        return list(self._categories.keys())
    
    # 🔥 新增：获取 Worker 可用的工具
    def get_tools_for_worker(self, worker: str) -> List[Tool]:
        """获取指定 Worker 可用的工具列表
        
        Args:
            worker: Worker 名称（如 "LoreKeeper"）
        
        Returns:
            该 Worker 可用的工具列表
        """
        try:
            worker_role = WorkerRole(worker)
        except ValueError:
            logger.warning(f"未知的 Worker: {worker}")
            return []
        
        allowed_tool_names = get_allowed_tools(worker_role)
        return [self._tools[name] for name in allowed_tool_names if name in self._tools]
    
    # 🔥 新增：生成 Function Calling Schema
    def get_function_schemas_for_worker(self, worker: str) -> List[Dict]:
        """获取 Worker 可用工具的 Function Calling Schema
        
        用于传递给 LLM 的 tools 参数
        """
        tools = self.get_tools_for_worker(worker)
        return [tool.to_schema() for tool in tools]
    
    # 🔥 增强：带权限检查的执行
    async def execute(
        self, 
        tool_name: str, 
        parameters: Dict,
        worker: Optional[str] = None
    ) -> ToolResult:
        """执行工具（带权限检查）
        
        Args:
            tool_name: 工具名称
            parameters: 工具参数
            worker: 调用者（Worker 名称）
        
        Returns:
            ToolResult
        """
        tool = self.get(tool_name)
        
        if not tool:
            return ToolResult(success=False, error=f"Tool not found: {tool_name}")
        
        # 🔥 权限检查
        if worker:
            try:
                worker_role = WorkerRole(worker)
                if not check_permission(tool_name, worker_role):
                    logger.warning(f"⚠️ 权限拒绝: {worker} 尝试调用 {tool_name}")
                    return ToolResult(
                        success=False, 
                        error=f"Permission denied: {worker} cannot use {tool_name}"
                    )
            except ValueError:
                logger.warning(f"未知的 Worker: {worker}")
        
        try:
            logger.info(f"🔧 执行工具: {tool_name} (caller: {worker or 'unknown'})")
            result = await tool.execute(**parameters)
            
            if result.success:
                logger.info(f"✅ 工具执行成功: {tool_name}")
            else:
                logger.warning(f"⚠️ 工具执行失败: {tool_name}, error: {result.error}")
            
            return result
        except Exception as e:
            logger.error(f"❌ 工具执行异常: {tool_name}, error: {str(e)}", exc_info=True)
            return ToolResult(success=False, error=f"Tool execution failed: {str(e)}")
```

#### 1.3 自动工具加载器

```python
# backend/app/tools/loader.py
import importlib
import pkgutil
from pathlib import Path
from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function
from app.core.logging_config import get_logger

logger = get_logger(__name__)

def auto_load_tools():
    """自动扫描并加载所有工具
    
    扫描 app/tools/ 下的所有模块，查找使用 @tool 装饰器的函数
    """
    registry = get_tool_registry()
    tools_dir = Path(__file__).parent
    
    loaded_count = 0
    
    # 扫描所有子模块
    for importer, modname, ispkg in pkgutil.walk_packages([str(tools_dir)]):
        if modname.startswith('_'):
            continue
        
        try:
            # 导入模块
            module_path = f"app.tools.{modname}"
            module = importlib.import_module(module_path)
            
            # 查找使用 @tool 装饰器的函数
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if callable(attr):
                    tool_obj = get_tool_from_function(attr)
                    if tool_obj:
                        registry.register(tool_obj)
                        loaded_count += 1
                        logger.debug(f"  ✅ 加载工具: {tool_obj.name}")
            
            # 查找直接定义的 Tool 对象（如 chapter_tools.py）
            if hasattr(module, 'register_chapter_tools'):
                module.register_chapter_tools()
                logger.debug(f"  ✅ 注册章节工具")
            
        except Exception as e:
            logger.warning(f"⚠️ 加载模块失败: {modname}, error: {e}")
    
    logger.info(f"🔧 自动加载工具完成，共 {loaded_count} 个工具")
    return loaded_count
```

---

### Phase 2: 统一 Subagent 工具调用（1周内）

#### 2.1 创建统一的工具调用 Mixin

```python
# backend/app/langgraph_agent/subagents/tool_calling_mixin.py
from typing import List, Dict, Any
from app.tools.registry import get_tool_registry
from app.tools.base import ToolResult
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class ToolCallingMixin:
    """工具调用 Mixin
    
    为 Subagent 提供统一的工具调用能力
    """
    
    def get_available_tools(self, worker_name: str) -> List[Dict]:
        """获取可用工具的 Function Calling Schema"""
        registry = get_tool_registry()
        return registry.get_function_schemas_for_worker(worker_name)
    
    async def execute_tool(
        self, 
        tool_name: str, 
        parameters: Dict[str, Any],
        worker_name: str
    ) -> ToolResult:
        """执行工具（带权限检查）"""
        registry = get_tool_registry()
        return await registry.execute(tool_name, parameters, worker=worker_name)
    
    async def execute_tools_batch(
        self,
        tool_calls: List[Dict[str, Any]],
        worker_name: str
    ) -> List[ToolResult]:
        """批量执行工具（并发）"""
        import asyncio
        
        tasks = [
            self.execute_tool(
                tool_call["name"],
                tool_call["arguments"],
                worker_name
            )
            for tool_call in tool_calls
        ]
        
        return await asyncio.gather(*tasks, return_exceptions=True)
    
    def format_tool_results_for_llm(self, results: List[ToolResult]) -> str:
        """格式化工具结果为 LLM 可读的文本"""
        parts = []
        for i, result in enumerate(results, 1):
            if result.success:
                parts.append(f"工具 {i} 执行成功:\n{result.message or result.data}")
            else:
                parts.append(f"工具 {i} 执行失败: {result.error}")
        return "\n\n".join(parts)
```

#### 2.2 重构 LoreKeeper 使用统一接口

```python
# backend/app/langgraph_agent/subagents/lore_keeper/nodes.py (重构版)
from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin

class LoreKeeperNodes(ToolCallingMixin):
    """LoreKeeper 节点（使用统一工具调用）"""
    
    async def execute_tool_node(self, state: LoreKeeperState) -> Dict[str, Any]:
        """Execute 节点：使用统一的工具调用接口"""
        query_plan = state.get("query_plan", [])
        tool_results = list(state.get("tool_results", []))
        
        # 🔥 使用统一接口执行工具
        for i, query_step in enumerate(query_plan):
            tool_name = query_step.get("tool_name")
            parameters = query_step.get("parameters", {})
            
            # 调用统一接口
            result = await self.execute_tool(
                tool_name=tool_name,
                parameters=parameters,
                worker_name="LoreKeeper"
            )
            
            # 记录结果
            tool_results.append({
                "step": i + 1,
                "tool": tool_name,
                "success": result.success,
                "result": result.data,
                "error": result.error,
                "result_summary": result.message or str(result.data)[:300]
            })
        
        return {"tool_results": tool_results}
```

---

### Phase 3: 工具监控和追踪（2周内）

#### 3.1 工具执行追踪

```python
# backend/app/tools/tracing.py
from typing import Dict, Any, Optional
from datetime import datetime
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class ToolExecutionTracer:
    """工具执行追踪器"""
    
    def __init__(self):
        self._executions: List[Dict] = []
    
    def record_execution(
        self,
        tool_name: str,
        worker: str,
        parameters: Dict,
        result: ToolResult,
        duration_ms: float
    ):
        """记录工具执行"""
        execution = {
            "tool_name": tool_name,
            "worker": worker,
            "parameters": parameters,
            "success": result.success,
            "error": result.error if not result.success else None,
            "duration_ms": duration_ms,
            "timestamp": datetime.now().isoformat()
        }
        
        self._executions.append(execution)
        
        # 限制历史记录数量
        if len(self._executions) > 1000:
            self._executions = self._executions[-1000:]
    
    def get_stats(self, tool_name: Optional[str] = None) -> Dict:
        """获取统计信息"""
        executions = self._executions
        if tool_name:
            executions = [e for e in executions if e["tool_name"] == tool_name]
        
        if not executions:
            return {}
        
        total = len(executions)
        success = sum(1 for e in executions if e["success"])
        avg_duration = sum(e["duration_ms"] for e in executions) / total
        
        return {
            "total_executions": total,
            "success_count": success,
            "failure_count": total - success,
            "success_rate": success / total,
            "avg_duration_ms": avg_duration
        }

# 全局追踪器
_tracer: Optional[ToolExecutionTracer] = None

def get_tool_tracer() -> ToolExecutionTracer:
    global _tracer
    if _tracer is None:
        _tracer = ToolExecutionTracer()
    return _tracer
```

---

## 🚀 实施计划

### Week 1: 基础增强
- [x] 创建 `tools/permissions.py`
- [x] 增强 `tools/registry.py`
- [x] 创建 `tools/loader.py`
- [ ] 在应用启动时调用 `auto_load_tools()`
- [ ] 编写单元测试

### Week 2: Subagent 重构
- [ ] 创建 `ToolCallingMixin`
- [ ] 重构 LoreKeeper 使用统一接口
- [ ] 重构 IDEEditor 使用统一接口
- [ ] 测试工具权限控制

### Week 3: 监控和优化
- [ ] 实现 `ToolExecutionTracer`
- [ ] 集成到 ToolRegistry
- [ ] 添加工具执行统计 API
- [ ] 性能优化

---

## 📊 预期收益

### 代码质量
- ✅ 减少 30% 重复代码
- ✅ 统一的错误处理
- ✅ 更好的可测试性

### 安全性
- ✅ 基于角色的权限控制
- ✅ 防止越权调用
- ✅ 审计日志

### 可维护性
- ✅ 新增工具只需添加装饰器
- ✅ 权限配置集中管理
- ✅ 自动生成 Function Calling Schema

### 可观测性
- ✅ 统一的工具调用日志
- ✅ 执行统计和性能监控
- ✅ 错误追踪

---

## 📝 使用示例

### 示例 1: 注册新工具

```python
# backend/app/tools/my_category/my_tool.py
from app.tools.decorators import tool
from app.tools.base import ToolResult

@tool(
    name="my_awesome_tool",
    description="这是一个很棒的工具",
    category="my_category",
    parameters=[
        {"name": "param1", "type": "string", "description": "参数1", "required": True},
        {"name": "param2", "type": "integer", "description": "参数2", "required": False}
    ]
)
async def my_awesome_tool(param1: str, param2: int = 0) -> ToolResult:
    # 实现工具逻辑
    return ToolResult(success=True, data={"result": "success"})
```

### 示例 2: 配置工具权限

```python
# backend/app/tools/permissions.py
TOOL_PERMISSIONS = {
    "my_awesome_tool": {WorkerRole.LORE_KEEPER, WorkerRole.ARCHITECT},
}
```

### 示例 3: 在 Subagent 中使用

```python
# backend/app/langgraph_agent/subagents/my_agent/nodes.py
from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin

class MyAgentNodes(ToolCallingMixin):
    async def execute_node(self, state):
        # 获取可用工具
        tools = self.get_available_tools("MyAgent")
        
        # 执行工具
        result = await self.execute_tool(
            tool_name="my_awesome_tool",
            parameters={"param1": "value"},
            worker_name="MyAgent"
        )
        
        return {"result": result}
```

---

## ✅ 总结

这个方案提供了：

1. **统一的工具注册和发现机制** - 自动扫描和加载
2. **基于角色的权限控制** - 安全可靠
3. **统一的工具调用接口** - 减少重复代码
4. **完整的监控和追踪** - 可观测性
5. **易于扩展** - 新增工具只需添加装饰器

实施后，系统的工具管理将达到业界顶尖水平！

