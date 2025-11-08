# PostgreSQL 数据库配置指南

本项目使用 **PostgreSQL** 作为主数据库。

## 快速开始

### 1. 安装 PostgreSQL

**macOS (使用 Homebrew):**
```bash
brew install postgresql@15
brew services start postgresql@15
```

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo systemctl start postgresql
```

**Docker 方式 (推荐):**
```bash
docker run --name ainovel-postgres \
  -e POSTGRES_USER=ainovel \
  -e POSTGRES_PASSWORD=ainovel_password \
  -e POSTGRES_DB=ainovel \
  -p 5432:5432 \
  -d postgres:15-alpine
```

### 2. 创建数据库和用户

连接到 PostgreSQL:
```bash
psql -U postgres
```

执行以下 SQL 命令:
```sql
-- 创建用户
CREATE USER ainovel WITH PASSWORD 'your_secure_password';

-- 创建数据库
CREATE DATABASE ainovel OWNER ainovel;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE ainovel TO ainovel;

-- 退出
\q
```

### 3. 配置环境变量

在 `backend/.env` 文件中配置数据库连接:

```bash
# 数据库类型（默认已设置为 postgresql）
AINOVEL_DATABASE_TYPE=postgresql

# PostgreSQL 连接信息
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=your_secure_password
AINOVEL_POSTGRES_DB=ainovel
```

**或者使用完整的数据库 URL (优先级更高):**
```bash
AINOVEL_DATABASE_URL=postgresql://ainovel:your_secure_password@localhost:5432/ainovel
```

### 4. 运行数据库迁移

```bash
cd backend

# 使用 uv 运行 Alembic 迁移
uv run alembic upgrade head
```

### 5. 启动应用

```bash
./start_backend.sh
```

## 数据库连接配置详解

### 环境变量说明

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `AINOVEL_DATABASE_TYPE` | 数据库类型 | `postgresql` |
| `AINOVEL_POSTGRES_SERVER` | PostgreSQL 服务器地址 | `localhost` |
| `AINOVEL_POSTGRES_PORT` | PostgreSQL 端口 | `5432` |
| `AINOVEL_POSTGRES_USER` | 数据库用户名 | `ainovel` |
| `AINOVEL_POSTGRES_PASSWORD` | 数据库密码 | `password` |
| `AINOVEL_POSTGRES_DB` | 数据库名称 | `ainovel` |
| `AINOVEL_DATABASE_URL` | 完整数据库连接URL | 自动构建 |

### 连接池配置

应用已针对 PostgreSQL 优化了连接池配置:

```python
{
    "pool_size": 20,           # 连接池大小
    "max_overflow": 30,        # 最大溢出连接数
    "pool_recycle": 3600,      # 连接回收时间 (1小时)
    "pool_pre_ping": True,     # 连接前测试
    "pool_timeout": 30,        # 获取连接超时时间
}
```

这些配置可以很好地支持高并发场景。

## 生产环境配置建议

### 1. 安全性

```bash
# 使用强密码
AINOVEL_POSTGRES_PASSWORD=$(openssl rand -base64 32)

# 限制网络访问
# 在 postgresql.conf 中设置:
listen_addresses = 'localhost'  # 仅本地访问
```

### 2. 性能优化

编辑 `postgresql.conf`:
```ini
# 内存配置
shared_buffers = 256MB          # 共享内存缓冲区
effective_cache_size = 1GB      # 可用缓存估计
work_mem = 16MB                 # 每个操作的工作内存

# 连接配置
max_connections = 100           # 最大连接数

# WAL 配置
wal_buffers = 16MB             # WAL 缓冲区
checkpoint_completion_target = 0.9

# 查询优化
random_page_cost = 1.1         # SSD 优化
effective_io_concurrency = 200
```

### 3. 备份策略

**自动备份脚本:**
```bash
#!/bin/bash
# backup_db.sh

BACKUP_DIR="/var/backups/postgresql"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/ainovel_$DATE.sql"

mkdir -p $BACKUP_DIR

pg_dump -U ainovel -d ainovel -F c -f $BACKUP_FILE

# 保留最近7天的备份
find $BACKUP_DIR -name "ainovel_*.sql" -mtime +7 -delete

echo "Backup completed: $BACKUP_FILE"
```

**恢复备份:**
```bash
pg_restore -U ainovel -d ainovel -c backup_file.sql
```

### 4. 监控

**检查数据库状态:**
```sql
-- 当前连接数
SELECT count(*) FROM pg_stat_activity;

-- 数据库大小
SELECT pg_size_pretty(pg_database_size('ainovel'));

-- 表大小
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
LIMIT 10;

-- 慢查询
SELECT 
    query,
    calls,
    total_time,
    mean_time
FROM pg_stat_statements
ORDER BY mean_time DESC
LIMIT 10;
```

## Docker Compose 配置

创建 `docker-compose.yml`:

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15-alpine
    container_name: ainovel-postgres
    environment:
      POSTGRES_USER: ainovel
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-ainovel_password}
      POSTGRES_DB: ainovel
      POSTGRES_INITDB_ARGS: "-E UTF8 --locale=en_US.UTF-8"
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init.sql
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ainovel"]
      interval: 10s
      timeout: 5s
      retries: 5
    restart: unless-stopped

volumes:
  postgres_data:
    driver: local
```

启动:
```bash
docker-compose up -d postgres
```

## 常见问题

### 1. 连接被拒绝

**错误:** `connection refused`

**解决:**
```bash
# 检查 PostgreSQL 是否运行
sudo systemctl status postgresql

# 检查监听地址
sudo grep listen_addresses /etc/postgresql/*/main/postgresql.conf

# 检查防火墙
sudo ufw allow 5432/tcp
```

### 2. 认证失败

**错误:** `authentication failed`

**解决:**
```bash
# 编辑 pg_hba.conf
sudo nano /etc/postgresql/15/main/pg_hba.conf

# 添加或修改:
# local   all   ainovel   md5
# host    all   ainovel   127.0.0.1/32   md5

# 重启 PostgreSQL
sudo systemctl restart postgresql
```

### 3. 连接池耗尽

**错误:** `connection pool exhausted`

**解决:**
- 增加 PostgreSQL 的 `max_connections`
- 调整应用的连接池配置
- 检查是否有连接泄漏

### 4. 数据库锁定

**查找并终止锁定查询:**
```sql
-- 查看锁定
SELECT * FROM pg_locks WHERE NOT granted;

-- 终止进程
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE pid = <blocking_pid>;
```

## 迁移指南

### 从 SQLite 迁移到 PostgreSQL

1. **导出 SQLite 数据:**
```bash
sqlite3 sqlite_db.db .dump > backup.sql
```

2. **清理 SQL 文件:**
```bash
# 移除 SQLite 特定语法
sed -i 's/AUTOINCREMENT/SERIAL/g' backup.sql
```

3. **导入 PostgreSQL:**
```bash
psql -U ainovel -d ainovel -f backup.sql
```

4. **运行迁移:**
```bash
uv run alembic upgrade head
```

## 参考资源

- [PostgreSQL 官方文档](https://www.postgresql.org/docs/)
- [SQLAlchemy PostgreSQL Dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)
- [Alembic 文档](https://alembic.sqlalchemy.org/)
- [PostgreSQL 性能优化](https://wiki.postgresql.org/wiki/Performance_Optimization)

## 技术支持

如遇到数据库配置问题，请检查:
1. 日志文件: `logs/app_*.log` 和 `logs/error_*.log`
2. PostgreSQL 日志: `/var/log/postgresql/postgresql-15-main.log`
3. 数据库连接: `psql -U ainovel -d ainovel` 测试连接

