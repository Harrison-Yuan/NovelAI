#!/bin/bash
# 一键打包 Electron 项目安装包
# 包含：后端打包 + 前端构建 + Electron 打包

set -e

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 项目根目录（scripts 的父目录）
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# 切换到项目根目录
cd "$PROJECT_ROOT"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 打印带颜色的消息
print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_step() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}📦 $1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

# 检查命令是否存在
check_command() {
    if ! command -v $1 &> /dev/null; then
        print_error "$1 未安装"
        return 1
    fi
    return 0
}

# ─────────────────────────────────────────────────────────────
# 发布门禁（上线清单 L0-4 第一格）
#
# 写成顶层语句而不是塞进某个函数、再放进 main：这样它在文件里和在执行顺序上都
# 排在第一个打包动作之前（`set -e` 保证门禁红 = 一个安装包都不产出）。
# 刻意**不提供任何跳过开关**——门禁的价值恰恰只在赶工的时候，有开关就等于没有。
# ─────────────────────────────────────────────────────────────
if [ ! -x "$PROJECT_ROOT/backend/.venv/bin/python" ]; then
    echo -e "${RED}❌ 缺 backend/.venv：Python 只在本仓的虚拟环境里跑，先在 backend/ 执行 uv sync${NC}"
    exit 1
fi
"$PROJECT_ROOT/backend/.venv/bin/python" "$SCRIPT_DIR/release_gate.py"
print_success "发布门禁通过"

# 检查依赖
check_dependencies() {
    print_step "检查依赖"
    
    local missing_deps=0
    
    # 检查 Node.js
    if ! check_command node; then
        print_error "请先安装 Node.js"
        missing_deps=1
    else
        print_success "Node.js: $(node --version)"
    fi
    
    # 检查 pnpm
    if ! check_command pnpm; then
        print_error "请先安装 pnpm: npm install -g pnpm"
        missing_deps=1
    else
        print_success "pnpm: $(pnpm --version)"
    fi
    
    # 检查 uv
    if ! check_command uv; then
        print_error "请先安装 uv: https://github.com/astral-sh/uv"
        missing_deps=1
    else
        print_success "uv: $(uv --version)"
    fi
    
    # 检查 PyInstaller（通过 uv）
    if ! uv run which pyinstaller &> /dev/null && ! command -v pyinstaller &> /dev/null; then
        print_warning "PyInstaller 未安装，正在安装..."
        cd "$PROJECT_ROOT/backend"
        uv pip install pyinstaller
        cd "$PROJECT_ROOT"
        print_success "PyInstaller 已安装"
    else
        print_success "PyInstaller 已安装"
    fi
    
    if [ $missing_deps -eq 1 ]; then
        exit 1
    fi
}

# 清理旧的构建
clean_build() {
    print_step "清理旧的构建文件"
    
    # 清理后端构建
    if [ -d "$PROJECT_ROOT/backend/build" ] || [ -d "$PROJECT_ROOT/backend/dist" ]; then
        print_info "清理后端构建文件..."
        cd "$PROJECT_ROOT/backend"
        rm -rf build dist
        cd "$PROJECT_ROOT"
        print_success "后端构建文件已清理"
    fi
    
    # 清理前端构建
    if [ -d "$PROJECT_ROOT/frontend-electron/dist" ]; then
        print_info "清理前端构建文件..."
        cd "$PROJECT_ROOT/frontend-electron"
        rm -rf dist
        cd "$PROJECT_ROOT"
        print_success "前端构建文件已清理"
    fi
    
    # 清理 Electron 打包文件（可选，保留之前的版本）
    # if [ -d "frontend-electron/dist-electron" ]; then
    #     print_info "清理 Electron 打包文件..."
    #     rm -rf frontend-electron/dist-electron
    #     print_success "Electron 打包文件已清理"
    # fi
}

# 打包后端
build_backend() {
    print_step "步骤 1/3: 打包后端"
    
    cd "$PROJECT_ROOT/backend"
    
    # 检查构建脚本
    if [ ! -f "scripts/build_backend.sh" ]; then
        print_error "后端构建脚本不存在: backend/scripts/build_backend.sh"
        exit 1
    fi
    
    # 执行构建
    print_info "执行后端打包..."
    bash scripts/build_backend.sh
    
    # 检查结果
    if [ -d "$PROJECT_ROOT/backend/dist/novelai-backend" ]; then
        local size=$(du -sh "$PROJECT_ROOT/backend/dist/novelai-backend" | cut -f1)
        print_success "后端打包完成 (大小: $size)"
        print_info "输出目录: backend/dist/novelai-backend/"
    else
        print_error "后端打包失败"
        exit 1
    fi
    
    cd "$PROJECT_ROOT"
}

# 构建前端
build_frontend() {
    print_step "步骤 2/3: 构建前端"
    
    cd "$PROJECT_ROOT/frontend-electron"
    
    # 检查依赖
    if [ ! -d "node_modules" ]; then
        print_info "安装前端依赖..."
        pnpm install
    fi
    
    # 构建前端
    print_info "执行前端构建..."
    pnpm run build
    
    # 检查结果
    if [ -d "$PROJECT_ROOT/frontend-electron/dist" ] && [ -f "$PROJECT_ROOT/frontend-electron/dist/index.html" ]; then
        print_success "前端构建完成"
        print_info "输出目录: frontend-electron/dist/"
    else
        print_error "前端构建失败"
        exit 1
    fi
    
    cd "$PROJECT_ROOT"
}

# 打包 Electron 应用
build_electron() {
    print_step "步骤 3/3: 打包 Electron 应用"
    
    cd "$PROJECT_ROOT/frontend-electron"
    
    # 检查后端是否已打包
    if [ ! -d "$PROJECT_ROOT/backend/dist/novelai-backend" ]; then
        print_error "后端未打包，请先执行后端打包"
        exit 1
    fi
    
    # 打包 Electron
    print_info "执行 Electron 打包..."
    pnpm run build:electron
    
    cd "$PROJECT_ROOT"
    
    # 检查结果
    if [ -d "$PROJECT_ROOT/frontend-electron/dist-electron" ]; then
        print_success "Electron 打包完成"
        print_info "输出目录: frontend-electron/dist-electron/"
    else
        print_error "Electron 打包失败"
        exit 1
    fi
}

# 显示打包结果
show_results() {
    print_step "打包结果"
    
    echo ""
    print_success "所有打包步骤已完成！"
    echo ""
    
    # 显示后端文件
    if [ -f "$PROJECT_ROOT/backend/dist/novelai-backend/novelai-backend" ]; then
        local backend_size=$(du -sh "$PROJECT_ROOT/backend/dist/novelai-backend/novelai-backend" | cut -f1)
        echo "📦 后端可执行文件:"
        echo "   路径: backend/dist/novelai-backend/novelai-backend"
        echo "   大小: $backend_size"
        echo ""
    fi
    
    # 显示 Electron 安装包
    echo "📱 Electron 安装包:"
    
    # macOS
    if ls "$PROJECT_ROOT/frontend-electron/dist-electron"/*.dmg 2>/dev/null | grep -q .; then
        for file in "$PROJECT_ROOT/frontend-electron/dist-electron"/*.dmg; do
            local size=$(du -sh "$file" | cut -f1)
            local filename=$(basename "$file")
            echo "   ✅ $filename ($size)"
        done
    fi
    
    if ls "$PROJECT_ROOT/frontend-electron/dist-electron"/*.zip 2>/dev/null | grep -q .; then
        for file in "$PROJECT_ROOT/frontend-electron/dist-electron"/*.zip; do
            local size=$(du -sh "$file" | cut -f1)
            local filename=$(basename "$file")
            echo "   ✅ $filename ($size)"
        done
    fi
    
    # Windows
    if ls "$PROJECT_ROOT/frontend-electron/dist-electron"/*.exe 2>/dev/null | grep -q .; then
        for file in "$PROJECT_ROOT/frontend-electron/dist-electron"/*.exe; do
            local size=$(du -sh "$file" | cut -f1)
            local filename=$(basename "$file")
            echo "   ✅ $filename ($size)"
        done
    fi
    
    # Linux
    if ls "$PROJECT_ROOT/frontend-electron/dist-electron"/*.AppImage 2>/dev/null | grep -q .; then
        for file in "$PROJECT_ROOT/frontend-electron/dist-electron"/*.AppImage; do
            local size=$(du -sh "$file" | cut -f1)
            local filename=$(basename "$file")
            echo "   ✅ $filename ($size)"
        done
    fi
    
    if ls "$PROJECT_ROOT/frontend-electron/dist-electron"/*.deb 2>/dev/null | grep -q .; then
        for file in "$PROJECT_ROOT/frontend-electron/dist-electron"/*.deb; do
            local size=$(du -sh "$file" | cut -f1)
            local filename=$(basename "$file")
            echo "   ✅ $filename ($size)"
        done
    fi
    
    echo ""
    print_info "安装包位置: frontend-electron/dist-electron/"
}

# 主函数
main() {
    echo ""
    echo -e "${GREEN}╔════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║   Electron 项目一键打包脚本                  ║${NC}"
    echo -e "${GREEN}╚════════════════════════════════════════════════╝${NC}"
    echo ""
    
    # 记录开始时间
    start_time=$(date +%s)
    
    # 检查依赖
    check_dependencies
    
    # 清理旧的构建（可选）
    if [ "$1" = "--clean" ] || [ "$1" = "-c" ]; then
        clean_build
    fi
    
    # 执行打包步骤
    build_backend
    build_frontend
    build_electron
    
    # 显示结果
    show_results
    
    # 计算耗时
    end_time=$(date +%s)
    duration=$((end_time - start_time))
    minutes=$((duration / 60))
    seconds=$((duration % 60))
    
    echo ""
    print_success "打包完成！总耗时: ${minutes}分${seconds}秒"
    echo ""
}

# 运行主函数
main "$@"

