# SECRET_KEY 同步指南

## 问题

当 `backend-server` 生成的 JWT token 在 `backend` 中验证失败时，通常是因为两个服务使用了不同的 `SECRET_KEY`。

错误信息：
```
Token解码失败: Signature verification failed.
```

## 解决方案

### 1. 确保两个服务使用相同的 SECRET_KEY

**backend-server** (`.env`):
```env
AINOVEL_SECRET_KEY=dev-secret-key-harrison
AINOVEL_ALGORITHM=HS256
```

**backend** (`.env`):
```env
AINOVEL_SECRET_KEY=dev-secret-key-harrison
AINOVEL_ALGORITHM=HS256
```

### 2. 验证配置

#### 方法 1: 检查环境变量文件

```bash
# 检查 backend-server
cd backend-server
grep AINOVEL_SECRET_KEY .env

# 检查 backend
cd ../backend
grep AINOVEL_SECRET_KEY .env
```

两个值必须**完全相同**。

#### 方法 2: 运行时验证

在开发模式下，backend 会在日志中打印 SECRET_KEY 的前 20 个字符：

```
使用SECRET_KEY: dev-secret-key-harri... (长度: 23)
```

确保两个服务打印的值一致。

### 3. 常见问题

#### 问题 1: 环境变量未加载

**症状**: 服务使用了默认的 SECRET_KEY 而不是 .env 文件中的值

**解决**: 
- 确保 `.env` 文件存在
- 确保服务正确加载了 `.env` 文件
- 重启服务

#### 问题 2: 环境变量名称不一致

**backend-server** 使用: `AINOVEL_SECRET_KEY`
**backend** 使用: `AINOVEL_SECRET_KEY`

确保两个服务都使用相同的环境变量名称。

#### 问题 3: 多个 .env 文件

如果存在 `.env.local` 文件，它会覆盖 `.env` 文件中的值。确保两个服务的 `.env.local` 文件（如果存在）也使用相同的 SECRET_KEY。

### 4. 快速修复

如果发现 SECRET_KEY 不一致，按以下步骤修复：

1. **统一 SECRET_KEY 值**

```bash
# 设置一个统一的 SECRET_KEY
SECRET_KEY="dev-secret-key-harrison"

# 更新 backend-server/.env
cd backend-server
sed -i '' "s/^AINOVEL_SECRET_KEY=.*/AINOVEL_SECRET_KEY=$SECRET_KEY/" .env

# 更新 backend/.env
cd ../backend
sed -i '' "s/^AINOVEL_SECRET_KEY=.*/AINOVEL_SECRET_KEY=$SECRET_KEY/" .env
```

2. **重启两个服务**

```bash
# 重启 backend-server
cd backend-server
./start.sh

# 重启 backend
cd ../backend
# 使用你的启动命令
```

3. **重新登录**

由于 SECRET_KEY 改变，旧的 token 将失效。用户需要重新登录以获取新的 token。

### 5. 生产环境注意事项

在生产环境中：

1. **使用强随机 SECRET_KEY**
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. **确保两个服务共享相同的 SECRET_KEY**
   - 使用环境变量管理工具（如 Kubernetes Secrets）
   - 使用配置管理服务
   - 确保部署流程中两个服务使用相同的配置

3. **不要将 SECRET_KEY 提交到版本控制**
   - 使用 `.env.example` 作为模板
   - 将 `.env` 添加到 `.gitignore`

## 验证步骤

1. 检查两个服务的 `.env` 文件中的 `AINOVEL_SECRET_KEY` 值
2. 重启两个服务
3. 在 backend-server 中登录获取 token
4. 使用该 token 访问 backend 的 API
5. 如果仍然失败，检查日志中的 SECRET_KEY 值

## 相关文件

- `backend-server/.env` - backend-server 环境变量配置
- `backend/.env` - backend 环境变量配置
- `backend-server/app/core/settings.py` - backend-server 配置读取
- `backend/app/core/settings.py` - backend 配置读取

