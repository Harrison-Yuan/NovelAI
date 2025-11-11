#!/bin/bash

# ============================================
# AINovel 本地开发环境一键启动脚本
# 自动启动所有服务（Docker + 后端应用）
# ============================================

set -e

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
echo -e "${BLUE}║   🚀 AINovel 本地开发环境一键启动          ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════╝${NC}"
echo ""

# ============================================
# 第一步: 检查必要工具
# ============================================
echo -e "${BLUE}🔍 检查必要工具...${NC}"

# 检查 Docker
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker 未安装${NC}"
    echo "请安装 Docker: https://docs.docker.com/get-docker/"
    exit 1
fi
echo -e "${GREEN}  ✅ Docker: $(docker --version)${NC}"

# 检查 Docker Compose
DOCKER_COMPOSE_CMD="docker compose"
if ! command -v docker compose &> /dev/null; then
    if ! command -v docker-compose &> /dev/null; then
        echo -e "${RED}❌ Docker Compose 未安装${NC}"
        exit 1
    fi
    DOCKER_COMPOSE_CMD="docker-compose"
fi
echo -e "${GREEN}  ✅ Docker Compose 已安装${NC}"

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

echo ""

# ============================================
# 第二步: 检查配置文件
# ============================================
echo -e "${BLUE}📝 检查配置文件...${NC}"

# 检查 Docker 配置
DOCKER_ENV_FILE=""
if [ -f "$SCRIPT_DIR/docker/.env.local" ]; then
    DOCKER_ENV_FILE="$SCRIPT_DIR/docker/.env.local"
    echo -e "${GREEN}  ✅ Docker 配置: backend/docker/.env.local${NC}"
elif [ -f "$SCRIPT_DIR/docker/.env" ]; then
    DOCKER_ENV_FILE="$SCRIPT_DIR/docker/.env"
    echo -e "${GREEN}  ✅ Docker 配置: backend/docker/.env${NC}"
else
    echo -e "${YELLOW}  ⚠️  Docker 配置文件不存在${NC}"
    echo -e "${YELLOW}  将使用默认配置${NC}"
    echo -e "${BLUE}  建议: cp docker/env.local.example docker/.env.local${NC}"
fi

# 检查后端配置
if [ -f "$SCRIPT_DIR/.env.local" ]; then
    echo -e "${GREEN}  ✅ 后端配置: backend/.env.local${NC}"
elif [ -f "$SCRIPT_DIR/.env" ]; then
    echo -e "${GREEN}  ✅ 后端配置: backend/.env${NC}"
else
    echo -e "${YELLOW}  ⚠️  后端配置文件不存在${NC}"
    echo -e "${YELLOW}  将使用默认配置${NC}"
    echo -e "${BLUE}  建议: cp env.local.example .env.local${NC}"
fi

echo ""

# ============================================
# 第三步: 启动 Docker 基础服务
# ============================================
echo -e "${BLUE}🐳 启动 Docker 基础服务...${NC}"
echo ""

# 构建 Docker Compose 命令
COMPOSE_FILE="$SCRIPT_DIR/docker/docker-compose.local.yml"

if [ -n "$DOCKER_ENV_FILE" ] && [ -f "$DOCKER_ENV_FILE" ]; then
    COMPOSE_CMD="$DOCKER_COMPOSE_CMD --env-file $DOCKER_ENV_FILE -f $COMPOSE_FILE"
else
    COMPOSE_CMD="$DOCKER_COMPOSE_CMD -f $COMPOSE_FILE"
fi

# 启动服务
echo -e "${GREEN}启动服务中...${NC}"
$COMPOSE_CMD up -d

echo ""
echo -e "${YELLOW}⏳ 等待服务完全启动...${NC}"
sleep 5

# ============================================
# 第四步: 等待服务就绪
# ============================================
echo -e "${BLUE}🔍 检查服务状态...${NC}"

max_attempts=30

# 等待 PostgreSQL
echo -e "${BLUE}  检查 PostgreSQL...${NC}"
attempt=0
while [ $attempt -lt $max_attempts ]; do
    if docker exec ainovel-postgres pg_isready -U ainovel -d ainovel &>/dev/null; then
        echo -e "${GREEN}  ✅ PostgreSQL 就绪${NC}"
        break
    fi
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo -e "${RED}  ❌ PostgreSQL 启动超时${NC}"
        exit 1
    fi
    sleep 2
done

# 等待 MinIO
echo -e "${BLUE}  检查 MinIO...${NC}"
attempt=0
while [ $attempt -lt $max_attempts ]; do
    if curl -f http://localhost:9000/minio/health/live &>/dev/null; then
        echo -e "${GREEN}  ✅ MinIO 就绪${NC}"
        break
    fi
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo -e "${YELLOW}  ⚠️  MinIO 启动超时，继续执行...${NC}"
        break
    fi
    sleep 2
done

# 等待 Redis
echo -e "${BLUE}  检查 Redis...${NC}"
attempt=0
while [ $attempt -lt $max_attempts ]; do
    if docker exec ainovel-redis redis-cli ping &>/dev/null; then
        echo -e "${GREEN}  ✅ Redis 就绪${NC}"
        break
    fi
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo -e "${YELLOW}  ⚠️  Redis 启动超时，继续执行...${NC}"
        break
    fi
    sleep 2
done

echo ""
echo -e "${GREEN}✅ Docker 基础服务已就绪！${NC}"
echo ""

# ============================================
# 第五步: 初始化后端应用
# ============================================
cd "$SCRIPT_DIR"

echo -e "${BLUE}🔧 初始化后端应用...${NC}"
echo ""

# 同步依赖
echo -e "${BLUE}📦 同步项目依赖...${NC}"
uv sync
echo ""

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
# 第六步: 启动后端服务
# ============================================
echo -e "${GREEN}╔════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   ✅ 所有服务启动完成！                    ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════╝${NC}"
echo ""

echo -e "${BLUE}📊 服务访问地址:${NC}"
echo ""
echo -e "${GREEN}  后端服务:${NC}"
echo "    • API 地址:    http://localhost:8888"
echo "    • API 文档:    http://localhost:8888/docs"
echo "    • 健康检查:    http://localhost:8888/health"
echo ""
echo -e "${GREEN}  基础服务:${NC}"
echo "    • PostgreSQL:  localhost:5433"
echo "    • MinIO API:   http://localhost:9000"
echo "    • MinIO 控制台: http://localhost:9001"
echo "    • Redis:       localhost:6379"
echo "    • MailHog UI:  http://localhost:8025"
echo ""
echo -e "${BLUE}💡 前端开发:${NC}"
echo "    cd frontend && npm run dev"
echo ""
echo -e "${YELLOW}按 Ctrl+C 停止后端服务${NC}"
echo ""
echo -e "${BLUE}════════════════════════════════════════════${NC}"
echo ""

# 检查并清理端口占用
BACKEND_PORT=8888
KILL_PORT_SCRIPT="$(dirname "$0")/kill-port.sh"

# 调用端口清理脚本
if [ -f "$KILL_PORT_SCRIPT" ]; then
  "$KILL_PORT_SCRIPT" ${BACKEND_PORT}
  if [ $? -ne 0 ]; then
    echo -e "${RED}❌ 端口清理失败，请手动执行:${NC}"
    echo "  ./kill-port.sh ${BACKEND_PORT}"
    echo "或"
    echo "  kill -9 \$(lsof -ti:${BACKEND_PORT})"
    exit 1
  fi
  echo ""
else
  echo -e "${YELLOW}⚠️  端口清理脚本不存在: ${KILL_PORT_SCRIPT}${NC}"
  echo "端口占用时请手动执行:"
  echo "  kill -9 \$(lsof -ti:${BACKEND_PORT})"
  echo ""
fi

# 启动后端服务
echo -e "${GREEN}🚀 启动后端服务...${NC}"
uv run uvicorn app.main:app --host 0.0.0.0 --port ${BACKEND_PORT} --reload

