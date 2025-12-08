# Auth-Service 快速启动指南

## 一键启动

```bash
cd auth-service
./start.sh
```

启动脚本会自动：
1. ✅ 检查并启动 PostgreSQL Docker 容器
2. ✅ 等待数据库就绪
3. ✅ 创建表结构（使用 6 位 UUID 作为用户 ID）
4. ✅ 启动应用服务（端口 8887）

## 验证

启动成功后，访问：
- **API 文档**: http://localhost:8887/docs
- **健康检查**: http://localhost:8887/health

## 测试注册

```bash
curl -X POST http://localhost:8887/api/users/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "test123456",
    "name": "Test User"
  }'
```

注册成功后，检查返回的用户 ID 应该是 6 位 UUID 格式（如 `"aB3xYz"`）。

## 常见问题

### ModuleNotFoundError: No module named 'requests'

**原因**: 没有使用 `uv run` 运行，或虚拟环境未激活

**解决**: 
```bash
# 使用启动脚本（推荐）
./start.sh

# 或手动使用 uv run
uv run uvicorn app.main:app --host 0.0.0.0 --port 8887 --reload
```

### 数据库连接失败

**解决**: 确保 Docker 容器正在运行
```bash
docker ps | grep ainovel-auth-postgres
```

### 端口被占用

**解决**: 修改 `.env` 文件中的端口，或停止占用端口的进程

