# Token 验证架构设计

## 问题背景

在微服务架构中，auth-service 作为独立的认证服务，如果要求所有接入服务都使用相同的 `SECRET_KEY`，会带来以下问题：

1. **安全风险**：密钥泄露影响所有服务
2. **部署复杂性**：需要在所有服务中同步配置相同的密钥
3. **架构耦合**：违背了微服务独立部署的原则
4. **密钥管理困难**：密钥轮换需要同时更新所有服务

## 解决方案

我们提供了两种 token 验证方式：

### 方式1：API 验证模式（推荐）

**工作原理：**
- auth-service 使用自己的 `SECRET_KEY` 签名 JWT token
- 其他服务通过调用 auth-service 的 `/api/users/verify-token` API 来验证 token
- 无需共享 `SECRET_KEY`

**优点：**
- ✅ 每个服务独立管理自己的密钥
- ✅ 更符合微服务架构原则
- ✅ 密钥泄露影响范围小
- ✅ 密钥轮换只需更新 auth-service
- ✅ 可以集中管理 token 撤销、黑名单等功能

**缺点：**
- ⚠️ 需要网络调用（但可以缓存结果）
- ⚠️ 依赖 auth-service 的可用性（可以降级处理）

**配置示例：**

```env
# 接入服务的 .env
AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
AINOVEL_VERIFY_MODE=api
```

**使用示例：**

```python
from ainovel_auth_sdk import create_auth_validator_from_env

# 自动使用 API 验证模式
auth_validator = create_auth_validator_from_env()

@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user)
):
    return {"user_id": current_user.id}
```

### 方式2：本地验证模式（不推荐）

**工作原理：**
- auth-service 使用 `SECRET_KEY` 签名 JWT token
- 其他服务使用相同的 `SECRET_KEY` 进行本地验证
- 需要共享 `SECRET_KEY`

**优点：**
- ✅ 无需网络调用，性能更好
- ✅ 不依赖 auth-service 的可用性

**缺点：**
- ❌ 需要共享密钥，安全风险高
- ❌ 密钥泄露影响所有服务
- ❌ 密钥轮换需要同时更新所有服务
- ❌ 不符合微服务独立部署原则

**配置示例：**

```env
# auth-service/.env
AINOVEL_SECRET_KEY=your-secret-key

# 接入服务的 .env
AINOVEL_SECRET_KEY=your-secret-key  # 必须与 auth-service 相同
AINOVEL_VERIFY_MODE=local
```

## API 端点

### POST /api/users/verify-token

验证 token 是否有效。

**请求格式：**

方式1（推荐）：通过 Authorization header
```
Authorization: Bearer <token>
```

方式2：通过请求体
```json
{
  "token": "<token>"
}
```

**响应格式：**

成功（200）：
```json
{
  "success": true,
  "message": "Token 有效",
  "data": {
    "id": "abc123",
    "email": "user@example.com",
    "name": "User Name",
    "is_active": true,
    "exp": 1234567890
  }
}
```

失败（401）：
```json
{
  "success": false,
  "message": "无效的 token",
  "code": 401
}
```

## SDK 使用

### 自动模式选择

SDK 会根据环境变量自动选择验证模式：

```python
from ainovel_auth_sdk import create_auth_validator_from_env

# 如果设置了 AINOVEL_AUTH_SERVICE_URL，自动使用 API 验证模式
# 否则使用本地验证模式（需要 AINOVEL_SECRET_KEY）
auth_validator = create_auth_validator_from_env()
```

### 手动指定模式

```python
from ainovel_auth_sdk import AuthValidator

# API 验证模式
auth_validator = AuthValidator(
    auth_service_url="http://localhost:8887",
    verify_mode="api"
)

# 本地验证模式
auth_validator = AuthValidator(
    secret_key="your-secret-key",
    verify_mode="local"
)
```

## 性能优化建议

### 1. Token 验证结果缓存

对于 API 验证模式，可以在客户端缓存验证结果：

```python
from functools import lru_cache
import time

# 简单的内存缓存（生产环境建议使用 Redis）
token_cache = {}

def get_cached_user(token: str):
    # 检查缓存
    if token in token_cache:
        cached_data, timestamp = token_cache[token]
        # 缓存 5 分钟
        if time.time() - timestamp < 300:
            return cached_data
    
    # 调用 API 验证
    user = auth_validator.verify_token(token)
    
    # 更新缓存
    token_cache[token] = (user, time.time())
    return user
```

### 2. 降级处理

如果 auth-service 不可用，可以降级为本地验证（如果配置了 SECRET_KEY）：

```python
try:
    user = auth_validator.verify_token(token)
except HTTPException as e:
    if e.status_code == 503:  # 服务不可用
        # 降级为本地验证
        if fallback_secret_key:
            # 使用本地验证
            pass
        else:
            raise
```

## 迁移指南

### 从本地验证模式迁移到 API 验证模式

1. **更新环境变量：**
   ```env
   # 删除或注释
   # AINOVEL_SECRET_KEY=your-secret-key
   
   # 添加
   AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
   AINOVEL_VERIFY_MODE=api
   ```

2. **更新代码（如果手动初始化）：**
   ```python
   # 旧代码
   auth_validator = AuthValidator(
       secret_key=os.getenv("AINOVEL_SECRET_KEY")
   )
   
   # 新代码
   auth_validator = AuthValidator(
       auth_service_url=os.getenv("AINOVEL_AUTH_SERVICE_URL"),
       verify_mode="api"
   )
   ```

3. **测试验证：**
   - 确保 auth-service 正常运行
   - 测试 token 验证功能
   - 检查性能影响（如有必要，添加缓存）

## 安全建议

1. **使用 HTTPS**：在生产环境中，确保 auth-service 使用 HTTPS
2. **速率限制**：在 auth-service 上配置速率限制，防止暴力破解
3. **Token 过期时间**：合理设置 token 过期时间
4. **Token 撤销**：实现 token 撤销机制（黑名单）
5. **监控和日志**：记录所有验证请求，监控异常行为

## 总结

推荐使用 **API 验证模式**，这样：
- auth-service 可以独立管理自己的 `SECRET_KEY`
- 其他服务无需共享密钥
- 更符合微服务架构原则
- 更安全，密钥泄露影响范围小

只有在以下情况下才考虑使用本地验证模式：
- 对性能要求极高，无法接受网络调用
- auth-service 不可用时的降级方案
- 特殊的安全要求

