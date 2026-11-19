#!/bin/bash

# 端口清理脚本 —— 只清理「本项目自己」的进程，别人的一律不动
# 用法: ./kill-port.sh [端口号] [项目根目录]
# 示例: ./kill-port.sh 18888
#
# 退出码:
#   0  端口空闲 / 占用者是本项目进程且已清理
#   2  端口被**外部项目**进程占用（调用方应报错退出，不要继续启动）
#
# 为什么要区分：以前这里无条件 kill -9 掉占用端口的进程。8888 恰好也是另一台
# 项目后端在用的端口，于是我们一启动就把别人的服务挤掉，而对方的前端还在往
# 这个端口发请求，最后表现为一堆莫名其妙的 404。

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 端口号：默认与 app/core/settings.py 的 SERVER_PORT 保持一致
PORT=${1:-18888}
# 归属判定基准目录：默认取本脚本所在 backend/ 的上一级（仓库根）
PROJECT_DIR=${2:-"$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"}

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

# 逐个判定归属：工作目录落在项目目录内才算「我们自己的」
OURS=""
FOREIGN_LIST=""
for pid in $PIDS; do
  cwd=$(lsof -p "$pid" -a -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)
  case "$cwd" in
    "$PROJECT_DIR"|"$PROJECT_DIR"/*)
      OURS="$OURS $pid"
      ;;
    *)
      desc=$(ps -p "$pid" -o comm= 2>/dev/null || echo "未知进程")
      FOREIGN_LIST="${FOREIGN_LIST}   • ${desc} (pid ${pid}, cwd=${cwd:-未知})
"
      ;;
  esac
done

if [ -n "$FOREIGN_LIST" ]; then
  echo -e "${RED}❌ 端口 ${PORT} 被其他项目的进程占用，本脚本不会清理它：${NC}"
  printf '%s' "$FOREIGN_LIST"
  echo -e "${YELLOW}   本项目目录: ${PROJECT_DIR}${NC}"
  echo -e "${YELLOW}   请停掉对方服务，或换一个端口：export AINOVEL_PORT=<新端口> 后重新启动${NC}"
  exit 2
fi

echo -e "${YELLOW}⚠️  端口 ${PORT} 被本项目旧进程占用，正在清理...${NC}"

# 先尝试 SIGTERM（优雅退出）
kill -15 $OURS 2>/dev/null
sleep 1

# 再次检查，若还在则强制 SIGKILL
if lsof -i :${PORT} >/dev/null 2>&1; then
  kill -9 $OURS 2>/dev/null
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
