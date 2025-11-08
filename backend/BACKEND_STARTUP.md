# 后端启动指南

## 前置要求

- Python 3.12+
- PostgreSQL 15+
- [uv](https://github.com/astral-sh/uv) 包管理器

## 🚀 快速启动

### 1. 启动 PostgreSQL 数据库

**使用 Docker (推荐):**
```bash
docker run --name ainovel-postgres \
  -e POSTGRES_USER=ainovel \
  -e POSTGRES_PASSWORD=ainovel_password \
  -e POSTGRES_DB=ainovel \
  -p 5432:5432 \
  -d postgres:15-alpine
```

**或本地安装 PostgreSQL** (查看 [DATABASE_SETUP.md](./DATABASE_SETUP.md))

### 2. 配置环境变量

创建 `backend/.env` 文件:
```bash
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_password
AINOVEL_POSTGRES_DB=ainovel
```

### 3. 启动后端服务

```bash
cd backend
scripts/start_backend.sh
```

## 📦 关于 uv

uv 是一个极快的 Python 包管理器和项目管理工具，用 Rust 编写，具有以下优势：

- ⚡ **极快的速度**：比 pip 快 10-100 倍
- 🔒 **可靠的依赖解析**：确保依赖一致性
- 🎯 **简化的工作流**：自动管理虚拟环境
- 📦 **现代化的包管理**：使用 `pyproject.toml` 标准

### 安装 uv

如果你还没有安装 uv，请运行：

```bash
# macOS 和 Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# 或使用 pip
pip install uv

# 或使用 Homebrew (macOS)
brew install uv
```

## 📋 启动脚本功能

`start_backend.sh` 脚本会自动：

1. ✅ 检查 uv 是否安装
2. ✅ 同步项目依赖（自动创建/更新虚拟环境）
3. ✅ 启动后端服务在端口 8000（开发模式，支持热重载）

## ⚠️ 重要提醒

- **不要直接运行 `python run.py` 或 `uvicorn` 命令**
- **始终使用 `./start_backend.sh` 启动脚本**
- 这样可以确保：
  - 使用 uv 管理的虚拟环境
  - 依赖版本一致性
  - 快速的包安装和更新
  - 保持开发环境一致性

## 🔧 手动启动（不推荐）

如果必须手动启动，请确保按以下步骤：

```bash
cd backend

# 同步依赖
uv sync

# 启动服务
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 📝 依赖管理

### 添加新依赖

```bash
# 添加生产依赖
uv add package-name

# 添加开发依赖
uv add --dev package-name

# 添加特定版本
uv add "package-name>=1.0.0"
```

### 更新依赖

```bash
# 更新所有依赖
uv sync --upgrade

# 更新特定包
uv add --upgrade package-name
```

### 移除依赖

```bash
uv remove package-name
```

## 🐳 Docker 部署

项目的 Dockerfile 已更新为使用 uv：

```bash
# 构建镜像
docker build -t ainovel-backend .

# 运行容器
docker run -p 8000:8000 ainovel-backend

# 或使用 docker-compose
docker-compose up backend
```

## 🐛 故障排除

### uv 未找到

如果提示 `uv: command not found`：

1. 确保已安装 uv：`curl -LsSf https://astral.sh/uv/install.sh | sh`
2. 重新加载 shell 配置：`source ~/.bashrc` 或 `source ~/.zshrc`
3. 检查 PATH：`echo $PATH` 应包含 `~/.cargo/bin`

### 依赖同步失败

如果 `uv sync` 失败：

1. 删除锁文件：`rm uv.lock`
2. 重新同步：`uv sync`
3. 如果仍然失败，检查 `pyproject.toml` 中的依赖版本约束

### 启动脚本权限问题

```bash
chmod +x start_backend.sh
```

### Python 版本问题

项目需要 Python 3.12+，uv 会自动使用 `.python-version` 文件中指定的版本。

如果需要安装特定 Python 版本：

```bash
uv python install 3.12
```

## 📝 开发规范

- ✅ 所有后端开发都应使用 uv 管理的环境
- ✅ 新增依赖使用 `uv add` 命令，会自动更新 `pyproject.toml`
- ✅ 依赖配置统一在 `pyproject.toml` 中管理
- ✅ 使用启动脚本可以自动同步依赖

## 🔄 从旧方式迁移

如果你之前使用 venv + pip：

1. 安装 uv
2. 删除旧的虚拟环境：`rm -rf venv`
3. 运行启动脚本：`./start_backend.sh`

uv 会自动创建新的虚拟环境并安装所有依赖。

## 📚 更多资源

- [uv 官方文档](https://github.com/astral-sh/uv)
- [pyproject.toml 规范](https://packaging.python.org/en/latest/specifications/declaring-project-metadata/)