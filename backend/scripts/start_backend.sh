#!/bin/bash

# 后端启动脚本 - 使用 uv 进行包管理和环境管理
# 这个脚本会自动检查依赖服务并启动后端服务

set -e  # 遇到错误立即退出

# 获取脚本所在目录并切换到 backend 目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$BACKEND_DIR"

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}🚀 启动后端服务 (使用 uv)...${NC}"
echo "📁 当前目录: $(pwd)"

# 添加常见的 uv 安装路径到 PATH
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# 检查 uv 是否安装
if ! command -v uv &> /dev/null; then
    echo -e "${RED}❌ uv 未安装${NC}"
    echo "📥 请运行以下命令安装 uv:"
    echo "   curl -LsSf https://astral.sh/uv/install.sh | sh"
    echo "或访问: https://github.com/astral-sh/uv"
    exit 1
fi

echo -e "${GREEN}✅ uv 已安装: $(uv --version)${NC}"

# 检查 Docker 基础服务是否运行
echo ""
echo -e "${BLUE}🔍 检查基础服务状态...${NC}"

check_service() {
    local service_name=$1
    local container_name=$2
    local check_cmd=$3
    
    if docker ps --format '{{.Names}}' | grep -q "^${container_name}$"; then
        # 检查健康状态
        health_status=$(docker inspect --format='{{.State.Health.Status}}' "$container_name" 2>/dev/null || echo "none")
        
        if [ "$health_status" = "healthy" ] || [ "$health_status" = "none" ]; then
            # 如果没有健康检查或已健康，执行额外检查
            if [ -n "$check_cmd" ]; then
                if eval "$check_cmd" &>/dev/null; then
                    echo -e "${GREEN}  ✅ $service_name 运行正常${NC}"
                    return 0
                else
                    echo -e "${YELLOW}  ⚠️  $service_name 正在启动...${NC}"
                    return 1
                fi
            else
                echo -e "${GREEN}  ✅ $service_name 运行正常${NC}"
                return 0
            fi
        elif [ "$health_status" = "starting" ]; then
            echo -e "${YELLOW}  ⚠️  $service_name 正在启动...${NC}"
            return 1
        else
            echo -e "${RED}  ❌ $service_name 状态异常: $health_status${NC}"
            return 1
        fi
    else
        echo -e "${RED}  ❌ $service_name 未运行${NC}"
        return 1
    fi
}

# 检查必需的服务
POSTGRES_OK=false
MINIO_OK=false
REDIS_OK=false

if check_service "PostgreSQL" "ainovel-postgres" "docker exec ainovel-postgres pg_isready -U ainovel"; then
    POSTGRES_OK=true
fi

if check_service "MinIO" "ainovel-minio" "curl -f http://localhost:9000/minio/health/live"; then
    MINIO_OK=true
fi

if check_service "Redis" "ainovel-redis" "docker exec ainovel-redis redis-cli ping"; then
    REDIS_OK=true
fi

# 如果必需服务未运行，提示用户
if [ "$POSTGRES_OK" = false ]; then
    echo ""
    echo -e "${RED}❌ PostgreSQL 未运行或未就绪！${NC}"
    echo -e "${YELLOW}请先启动基础服务:${NC}"
    echo -e "  ${BLUE}backend/scripts/start-services.sh${NC}"
    echo ""
    read -p "是否现在启动基础服务? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo -e "${BLUE}启动基础服务...${NC}"
        "$SCRIPT_DIR/start-services.sh"
        echo ""
        echo -e "${YELLOW}等待服务完全启动 (30秒)...${NC}"
        sleep 30
    else
        exit 1
    fi
fi

if [ "$MINIO_OK" = false ]; then
    echo -e "${YELLOW}⚠️  MinIO 未运行，文件上传功能可能不可用${NC}"
fi

if [ "$REDIS_OK" = false ]; then
    echo -e "${YELLOW}⚠️  Redis 未运行，缓存功能可能不可用${NC}"
fi

echo ""
echo -e "${GREEN}✅ 基础服务检查完成${NC}"

# 检查环境变量配置
echo ""
echo -e "${BLUE}🔍 检查环境变量配置...${NC}"

if [ ! -f ".env" ]; then
    echo -e "${YELLOW}⚠️  未找到 .env 文件${NC}"
    echo -e "${YELLOW}将使用默认配置连接到 Docker 基础服务${NC}"
    echo ""
    echo -e "${BLUE}建议创建 .env 文件并配置:${NC}"
    echo "  AINOVEL_POSTGRES_SERVER=localhost"
    echo "  AINOVEL_POSTGRES_PORT=5432"
    echo "  AINOVEL_POSTGRES_USER=ainovel"
    echo "  AINOVEL_POSTGRES_PASSWORD=ainovel_dev_password"
    echo "  AINOVEL_POSTGRES_DB=ainovel"
    echo "  AINOVEL_MINIO_ENDPOINT=localhost"
    echo "  AINOVEL_MINIO_PORT=9000"
    echo ""
else
    echo -e "${GREEN}  ✅ 找到 .env 配置文件${NC}"
fi

# 同步依赖（如果需要）
echo ""
echo -e "${BLUE}📦 同步项目依赖...${NC}"
uv sync

# 自动初始化（数据库迁移等）
echo ""
echo -e "${BLUE}🔧 自动初始化服务...${NC}"
if [ -f "$SCRIPT_DIR/auto-init.sh" ]; then
    "$SCRIPT_DIR/auto-init.sh"
else
    echo -e "${YELLOW}⚠️  未找到 auto-init.sh，跳过自动初始化${NC}"
    echo -e "${YELLOW}   如需运行数据库迁移，请执行: uv run alembic upgrade head${NC}"
fi

# 启动服务
echo ""
echo -e "${GREEN}🌟 启动后端服务...${NC}"
echo ""
echo -e "${BLUE}服务信息:${NC}"
echo "  • API 地址: http://localhost:8000"
echo "  • API 文档: http://localhost:8000/docs"
echo "  • 健康检查: http://localhost:8000/health"
echo ""
echo -e "${BLUE}基础服务:${NC}"
echo "  • PostgreSQL: localhost:5432"
echo "  • MinIO API: localhost:9000"
echo "  • MinIO Console: http://localhost:9001"
echo "  • Redis: localhost:6379"
echo "  • MailHog UI: http://localhost:8025"
echo ""
echo -e "${YELLOW}按 Ctrl+C 停止服务${NC}"
echo ""

uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload