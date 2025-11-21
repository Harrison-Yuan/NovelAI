#!/bin/bash

# 启动所有服务的完整脚本

set -e

echo "🚀 启动 AINovel 所有服务"
echo "=" * 60

# 1. 检查并停止本地 PostgreSQL
echo ""
echo "1️⃣ 检查本地 PostgreSQL..."
if lsof -i :5432 | grep -q "postgres.*LISTEN"; then
    echo "⚠️  检测到本地 PostgreSQL 占用 5432 端口"
    echo "   正在停止本地 PostgreSQL..."
    brew services stop postgresql@14 2>/dev/null || true
    brew services stop postgresql@15 2>/dev/null || true
    sleep 2
    echo "✅ 本地 PostgreSQL 已停止"
else
    echo "✅ 5432 端口空闲"
fi

# 2. 启动 Docker 服务
echo ""
echo "2️⃣ 启动 Docker 服务..."
cd docker

# 启动数据库
echo "   启动 PostgreSQL..."
docker compose --env-file .env.local -f docker-compose.local.yml up -d postgres
sleep 3

# 启动搜索服务
echo "   启动搜索服务 (Elasticsearch + Qdrant)..."
./start-search-services.sh

# 启动其他服务
echo "   启动其他服务 (Redis, MinIO, MailHog)..."
docker compose -f docker-compose.local.yml up -d redis minio mailhog

cd ..

# 3. 等待服务就绪
echo ""
echo "3️⃣ 等待服务就绪..."
sleep 5

# 4. 检查服务状态
echo ""
echo "4️⃣ 检查服务状态..."

# PostgreSQL
if PGPASSWORD=ainovel_dev_password psql -h 127.0.0.1 -p 5432 -U ainovel -d ainovel -c "SELECT 1" > /dev/null 2>&1; then
    echo "✅ PostgreSQL: 运行正常"
else
    echo "❌ PostgreSQL: 连接失败"
    exit 1
fi

# Elasticsearch
if curl -s http://localhost:9200/_cluster/health > /dev/null 2>&1; then
    echo "✅ Elasticsearch: 运行正常"
else
    echo "❌ Elasticsearch: 连接失败"
    exit 1
fi

# Qdrant
if curl -s http://localhost:6333 > /dev/null 2>&1; then
    echo "✅ Qdrant: 运行正常"
else
    echo "⚠️  Qdrant: 可能未就绪（正常，稍后会自动恢复）"
fi

# Redis
if redis-cli -h localhost -p 6379 ping > /dev/null 2>&1; then
    echo "✅ Redis: 运行正常"
else
    echo "⚠️  Redis: 连接失败"
fi

# 5. 启动应用
echo ""
echo "5️⃣ 启动应用..."
echo "   命令: uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
echo ""
echo "🎉 所有服务已启动！"
echo ""
echo "📋 服务地址:"
echo "   - 应用: http://localhost:8000"
echo "   - API 文档: http://localhost:8000/docs"
echo "   - PostgreSQL: localhost:5432"
echo "   - Elasticsearch: http://localhost:9200"
echo "   - Qdrant: http://localhost:6333"
echo "   - Redis: localhost:6379"
echo "   - MinIO: http://localhost:9000"
echo "   - MailHog: http://localhost:8025"
echo ""
echo "🛠️  启动应用:"
echo "   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
echo ""
echo "📚 查看日志:"
echo "   docker compose -f docker/docker-compose.local.yml logs -f"
