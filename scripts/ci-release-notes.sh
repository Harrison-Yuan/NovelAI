#!/bin/bash
# Release 正文（v6.3）：措辞来自**产物读数**，不来自人的记忆
#
# 为什么单独一个脚本而不是塞在 yml 里：这段文字里每一个断言都得能指回一个产地——
#   · "签了/没签"读的是打包脚本写的 `SIGNING.json`（不是"我们配了 secrets 吧"）；
#   · "版本 1.0.0"读的是 package.json（tag 已经由 ci-preflight.sh 与它对过账）；
#   · "这一发对应源仓哪次 commit"读的是那颗镜像 commit 自己的说明（产地在 mirror_to_github.sh）；
#   · **文件名与校验和列的是这次真产出的那几个文件**（`find` 的结果），不是这里抄的一份清单。
# yml 里手拼同样这些话，就是给它们各配第二个产地；而"忘的那一处永远是被抄的那份"。
#
# ⚠️ 下载清单为什么不再写成一张表：上一版这里手抄了四行文件名，其中
# `AINovelEditor-${version}.zip` 那行**当天就是假的**——`mac.artifactName` 带 `${arch}`，
# 真名是 `AINovelEditor-1.0.0-arm64.zip`，而且这台 runner 只产 arm64、根本没有 x64 那一行。
# 名字有产地（package.json 的 artifactName 模板）之后，正文里再抄一遍必然漂开：
# 于是这一格改成"列真实存在的文件 + 用扩展名讲怎么挑"。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

DL_DIR="${DL_DIR:-dl}"
TAG="${TAG:-（本次未打 tag）}"
PKG="frontend-electron/package.json"

json_field() {  # json_field <文件> <顶层字段>
    # ⚠️ 这里不能用 `require(路径)`：Node 会把不以 `./` 开头的字符串当成**模块名**去
    # node_modules 里找，于是 `require("dl/SIGNING.json")` 抛"找不到模块"。
    # 用 fs 读就没这个歧义（相对路径按 cwd 解析，正是我们要的）。
    node -e '
        const fs = require("fs");
        const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
        if (j[process.argv[2]] === undefined) {
            process.stderr.write(process.argv[1] + " 里没有字段 " + process.argv[2] + "\n");
            process.exit(1);
        }
        process.stdout.write(String(j[process.argv[2]]));
    ' "$1" "$2"
}

version="$(json_field "$PKG" version)"
publish_owner="$(node -e '
  const fs = require("fs");
  const b = JSON.parse(fs.readFileSync(process.argv[1], "utf8")).build.publish;
  process.stdout.write(b.owner);' "$PKG")"
publish_repo="$(node -e '
  const fs = require("fs");
  const b = JSON.parse(fs.readFileSync(process.argv[1], "utf8")).build.publish;
  process.stdout.write(b.repo);' "$PKG")"

# ── 这次真产出的安装包 ────────────────────────────────────────
# 每台 runner 各自把包 + SIGNING.json 上传成 workflow 产物，这一格把它们取回来列一遍。
INSTALLERS=()
while IFS= read -r line; do
    [ -n "$line" ] && INSTALLERS+=("$line")
done < <(find "$DL_DIR" -type f \( -name '*.exe' -o -name '*.dmg' -o -name '*.zip' \
        -o -name '*.AppImage' -o -name '*.deb' \) 2>/dev/null | sort)
if [ "${#INSTALLERS[@]}" -eq 0 ]; then
    echo "::error::${DL_DIR} 里一个安装包都没有 ⇒ 正文将对着空清单写「下载这些文件」。"
    echo "::error::  两种可能：产物上传那一步没落到东西，或 download-artifact 的落点改了。"
    echo "::error::  都不许放过去：Release 页面是这里唯一对外说话的地方。"
    exit 1
fi

# ── 各平台各架构的签名读数 ────────────────────────────────────
# 缺文件不许被读成"签了"，也不许被读成"没签"——念成"读不到"，那是第三种真话，
# 而它指向的是通路坏了（这一格排在所有 build job 之后，正常情况下必然读得到）。
#
# ⚠️ 键是 **(平台, 架构) 两维**，不是只认平台。产地是 v1.0.7 之后并进主干的四平台通路：
# mac 现在是**两台 runner** 各交一份 `SIGNING.json`，而两份的 `platform` 都是 `macos`
# （`uname -s` 在 Intel 与 Apple 芯片上都念 Darwin）。只按平台挑有两个下场，一个比一个坏：
#   ① 撞上这个脚本自己那条"同一个键有两份 = 两个家"的判据 ⇒ 正文红（这是响的那一种，能接受）；
#   ② 有人为了让它不响而"取第一份"⇒ Intel 那一行念出来的是 Apple 芯片那台的签名状态。
#      那才是本仓最恨的形状：退出码 0、文件在、对外那句话是别人的读数。
# 曾经还走过第三条路：`needs.macos.outputs.signing` 那种 job 输出注入（见 yml 的 git 历史）。
# 矩阵 job 的输出**不是一个字符串**，把它喂进正文等于赌一个没人读过的平台行为 ⇒ 接线已撤，
# 正文只认 `dl/` 里的文件。判据：`test_the_release_notes_never_read_a_verdict_from_a_job_output`。
read_verdict() {  # read_verdict <平台> [架构]
    local cand hit=""
    while IFS= read -r cand; do
        [ -n "$cand" ] || continue
        if node -e '
            const fs = require("fs");
            const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
            // 不传架构 = 只按平台挑（windows / linux 今天各只有一个架构）。
            // 传了架构就必须对上，**而读数里没有 arch 字段就不算对上**：
            // 那意味着打包脚本换了而这份 SIGNING.json 还是旧的形状，正文不许猜它是哪一台。
            const wantArch = process.argv[3] === "" || String(j.arch ?? "") === process.argv[3];
            process.exit(j.platform === process.argv[2] && wantArch ? 0 : 1);
        ' "$cand" "$1" "${2:-}" 2>/dev/null; then
            if [ -n "$hit" ]; then
                echo "::error::$1${2:+ 的 ${2} 架构}有两份 SIGNING.json（${hit} 与 ${cand}）——两个家"
                exit 1
            fi
            hit="$cand"
        fi
    done < <(find "$DL_DIR" -name SIGNING.json 2>/dev/null)
    if [ -z "$hit" ]; then
        echo "读不到"
        return
    fi
    json_field "$hit" backend_signing
}

# ── 校验和：这台机器上真算得出来才算 ──────────────────────────
# `sha256sum` 是 GNU coreutils 的（runner 是 ubuntu ⇒ 有），macOS 上只有 `shasum -a 256`。
# 上一版把整条管道 `2>/dev/null || echo （本次没有可校验的安装包）`：
# **工具不存在**与**真的没有文件**念出来是同一句话，而那两件事的修法完全不同。
if command -v sha256sum >/dev/null 2>&1; then
    checksum_cmd=(sha256sum)
elif command -v shasum >/dev/null 2>&1; then
    checksum_cmd=(shasum -a 256)
else
    echo "::error::这台机器上既没有 sha256sum 也没有 shasum ⇒ 校验和算不出来，不许空着发出去"
    exit 1
fi

# ── 按平台/架构把**真产出**的文件分类（只在有那个文件时才渲染那一行）──────────
# 判据只用扩展名 + 架构：文件名里的平台字样是给人看的，不是产地；
# 万一 artifactName 改了，这里最多少一行，不会凭空写出一个不存在的文件名。
pick_file() {  # pick_file <glob> → 第一个命中的 basename（没有就输出空）
    local pattern="$1" f
    for f in "${INSTALLERS[@]}"; do
        case "$(basename "$f")" in
            ${pattern}) basename "$f"; return 0 ;;
        esac
    done
    return 0
}

win_setup="$(pick_file '*Setup*.exe')"
win_portable="$(pick_file '*Portable*.exe')"
mac_arm_dmg="$(pick_file '*-arm64.dmg')"
mac_x64_dmg="$(pick_file '*-x64.dmg')"
mac_arm_zip="$(pick_file '*-arm64.zip')"
mac_x64_zip="$(pick_file '*-x64.zip')"
linux_deb="$(pick_file '*.deb')"
linux_appimage="$(pick_file '*.AppImage')"

# ── 读数按"这一发真有没有那个架构的包"来念 ────────────────────
# ⚠️ 两个方向都不许静默：
#   · **有那个架构的包却没有读数** ⇒ 念「读不到」——那是第三种真话，指向通路坏了；
#   · **根本没有那个架构的包**（mac 只跑了一台 runner，或这一发还没上某个平台）⇒ **不念那一行**。
#     把"这台 runner 今天没跑"念成"读数丢了"，下一个人会去查一条并不存在的通路。
# 产地就是上面那几个 `pick_file`：它们读的是**真产出的文件名**，不是这里抄的一张平台清单——
# 所以 matrix 加一个架构、少一个架构，这里跟着真产物走，不需要有人记得来改文案。
windows_verdict="$(read_verdict windows)"
linux_verdict="$(read_verdict linux)"
mac_arm_verdict=""
mac_x64_verdict=""
if [ -n "$mac_arm_dmg" ] || [ -n "$mac_arm_zip" ]; then
    mac_arm_verdict="$(read_verdict macos arm64)"
fi
if [ -n "$mac_x64_dmg" ] || [ -n "$mac_x64_zip" ]; then
    mac_x64_verdict="$(read_verdict macos x64)"
fi

rows=()
[ -n "$win_setup" ] && rows+=("| Windows | \`${win_setup}\` | 双击安装，可自选安装目录 |")
[ -n "$win_portable" ] && rows+=("| Windows（不想安装 / 拷 U 盘） | \`${win_portable}\` | 便携版，双击即用 |")
[ -n "$mac_arm_dmg" ] && rows+=("| macOS · Apple 芯片（M1/M2/M3…） | \`${mac_arm_dmg}\` | 打开 dmg，把 app 拖进 Applications |")
[ -n "$mac_x64_dmg" ] && rows+=("| macOS · Intel | \`${mac_x64_dmg}\` | 同上 |")
[ -n "$linux_deb" ] && rows+=("| Linux · Debian/Ubuntu | \`${linux_deb}\` | \`sudo apt install ./${linux_deb}\` |")
[ -n "$linux_appimage" ] && rows+=("| Linux · 其他发行版 | \`${linux_appimage}\` | \`chmod +x\` 之后直接运行 |")

describe_artifact() {
    case "$(basename "$1")" in
        *Setup*.exe)    echo "Windows 安装版（推荐）" ;;
        *Portable*.exe) echo "Windows 便携版（不写注册表）" ;;
        *.exe)          echo "Windows 安装包" ;;
        *.dmg)          echo "macOS 手动安装（推荐）" ;;
        *.zip)          echo "macOS 自动更新包（**请不要手动下载**）" ;;
        *.AppImage)     echo "Linux 免安装版" ;;
        *.deb)          echo "Linux Debian/Ubuntu 安装包" ;;
        *)              echo "其他产物" ;;
    esac
}

{
    echo "# 神作（NovelAI）${TAG}"
    echo
    echo "神作（英文名 **NovelAI**）是桌面端写作工具。版本 **${version}**，由 GitHub Actions 在每台目标机器上**原生构建**"
    echo "（后端那份可执行文件是 PyInstaller 当场产出的，不能交叉编译——这就是为什么 Windows 的包"
    echo "必须由 Windows 机器产、macOS 的包必须由 macOS 机器产、Linux 的包必须由 Linux 机器产）。"
    echo
    echo "## 选哪个包"
    echo
    echo "**只需要下载一个文件。** 按你的机器选一行（文件名里的 \`arm64\`/\`x64\` 是芯片架构）："
    echo
    if [ "${#rows[@]}" -gt 0 ]; then
        echo "| 你的机器 | 下载这个 | 怎么装 |"
        echo "|---|---|---|"
        for row in "${rows[@]}"; do
            echo "$row"
        done
    else
        echo "（这一发没有可识别的安装包文件名——看下面的完整清单，别凭扩展名猜）"
    fi
    echo
    if [ -n "$mac_arm_zip" ] || [ -n "$mac_x64_zip" ]; then
        echo "> macOS 的 \`.zip\` 是**应用内自动更新**的载体，不是给人手装的：手动安装请用 \`.dmg\`。"
        echo
    fi
    echo "## 完整文件清单"
    echo
    echo "这次真产出的文件（名字里的版本号出自 \`package.json\` 的 \`version\`，括号里是大小）："
    echo
    for f in "${INSTALLERS[@]}"; do
        echo "- \`$(basename "$f")\`（$(du -h "$f" | cut -f1 | tr -d ' ')）—— $(describe_artifact "$f")"
    done
    echo
    echo "## 签名状态"
    echo
    echo "下面几行读的是构建过程产出的 \`SIGNING.json\`（打包时实测的读数），不是这里手写的保证："
    echo
    echo "- Windows 包内后端可执行文件：**${windows_verdict}**"
    # mac 的两行各自读自己那台的读数（两台 runner 各交一份，键里带着 arch）：
    # 只按平台挑会念成"两个架构同一个答案"，而那个答案属于先到那一台。
    if [ -n "$mac_arm_verdict" ]; then
        echo "- macOS（Apple 芯片 arm64）包内后端可执行文件：**${mac_arm_verdict}**"
    fi
    if [ -n "$mac_x64_verdict" ]; then
        echo "- macOS（Intel x64）包内后端可执行文件：**${mac_x64_verdict}**"
    fi
    # Linux 不进下面那段"内测包"警告：这条通路本来就没有 Linux 的签名渠道，
    # 把 unsigned 也算进警告，等于对一件根本不存在的事道歉，读的人会去查一个查不到的东西。
    echo "- Linux 包内后端可执行文件：**${linux_verdict}**（Linux 侧没有代码签名通路，unsigned 是常态）"
    # 警告的射程 = 真念出来的那几行里有没有"不是 signed"（含「读不到」——那是通路坏了，
    # 更要在这里喊出来，而不是让正文对着一个空警告段装作没事）。
    not_all_signed=""
    for verdict in "$windows_verdict" "$mac_arm_verdict" "$mac_x64_verdict"; do
        if [ -n "$verdict" ] && [ "$verdict" != "signed" ]; then
            not_all_signed=yes
        fi
    done
    if [ -n "$not_all_signed" ]; then
        echo
        echo "⚠️ **这一发没有代码签名证书。** 后果不是「提示不好看」："
        echo "  · Windows 会撞 SmartScreen「未知发布者」，要走「更多信息 → 仍要运行」；"
        echo "  · macOS 没过 Apple 公证，Gatekeeper 会**直接拦死**——拖进 Applications 也打不开，"
        echo "    要右键「打开」放行一次。"
        echo
        echo "所以：这是**内测包**。证书到位之后同一套流程会产出双击即装的版本，"
        echo "而那时这几行的措辞会由同一份读数自己改掉——不需要有人记得来改这段话。"
    else
        echo
        echo "✅ 上面每一行都签了名。macOS 侧的公证状态以「下载后首次打开不拦」为准。"
    fi
    echo
    echo "## 自动更新"
    echo
    echo "装好之后应用会自己检查这个仓的最新版本（\`latest.yml\` / \`latest-mac.yml\` / \`latest-linux.yml\` 与包同一次产出），"
    echo "有新版本时提示重启安装；更新会先等后端进程真的退出，再动盘上的文件。各平台走的是："
    echo
    echo "- **Windows**：\`Setup\` 版走 NSIS 安装包更新；\`Portable\` 版不参与自动更新。"
    echo "- **macOS**：自动更新读的是 \`.zip\`（这就是它必须出现在发布里的原因）；\`.dmg\` 只用于首次安装。"
    echo "- **Linux**：\`.AppImage\` 支持应用内更新；\`.deb\` 跟着发行版的包管理器手动升级。"
    echo
    echo "## 校验和（sha256）"
    echo
    echo "下载后可以自己核一遍：macOS/Linux 用 \`shasum -a 256 <文件>\`，Windows 用 \`Get-FileHash <文件> -Algorithm SHA256\`。"
    echo
    echo '```'
    # 只念文件名：`dl/windows-run/...` 那层目录是 CI 的落点，与用户手里的文件无关
    for f in "${INSTALLERS[@]}"; do
        printf '%s  %s\n' "$("${checksum_cmd[@]}" "$f" | cut -d' ' -f1)" "$(basename "$f")"
    done
    echo '```'
    echo
    echo "## 这一发是从哪棵树来的"
    echo
    echo "发布面：\`${publish_owner}/${publish_repo}\`（只放产物，没有源码也没有历史）。"
    echo "构建用的仓是源仓的单 commit 镜像，它自己的说明里写着源仓是哪一次 commit——原样贴在这里："
    echo
    echo '```'
    git log -1 --pretty=%B
    echo '```'
} > notes.md

echo "----- notes.md -----"
cat notes.md
