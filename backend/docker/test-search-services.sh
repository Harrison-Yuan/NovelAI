#!/bin/bash

# 测试搜索服务连接
# 验证 Elasticsearch 和 Qdrant 是否正常运行

set -e

echo "🧪 测试搜索服务..."
echo ""

# 颜色定义
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 测试 Elasticsearch
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📊 测试 Elasticsearch"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if curl -f -s http://localhost:9200 > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Elasticsearch 连接成功${NC}"
    
    # 获取集群健康状态
    HEALTH=$(curl -s http://localhost:9200/_cluster/health | python3 -c "import sys, json; print(json.load(sys.stdin)['status'])" 2>/dev/null || echo "unknown")
    echo "   集群状态: $HEALTH"
    
    # 获取节点信息
    NODE_NAME=$(curl -s http://localhost:9200 | python3 -c "import sys, json; print(json.load(sys.stdin)['name'])" 2>/dev/null || echo "unknown")
    echo "   节点名称: $NODE_NAME"
    
    # 测试创建索引
    echo ""
    echo "   测试创建索引..."
    if curl -f -s -X PUT "http://localhost:9200/test_index" -H 'Content-Type: application/json' -d'{"settings":{"number_of_shards":1}}' > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ 创建索引成功${NC}"
        
        # 删除测试索引
        curl -f -s -X DELETE "http://localhost:9200/test_index" > /dev/null 2>&1
        echo "   🗑️  已清理测试索引"
    else
        echo -e "   ${YELLOW}⚠️  创建索引失败（可能已存在）${NC}"
    fi
else
    echo -e "${RED}❌ Elasticsearch 连接失败${NC}"
    echo "   请确保服务已启动: docker compose up -d elasticsearch"
    exit 1
fi

echo ""

# 测试 Qdrant
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🔍 测试 Qdrant"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if curl -f -s http://localhost:6333/health > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Qdrant 连接成功${NC}"
    
    # 获取版本信息
    VERSION=$(curl -s http://localhost:6333 | python3 -c "import sys, json; print(json.load(sys.stdin)['version'])" 2>/dev/null || echo "unknown")
    echo "   版本: $VERSION"
    
    # 获取集合列表
    COLLECTIONS=$(curl -s http://localhost:6333/collections | python3 -c "import sys, json; print(len(json.load(sys.stdin).get('result', {}).get('collections', [])))" 2>/dev/null || echo "0")
    echo "   现有集合数: $COLLECTIONS"
    
    # 测试创建集合
    echo ""
    echo "   测试创建集合..."
    if curl -f -s -X PUT "http://localhost:6333/collections/test_collection" -H 'Content-Type: application/json' -d'{"vectors":{"size":128,"distance":"Cosine"}}' > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ 创建集合成功${NC}"
        
        # 删除测试集合
        curl -f -s -X DELETE "http://localhost:6333/collections/test_collection" > /dev/null 2>&1
        echo "   🗑️  已清理测试集合"
    else
        echo -e "   ${YELLOW}⚠️  创建集合失败（可能已存在）${NC}"
    fi
else
    echo -e "${RED}❌ Qdrant 连接失败${NC}"
    echo "   请确保服务已启动: docker compose up -d qdrant"
    exit 1
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo -e "${GREEN}🎉 所有测试通过！${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📚 访问地址："
echo "  - Elasticsearch: http://localhost:9200"
echo "  - Qdrant Dashboard: http://localhost:6333/dashboard"
echo ""
echo "📖 查看完整文档: SEARCH_SERVICES_SETUP.md"
echo ""
