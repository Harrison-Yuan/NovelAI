#!/bin/bash

echo "=== Elasticsearch 健康检查 ==="

# 1. 检查 Elasticsearch 是否运行
echo ""
echo "1. 检查 Elasticsearch 服务状态..."
if curl -s http://localhost:9200 > /dev/null; then
    echo "✅ Elasticsearch 服务正在运行"
    
    # 显示集群信息
    echo ""
    echo "集群信息:"
    curl -s http://localhost:9200 | jq '.'
    
    # 显示集群健康状态
    echo ""
    echo "集群健康状态:"
    curl -s http://localhost:9200/_cluster/health | jq '.'
    
    # 显示索引列表
    echo ""
    echo "索引列表:"
    curl -s http://localhost:9200/_cat/indices?v
    
else
    echo "❌ Elasticsearch 服务未运行"
    echo ""
    echo "启动方法："
    echo "  cd docker && docker-compose -f docker-compose.local.yml up -d elasticsearch"
fi

# 2. 检查 Docker 容器状态
echo ""
echo "2. 检查 Docker 容器状态..."
docker ps | grep elasticsearch || echo "❌ Elasticsearch 容器未运行"

# 3. 检查端口占用
echo ""
echo "3. 检查端口 9200 占用..."
lsof -i :9200 || echo "端口 9200 未被占用"

# 4. 测试连接速度
echo ""
echo "4. 测试连接速度..."
time curl -s http://localhost:9200 > /dev/null && echo "✅ 连接正常" || echo "❌ 连接失败"

echo ""
echo "=== 检查完成 ==="
