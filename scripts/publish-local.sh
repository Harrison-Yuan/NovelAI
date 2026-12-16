#!/bin/bash
# 本机发布（2026-12-04 定形）：**本机是什么环境，就交什么架构的产物**，打完自动传 R2。
#
# 为什么要有这一支，而不是用 .github/workflows/release.yml 那四台 runner：
#   · 后端是 PyInstaller 在**本机**产的，不能交叉编译（workflow 注释① 那条律，v6.3 立的）。
#   · 2026-12-04 定形：这一发**不签名**（未配证书 = 内测态），也不等四平台——
#     先把"官网下得到 + 桌面端更得到"这一条最短的链跑通一次（它至今**一次都没通过**：
#     2026-12-04 匿名读 dl.cosvast.cn/novel 的 manifest.json / latest.yml / latest-mac.yml /
#     latest-linux.yml **四个全 404**）。
#
# ⚠️ 甲：本机是 `build.publish.url` 那个前缀**今天唯一的写者**。CI 的 `delivery` 那一格已经
#   挂到 `vars.CI_R2_WRITER == 'on'` 上（默认关）——否则两条通路各写一份 `latest-mac.yml`
#   到同一个地址，后落的那份覆盖前一份，而用户看见的是"有更新，下载 404"。
#   切回乙（CI 当写者）只需要设那个 var，不需要改代码。
#
# 为什么默认**不往外发**（与 scripts/mirror_to_github.sh 同一条律）：把一个包交给对外地址是
#   不可逆动作，必须显式批准；而"只核对不真发"这一半是判据的家（test_windows_delivery.py S 组
#   跑的就是这一半——它必须能在没装 aws、没配凭据的机器上跑完）。
#
# 用法：
#   bash scripts/publish-local.sh              # 打 + 收 + 核 + 生成清单，一个字节都不发
#   bash scripts/publish-local.sh --push       # 再真传 R2（要下面那四项凭据）+ 匿名回读
# 需要的 env（只有 --push 才要）：
#   R2_BUCKET、AWS_ACCESS_KEY_ID、AWS_SECRET_ACCESS_KEY、AWS_ENDPOINT_URL
#   —— 名字与 release.yml 里映射的是**同一批**，别再起第二套命名。
#
# ⚠️ 这一条**跑不完 agent 的终端**（2026-12-04 三次现跑同一处红，凭据见 ARCHITECTURE.md N74
#   的「同日续 2」）：electron-builder 往挂载卷根写东西时被判
#   `Not allow operate files: /Volumes/NovelAI …`，DMG 那一发死 ⇒ **整发失败 ⇒ `latest*.yml`
#   一个都不生成**（zip 反而是好的，178 MB 躺在那儿）。第 6 步那道「索引必须实到」第一次兑现
#   就是红在这里，而它拦的是"传上去一堆装得上、更不动的东西"——**别为此放松那道判据**。
#   它是环境事实不是代码事实，所以判据不写它，写在这里：
#   **要出可交付的一发，请在自己的终端跑这条命令**（凭据同理，agent 读不到你的 export）。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

DO_PUSH=0
for arg in "$@"; do
    case "$arg" in
        --push) DO_PUSH=1 ;;
        *) echo "❌ 不认识的参数：${arg}（用法见文件头）"; exit 2 ;;
    esac
done

# ── 1. 产地：号、产物目录、对外地址，一律从配置读，不在这里写第二遍 ──────
pkg_dir="$PROJECT_ROOT/frontend-electron"
version="$(cd "$pkg_dir" && node -e 'process.stdout.write(require("./package.json").version)')"
out_dir="$(cd "$pkg_dir" && node -e 'process.stdout.write(require("./package.json").build.directories.output)')"
feed="$(cd "$pkg_dir" && node -e 'process.stdout.write(require("./package.json").build.publish.url)')"
tag="v${version}"
stage="$PROJECT_ROOT/dist-publish"

echo "🖥  本机：$(uname -s) / $(uname -m)（架构判据不从这里取，见下面第 4 步）"
echo "📦 版本与 tag：${tag}（产地 frontend-electron/package.json 的 version）"
echo "🚚 对外地址：${feed}（产地 build.publish.url，同一格也烤在每个安装包的 app-update.yml 里）"

# ── 2. 陈旧残留必须先清（这条是本案最硬的一条，凭据在 N74）──────────────
# 2026-12-04 现跑：dist-electron 里躺着 2026-10-15 那套包，其中
#   `AINovel Editor-1.0.0-arm64-mac.zip` 里 主程序与 helper 的 Mach-O 是 **arm64**，
#   而 `Contents/Resources/backend/novelai-backend` 是 **x86_64** —— 一个"名字写 arm64、
#   后端是 x64"的包，而 electron-builder 当时退出码 0。
# build-electron.sh 的 clean_build **不清这个目录**（那脚本自己的注释就写着这句话），而
# ci-collect-artifacts.sh 只按 ARTIFACTS.txt 搬文件——所以残留本来不会被搬出去；
# 但**目录不清，人就会误信"盘上这些就是要发的东西"**，而其中一份是坏的。
if [ -d "$pkg_dir/$out_dir" ]; then
    stale="$(find "$pkg_dir/$out_dir" -maxdepth 1 -type f \( -name '*.zip' -o -name '*.dmg' -o -name '*.exe' -o -name '*.AppImage' -o -name '*.deb' -o -name 'latest*.yml' \) | wc -l | tr -d ' ')"
    if [ "$stale" != "0" ]; then
        echo "🧹 清掉 ${stale} 个历次残留（$(basename "$out_dir") 不被 clean_build 清，见 build-electron.sh 第 256 行那句）"
        find "$pkg_dir/$out_dir" -maxdepth 1 -type f \
            \( -name '*.zip' -o -name '*.dmg' -o -name '*.exe' -o -name '*.AppImage' -o -name '*.deb' \
               -o -name '*.blockmap' -o -name 'latest*.yml' -o -name 'ARTIFACTS.txt' \
               -o -name 'builder-debug.yml' -o -name 'SIGNING.json' \) -delete
        # 每架构一套的解包目录（`mac/`、`mac-arm64/`、`linux-unpacked/` …）也一并清：
        # 2026-12-04 现跑这台 1.8 GB 的 dist-electron 里，`mac-arm64/` 正是**跨架构那一发**留下的现场
        # ——本机是 x86_64 却躺着一套 arm64 解包目录，而它下面那个后端是 x64 的。
        # ⚠️ `SIGNING.json` 一起删不是顺手：它是**读数**，留着旧的那一份，下一次若有人在
        # 打包中途失败时跑交付，`ci-r2-publish.mjs` 会把上一发的签名读数当这一发的（时间维上的两个家）。
        find "$pkg_dir/$out_dir" -mindepth 1 -maxdepth 1 -type d \
            \( -name 'mac*' -o -name 'linux*' -o -name 'win*' -o -name 'unpacked*' \) -exec rm -rf {} +
    fi
fi
rm -rf "$stage"

# ── 3. 打包：只有一条命令，就是本机日常那一条（含发布门禁）──────────────
# 不在这里另拼一套 electron-builder 参数 = 两个家（CI 绿而本机打不出，或反过来）。
# build.mac.arch 没写 ⇒ electron-builder 默认只打**本机架构**，这正是本案要的：
# 一台机器只产自己那份，跨架构那一半（后端）根本产不出来，就别假装能产。
echo "▶️ 打包（scripts/build-electron.sh，与本机日常同一条）"
bash scripts/build-electron.sh

# ── 4. 交哪几个文件：产地是 ARTIFACTS.txt（对账过的那一份），不是 glob ──
echo "▶️ 收交付物（scripts/ci-collect-artifacts.sh 读 ARTIFACTS.txt）"
bash scripts/ci-collect-artifacts.sh "$stage"

# ── 5. 架构断言：把今天抓到的那个事故变成机器守着 ────────────────────────
# 判据射程 = 每个 mac zip 包里的**两件**东西：顶层主程序 + 后端可执行文件。
# 后端的名字从 SIGNING.json 的 backend_binary 取（那是产地，不在这里再写一遍 novelai-backend）。
# 架构的**期望值**同样从产物读数取（SIGNING.json 的 arch，由 build-electron.sh 按 uname -m
# 归一后写入）——不在这里复制一份 arm64/x86_64 的映射表，那是第二个家。
# ⚠️ dmg 不在射程里：读它的 Mach-O 要挂镜像（耗时、留挂载点、CI 上更脏）。
#    判 zip 是因为**自动更新只吃 zip**，而包内两件东西出自同一次产出。
#    别把这条注释读成"dmg 也验过了"。
arch_from_macho() {  # 前 8 字节 → arm64 | x64 | fat | unknown
    local hex
    hex="$(od -An -tx1 -N8 | tr -d ' \n')"
    case "$hex" in
        cffaedfe07000001) echo "x64" ;;
        cffaedfe0c000001) echo "arm64" ;;
        cafebabe* | feedfacf*) echo "fat" ;;   # universal：两个架构都在，不算错
        *) echo "unknown" ;;
    esac
}

# ⚠️ zip 的读取不走 `unzip`：Git for Windows 2.56（2026-11-30）起不再自带它，
#    Windows runner 上 `unzip` 直接 command not found（2026-12-15 打包门禁那一条红，
#    而它当时把"工具不在"念成了"包里没有后端"）。改用 Python 标准库 zipfile：
#    同一套写法 mac / Linux / Git Bash 都成立，不再把机器上有没有某个工具塞进架构判据。
_pick_zip_python() {  # 优先后端 venv（本仓唯一该拿来跑 Python 的解释器），隔离跑时退到 PATH 上的 python3 / python
    local py="" cand
    if [ -n "${PROJECT_ROOT:-}" ]; then
        case "$(uname -s)" in
            MINGW*|MSYS*|CYGWIN*) cand="$PROJECT_ROOT/backend/.venv/Scripts/python.exe" ;;
            *)                    cand="$PROJECT_ROOT/backend/.venv/bin/python" ;;
        esac
        if [ -x "$cand" ]; then
            py="$cand"
        fi
    fi
    if [ -z "$py" ]; then
        for cand in python3 python; do
            # 真跑一次 `import zipfile`：Windows 上 `python3` 可能是应用商店的假 stub，存在不等于能用
            if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import zipfile' >/dev/null 2>&1; then
                py="$cand"
                break
            fi
        done
    fi
    [ -n "$py" ] || return 1
    printf '%s' "$py"
}

_zip_list_entries() {  # _zip_list_entries <python> <zip>（用 buffer 写，钉死 LF，不走 Windows 文本换行）
    "$1" -c '
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zf:
    sys.stdout.buffer.write(b"\n".join(n.encode("utf-8") for n in zf.namelist()))
' "$2"
}

_zip_entry_head() {  # _zip_entry_head <python> <zip> <entry> → 该条目解压后的前 8 字节
    "$1" -c '
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zf:
    name = sys.stdin.buffer.readline().rstrip(b"\r\n").decode("utf-8")
    sys.stdout.buffer.write(zf.open(name).read(8))
' "$2" <<< "$3"
}

# 判一个 mac 包：顶层主程序 + 后端可执行文件的 Mach-O 架构。
# 红话写成一行一条（判据读的就是这些行），期望值由调用方给——**不从 uname 猜**，
# 那样判据与本机各认一次架构，正是本仓那条"两个家"的形状。
check_zip_arch() {  # check_zip_arch <zip> <期望架构> <后端可执行文件名>
    local zip="$1" want="$2" backend="$3" entry candidate got entries py
    if ! py="$(_pick_zip_python)"; then
        printf '   %s :: 没有可用的 Python（zipfile）⇒ 读不了包内 Mach-O（判不了，不是通过）\n' "$(basename "$zip")"
        return 0
    fi
    if ! entries="$(_zip_list_entries "$py" "$zip")"; then
        printf '   %s :: 读不了这个 zip ⇒ 判不了包内架构（不是通过）\n' "$(basename "$zip")"
        return 0
    fi
    while IFS= read -r entry; do
        [ -n "$entry" ] || continue
        case "$entry" in
            */Contents/MacOS/*) ;;
            *) continue ;;
        esac
        case "$entry" in
            */Frameworks/*) continue ;;
        esac
        got="$(_zip_entry_head "$py" "$zip" "$entry" | arch_from_macho)"
        if [ "$got" != "fat" ] && [ "$got" != "$want" ]; then
            printf '   %s :: %s → %s（读数说这台是 %s）\n' "$(basename "$zip")" "$entry" "$got" "$want"
        fi
    done <<< "$entries"
    [ -n "$backend" ] || return 0
    entry=""
    while IFS= read -r candidate; do
        case "$candidate" in
            *"/${backend}") entry="$candidate"; break ;;
        esac
    done <<< "$entries"
    if [ -z "$entry" ]; then
        printf '   %s :: 包里没有 %s（后端根本没进去，装得上也起不动）\n' "$(basename "$zip")" "$backend"
        return 0
    fi
    got="$(_zip_entry_head "$py" "$zip" "$entry" | arch_from_macho)"
    if [ "$got" != "fat" ] && [ "$got" != "$want" ]; then
        printf '   %s :: %s → %s（读数说这台是 %s）\n' "$(basename "$zip")" "$entry" "$got" "$want"
    fi
}

signing_json="$stage/SIGNING.json"
[ -f "$signing_json" ] || { echo "❌ ${signing_json} 不在 ⇒ 没有 (平台, 架构) 读数，无从断言"; exit 1; }
want_arch="$(node -e 'process.stdout.write(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).arch ?? "")' "$signing_json")"
backend_name="$(node -e 'process.stdout.write(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).backend_binary ?? "")' "$signing_json")"
[ -n "$want_arch" ] || { echo "❌ SIGNING.json 里没有 arch ⇒ 本机架构没有读数（产地是 build-electron.sh 的 host_arch_from）"; exit 1; }
echo "🔎 断言：包内每个 Mach-O 都必须等于产物读数说的那个架构（${want_arch}）"
violations=""
while IFS= read -r zip; do
    [ -n "$zip" ] || continue
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        violations="${violations}${line}"$'\n'
    done < <(check_zip_arch "$zip" "$want_arch" "$backend_name")
done < <(find "$stage" -maxdepth 1 -type f -name '*.zip')
if [ -n "$violations" ]; then
    echo "❌ 包内架构与这台机器不一致 ⇒ 一个字节都不往外发："
    printf '%s' "$violations"
    echo "   这正是 workflow 注释① 说的那族假成功（退出码 0、文件在、后端起不动）。"
    echo "   修法不是把包改名，是**只交本机这一族**；另一族要到对应机器上各发一发。"
    exit 1
fi
echo "✅ 架构断言通过（$(find "$stage" -maxdepth 1 -type f -name '*.zip' | wc -l | tr -d ' ') 个 zip，含后端）"

# ── 6. 索引必须实到（本机的判据，不借 CI 的 GITHUB_REF）──────────────────
# 收集脚本那句"tag 触发却没有 latest*.yml ⇒ 红"判的是 `GITHUB_REF`，本机没有那个变量。
# 而"桌面端能访问更新数据"这一条完全建立在索引上：没有它，包能下载、装旧版的人收不到通知。
if [ -z "$(find "$stage" -maxdepth 1 -type f -name 'latest*.yml' -print -quit)" ]; then
    echo "❌ ${stage} 里没有任何 latest*.yml ⇒ 自动更新是空话，不发。"
    echo "   索引出自 electron-builder（release.yml 注释④：它的生成不看 --publish）；"
    echo "   它不在，先查那一发 electron-builder 有没有真跑完，而不是来这里补一个假文件。"
    exit 1
fi
find "$stage" -maxdepth 1 -name 'latest*.yml' -exec echo "   🧾 {}" \;

# ── 7. 交给下载源：参数形状必须是**等号形式**（这一条是 bug，见 N74）──────
# ci-r2-publish.mjs 的 opt() 只认 `--name=value`：
#   const hit = argv.find((item) => item.startsWith(`${name}=`))
# 而 release.yml 那一格写的是空格形式 ⇒ `--dl`/`--out` 靠"默认值恰好等于那个相对名"侥幸命中，
# `--merged-mac` 则读成 null。2026-12-04 用夹具实测（同两份不同内容的 latest-mac.yml）：
#   空格形式 → ❌「latest-mac.yml 有 2 份而内容不一致」（合并结果根本没被用）
#   等号形式 → 过了那道门，红在下一道（夹具里没有包，符合预期）
# ⇒ 本机通路一律等号形式。别照抄 yml 里那种写法。
args=(--dl="$stage" --out="$stage/_out" --tag="$tag")
if [ "$DO_PUSH" -eq 1 ]; then
    command -v aws > /dev/null 2>&1 || {
        echo "❌ 本机没有 aws CLI（真传那一步需要它：ci-r2-publish.mjs 调 execFileSync('aws', …)）。"
        echo "   装一下：brew install awscli。凭据只在 env 里，不落盘、不进日志。"
        exit 1
    }
    missing=""
    for name in R2_BUCKET AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_ENDPOINT_URL; do
        [ -n "${!name:-}" ] || missing="${missing} ${name}"
    done
    if [ -n "$missing" ]; then
        echo "❌ --push 缺这些环境变量（名字与 release.yml 里映射的同一批）：${missing# }"
        exit 1
    fi
    args+=(--push)
    echo "▶️ --push：核对之后真传 ${feed}（未签名内测态，官网那页会照念 unsigned —— 那是真话，别改）"
else
    echo "👀 dry-run：照常核对与生成清单，一个字节都不往外发。要真传加 --push。"
fi
node scripts/ci-r2-publish.mjs "${args[@]}"

echo
echo "🔗 清单：$stage/_out/manifest.json（官网下载页读的就是 <${feed}/manifest.json>）"
echo "   事后核一眼（不带任何凭据的那一眼）："
echo "     curl -I ${feed}/manifest.json"
echo "     curl -s  ${feed}/$(basename "$(find "$stage" -maxdepth 1 -name 'latest*.yml' | head -1)")"
echo "   签名状态：$(node -e 'process.stdout.write(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).backend_signing)' "$signing_json")"
