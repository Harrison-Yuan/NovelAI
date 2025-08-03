# NovelAI 部署指南

## 部署策略分析

### 推荐方案：前后端分离部署

经过分析，推荐采用**前后端分离部署**的策略，原因如下：

1. **技术栈差异**：前端使用 React+Vite，后端使用 FastAPI+Python
2. **扩展性更好**：可以独立扩展前端和后端服务
3. **维护性更强**：前后端可以独立更新和部署
4. **资源优化**：前端可以部署到 CDN，后端可以部署到计算资源
5. **开发效率**：团队可以并行开发和部署

## 文件结构

```
.
├── backend/
│   ├── Dockerfile              # 后端 Docker 配置
│   └── .dockerignore          # 后端 Docker 忽略文件
├── frontend/
│   ├── Dockerfile              # 前端 Docker 配置
│   ├── nginx.conf             # Nginx 配置
│   └── .dockerignore          # 前端 Docker 忽略文件
├── docker-compose.yml          # 本地开发环境编排
├── deploy.sh                   # 后端部署脚本
├── deploy-frontend.sh          # 前端部署脚本
└── DEPLOYMENT.md              # 本文档
```

## 快速部署

### 1. 后端部署

```bash
# 部署后端到阿里云镜像仓库
./deploy.sh v1.0.0
```

### 2. 前端部署

```bash
# 部署前端到阿里云镜像仓库
./deploy-frontend.sh v1.0.0
```

### 3. 本地开发环境

```bash
# 启动完整的开发环境
docker-compose up -d

# 仅启动后端
docker-compose up -d backend

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

## 生产环境部署

### 服务器要求

- **操作系统**：Linux (推荐 Ubuntu 20.04+)
- **内存**：最少 2GB，推荐 4GB+
- **存储**：最少 20GB
- **Docker**：版本 20.0+
- **Docker Compose**：版本 2.0+

### 后端部署

```bash
# 拉取镜像
docker pull registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest

# 运行容器
docker run -d \
  --name novelai-backend \
  -p 8000:8000 \
  -v /data/novelai:/app/data \
  --restart unless-stopped \
  registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest
```

### 前端部署

```bash
# 拉取镜像
docker pull registry.cn-hangzhou.aliyuncs.com/harrison/novelai-frontend:latest

# 运行容器
docker run -d \
  --name novelai-frontend \
  -p 80:80 \
  --restart unless-stopped \
  registry.cn-hangzhou.aliyuncs.com/harrison/novelai-frontend:latest
```

## 环境变量配置

### 后端环境变量

创建 `.env` 文件：

```bash
# 数据库配置
DATABASE_URL=sqlite:///app/data/app.db

# API 配置
API_HOST=0.0.0.0
API_PORT=8000

# 安全配置
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# CORS 配置
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173

# 日志级别
LOG_LEVEL=INFO
```

### 前端环境变量

创建 `.env.production` 文件：

```bash
# API 基础地址
VITE_API_BASE_URL=http://your-backend-domain:8000

# 应用配置
VITE_APP_TITLE=NovelAI
VITE_APP_VERSION=1.0.0
```

## 监控和日志

### 查看容器状态

```bash
# 查看运行中的容器
docker ps

# 查看容器日志
docker logs novelai-backend
docker logs novelai-frontend

# 实时查看日志
docker logs -f novelai-backend
```

### 健康检查

```bash
# 后端健康检查
curl http://localhost:8000/health

# 前端健康检查
curl http://localhost/health
```

## 备份和恢复

### 数据备份

```bash
# 备份数据库
docker exec novelai-backend cp /app/data/app.db /app/data/backup_$(date +%Y%m%d_%H%M%S).db

# 复制到宿主机
docker cp novelai-backend:/app/data/ ./backup/
```

### 数据恢复

```bash
# 停止容器
docker stop novelai-backend

# 恢复数据
docker cp ./backup/data/ novelai-backend:/app/

# 启动容器
docker start novelai-backend
```

## 更新部署

### 滚动更新

```bash
# 拉取新镜像
docker pull registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest

# 停止旧容器
docker stop novelai-backend

# 删除旧容器
docker rm novelai-backend

# 启动新容器
docker run -d \
  --name novelai-backend \
  -p 8000:8000 \
  -v /data/novelai:/app/data \
  --restart unless-stopped \
  registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest
```

## 故障排除

### 常见问题

1. **端口占用**
   ```bash
   # 查看端口占用
   netstat -tulpn | grep :8000
   
   # 杀死占用进程
   sudo kill -9 <PID>
   ```

2. **容器启动失败**
   ```bash
   # 查看详细错误信息
   docker logs novelai-backend
   
   # 进入容器调试
   docker exec -it novelai-backend /bin/bash
   ```

3. **镜像拉取失败**
   ```bash
   # 重新登录阿里云镜像仓库
   docker login --username=y769062159@qq.com registry.cn-hangzhou.aliyuncs.com
   ```

### 性能优化

1. **资源限制**
   ```bash
   # 限制容器资源使用
   docker run -d \
     --name novelai-backend \
     --memory=2g \
     --cpus=1.0 \
     -p 8000:8000 \
     registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest
   ```

2. **数据库优化**
   - 定期清理日志
   - 优化数据库索引
   - 考虑使用 PostgreSQL 替代 SQLite

## 安全建议

1. **网络安全**
   - 使用防火墙限制端口访问
   - 配置 HTTPS
   - 使用反向代理

2. **容器安全**
   - 定期更新镜像
   - 使用非 root 用户运行
   - 限制容器权限

3. **数据安全**
   - 定期备份数据
   - 加密敏感数据
   - 使用安全的密钥管理

## 联系支持

如果在部署过程中遇到问题，请：

1. 查看日志文件
2. 检查网络连接
3. 验证配置文件
4. 联系技术支持