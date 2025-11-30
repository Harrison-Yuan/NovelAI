#!/bin/bash
# 打包后端为独立可执行文件

set -e

echo "🔨 开始打包后端..."

# 检查 PyInstaller（优先使用 uv run）
if ! command -v pyinstaller &> /dev/null && ! uv run pyinstaller --version &> /dev/null; then
    echo "❌ PyInstaller 未安装"
    echo "   安装: uv pip install pyinstaller"
    exit 1
fi

# 清理旧的构建
echo "🧹 清理旧构建..."
rm -rf build dist

# 打包（优先使用 uv run）
echo "📦 使用 PyInstaller 打包..."
if command -v pyinstaller &> /dev/null; then
    pyinstaller build_backend.spec
else
    uv run pyinstaller build_backend.spec
fi

# 检查结果
if [ -d "dist/novelai-backend" ]; then
    echo "✅ 打包成功！"
    echo "   输出目录: dist/novelai-backend/"
    ls -lh dist/novelai-backend/
else
    echo "❌ 打包失败"
    exit 1
fi
