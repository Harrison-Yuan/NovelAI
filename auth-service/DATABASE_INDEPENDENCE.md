# Backend-Server 数据库独立性配置

## 概述

`auth-service` 是一个独立的用户鉴权服务，使用完全独立的数据库，与 `backend` 业务服务分离。这确保了：

1. **数据隔离**：用户认证数据与业务数据完全分离
2. **独立扩展**：可以独立扩展和部署认证服务
3. **安全性**：认证服务可以部署在不同的安全域中
4. **维护性**：认证逻辑和业务逻辑可以独立维护和升级

## 数据库配置

### 默认配置

`auth-service` 使用以下默认数据库配置：

- **数据库名称**: `ainovel_auth`
- **数据库用户**: `ainovel_auth`
- **数据库端口**: `5432`
- **数据库服务器**: `localhost` (开发环境) 或 `postgres` (Docker 环境)

### 环境变量配置

在 `.env` 文件中配置以下变量：

```env
# 数据库类型（必须使用 postgresql）
AINOVEL_DATABASE_TYPE=postgresql

# PostgreSQL 配置
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_PASSWORD=your_postgres_password
AINOVEL_POSTGRES_DB=ainovel_auth

# 或者直接使用完整的数据库URL
# AINOVEL_DATABASE_URL=postgresql://ainovel_auth:password@localhost:5432/ainovel_auth
```

### 代码中的配置

在 `app/core/settings.py` 中，默认值已设置为：

```python
POSTGRES_USER = settings.get("AINOVEL_POSTGRES_USER", "ainovel_auth", str)
POSTGRES_DB = settings.get("AINOVEL_POSTGRES_DB", "ainovel_auth", str)
```

## 数据库初始化

### 创建数据库和用户

在 PostgreSQL 中创建独立的数据库和用户：

```sql
-- 创建用户
CREATE USER ainovel_auth WITH PASSWORD 'your_secure_password';

-- 创建数据库
CREATE DATABASE ainovel_auth OWNER ainovel_auth;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE ainovel_auth TO ainovel_auth;
```

### 使用 Docker Compose

如果使用 Docker Compose，数据库会自动创建：

```bash
cd auth-service/docker
docker-compose -f docker-compose.prod.yml up -d
```

Docker Compose 会自动：
1. 创建 PostgreSQL 容器
2. 创建 `ainovel_auth` 数据库
3. 创建 `ainovel_auth` 用户
4. 初始化数据库结构

## 与 Backend 服务的区别

### Backend-Server（认证服务）

- **数据库**: `ainovel_auth`
- **用途**: 用户认证、注册、登录、密码重置、微信登录
- **表**: `users`（仅包含认证相关字段）
- **端口**: `8887`

### Backend（业务服务）

- **数据库**: `ainovel`（或其他业务数据库）
- **用途**: 小说创作、章节管理、角色管理等业务功能
- **表**: `works`, `chapters`, `characters` 等业务表
- **端口**: `8888`

## 数据迁移

### Alembic 迁移

`auth-service` 使用 Alembic 进行数据库迁移：

```bash
# 进入 auth-service 目录
cd auth-service

# 运行迁移
alembic upgrade head

# 创建新迁移
alembic revision --autogenerate -m "description"
```

### 迁移文件位置

迁移文件位于：`auth-service/alembic/versions/`

## 验证数据库独立性

### 检查数据库连接

```bash
# 连接到 auth-service 数据库
psql -h localhost -U ainovel_auth -d ainovel_auth

# 查看表
\dt

# 应该只看到认证相关的表（如 users）
```

### 检查配置

```python
# 在 Python 中验证配置
from app.core.settings import DATABASE_URL, POSTGRES_DB
print(f"Database URL: {DATABASE_URL}")
print(f"Database Name: {POSTGRES_DB}")
# 应该显示: ainovel_auth
```

## 安全建议

1. **使用强密码**: 为 `ainovel_auth` 用户设置强密码
2. **限制网络访问**: 在生产环境中，限制数据库只能从应用服务器访问
3. **定期备份**: 定期备份 `ainovel_auth` 数据库
4. **监控**: 监控数据库连接和性能指标
5. **加密**: 使用 SSL/TLS 连接数据库（生产环境）

## 故障排查

### 连接失败

1. 检查数据库是否运行：
   ```bash
   docker ps | grep postgres
   # 或
   systemctl status postgresql
   ```

2. 检查环境变量：
   ```bash
   cat .env | grep POSTGRES
   ```

3. 检查数据库日志：
   ```bash
   docker logs ainovel-auth-postgres
   ```

### 权限错误

确保 `ainovel_auth` 用户有足够的权限：

```sql
GRANT ALL PRIVILEGES ON DATABASE ainovel_auth TO ainovel_auth;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO ainovel_auth;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO ainovel_auth;
```

## 相关文档

- [环境变量配置示例](./env.example)
- [Docker Compose 配置](./docker/docker-compose.prod.yml)
- [部署说明](./部署说明.md)

