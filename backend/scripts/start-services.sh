#!/bin/bash

# 启动所有基础服务
# 这个脚本用于启动 Docker Compose 中定义的所有基础服务

set -e  # 遇到错误立即退出

# 获取项目根目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "🐳 启动 AINovel 基础服务..."
echo "📁 当前目录: $(pwd)"

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# 检查 Docker 是否安装
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker 未安装${NC}"
    echo "请安装 Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# 检查 Docker Compose 是否安装
if ! command -v docker compose &> /dev/null && ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}❌ Docker Compose 未安装${NC}"
    echo "请安装 Docker Compose: https://docs.docker.com/compose/install/"
    exit 1
fi

# 使用 docker compose 或 docker-compose 命令
DOCKER_COMPOSE_CMD="docker compose"
if ! command -v docker compose &> /dev/null; then
    DOCKER_COMPOSE_CMD="docker-compose"
fi

echo -e "${BLUE}✅ Docker 已安装: $(docker --version)${NC}"
echo -e "${BLUE}✅ Docker Compose 已安装${NC}"

# 解析命令行参数
WITH_ADMIN=false
ACTION="up"

while [[ $# -gt 0 ]]; do
    case $1 in
        --with-admin)
            WITH_ADMIN=true
            shift
            ;;
        down|stop)
            ACTION="$1"
            shift
            ;;
        restart)
            ACTION="restart"
            shift
            ;;
        logs)
            ACTION="logs"
            shift
            ;;
        ps|status)
            ACTION="ps"
            shift
            ;;
        *)
            echo -e "${YELLOW}未知选项: $1${NC}"
            shift
            ;;
    esac
done

# 根据操作执行相应命令
case $ACTION in
    up)
        echo ""
        echo -e "${GREEN}🚀 启动基础服务...${NC}"
        echo ""
        echo "服务列表:"
        echo "  • PostgreSQL (端口: 5432)"
        echo "  • MinIO (API: 9000, Console: 9001)"
        echo "  • Redis (端口: 6379)"
        echo "  • MailHog (SMTP: 1025, Web UI: 8025)"
        
        if [ "$WITH_ADMIN" = true ]; then
            echo "  • PgAdmin (端口: 5050)"
            $DOCKER_COMPOSE_CMD -f docker-compose.services.yml --profile admin up -d
        else
            $DOCKER_COMPOSE_CMD -f docker-compose.services.yml up -d
        fi
        
        echo ""
        echo -e "${YELLOW}⏳ 等待服务完全启动...${NC}"
        sleep 5
        
        # 等待 PostgreSQL 就绪
        echo -e "${BLUE}  检查 PostgreSQL...${NC}"
        max_attempts=30
        attempt=0
        while [ $attempt -lt $max_attempts ]; do
            if docker exec ainovel-postgres pg_isready -U ainovel -d ainovel &>/dev/null; then
                echo -e "${GREEN}  ✅ PostgreSQL 就绪${NC}"
                break
            fi
            attempt=$((attempt + 1))
            sleep 2
        done
        
        # 等待 MinIO 就绪
        echo -e "${BLUE}  检查 MinIO...${NC}"
        attempt=0
        while [ $attempt -lt $max_attempts ]; do
            if curl -f http://localhost:9000/minio/health/live &>/dev/null; then
                echo -e "${GREEN}  ✅ MinIO 就绪${NC}"
                break
            fi
            attempt=$((attempt + 1))
            sleep 2
        done
        
        # 等待 MinIO buckets 初始化完成
        echo -e "${BLUE}  等待 MinIO buckets 初始化...${NC}"
        sleep 3
        echo -e "${GREEN}  ✅ MinIO buckets 初始化完成${NC}"
        
        # 等待 Redis 就绪
        echo -e "${BLUE}  检查 Redis...${NC}"
        attempt=0
        while [ $attempt -lt $max_attempts ]; do
            if docker exec ainovel-redis redis-cli ping &>/dev/null; then
                echo -e "${GREEN}  ✅ Redis 就绪${NC}"
                break
            fi
            attempt=$((attempt + 1))
            sleep 2
        done
        
        echo ""
        echo -e "${GREEN}✅ 所有基础服务已完全启动并就绪!${NC}"
        echo ""
        echo -e "${BLUE}📊 服务访问地址:${NC}"
        echo "  • PostgreSQL: localhost:5432"
        echo "  • MinIO API: http://localhost:9000"
        echo "  • MinIO Console: http://localhost:9001"
        echo "  • Redis: localhost:6379"
        echo "  • MailHog SMTP: localhost:1025"
        echo "  • MailHog UI: http://localhost:8025"
        if [ "$WITH_ADMIN" = true ]; then
            echo "  • PgAdmin: http://localhost:5050"
        fi
        echo ""
        echo -e "${GREEN}🎉 现在可以启动后端应用:${NC}"
        echo -e "  ${BLUE}cd backend && scripts/start_backend.sh${NC}"
        echo ""
        echo -e "${YELLOW}💡 其他命令:${NC}"
        echo "  • 查看服务状态: backend/scripts/start-services.sh status"
        echo "  • 查看日志: backend/scripts/start-services.sh logs"
        echo "  • 停止服务: backend/scripts/start-services.sh stop"
        echo "  • 启动时包含 PgAdmin: backend/scripts/start-services.sh --with-admin"
        ;;
        
    down|stop)
        echo -e "${YELLOW}🛑 停止基础服务...${NC}"
        $DOCKER_COMPOSE_CMD -f docker-compose.services.yml down
        echo -e "${GREEN}✅ 服务已停止${NC}"
        ;;
        
    restart)
        echo -e "${YELLOW}🔄 重启基础服务...${NC}"
        $DOCKER_COMPOSE_CMD -f docker-compose.services.yml restart
        echo -e "${GREEN}✅ 服务已重启${NC}"
        ;;
        
    logs)
        echo -e "${BLUE}📋 查看服务日志 (Ctrl+C 退出)${NC}"
        $DOCKER_COMPOSE_CMD -f docker-compose.services.yml logs -f --tail=100
        ;;
        
    ps|status)
        echo -e "${BLUE}📊 服务状态:${NC}"
        $DOCKER_COMPOSE_CMD -f docker-compose.services.yml ps
        echo ""
        echo -e "${BLUE}📦 容器列表:${NC}"
        docker ps --filter "name=ainovel-" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
        ;;
        
    *)
        echo -e "${RED}未知操作: $ACTION${NC}"
        exit 1
        ;;
esac

