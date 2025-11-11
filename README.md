# 📚 AINovel - AI 驱动的小说创作平台

一个基于 AI 的智能小说创作平台，帮助作者更高效地创作优质内容。

## ✨ 特性

- 🤖 **AI 辅助创作** - 集成 DeepSeek、OpenAI 等 AI 服务
- 📝 **智能大纲** - AI 辅助生成和优化故事大纲
- 👥 **角色管理** - 详细的角色档案和关系管理
- 🎭 **矛盾体系** - 故事冲突和矛盾管理
- 💾 **对象存储** - MinIO 管理文档和素材
- 💳 **支付集成** - 支持支付宝、微信支付、Stripe
- 🔐 **安全可靠** - JWT 认证、数据加密、用户隔离

## 🚀 快速开始

### 本地开发

```bash
# 1. 克隆项目
git clone <repository-url>
cd novel

# 2. 配置后端（可选）
cd backend
cp env.local.example .env.local

# 3. 启动后端（一键启动）
./start-dev.sh

# 4. 启动前端 - Electron 桌面端（新终端）
cd frontend-electron
cp env.example .env
npm install
npm run dev
```

> **注意**: `frontend/` 目录仅作为参考，新项目使用 `frontend-electron/` (Electron + React + TipTap)

访问:
- Electron 桌面应用: 自动启动窗口
- 后端 API: http://localhost:8888
- API 文档: http://localhost:8888/docs

### 生产部署

```bash
# 1. 配置环境
cp backend/docker/env.prod.example backend/docker/.env.prod
vim backend/docker/.env.prod  # 修改所有密码和密钥

# 2. 启动所有服务
docker compose --env-file backend/docker/.env.prod -f backend/docker/docker-compose.prod.yml up -d

# 3. 查看状态
docker compose -f backend/docker/docker-compose.prod.yml ps
```

详细说明请参考 [STARTUP.md](STARTUP.md)

## 📁 项目结构

```
novel/
├── backend/                      # 后端服务 (FastAPI + Python)
│   ├── app/                      # 应用代码
│   ├── docker/                   # Docker 配置
│   │   ├── docker-compose.local.yml  # 本地开发配置
│   │   ├── docker-compose.prod.yml   # 生产环境配置
│   │   ├── env.local.example        # Docker 本地配置模板
│   │   ├── env.prod.example         # Docker 生产配置模板
│   │   ├── postgres/                # PostgreSQL 初始化脚本
│   │   └── pgadmin/                 # PgAdmin 配置
│   ├── env.local.example         # 后端本地配置模板
│   ├── env.prod.example          # 后端生产配置模板
│   └── start-dev.sh              # 本地开发启动脚本
│
├── frontend-electron/            # 桌面端应用 (Electron + React + TipTap)
│   ├── electron/                 # Electron 主进程
│   ├── src/                      # React 源代码
│   │   ├── api/                  # API 接口层
│   │   ├── components/           # React 组件
│   │   │   ├── editor/           # TipTap 编辑器
│   │   │   ├── layout/           # 布局组件
│   │   │   └── ui/               # UI 组件 (Shadcn)
│   │   └── stores/               # Zustand 状态管理
│   ├── env.example               # 环境配置模板
│   └── package.json              # 依赖管理
│
├── frontend/                     # 【仅作参考】旧版 Web 前端
│
└── STARTUP.md                    # 启动指南
```

## 🛠️ 技术栈

### 后端
- **框架**: FastAPI
- **语言**: Python 3.12+
- **包管理**: uv
- **数据库**: PostgreSQL
- **ORM**: SQLAlchemy + Alembic
- **缓存**: Redis
- **对象存储**: MinIO
- **日志**: loguru

### 前端 (Electron 桌面端) 🆕
- **应用框架**: Electron 33.x - 跨平台桌面应用
- **UI 框架**: React 18 + TypeScript
- **构建工具**: Vite 5.x
- **富文本编辑器**: TipTap 2.x (基于 ProseMirror)
- **UI 组件库**: Tailwind CSS + Shadcn UI
- **状态管理**: Zustand
- **图标库**: Lucide React
- **HTTP 客户端**: Axios

> **特色功能**: 
> - 🎯 类 Cursor 的编辑体验
> - 📝 TipTap 强大的富文本编辑能力
> - 🖥️ 原生桌面应用体验
> - 💾 本地化数据管理

### 基础设施
- **容器化**: Docker + Docker Compose
- **代理**: Nginx (可选)
- **邮件测试**: MailHog (开发环境)
- **时区**: Asia/Shanghai (上海)

## 📝 配置说明

### 配置文件位置

- **后端配置**: `backend/.env.local` (本地) / `backend/.env.prod` (生产)
- **前端配置**: `frontend/.env.local` (本地) / `frontend/.env.production` (生产)
- **Docker 配置**: `backend/docker/.env.local` (本地) / `backend/docker/.env.prod` (生产)

### 配置优先级

- 本地: `.env.local` > `.env` > 默认值
- 生产: `.env.prod` / `.env.production` > `.env` > 默认值

详细配置说明请参考各目录下的 `env.*.example` 文件。

## 🔐 安全注意

生产环境部署前，**必须修改**以下配置:

- ✅ 数据库密码
- ✅ MinIO 访问密钥
- ✅ Redis 密码
- ✅ JWT 密钥
- ✅ 密码加密盐值

所有 `.env*` 文件已加入 `.gitignore`，不会提交到代码库。

## 🌍 时区配置

所有服务统一使用 **Asia/Shanghai (上海时区)**，确保时间一致性。

## 📚 文档

- [STARTUP.md](STARTUP.md) - 启动指南
- [QUICK_START.md](QUICK_START.md) - 详细安装指南
- [backend/README.md](backend/README.md) - 后端开发文档
- [frontend/README.md](frontend/README.md) - 前端开发文档
- [DEPLOYMENT.md](DEPLOYMENT.md) - 部署指南

## 🤝 开发流程

```bash
# 1. 启动开发环境
cd backend && ./start-dev.sh      # 后端
cd frontend && npm run dev        # 前端

# 2. 开发代码
# ...

# 3. 数据库迁移（如有数据库变更）
cd backend
uv run alembic revision --autogenerate -m "描述"
uv run alembic upgrade head

# 4. 添加依赖
cd backend && uv add package-name    # 后端
cd frontend && npm install package   # 前端
```

## 🐛 故障排除

### 端口被占用

```bash
# 查看端口占用
lsof -i :8000  # 后端
lsof -i :5173  # 前端
lsof -i :5432  # PostgreSQL

# 停止 Docker 服务
docker compose -f backend/docker/docker-compose.local.yml down
```

### Docker 服务问题

```bash
# 查看日志
docker logs ainovel-postgres
docker logs ainovel-minio
docker logs ainovel-redis

# 重启服务
docker compose -f backend/docker/docker-compose.local.yml restart

# 完全重置（会删除数据）
docker compose -f backend/docker/docker-compose.local.yml down -v
```

更多问题请参考 [STARTUP.md](STARTUP.md) 中的故障排除部分。

## 📄 许可证

[MIT License](LICENSE)

## 🙏 致谢

感谢所有贡献者和开源项目的支持！

---

**Happy Coding!** 🎉

