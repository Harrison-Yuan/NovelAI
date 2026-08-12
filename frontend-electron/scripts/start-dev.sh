#!/bin/bash

# 颜色定义
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${YELLOW}🔍 检查端口占用...${NC}"

# 检查并清理 5888 端口
if lsof -ti:5888 > /dev/null 2>&1; then
    echo -e "${YELLOW}⚠️  端口 5888 被占用，正在清理...${NC}"
    lsof -ti:5888 | xargs kill -9 2>/dev/null
    sleep 1
    echo -e "${GREEN}✅ 端口 5888 已清理${NC}"
else
    echo -e "${GREEN}✅ 端口 5888 可用${NC}"
fi

# 启动开发服务器
echo -e "${GREEN}🚀 启动开发服务器...${NC}"
concurrently "npm run dev:vite" "npm run dev:electron"
