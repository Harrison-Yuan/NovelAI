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

# 架构走同一条律。⚠️ 这里归一成的那个词**不是**给日志看的：它写进 `SIGNING.json` 的 `arch`，
# 而 Release 正文按 (平台, 架构) 两键去挑 mac 那两份读数（两个架构是两台 runner 各交的）。
# 所以口径必须与产物文件名里 `${arch}` 那一个一致：`arm64` / `x64`（electron-builder 的叫法），
# 而不是 `uname -m` 在四台机器上给的四个名字（arm64 / aarch64 / x86_64 / AMD64）。
# 认不出来的架构**宁可红**：那意味着 runner 换了，而正文会静默地少一行 mac。
host_arch_from() {  # host_arch_from <`uname -m` 的原话> → arm64 | x64（认不出来返回 1）
    case "$1" in
        arm64|aarch64)      echo "arm64" ;;
        x86_64|amd64|AMD64) echo "x64" ;;
        *)                  return 1 ;;
    esac
}
host_uname_m="$(uname -m)"
if ! HOST_ARCH="$(host_arch_from "$host_uname_m")"; then
    print_error "认不出这台的 CPU 架构：\`uname -m\` 念回来是「${host_uname_m}」。"
    print_error "  交付证据要写 arm64 或 x64（与产物文件名里 \${arch} 同一个口径）。"
    print_error "  在这里补一个默认值的症状：Release 正文里那一行架构的签名状态变成「读不到」，"
    print_error "  而读的人以为是通路坏了，其实只是这个名字没被认得。"
    exit 1
fi
export HOST_ARCH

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
# 报告认哪些扩展名**不再手抄**（v6.3）：它的产地是 package.json 的 `build.<这一台机器>.target`。
# 原先这里写死 `INSTALLER_SUFFIXES=("zip" "exe")`，那有两个病：
#   · mac 加了 `dmg` 之后，"射程"要有人记得手工补一项 —— 忘了就是"产物在盘上而报告说没有"；
#   · 手抄的列表**表达不了数量**：`win.target` 是 nsis + portable 两个目标、两个 `.exe`，
#     一个 `("exe")` 的射程里躺 1 个还是 2 个文件，它都念"有 exe，过"。
# ⇒ 改成"按 target 算出期望清单，再拿本次产出的**去重文件名**对账"：少一个就红。
# 这一条顺带把"两个 target 共用同一个 artifactName 模板、后写的覆盖前写的"那个未知
# 变成可观察——本机是 mac，产不出 Windows 的两个包，所以不猜 electron-builder 的取名优先级，
# 直接在配置里给每个 target 一个自己的模板，再用这里数一遍。封条在 P 组。
EXPECTED_TARGETS=()      # 本轮声明的打包目标（nsis / portable / zip / dmg …）
EXPECTED_SUFFIXES=()     # 由 target 算出的扩展名，与上面同序、允许重复

# target → 产物扩展名。读不懂的形状**宁可崩**：静默少一项等于静默少一个产物在射程里。
target_suffix() {
    case "$1" in
        nsis|portable|squirrel|appx|msi|nsis-web) echo "exe" ;;
        zip)   echo "zip" ;;
        dmg)   echo "dmg" ;;
        AppImage|deb|rpm) echo "$1" ;;
        *)     print_error "不认识这个打包目标：$1——它的产物扩展名没有产地，不许猜"; exit 1 ;;
    esac
}

load_expected_artifacts() {
    local key
    case "$HOST_OS" in
        windows) key="win" ;;
        macos)   key="mac" ;;
        linux)   key="linux" ;;
        *)       print_error "这台机器的平台（${HOST_OS}）在 package.json 里没有对应的 target 产地"; exit 1 ;;
    esac
    local raw
    raw="$(cd "$PROJECT_ROOT/frontend-electron" && node -e '
        const t = require("./package.json").build[process.argv[1]]?.target;
        if (!Array.isArray(t) || t.length === 0) {
            process.stderr.write("读不出 build." + process.argv[1] + ".target\n");
            process.exit(1);
        }
        process.stdout.write(t.join("\n"));
    ' "$key")"
    if [ -z "$raw" ]; then
        print_error "读不出 frontend-electron/package.json 的 build.${key}.target ⇒ 报告没有期望值，宁可红"
        exit 1
    fi
    local t
    while IFS= read -r t; do
        [ -n "$t" ] || continue
        EXPECTED_TARGETS+=("$t")
        EXPECTED_SUFFIXES+=("$(target_suffix "$t")")
    done <<< "$raw"
}

build_stamp="$(mktemp)"
trap 'rm -f "$build_stamp"' EXIT
load_expected_artifacts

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
    for suffix in "${EXPECTED_SUFFIXES[@]}"; do
        if [ ${#name_expr[@]} -gt 0 ]; then
            name_expr+=("-o")
        fi
        name_expr+=("-name" "*.${suffix}")
    done
    if [ ${#name_expr[@]} -eq 0 ]; then
        print_error "报告射程为空（这台机器一个打包目标都没算出来）——宁可红，不可静默地什么都不报"
        exit 1
    fi
    find "$out_dir" -maxdepth 1 -type f \( "${name_expr[@]}" \) -newer "$build_stamp" 2>/dev/null
}

# 本次产出与声明目标对账：两件事各自判，缺一半都拦不住真事故。
#   · **数量**：本次产出的**不同文件名**个数必须等于 target 个数。
#     （nsis 与 portable 都是 .exe ⇒ 只看"有没有 exe"永远绿；两个 target 落到同一个名字上
#      就是这里塌成 1 个而红——念的是"少了一个包"，不是"我猜 electron-builder 错了"。）
#   · **每种扩展名**：每个 target 期望的那一种后缀，至少要有一个本次产物命中。
#     （target 是 zip+dmg 而只出 dmg ⇒ 数量是 2、命中也过，但 zip 那条交付没了。）
reconcile_artifacts() {
    local -a fresh=("$@")
    local want="${#EXPECTED_TARGETS[@]}"
    local got="${#fresh[@]}"

    if [ "$got" -ne "$want" ]; then
        print_error "声明了 ${want} 个打包目标（${EXPECTED_TARGETS[*]} → ${EXPECTED_SUFFIXES[*]}），本次只产出 ${got} 个文件"
        print_error "  最可能的形状：两个 target 用了同一个 artifactName 模板，后写的把前写的覆盖了"
        print_error "  修法是给每个 target 一个自己的模板（见 package.json 的 build.nsis/build.portable），不是把 target 删到一个"
        printf '  本次产出:\n'
        printf '    %s\n' "${fresh[@]}"
        exit 1
    fi

    local suffix hits
    for suffix in "${EXPECTED_SUFFIXES[@]}"; do
        hits=0
        local f
        for f in "${fresh[@]}"; do
            case "$f" in *".${suffix}") hits=$((hits + 1)) ;; esac
        done
        if [ "$hits" -eq 0 ]; then
            print_error "target 声明了要产出 .${suffix}，本次一个都没有（射程里有它才算数）"
            exit 1
        fi
    done
    print_success "产物与声明的 target 对账通过（${want} 个目标：${EXPECTED_TARGETS[*]}）"

    # 对账过了，才把这份名单**落盘**。CI 收产物时读的就是它，而不是自己再 glob 一遍扩展名：
    # glob 一份目录会把历次残留也收进去（这台机器上 `clean_build` 不清 dist-electron，
    # 上一次打包的 zip 还躺在旁边），而"报告说产出了 2 个、CI 上传了 5 个"这种漂移
    # 恰恰是"两个家"在产物清单上的形状。**判过的那一份**与**交出去的那一份必须是同一份**。
    local out_dir listing
    out_dir="$(electron_output_dir)"
    listing="$out_dir/ARTIFACTS.txt"
    : > "$listing"
    for f in "${fresh[@]}"; do
        basename "$f" >> "$listing"
    done
    print_info "本次产物清单: $(basename "$listing")（$(wc -l < "$listing" | tr -d ' ') 行，只有对账过的这些）"
}

# ─────────────────────────────────────────────────────────────
# 交付证据（v6.3）：把"这一发到底签没签"写成**读数**，不写成人的记忆
#
# 为什么这一格必须存在：`extraResources` 把整个 PyInstaller 目录塞进包里
# （`package.json` 的 build.extraResources），而 electron-builder 只签它自己认识的那些
# 文件——`novelai-backend.exe` 躺在包里，它**不会**替我们签。后果不是"提示不友好"：
# · Windows：一个未签名的 exe 在包里，SmartScreen 与 Defender 报得最狠的就是这个形状；
# · macOS：Apple 公证要求**包内每一个二进制**都签名，漏一个就整包公证失败。
# 所以这里显式处理它，并且立两条规矩：
# ① **证书配了就必须签成**——工具找不到、签失败一律红。"配了证书却静默不签"是假成功，
#    比没证书贵得多（前者会让人以为已经签了）。
# ② 没有证书时**不许把沉默当通过**：把状态写进 `dist-electron/SIGNING.json`，
#    CI 的 release 正文由这份文件决定措辞，而不是由某个人记得去改一句话。
# ─────────────────────────────────────────────────────────────
SIGNING_VERDICT=""
#: 固定自签名那两个读数（`scripts/mac-selfsign-cert.sh` 建的本机身份）。
#: 它们写进 SIGNING.json：判"还是不是同一个身份"只能看指纹，不能看"签没签"那个词。
SIGNING_IDENTITY=""
SIGNING_FINGERPRINT=""

# 本机固定自签名：有就自动用上（产地 scripts/mac-selfsign-cert.sh）。
#
# 为什么要有这一格：不签名（ad-hoc）时 macOS 把「用户授权过的权限」记在**每次都变**的身份上
# ⇒ 每更新一次，用户就得把麦克风 / 屏幕录制 / 辅助功能重点一遍。固定自签名让
# designated requirement 跨版本不变（`certificate root = H"…"`），更新后不用再授权。
# ⚠️ 它**不等于**免 Gatekeeper：证书不是 Apple 签的，第一次打开仍要右键「打开」——
#    这句必须出现在对外文案里，别让"已签名"变成一句安慰。
# ⚠️ 外面配了真证书（CSC_LINK）就以外面为准：这一格只是**缺省值**，不是第二套口径。
use_local_selfsign_if_present() {
    [ "$HOST_OS" = "macos" ] || return 0
    [ -z "${CSC_LINK:-}" ] || return 0
    [ -z "${CSC_NAME:-}" ] || return 0
    local dir="${HOME}/.novelai/signing"
    local p12="${dir}/novelai-release.p12"
    [ -f "$p12" ] && [ -f "${dir}/keychain-password" ] || return 0
    # ⚠️ 只给身份名，**不给 CSC_LINK**。两个原因，各有一条现跑读数：
    #   ① 那一发试过了：CSC_LINK 会让 electron-builder 自己建一个临时钥匙串再导入，
    #      而它那一步 `security set-key-partition-list` 在本机退出 1（整发红在签名前）；
    #   ② 没必要：`scripts/mac-selfsign-cert.sh` 已经把证书放进**一个搜索列表里的钥匙串**，
    #      electron-builder 的 `find-identity` 直接找得到 —— 一份证书只该有一个家。
    #   现跑（2026-12-11）：只给 CSC_NAME 时它念 `signing … identity=D56AD6F6…`，签成了。
    export CSC_NAME="NovelAI Release"
    SIGNING_IDENTITY="$CSC_NAME"
    SIGNING_FINGERPRINT="$(security find-certificate -c "$CSC_NAME" -Z \
        "${dir}/novelai-signing.keychain-db" 2>/dev/null | awk '/SHA-1 hash:/{print $3; exit}')"
    [ -n "$SIGNING_FINGERPRINT" ] || {
        print_error "本机自签名证书在，但读不到指纹 ⇒ 身份没有读数，不许当成签好了"
        exit 1
    }
    print_info "签名：本机固定自签名「${SIGNING_IDENTITY}」（指纹 ${SIGNING_FINGERPRINT}）"
    print_info "  更新后系统权限不用重新授权；但证书不是 Apple 签的 ⇒ 第一次打开仍要右键「打开」"
    # ⚠️ 调用方要给 electron-builder 加 `-c.mac.timestamp=none`（在 `build_electron` 里按
    # `SIGNING_IDENTITY` 判）。默认那面旗是 `codesign --timestamp`，它要找 **Apple 的时间戳
    # 服务**给每个文件签一次 —— 自签名没有 Apple 承认的链路，而它会把整包签名变成几百次
    # 网络往返（本机实测 10 分钟还没签完，只能停掉）。关掉它**不影响** DR（指纹）：
    # 权限延续看的是 designated requirement 里的证书根，不看时间戳。
    # ⚠️ 取值是 `none` 不是 `false`：osx-sign 把值原样拼成 `codesign --timestamp=<值>`，
    # `--timestamp=false` 是非法 codesign 语法（本机实测红：`Command failed: codesign … --timestamp=false`）。
}

sign_backend_binary() {
    local bin="$BACKEND_DIST/$BACKEND_BINARY_NAME"
    local cert=""
    local notes=""

    case "$HOST_OS" in
        windows)
            cert="${WIN_CSC_LINK:-${CSC_LINK:-}}"
            if [ -z "$cert" ]; then
                SIGNING_VERDICT="unsigned"
                print_warning "没有配置代码签名证书 ⇒ 后端可执行文件**未签名**（Windows 会撞 SmartScreen）"
                notes="cert not configured"
            else
                # pwsh 的 Set-AuthenticodeSignature 是每台 Windows 都带的正道，
                # 不去猜 signtool.exe 装在哪个 SDK 版本里（那种猜测的失败方式是"找不到工具"，
                # 而它看起来像 CI 配错了）。
                # ⚠️ 只 `exit 0` 不算签成：这个 cmdlet 会**返回一个状态**，
                # `NotSigned` / `HashMismatch` 都照样返回、照样不抛错。所以要读那个状态。
                # ⚠️ 证书路径必须是**本地文件路径**（electron-builder 的 CSC_LINK 还能写 URL，
                # 我们这里不实现那一格：多一种形状就多一处今天验不了的分支）。
                if CSC_PFX_PATH="$cert" TARGET_BIN="$bin" CSC_KEY_PASSWORD="${CSC_KEY_PASSWORD:-}" \
                   pwsh -NoProfile -Command '
                        $ErrorActionPreference = "Stop"
                        $pfx  = [IO.Path]::GetFullPath($env:CSC_PFX_PATH)
                        $pass = ConvertTo-SecureString $env:CSC_KEY_PASSWORD -AsPlainText -Force
                        $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($pfx, $pass)
                        $r = Set-AuthenticodeSignature -FilePath $env:TARGET_BIN -Certificate $cert
                        if ($r.Status -ne "Valid") { throw "签名后状态不是 Valid: " + $r.Status }
                        $v = Get-AuthenticodeSignature $env:TARGET_BIN
                        if ($v.Status -ne "Valid") { throw "复读签名状态不是 Valid: " + $v.Status }
                   ' >/dev/null 2>&1; then
                    SIGNING_VERDICT="signed"
                    print_success "后端可执行文件已签名并复读为 Valid（${BACKEND_BINARY_NAME}）"
                else
                    print_error "配了证书却没能签上：后端二进制 ${bin} 不许带着未签名出厂"
                    print_error "  （证书路径/密码/pfx 导入/签后状态不是 Valid 都会走到这里；不要改成'跳过'）"
                    exit 1
                fi
            fi
            ;;
        macos)
            cert="${CSC_LINK:-}"
            # 本机固定自签名不走 CSC_LINK：证书已经在搜索列表里的钥匙串里（见
            # `use_local_selfsign_if_present` 那两条现跑理由）。所以"有没有证书"在 mac 上
            # 要认**两个**产地，否则它会把已签的那一发念成"没证书"。
            if [ -z "$cert" ] && [ -n "$SIGNING_IDENTITY" ]; then
                cert="keychain:${SIGNING_IDENTITY}"
            fi
            if [ -z "$cert" ]; then
                SIGNING_VERDICT="unsigned"
                print_warning "没有配置 Developer ID 证书 ⇒ 包内二进制未签名，而**Apple 公证会整包拒**"
                notes="cert not configured"
            else
                if [ -z "${CSC_NAME:-}" ]; then
                    print_error "mac 侧签名要三样：CSC_LINK、CSC_KEY_PASSWORD、**CSC_NAME**（身份名）。"
                    print_error "  少了 CSC_NAME 就只能签出 adhoc 那种'看起来签了'的包——不许。"
                    exit 1
                fi
                # 自签名没有 Apple 承认的链路：`--timestamp` 会去逐个文件找 Apple 时间戳服务，
                # 整包能挂十分钟（本机实测）。它不影响 DR 指纹，所以自签名时关掉。
                local ts_flag="--timestamp"
                [ -z "$SIGNING_IDENTITY" ] || ts_flag=""
                codesign --force --options runtime $ts_flag --sign "$CSC_NAME" "$bin" >/dev/null
                codesign --verify --strict "$bin" >/dev/null
                SIGNING_VERDICT="signed"
                # 自签名与 Developer ID 在**对外措辞**上不是一回事（前者过不了 Gatekeeper），
                # 所以 note 里必须写明是哪一个 —— 只留一句「signed」等于让读者自己猜。
                [ -z "$SIGNING_IDENTITY" ] || notes="self-signed (not Apple Developer ID): ${SIGNING_IDENTITY}"
                print_success "后端可执行文件已签名并通过 codesign --verify"
            fi
            ;;
        *)
            SIGNING_VERDICT="unsigned"
            notes="no signing path for ${HOST_OS}"
            ;;
    esac

    # 写读数。格式是 JSON，消费方是 CI 的 release 正文（不许它自己再猜一遍）。
    local out_dir
    out_dir="$(electron_output_dir)"
    mkdir -p "$out_dir"
    {
        printf '{\n'
        printf '  "platform": "%s",\n' "$HOST_OS"
        printf '  "arch": "%s",\n' "$HOST_ARCH"
        printf '  "backend_binary": "%s",\n' "$BACKEND_BINARY_NAME"
        printf '  "backend_signing": "%s",\n' "$SIGNING_VERDICT"
        # 签名身份与指纹只在真签了的时候才有：判"还是不是同一个身份"看指纹，
        # 因为「签没签」那个词在两个不同的自签名之间是同一句话（跨版本会悄悄变身份）。
        if [ -n "$SIGNING_IDENTITY" ]; then
            printf '  "codesign_identity": "%s",\n' "$SIGNING_IDENTITY"
            printf '  "codesign_fingerprint": "%s",\n' "$SIGNING_FINGERPRINT"
        fi
        printf '  "note": "%s"\n' "${notes:-}"
        printf '}\n'
    } > "$out_dir/SIGNING.json"
    print_info "交付证据已写: backend/dist 之外的读者请看 frontend-electron/$(basename "$out_dir")/SIGNING.json"
}

# ─────────────────────────────────────────────────────────────
# BEGIN 签名环境归一（产地是 v1.0.6 那一发的 macOS 红）
#
# 那一步念回来的是：
#   • empty password will be used for code signing  reason=CSC_KEY_PASSWORD is not defined
#   ⨯ /Users/runner/work/…/frontend-electron not a file
# 病不在证书，在**"未配"的两种说法**：Actions 在 secret 没配时给步骤的是**空串**（不是"没有这个
# 变量"），而 electron-builder 判"有没有证书"用的是 `!= null` ⇒ 空串在它眼里就是"给了一份证书文件"，
# 路径解析下来落到**当前目录**，于是红成"那个目录不是文件"。
# 本脚本自己判的是 `-z`（空 = 未配，见上面 `sign_backend_binary`）——同一件事两处口径不同，
# 而只有真 runner 能照出第二种口径。Windows 那半边今天念回的是 `cscInfo=null`，出处是库里多判的
# 那半句（`windowsSignToolManager.js`：`cscLink == null || cscLink === ""`），而 mac 那道闸
# （`macPackager.js`）只有 `cscLink == null` ⇒ **同一个库在两个平台上口径也不同**，
# 所以这个坑只在 mac 上咬人：一个平台的行为不能替另一个平台作证。
# ⚠️ 关掉自动发现必须给**字符串 `false`**：库里判的是 `process.env.CSC_IDENTITY_AUTO_DISCOVERY !== "false"`
# （`flags.js`），写 `0` / `no` 都不算关。
#
# ⇒ 调用 electron-builder 之前，把"空串"归一成"这个变量不存在"。
# 名字清单**只有一个产地**：下面这个数组。`test_windows_delivery.py` 里那条封条会拿
# release.yml 真正映射进去的签名变量名来跟它对账（漏一个名字 = 下一发又红在同一个形状上）。
SIGNING_ENV_NAMES=(CSC_LINK CSC_KEY_PASSWORD CSC_NAME WIN_CSC_LINK
                   APPLE_ID APPLE_TEAM_ID APPLE_APP_SPECIFIC_PASSWORD)

normalize_signing_env() {
    local name emptied=""
    for name in "${SIGNING_ENV_NAMES[@]}"; do
        if [ -z "${!name:-}" ]; then
            if [ -n "${!name+set}" ]; then emptied="${emptied} ${name}"; fi
            unset "$name"
        fi
    done
    if [ -n "$emptied" ]; then
        print_info "签名环境归一：这些变量是**空串**，按未配处理（unset）：${emptied# }"
    fi
    # 没有证书就**关掉自动发现**：mac runner 上 `security find-identity` 可能翻出机器自带的身份，
    # 于是那一发签了某个与我们无关的证书而没人知道。要么明确签，要么明确不签，不许"顺手签一下"。
    if [ -z "${CSC_LINK:-}" ] && [ -z "${WIN_CSC_LINK:-}" ]; then
        export CSC_IDENTITY_AUTO_DISCOVERY=false
        print_info "没配证书 ⇒ CSC_IDENTITY_AUTO_DISCOVERY=false（明确未签名，交付证据写 unsigned）"
    fi
}
# END 签名环境归一
# ─────────────────────────────────────────────────────────────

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

    # 签包里那个后端二进制（在 electron-builder 把它塞进包**之前**）。
    # 顺序是有讲究的：装完之后再去改包里的文件，等于绕过 electron-builder 自己的校验与签名。
    sign_backend_binary
    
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
    # 先把上一次的清单清空：本机 `clean_build` 不清这个目录，历次的安装包与历次的清单都在。
    # 清单由 `reconcile_artifacts` 在对账**通过之后**重写；所以中途任何一步崩了，
    # 留在盘上的是一份**空清单**——CI 读到空清单会红。若不清，它读到的是上一次的名单，
    # 于是"这一发发出去的是哪几个文件"变成了一个没人核对过的答案。
    mkdir -p "$out_dir"
    : > "${out_dir}/ARTIFACTS.txt"
    print_info "执行 Electron 打包（产物目录: ${out_dir}）"
    # ⚠️ `--publish` 必须**显式给**，不许吃 electron-builder 的默认值。
    # 本机实跑（2026-11-16）打的脸要按因果记清楚：这个 agent 的 shell 里 `CI=true`
    # （实测 `echo $CI` 就是这么念的），而 electron-builder 的默认 `onTagOrDraft` 在
    # "CI 已检测到"时就会走发布这条路 ⇒ 那次跑死在 `GH_TOKEN is not set`
    # （栈顶 `artifactCreatedWithoutExplicitPublishConfig`），**包全打出来了却拿不到**。
    # 作者自己开的终端大概没有 CI，所以这件事在**本机**不一定复现；但它在
    # GitHub Actions 上**一定成立**（那里 CI 恒为 true），包括 `workflow_dispatch`
    # 那一次"我就看看红不红"的点击——那等于把一次验证说成一次对外发布。
    # ⇒ 两边都不许吃默认值。
    # 2026-11-25 换介质之后，`never` 从"本机的默认"变成**唯一合法的取值**：
    # `build.publish` 指的是一个 generic 下载源，electron-builder 对它的做法是
    # **生成 `latest*.yml` 而不上传**（`app-builder-lib/out/publish/PublishManager.js`
    # 的 `scheduleUpload` 对 provider generic 直接 return）。
    # 所以这个变量今天已经**不决定任何东西会不会被传到对外**（传由 scripts/ci-r2-publish.mjs 负责，
    # 见 release.yml 文件头第 ③④ 条），它剩下的作用只是别让人误以为这一步会对外写东西。
    # 索引本身**照写不误**：那段判的是产物自己的 `isWriteUpdateInfo`，不是 publish 模式
    # （实测读自 25.1.8；万一读错，红落在 ci-collect-artifacts.sh 那句"tag 触发却没有 latest*.yml"）。
    local publish_mode="${ELECTRON_BUILDER_PUBLISH:-never}"
    print_info "publish: ${publish_mode}（产地 ELECTRON_BUILDER_PUBLISH，默认 never；换介质后没有别的取值合法）"
    # ⚠️ 必须在**调用 electron-builder 之前**做，晚一步就没有意义（v1.0.6 的 mac 就是红在这之前）
    use_local_selfsign_if_present
    normalize_signing_env
    # 更新索引**按架构分**（2026-12-11）：`latest-<arch>-mac.yml`，不再要两台机器合并一份。
    # 公式是实测对齐过的，不是猜的：
    #   · electron-builder：`app-builder-lib/out/publish/updateInfoBuilder.js` 的
    #     `getUpdateInfoFileName` = `${channel}-${platform}${archPrefix}.yml`，而 archPrefix
    #     **只对 linux 生效** ⇒ mac 得到 `${channel}-mac.yml`；
    #   · electron-updater：`providers/Provider.js` 的 `getCustomChannelName` = `${channel}-mac`。
    # ⇒ 两边同一个公式。本机 x64 现跑产出 `latest-x64-mac.yml`、`app-update.yml` 里
    # `channel: latest-x64`，装出来的客户端就会去取同名文件 —— 两个架构各发各的，谁也不覆盖谁。
    # ⚠️ 换名字会让**老安装包**（channel 是默认的 `latest`）从此找不到索引 ⇒ 收不到更新。
    #    今天成立的前提是：下载源上一次都没发成功过（四个对象全 404），没有在野的老客户端。
    #    将来若已经有在野版本，改这一格要同时留一份 `latest-mac.yml` 做过渡。
    local update_channel="${ELECTRON_UPDATE_CHANNEL:-latest-${HOST_ARCH}}"
    print_info "更新索引：${update_channel}-<平台>.yml（按架构分；updater 取 ${update_channel}-mac.yml）"
    # ⚠️ 中间**不许加 `--`**：实测 `pnpm run x -- --publish never` 会把那个 `--` 原样
    # 传给子进程（`GOT: ["--","--publish","never"]`），electron-builder 收到的是带分隔符的参数；
    # pnpm 本身就会把脚本名之后的参数转过去（`GOT: ["--publish","never"]`）。
    # ⚠️ 这里调的是 `pack` 而不是 `build:electron`：前端在上面「步骤 2」已经构建并验过
    # `dist/index.html`，而 `build:electron` = `npm run build && electron-builder` 会把同一次
    # tsc + vite 再跑一遍（实测 40–47 秒纯重复）。`pack` 是 electron-builder 的唯一入口，
    # 人手动跑 `build:electron` 时仍是"构建 + 打包"的完整形状。
    pnpm run pack --publish "${publish_mode}" "-c.publish.channel=${update_channel}" \
        ${SIGNING_IDENTITY:+-c.mac.timestamp=none}
    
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
    reconcile_artifacts "${ELECTRON_ARTIFACTS[@]}"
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

