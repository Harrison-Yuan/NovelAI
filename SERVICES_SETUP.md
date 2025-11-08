# 基础服务配置指南

本项目的基础服务统一使用 Docker 管理,应用程序本地调试时单独启动。

## 📦 基础服务列表

### 核心服务 (必需)
- **PostgreSQL 15** - 主数据库
- **MinIO** - 对象存储服务
- **Redis** - 缓存和会话存储

### 开发工具服务 (可选)
- **MailHog** - 邮件测试工具
- **PgAdmin** - PostgreSQL 管理工具

## 🚀 快速开始

### 1. 启动所有基础服务

```bash
# 启动核心服务 (PostgreSQL, MinIO, Redis, MailHog)
backend/scripts/start-services.sh

# 启动时包含管理工具 (PgAdmin)
backend/scripts/start-services.sh --with-admin
```

### 2. 配置后端应用

创建 `backend/.env` 文件:

```bash
# ==================== 数据库配置 ====================
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_dev_password
AINOVEL_POSTGRES_DB=ainovel

# ==================== MinIO 配置 ====================
AINOVEL_MINIO_ENDPOINT=localhost
AINOVEL_MINIO_PORT=9000
AINOVEL_MINIO_ACCESS_KEY=minioadmin
AINOVEL_MINIO_SECRET_KEY=minioadmin123
AINOVEL_MINIO_SECURE=false
AINOVEL_MINIO_PUBLIC_BUCKET=ainovel-public
AINOVEL_MINIO_PRIVATE_BUCKET=ainovel-private

# ==================== Redis 配置 ====================
REDIS_HOST=localhost
REDIS_PORT=6379

# ==================== 邮件配置 (开发环境使用 MailHog) ====================
AINOVEL_SMTP_SERVER=localhost
AINOVEL_SMTP_PORT=1025
AINOVEL_SMTP_USERNAME=
AINOVEL_SMTP_PASSWORD=
AINOVEL_MAIL_FROM=noreply@ainovel.local
AINOVEL_MOCK_EMAIL=false

# ==================== 其他配置 ====================
ENV=development
AINOVEL_DEBUG=true
AINOVEL_SECRET_KEY=dev-secret-key-change-in-production
```

### 3. 初始化数据库

```bash
cd backend
uv run alembic upgrade head
```

### 4. 启动后端应用

```bash
cd backend
scripts/start_backend.sh
```

## 📊 服务访问地址

| 服务 | 地址 | 用途 |
|------|------|------|
| **PostgreSQL** | `localhost:5432` | 数据库连接 |
| **MinIO API** | `localhost:9000` | 对象存储 API |
| **MinIO Console** | http://localhost:9001 | MinIO Web 管理界面 |
| **Redis** | `localhost:6379` | 缓存连接 |
| **MailHog SMTP** | `localhost:1025` | 邮件发送端口 |
| **MailHog UI** | http://localhost:8025 | 查看测试邮件 |
| **PgAdmin** | http://localhost:5050 | PostgreSQL 管理 (需 --with-admin) |
| **后端 API** | http://localhost:8000 | 应用程序 API |
| **API 文档** | http://localhost:8000/docs | Swagger 文档 |

### 默认凭证

**MinIO:**
- Username: `minioadmin`
- Password: `minioadmin123`

**PgAdmin:**
- Email: `admin@ainovel.local`
- Password: `admin123`

**PostgreSQL:**
- User: `ainovel`
- Password: `ainovel_dev_password`
- Database: `ainovel`

## 🔧 管理命令

### 启动服务

```bash
# 启动核心服务
backend/scripts/start-services.sh

# 启动包含管理工具
backend/scripts/start-services.sh --with-admin
```

### 查看状态

```bash
# 查看服务状态
backend/scripts/start-services.sh status

# 或使用
backend/scripts/start-services.sh ps
```

### 查看日志

```bash
# 查看所有服务日志
backend/scripts/start-services.sh logs

# 查看特定服务日志
docker logs ainovel-postgres -f
docker logs ainovel-minio -f
docker logs ainovel-redis -f
```

### 停止服务

```bash
# 停止所有服务 (保留数据)
backend/scripts/start-services.sh stop

# 或使用
backend/scripts/start-services.sh down
```

### 重启服务

```bash
backend/scripts/start-services.sh restart
```

### 清理数据

```bash
# ⚠️ 警告: 这会删除所有数据!
docker compose -f docker-compose.services.yml down -v
```

## 🐳 Docker Compose 手动操作

如果需要更细粒度的控制:

```bash
# 启动特定服务
docker compose -f docker-compose.services.yml up -d postgres
docker compose -f docker-compose.services.yml up -d minio
docker compose -f docker-compose.services.yml up -d redis

# 停止特定服务
docker compose -f docker-compose.services.yml stop postgres

# 查看服务日志
docker compose -f docker-compose.services.yml logs -f postgres

# 进入容器
docker exec -it ainovel-postgres psql -U ainovel -d ainovel
docker exec -it ainovel-redis redis-cli

# 重新构建服务
docker compose -f docker-compose.services.yml up -d --build
```

## 📝 配置文件说明

### docker-compose.services.yml
主要的 Docker Compose 配置文件,定义了所有基础服务。

### docker/postgres/init-scripts/
PostgreSQL 初始化脚本目录,容器首次启动时会自动执行这些脚本。

### docker/pgadmin/servers.json
PgAdmin 服务器配置,预配置了 PostgreSQL 连接。

## 🔍 服务健康检查

所有服务都配置了健康检查:

```bash
# 检查所有容器健康状态
docker ps --format "table {{.Names}}\t{{.Status}}"

# 查看健康检查详情
docker inspect ainovel-postgres --format='{{json .State.Health}}'
```

## 💾 数据持久化

数据卷位置:
- `ainovel-postgres-data` - PostgreSQL 数据
- `ainovel-minio-data` - MinIO 对象存储
- `ainovel-redis-data` - Redis 持久化数据
- `ainovel-pgadmin-data` - PgAdmin 配置

查看数据卷:
```bash
docker volume ls | grep ainovel
docker volume inspect ainovel-postgres-data
```

## 🛠️ 常见问题

### 1. 端口冲突

如果端口被占用,可以修改 `docker-compose.services.yml` 中的端口映射:

```yaml
ports:
  - "5433:5432"  # 将 PostgreSQL 映射到 5433 端口
```

### 2. MinIO 无法创建 Bucket

确保 MinIO 完全启动后再运行应用:

```bash
# 等待 MinIO 健康检查通过
docker ps | grep ainovel-minio

# 手动创建 bucket
docker exec -it ainovel-minio mc mb /data/ainovel-public
docker exec -it ainovel-minio mc mb /data/ainovel-private
```

### 3. PostgreSQL 连接失败

检查数据库是否启动:

```bash
# 检查容器状态
docker ps | grep ainovel-postgres

# 测试连接
docker exec -it ainovel-postgres psql -U ainovel -d ainovel -c "SELECT version();"

# 查看日志
docker logs ainovel-postgres
```

### 4. Redis 连接问题

```bash
# 测试 Redis 连接
docker exec -it ainovel-redis redis-cli ping

# 应该返回 PONG
```

### 5. 清空所有数据重新开始

```bash
# 停止并删除所有容器和数据卷
docker compose -f docker-compose.services.yml down -v

# 删除网络
docker network rm ainovel-network

# 重新启动
./start-services.sh
```

## 🔐 生产环境注意事项

生产环境部署时,请修改以下配置:

1. **修改所有默认密码**
2. **使用强密钥**
3. **配置 SSL/TLS**
4. **限制网络访问**
5. **配置防火墙规则**
6. **设置定期备份**
7. **启用监控和日志**

生产环境配置示例:

```yaml
# docker-compose.services.prod.yml
services:
  postgres:
    environment:
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}  # 从环境变量读取
    ports:
      - "127.0.0.1:5432:5432"  # 只监听本地
```

## 📚 相关文档

- [DATABASE_SETUP.md](backend/DATABASE_SETUP.md) - PostgreSQL 详细配置
- [README.md](backend/README.md) - 后端项目说明
- [BACKEND_STARTUP.md](backend/BACKEND_STARTUP.md) - 后端启动指南

## 🆘 获取帮助

```bash
# 查看 Docker Compose 帮助
docker compose --help

# 查看服务配置
docker compose -f docker-compose.services.yml config

# 验证配置文件
docker compose -f docker-compose.services.yml config --quiet
```

## 📈 性能监控

### PostgreSQL 监控

```sql
-- 连接到数据库
docker exec -it ainovel-postgres psql -U ainovel -d ainovel

-- 查看活动连接
SELECT count(*) FROM pg_stat_activity;

-- 查看数据库大小
SELECT pg_size_pretty(pg_database_size('ainovel'));

-- 查看表大小
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
LIMIT 10;
```

### Redis 监控

```bash
# 连接到 Redis
docker exec -it ainovel-redis redis-cli

# 查看信息
INFO

# 查看内存使用
INFO memory

# 查看统计信息
INFO stats
```

### MinIO 监控

访问 MinIO Console: http://localhost:9001

- 查看存储使用情况
- 监控 API 调用
- 查看访问日志

## 🔄 数据备份与恢复

### PostgreSQL 备份

```bash
# 备份数据库
docker exec ainovel-postgres pg_dump -U ainovel ainovel > backup_$(date +%Y%m%d).sql

# 恢复数据库
cat backup_20250108.sql | docker exec -i ainovel-postgres psql -U ainovel -d ainovel
```

### MinIO 备份

```bash
# 备份 MinIO 数据
docker exec ainovel-minio mc mirror /data/ainovel-public /backup/public
docker exec ainovel-minio mc mirror /data/ainovel-private /backup/private
```

### Redis 备份

```bash
# 触发 Redis 保存
docker exec ainovel-redis redis-cli BGSAVE

# 复制 RDB 文件
docker cp ainovel-redis:/data/dump.rdb ./redis_backup_$(date +%Y%m%d).rdb
```

