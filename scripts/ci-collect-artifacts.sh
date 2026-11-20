#!/bin/bash
# 把"这一发真产出且真对账过"的文件搬到指定目录（v6.3）
#
# 为什么单独一个脚本而不是在 yml 里写两段 inline bash：Windows 与 macOS 两个 build job
# 要收的东西**一模一样**，抄两遍就是两个家（本仓那条"忘的那一处永远是被抄的那份"）。
# 而这一段里有三条会静默的形状：
#   · 产物目录的解析口径（`build.directories.output` 是**相对 frontend-electron/** 的，
#     不是相对仓根；写错的症状是"清单不存在"，看起来像打包没跑）；
#   · 空清单（上一轮崩在半路时，`build-electron.sh` 留在盘上的就是一份空的——必须红，
#     不许退回去 glob 一次目录，那样收的是**历次残留**）；
#   · `latest*.yml` 缺席（自动更新读的是它；tag 那一发没有它，对外那句"会自动更新"就是假话）。
# 三条都想在本机撞一次，所以它必须是脚本。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

dest="${1:-artifacts}"

out_dir="$(node -e '
    const path = require("path");
    const pkgDir = path.resolve(process.argv[1], "frontend-electron");
    const cfg = require(path.join(pkgDir, "package.json")).build.directories.output;
    process.stdout.write(path.isAbsolute(cfg) ? cfg : path.resolve(pkgDir, cfg));
' "$PROJECT_ROOT")"

list="${out_dir}/ARTIFACTS.txt"
if [ ! -s "$list" ]; then
    echo "::error::${list} 不存在或是空的 ⇒ 这一发没有任何文件经过对账，不许往外发。"
    echo "::error::  清单由 scripts/build-electron.sh 的 reconcile_artifacts 在**对账通过之后**写；"
    echo "::error::  空清单意味着它没跑到，中途就红了。修法不是在这里补一个 glob。"
    exit 1
fi

mkdir -p "$dest"
count=0
while IFS= read -r name; do
    [ -n "$name" ] || continue
    if [ ! -f "${out_dir}/${name}" ]; then
        echo "::error::清单里写着 ${name}，盘上却没有 ⇒ 清单与产物已经漂开（先查谁改了 artifactName）"
        exit 1
    fi
    cp "${out_dir}/${name}" "$dest"/
    count=$((count + 1))
done < "$list"
if [ "$count" -eq 0 ]; then
    # 每一行都是空白的清单：`-s` 判过"非空"却仍然一个文件都没搬动
    echo "::error::${list} 有内容却一个文件都没搬动（清单里全是空白行？）"
    exit 1
fi
echo "📦 照清单搬了 ${count} 个安装包（对账过的那一份）"

# 交付证据：Release 正文的措辞由它决定，缺了它正文只能写"读不到"
if [ -f "${out_dir}/SIGNING.json" ]; then
    cp "${out_dir}/SIGNING.json" "$dest"/
else
    echo "::error::${out_dir}/SIGNING.json 不在 ⇒ 签名状态没有读数（产地是 sign_backend_binary）"
    exit 1
fi

# 自动更新的元数据：文件名与哈希出自同一次产出，所以**必须**跟着包一起走
find "$out_dir" -maxdepth 1 -type f -name 'latest*.yml' -exec cp {} "$dest"/ \;
case "${GITHUB_REF:-}" in
    refs/tags/*)
        if [ -z "$(find "$dest" -maxdepth 1 -type f -name 'latest*.yml' -print -quit)" ]; then
            echo "::error::tag 触发却没有 latest*.yml ⇒ 发布面上不会有更新元数据，自动更新是空话。"
            echo "::error::  这一发的包能下载，但装上旧版本的人**收不到它**。"
            exit 1
        fi
        ;;
    *)
        echo "ℹ️ 非 tag 触发（不对外发布）：latest*.yml 缺席不算红"
        ;;
esac

ls -lh "$dest"
