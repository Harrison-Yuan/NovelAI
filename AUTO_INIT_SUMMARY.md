# 🎉 自动初始化功能说明

项目已完成全自动初始化配置，**无需手动执行任何初始化命令**！

## ✨ 自动化功能

### 1. 基础服务自动初始化

当你执行 `backend/scripts/start-services.sh` 时，系统会自动:

#### PostgreSQL
- ✅ 启动 PostgreSQL 容器
- ✅ 创建数据库和用户
- ✅ 自动执行初始化脚本 (`docker/postgres/init-scripts/01-init-database.sql`)
  - 创建 `uuid-ossp` 扩展
  - 创建 `pg_trgm` 扩展 (用于文本搜索)
  - 设置时区为 UTC
- ✅ 等待健康检查通过

#### MinIO
- ✅ 启动 MinIO 容器
- ✅ 自动创建 buckets:
  - `ainovel-public` (公开读取)
  - `ainovel-private` (私有)
- ✅ 配置 bucket 权限策略
- ✅ 等待健康检查通过

#### Redis
- ✅ 启动 Redis 容器
- ✅ 配置持久化 (AOF + RDB)
- ✅ 配置内存限制和淘汰策略
- ✅ 等待健康检查通过

#### MailHog
- ✅ 启动 MailHog 容器
- ✅ 即开即用，无需配置

### 2. 应用自动初始化

当你执行 `backend/scripts/start_backend.sh` 时，系统会自动:

#### 服务检查
- ✅ 检查 Docker 基础服务状态
- ✅ 验证 PostgreSQL 连接
- ✅ 验证 MinIO 连接
- ✅ 验证 Redis 连接
- ✅ 如果服务未运行，提示并可自动启动

#### 依赖管理
- ✅ 检查 uv 是否安装
- ✅ 自动同步项目依赖 (`uv sync`)

#### 数据库初始化
- ✅ **自动执行数据库迁移** (`alembic upgrade head`)
- ✅ 创建所有数据表
- ✅ 应用所有迁移脚本

#### 应用初始化
- ✅ **自动初始化 DeepSeek 模板** (如果存在 `init_deepseek_templates.py`)
- ✅ 初始化其他必要的数据

#### 启动应用
- ✅ 启动后端服务 (热重载模式)
- ✅ 显示服务访问地址

## 🚀 使用方式

### 完整启动流程 (只需 2 步)

```bash
# 第 1 步: 启动基础服务
backend/scripts/start-services.sh

# 第 2 步: 启动后端应用 (自动初始化)
cd backend && scripts/start_backend.sh
```

**就这么简单！** 🎊

## 📋 自动执行的脚本

### docker-compose.services.yml
定义了所有基础服务及其初始化配置:
- PostgreSQL 自动执行 `init-scripts` 目录下的 SQL 脚本
- MinIO 通过 `minio-init` 服务自动创建 buckets
- Redis 通过 command 参数自动配置

### backend/scripts/auto-init.sh
自动执行应用初始化任务:
1. 等待 PostgreSQL 就绪 (最多 60 秒)
2. 等待 MinIO 就绪 (最多 60 秒)
3. 执行数据库迁移 (`alembic upgrade head`)
4. 初始化 DeepSeek 模板 (如果存在)

### backend/scripts/start_backend.sh
集成了服务检查和自动初始化:
1. 检查基础服务状态
2. 如果服务未运行，提示启动
3. 自动调用 `auto-init.sh`
4. 启动后端应用

## 🎯 完整的自动化流程

```
用户执行命令
    ↓
backend/scripts/start-services.sh
    ↓
启动 Docker Compose
    ↓
PostgreSQL 容器启动
    → 自动执行 init-scripts/*.sql
    → 创建扩展和配置
    ↓
MinIO 容器启动
    → minio-init 服务启动
    → 自动创建 buckets
    → 配置权限策略
    ↓
Redis 容器启动
    → 应用配置参数
    ↓
MailHog 容器启动
    ↓
等待所有服务健康检查通过
    ↓
显示服务就绪信息
    ↓
用户执行 backend/scripts/start_backend.sh
    ↓
检查基础服务状态
    ↓
自动调用 auto-init.sh
    ↓
等待 PostgreSQL 就绪
    ↓
等待 MinIO 就绪
    ↓
执行数据库迁移 (alembic upgrade head)
    ↓
初始化 DeepSeek 模板
    ↓
启动后端应用
    ↓
✅ 完成！
```

## 🔧 配置文件

### 不需要手动编辑的文件
- `docker/postgres/init-scripts/01-init-database.sql` - 自动执行
- `docker-compose.services.yml` - 包含所有初始化配置
- `backend/scripts/auto-init.sh` - 自动调用

### 需要配置的文件 (可选)
- `backend/.env` - 可以使用默认配置，不修改也能运行

### 推荐的 .env 配置 (已优化为 Docker 服务)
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

参考: `backend/.env.docker.example`

## ✅ 验证自动初始化

### 1. 验证 PostgreSQL 初始化

```bash
# 检查扩展是否创建
docker exec -it ainovel-postgres psql -U ainovel -d ainovel -c "\dx"

# 应该看到:
# uuid-ossp
# pg_trgm
```

### 2. 验证 MinIO 初始化

```bash
# 检查 buckets 是否创建
docker exec ainovel-minio mc ls myminio/

# 应该看到:
# ainovel-public/
# ainovel-private/

# 或访问 MinIO Console
# http://localhost:9001
```

### 3. 验证数据库迁移

```bash
# 检查数据库表
docker exec -it ainovel-postgres psql -U ainovel -d ainovel -c "\dt"

# 应该看到所有应用表
```

### 4. 使用检查脚本

```bash
backend/scripts/check-services.sh
```

## 🎉 优势

### 开发体验
- 🚀 **零配置启动** - 不需要记住复杂的初始化命令
- ⏱️ **节省时间** - 自动化所有重复任务
- 🔄 **可重复** - 每次启动都是干净的状态
- 🛡️ **防错** - 自动检查服务状态，避免遗漏步骤

### 团队协作
- 📚 **统一环境** - 所有团队成员使用相同的初始化流程
- 🎓 **降低门槛** - 新成员可以快速上手
- 🔒 **稳定可靠** - 减少人为错误

### 生产部署
- 🐳 **容器化** - 易于部署到任何环境
- 🔧 **可维护** - 集中管理初始化逻辑
- 📊 **可观察** - 清晰的日志和状态反馈

## 📝 注意事项

1. **首次启动** 可能需要较长时间 (下载 Docker 镜像)
2. **服务启动** 完全就绪大约需要 30-60 秒
3. **数据库迁移** 只在有新迁移时执行
4. **DeepSeek 模板** 初始化只在首次运行时执行

## 🆘 故障排除

### 如果自动初始化失败

```bash
# 1. 检查服务状态
backend/scripts/check-services.sh

# 2. 查看服务日志
backend/scripts/start-services.sh logs

# 3. 重启服务
backend/scripts/start-services.sh restart

# 4. 完全重置
docker compose -f docker-compose.services.yml down -v
backend/scripts/start-services.sh
```

### 如果数据库迁移失败

```bash
# 1. 检查 PostgreSQL 连接
docker exec -it ainovel-postgres psql -U ainovel -d ainovel

# 2. 手动执行迁移
cd backend
uv run alembic upgrade head

# 3. 查看迁移历史
uv run alembic current
```

## 📚 相关文档

- [QUICK_START_DOCKER.md](QUICK_START_DOCKER.md) - 完整快速启动指南
- [SERVICES_SETUP.md](SERVICES_SETUP.md) - 基础服务详细配置
- [backend/scripts/README.md](backend/scripts/README.md) - 脚本使用说明

## 🎊 总结

现在你只需要记住两个命令:

```bash
# 启动基础服务
backend/scripts/start-services.sh

# 启动后端应用
cd backend && scripts/start_backend.sh
```

**所有初始化任务都是自动的！** 🚀

享受开发吧！ Happy Coding! 🎉


