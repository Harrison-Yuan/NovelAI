# UV 部署指南

本文档说明如何使用 uv 部署 AINovel 后端服务。

## 📦 本地开发部署

### 前置要求

- Python 3.12+
- uv 包管理器

### 快速开始

```bash
# 1. 进入后端目录
cd backend

# 2. 安装 uv（如果还没有安装）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. 启动服务
./start_backend.sh
```

就这么简单！脚本会自动：
- 检查 uv 是否安装
- 同步所有依赖
- 启动开发服务器（支持热重载）

## 🐳 Docker 部署

### 构建镜像

```bash
cd backend
docker build -t ainovel-backend:latest .
```

### 运行容器

```bash
docker run -d \
  --name ainovel-backend \
  -p 8000:8000 \
  -e AINOVEL_POSTGRES_SERVER=your_postgres_host \
  -e AINOVEL_POSTGRES_USER=ainovel \
  -e AINOVEL_POSTGRES_PASSWORD=your_password \
  -e AINOVEL_POSTGRES_DB=ainovel \
  -v $(pwd)/data:/app/data \
  ainovel-backend:latest
```

### 使用 Docker Compose

```bash
# 从项目根目录
docker-compose up -d backend
```

## 🚀 生产环境部署

### 方式 1: 使用 uv 直接部署

```bash
# 1. 克隆代码
git clone <repository-url>
cd novel/backend

# 2. 安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. 同步依赖
uv sync --frozen

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，设置生产环境配置

# 5. 运行数据库迁移
uv run alembic upgrade head

# 6. 启动生产服务（使用 gunicorn + uvicorn workers）
uv run gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --access-logfile - \
  --error-logfile -
```

### 方式 2: 使用 systemd 服务

创建 systemd 服务文件 `/etc/systemd/system/ainovel-backend.service`：

```ini
[Unit]
Description=AINovel Backend Service
After=network.target

[Service]
Type=notify
User=www-data
Group=www-data
WorkingDirectory=/opt/ainovel/backend
Environment="PATH=/root/.cargo/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart=/root/.cargo/bin/uv run gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
# 重新加载 systemd
sudo systemctl daemon-reload

# 启动服务
sudo systemctl start ainovel-backend

# 设置开机自启
sudo systemctl enable ainovel-backend

# 查看状态
sudo systemctl status ainovel-backend

# 查看日志
sudo journalctl -u ainovel-backend -f
```

### 方式 3: 使用 Docker + Nginx

1. **构建并运行 Docker 容器**

```bash
docker-compose up -d
```

2. **配置 Nginx 反向代理**

创建 `/etc/nginx/sites-available/ainovel`：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

启用站点：

```bash
sudo ln -s /etc/nginx/sites-available/ainovel /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

## 🔧 生产环境配置

### 环境变量

创建 `.env` 文件：

```bash
# 应用配置
ENV=production
DEBUG=false
SECRET_KEY=your-secret-key-here

# 数据库配置
DATABASE_URL=postgresql://user:password@localhost/ainovel

# CORS 配置
ALLOWED_ORIGINS=https://your-domain.com

# MinIO 配置
MINIO_ENDPOINT=minio.your-domain.com
MINIO_ACCESS_KEY=your-access-key
MINIO_SECRET_KEY=your-secret-key

# DeepSeek API
DEEPSEEK_API_KEY=your-deepseek-api-key
```

### 性能优化

1. **Worker 数量**：建议设置为 `(2 × CPU核心数) + 1`
2. **数据库连接池**：根据 worker 数量调整
3. **启用 uvloop**：在生产环境自动启用（Linux/macOS）

### 安全建议

1. ✅ 使用强密钥（`SECRET_KEY`）
2. ✅ 启用 HTTPS（使用 Let's Encrypt）
3. ✅ 配置防火墙，只开放必要端口
4. ✅ 定期更新依赖：`uv sync --upgrade`
5. ✅ 使用非 root 用户运行服务
6. ✅ 配置日志轮转

## 📊 监控和维护

### 健康检查

```bash
curl http://localhost:8000/health
```

### 查看日志

```bash
# Docker 日志
docker logs -f ainovel-backend

# systemd 日志
sudo journalctl -u ainovel-backend -f

# 应用日志
tail -f /opt/ainovel/backend/app.log
```

### 更新部署

```bash
# 1. 拉取最新代码
git pull

# 2. 同步依赖
uv sync --frozen

# 3. 运行数据库迁移
uv run alembic upgrade head

# 4. 重启服务
# Docker
docker-compose restart backend

# systemd
sudo systemctl restart ainovel-backend
```

### 数据库备份

```bash
# PostgreSQL 数据库备份
docker exec ainovel-postgres pg_dump -U ainovel ainovel > backup_$(date +%Y%m%d).sql

# 或使用 pg_dump (如果直接访问数据库)
pg_dump -h localhost -U ainovel ainovel > backup_$(date +%Y%m%d).sql
```

## 🔄 回滚

如果部署出现问题，可以快速回滚：

```bash
# 1. 回退代码
git checkout <previous-commit>

# 2. 同步依赖到之前的版本
uv sync --frozen

# 3. 回滚数据库（如果需要）
uv run alembic downgrade -1

# 4. 重启服务
sudo systemctl restart ainovel-backend
```

## 🐛 故障排除

### 服务无法启动

1. 检查日志：`sudo journalctl -u ainovel-backend -n 50`
2. 检查端口占用：`lsof -i :8000`
3. 检查权限：确保服务用户有读写权限
4. 检查环境变量：`uv run python -c "from app.core.config import settings; print(settings)"`

### 依赖问题

```bash
# 清理并重新同步
rm -rf .venv uv.lock
uv sync
```

### 性能问题

1. 增加 worker 数量
2. 启用数据库连接池
3. 配置缓存（Redis）
4. 使用 CDN 加速静态资源

## 📚 相关资源

- [uv 文档](https://github.com/astral-sh/uv)
- [FastAPI 部署指南](https://fastapi.tiangolo.com/deployment/)
- [Uvicorn 部署](https://www.uvicorn.org/deployment/)
- [Gunicorn 配置](https://docs.gunicorn.org/en/stable/configure.html)

