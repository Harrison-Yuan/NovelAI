#!/bin/bash

# AINovel Auth-Service 启动脚本
# 自动启动 PostgreSQL 和 Redis Docker 服务
# 支持 RS256 公钥/私钥方案（推荐）

set -e

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "启动 AINovel 用户鉴权微服务"
echo "=========================================="

# 检查 .env 文件
if [ ! -f .env ]; then
    echo "⚠️  警告: .env 文件不存在"
    echo "正在从 env.example 创建 .env 文件..."
    cp env.example .env
    echo "✓ 已创建 .env 文件，请编辑后重新运行"
    exit 1
fi

# 加载环境变量
# 使用更安全的方式加载，避免 JSON 数组等特殊字符导致的问题
echo "📋 加载环境变量..."
set -a
# 先尝试加载，捕获错误信息
ENV_ERROR=$(source .env 2>&1)
ENV_EXIT_CODE=$?
set +a

if [ $ENV_EXIT_CODE -ne 0 ]; then
    echo "❌ 加载 .env 文件失败"
    echo ""
    echo "错误信息:"
    echo "$ENV_ERROR" | head -10
    echo ""
    echo "常见问题："
    echo "  1. 值中包含空格但未使用引号"
    echo "  2. 值中包含特殊字符（如括号、百分号）但未使用引号"
    echo "  3. JSON 数组格式错误"
    echo ""
    echo "修复建议："
    echo "  - 包含空格的值需要用引号包裹，如: AINOVEL_PROJECT_NAME=\"AINovel Authentication Service\""
    echo "  - 包含特殊字符的值需要用引号包裹，如: AINOVEL_LOG_FORMAT=\"%(asctime)s - %(name)s - %(levelname)s - %(message)s\""
    echo "  - JSON 数组需要用引号包裹，如: AINOVEL_CORS_ORIGINS='[\"http://localhost:5173\"]'"
    exit 1
fi
echo "✅ 环境变量加载成功"

# 检查 Docker 是否运行
if ! command -v docker &> /dev/null; then
    echo "❌ Docker 未安装或不在 PATH 中"
    echo "请先安装 Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! docker info &> /dev/null; then
    echo "❌ Docker 服务未运行"
    echo "请先启动 Docker 服务"
    exit 1
fi

# Docker Compose 配置
# 优先使用开发环境配置，如果不存在则使用生产环境配置
DOCKER_COMPOSE_FILE_DEV="docker/docker-compose.dev.yml"
DOCKER_COMPOSE_FILE_PROD="docker/docker-compose.prod.yml"
POSTGRES_CONTAINER_NAME="${POSTGRES_CONTAINER_NAME:-ainovel-auth-postgres}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
REDIS_CONTAINER_NAME="${REDIS_CONTAINER_NAME:-ainovel-auth-redis}"
REDIS_PORT="${REDIS_PORT:-6380}"  # 默认使用 6380，避免与系统 Redis 冲突

# 选择 docker-compose 文件
if [ -f "$DOCKER_COMPOSE_FILE_DEV" ]; then
    DOCKER_COMPOSE_FILE="$DOCKER_COMPOSE_FILE_DEV"
    echo "📋 使用开发环境 Docker Compose 配置"
else
    DOCKER_COMPOSE_FILE="$DOCKER_COMPOSE_FILE_PROD"
    echo "📋 使用生产环境 Docker Compose 配置"
fi

# 检查并启动 PostgreSQL Docker 容器
echo "🐳 检查 PostgreSQL Docker 容器..."

# 检查容器是否存在
if docker ps -a --format '{{.Names}}' | grep -q "^${POSTGRES_CONTAINER_NAME}$"; then
    # 容器存在，检查是否运行
    if docker ps --format '{{.Names}}' | grep -q "^${POSTGRES_CONTAINER_NAME}$"; then
        echo "✅ PostgreSQL 容器已在运行"
    else
        echo "🔄 启动 PostgreSQL 容器..."
        docker start "${POSTGRES_CONTAINER_NAME}"
        echo "✅ PostgreSQL 容器已启动"
    fi
else
    # 容器不存在，使用 docker-compose 启动
    echo "🆕 创建并启动 PostgreSQL 容器..."
    if [ -f "$DOCKER_COMPOSE_FILE" ]; then
        cd docker
        # 使用环境变量文件（如果存在）
        if [ -f "../.env" ]; then
            docker-compose -f "$(basename $DOCKER_COMPOSE_FILE)" --env-file ../.env up -d postgres
        else
            docker-compose -f "$(basename $DOCKER_COMPOSE_FILE)" up -d postgres
        fi
        cd ..
        echo "✅ PostgreSQL 容器已创建并启动"
    else
        echo "❌ 未找到 docker-compose 配置文件"
        echo "请手动启动 PostgreSQL 容器或使用 docker-compose"
        exit 1
    fi
fi

# 等待数据库就绪
echo "⏳ 等待数据库就绪..."
MAX_RETRIES=30
RETRY_COUNT=0
DB_READY=false

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    # 检查容器健康状态
    if docker exec "${POSTGRES_CONTAINER_NAME}" pg_isready -U "${POSTGRES_USER:-ainovel_auth}" -d "${POSTGRES_DB:-ainovel_auth}" &> /dev/null; then
        DB_READY=true
        break
    fi
    
    RETRY_COUNT=$((RETRY_COUNT + 1))
    echo "   尝试连接数据库... ($RETRY_COUNT/$MAX_RETRIES)"
    sleep 2
done

if [ "$DB_READY" = false ]; then
    echo "❌ 数据库未能在 ${MAX_RETRIES} 次重试后就绪"
    echo "请检查容器日志: docker logs ${POSTGRES_CONTAINER_NAME}"
    exit 1
fi

echo "✅ 数据库已就绪"
echo ""

# 检查并启动 Redis Docker 容器
echo "🐳 检查 Redis Docker 容器..."

# 检查容器是否存在
if docker ps -a --format '{{.Names}}' | grep -q "^${REDIS_CONTAINER_NAME}$"; then
    # 容器存在，检查是否运行
    if docker ps --format '{{.Names}}' | grep -q "^${REDIS_CONTAINER_NAME}$"; then
        echo "✅ Redis 容器已在运行"
    else
        echo "🔄 启动 Redis 容器..."
        docker start "${REDIS_CONTAINER_NAME}"
        echo "✅ Redis 容器已启动"
    fi
else
    # 容器不存在，使用 docker-compose 启动
    echo "🆕 创建并启动 Redis 容器..."
    if [ -f "$DOCKER_COMPOSE_FILE" ]; then
        docker-compose -f "$DOCKER_COMPOSE_FILE" up -d redis
        echo "✅ Redis 容器已创建并启动"
    else
        echo "⚠️  警告: 未找到 docker-compose 文件，无法自动创建 Redis 容器"
        echo "请手动启动 Redis 容器或配置 Redis 连接"
    fi
fi

# 等待 Redis 就绪
echo "⏳ 等待 Redis 就绪..."
MAX_RETRIES=30
RETRY_COUNT=0
REDIS_READY=false

# 检查 Redis 密码配置
REDIS_PASSWORD_ENV="${REDIS_PASSWORD:-}"
REDIS_PING_CMD="redis-cli ping"
if [ -n "$REDIS_PASSWORD_ENV" ]; then
    REDIS_PING_CMD="redis-cli -a \"$REDIS_PASSWORD_ENV\" ping"
fi

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    # 尝试连接 Redis（容器内部使用标准端口 6379）
    if docker exec "${REDIS_CONTAINER_NAME}" sh -c "$REDIS_PING_CMD" &> /dev/null; then
        REDIS_READY=true
        break
    fi
    RETRY_COUNT=$((RETRY_COUNT + 1))
    echo "  等待 Redis (主机端口 ${REDIS_PORT})... ($RETRY_COUNT/$MAX_RETRIES)"
    sleep 1
done

if [ "$REDIS_READY" = false ]; then
    echo "❌ Redis 未能在 ${MAX_RETRIES} 次重试后就绪"
    echo "请检查容器日志: docker logs ${REDIS_CONTAINER_NAME}"
    echo "请确认 Redis 端口配置: REDIS_PORT=${REDIS_PORT}"
    exit 1
fi

echo "✅ Redis 已就绪 (端口: ${REDIS_PORT})"
echo ""

# 检查并同步依赖
echo "📦 检查依赖..."
uv sync

# 定义端口（在检查配置之前定义，以便在提示中使用）
PORT="${BACKEND_PORT:-8887}"

# 检查RSA密钥配置（RS256算法）
echo "🔐 检查认证配置..."
ALGORITHM="${AINOVEL_ALGORITHM:-RS256}"
echo "   算法: ${ALGORITHM}"

if [ "$ALGORITHM" = "RS256" ]; then
    echo "   ✅ 使用RS256算法（公钥/私钥方案，推荐）"
    
    # 确定密钥目录（使用与settings.py相同的逻辑）
    if [ -n "$USER_DATA_DIR" ]; then
        DATA_DIR="$USER_DATA_DIR"
    else
        DATA_DIR="$HOME/.novelai"
    fi
    RSA_KEYS_DIR="$DATA_DIR/rsa_keys"
    PRIVATE_KEY_PATH="${AINOVEL_PRIVATE_KEY_PATH:-$RSA_KEYS_DIR/private_key.pem}"
    
    # 创建密钥目录
    mkdir -p "$(dirname "$PRIVATE_KEY_PATH")"
    
    # 检查密钥文件是否存在
    if [ ! -f "$PRIVATE_KEY_PATH" ]; then
        echo "   ℹ️  私钥文件不存在，将在首次启动时自动生成"
        echo "   密钥将保存到: $PRIVATE_KEY_PATH"
    else
        echo "   ✅ 私钥文件已存在: $PRIVATE_KEY_PATH"
    fi
    
    # 显示公钥获取提示
    echo "   💡 接入平台可通过以下方式获取公钥："
    echo "      - API: GET http://localhost:${PORT}/api/config/public-key"
    echo "      - SDK会自动获取（推荐）"
else
    echo "   ⚠️  使用${ALGORITHM}算法"
    if [ "$ALGORITHM" = "HS256" ]; then
        if [ -z "$AINOVEL_SECRET_KEY" ] || [ "$AINOVEL_SECRET_KEY" = "your-secret-key-here-change-this-in-production" ]; then
            echo "   ⚠️  警告: HS256算法需要配置AINOVEL_SECRET_KEY"
            echo "   💡 建议切换到RS256算法（无需共享密钥，更安全）"
        else
            echo "   ✅ SECRET_KEY已配置"
        fi
    fi
fi
echo ""

# 创建日志目录
mkdir -p logs

# 检查并清理端口占用
echo "🔍 检查端口 ${PORT} 占用情况..."
# 临时禁用 set -e，以便安全处理端口清理
set +e
PIDS=$(lsof -ti:${PORT} 2>/dev/null)
set -e

if [ -n "$PIDS" ]; then
    echo "⚠️  检测到端口 ${PORT} 被占用"
    echo "   占用进程 PID: $PIDS"
    echo "🧹 正在清理端口 ${PORT}..."
    # 临时禁用 set -e，以便安全处理 kill 命令
    set +e
    kill -9 $PIDS 2>/dev/null
    set -e
    # 等待进程完全退出
    sleep 2
    # 再次检查
    set +e
    REMAINING_PIDS=$(lsof -ti:${PORT} 2>/dev/null)
    set -e
    if [ -n "$REMAINING_PIDS" ]; then
        echo "❌ 端口清理失败，请手动执行:"
        echo "   kill -9 \$(lsof -ti:${PORT})"
        exit 1
    else
        echo "✅ 端口已成功清理"
    fi
else
    echo "✅ 端口 ${PORT} 可用"
fi
echo ""

# 启动服务
echo "🚀 启动 Auth-Service..."
echo "   地址: http://0.0.0.0:${PORT}"
echo "   文档: http://localhost:${PORT}/docs"
echo "   健康检查: http://localhost:${PORT}/health"
echo "   公钥端点: http://localhost:${PORT}/api/config/public-key"
echo ""
echo "服务信息:"
echo "   算法: ${ALGORITHM}"
if [ "$ALGORITHM" = "RS256" ]; then
    if [ -n "$RSA_KEYS_DIR" ]; then
        echo "   密钥目录: $RSA_KEYS_DIR"
    fi
    echo "   💡 接入平台配置: AINOVEL_AUTH_SERVICE_URL=http://localhost:${PORT}"
fi
echo ""
echo "按 Ctrl+C 停止服务"
echo "=========================================="

uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --reload

