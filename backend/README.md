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

### 想读懂这套代码，从这里进

这里原本挂着一排文档链接，而它们**一份都不在仓里**——⚠️ `LANGGRAPH_COMPLETE_SUMMARY.md`、`LANGGRAPH_ARCHITECTURE.md`、`LANGGRAPH_IMPLEMENTATION_GUIDE.md`、`QUICK_START_AGENT.md`、`AGENT_USAGE_GUIDE.md` 五条全是死链（2026-11-02 现跑对账）。仓里真正在维护的那几份是：

- 架构与工程决策（含「每条债的现场与处置」那张 N 表）：[ARCHITECTURE.md](../ARCHITECTURE.md)
- Agent 契约、上下文预算、harness 对齐：[docs/harness-alignment.md](../docs/harness-alignment.md)、[docs/agent-rules.md](../docs/agent-rules.md)
- 会话事件溯源与投影：[docs/transcript-projection.md](../docs/transcript-projection.md)
- 数据住在哪（文件 vs SQLite，逐条实测）：[docs/data-sources.md](../docs/data-sources.md)
- 创作场景与不变量：[docs/creation-scenarios.md](../docs/creation-scenarios.md)
- 改动影响面台账：[docs/impact-surface.md](../docs/impact-surface.md)
- 后端护栏（工具层不许做什么）：[docs/backend-guardrails.md](../docs/backend-guardrails.md)

---

## 🚀 快速开始

### 系统要求
- Python 3.12+
- [uv](https://github.com/astral-sh/uv) - 快速的 Python 包管理器
- 数据库：**开发/桌面形态不需要任何外部服务** —— 默认 SQLite（`{USER_DATA_DIR}/novelai.db`，
  macOS/Linux 是 `~/.novelai/novelai.db`，Windows 是 `%LOCALAPPDATA%\.novelai\novelai.db`，
  由 `app/core/settings.py` 的 `AINOVEL_DATABASE_TYPE` 决定，默认值就是 `sqlite`）。
  PostgreSQL 只在服务器形态用（见下面「数据库配置」那一节的前提）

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

脚本实际做的事（2026-11-02 对着 [start-dev.sh](start-dev.sh) 逐段核过）：

1. 检查 `uv` 是否装了；设线程数上限与 `ENV=development`
2. 看 `backend/.env` 在不在（不在就用默认配置，**不会**替你创建）
3. 打印它用的嵌入式形态：SQLite / 关键词扫描 + L1 索引 / L1 只读投影做图谱 / 内存缓存 / 本地文件
4. `uv sync` 同步依赖
5. 处理端口占用（默认 18888）：占用者是本项目旧进程就清理，是别人的进程就报错中止（不代杀）
6. 起认证服务（嵌入式，另开一个 SQLite 后端）与主后端 `uvicorn app.main:app --reload`

⚠️ 上一版这里写着「✅ 启动 Docker 基础服务（PostgreSQL, MinIO, Redis, MailHog）」「✅ 等待所有服务就绪」
「✅ 初始化应用模板」三条 —— **脚本里没有这三件事**，它第 5 行和第 83 行自己写的正好相反
（「使用嵌入式服务,无需Docker」）。「初始化 DeepSeek 模板」那一步确实曾存在，因它的读者
`app/services/deepseek_service.py` 已在零读者清理里删除，脚本只留了一句注释交代（`start-dev.sh:120-121`）。
⚠️ 还有一步「📊 执行数据库迁移」(`uv run alembic upgrade head`) 也曾在第 4 步里，**2026-11-02 撤掉了**：
它每次启动都失败而脚本把它打印成「可能已是最新」（原因见下面「数据库迁移」那一节）。
建表靠的是服务启动时 `setup_db()` 的 `create_all`，不靠迁移。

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

**默认是 SQLite，不是 PostgreSQL。** `app/core/settings.py` 那个 `AINOVEL_DATABASE_TYPE` 的默认值
就是 `sqlite`，库文件落在 `USER_DATA_DIR`（默认 macOS/Linux `~/.novelai/novelai.db`、
Windows `%LOCALAPPDATA%\.novelai\novelai.db`）。要换位置只设一个变量 `AINOVEL_USER_DATA_DIR`
（旧名 `USER_DATA_DIR` 仍然认）：作品、日志、库文件都跟着它走。
桌面端与本地开发到这一步就够了，**下面那些 PostgreSQL 的键在默认形态下根本不会被读**。

要切到 PostgreSQL（服务器形态）必须显式设 `AINOVEL_DATABASE_TYPE=postgresql`，`settings.py:228-239`
那一支才会去读这些键：

```bash
AINOVEL_DATABASE_TYPE=postgresql
AINOVEL_POSTGRES_SERVER=localhost
AINOVEL_POSTGRES_PORT=5432
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_password
AINOVEL_POSTGRES_DB=ainovel

# 或者直接给完整 URL（优先级更高，给了就不拼上面那五个）
# AINOVEL_DATABASE_URL=postgresql://ainovel:password@localhost:5432/ainovel
```

对应的容器（`ainovel-postgres` 等）由 [docker/docker-compose.local.yml](docker/docker-compose.local.yml) 起，
状态用 [scripts/check-services.sh](scripts/check-services.sh) 查 —— 注意这一族的入口在 `docker/`，
不在 `scripts/`（上一版把两处的关系说反了，订正见 [scripts/README.md](scripts/README.md)）。

另外两个真实存在的键：`ENV`（默认 `development`，它同时决定 CORS 用哪一套）、
`AINOVEL_SECRET_KEY` —— ⚠️ 不设它会退回 `settings.py:183` 里那个硬编码的
`dev-secret-key-123`，任何要出这台机器的部署都必须显式设它。

数据到底住在哪（章节 / 索引 / 资产 / 会话事件各住哪个文件），看
[docs/data-sources.md](../docs/data-sources.md) —— 那一页是逐条实测出来的，本仓不再另写一份配置指南。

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

# 跑脚本 / 跑测试：本仓的规矩是**从 backend/.venv 里那个解释器起**，
# 不是 `uv run python`（release gate 里有一条专门抓"门禁在用外部解释器"）
backend/.venv/bin/python script.py
backend/.venv/bin/python -m pytest

# ⚠️ 这里原本还写着 `uv run alembic upgrade head` —— 那条命令在本机跑不通（rc=1），
# 见下面「数据库迁移」那一节
```

### 手动启动（不推荐）

如果需要绕过 `start-dev.sh`：

```bash
# 同步依赖
uv sync

# 启动服务（端口与脚本同源：AINOVEL_PORT，默认 18888；上一版这里写的 8000 是错的，
# 写死 8000 还会盖掉 backend/.env 里的 AINOVEL_PORT，表现成 CORS 与实际端口不一致）
# 绑 127.0.0.1 与 start-dev.sh、桌面打包产物（electron/backend-manager.js 传 --host 127.0.0.1）
# 同档：这台后端的消费者是本机。容器里那一处必须是 0.0.0.0（docker/Dockerfile 的 CMD），
# 那是有意不同，不是漏改。
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${AINOVEL_PORT:-18888}" --reload
```

## 📝 开发指南

### 项目结构

```
backend/
├── app/                    # 应用代码
│   ├── api/               # API 路由
│   ├── core/              # 核心配置（settings.py 是所有环境变量的唯一读法）
│   ├── models/            # SQLAlchemy 模型（表结构由它决定，见下面那一节）
│   ├── services/          # 业务逻辑（world_bible / summary / chapter 等）
│   ├── langgraph_agent/   # Agent 主干与写作料（data/writing_references/*.md）
│   └── main.py            # 应用入口（启动时 setup_db() 建表）
├── tests/                 # 判据。本仓的规矩：改行为先改判据，判据要有正例
├── alembic/               # ⚠️ 历史迁移，在本机跑不起来（见「数据库迁移」）
├── docker/                # 服务器形态的 compose 与 Dockerfile（桌面端不用）
├── scripts/               # 读数报告、许可工具、打包脚本（清单见 scripts/README.md）
├── pyproject.toml         # 项目配置和依赖
├── .python-version        # Python 版本
└── start-dev.sh           # 唯一的开发启动入口
```

上一版这里列的是 ⚠️ `start_backend.sh`（该脚本连同 ⚠️ `start-services.sh`、⚠️ `docker-compose.services.yml` 早在 `489353ed5`「重构后端，新增桌面端」就删了）与顶层 `Dockerfile`（实际住在 `docker/` 下）。

### 数据库迁移：这一节与上一版说的相反

**这张库的表结构由 `app/models` 那份 metadata 决定** —— 服务启动时 `app/main.py` 的 `setup_db()`
调 `create_all` 照着 metadata 建表。`backend/alembic/` 那套在本机**一次都没成功跑过**：

```bash
# 想验证的话，别在活库上跑（它会写 alembic_version），拿副本：
cp ~/.novelai/novelai.db /tmp/probe/novelai.db
USER_DATA_DIR=/tmp/probe .venv/bin/python -m alembic upgrade head    # → rc=1
```

`alembic_version` 是空表 ⇒ alembic 认为一个迁移都没执行过，要从 `<base>` 全量重放，
第一个迁移 `afae0169b433_initial_schema.py:26` 就抛 `UnsupportedCompilationError`
（`SQLiteDDLCompiler` 渲染不了 `ColumnComment`）；而 `alembic history` 显示这条链有**三个 `<base>`
只有一个 `head`**（分叉也没合干净）。⇒ 加一张表请改 `app/models` 那份 metadata，然后重启服务；照 `alembic/versions/` 加迁移**不会生效**。
⚠️ `start-dev.sh` 里那步「📊 执行数据库迁移」已于 2026-11-02 **撤掉**（每次启动静默失败，还把失败打印成
「可能已是最新」）。撤之前它是本仓唯一调用 alembic 的地方 —— 也就是说这台机器上从来没有东西成功跑过这条链。
那批迁移文件留着当历史记录，不当事实源；`tests/test_bootstrap_paths.py` 钉住两条对账：
启动通路里不许再出现 `alembic upgrade`（非注释行），以及**要撤 `alembic` 依赖必须连带撤 `backend/alembic/`**
（半撤会留下"声明了没人读"或"目录在但依赖没了"那种形状）。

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

1. 检查 `.env` 文件里的 PostgreSQL 配置（默认形态是 SQLite，见上面「数据库配置」那句前提）
2. 确保 PostgreSQL 服务正在运行（服务器形态：`docker compose -f docker/docker-compose.local.yml ps`）
3. 测试数据库连接：`psql -U ainovel -d ainovel`
4. 数据住在哪、各住成什么形状：[docs/data-sources.md](../docs/data-sources.md)

## 🌐 API 访问

默认访问地址：http://localhost:18888（可用 `AINOVEL_PORT` 覆盖）

- **API 文档**：http://localhost:18888/docs （Swagger UI 是挂载的静态页，不在 openapi 的 `paths` 里 —— 别拿"openapi 里没有 /docs"当它不存在的证据）
- **健康检查**：http://localhost:18888/health
- ⚠️ 上一版这里还列着「数据库测试：`/db-test`」—— 该路由**不在 openapi 的 125 条里**（现跑比对），已删这一行

## 文件存储：今天没有对象存储这一层

上一版这里有一整节「MinIO 存储服务」，教你在 `.env` 里配七个 `AINOVEL_MINIO_*` 键。现跑三条凭据都反着：

1. `app/` 目录里 `minio`（大小写不敏感）**零命中** —— 没有任何代码读那七个键；
2. `minio` 恰好在 [pyproject.toml](pyproject.toml) 第 10 行那句「v4.11 起不再装进环境的 14 条」名单里，
   本环境 `importlib.util.find_spec("minio")` 与 `boto3` 都是 `None` ⇒ 那句"依赖已包含在 pyproject 中，
   运行 uv sync 即可安装"是错的；
3. ⚠️ 那节末尾指的 `README.MinIO.md` 这份文档不在仓里（死链）。

⇒ 今天的文件存储就是**本地文件系统**（`USER_DATA_DIR` 那一棵树；作品数据住在 `{USER_DATA_DIR}/projects/<书>/`）。
MinIO 容器仍可以在 `docker/docker-compose.local.yml` 里起（服务器形态的历史配件），但**后端没有任何一行代码会用它**。
`docker/docker-compose.prod.yml` 里那套 `MINIO_ROOT_USER` 是容器自己的凭据，与上面那七个 `AINOVEL_` 键无关。

## 🐳 Docker 部署

镜像与 compose 都住在 [docker/](docker/) 而不是 backend 顶层（`ls backend/Dockerfile` 会扑空）：

```bash
cd backend/docker
docker build -f Dockerfile -t ainovel-backend .
docker compose -f docker-compose.local.yml up -d          # 开发/自用的那套基础服务
docker compose -f docker-compose.prod.yml up -d           # 服务器形态
./deploy-auth.sh                                          # 认证服务那套（读 docker-compose.auth.yml）
```

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支：`git checkout -b feature/amazing-feature`
3. 提交更改：`git commit -m 'Add amazing feature'`
4. 推送到分支：`git push origin feature/amazing-feature`
5. 提交 Pull Request

## 📄 许可证

本项目采用 MIT 许可证。 