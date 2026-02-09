# Agent 执行阻塞问题 - 最佳实践方案

## 问题本质

**核心问题**：Agent 执行时间长（2-5分钟），阻塞了其他 API 请求

**错误方案**：
- ❌ 使用 SSE（仍需保持连接）
- ❌ 引入复杂的事件总线
- ❌ 同时维护 WebSocket 和 SSE

**正确方案**：
- ✅ 纯 WebSocket 通信
- ✅ 真正的后台任务（不占用连接）
- ✅ 简单的任务队列

---

## 最佳实践方案

### 架构设计

```
┌─────────────┐
│  前端桌面应用  │
└──────┬──────┘
       │ WebSocket 连接（持久）
       ↓
┌─────────────┐
│  WebSocket   │ ← 只负责消息收发
│   Handler    │
└──────┬──────┘
       │
       ↓
┌─────────────┐
│  任务管理器   │ ← 管理后台任务
└──────┬──────┘
       │
       ↓
┌─────────────┐
│  Agent 执行  │ ← 在后台运行
└─────────────┘
```

### 核心原则

1. **WebSocket 只负责通信**：不执行任务
2. **任务在后台运行**：使用 `asyncio.create_task()`
3. **状态通过消息推送**：任务状态变化时推送消息
4. **连接可断开重连**：任务继续执行，重连后恢复推送

---

## 简化实现

### 1. 简单的任务管理器

```python
# backend/app/services/simple_task_manager.py

import asyncio
from typing import Dict, Callable, Optional
from dataclasses import dataclass
from enum import Enum

class TaskStatus(Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class Task:
    task_id: str
    session_id: str
    status: TaskStatus
    result: Optional[any] = None
    error: Optional[str] = None

class SimpleTaskManager:
    """简单的任务管理器"""
    
    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.ws_connections: Dict[str, set] = {}  # session_id -> {ws1, ws2, ...}
    
    async def submit(self, session_id: str, task_func: Callable, *args, **kwargs) -> str:
        """提交任务"""
        task_id = f"task_{session_id}_{asyncio.get_event_loop().time()}"
        
        task = Task(
            task_id=task_id,
            session_id=session_id,
            status=TaskStatus.RUNNING
        )
        self.tasks[task_id] = task
        
        # 🔥 立即启动后台任务
        asyncio.create_task(self._run_task(task, task_func, *args, **kwargs))
        
        return task_id
    
    async def _run_task(self, task: Task, task_func: Callable, *args, **kwargs):
        """运行任务（后台）"""
        try:
            result = await task_func(*args, **kwargs)
            task.status = TaskStatus.COMPLETED
            task.result = result
            
            # 推送完成消息
            await self._broadcast(task.session_id, {
                "type": "task_completed",
                "task_id": task.task_id,
                "result": result
            })
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            
            # 推送失败消息
            await self._broadcast(task.session_id, {
                "type": "task_failed",
                "task_id": task.task_id,
                "error": str(e)
            })
    
    def register_ws(self, session_id: str, ws):
        """注册 WebSocket 连接"""
        if session_id not in self.ws_connections:
            self.ws_connections[session_id] = set()
        self.ws_connections[session_id].add(ws)
    
    def unregister_ws(self, session_id: str, ws):
        """注销 WebSocket 连接"""
        if session_id in self.ws_connections:
            self.ws_connections[session_id].discard(ws)
    
    async def _broadcast(self, session_id: str, message: dict):
        """广播消息到所有连接"""
        connections = self.ws_connections.get(session_id, set())
        for ws in connections:
            try:
                await ws.send_json(message)
            except:
                pass  # 连接已断开

# 全局单例
_task_manager = SimpleTaskManager()

def get_task_manager() -> SimpleTaskManager:
    return _task_manager
```

### 2. WebSocket 端点（简化版）

```python
# backend/app/api/endpoints/ws_agent.py

@router.websocket("/ws/agent/{session_id}")
async def agent_websocket(
    websocket: WebSocket,
    session_id: str,
    token: str = Query(...),
    db: Session = Depends(get_db)
):
    """Agent WebSocket 端点（简化版）"""
    
    # 验证 token
    user = await verify_websocket_token(token, db)
    
    # 建立连接
    await websocket.accept()
    
    # 注册连接
    task_manager = get_task_manager()
    task_manager.register_ws(session_id, websocket)
    
    try:
        while True:
            # 接收消息
            data = await websocket.receive_json()
            message_type = data.get("type")
            
            if message_type == "execute_agent":
                # 🔥 提交后台任务（立即返回）
                task_id = await task_manager.submit(
                    session_id=session_id,
                    task_func=execute_agent,
                    user_input=data.get("message"),
                    user_id=user.id,
                    session_id=session_id,
                    context_data=data.get("context", {}),
                    db=db
                )
                
                # 立即返回任务 ID
                await websocket.send_json({
                    "type": "task_submitted",
                    "task_id": task_id
                })
            
            elif message_type == "ping":
                await websocket.send_json({"type": "pong"})
    
    except WebSocketDisconnect:
        pass
    finally:
        task_manager.unregister_ws(session_id, websocket)
```

### 3. Agent 执行函数（带进度推送）

```python
async def execute_agent(
    user_input: str,
    user_id: str,
    session_id: str,
    context_data: dict,
    db: Session
):
    """执行 Agent（在后台运行）"""
    
    task_manager = get_task_manager()
    
    # 推送开始消息
    await task_manager._broadcast(session_id, {
        "type": "agent_started",
        "message": "开始执行任务"
    })
    
    # 执行 Agent
    graph = get_agent_graph()
    
    async for event in graph.astream(...):
        # 推送进度
        await task_manager._broadcast(session_id, {
            "type": "agent_progress",
            "event": event
        })
    
    # 返回结果
    return {"final_output": "..."}
```

---

## 方案对比

### 我之前的方案（过度设计）

```python
# ❌ 复杂度高
- BackgroundTaskManager (311 行)
- EventBus
- AgentExecutor (471 行)
- async_sse_event_generator
- 同时维护 WebSocket 和 SSE

# ❌ 问题
- 代码量大，难以维护
- SSE 连接仍需保持
- 事件总线增加复杂度
```

### 简化方案（最佳实践）

```python
# ✅ 简洁明了
- SimpleTaskManager (100 行)
- WebSocket 端点 (50 行)
- 只用 WebSocket

# ✅ 优势
- 代码量少 80%
- 真正的后台执行
- 连接可断开重连
- 易于理解和维护
```

---

## 实施建议

### 立即行动

1. **删除 SSE 相关代码**
   - 删除 `async_sse_event_generator`
   - 删除 `/api/agent/chat` 端点
   - 只保留 WebSocket

2. **简化任务管理器**
   - 删除 `BackgroundTaskManager`
   - 删除 `EventBus`
   - 使用 `SimpleTaskManager`（100行代码）

3. **简化 Agent 执行器**
   - 删除 `AgentExecutor`
   - 直接在 WebSocket 中调用 Agent

### 代码清理

```bash
# 删除文件
rm backend/app/services/background_task_manager.py
rm backend/app/services/agent_executor.py

# 简化文件
# - ws_agent.py: 从 1257 行 → 300 行
```

---

## 为什么这是最佳实践？

### 1. 符合桌面应用特性

- ✅ 桌面应用可以保持 WebSocket 长连接
- ✅ 不需要 SSE（SSE 是为浏览器设计的）
- ✅ 连接断开可以重连，任务继续执行

### 2. 真正解决阻塞问题

- ✅ WebSocket 只负责消息收发（不阻塞）
- ✅ Agent 在后台运行（不占用连接）
- ✅ 其他 API 请求正常响应

### 3. 代码简洁易维护

- ✅ 核心代码 < 200 行
- ✅ 逻辑清晰，易于理解
- ✅ 没有过度抽象

### 4. 可扩展性好

- ✅ 可以轻松添加任务队列
- ✅ 可以添加任务优先级
- ✅ 可以添加任务持久化

---

## 总结

### 我之前的错误

1. **过度设计**：引入了不必要的复杂组件
2. **没有考虑桌面应用特性**：桌面应用不需要 SSE
3. **维护两套通信**：WebSocket 和 SSE 同时存在

### 正确的做法

1. **只用 WebSocket**：删除 SSE
2. **简单的任务管理器**：100 行代码搞定
3. **真正的后台任务**：不占用连接

### 下一步

你希望我：
1. **实施简化方案**：删除复杂代码，实现简洁版本
2. **保持当前方案**：虽然复杂，但已经实现了

我建议选择 **方案 1**，因为：
- 代码量减少 80%
- 更易维护
- 更符合桌面应用特性
- 真正解决阻塞问题

你觉得呢？

