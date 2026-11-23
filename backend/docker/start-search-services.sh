#!/bin/bash

# 启动搜索服务 (Elasticsearch + Qdrant)
# 用于本地开发环境

set -e

echo "🚀 启动搜索服务..."

# 检查 Docker 是否运行
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker 未运行，请先启动 Docker"
    exit 1
fi

# 进入 docker 目录
cd "$(dirname "$0")"

# 检查环境变量文件
if [ ! -f ".env.local" ]; then
    echo "📝 创建环境变量文件..."
    cp env.local.example .env.local
    echo "✅ 已创建 .env.local，请根据需要修改配置"
fi

# 启动 Elasticsearch 和 Qdrant
echo "🔍 启动 Elasticsearch..."
docker compose --env-file .env.local -f docker-compose.local.yml up -d elasticsearch

echo "📊 启动 Qdrant..."
docker compose --env-file .env.local -f docker-compose.local.yml up -d qdrant

# 等待服务启动
echo "⏳ 等待服务启动..."
sleep 10

# 检查服务状态
echo ""
echo "📋 服务状态："
docker compose --env-file .env.local -f docker-compose.local.yml ps elasticsearch qdrant

# 健康检查
echo ""
echo "🏥 健康检查："

# 检查 Elasticsearch
if curl -f http://localhost:9200/_cluster/health > /dev/null 2>&1; then
    echo "✅ Elasticsearch 运行正常 (http://localhost:9200)"
else
    echo "⚠️  Elasticsearch 未就绪，请稍后再试"
fi

# 检查 Qdrant
if curl -f http://localhost:6333/health > /dev/null 2>&1; then
    echo "✅ Qdrant 运行正常 (http://localhost:6333)"
else
    echo "⚠️  Qdrant 未就绪，请稍后再试"
fi

echo ""
echo "🎉 搜索服务启动完成！"
echo ""
echo "📚 访问地址："
echo "  - Elasticsearch: http://localhost:9200"
echo "  - Qdrant Web UI: http://localhost:6333/dashboard"
echo ""
echo "🛠️  管理命令："
echo "  - 查看日志: docker compose -f docker-compose.local.yml logs -f elasticsearch qdrant"
echo "  - 停止服务: docker compose -f docker-compose.local.yml stop elasticsearch qdrant"
echo "  - 重启服务: docker compose -f docker-compose.local.yml restart elasticsearch qdrant"
echo ""
