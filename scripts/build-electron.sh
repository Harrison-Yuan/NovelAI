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
# 这台机器的形状（v6.2，为 Windows CI 那一口先修）
#
# ⚠️ 两处硬编码原来都把 mac/unix 那一半当成唯一形状写死：
#   · venv 解释器（下面门禁那一格）——Windows 的 venv 是 `.venv/Scripts/python.exe`；
#   · 后端可执行文件名（build_backend / show_results）——PyInstaller 在 Windows 上产的是
#     `novelai-backend.exe`，而 `electron/backend-manager.js:172-181` 在 win32 下找的正是这个名字。
# 两处都不是"写错了"，是"只在一种机器上成立过"：今天在 mac 上照常绿，到 Windows runner 上
# 一个恒假（门禁 exit 1）、一个恒假（判"本次没产出"）。都**响**，这是好事；但响在第一步会让人
# 以为是 CI 配错了，所以在这里一次修掉。
# 名字的唯一产地是下面这两行 + python 侧 `release_gate.py::venv_python`/`_BACKEND_BINARY_NAMES`，
# 别处（含 yml）不许再拼第三份字面量——封条在 `backend/tests/test_release_gate.py` W 组。
# ─────────────────────────────────────────────────────────────
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) HOST_OS="windows" ;;
    Darwin)               HOST_OS="macos" ;;
    *)                    HOST_OS="linux" ;;
esac

if [ "$HOST_OS" = "windows" ]; then
    VENV_PYTHON="$PROJECT_ROOT/backend/.venv/Scripts/python.exe"
    BACKEND_BINARY_NAME="novelai-backend.exe"
else
    VENV_PYTHON="$PROJECT_ROOT/backend/.venv/bin/python"
    BACKEND_BINARY_NAME="novelai-backend"
fi
BACKEND_DIST="$PROJECT_ROOT/backend/dist/novelai-backend"

# ─────────────────────────────────────────────────────────────
# 发布门禁（上线清单 L0-4 第一格）
#
# 写成顶层语句而不是塞进某个函数、再放进 main：这样它在文件里和在执行顺序上都
# 排在第一个打包动作之前（`set -e` 保证门禁红 = 一个安装包都不产出）。
# 刻意**不提供任何跳过开关**——门禁的价值恰恰只在赶工的时候，有开关就等于没有。
# ─────────────────────────────────────────────────────────────
if [ ! -x "$VENV_PYTHON" ]; then
    echo -e "${RED}❌ 缺 backend/.venv（这台机器按 ${HOST_OS} 找的是 ${VENV_PYTHON}）：Python 只在本仓的虚拟环境里跑，先在 backend/ 执行 uv sync${NC}"
    exit 1
fi
"$VENV_PYTHON" "$SCRIPT_DIR/release_gate.py"
print_success "发布门禁通过"

# ─────────────────────────────────────────────────────────────
# 本轮产物的时间基准与报告射程（上线清单 L0-4"产物名/目录/版本要有产地"那一格）
#
# 为什么要一个时间戳（实测教训 2026-10-21）：输出目录里躺着**历次残留**——盘上有
# 10-15 与 10-16 两个 zip，而上一版报告脚本对目录做无条件 glob，把陈旧残留也念成
# "本次打包结果"；报告本身分不清新旧，等于"产物有产地"这句话没有产地。
# ⇒ 判定改成"**本次进程产出的**"：打包动作之前立一个 stamp，mtime 比它新的才算数。
#
# 报告认哪些扩展名（`INSTALLER_SUFFIXES`）必须与 package.json `build.mac/win.target`
# 声明的目标对得上，多一少一都红——封条在 `backend/tests/test_release_gate.py` P 组。
# ─────────────────────────────────────────────────────────────
INSTALLER_SUFFIXES=("zip" "exe")

build_stamp="$(mktemp)"
trap 'rm -f "$build_stamp"' EXIT

# 产物目录不许在 bash 里写第二遍字面量：它的产地是 package.json 的
# `build.directories.output`，下面两个函数都从同一份配置读（改了配置脚本跟着走）。
electron_output_dir() {
    local raw
    raw="$(cd "$PROJECT_ROOT/frontend-electron" && node -e 'process.stdout.write(require("./package.json").build.directories.output)')"
    if [ -z "$raw" ]; then
        print_error "读不出 frontend-electron/package.json 的 build.directories.output——产物目录没有产地，报告无从谈起"
        exit 1
    fi
    case "$raw" in
        /*) printf '%s\n' "$raw" ;;
        *)  printf '%s\n' "$PROJECT_ROOT/frontend-electron/$raw" ;;
    esac
}

package_version() {
    (cd "$PROJECT_ROOT/frontend-electron" && node -e 'process.stdout.write(require("./package.json").version)')
}

# 列出"本轮产出的"安装包（mtime 比 build_stamp 新）。输出可能一行一个含空格的路径，
# 调用方一律用 while read -r 接，不许再拆词。
find_fresh_installers() {
    local out_dir="$1"
    local -a name_expr=()
    local suffix
    for suffix in "${INSTALLER_SUFFIXES[@]}"; do
        if [ ${#name_expr[@]} -gt 0 ]; then
            name_expr+=("-o")
        fi
        name_expr+=("-name" "*.${suffix}")
    done
    if [ ${#name_expr[@]} -eq 0 ]; then
        print_error "报告射程为空（INSTALLER_SUFFIXES 没内容）——宁可红，不可静默地什么都不报"
        exit 1
    fi
    find "$out_dir" -maxdepth 1 -type f \( "${name_expr[@]}" \) -newer "$build_stamp" 2>/dev/null
}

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
    
    # 成功判定 = **本次**产出了后端可执行文件，不是"目录存在"（目录是历次残留，永远在）。
    # 上一版这里是 `[ -d dist/novelai-backend ]`——与安装包报告同一种"存在即成功"的病，同一条
    # 通路上的两种口径要一起修，否则下一个人还是会把残留念成新产物。
    # ⚠️ 文件名按这台机器算（`BACKEND_BINARY_NAME`，v6.2）：Windows 上是 `novelai-backend.exe`。
    # 写死 unix 那一半的后果不是报错，是**判"本次没产出"**——而它读起来像"PyInstaller 失败了"。
    local backend_bin="$BACKEND_DIST/$BACKEND_BINARY_NAME"
    if [ -f "$backend_bin" ] && [ "$backend_bin" -nt "$build_stamp" ]; then
        local size=$(du -sh "$BACKEND_DIST" | cut -f1)
        print_success "后端打包完成 (大小: $size)"
        print_info "输出目录: backend/dist/novelai-backend/（可执行文件 ${BACKEND_BINARY_NAME}）"
    else
        print_error "后端构建脚本退出码 0，但 $backend_bin 不是本次产出的 ⇒ 判后端打包失败"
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
    
    # 检查后端是否已打包（目录名与文件名都从上面那一格读，不在这里再拼一遍字面量）
    if [ ! -d "$BACKEND_DIST" ]; then
        print_error "后端未打包，请先执行后端打包"
        exit 1
    fi
    
    # 打包 Electron
    local out_dir
    out_dir="$(electron_output_dir)"
    print_info "执行 Electron 打包（产物目录: ${out_dir}）"
    pnpm run build:electron
    
    cd "$PROJECT_ROOT"
    
    # 成功判定 = **本次跑产出了安装包**。上一版判的是"输出目录存在"——目录被历次残留
    # 撑着，恒真；而 electron-builder 退出码 0 也不保证配置声明的 target 真落了文件
    # （dmg 在 target 里躺了 11 个月、盘上 0 个实测产物，就是这么没人喊地过去的）。
    ELECTRON_ARTIFACTS=()
    local fresh_line
    while IFS= read -r fresh_line; do
        [ -n "$fresh_line" ] && ELECTRON_ARTIFACTS+=("$fresh_line")
    done < <(find_fresh_installers "$out_dir")

    if [ ${#ELECTRON_ARTIFACTS[@]} -eq 0 ]; then
        print_error "electron-builder 退出码 0，但 $out_dir 里没有本次产出的安装包 ⇒ 判本次打包失败"
        exit 1
    fi
    print_success "Electron 打包完成（本次产出 ${#ELECTRON_ARTIFACTS[@]} 个安装包）"
}

# 显示打包结果。口径与判定同源：这里念的**只有本次产出**的安装包
# （ELECTRON_ARTIFACTS 由 build_electron 用 build_stamp 筛出来），
# 不再对输出目录做按扩展名分支的无条件 glob——那五段 `ls …/*.dmg|zip|exe|AppImage|deb`
# 把 10-15 的陈旧残留也报成"打包结果"，而 .AppImage/.deb 两段在 096103de6
# 撤掉 Linux 之后连配置里的产地都没有，属于"机制名替没人走的通路背书"，整段删。
show_results() {
    print_step "打包结果"
    
    echo ""
    print_success "所有打包步骤已完成！"
    echo ""
    
    # 显示后端文件（同样只报本次产出的——判定在 build_backend，这里只做展示）
    if [ -f "$BACKEND_DIST/$BACKEND_BINARY_NAME" ]; then
        local backend_size=$(du -sh "$BACKEND_DIST/$BACKEND_BINARY_NAME" | cut -f1)
        echo "📦 后端可执行文件:"
        echo "   路径: backend/dist/novelai-backend/$BACKEND_BINARY_NAME"
        echo "   大小: $backend_size"
        echo ""
    fi
    
    echo "📱 本次产出的安装包（版本 $(package_version)，产地 frontend-electron/package.json 的 version 字段）:"
    local file
    for file in "${ELECTRON_ARTIFACTS[@]}"; do
        local size=$(du -sh "$file" | cut -f1)
        echo "   ✅ $(basename "$file") ($size)"
    done
    
    echo ""
    print_info "安装包位置: $(electron_output_dir)/"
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

