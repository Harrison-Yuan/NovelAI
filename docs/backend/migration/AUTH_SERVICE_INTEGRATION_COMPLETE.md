# Backend 接入 Auth-Service 完成说明

## ✅ 接入完成

Backend 业务API已成功接入新的 auth-service，使用 RS256 公钥/私钥方案进行 token 验证。

## 主要变更

### 1. SDK集成
- ✅ 已将 auth-service SDK 复制到 `backend/app/auth_sdk/`
- ✅ 支持 RS256 公钥/私钥验证（推荐）
- ✅ 支持自动从 auth-service 获取公钥

### 2. 认证模块更新
- ✅ `app/core/auth_validator.py` - 已更新为使用新SDK
- ✅ `app/api/deps.py` - 已使用新的 auth_validator
- ✅ `app/core/settings.py` - 已添加 auth-service 配置

### 3. 配置更新
- ✅ `docker/env.local.example` - 已添加 auth-service 配置示例
- ✅ `docker/env.prod.example` - 已添加 auth-service 配置示例

## 配置要求

### 环境变量（必需）

在 `.env` 或环境变量中配置：

```env
# Auth-Service URL（推荐使用RS256公钥/私钥方案）
AINOVEL_AUTH_SERVICE_URL=http://localhost:8887

# JWT算法（推荐RS256，使用公钥验证，无需共享密钥）
AINOVEL_ALGORITHM=RS256
```

### 可选配置

```env
# RSA公钥（可选，SDK会自动从auth-service获取）
# AINOVEL_PUBLIC_KEY=

# 兼容旧配置（不推荐，仅用于HS256算法）
# AINOVEL_SECRET_KEY=your-secret-key-here
```

## 使用方式

### 业务API代码（无需修改）

现有的业务API代码**无需修改**，继续使用：

```python
from app.api.deps import get_current_user, TokenUser

@app.get("/api/works")
async def get_works(
    current_user: TokenUser = Depends(get_current_user)
):
    # current_user.id 是6位UUID字符串
    works = get_user_works(current_user.id)
    return {"works": works}
```

### 验证流程（自动完成）

1. **用户请求业务API**
   ```
   GET /api/works
   Authorization: Bearer <token>
   ```

2. **SDK自动验证token**
   - 从Header提取token
   - 自动从auth-service获取公钥（首次）
   - 使用公钥本地验证token（RS256）
   - 返回TokenUser对象或401错误

3. **执行业务逻辑**
   - 使用 `current_user.id` 查询数据
   - 确保数据隔离

## 工作流程

```
用户登录 → Auth-Service → 返回token（RS256签名）
    ↓
前端携带token → Backend业务API
    ↓
SDK自动验证（使用公钥）
    ↓
验证成功 → 执行业务逻辑
```

## 优势

1. ✅ **无需共享密钥**：使用公钥验证，更安全
2. ✅ **自动管理**：SDK自动获取公钥，无需手动配置
3. ✅ **性能好**：本地验证，无网络调用
4. ✅ **向后兼容**：现有代码无需修改
5. ✅ **符合最佳实践**：与Auth0/AWS Cognito方案一致

## 验证接入

### 1. 检查配置

确保环境变量已配置：
```bash
echo $AINOVEL_AUTH_SERVICE_URL
echo $AINOVEL_ALGORITHM
```

### 2. 测试token验证

启动backend服务后，使用有效的token测试API：
```bash
curl -H "Authorization: Bearer <token>" http://localhost:8000/api/works
```

### 3. 检查日志

查看backend日志，确认：
- SDK成功从auth-service获取公钥
- Token验证成功
- 业务逻辑正常执行

## 故障排查

### 问题1：无法连接到auth-service

**症状**：启动时错误 "无法从auth-service获取公钥"

**解决**：
1. 检查 `AINOVEL_AUTH_SERVICE_URL` 是否正确
2. 确保auth-service正在运行
3. 检查网络连接

### 问题2：Token验证失败

**症状**：API返回401错误

**解决**：
1. 检查token是否有效（从auth-service获取新token）
2. 检查auth-service是否使用RS256算法
3. 检查公钥是否正确获取

### 问题3：用户ID格式错误

**症状**：错误 "用户ID长度不正确"

**解决**：
1. 确保使用新版本的auth-service（6位UUID）
2. 重新登录获取新格式的token

## 迁移完成

✅ Backend已完全接入新的auth-service
✅ 使用RS256公钥/私钥方案
✅ 现有业务代码无需修改
✅ 配置简单，只需一个URL





