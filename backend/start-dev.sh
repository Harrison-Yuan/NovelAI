#!/bin/bash

# ============================================
# AINovel 桌面端应用启动脚本
# 使用嵌入式服务,无需Docker
# ============================================

set -e

# 解决 OpenMP 库冲突警告
export KMP_DUPLICATE_LIB_OK=TRUE

# 获取项目根目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   🚀 AINovel 桌面端应用启动               ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════╝${NC}"
echo ""

# ============================================
# 第一步: 检查必要工具
# ============================================
echo -e "${BLUE}🔍 检查必要工具...${NC}"

# 添加常见的 uv 安装路径到 PATH
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# 检查 uv
if ! command -v uv &> /dev/null; then
    echo -e "${RED}❌ uv 未安装${NC}"
    echo "📥 请运行以下命令安装 uv:"
    echo "   curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi
echo -e "${GREEN}  ✅ uv: $(uv --version)${NC}"

# 限制线程数（使用一半核心）
if [[ "$OSTYPE" == "darwin"* ]]; then
    CORES=$(sysctl -n hw.ncpu)
else
    CORES=$(nproc)
fi
THREAD_LIMIT=$((CORES / 2))
if [ "$THREAD_LIMIT" -lt 1 ]; then
    THREAD_LIMIT=1
fi
export OMP_NUM_THREADS=$THREAD_LIMIT
export MKL_NUM_THREADS=$THREAD_LIMIT
export OPENBLAS_NUM_THREADS=$THREAD_LIMIT
export ENV=development  # Disable Cognee telemetry
echo -e "${BLUE}⚙️  线程限制: OMP_NUM_THREADS=$THREAD_LIMIT${NC}"

echo ""

# ============================================
# 第二步: 检查配置文件
# ============================================
echo -e "${BLUE}📝 检查配置文件...${NC}"

# 检查后端配置
if [ -f "$SCRIPT_DIR/.env" ]; then
    echo -e "${GREEN}  ✅ 后端配置: backend/.env${NC}"
else
    echo -e "${YELLOW}  ⚠️  后端配置文件不存在${NC}"
    echo -e "${YELLOW}  将使用默认配置${NC}"
    echo -e "${BLUE}  建议: 创建 .env 文件并配置环境变量${NC}"
fi

echo ""

# ============================================
# 第三步: 显示嵌入式服务信息
# ============================================
echo -e "${BLUE}✨ 使用嵌入式服务 (无需Docker):${NC}"
echo ""
echo -e "${GREEN}  ✅ 数据库:${NC} SQLite (嵌入式)"
echo -e "${GREEN}  ✅ 检索:${NC} 章节正文关键词扫描 + L1 索引"
echo -e "${GREEN}  ✅ 关系图谱:${NC} L1 只读投影 (不另存图库)"
echo -e "${GREEN}  ✅ 缓存:${NC} 内存缓存"
echo -e "${GREEN}  ✅ 文件存储:${NC} 本地文件系统"
echo ""
echo -e "${BLUE}💡 资源占用:${NC}"
echo "    • 内存: ~200MB (vs Docker 2GB)"
echo "    • 磁盘: ~500MB (vs Docker 5GB)"
echo "    • 启动: <3s (vs Docker 60s)"
echo ""

# ============================================
# 第四步: 初始化后端应用
# ============================================
cd "$SCRIPT_DIR"

echo -e "${BLUE}🔧 初始化后端应用...${NC}"
echo ""

# 同步依赖
echo -e "${BLUE}📦 同步项目依赖...${NC}"
uv sync
echo ""


# ⚠️ 这里曾有一步 `uv run alembic upgrade head`（打印成「📊 执行数据库迁移…」），2026-11-02 撤掉。
#   撤的理由不是"嫌它慢"，是它**每次启动都失败而看不出来**：`alembic_version` 是空表 ⇒ alembic 认为
#   一个迁移都没跑过、要从 <base> 全量重放，第一个迁移 afae0169b433_initial_schema.py:26 就 rc=1
#   （SQLiteDDLCompiler 渲染不了 ColumnComment），而当时那句 `if … else` 把它打印成「可能已是最新」。
#   这张库的结构从来不由它决定：建表走 app.main.setup_db() 里的 Base.metadata.create_all，
#   新增列走它下面那段幂等补列（app/main.py:47 起）。⇒ 要改结构请改 app/models 那份 metadata。
#   `backend/alembic/` 那批迁移**留着当历史记录**，不当事实源（删它要连带从 pyproject 撤 alembic，
#   由 tests/test_bootstrap_paths.py 那条对账钉住）。取证见 docs/impact-surface.md §二十二。

# （曾有"初始化 DeepSeek 模板"一步：那张 prompt_templates 表只有已删除的
#   app/services/deepseek_service.py 会读，全仓没有任何调用方，故连脚本一起移除。）

# ============================================
# 第五步: 启动后端服务
# ============================================
# 端口单一来源：AINOVEL_PORT（后端 app/core/settings.py 的 SERVER_PORT 读同一个变量）
# 优先级：shell 环境变量 > backend/.env 里的 AINOVEL_PORT > 默认 18888
# 必须在这里解析一遍，否则 --port 会用默认值盖掉 .env 里的设置（表现成 CORS 与实际端口不一致）
if [ -z "$AINOVEL_PORT" ] && [ -f "$SCRIPT_DIR/.env" ]; then
    AINOVEL_PORT="$(grep -E '^AINOVEL_PORT=' "$SCRIPT_DIR/.env" | tail -1 | cut -d'=' -f2 | tr -d '[:space:]')"
fi
export AINOVEL_PORT="${AINOVEL_PORT:-18888}"
BACKEND_PORT="$AINOVEL_PORT"

echo -e "${GREEN}╔════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   ✅ 初始化完成！                          ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════╝${NC}"
echo ""

echo -e "${BLUE}📊 服务访问地址:${NC}"
echo ""
echo -e "${GREEN}  后端服务:${NC}"
echo "    • API 地址:    http://localhost:${BACKEND_PORT}"
echo "    • API 文档:    http://localhost:${BACKEND_PORT}/docs"
echo "    • 健康检查:    http://localhost:${BACKEND_PORT}/health"
echo -e "${GREEN}  认证服务:${NC}"
echo "    • API 地址:    http://localhost:8887"
echo "    • API 文档:    http://localhost:8887/docs"
echo ""
echo -e "${BLUE}💡 前端开发:${NC}"
echo "    cd ../frontend-electron && npm run dev"
echo ""
echo -e "${YELLOW}按 Ctrl+C 停止后端服务${NC}"
echo ""
echo -e "${BLUE}════════════════════════════════════════════${NC}"
echo ""

# ============================================
# 端口清理（只清本项目自己的进程；被外部项目占用则中止启动）
# ============================================
KILL_PORT_SCRIPT="$(dirname "$0")/kill-port.sh"

if [ -f "$KILL_PORT_SCRIPT" ]; then
  # kill-port.sh 退出码 2 = 端口被其他项目占用，此时绝不代杀别人进程，直接中止
  "$KILL_PORT_SCRIPT" "$BACKEND_PORT"
  echo ""
else
  # 兜底：脚本缺失时只做检查，不清理
  if lsof -i :${BACKEND_PORT} >/dev/null 2>&1; then
    echo -e "${RED}❌ 端口 ${BACKEND_PORT} 已被占用（未找到 kill-port.sh，不做自动清理）${NC}"
    echo -e "${YELLOW}   请手动停掉占用进程，或换端口：export AINOVEL_PORT=<新端口>${NC}"
    exit 1
  fi
  echo ""
fi

# ============================================
# 启动认证服务 (Auth Service)
# ============================================
AUTH_PORT=8887
AUTH_SERVICE_DIR="$PROJECT_ROOT/auth-service"

echo -e "${BLUE}🚀 检查认证服务端口...${NC}"
if [ -f "$KILL_PORT_SCRIPT" ]; then
  "$KILL_PORT_SCRIPT" ${AUTH_PORT} || true
fi

if [ -d "$AUTH_SERVICE_DIR" ]; then
    echo -e "${GREEN}🚀 启动认证服务 (后台)...${NC}"
    mkdir -p "$AUTH_SERVICE_DIR/logs"

    # 在后台启动认证服务
    # 绑 127.0.0.1 与下面主服务同一档：这台后端的唯一消费者是本机的 electron
    # （`electron/backend-manager.js:52,87` 传的就是 --host 127.0.0.1）。
    # 判据 `tests/test_bootstrap_paths.py` 钉"桌面侧不许绑非本机地址"，
    # 而 `docker/Dockerfile` 那一处**必须仍是 0.0.0.0**（容器里不绑它宿主访问不到）——
    # 那份豁免由同一条判据反向钉住，不许有人"顺手统一"。
    (cd "$AUTH_SERVICE_DIR" && ENV=development AINOVEL_DATABASE_TYPE=sqlite uv run uvicorn app.main:app --host 127.0.0.1 --port $AUTH_PORT) > "$AUTH_SERVICE_DIR/logs/embedded.log" 2>&1 &
    AUTH_PID=$!

    echo -e "${GREEN}  ✅ Auth Service 已启动 (PID: $AUTH_PID)${NC}"

    # 确保退出时清理所有子进程
    trap "kill $AUTH_PID 2>/dev/null; exit" INT TERM EXIT
else
    echo -e "${YELLOW}⚠️  未找到 auth-service 目录 ($AUTH_SERVICE_DIR)${NC}"
fi

echo ""

# 启动后端服务
echo -e "${GREEN}🚀 启动后端服务...${NC}"
echo -e "${BLUE}💡 单进程模式 + 热重载${NC}"
echo -e "${BLUE}💾 对话历史已持久化到 SQLite${NC}"
echo ""
# 绑 127.0.0.1（原来是 0.0.0.0）：桌面后端的唯一消费者是本机 electron 与浏览器里的
# `http://localhost:18888`（`src/api/client.ts:7`），而 `--host 0.0.0.0` 把 18888 对整个
# 网段敞开 —— 同网段任何人能动当前打开的那部书。改动的原因与豁免见
# tests/test_bootstrap_paths.py 与 docs/impact-surface.md §二十四。
uv run uvicorn app.main:app --host 127.0.0.1 --port ${BACKEND_PORT} --reload --reload-exclude '.venv/*' --reload-exclude '_*.py'
