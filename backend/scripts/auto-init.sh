#!/bin/bash

# 自动初始化脚本
# 在后端启动前自动执行数据库迁移和其他初始化任务

set -e

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🔧 自动初始化服务...${NC}"

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$BACKEND_DIR"

# 等待 PostgreSQL 准备就绪
echo -e "${YELLOW}⏳ 等待 PostgreSQL 准备就绪...${NC}"
max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if docker exec ainovel-postgres pg_isready -U ainovel -d ainovel &>/dev/null; then
        echo -e "${GREEN}✅ PostgreSQL 就绪${NC}"
        break
    fi
    
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo -e "${RED}❌ PostgreSQL 启动超时${NC}"
        exit 1
    fi
    
    echo -e "${YELLOW}   尝试 $attempt/$max_attempts...${NC}"
    sleep 2
done

# 等待 MinIO 准备就绪
echo -e "${YELLOW}⏳ 等待 MinIO 准备就绪...${NC}"
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if curl -f http://localhost:9000/minio/health/live &>/dev/null; then
        echo -e "${GREEN}✅ MinIO 就绪${NC}"
        break
    fi
    
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo -e "${YELLOW}⚠️  MinIO 启动超时，继续执行...${NC}"
        break
    fi
    
    echo -e "${YELLOW}   尝试 $attempt/$max_attempts...${NC}"
    sleep 2
done

# 运行数据库迁移
echo ""
echo -e "${BLUE}📊 运行数据库迁移...${NC}"

if command -v uv &>/dev/null; then
    if uv run alembic upgrade head; then
        echo -e "${GREEN}✅ 数据库迁移完成${NC}"
    else
        echo -e "${RED}❌ 数据库迁移失败${NC}"
        exit 1
    fi
else
    echo -e "${RED}❌ uv 未安装，无法运行迁移${NC}"
    exit 1
fi

# 初始化 DeepSeek 模板 (如果存在)
if [ -f "init_deepseek_templates.py" ]; then
    echo ""
    echo -e "${BLUE}📝 初始化 DeepSeek 模板...${NC}"
    if uv run python init_deepseek_templates.py; then
        echo -e "${GREEN}✅ DeepSeek 模板初始化完成${NC}"
    else
        echo -e "${YELLOW}⚠️  DeepSeek 模板初始化失败，可能已存在${NC}"
    fi
fi

echo ""
echo -e "${GREEN}✅ 所有初始化任务完成！${NC}"
echo ""


