#!/bin/bash

# 端口清理脚本
# 用法: ./kill-port.sh [端口号]
# 示例: ./kill-port.sh 8888

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 获取端口号参数，默认为 8888
PORT=${1:-8888}

echo -e "${BLUE}🔍 检查端口 ${PORT} 占用情况...${NC}"

# 检查端口是否被占用
if ! lsof -i :${PORT} >/dev/null 2>&1; then
  echo -e "${GREEN}✅ 端口 ${PORT} 未被占用${NC}"
  exit 0
fi

echo -e "${YELLOW}⚠️  检测到端口 ${PORT} 被占用${NC}"
echo ""
echo "占用进程信息:"
lsof -i :${PORT}
echo ""

# 获取占用端口的进程 PID
PIDS=$(lsof -ti:${PORT})

if [ -z "$PIDS" ]; then
  echo -e "${GREEN}✅ 端口已清理${NC}"
  exit 0
fi

echo -e "${YELLOW}🧹 正在清理端口 ${PORT}...${NC}"
echo "杀死进程: $PIDS"

# 杀死进程
kill -9 $PIDS 2>/dev/null

# 等待进程完全退出
sleep 2

# 再次检查
if lsof -i :${PORT} >/dev/null 2>&1; then
  echo -e "${RED}❌ 端口清理失败${NC}"
  echo ""
  echo "请手动执行:"
  echo "  kill -9 \$(lsof -ti:${PORT})"
  exit 1
else
  echo -e "${GREEN}✅ 端口已成功清理${NC}"
  exit 0
fi

