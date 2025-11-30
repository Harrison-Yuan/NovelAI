# Redis 端口配置说明

## 默认端口

为了避免与系统或其他服务的 Redis 冲突，auth-service 默认使用 **6380** 端口（而不是标准的 6379）。

## 配置方式

### 方式一：使用环境变量（推荐）

在 `.env` 文件中配置：

```bash
# 使用默认端口 6380
REDIS_PORT=6380

# 或使用自定义端口
REDIS_PORT=6381
```

### 方式二：使用 REDIS_URL

```bash
# 使用默认端口 6380
REDIS_URL=redis://localhost:6380/0

# 或使用自定义端口
REDIS_URL=redis://localhost:6381/0

# 带密码
REDIS_URL=redis://:password@localhost:6380/0
```

## Docker 部署

### 开发环境

`docker/docker-compose.dev.yml` 已配置为使用 6380 端口：

```yaml
redis:
  ports:
    - "${REDIS_PORT:-6380}:6379"  # 主机端口:容器端口
```

这意味着：
- 容器内部使用标准端口 6379
- 主机映射到 6380 端口（可通过环境变量修改）

### 修改端口

如果需要使用其他端口，在 `.env` 中设置：

```bash
REDIS_PORT=6381  # 使用 6381 端口
```

然后重启 Docker 容器：

```bash
docker-compose -f docker/docker-compose.dev.yml down
docker-compose -f docker/docker-compose.dev.yml up -d redis
```

## 本地开发（不使用 Docker）

如果本地已有 Redis 服务运行在 6379，可以：

1. **使用不同的端口启动本地 Redis**：
```bash
redis-server --port 6380
```

2. **或连接到远程 Redis**：
```bash
REDIS_HOST=remote-redis-host
REDIS_PORT=6379
```

## 端口冲突检查

启动脚本会自动检查 Redis 连接，如果连接失败会显示错误信息。

手动检查端口是否被占用：

```bash
# macOS/Linux
lsof -i :6380

# 或使用 netstat
netstat -an | grep 6380
```

## 注意事项

1. **Docker 容器内部始终使用 6379**：容器内的 Redis 服务使用标准端口 6379，只有主机端口映射到 6380。

2. **应用连接配置**：应用连接 Redis 时，如果使用 Docker，应使用容器名 `redis` 和端口 `6379`（容器内部）；如果直接连接，使用 `localhost` 和 `6380`（主机端口）。

3. **环境变量优先级**：
   - `REDIS_URL` > 单独配置（`REDIS_HOST`, `REDIS_PORT` 等）
   - Docker 部署时，建议使用容器名：`REDIS_HOST=redis`

## 示例配置

### 开发环境（Docker）

```bash
# .env
REDIS_HOST=redis  # Docker 容器名
REDIS_PORT=6379   # 容器内部端口
# 或
REDIS_URL=redis://redis:6379/0
```

### 生产环境（独立 Redis 服务）

```bash
# .env
REDIS_HOST=redis.example.com
REDIS_PORT=6380
REDIS_PASSWORD=your_password
# 或
REDIS_URL=redis://:your_password@redis.example.com:6380/0
```

### 本地开发（不使用 Docker）

```bash
# .env
REDIS_HOST=localhost
REDIS_PORT=6380
# 或
REDIS_URL=redis://localhost:6380/0
```

