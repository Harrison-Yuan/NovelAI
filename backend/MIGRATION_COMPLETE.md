# Backend 认证系统迁移完成

## ✅ 迁移完成

Backend 服务已完全迁移到新的 auth-service 认证系统，所有旧代码已移除。

## 主要变更

### 1. 新增文件

- `app/core/auth_validator.py` - 统一的认证验证器（从 auth-service SDK 移植）

### 2. 更新的文件

- `app/api/deps.py` - 完全重构，使用新的 `auth_validator`
- `app/api/endpoints/ws_agent.py` - 更新 WebSocket token 验证
- `app/core/redis_client.py` - 更新 Redis 配置，支持环境变量和 6380 端口

### 3. 移除的代码

- ❌ 手动 JWT 解码逻辑
- ❌ `OAuth2PasswordBearer` 依赖
- ❌ 旧的 token 验证函数实现
- ❌ 数据库用户查询逻辑（认证相关）

## 向后兼容性

### ✅ 保持兼容

所有现有的 API 端点**无需修改**：

```python
# 这些代码保持不变
from app.api.deps import get_current_user, TokenUser

@app.get("/api/works")
async def get_works(
    current_user: TokenUser = Depends(get_current_user)
):
    return {"user_id": current_user.id}
```

### ✅ 函数签名不变

- `get_current_user()` - 签名不变，内部实现已更新
- `get_optional_current_user()` - 签名不变
- `get_current_user_id()` - 签名不变
- `get_current_user_from_token_param()` - 签名不变
- `TokenUser` - 类型和属性不变

## 新功能

### 1. Token 撤销检查

自动检查 Redis 黑名单，支持 token 撤销：

```python
# 登出后，token 会被撤销
# 验证时会自动检查黑名单
current_user = Depends(get_current_user)  # 自动检查撤销状态
```

### 2. 统一的验证逻辑

所有 token 验证都通过 `auth_validator`，确保一致性。

### 3. 更好的错误处理

统一的错误处理和日志记录。

## 配置要求

### 必需配置

```bash
# .env
AINOVEL_SECRET_KEY=your-secret-key  # 必须与 auth-service 一致
AINOVEL_ALGORITHM=HS256
```

### 可选配置（Token 撤销）

```bash
# Redis 配置（用于 token 撤销检查）
REDIS_HOST=localhost
REDIS_PORT=6380  # 默认 6380，避免与系统 Redis 冲突
REDIS_PASSWORD=
REDIS_DB=0

# 或
REDIS_URL=redis://localhost:6380/0
```

**注意**: 如果 Redis 不可用，token 撤销检查会降级（不影响基本认证功能）。

## 测试清单

- [ ] 测试所有需要认证的 API 端点
- [ ] 测试 WebSocket 连接
- [ ] 测试 token 撤销功能
- [ ] 验证用户ID类型（应为 `str`，6位UUID）
- [ ] 检查日志，确认无错误

## 注意事项

1. **不再查询数据库**: `TokenUser` 只从 token 中解析
2. **用户数据在 auth-service**: 完整的用户数据存储在独立的 auth-service 数据库中
3. **Redis 可选**: 如果 Redis 不可用，token 撤销检查会降级，但不影响基本功能

## 下一步

1. 测试所有功能
2. 部署到生产环境
3. 监控认证相关日志

