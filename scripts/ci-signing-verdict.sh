#!/bin/bash
# 交付证据的读数（v6.3）：把"这一发到底签没签"从**产物**里读出来，交给 Release 正文
#
# 为什么不直接在 yml 里写一行 node：这段判断有三条不许静默的分支（文件不在、字段不是
# signed/unsigned、签名状态与配置对不上），而把它们塞进 `run: |` 就变成"只有 CI 能验的形状"。
# 落在这里，本机能拿一棵假树把三条各撞一次（判据见 test_windows_delivery.py R 组）。
#
# 谁来写这份读数：`scripts/build-electron.sh` 的 `sign_backend_binary`。
# 为什么这里要**再读一遍**而不是信打包那一步的退出码：打包脚本在没有证书时是**合法地绿**
# （降级出未签名的内测包），于是"绿"里分不清"签成了"与"根本没证书"。
# 而 Release 上那句对外承诺必须分清——那是用户要不要挨 SmartScreen / Gatekeeper 的唯一预告。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

# 产物目录：与 `build-electron.sh` 的 `electron_output_dir` 同一个口径——
# `build.directories.output` 是**相对 frontend-electron/** 的（不是相对仓根），
# 写成 `${PROJECT_ROOT}/${output}` 会读到一个永远不存在的文件，症状是"没有签名读数"。
# 判据把两边都钉在同一个位置（R 组那两个行为判共用一棵假树），所以这里漂开会当场红。
out_dir="$(node -e '
    const path = require("path");
    const pkgDir = path.resolve(process.argv[1], "frontend-electron");
    const cfg = require(path.join(pkgDir, "package.json")).build.directories.output;
    process.stdout.write(path.isAbsolute(cfg) ? cfg : path.resolve(pkgDir, cfg));
' "$PROJECT_ROOT")"
reading="${out_dir}/SIGNING.json"

if [ ! -f "$reading" ]; then
    echo "::error::${reading} 不存在 ⇒ 这一发的签名状态**没有读数**，Release 正文将无从写起。"
    echo "::error::  产地是 scripts/build-electron.sh 的 sign_backend_binary：它没跑就是打包链坏了，"
    echo "::error::  不许在这里补一个默认值，把「读不到」当成「没签名」混过去。"
    exit 1
fi

# ⚠️ 不用 `require(路径)`：Node 会把不以 `./` 开头的字符串当成**模块名**去 node_modules 里找，
# 那种读法抛的是"Cannot find module"，看起来像文件没生成，其实是读法错了。
signing="$(node -e '
    const fs = require("fs");
    const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
    if (typeof j.backend_signing !== "string" || j.backend_signing === "") {
        process.stderr.write("SIGNING.json 里没有可用的 backend_signing 字段\n");
        process.exit(1);
    }
    process.stdout.write(j.backend_signing);
' "$reading")"

case "$signing" in
    signed|unsigned) ;;
    *)
        echo "::error::${reading} 的 backend_signing 是「${signing}」：既不是 signed 也不是 unsigned。"
        echo "::error::  这两种以外的值意味着读数的产地自己坏了，不许猜它偏向哪一边。"
        exit 1
        ;;
esac

platform="$(node -e '
    const fs = require("fs");
    process.stdout.write(String(JSON.parse(fs.readFileSync(process.argv[1], "utf8")).platform));
' "$reading")"

# 证书配了却没签成 = 打包脚本那条规矩①的红。这里再核一次，因为 secrets 的读数在 yml 里、
# 而写文件的是脚本：两边各说各话正是"两个家"的形状。
cert="${CSC_LINK:-}"
if [ -n "$cert" ] && [ "$signing" != "signed" ]; then
    echo "::error::配了 CSC_LINK（证书），读数却是 ${signing}（平台 ${platform}）——不许带着这句话发出去。"
    echo "::error::  要么真的签上，要么把证书那对 secrets 撤掉明说这一发是内测包。"
    exit 1
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
    echo "signing=${signing}" >> "$GITHUB_OUTPUT"
    echo "platform=${platform}" >> "$GITHUB_OUTPUT"
else
    # 本机跑：没有 GITHUB_OUTPUT 这个东西，念出来就算交差（判据靠 stdout，不靠 CI 专属变量）
    echo "（本机没有 GITHUB_OUTPUT，只念读数）"
fi

echo "backend_signing=${signing}（平台 ${platform}）"
