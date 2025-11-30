# Docker 自动启动数据库说明

## 概述

`auth-service` 的启动脚本 (`start.sh`) 现在支持自动启动 PostgreSQL Docker 容器。在启动应用之前，脚本会自动：

1. 检查 Docker 是否运行
2. 检查 PostgreSQL 容器是否存在
3. 如果不存在，创建并启动容器
4. 如果存在但未运行，启动容器
5. 等待数据库就绪
6. 启动应用服务

## 使用方法

### 基本使用

```bash
cd auth-service
./start.sh
```

启动脚本会自动处理所有数据库相关的操作。

### 环境变量配置

确保 `.env` 文件中包含以下配置：

```env
# Docker 配置
POSTGRES_CONTAINER_NAME=ainovel-auth-postgres
POSTGRES_PORT=5432

# 数据库配置
AINOVEL_DATABASE_TYPE=postgresql
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel_auth
AINOVEL_POSTGRES_PASSWORD=your_secure_password
AINOVEL_POSTGRES_DB=ainovel_auth
```

## Docker Compose 配置

### 开发环境配置

`docker/docker-compose.dev.yml` - 仅包含 PostgreSQL 数据库，用于本地开发：

```yaml
services:
  postgres:
    container_name: ainovel-auth-postgres
    # ... 配置
```

### 生产环境配置

`docker/docker-compose.prod.yml` - 包含数据库和应用服务，用于生产部署。

## 启动流程

1. **检查 Docker**
   - 验证 Docker 是否安装
   - 验证 Docker 服务是否运行

2. **检查容器**
   - 如果容器存在且运行中 → 继续
   - 如果容器存在但未运行 → 启动容器
   - 如果容器不存在 → 使用 docker-compose 创建并启动

3. **等待数据库就绪**
   - 最多重试 30 次（60 秒）
   - 使用 `pg_isready` 检查数据库状态

4. **启动应用**
   - 检查依赖
   - 启动 uvicorn 服务器

## 故障排查

### Docker 未运行

```
❌ Docker 服务未运行
请先启动 Docker 服务
```

**解决**: 启动 Docker Desktop 或 Docker 服务

### 容器启动失败

```
❌ 数据库未能在 30 次重试后就绪
请检查容器日志: docker logs ainovel-auth-postgres
```

**解决**:
```bash
# 查看容器日志
docker logs ainovel-auth-postgres

# 检查容器状态
docker ps -a | grep ainovel-auth-postgres

# 手动启动容器
docker start ainovel-auth-postgres
```

### 端口冲突

如果 PostgreSQL 端口（默认 5432）被占用：

```bash
# 检查端口占用
lsof -i :5432

# 修改 .env 文件中的 POSTGRES_PORT
POSTGRES_PORT=5433
```

### 数据库连接失败

如果应用启动后仍然无法连接数据库：

1. 检查 `.env` 文件中的数据库配置
2. 确保 `AINOVEL_POSTGRES_SERVER=localhost`（不是 `postgres`）
3. 验证容器端口映射是否正确

```bash
# 检查端口映射
docker port ainovel-auth-postgres

# 测试连接
psql -h localhost -p 5432 -U ainovel_auth -d ainovel_auth
```

## 手动管理容器

### 启动容器

```bash
cd auth-service/docker
docker-compose -f docker-compose.dev.yml up -d postgres
```

### 停止容器

```bash
docker stop ainovel-auth-postgres
```

### 删除容器

```bash
docker stop ainovel-auth-postgres
docker rm ainovel-auth-postgres
```

### 查看日志

```bash
docker logs -f ainovel-auth-postgres
```

### 进入容器

```bash
docker exec -it ainovel-auth-postgres psql -U ainovel_auth -d ainovel_auth
```

## 数据持久化

数据库数据存储在 Docker 卷中：

```bash
# 查看卷
docker volume ls | grep ainovel-auth

# 备份数据
docker exec ainovel-auth-postgres pg_dump -U ainovel_auth ainovel_auth > backup.sql

# 恢复数据
docker exec -i ainovel-auth-postgres psql -U ainovel_auth -d ainovel_auth < backup.sql
```

## 相关文档

- [README.md](./README.md) - 项目主文档
- [INIT_DATABASE.md](./INIT_DATABASE.md) - 数据库初始化指南
- [DATABASE_INDEPENDENCE.md](./DATABASE_INDEPENDENCE.md) - 数据库独立性说明

