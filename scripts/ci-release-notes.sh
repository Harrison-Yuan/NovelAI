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

# ── 各平台的签名读数 ──────────────────────────────────────────
# 缺文件不许被读成"签了"，也不许被读成"没签"——念成"读不到"，那是第三种真话，
# 而它指向的是通路坏了（这一格排在所有 build job 之后，正常情况下必然读得到）。
read_verdict() {  # read_verdict <windows|macos|linux>
    local cand hit=""
    while IFS= read -r cand; do
        [ -n "$cand" ] || continue
        if node -e '
            const fs = require("fs");
            const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
            process.exit(j.platform === process.argv[2] ? 0 : 1);
        ' "$cand" "$1" 2>/dev/null; then
            if [ -n "$hit" ]; then
                echo "::error::$1 有两份 SIGNING.json（${hit} 与 ${cand}）——两个家"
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

windows_verdict="${WIN_SIGNING:-$(read_verdict windows)}"
macos_verdict="${MAC_SIGNING:-$(read_verdict macos)}"
linux_verdict="${LINUX_SIGNING:-$(read_verdict linux)}"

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

{
    echo "# AINovel Editor ${TAG}"
    echo
    echo "桌面端写作工具。版本 **${version}**，由 GitHub Actions 在每台目标机器上**原生构建**"
    echo "（后端那份可执行文件是 PyInstaller 当场产出的，不能交叉编译——这就是为什么 Windows 的包"
    echo "必须由 Windows 机器产、macOS 的包必须由 macOS 机器产、Linux 的包必须由 Linux 机器产）。"
    echo
    echo "## 下载哪一个"
    echo
    echo "- **Windows**：装到机器上选 \`*-Setup-*.exe\`（可以自己挑安装目录）；"
    echo "  不想装、拷进 U 盘直接跑的那种选 \`*-Portable-*.exe\`。"
    echo "- **macOS**：\`.dmg\` 与 \`*.zip\` 里是同一个 app，装法不同（dmg 拖进 Applications，"
    echo "  zip 解开就是）；文件名里的 \`arm64\`/\`x64\` 是芯片——Apple M 系列选 arm64，Intel 选 x64。"
    echo "- **Linux**：\`.AppImage\` 免安装（\`chmod +x\` 之后直接运行）；"
    echo "  \`.deb\` 给 Debian/Ubuntu 一类发行版用系统包管理器装。"
    echo
    echo "这次真产出的文件（名字里的版本号出自 \`package.json\` 的 \`version\`）："
    echo
    for f in "${INSTALLERS[@]}"; do
        echo "- \`$(basename "$f")\`（$(du -h "$f" | cut -f1 | tr -d ' ')）"
    done
    echo
    echo "## 签名状态"
    echo
    echo "下面几行读的是构建过程产出的 \`SIGNING.json\`（打包时实测的读数），不是这里手写的保证："
    echo
    echo "- Windows 包内后端可执行文件：**${windows_verdict}**"
    echo "- macOS 包内后端可执行文件：**${macos_verdict}**"
    # Linux 不进下面那段"内测包"警告：这条通路本来就没有 Linux 的签名渠道，
    # 把 unsigned 也算进警告，等于对一件根本不存在的事道歉，读的人会去查一个查不到的东西。
    echo "- Linux 包内后端可执行文件：**${linux_verdict}**（Linux 侧没有代码签名通路，unsigned 是常态）"
    if [ "$windows_verdict" != "signed" ] || [ "$macos_verdict" != "signed" ]; then
        echo
        echo "⚠️ **这一发没有代码签名证书。** 后果不是「提示不好看」："
        echo "  · Windows 会撞 SmartScreen「未知发布者」，要走「更多信息 → 仍要运行」；"
        echo "  · macOS 没过 Apple 公证，Gatekeeper 会**直接拦死**——拖进 Applications 也打不开，"
        echo "    要右键「打开」放行一次。"
        echo
        echo "所以：这是**内测包**。证书到位之后同一套流程会产出双击即装的版本，"
        echo "而那时这两行的措辞会由同一份读数自己改掉——不需要有人记得来改这段话。"
    else
        echo
        echo "✅ 两侧都签了名。macOS 侧的公证状态以「下载后首次打开不拦」为准。"
    fi
    echo
    echo "## 自动更新"
    echo
    echo "应用内会自己检查这个仓的最新版本（\`latest.yml\` / \`latest-mac.yml\` / \`latest-linux.yml\` 与包同一次产出），"
    echo "有新版本时提示重启安装；更新过程会先等后端进程真的退出，再动盘上的文件。"
    echo
    echo "## 校验和（sha256）"
    echo
    echo '```'
    "${checksum_cmd[@]}" "${INSTALLERS[@]}" | sed "s|${DL_DIR}/||"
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
