# Scripts 目录说明

本目录包含项目的启动和管理脚本。

## 📜 脚本列表

### start-services.sh
启动所有基础服务 (PostgreSQL, MinIO, Redis, MailHog)

**注意:** 此脚本会自动初始化所有服务,包括:
- 创建 PostgreSQL 数据库和扩展
- 创建 MinIO buckets (ainovel-public, ainovel-private)
- 配置服务健康检查

### check-services.sh
检查所有基础服务的运行状态和健康状况

**使用方法:**
```bash
backend/scripts/check-services.sh
```

### start_backend.sh
启动后端应用程序 (用于本地开发调试)

**自动执行的任务:**
- ✅ 检查 uv 是否安装
- ✅ 检查基础服务是否运行
- ✅ 验证服务健康状态
- ✅ 检查配置文件
- ✅ 同步项目依赖
- ✅ **自动执行数据库迁移** (alembic upgrade head)
- ✅ **自动初始化 DeepSeek 模板**
- ✅ 启动后端服务 (热重载模式)

**如果服务未运行:**
- 提示用户启动基础服务
- 可选择自动启动基础服务

**使用方法:**
```bash
# 从项目根目录或 backend 目录执行
cd /path/to/novel
backend/scripts/start-services.sh

# 或从 backend 目录
cd backend
scripts/start-services.sh

# 启动时包含管理工具 (PgAdmin)
scripts/start-services.sh --with-admin

# 查看服务状态
scripts/start-services.sh status

# 查看日志
scripts/start-services.sh logs

# 停止服务
scripts/start-services.sh stop

# 重启服务
scripts/start-services.sh restart
```

### start_backend.sh
启动后端应用程序 (用于本地开发调试)

**使用方法:**
```bash
# 从 backend 目录执行
cd backend
scripts/start_backend.sh

# 或使用完整路径
backend/scripts/start_backend.sh
```

## 🚀 快速开始

### 1. 启动基础服务
```bash
backend/scripts/start-services.sh
```

此命令会自动:
- ✅ 启动 PostgreSQL 并创建数据库
- ✅ 启动 MinIO 并创建 buckets
- ✅ 启动 Redis
- ✅ 启动 MailHog
- ✅ **等待所有服务完全就绪** (自动健康检查)

### 2. 启动后端应用 (自动初始化)
```bash
cd backend
scripts/start_backend.sh
```

此命令会自动:
- ✅ 检查基础服务状态
- ✅ 同步项目依赖
- ✅ **自动执行数据库迁移** (不需要手动运行 alembic)
- ✅ **自动初始化应用模板**
- ✅ 启动后端服务

**🎉 完全自动化，无需手动执行初始化命令！**

## 📝 开发流程

日常开发时的标准流程:

```bash
# 1. 启动基础服务 (只需启动一次)
backend/scripts/start-services.sh

# 2. 启动后端应用 (支持热重载)
backend/scripts/start_backend.sh

# 开发中...修改代码后会自动重载

# 3. 停止后端 (Ctrl+C)

# 4. 停止基础服务 (开发结束后)
backend/scripts/start-services.sh stop
```

## 🔧 故障排除

### 端口冲突
如果端口被占用,可以修改 `docker-compose.services.yml` 或环境变量。

### 服务启动失败
```bash
# 查看服务状态
backend/scripts/start-services.sh status

# 查看详细日志
backend/scripts/start-services.sh logs

# 重启服务
backend/scripts/start-services.sh restart
```

### 清理并重新开始
```bash
# 停止所有服务并删除数据卷
cd /path/to/novel
docker compose -f docker-compose.services.yml down -v

# 重新启动
backend/scripts/start-services.sh
```

## 📚 相关文档

- [SERVICES_SETUP.md](../../SERVICES_SETUP.md) - 基础服务详细配置
- [DATABASE_SETUP.md](../DATABASE_SETUP.md) - PostgreSQL 配置指南
- [BACKEND_STARTUP.md](../BACKEND_STARTUP.md) - 后端启动指南
- [README.md](../README.md) - 后端项目说明

