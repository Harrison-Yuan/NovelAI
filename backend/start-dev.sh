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
echo -e "${GREEN}  ✅ 搜索引擎:${NC} FAISS (嵌入式)"
echo -e "${GREEN}  ✅ 图数据库:${NC} Kuzu (嵌入式)"
echo -e "${GREEN}  ✅ 向量数据库:${NC} LanceDB (嵌入式)"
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

# greenlet 必须在 uv sync 之后从源码重编译（macOS ARM64）
# 原因：uv sync 装回来的是二进制 wheel，ARM64 上需要源码编译版本
# （greenlet 已在 pyproject.toml 里显式声明——SQLAlchemy 导入期就要它，
#   不声明的话 uv sync 会把它当多余包卸掉，后端直接 ImportError）
if [[ "$OSTYPE" == "darwin"* ]] && [[ "$(uname -m)" == "arm64" ]]; then
  echo -e "${BLUE}🔧 修复 greenlet ARM64 兼容性...${NC}"
  if uv pip install --reinstall greenlet --no-binary greenlet > /dev/null 2>&1; then
    echo -e "${GREEN}  ✅ greenlet ARM64 版本就绪${NC}"
  else
    echo -e "${YELLOW}  ⚠️  greenlet 重编译失败，尝试继续...${NC}"
  fi
  echo ""
fi


# 自动执行数据库迁移
echo -e "${BLUE}📊 执行数据库迁移...${NC}"
if uv run alembic upgrade head; then
    echo -e "${GREEN}  ✅ 数据库迁移完成${NC}"
else
    echo -e "${YELLOW}  ⚠️  数据库迁移失败（可能已是最新）${NC}"
fi
echo ""

# 初始化 DeepSeek 模板
if [ -f "init_deepseek_templates.py" ]; then
    echo -e "${BLUE}📝 初始化 DeepSeek 模板...${NC}"
    if uv run python init_deepseek_templates.py 2>/dev/null; then
        echo -e "${GREEN}  ✅ DeepSeek 模板初始化完成${NC}"
    else
        echo -e "${YELLOW}  ⚠️  DeepSeek 模板初始化跳过（可能已存在）${NC}"
    fi
    echo ""
fi

# ============================================
# 第五步: 启动后端服务
# ============================================
echo -e "${GREEN}╔════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   ✅ 初始化完成！                          ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════╝${NC}"
echo ""

echo -e "${BLUE}📊 服务访问地址:${NC}"
echo ""
echo -e "${GREEN}  后端服务:${NC}"
echo "    • API 地址:    http://localhost:8888"
echo "    • API 文档:    http://localhost:8888/docs"
echo "    • 健康检查:    http://localhost:8888/health"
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
# 端口清理（自动，失败不阻断启动）
# ============================================
BACKEND_PORT=8888
KILL_PORT_SCRIPT="$(dirname "$0")/kill-port.sh"

if [ -f "$KILL_PORT_SCRIPT" ]; then
  # 使用专用脚本清理（失败会警告但不 exit）
  "$KILL_PORT_SCRIPT" ${BACKEND_PORT} || true
  echo ""
else
  # 内联清理（脚本不存在时的兜底）
  PIDS=$(lsof -ti:${BACKEND_PORT} 2>/dev/null || true)
  if [ -n "$PIDS" ]; then
    echo -e "${YELLOW}⚠️  端口 ${BACKEND_PORT} 被占用，正在自动清理...${NC}"
    kill -9 $PIDS 2>/dev/null || true
    sleep 1
    echo -e "${GREEN}✅ 已尝试清理端口${NC}"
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
    (cd "$AUTH_SERVICE_DIR" && ENV=development AINOVEL_DATABASE_TYPE=sqlite uv run uvicorn app.main:app --host 0.0.0.0 --port $AUTH_PORT) > "$AUTH_SERVICE_DIR/logs/embedded.log" 2>&1 &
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
uv run uvicorn app.main:app --host 0.0.0.0 --port ${BACKEND_PORT} --reload --reload-exclude '.venv/*' --reload-exclude '_*.py'
