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

# 获取占用端口的进程 PID
PIDS=$(lsof -ti:${PORT})

if [ -z "$PIDS" ]; then
  echo -e "${GREEN}✅ 端口已清理${NC}"
  exit 0
fi

echo -e "${YELLOW}⚠️  端口 ${PORT} 被占用，正在自动清理...${NC}"

# 先尝试 SIGTERM（优雅退出）
kill -15 $PIDS 2>/dev/null
sleep 1

# 再次检查，若还在则强制 SIGKILL
if lsof -i :${PORT} >/dev/null 2>&1; then
  kill -9 $PIDS 2>/dev/null
fi

# 循环等待端口释放（最多 3 秒）
for i in 1 2 3; do
  sleep 1
  if ! lsof -i :${PORT} >/dev/null 2>&1; then
    echo -e "${GREEN}✅ 端口 ${PORT} 已成功清理${NC}"
    exit 0
  fi
done

# 超时：端口可能处于 TIME_WAIT 状态，不阻断启动
echo -e "${YELLOW}⚠️  端口 ${PORT} 进程已终止，等待系统回收（TIME_WAIT），继续启动...${NC}"
exit 0
