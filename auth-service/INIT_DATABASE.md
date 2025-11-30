# Backend-Server 数据库初始化指南

## 概述

`auth-service` 使用独立的 PostgreSQL 数据库 `ainovel_auth`。在首次运行服务之前，需要先创建数据库和用户。

## 快速开始

### 方法 1: 使用初始化脚本（推荐）

```bash
cd auth-service

# 设置环境变量（可选，脚本会使用默认值）
export POSTGRES_HOST=localhost
export POSTGRES_PORT=5432
export POSTGRES_ADMIN_USER=postgres
export POSTGRES_ADMIN_PASSWORD=your_postgres_password
export POSTGRES_USER=ainovel_auth
export POSTGRES_PASSWORD=your_secure_password
export POSTGRES_DB=ainovel_auth

# 运行初始化脚本
bash scripts/init_database.sh
```

### 方法 2: 使用 SQL 脚本

```bash
# 编辑 scripts/init_database.sql，修改用户和数据库名称（如果需要）
# 然后运行：
psql -h localhost -U postgres -f scripts/init_database.sql
```

### 方法 3: 手动创建

```sql
-- 连接到 PostgreSQL（以 postgres 用户身份）
psql -h localhost -U postgres

-- 创建用户
CREATE USER ainovel_auth WITH PASSWORD 'your_secure_password';

-- 创建数据库
CREATE DATABASE ainovel_auth OWNER ainovel_auth;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE ainovel_auth TO ainovel_auth;

-- 连接到新数据库
\c ainovel_auth

-- 授予 schema 权限
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO ainovel_auth;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO ainovel_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO ainovel_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO ainovel_auth;
```

## 创建表结构

数据库和用户创建完成后，表结构会在应用启动时自动创建，或者可以手动运行：

```bash
cd auth-service

# 方法 1: 使用 Python 脚本
python scripts/init_db.py

# 方法 2: 在 Python 中直接调用
python -c "from app.db.session import init_db; init_db()"
```

## 配置环境变量

确保 `.env` 文件中的数据库配置正确：

```env
AINOVEL_DATABASE_TYPE=postgresql
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_PASSWORD=your_secure_password
AINOVEL_POSTGRES_DB=ainovel_auth
```

## 使用 Docker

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

## 验证

### 检查数据库连接

```bash
psql -h localhost -U ainovel_auth -d ainovel_auth
```

### 检查表是否创建

```sql
\dt
```

应该看到 `users` 表。

### 检查应用日志

启动应用后，查看日志应该看到：

```
✓ 数据库连接成功
✓ 数据库表创建完成
已创建的表: users
```

## 故障排查

### 错误: password authentication failed

**原因**: 数据库用户不存在或密码不正确

**解决**:
1. 检查用户是否存在: `psql -h localhost -U postgres -c "\du"`
2. 如果不存在，运行初始化脚本创建用户
3. 如果存在但密码错误，重置密码: `ALTER USER ainovel_auth WITH PASSWORD 'new_password';`

### 错误: database does not exist

**原因**: 数据库未创建

**解决**: 运行初始化脚本或手动创建数据库

### 错误: permission denied

**原因**: 用户没有足够的权限

**解决**: 确保授予了所有必要的权限（见上面的 SQL 脚本）

### 错误: connection refused

**原因**: PostgreSQL 服务未运行

**解决**:
```bash
# 检查服务状态
systemctl status postgresql
# 或
docker ps | grep postgres

# 启动服务
systemctl start postgresql
# 或
docker-compose up -d postgres
```

## 安全建议

1. **使用强密码**: 为 `ainovel_auth` 用户设置强密码
2. **限制网络访问**: 在生产环境中，限制数据库只能从应用服务器访问
3. **定期备份**: 定期备份 `ainovel_auth` 数据库
4. **监控**: 监控数据库连接和性能指标

## 相关文档

- [DATABASE_INDEPENDENCE.md](./DATABASE_INDEPENDENCE.md) - 数据库独立性说明
- [env.example](./env.example) - 环境变量配置示例
- [docker/docker-compose.prod.yml](./docker/docker-compose.prod.yml) - Docker 配置

