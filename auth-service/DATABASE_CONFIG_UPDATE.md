# Backend-Server 数据库配置更新总结

## 更新日期
2025-01-XX

## 更新目的
确保 `auth-service` 使用完全独立的数据库，与 `backend` 业务服务完全分离。

## 主要更改

### 1. 更新默认数据库配置

**文件**: `app/core/settings.py`

**更改前**:
```python
POSTGRES_USER = settings.get("AINOVEL_POSTGRES_USER", "ainovel", str)
POSTGRES_DB = settings.get("AINOVEL_POSTGRES_DB", "ainovel", str)
```

**更改后**:
```python
POSTGRES_USER = settings.get("AINOVEL_POSTGRES_USER", "ainovel_auth", str)  # 独立用户
POSTGRES_DB = settings.get("AINOVEL_POSTGRES_DB", "ainovel_auth", str)  # 独立数据库
```

### 2. 环境变量配置

**文件**: `env.example`

已正确配置独立的数据库：
```env
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_DB=ainovel_auth
```

### 3. Docker Compose 配置

**文件**: `docker/docker-compose.prod.yml`

已正确配置独立的数据库容器和网络：
- 容器名: `ainovel-auth-postgres`
- 数据库名: `ainovel_auth`
- 网络: `ainovel-auth-network`
- 数据卷: `ainovel-auth-postgres-data`

### 4. 文档更新

- ✅ 创建 `DATABASE_INDEPENDENCE.md` - 详细的数据库独立性说明
- ✅ 更新 `README.md` - 添加数据库独立性说明

## 数据库配置对比

| 服务 | 数据库名称 | 数据库用户 | 端口 | 用途 |
|------|-----------|-----------|------|------|
| **auth-service** | `ainovel_auth` | `ainovel_auth` | 5432 | 用户认证、登录、注册 |
| **backend** | `ainovel` | `ainovel` | 5432 | 业务功能（作品、章节等） |

## 验证步骤

### 1. 检查配置

```bash
cd auth-service
cat .env | grep POSTGRES
```

应该看到：
```
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_DB=ainovel_auth
```

### 2. 测试数据库连接

```python
from app.core.settings import DATABASE_URL, POSTGRES_DB
print(f"Database: {POSTGRES_DB}")  # 应该输出: ainovel_auth
print(f"URL: {DATABASE_URL}")     # 应该包含 ainovel_auth
```

### 3. 验证数据库独立性

```bash
# 连接到 auth-service 数据库
psql -h localhost -U ainovel_auth -d ainovel_auth

# 查看表（应该只有认证相关的表）
\dt

# 连接到 backend 数据库（如果存在）
psql -h localhost -U ainovel -d ainovel

# 查看表（应该只有业务相关的表）
\dt
```

## 迁移指南

如果之前 `auth-service` 使用的是 `ainovel` 数据库，需要迁移到 `ainovel_auth`：

### 1. 创建新数据库

```sql
-- 创建用户
CREATE USER ainovel_auth WITH PASSWORD 'your_secure_password';

-- 创建数据库
CREATE DATABASE ainovel_auth OWNER ainovel_auth;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE ainovel_auth TO ainovel_auth;
```

### 2. 迁移数据（如果需要）

```bash
# 导出旧数据库的用户表
pg_dump -h localhost -U ainovel -d ainovel -t users > users_backup.sql

# 导入到新数据库
psql -h localhost -U ainovel_auth -d ainovel_auth < users_backup.sql
```

### 3. 更新环境变量

```bash
# 在 .env 文件中更新
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_DB=ainovel_auth
AINOVEL_POSTGRES_PASSWORD=your_secure_password
```

### 4. 运行迁移

```bash
cd auth-service
alembic upgrade head
```

## 注意事项

1. **数据备份**: 在迁移前，请务必备份现有数据
2. **环境变量**: 确保所有环境（开发、测试、生产）都更新了环境变量
3. **Docker 部署**: 如果使用 Docker，确保 `docker-compose.prod.yml` 中的配置正确
4. **连接池**: 确保应用服务器可以访问新的数据库
5. **监控**: 迁移后监控应用日志，确保没有连接错误

## 相关文档

- [DATABASE_INDEPENDENCE.md](./DATABASE_INDEPENDENCE.md) - 详细的数据库独立性说明
- [env.example](./env.example) - 环境变量配置示例
- [docker/docker-compose.prod.yml](./docker/docker-compose.prod.yml) - Docker 配置

