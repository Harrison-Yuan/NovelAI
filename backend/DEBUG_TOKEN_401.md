# Token 401 错误调试指南

## 问题描述

当前登录的用户无法通过业务后端（backend）的鉴权，返回 401 错误。

## 可能的原因

### 1. SECRET_KEY 不一致 ✅ 已确认一致
- `backend`: `dev-secret-key-harrison`
- `auth-service`: `dev-secret-key-harrison`

### 2. 数据库不同步 ⚠️ 需要检查
- 两个服务都使用 `ainovel` 数据库
- 但用户可能只在 `auth-service` 的数据库中创建
- `backend` 验证 token 时，根据用户ID查找，但可能找不到

### 3. Token 格式问题 ⚠️ 需要检查
- Token 中的 `sub` 字段应该是用户ID（字符串格式）
- `auth-service` 生成 token 时使用: `data={"sub": str(user.id)}`
- `backend` 验证时应该能正确解析

## 调试步骤

### 1. 检查 Token 内容

在浏览器控制台中，获取当前 token：
```javascript
localStorage.getItem('authToken')
```

然后使用调试脚本验证：
```bash
cd backend
python debug_token_auth.py <your-token>
```

### 2. 检查后端日志

查看 `backend` 服务的日志：
```bash
tail -f backend/logs/app_*.log | grep -i "token\|401\|用户\|sub"
```

关键日志信息：
- Token 解码是否成功
- `sub` 字段的值
- 是否找到用户
- 如果未找到，数据库中有哪些用户

### 3. 检查用户数据

确认用户在两个服务的数据库中是否存在：

```sql
-- 连接到 ainovel 数据库
-- 检查用户表
SELECT id, email, name FROM users;
```

### 4. 验证 Token 生成

确认 `auth-service` 生成 token 时使用的用户ID：

查看 `auth-service` 的登录日志，确认：
- 登录成功的用户ID
- Token 中的 `sub` 字段值

## 解决方案

### 方案 1: 确保用户数据同步（推荐）

如果两个服务使用不同的数据库，需要：
1. 确保两个服务使用相同的数据库
2. 或者，在用户注册/登录时，同步用户数据到两个数据库

### 方案 2: 使用邮箱而不是用户ID

修改 token 生成逻辑，使用邮箱而不是用户ID：
- `auth-service` 生成 token: `data={"sub": user.email}`
- `backend` 验证时按邮箱查找用户

**注意**：这需要两个服务的用户表中有相同的邮箱数据。

### 方案 3: 共享用户表

如果两个服务使用同一个数据库，确保：
1. 两个服务都使用相同的数据库连接
2. 用户表结构一致
3. 用户数据在同一张表中

## 当前配置

### 数据库配置

**backend**:
- `DATABASE_URL`: `postgresql://ainovel:ainovel_dev_password@localhost:5432/ainovel`

**auth-service**:
- `DATABASE_TYPE`: `postgresql`
- `POSTGRES_DB`: `ainovel`
- `POSTGRES_SERVER`: `localhost`

两个服务都使用 `ainovel` 数据库，所以用户数据应该是共享的。

## 增强的日志输出

已增强 `backend/app/api/deps.py` 中的日志输出，现在会显示：
- Token 解码过程
- SECRET_KEY 信息（前20字符）
- `sub` 字段的值和类型
- 用户查找过程
- 如果未找到用户，会列出数据库中的所有用户

## 下一步

1. 运行调试脚本检查 token
2. 查看后端日志，确认具体的错误信息
3. 检查数据库中是否有对应的用户
4. 根据日志信息确定问题原因

