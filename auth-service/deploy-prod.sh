#!/bin/bash

set -e

echo "========================================="
echo "  AINovel Auth Service - 生产部署"
echo "========================================="
echo

# 检查 .env 文件
if [ ! -f .env ]; then
    echo "❌ 错误: .env 文件不存在"
    echo "请先创建 .env 文件:"
    echo "  cp env.example .env"
    echo "  vim .env  # 修改配置"
    exit 1
fi

# 检查必需的环境变量
echo "=> 检查环境变量..."
source .env

REQUIRED_VARS=(
    "POSTGRES_PASSWORD"
    "AINOVEL_SECRET_KEY"
)

MISSING_VARS=()
for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var}" ] || [ "${!var}" = "CHANGE_ME" ] || [ "${!var}" = "your_secret_key_here" ]; then
        MISSING_VARS+=("$var")
    fi
done

if [ ${#MISSING_VARS[@]} -gt 0 ]; then
    echo "❌ 以下环境变量未配置或使用默认值:"
    for var in "${MISSING_VARS[@]}"; do
        echo "   - $var"
    done
    echo ""
    echo "请编辑 .env 文件并设置这些变量"
    exit 1
fi

echo "✓ 环境变量检查通过"
echo

# 进入 docker 目录
cd docker

# 拉取最新镜像
echo "=> 拉取最新镜像..."
docker-compose -f docker-compose.prod.yml pull

# 启动服务
echo "=> 启动服务..."
docker-compose -f docker-compose.prod.yml --env-file ../.env up -d

# 等待服务启动
echo "=> 等待服务启动..."
sleep 5

# 检查服务状态
echo "=> 检查服务状态..."
docker-compose -f docker-compose.prod.yml ps

echo
echo "========================================="
echo "✅ 部署完成！"
echo "========================================="
echo
echo "📊 服务状态:"
docker-compose -f docker-compose.prod.yml ps
echo
echo "🔍 查看日志:"
echo "  cd docker && docker-compose -f docker-compose.prod.yml logs -f"
echo
echo "🛑 停止服务:"
echo "  cd docker && docker-compose -f docker-compose.prod.yml down"
echo
echo "🔄 重启服务:"
echo "  cd docker && docker-compose -f docker-compose.prod.yml restart"
echo
