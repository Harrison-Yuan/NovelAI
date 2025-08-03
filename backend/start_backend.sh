#!/bin/bash

# 后端启动脚本 - 确保使用虚拟环境
# 这个脚本会自动检查虚拟环境并启动后端服务

set -e  # 遇到错误立即退出

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "🚀 启动后端服务..."
echo "📁 当前目录: $(pwd)"

# 检查虚拟环境是否存在
if [ ! -d "venv" ]; then
    echo "❌ 虚拟环境不存在，正在创建..."
    python3 -m venv venv
    echo "✅ 虚拟环境创建完成"
fi

# 检查虚拟环境是否可用
if [ ! -f "venv/bin/activate" ]; then
    echo "❌ 虚拟环境激活脚本不存在"
    exit 1
fi

echo "🔧 激活虚拟环境..."
source venv/bin/activate

# 检查是否在虚拟环境中
if [ -z "$VIRTUAL_ENV" ]; then
    echo "❌ 虚拟环境激活失败"
    exit 1
fi

echo "✅ 虚拟环境已激活: $VIRTUAL_ENV"

# 安装/更新依赖
echo "📦 检查并安装依赖..."
pip install -r requirements.txt

# 启动服务
echo "🌟 启动后端服务 (端口: 8000)..."
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload