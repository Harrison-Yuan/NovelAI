# 无限循环问题分析

## 问题现象
- 请求登录接口后，前端接口无响应
- 后端日志显示无限循环，同一个请求被重复处理多次

## 根本原因

### 1. `_receive_factory` 实现错误 ⚠️

**问题代码**：
```python
def _receive_factory(self, body_bytes: bytes):
    async def receive():
        return {"type": "http.request", "body": body_bytes}
    return receive
```

**问题分析**：
- FastAPI/Starlette 的请求体读取机制会**多次调用** `request._receive()`
- 每次调用 `receive()` 都应该返回一部分数据，直到返回空数据 `{"type": "http.request", "body": b""}` 表示结束
- 当前的实现**每次调用都返回完整数据**，导致 `request.body()` 无法正确判断何时结束
- 这会导致 `request.body()` 陷入无限循环，不断尝试读取数据

### 2. 中间件执行顺序和请求体读取冲突

**执行流程**：
1. `SecurityMiddleware` → 不读取请求体 ✅
2. `RequestBodyMiddleware` → 读取 `request.body()` → 重置 `_receive` ⚠️
3. `AuditMiddleware` → 可能读取 `request.body()` → 再次重置 `_receive` ⚠️
4. `auth_proxy` → 读取 `request.body()` ⚠️

**问题**：
- 如果 `_receive_factory` 实现错误，每次重置后都会导致无限循环
- 多个中间件重复重置 `_receive`，可能互相覆盖，导致状态不一致

### 3. 请求体读取的正确机制

FastAPI/Starlette 的请求体读取流程：
```python
# 伪代码
async def read_body():
    chunks = []
    while True:
        message = await request._receive()
        if message["type"] == "http.request":
            chunks.append(message.get("body", b""))
            # 关键：如果没有更多数据，body 为空或消息结束
            if not message.get("more_body", True):
                break
    return b"".join(chunks)
```

**正确的 `_receive_factory` 实现**：
```python
def _receive_factory(self, body_bytes: bytes):
    _consumed = False  # 标记是否已消费
    
    async def receive():
        nonlocal _consumed
        if _consumed:
            # 已经消费过，返回空数据表示结束
            return {"type": "http.request", "body": b""}
        _consumed = True
        return {"type": "http.request", "body": body_bytes, "more_body": False}
    return receive
```

## 解决方案

### 方案1：修复 `_receive_factory`（推荐）

修改 `RequestBodyMiddleware` 和 `AuditMiddleware` 中的 `_receive_factory`：

```python
def _receive_factory(self, body_bytes: bytes):
    """创建请求体接收函数工厂，用于重置请求体"""
    _consumed = False
    
    async def receive():
        nonlocal _consumed
        if _consumed:
            # 已经消费过，返回空数据表示结束
            return {"type": "http.request", "body": b""}
        _consumed = True
        # 返回数据并标记没有更多数据
        return {"type": "http.request", "body": body_bytes, "more_body": False}
    return receive
```

### 方案2：避免重复读取请求体（当前已实现）

- `RequestBodyMiddleware` 读取并解析请求体，存储在 `request.state.json_body`
- `AuditMiddleware` 优先使用 `request.state.json_body`，避免重复读取
- `auth_proxy` 优先使用 `request.state.json_body`，避免重复读取

### 方案3：完全避免重置请求体

如果所有中间件和端点都使用 `request.state.json_body`，就不需要重置 `_receive`。

## 当前代码的问题点

1. **`main.py:75-79`** - `RequestBodyMiddleware._receive_factory` 实现错误
2. **`audit_middleware.py:176-180`** - `AuditMiddleware._receive_factory` 实现错误
3. **`auth_proxy.py:49`** - 如果 `request.state.json_body` 不存在，会尝试读取 `request.body()`，可能触发无限循环

## 修复建议

1. ✅ 修复 `_receive_factory` 实现，添加 `_consumed` 标记
2. ✅ 确保所有中间件和端点优先使用 `request.state.json_body`
3. ✅ 在 `auth_proxy` 中，如果 `request.state.json_body` 不存在，应该抛出错误而不是尝试读取 `request.body()`

