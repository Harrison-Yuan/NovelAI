# 🚀 AINovel 启动指南

## 快速开始

### 本地开发环境（一键启动）

```bash
# 1. 配置环境变量（首次运行，可选）
cd backend
cp env.local.example .env.local

# 2. 一键启动后端（Docker + 后端应用）
./start-dev.sh

# 3. 启动前端（新终端）
cd frontend
cp env.local.example .env.local  # 首次运行
npm run dev
```

**就这么简单！** 🎉

`backend/start-dev.sh` 会自动：
- ✅ 启动 Docker 基础服务（PostgreSQL, MinIO, Redis, MailHog）
- ✅ 等待所有服务就绪
- ✅ 执行数据库迁移
- ✅ 初始化应用模板
- ✅ **自动检测并清理端口占用（8888）**
- ✅ 启动后端服务

前端使用标准的 `npm run dev` 启动，无需脚本。

**💡 端口占用处理**

如果后端端口（8888）被占用，启动脚本会自动清理。也可以手动清理：

```bash
# 手动清理指定端口
cd backend
./kill-port.sh 8888

# 或直接使用命令
kill -9 $(lsof -ti:8888)
```

### 生产环境（Docker Compose）

```bash
# 1. 配置生产环境（必须修改所有密码和密钥）
cp backend/docker/env.prod.example backend/docker/.env.prod
vim backend/docker/.env.prod  # 修改所有 CHANGE_ME 和安全配置

# 2. 启动所有服务
docker compose --env-file backend/docker/.env.prod -f backend/docker/docker-compose.prod.yml up -d

# 3. 使用 Nginx 反向代理（可选）
docker compose --env-file backend/docker/.env.prod -f backend/docker/docker-compose.prod.yml --profile with-nginx up -d

# 4. 查看状态
docker compose -f backend/docker/docker-compose.prod.yml ps

# 5. 查看日志
docker compose -f backend/docker/docker-compose.prod.yml logs -f

# 6. 停止服务
docker compose -f backend/docker/docker-compose.prod.yml down
```

**生产环境完全使用 Docker Compose！** 🐳

## 📋 服务访问地址

### 本地开发环境

| 服务 | 地址 | 说明 |
|------|------|------|
| 后端 API | http://localhost:8888 | FastAPI 应用 |
| API 文档 | http://localhost:8888/docs | Swagger UI |
| 前端应用 | http://localhost:5173 | React + Vite |
| PostgreSQL | localhost:5432 | 数据库 |
| MinIO API | http://localhost:9000 | 对象存储 API |
| MinIO Console | http://localhost:9001 | 对象存储管理界面 |
| Redis | localhost:6379 | 缓存服务 |
| MailHog UI | http://localhost:8025 | 邮件测试工具 |

**默认账号**:
- MinIO: `minioadmin` / `minioadmin123`
- PostgreSQL: `ainovel` / `ainovel_dev_password`

### 生产环境

| 服务 | 端口 | 说明 |
|------|------|------|
| 前端应用 | 80 | React 生产构建 |
| 后端 API | 8000 | FastAPI 应用 |
| Nginx (可选) | 443, 8080 | 反向代理 + SSL |
| PostgreSQL | 5432 | 数据库（内网） |
| MinIO | 9000, 9001 | 对象存储（内网） |
| Redis | 6379 | 缓存（内网） |

## 🛠️ 常用命令

### 本地开发

```bash
# 启动后端（Docker + 后端应用）
cd backend
./start-dev.sh

# 重启后端
Ctrl+C 停止，然后重新运行 ./start-dev.sh

# 启动前端
cd frontend
npm run dev

# 查看 Docker 服务状态
docker ps

# 查看后端日志
# 在运行 ./start-dev.sh 的终端中查看

# 停止 Docker 服务
docker compose -f backend/docker/docker-compose.local.yml down
```

### 生产环境

```bash
# 定义环境变量文件路径
ENV_FILE="backend/docker/.env.prod"

# 启动所有服务
docker compose --env-file $ENV_FILE -f backend/docker/docker-compose.prod.yml up -d

# 查看状态
docker compose -f backend/docker/docker-compose.prod.yml ps

# 查看日志
docker compose -f backend/docker/docker-compose.prod.yml logs -f

# 查看特定服务日志
docker compose -f backend/docker/docker-compose.prod.yml logs -f backend
docker compose -f backend/docker/docker-compose.prod.yml logs -f frontend

# 重启服务
docker compose -f backend/docker/docker-compose.prod.yml restart

# 停止服务
docker compose -f backend/docker/docker-compose.prod.yml down

# 重新构建并启动
docker compose --env-file $ENV_FILE -f backend/docker/docker-compose.prod.yml up -d --build

# 使用 Nginx 反向代理
docker compose --env-file $ENV_FILE -f backend/docker/docker-compose.prod.yml --profile with-nginx up -d
```

## 🌍 时区配置

**所有环境统一使用上海时区 (Asia/Shanghai)**

- ✅ Docker 容器时区: Asia/Shanghai
- ✅ 数据库时区: Asia/Shanghai
- ✅ 日志时间: 上海时间

## 📝 配置文件

### 配置文件结构

```
novel/
├── backend/
│   ├── docker/
│   │   ├── env.local.example       # 本地Docker配置模板
│   │   ├── env.prod.example        # 生产Docker配置模板
│   │   ├── .env.local             # 本地Docker配置 (git ignored)
│   │   └── .env.prod              # 生产Docker配置 (git ignored)
│   ├── env.local.example           # 本地后端配置模板
│   ├── env.prod.example            # 生产后端配置模板
│   ├── .env.local                 # 本地后端配置 (git ignored)
│   └── .env.prod                  # 生产后端配置 (git ignored)
└── frontend/
    ├── env.local.example           # 本地前端配置模板
    ├── env.prod.example            # 生产前端配置模板
    ├── .env.local                 # 本地前端配置 (git ignored)
    └── .env.production            # 生产前端配置 (git ignored)
```

### 配置优先级

**本地开发**: `.env.local` > `.env` > 默认值  
**生产环境**: `.env.prod` / `.env.production` > `.env` > 默认值

## 🔐 安全注意事项

### 生产环境必须修改的配置

1. **数据库密码** (`docker/.env.prod`)
   ```bash
   POSTGRES_PASSWORD=YOUR_SECURE_PASSWORD
   ```

2. **MinIO 密钥**
   ```bash
   MINIO_ACCESS_KEY=YOUR_ACCESS_KEY
   MINIO_SECRET_KEY=YOUR_SECRET_KEY
   ```

3. **Redis 密码**
   ```bash
   REDIS_PASSWORD=YOUR_REDIS_PASSWORD
   ```

4. **后端密钥** (`backend/.env.prod`)
   ```bash
   AINOVEL_SECRET_KEY=YOUR_SECRET_KEY_AT_LEAST_32_CHARS
   SECURITY_PASSWORD_SALT=YOUR_UNIQUE_SALT
   ```

**⚠️ 生产环境启动脚本会自动检查这些配置，确保不使用默认值！**

## 🎯 开发流程

### 日常开发

1. 启动开发环境: `./start-dev.sh`
2. 启动前端: `cd frontend && npm run dev`
3. 开始编码 🚀

### 数据库迁移

```bash
# 创建新迁移
cd backend
uv run alembic revision --autogenerate -m "描述"

# 应用迁移
uv run alembic upgrade head

# 或重启 ./start-dev.sh（会自动执行迁移）
```

### 添加依赖

```bash
# 后端添加依赖
cd backend
uv add package-name

# 前端添加依赖
cd frontend
npm install package-name
```

## 📊 监控和调试

### Docker 服务

```bash
# 查看所有容器
docker ps

# 查看容器日志
docker logs -f ainovel-postgres
docker logs -f ainovel-minio
docker logs -f ainovel-redis

# 进入容器
docker exec -it ainovel-postgres psql -U ainovel -d ainovel
docker exec -it ainovel-redis redis-cli
```

### 应用日志

- **后端日志**: 在运行 `./start-dev.sh` 的终端查看
- **前端日志**: 浏览器控制台
- **生产日志**: `./start-prod.sh logs`

## 🆘 故障排除

### Docker 服务启动失败

```bash
# 停止所有服务
docker compose -f backend/docker/docker-compose.local.yml down

# 清理数据卷（⚠️ 会删除所有数据）
docker compose -f backend/docker/docker-compose.local.yml down -v

# 重新启动
cd backend && ./start-dev.sh
```

### 端口被占用

```bash
# 查看端口占用
lsof -i :8888  # 后端
lsof -i :5173  # 前端
lsof -i :5432  # PostgreSQL

# 杀死进程
kill -9 <PID>
```

### 数据库连接失败

```bash
# 检查 PostgreSQL 是否运行
docker ps | grep postgres

# 检查数据库连接
docker exec ainovel-postgres pg_isready -U ainovel -d ainovel

# 查看日志
docker logs ainovel-postgres
```

## 📚 相关文档

- [QUICK_START.md](QUICK_START.md) - 详细安装指南
- [backend/README.md](backend/README.md) - 后端开发文档
- [frontend/README.md](frontend/README.md) - 前端开发文档
- [DEPLOYMENT.md](DEPLOYMENT.md) - 部署指南

## 💡 提示

- 本地开发后端**只需一个命令**: `cd backend && ./start-dev.sh`
- 前端使用标准命令: `cd frontend && npm run dev`
- 生产环境**使用 Docker Compose**: `docker compose -f backend/docker/docker-compose.prod.yml up -d`
- 所有服务**时区统一**: Asia/Shanghai (上海)
- 配置文件**不会提交**: 所有 `.env*` 文件已加入 `.gitignore`
- Docker 配置**在后端目录**: 所有 Docker 相关文件都在 `backend/docker/` 目录

**Happy Coding!** 🎉

