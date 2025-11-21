#!/bin/bash

# 安装 Faiss 脚本
echo "🚀 开始安装 Faiss..."

# 检查是否在虚拟环境中
if [[ "$VIRTUAL_ENV" != "" ]]; then
    echo "✅ 检测到虚拟环境: $VIRTUAL_ENV"
else
    echo "⚠️  建议在虚拟环境中安装"
fi

# 安装 Faiss CPU 版本
echo "📦 安装 Faiss CPU 版本..."
if command -v uv &> /dev/null; then
    echo "使用 uv 安装..."
    uv add faiss-cpu
else
    echo "使用 pip 安装..."
    pip install faiss-cpu
fi

# 验证安装
echo "🔍 验证 Faiss 安装..."
python -c "
import faiss
print(f'✅ Faiss 安装成功！版本: {faiss.__version__}')
print(f'📊 支持的索引类型: {len(faiss.index_factory.__doc__.split())} 种')

# 测试基本功能
import numpy as np
d = 64
nb = 1000
np.random.seed(1234)
xb = np.random.random((nb, d)).astype('float32')
xb[:, 0] += np.arange(nb) / 1000.

# 创建索引
index = faiss.IndexFlatL2(d)
index.add(xb)

# 测试搜索
k = 4
xq = np.random.random((1, d)).astype('float32')
D, I = index.search(xq, k)

print(f'🎯 测试搜索成功！找到 {len(I[0])} 个最近邻')
print('🎉 Faiss 功能测试通过！')
"

if [ $? -eq 0 ]; then
    echo ""
    echo "🎉 Faiss 安装完成！"
    echo ""
    echo "📋 接下来的步骤："
    echo "1. 重启后端服务以启用 Faiss 搜索"
    echo "2. 系统将自动使用本地 Faiss 搜索"
    echo "3. 享受 Cursor 级别的搜索性能！"
    echo ""
    echo "💡 提示："
    echo "- Faiss 索引将存储在 ./data/faiss/ 目录"
    echo "- 首次使用时会自动建立索引"
    echo "- 支持离线搜索，无需外部服务"
else
    echo ""
    echo "❌ Faiss 安装失败！"
    echo ""
    echo "🔧 故障排除："
    echo "1. 确保 Python 版本 >= 3.8"
    echo "2. 确保有足够的磁盘空间"
    echo "3. 尝试手动安装: pip install faiss-cpu"
    echo "4. 如果仍有问题，系统将使用传统搜索"
fi
