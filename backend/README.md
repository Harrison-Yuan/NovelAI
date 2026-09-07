# AINovel 后端服务

## 🚀 架构升级 - LangGraph Agent

**重大更新**: 后端已升级为基于 **LangGraph** 的智能 Agent 架构，实现类似 **Cursor** 的实时交互体验！

### 核心特性

- ✨ **实时 WebSocket 通信** - 流式输出，实时反馈
- 🤖 **LangGraph 状态图** - 复杂工作流编排
- 🔧 **智能工具选择** - AI 自动规划和执行任务
- 💾 **状态持久化** - 支持断点续传和恢复
- 🎯 **上下文感知** - 理解小说创作上下文
- 🌊 **流式生成** - 实时打字效果

### 快速开始

1. **LangGraph Agent** (推荐) 🌟
   - 完整文档: [`LANGGRAPH_COMPLETE_SUMMARY.md`](./LANGGRAPH_COMPLETE_SUMMARY.md)
   - 架构设计: [`LANGGRAPH_ARCHITECTURE.md`](./LANGGRAPH_ARCHITECTURE.md)
   - 实施指南: [`LANGGRAPH_IMPLEMENTATION_GUIDE.md`](./LANGGRAPH_IMPLEMENTATION_GUIDE.md)

2. **Simple Agent** (备选)
   - 快速体验: [`QUICK_START_AGENT.md`](./QUICK_START_AGENT.md)
   - API 使用: [`AGENT_USAGE_GUIDE.md`](./AGENT_USAGE_GUIDE.md)

---

## 🚀 快速开始

### 系统要求
- Python 3.12+
- [uv](https://github.com/astral-sh/uv) - 快速的 Python 包管理器
- PostgreSQL 15+ (推荐) 或 Docker

### 安装 uv

```bash
# macOS 和 Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# 或使用 pip
pip install uv

# 或使用 Homebrew (macOS)
brew install uv
```

### 一键启动（本地开发）

```bash
# 从 backend 目录启动
cd backend
./start-dev.sh
```

脚本会自动：
- ✅ 启动 Docker 基础服务（PostgreSQL, MinIO, Redis, MailHog）
- ✅ 等待所有服务就绪
- ✅ 执行数据库迁移
- ✅ 初始化应用模板
- ✅ **自动检测端口占用（默认 18888）**：占用者是本项目旧进程则清理，是其他项目的进程则报错中止
- ✅ 启动后端服务（支持热重载）

### 端口占用处理

后端默认监听 **18888**（定义处：`app/core/settings.py` 的 `SERVER_PORT`）。要换端口只需设环境变量，不必改代码：

```bash
export AINOVEL_PORT=28888 && ./start-dev.sh
```

前端对应地设 `VITE_API_BASE_URL=http://localhost:28888`。

手动清理端口：

```bash
./kill-port.sh 18888
```

注意该脚本**只清理本项目（工作目录位于仓库内）的进程**；若端口被其他项目占用会返回退出码 2 并中止启动，不会代杀别人的服务。

### 数据库配置

项目使用 **PostgreSQL** 作为数据库。

**快速启动 (使用 Docker):**
```bash
docker run --name ainovel-postgres \
  -e POSTGRES_USER=ainovel \
  -e POSTGRES_PASSWORD=ainovel_password \
  -e POSTGRES_DB=ainovel \
  -p 5432:5432 \
  -d postgres:15-alpine
```

**创建 `.env` 文件:**
```bash
# 数据库配置
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_password
AINOVEL_POSTGRES_DB=ainovel

# 或使用完整URL (优先级更高)
# AINOVEL_DATABASE_URL=postgresql://ainovel:password@localhost:5432/ainovel

# 其他配置
ENV=development
AINOVEL_SECRET_KEY=your-secret-key-here
```

详细配置请参考 [DATABASE_SETUP.md](./DATABASE_SETUP.md)

## 📦 依赖管理

本项目使用 [uv](https://github.com/astral-sh/uv) 进行包管理，它比 pip 快 10-100 倍！

### 常用命令

```bash
# 添加依赖
uv add package-name

# 添加开发依赖
uv add --dev package-name

# 移除依赖
uv remove package-name

# 更新依赖
uv sync --upgrade

# 运行命令
uv run python script.py
uv run alembic upgrade head
uv run pytest
```

### 手动启动（不推荐）

如果需要手动启动：

```bash
# 同步依赖
uv sync

# 启动服务
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 📝 开发指南

### 项目结构

```
backend/
├── app/                    # 应用代码
│   ├── api/               # API 路由
│   ├── core/              # 核心配置
│   ├── models/            # 数据模型
│   ├── schemas/           # Pydantic 模式
│   ├── services/          # 业务逻辑
│   └── main.py            # 应用入口
├── pyproject.toml         # 项目配置和依赖
├── .python-version        # Python 版本
├── start_backend.sh       # 启动脚本
└── Dockerfile             # Docker 配置
```

### 数据库迁移

```bash
# 创建新迁移
uv run alembic revision --autogenerate -m "描述"

# 应用迁移
uv run alembic upgrade head

# 回滚迁移
uv run alembic downgrade -1
```

### 运行测试

```bash
# 运行所有测试
uv run pytest

# 运行特定测试
uv run pytest tests/test_api.py

# 查看覆盖率
uv run pytest --cov=app
```

## 🐛 故障排除

### uv 命令未找到

```bash
# 安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 重新加载 shell
source ~/.zshrc  # 或 ~/.bashrc
```

### 端口被占用

```bash
# 查找占用端口的进程
lsof -i :18888

# 杀死进程
kill -9 <PID>
```

### 依赖同步失败

```bash
# 删除锁文件和虚拟环境
rm -rf uv.lock .venv

# 重新同步
uv sync
```

### 数据库连接问题

1. 检查 `.env` 文件中的 PostgreSQL 配置
2. 确保 PostgreSQL 服务正在运行：`sudo systemctl status postgresql`
3. 测试数据库连接：`psql -U ainovel -d ainovel`
4. 查看详细配置指南：[DATABASE_SETUP.md](./DATABASE_SETUP.md)

## 🌐 API 访问

默认访问地址：http://localhost:18888（可用 `AINOVEL_PORT` 覆盖）

- **API 文档**：http://localhost:18888/docs
- **健康检查**：http://localhost:18888/health
- **数据库测试**：http://localhost:18888/db-test

## MinIO存储服务

本项目集成了MinIO对象存储服务，用于存储和管理与小说创作相关的文件，如参考图片、素材资料等。

### 配置方法

1. 复制`.env.example`为`.env`并配置MinIO参数：
   ```
   AINOVEL_MINIO_ENDPOINT=img.cosvast.cn
   AINOVEL_MINIO_PORT=9000
   AINOVEL_MINIO_ACCESS_KEY=harrison
   AINOVEL_MINIO_SECRET_KEY=您的密码
   AINOVEL_MINIO_SECURE=True
   AINOVEL_MINIO_PUBLIC_BUCKET=ainovel-public
   AINOVEL_MINIO_PRIVATE_BUCKET=ainovel-private
   ```

2. 依赖已包含在 `pyproject.toml` 中，运行 `uv sync` 即可安装

详细说明请参考 [README.MinIO.md](README.MinIO.md)

## 🐳 Docker 部署

```bash
# 构建镜像
docker build -t ainovel-backend .

# 运行容器
docker run -p 18888:18888 ainovel-backend

# 或使用 docker-compose
docker-compose up backend
```

## 📚 更多文档

- [DATABASE_SETUP.md](./DATABASE_SETUP.md) - PostgreSQL 配置和优化指南
- [BACKEND_STARTUP.md](./BACKEND_STARTUP.md) - 详细的启动和使用指南
- [UV_DEPLOYMENT.md](./UV_DEPLOYMENT.md) - 完整的部署指南
- [PAYMENT_SYSTEM_BEST_PRACTICES.md](./PAYMENT_SYSTEM_BEST_PRACTICES.md) - 支付系统最佳实践
- [PERFORMANCE_OPTIMIZATION.md](./PERFORMANCE_OPTIMIZATION.md) - 性能优化指南
- [app/core/LOGGING_USAGE.md](./app/core/LOGGING_USAGE.md) - 日志使用指南

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支：`git checkout -b feature/amazing-feature`
3. 提交更改：`git commit -m 'Add amazing feature'`
4. 推送到分支：`git push origin feature/amazing-feature`
5. 提交 Pull Request

## 📄 许可证

本项目采用 MIT 许可证。 