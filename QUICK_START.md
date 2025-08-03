# NovelAI 快速部署指南

## 🚀 一键部署

### 1. 配置部署脚本

在使用部署脚本之前，请先从模板创建部署脚本并配置密码：

```bash
# 从模板创建部署脚本
cp deploy.sh.template deploy.sh
cp deploy-frontend.sh.template deploy-frontend.sh
cp deploy-all.sh.template deploy-all.sh

# 添加执行权限
chmod +x deploy.sh deploy-frontend.sh deploy-all.sh

# 编辑部署脚本，找到以下行并填入您的密码：
REGISTRY_PASSWORD=""  # 请填入您的阿里云镜像仓库密码
```

**重要提示：**
- 模板文件（`.template`）可以安全地提交到版本控制
- 实际的部署脚本（包含密码）已被 `.gitignore` 忽略，不会被提交

### 2. 部署选项

#### 选项一：前后端分离部署（推荐）

```bash
# 部署后端
./deploy.sh v1.0.0

# 部署前端
./deploy-frontend.sh v1.0.0
```

#### 选项二：一键部署

```bash
# 同时部署前后端
./deploy-all.sh v1.0.0
```

#### 选项三：本地开发环境

```bash
# 启动本地开发环境
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f
```

## 📋 部署要求

### 系统要求
- Docker 20.10+
- Docker Compose 2.0+
- 至少 2GB 可用内存
- 至少 5GB 可用磁盘空间

### 网络要求
- 80 端口（前端服务）
- 8000 端口（后端服务）

## 🔧 服务器部署

### 1. 拉取并运行镜像

```bash
# 后端服务
docker run -d \
  --name novelai-backend \
  -p 8000:8000 \
  -e DATABASE_URL="sqlite:///app/data/app.db" \
  -v novelai_data:/app/data \
  registry.cn-hangzhou.aliyuncs.com/harrison/novelai:latest

# 前端服务
docker run -d \
  --name novelai-frontend \
  -p 80:80 \
  registry.cn-hangzhou.aliyuncs.com/harrison/novelai-frontend:latest
```

### 2. 使用 Docker Compose（推荐）

```bash
# 下载 docker-compose.yml 文件到服务器
wget https://raw.githubusercontent.com/your-repo/novelai/main/docker-compose.yml

# 启动服务
docker-compose up -d
```

## 🔍 健康检查

```bash
# 检查后端健康状态
curl http://localhost:8000/health

# 检查前端健康状态
curl http://localhost/health
```

## 📊 监控和日志

```bash
# 查看容器状态
docker ps

# 查看后端日志
docker logs -f novelai-backend

# 查看前端日志
docker logs -f novelai-frontend

# 查看资源使用情况
docker stats
```

## 🔄 更新部署

```bash
# 停止现有服务
docker-compose down

# 拉取最新镜像
docker-compose pull

# 重新启动服务
docker-compose up -d
```

## ❗ 故障排除

### 常见问题

1. **端口被占用**
   ```bash
   # 检查端口占用
   netstat -tlnp | grep :8000
   netstat -tlnp | grep :80
   ```

2. **镜像拉取失败**
   ```bash
   # 检查网络连接
   ping registry.cn-hangzhou.aliyuncs.com
   
   # 重新登录镜像仓库
   docker login registry.cn-hangzhou.aliyuncs.com
   ```

3. **容器启动失败**
   ```bash
   # 查看详细错误信息
   docker logs novelai-backend
   docker logs novelai-frontend
   ```

4. **数据库连接问题**
   ```bash
   # 检查数据卷
   docker volume ls
   docker volume inspect novelai_backend_data
   ```

### 获取帮助

如果遇到问题，请：
1. 查看容器日志
2. 检查网络连接
3. 确认端口未被占用
4. 验证环境变量配置

## 🔐 安全建议

1. **生产环境配置**
   - 修改默认端口
   - 配置 HTTPS
   - 设置防火墙规则
   - 定期更新镜像

2. **数据备份**
   ```bash
   # 备份数据卷
   docker run --rm -v novelai_backend_data:/data -v $(pwd):/backup alpine tar czf /backup/backup.tar.gz /data
   
   # 恢复数据卷
   docker run --rm -v novelai_backend_data:/data -v $(pwd):/backup alpine tar xzf /backup/backup.tar.gz -C /
   ```

## 📞 联系支持

如需技术支持，请提供：
- 错误日志
- 系统环境信息
- 部署配置
- 复现步骤