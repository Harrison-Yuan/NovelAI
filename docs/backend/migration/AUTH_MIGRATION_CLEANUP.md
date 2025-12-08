# 认证功能迁移清理说明

## 概述

业务后端（backend）的登录、注册、密码重置等认证功能已迁移到独立的认证服务（auth-service）。本文档记录了清理的内容和注意事项。

## 已清理的内容

### 1. API 端点（users.py）

以下端点已标记为 `410 Gone`，返回迁移提示：

- ✅ `/api/users/register` - 用户注册
- ✅ `/api/users/login` - 用户登录
- ✅ `/api/users/verify-email` - 发送邮箱验证码
- ✅ `/api/users/forgot-password` - 忘记密码
- ✅ `/api/users/reset-password` - 重置密码
- ✅ `/api/users/wechat/qrcode` - 创建微信登录二维码
- ✅ `/api/users/wechat/status/{session_id}` - 获取微信登录状态
- ✅ `/api/users/wechat/callback` - 微信登录回调
- ✅ `/api/users/wechat/confirm` - 确认微信登录

### 2. 保留的端点

以下端点仍然保留，因为它们是业务功能的一部分：

- ✅ `/api/users/me` - 获取当前用户信息（需要 token 验证）
- ✅ `/api/users/logout` - 用户登出（仅返回成功响应）
- ✅ `/api/users/test` - 测试端点

### 3. 已注释的导入

以下导入已注释，因为相关功能已迁移：

- `get_verification_service` - 验证码服务
- `get_email_service` - 邮件服务
- `get_password_hash` - 密码哈希
- `verify_password` - 密码验证

### 4. 已删除的 Pydantic 模型

以下模型已删除（不再使用）：

- `EmailVerificationRequest`
- `EmailVerificationCode`
- `ForgotPasswordRequest`
- `ResetPasswordRequest`

## 保留的内容

### 1. User 模型

`User` 模型**必须保留**，因为：
- 其他表（如 `Work`）有外键引用 `users.id`
- 业务逻辑需要查询用户信息
- Token 验证需要根据用户 ID 查找用户

### 2. Token 验证逻辑

以下函数**必须保留**，因为业务 API 需要验证 token：

- `get_current_user()` - 从 token 获取当前用户
- `get_optional_current_user()` - 可选的用户验证
- `oauth2_scheme` - OAuth2 密码流认证

**注意**：虽然 token 是从 `auth-service` 生成的，但 `backend` 需要使用相同的 `SECRET_KEY` 来验证 token。

### 3. JWT 相关函数

以下函数**可能仍在使用**，需要检查：

- `create_access_token()` - 在 `app/core/security.py` 和 `app/utils/auth.py` 中
- `create_refresh_token()` - 在 `app/core/security.py` 中
- `decode_token()` - 在 `app/core/security.py` 中

**建议**：如果这些函数只在已迁移的端点中使用，可以考虑删除或标记为废弃。

## 需要检查的地方

### 1. 密码相关函数的使用

检查以下文件是否还在使用密码相关函数：

- `app/utils/auth.py` - `get_password_hash()`, `verify_password()`
- `app/core/security.py` - `get_password_hash()`, `verify_password()`
- `app/services/wechat_login_service.py` - 可能还在创建用户时使用

### 2. Token 创建函数的使用

检查以下文件是否还在使用 token 创建函数：

- `app/core/security.py` - `create_access_token()`, `create_refresh_token()`
- `app/utils/auth.py` - `create_access_token()`
- `app/services/wechat_login_service.py` - 可能还在生成 token

### 3. 微信登录服务

`app/services/wechat_login_service.py` 可能还在使用：
- 用户创建逻辑
- Token 生成逻辑
- 密码哈希

**建议**：如果微信登录已迁移到 `auth-service`，可以考虑删除此服务。

## 数据库迁移

### User 表

`users` 表**必须保留**，因为：
- 其他表有外键引用
- 业务逻辑需要查询用户信息

但是可以考虑：
- 将 `password` 字段标记为可选（如果不再需要）
- 添加注释说明密码管理已迁移到 `auth-service`

### 迁移脚本

如果需要清理 `password` 字段，可以创建 Alembic 迁移：

```python
# alembic/versions/xxxx_remove_password_field.py
def upgrade():
    # 注意：不要删除 password 字段，因为可能有历史数据
    # 可以考虑将其改为可选字段
    pass

def downgrade():
    pass
```

## 配置要求

### SECRET_KEY

**重要**：`backend` 和 `auth-service` **必须使用相同的 `SECRET_KEY`**，否则 token 验证会失败。

确保两个服务的 `.env` 文件中都设置了相同的值：

```bash
# backend/.env
AINOVEL_SECRET_KEY=your-shared-secret-key-here

# auth-service/.env
AINOVEL_SECRET_KEY=your-shared-secret-key-here
```

## 前端更新

前端应该：
- 使用 `auth-service` (端口 8887) 进行登录、注册等认证操作
- 使用 `backend` (端口 8888) 进行业务 API 调用
- 确保两个服务使用相同的 `SECRET_KEY` 生成的 token 可以在两个服务间共享

## 测试建议

1. **测试已迁移的端点**：确认返回 410 状态码和迁移提示
2. **测试保留的端点**：确认 `/api/users/me` 和 `/api/users/logout` 正常工作
3. **测试 token 验证**：确认从 `auth-service` 获取的 token 可以在 `backend` 中验证
4. **测试业务 API**：确认所有业务 API 的 token 验证正常工作

## 后续工作

1. ✅ 删除登录、注册等端点（已完成）
2. ⏳ 检查并清理密码相关函数（如果不再使用）
3. ⏳ 检查并清理 token 创建函数（如果不再使用）
4. ⏳ 检查并清理微信登录服务（如果已迁移）
5. ⏳ 更新文档和注释

## 注意事项

1. **不要删除 User 模型**：其他表有外键引用
2. **不要删除 token 验证逻辑**：业务 API 需要验证 token
3. **确保 SECRET_KEY 一致**：两个服务必须使用相同的密钥
4. **保留用户查询功能**：业务逻辑可能需要查询用户信息

