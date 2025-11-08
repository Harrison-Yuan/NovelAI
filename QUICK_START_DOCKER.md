# 🚀 AINovel 快速启动指南 (Docker 基础服务)

本指南帮助你使用 Docker 基础服务快速启动项目。

## 📋 前置要求

- ✅ Docker 和 Docker Compose
- ✅ Python 3.12+
- ✅ [uv](https://github.com/astral-sh/uv) 包管理器

## 🎯 一键启动 (全自动)

### 推荐方式: 完全自动化

```bash
# 1. 启动基础服务 (自动等待所有服务就绪)
backend/scripts/start-services.sh

# 2. 启动后端应用 (自动执行数据库迁移和初始化)
cd backend
scripts/start_backend.sh
```

**自动完成的任务:**
- ✅ 启动 Docker 基础服务
- ✅ 等待所有服务健康检查通过
- ✅ 自动创建 PostgreSQL 数据库和扩展
- ✅ 自动创建 MinIO buckets
- ✅ 自动执行数据库迁移 (Alembic)
- ✅ 自动初始化 DeepSeek 模板
- ✅ 检查服务连接状态
- ✅ 启动后端应用

**优点:**
- 🚀 无需手动执行任何初始化命令
- 🔍 自动检查基础服务状态
- ✅ 自动验证服务健康状态
- 📊 显示完整的服务信息

### 方式二: 分步查看 (用于调试)

```bash
# 1. 启动基础服务 (会自动等待就绪)
backend/scripts/start-services.sh

# 2. 检查服务状态 (可选)
backend/scripts/check-services.sh

# 3. 启动后端应用 (会自动执行迁移)
cd backend
scripts/start_backend.sh
```

**注意:** 不再需要手动执行 `alembic upgrade head`，`start_backend.sh` 会自动执行!

## 🐳 Docker 基础服务说明

启动 `start-services.sh` 会自动创建以下服务:

### 核心服务

| 服务 | 端口 | 自动初始化 | 说明 |
|------|------|-----------|------|
| **PostgreSQL** | 5432 | ✅ 创建数据库和扩展 | 主数据库 |
| **MinIO** | 9000, 9001 | ✅ 创建 buckets | 对象存储 |
| **Redis** | 6379 | ✅ 配置持久化 | 缓存服务 |
| **MailHog** | 1025, 8025 | ✅ 即开即用 | 邮件测试 |

### 自动初始化详情

#### PostgreSQL
```sql
-- 自动执行 docker/postgres/init-scripts/01-init-database.sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
SET timezone = 'UTC';
```

#### MinIO
```bash
# 自动创建以下 buckets:
- ainovel-public   (公开读取)
- ainovel-private  (私有)
```

#### Redis
```bash
# 自动配置:
- 持久化: AOF + RDB
- 内存限制: 512MB
- 淘汰策略: allkeys-lru
```

## 🔧 配置文件

### 创建 .env 文件

```bash
cd backend
cp .env.docker.example .env
```

### 默认配置 (无需修改即可使用)

```bash
# PostgreSQL (连接到 Docker 服务)
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_dev_password
AINOVEL_POSTGRES_DB=ainovel

# MinIO (连接到 Docker 服务)
AINOVEL_MINIO_ENDPOINT=localhost
AINOVEL_MINIO_PORT=9000
AINOVEL_MINIO_ACCESS_KEY=minioadmin
AINOVEL_MINIO_SECRET_KEY=minioadmin123
AINOVEL_MINIO_SECURE=false

# Redis (连接到 Docker 服务)
REDIS_HOST=localhost
REDIS_PORT=6379

# MailHog (连接到 Docker 服务)
AINOVEL_SMTP_SERVER=localhost
AINOVEL_SMTP_PORT=1025
```

## 📊 验证服务运行

### 方法 1: 使用检查脚本

```bash
backend/scripts/check-services.sh
```

**输出示例:**
```
🔍 检查 Docker 基础服务状态

✅ Docker 运行正常

检查 PostgreSQL...
  状态: running
  健康: healthy
  端口: 5432
  连接: ✅ 可访问

检查 MinIO...
  状态: running
  健康: healthy
  端口: 9000, 9001
  连接: ✅ 可访问

检查 Redis...
  状态: running
  端口: 6379
  连接: ✅ 可访问

检查 MailHog...
  状态: running
  端口: 1025, 8025
  连接: ✅ 可访问

✅ 所有基础服务运行正常
```

### 方法 2: 手动验证

```bash
# 检查容器状态
docker ps --filter "name=ainovel-"

# 测试 PostgreSQL
docker exec -it ainovel-postgres psql -U ainovel -d ainovel -c "SELECT version();"

# 测试 Redis
docker exec -it ainovel-redis redis-cli ping

# 测试 MinIO buckets
docker exec -it ainovel-minio mc ls myminio/
```

### 方法 3: 访问管理界面

- **MinIO Console:** http://localhost:9001
  - 用户名: `minioadmin`
  - 密码: `minioadmin123`
  
- **MailHog UI:** http://localhost:8025
  
- **API 文档:** http://localhost:8000/docs (应用启动后)

## 🎮 常用命令

### 启动/停止服务

```bash
# 启动所有服务
backend/scripts/start-services.sh

# 停止所有服务
backend/scripts/start-services.sh stop

# 重启服务
backend/scripts/start-services.sh restart

# 查看服务状态
backend/scripts/start-services.sh status

# 查看服务日志
backend/scripts/start-services.sh logs
```

### 数据库操作

```bash
# 连接到 PostgreSQL
docker exec -it ainovel-postgres psql -U ainovel -d ainovel

# 运行数据库迁移
cd backend
uv run alembic upgrade head

# 创建新迁移
uv run alembic revision --autogenerate -m "description"

# 备份数据库
docker exec ainovel-postgres pg_dump -U ainovel ainovel > backup_$(date +%Y%m%d).sql
```

### MinIO 操作

```bash
# 查看 buckets
docker exec ainovel-minio mc ls myminio/

# 查看 bucket 内容
docker exec ainovel-minio mc ls myminio/ainovel-public/

# 手动创建 bucket
docker exec ainovel-minio mc mb myminio/new-bucket
```

### Redis 操作

```bash
# 连接到 Redis
docker exec -it ainovel-redis redis-cli

# 查看 Redis 信息
docker exec ainovel-redis redis-cli INFO

# 清空 Redis
docker exec ainovel-redis redis-cli FLUSHALL
```

## 🔍 故障排除

### 问题 1: 服务未启动

```bash
# 检查 Docker 是否运行
docker info

# 查看容器日志
docker logs ainovel-postgres
docker logs ainovel-minio
docker logs ainovel-redis
```

### 问题 2: 端口冲突

如果端口被占用,可以修改 `docker-compose.services.yml`:

```yaml
ports:
  - "5433:5432"  # 使用其他端口
```

然后更新 `.env` 文件中的端口配置。

### 问题 3: 健康检查失败

```bash
# 等待服务完全启动 (通常需要 30-60 秒)
sleep 30

# 重新检查
backend/scripts/check-services.sh

# 如果仍然失败,重启服务
backend/scripts/start-services.sh restart
```

### 问题 4: MinIO buckets 未创建

```bash
# 手动运行初始化
docker exec ainovel-minio mc alias set myminio http://localhost:9000 minioadmin minioadmin123
docker exec ainovel-minio mc mb myminio/ainovel-public --ignore-existing
docker exec ainovel-minio mc mb myminio/ainovel-private --ignore-existing
docker exec ainovel-minio mc anonymous set download myminio/ainovel-public
```

### 问题 5: 数据库连接失败

```bash
# 检查环境变量
cat backend/.env | grep POSTGRES

# 测试连接
docker exec -it ainovel-postgres pg_isready -U ainovel

# 查看数据库日志
docker logs ainovel-postgres --tail 50
```

## 🧹 清理和重置

### 停止服务但保留数据

```bash
backend/scripts/start-services.sh stop
```

### 完全重置 (删除所有数据)

```bash
# ⚠️ 警告: 这会删除所有数据!
cd /path/to/novel
docker compose -f docker-compose.services.yml down -v

# 重新启动
backend/scripts/start-services.sh
```

### 仅清理特定服务数据

```bash
# 停止服务
backend/scripts/start-services.sh stop

# 删除特定数据卷
docker volume rm ainovel-postgres-data
# 或
docker volume rm ainovel-minio-data
# 或
docker volume rm ainovel-redis-data

# 重新启动服务会重新创建数据卷
backend/scripts/start-services.sh
```

## 📚 下一步

服务启动成功后:

1. **查看 API 文档:** http://localhost:8000/docs
2. **运行数据库迁移:** `cd backend && uv run alembic upgrade head`
3. **创建测试数据:** 使用 API 文档测试接口
4. **启动前端:** 查看 `frontend/README.md`

## 🆘 获取帮助

- **查看完整文档:** [SERVICES_SETUP.md](SERVICES_SETUP.md)
- **后端配置:** [backend/DATABASE_SETUP.md](backend/DATABASE_SETUP.md)
- **脚本说明:** [backend/scripts/README.md](backend/scripts/README.md)

## ✅ 检查清单

在开始开发前,确保:

- ✅ Docker 服务运行正常
- ✅ 所有基础服务健康检查通过
- ✅ PostgreSQL 可以连接
- ✅ MinIO buckets 已创建
- ✅ Redis 可以连接
- ✅ MailHog UI 可以访问
- ✅ 后端应用启动成功
- ✅ API 文档可以访问

**验证命令:**
```bash
backend/scripts/check-services.sh && echo "✅ 所有检查通过!"
```

Happy Coding! 🎉

