#!/bin/bash
# 打包后端为独立可执行文件

set -e

echo "🔨 开始打包后端..."

# PyInstaller 默认把下载/构建缓存写在 ~/Library/Application Support/pyinstaller（macOS），
# 那个路径不可写时构建直接 PermissionError 失败（今日实测）。
# 构建可复现性不该押在"这台机器的家目录恰好能写"上：收进仓库内，仓库内的 .cache/ 已被忽略。
export PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$PWD/.cache/pyinstaller}"

# 检查 PyInstaller（优先使用 uv run）
if ! command -v pyinstaller &> /dev/null && ! uv run pyinstaller --version &> /dev/null; then
    echo "❌ PyInstaller 未安装"
    echo "   它声明在 pyproject.toml 的 dev 依赖组里：跑 uv sync（或 uv sync --group dev）就会装上。"
    echo "   别用 uv pip install 手工装——下一次 uv sync 会把它剪掉。"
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
