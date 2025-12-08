# Token 401 错误排查指南

## 问题原因

前端使用两个不同的后端服务：
- **backend-server** (端口 8887) - 用于登录，生成 JWT token
- **backend** (端口 8888) - 用于业务 API，验证 JWT token

如果两个服务使用不同的 `SECRET_KEY`，会导致：
1. `backend-server` 使用 `SECRET_KEY_A` 生成 token
2. `backend` 使用 `SECRET_KEY_B` 验证 token
3. 验证失败，返回 401 错误

## 解决方案

### 1. 确保两个服务使用相同的 SECRET_KEY

**backend-server** 和 **backend** 都必须使用相同的 `AINOVEL_SECRET_KEY` 环境变量。

#### 检查方法：

```bash
# 检查 backend-server 的 SECRET_KEY
cd backend-server
grep AINOVEL_SECRET_KEY .env

# 检查 backend 的 SECRET_KEY
cd backend
grep AINOVEL_SECRET_KEY .env
```

#### 设置方法：

1. **开发环境**：在两个服务的 `.env` 文件中设置相同的值：
   ```bash
   # backend-server/.env
   AINOVEL_SECRET_KEY=your-shared-secret-key-here
   
   # backend/.env
   AINOVEL_SECRET_KEY=your-shared-secret-key-here
   ```

2. **生产环境**：确保 Docker 环境变量或系统环境变量中设置了相同的值。

### 2. 验证 Token 是否正确发送

打开浏览器开发者工具，检查：
1. **Network 标签**：查看请求的 `Authorization` 头
2. **Console 标签**：查看前端日志中的 token 信息

前端会在开发模式下输出：
```
🔑 API 请求携带 token: eyJhbGciOiJIUzI1NiIs...
```

### 3. 检查后端日志

查看后端服务的日志，确认：
1. Token 是否被正确接收
2. Token 验证失败的具体原因

```bash
# backend 服务日志
tail -f backend/logs/app_*.log | grep -i "token\|401\|unauthorized"
```

## 调试步骤

1. **确认 token 格式**：
   - Token 应该是 JWT 格式（三部分，用 `.` 分隔）
   - Authorization 头格式：`Bearer <token>`

2. **确认 token 来源**：
   - 登录后，token 应该从 `backend-server` 返回
   - 前端应该使用这个 token 访问 `backend` 的 API

3. **确认服务配置**：
   - 两个服务必须使用相同的 `SECRET_KEY`
   - 两个服务必须使用相同的 `ALGORITHM`（默认是 HS256）

## 常见错误

1. **SECRET_KEY 不匹配**：最常见的原因
2. **Token 过期**：检查 `ACCESS_TOKEN_EXPIRE_MINUTES` 配置
3. **Token 格式错误**：确保 Authorization 头格式正确
4. **CORS 问题**：确保后端允许携带 Authorization 头

## 快速修复

如果确认是 SECRET_KEY 不匹配，可以：

1. 生成一个新的共享 SECRET_KEY：
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. 在两个服务的 `.env` 文件中设置相同的值

3. 重启两个服务

