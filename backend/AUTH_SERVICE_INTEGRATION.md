# Backend 接入 Auth-Service 说明

## 概述

Backend 服务已完全迁移到新的 auth-service 认证系统，使用统一的 `AuthValidator` 进行 token 验证。

## 主要变更

### 1. 认证模块重构

**旧方案**（已移除）:
- `app/api/deps.py` 中的手动 JWT 解码逻辑
- `OAuth2PasswordBearer` 依赖
- 直接使用 `jwt.decode()` 验证 token

**新方案**:
- 使用 `app/core/auth_validator.py` 中的 `AuthValidator`
- 统一的 token 验证逻辑
- 支持 token 撤销检查（Redis 黑名单）

### 2. 依赖注入更新

所有认证相关的依赖函数已更新：

```python
# 旧代码（已移除）
from app.api.deps import get_current_user, TokenUser

# 新代码（保持不变，但内部实现已更新）
from app.api.deps import get_current_user, TokenUser
```

**内部实现**:
- `get_current_user` → 使用 `auth_validator.get_current_user`
- `get_optional_current_user` → 使用 `auth_validator.get_optional_current_user`
- `get_current_user_id` → 使用 `auth_validator.get_current_user_id`
- `get_current_user_from_token_param` → 使用 `auth_validator.verify_token`

### 3. TokenUser 类型

`TokenUser` 现在从 `app.core.auth_validator` 导入：

```python
from app.core.auth_validator import TokenUser
# 或（向后兼容）
from app.api.deps import TokenUser
```

**TokenUser 属性**:
- `id: str` - 6位UUID字符串
- `email: Optional[str]` - 邮箱
- `name: Optional[str]` - 用户名

### 4. Token 撤销支持

新系统支持 token 撤销检查（通过 Redis 黑名单）：

- 登出时，token 会被加入 Redis 黑名单
- 验证 token 时，会自动检查黑名单
- 如果 Redis 不可用，会降级处理（记录警告但继续验证）

## 配置要求

### 环境变量

确保 `.env` 文件中配置了以下变量：

```bash
# JWT 密钥（必须与 auth-service 一致）
AINOVEL_SECRET_KEY=your-secret-key

# JWT 算法
AINOVEL_ALGORITHM=HS256

# Redis 配置（用于 token 撤销检查，可选）
REDIS_HOST=localhost
REDIS_PORT=6380  # 默认 6380，避免与系统 Redis 冲突
REDIS_PASSWORD=
REDIS_DB=0

# 或直接使用 REDIS_URL
# REDIS_URL=redis://localhost:6380/0
```

### Redis 配置

如果使用 Docker，确保 Redis 容器运行：

```bash
# 检查 Redis 容器
docker ps | grep redis

# 如果未运行，启动 Redis
docker-compose -f docker/docker-compose.dev.yml up -d redis
```

## 代码迁移指南

### 无需修改的代码

所有使用以下依赖的代码**无需修改**：

```python
from app.api.deps import (
    get_current_user,
    get_optional_current_user,
    get_current_user_id,
    get_current_user_from_token_param,
    TokenUser
)
```

### 已自动更新的功能

1. **Token 验证**: 自动使用新的 `AuthValidator`
2. **Token 撤销检查**: 自动检查 Redis 黑名单
3. **WebSocket 认证**: `verify_websocket_token` 已更新
4. **用户ID类型**: 所有 `user_id` 都是 `str` 类型（6位UUID）

### 注意事项

1. **不再查询数据库**: `TokenUser` 只从 token 中解析，不查询 backend 数据库
2. **用户数据在 auth-service**: 完整的用户数据存储在独立的 auth-service 数据库中
3. **Token 撤销**: 如果 Redis 不可用，token 撤销检查会降级（不影响服务运行）

## 测试

### 验证认证功能

```bash
# 1. 从 auth-service 获取 token
curl -X POST http://localhost:8887/api/users/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "password"}'

# 2. 使用 token 访问 backend API
TOKEN="your_access_token"
curl -X GET http://localhost:8000/api/works/list \
  -H "Authorization: Bearer $TOKEN"
```

### 验证 Token 撤销

```bash
# 1. 登录获取 token
TOKEN=$(curl -X POST http://localhost:8887/api/users/login ... | jq -r '.data.access_token')

# 2. 使用 token 访问 API（应该成功）
curl -X GET http://localhost:8000/api/users/me \
  -H "Authorization: Bearer $TOKEN"

# 3. 登出（撤销 token）
curl -X POST http://localhost:8887/api/users/logout \
  -H "Authorization: Bearer $TOKEN"

# 4. 再次使用 token 访问 API（应该失败 401）
curl -X GET http://localhost:8000/api/users/me \
  -H "Authorization: Bearer $TOKEN"
```

## 兼容性说明

### 向后兼容

- ✅ 所有现有的 API 端点无需修改
- ✅ 所有依赖注入函数签名保持不变
- ✅ `TokenUser` 类型和属性保持不变

### 不兼容的变更

- ❌ 不再支持从 backend 数据库查询用户
- ❌ `User` 模型不再用于认证（仅用于业务数据）
- ❌ 旧的 token 生成/验证函数已移除

## 故障排查

### 问题 1: Token 验证失败

**检查**:
1. `AINOVEL_SECRET_KEY` 是否与 auth-service 一致
2. Token 是否过期
3. Token 格式是否正确

### 问题 2: Redis 连接失败

**影响**: Token 撤销检查不可用，但不影响基本认证功能

**解决**: 
- 检查 Redis 服务是否运行
- 检查 Redis 配置是否正确
- 如果不需要 token 撤销，可以忽略此警告

### 问题 3: 用户ID类型错误

**检查**: 确保所有 `user_id` 相关代码使用 `str` 类型，而不是 `int`

## 下一步

1. 测试所有 API 端点
2. 验证 token 撤销功能
3. 更新相关文档
4. 部署到生产环境

