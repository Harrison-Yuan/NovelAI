#!/bin/bash

# 检查 Docker 基础服务状态脚本
# 用于验证所有基础服务是否正常运行

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}🔍 检查 Docker 基础服务状态${NC}"
echo ""

# 检查 Docker 是否运行
if ! docker info &>/dev/null; then
    echo -e "${RED}❌ Docker 未运行或无法连接${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Docker 运行正常${NC}"
echo ""

# 检查服务函数
check_container() {
    local name=$1
    local port=$2
    local health_check=$3
    
    echo -e "${BLUE}检查 $name...${NC}"
    
    if docker ps --format '{{.Names}}' | grep -q "^$name$"; then
        # 容器运行中
        status=$(docker inspect --format='{{.State.Status}}' "$name")
        health=$(docker inspect --format='{{.State.Health.Status}}' "$name" 2>/dev/null || echo "none")
        
        echo -e "  状态: ${GREEN}$status${NC}"
        if [ "$health" != "none" ]; then
            if [ "$health" = "healthy" ]; then
                echo -e "  健康: ${GREEN}$health${NC}"
            elif [ "$health" = "starting" ]; then
                echo -e "  健康: ${YELLOW}$health${NC}"
            else
                echo -e "  健康: ${RED}$health${NC}"
            fi
        fi
        
        if [ -n "$port" ]; then
            echo -e "  端口: ${BLUE}$port${NC}"
        fi
        
        # 执行健康检查命令
        if [ -n "$health_check" ]; then
            if eval "$health_check" &>/dev/null; then
                echo -e "  连接: ${GREEN}✅ 可访问${NC}"
            else
                echo -e "  连接: ${YELLOW}⚠️  等待就绪${NC}"
            fi
        fi
        
        echo ""
        return 0
    else
        echo -e "  ${RED}❌ 容器未运行${NC}"
        echo ""
        return 1
    fi
}

# 检查各个服务
ALL_OK=true

if ! check_container "ainovel-postgres" "5432" "docker exec ainovel-postgres pg_isready -U ainovel"; then
    ALL_OK=false
fi

if ! check_container "ainovel-minio" "9000, 9001" "curl -f http://localhost:9000/minio/health/live 2>/dev/null"; then
    ALL_OK=false
fi

if ! check_container "ainovel-redis" "6379" "docker exec ainovel-redis redis-cli ping"; then
    ALL_OK=false
fi

if ! check_container "ainovel-mailhog" "1025, 8025" "curl -f http://localhost:8025 2>/dev/null"; then
    ALL_OK=false
fi

# 检查可选服务
if docker ps --format '{{.Names}}' | grep -q "^ainovel-pgadmin$"; then
    check_container "ainovel-pgadmin" "5050" "curl -f http://localhost:5050 2>/dev/null"
fi

# 总结
echo "=================================="
if [ "$ALL_OK" = true ]; then
    echo -e "${GREEN}✅ 所有基础服务运行正常${NC}"
    echo ""
    echo -e "${BLUE}服务访问地址:${NC}"
    echo "  • PostgreSQL: localhost:5432"
    echo "  • MinIO API: http://localhost:9000"
    echo "  • MinIO Console: http://localhost:9001"
    echo "  • Redis: localhost:6379"
    echo "  • MailHog SMTP: localhost:1025"
    echo "  • MailHog UI: http://localhost:8025"
    if docker ps --format '{{.Names}}' | grep -q "^ainovel-pgadmin$"; then
        echo "  • PgAdmin: http://localhost:5050"
    fi
    echo ""
    echo -e "${GREEN}现在可以启动后端应用:${NC}"
    echo -e "  ${BLUE}cd backend && scripts/start_backend.sh${NC}"
    exit 0
else
    echo -e "${RED}❌ 部分服务未正常运行${NC}"
    echo ""
    echo -e "${YELLOW}请启动基础服务:${NC}"
    echo -e "  ${BLUE}backend/scripts/start-services.sh${NC}"
    echo ""
    echo -e "${YELLOW}查看服务日志:${NC}"
    echo -e "  ${BLUE}backend/scripts/start-services.sh logs${NC}"
    exit 1
fi


