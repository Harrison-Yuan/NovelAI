# 日志使用指南

项目使用 **loguru** 作为日志库，提供更好的性能和开发体验。

## 基本使用

### 在任何模块中使用

```python
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 基本日志
logger.debug("调试信息")
logger.info("普通信息")
logger.warning("警告信息")
logger.error("错误信息")
logger.critical("严重错误")

# 记录异常（自动包含堆栈信息）
try:
    1 / 0
except Exception as e:
    logger.exception("发生了异常")  # 推荐
    # 或
    logger.error(f"错误: {e}")
```

### 结构化日志

```python
# 添加上下文信息
logger.bind(user_id=123, request_id="abc").info("用户登录")

# 输出: ... | user_id=123 request_id=abc | 用户登录

# 记录字典
user_data = {"name": "张三", "age": 25}
logger.info(f"用户数据: {user_data}")
```

### 性能日志

```python
import time

# 方式1: 手动计时
start = time.time()
# ... 执行操作 ...
logger.info(f"操作耗时: {time.time() - start:.2f}秒")

# 方式2: 使用装饰器（需要自己实现）
from functools import wraps

def log_time(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start = time.time()
        result = await func(*args, **kwargs)
        logger.info(f"{func.__name__} 耗时: {time.time() - start:.2f}秒")
        return result
    return wrapper

@log_time
async def slow_function():
    await asyncio.sleep(1)
```

## 日志级别

| 级别 | 使用场景 |
|------|----------|
| DEBUG | 详细的调试信息，仅开发环境 |
| INFO | 一般信息，如操作成功、状态变更 |
| WARNING | 警告信息，如参数不合法但可处理 |
| ERROR | 错误信息，如操作失败 |
| CRITICAL | 严重错误，如系统崩溃 |

## 日志输出

### 开发环境
- **控制台**: 彩色输出，包含完整堆栈和变量值
- **文件**: `logs/app_YYYY-MM-DD.log`
- **错误文件**: `logs/error_YYYY-MM-DD.log`

### 生产环境
- **控制台**: 简洁输出
- **文件**: `logs/app_YYYY-MM-DD.log`（每天轮转）
- **错误文件**: `logs/error_YYYY-MM-DD.log`（100MB轮转）
- **JSON文件**: `logs/app_json_YYYY-MM-DD.log`（用于日志分析）

## 最佳实践

### 1. 使用合适的日志级别

```python
# ✅ 好的做法
logger.info("用户登录成功", extra={"user_id": user.id})
logger.warning(f"登录失败次数过多: {attempts}")
logger.error(f"数据库连接失败: {str(e)}")

# ❌ 不好的做法
logger.info(f"调试变量: {some_var}")  # 应该用 debug
logger.error("用户登录成功")  # 不是错误
```

### 2. 记录关键操作

```python
# API 端点
@router.post("/users")
async def create_user(user: UserCreate):
    logger.info(f"创建用户请求: email={user.email}")
    try:
        new_user = await user_service.create(user)
        logger.info(f"用户创建成功: user_id={new_user.id}")
        return new_user
    except Exception as e:
        logger.exception(f"用户创建失败: {str(e)}")
        raise
```

### 3. 避免敏感信息

```python
# ❌ 不要记录密码、token 等敏感信息
logger.info(f"用户登录: password={password}")  # 危险！

# ✅ 只记录必要信息
logger.info(f"用户登录: email={email}")
```

### 4. 使用上下文管理

```python
# 为一组操作添加上下文
with logger.contextualize(request_id=request_id, user_id=user_id):
    logger.info("开始处理请求")
    # ... 处理逻辑 ...
    logger.info("请求处理完成")
# 所有日志都会包含 request_id 和 user_id
```

### 5. 异常处理

```python
# ✅ 推荐：使用 exception() 自动记录堆栈
try:
    result = await some_operation()
except ValueError as e:
    logger.exception("参数错误")  # 自动包含堆栈
    raise
except Exception as e:
    logger.exception("未知错误")
    raise

# ❌ 不推荐：手动记录异常
try:
    result = await some_operation()
except Exception as e:
    logger.error(f"错误: {str(e)}")  # 丢失了堆栈信息
```

## 在服务中使用

```python
# app/services/user_service.py
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class UserService:
    async def create_user(self, user_data: dict):
        logger.info(f"创建用户: {user_data.get('email')}")
        
        try:
            # 验证
            logger.debug(f"验证用户数据: {user_data}")
            
            # 创建
            user = await self.db.create(user_data)
            logger.info(f"用户创建成功: user_id={user.id}")
            
            return user
        except Exception as e:
            logger.exception("用户创建失败")
            raise
```

## 在中间件中使用

```python
# app/middlewares/logging_middleware.py
from app.core.logging_config import get_logger
from starlette.middleware.base import BaseHTTPMiddleware
import time

logger = get_logger(__name__)

class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start_time = time.time()
        
        # 记录请求
        logger.info(
            f"请求开始: {request.method} {request.url.path}",
            extra={
                "method": request.method,
                "path": request.url.path,
                "client": request.client.host
            }
        )
        
        response = await call_next(request)
        
        # 记录响应
        duration = time.time() - start_time
        logger.info(
            f"请求完成: {request.method} {request.url.path} - "
            f"状态码: {response.status_code} - 耗时: {duration:.2f}s"
        )
        
        return response
```

## 日志查看

### 实时查看日志

```bash
# 查看所有日志
tail -f logs/app_*.log

# 只看错误
tail -f logs/error_*.log

# 过滤特定内容
tail -f logs/app_*.log | grep "ERROR"
```

### 日志分析

```bash
# 统计错误数量
grep "ERROR" logs/app_*.log | wc -l

# 查找特定用户的日志
grep "user_id=123" logs/app_*.log

# 查看最近的错误
tail -100 logs/error_*.log
```

## 配置调整

如需调整日志配置，编辑 `app/core/logging_config.py`:

```python
# 修改日志保留时间
retention="30 days"  # 改为 "7 days"

# 修改轮转大小
rotation="100 MB"  # 改为 "50 MB"

# 修改日志级别
level="INFO"  # 改为 "DEBUG"
```

## 性能考虑

loguru 已经过优化，但仍需注意：

1. **避免在循环中大量记录** - 会影响性能
2. **生产环境使用 INFO 级别** - 不要用 DEBUG
3. **大对象使用延迟格式化** - `logger.info(f"{large_obj}")` 改为 `logger.opt(lazy=True).info(lambda: f"{large_obj}")`

## 与标准 logging 对比

| 特性 | logging | loguru |
|------|---------|--------|
| 配置复杂度 | 高 | 低 |
| 彩色输出 | 需要额外库 | 内置 |
| 异常追踪 | 基本 | 详细 |
| 日志轮转 | 需要配置 | 内置 |
| 性能 | 一般 | 更好 |
| 异步支持 | 有限 | 完整 |

## 更多信息

- [loguru 官方文档](https://loguru.readthedocs.io/)
- [FastAPI 日志最佳实践](https://fastapi.tiangolo.com/tutorial/logging/)

