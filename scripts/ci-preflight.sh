#!/bin/bash
# CI 的交付前提预检（v6.3）——把"这一步今天能不能成"里**不属于代码**的那几样先量一遍
#
# 为什么要单独一格：这几样的失败形状全都长得像"代码坏了"。
#   · tag 是 v9.9.9 而 package.json 写着 1.0.0 ⇒ 发出去的 Release 叫 9.9.9，
#     而**产物文件名里印的是 1.0.0**：同一件事两种说法，而 CI 全绿（本仓那条"两个家"律）；
#   · 发布面指回了当前仓（私有镜像）⇒ GitHub Release 的资产**匿名下载是 404**，
#     "用户直接下载使用"当场是假话，而构建一步都不红；
#   · 缺 `RELEASE_PAT` ⇒ electron-builder 报的是 GitHub API 的 404/401，读起来像仓不存在。
# ⇒ 三条都在动手之前判，并把修法念出来。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

PKG="frontend-electron/package.json"

version="$(node -e 'process.stdout.write(require("./'"$PKG"'").version)')"

# ── 1. tag ↔ 版本产地 ────────────────────────────────────────
# 版本号的产地是 package.json；tag 只是它的一次对外宣告。两者不等就是"两个家"。
case "${GITHUB_REF:-}" in
    refs/tags/v*)
        tag_ver="${GITHUB_REF_NAME#v}"
        if [ "$tag_ver" != "$version" ]; then
            echo "::error::tag 是 ${GITHUB_REF_NAME}（版本号 ${tag_ver}），而 ${PKG} 写的 version 是 ${version}"
            echo "::error::产物文件名印的是 ${version}，Release 标题却会写 ${tag_ver} —— 同一件事两种说法。"
            echo "::error:: 修法二选一：改 package.json 的 version 再重新打 tag；或者删掉这个 tag。"
            echo "::error:: 不许把这里的比较改成'取 tag 的号覆盖 package.json'：那是给漂开留后门。"
            exit 1
        fi
        echo "✅ tag 与版本产地一致：${version}"
        ;;
    *)
        echo "ℹ️  非 tag 触发（GITHUB_REF=${GITHUB_REF:-（空）}）：不出 Release，版本号对账跳过"
        ;;
esac

# ── 2. 发布面：必须是**另一个**仓，而且必须是公开仓的形状 ────────
# 为什么"不能指回当前仓"是判据而不是偏好：当前这个仓是**私有**的单 commit 镜像，
# 私有仓的 Release 资产对匿名请求返回 404 ⇒ 用户点下载就是 404，而 CI 一步都不红。
publish="$(node -e '
const p = require("./'"$PKG"'").build.publish;
if (!p || p.provider !== "github") { console.error("build.publish 不是 provider github"); process.exit(1); }
process.stdout.write(`${p.owner}/${p.repo}`);
')"
echo "🚚 发布面（产地 ${PKG} 的 build.publish）：${publish}"

if [ -n "${GITHUB_REPOSITORY:-}" ] && [ "$publish" = "$GITHUB_REPOSITORY" ]; then
    echo "::error::发布面指回了当前仓（${GITHUB_REPOSITORY}）。这个仓是私有镜像：它的 Release 资产匿名下载是 404"
    echo "::error::⇒ '用户直接下载使用'与'自动更新'当场成为假话，而构建全绿。"
    echo "::error:: 修法：把 build.publish 指到一个**只放产物、无源码无历史**的公开仓（见 launch-checklist 的发布面那一格）。"
    exit 1
fi

# ── 2b. 发布面必须**匿名可读**：那才是"用户直接下载"的可观察形式 ──────────
# 为什么不靠上面那条"不等于当前仓"就够了：当前仓也可能本身是 public 的，
# 而 private/public 才是那件事的分界。**私有仓的 Release 资产对匿名请求返回 404** ⇒
# 发布到私有仓时：CI 全绿、Release 页面建得出来、electron-builder 一声不响，
# 只有用户点下下载那一刻才是假话。这一格把那一句换成一次可观察的读数。
# ⚠️ 这一次请求**不许带任何 token**：带上就变成"有权限的人读得到"，
# 而私有仓在带 token 时读起来完全正常——那恰好把要判的事掏空。
# ⚠️ "读不到"（网络不通、限流 403）既不放行也不当成 404：那是第三种读数，红并注明。
if ! command -v curl >/dev/null 2>&1; then
    echo "::error::这台 runner 上没有 curl ⇒ 读不到发布面的可见性，而这一格判的是对外的承诺。"
    echo "::error::  不许因为工具不在就当它没问题。"
    exit 1
fi
face_body="$(mktemp)"
trap 'rm -f "$face_body"' EXIT
face_code="$(curl -sS --max-time 20 -o "$face_body" -w '%{http_code}' \
    "https://api.github.com/repos/${publish}" 2>/dev/null || true)"
case "$face_code" in
    200)
        face_private="$(node -e '
            const fs = require("fs");
            const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
            process.stdout.write(String(j.private));
        ' "$face_body")"
        if [ "$face_private" != "false" ]; then
            echo "::error::匿名读到 ${publish} 的 private=${face_private} ⇒ 发布面不是公开仓。"
            echo "::error::  用户点下载会是 404，而这一次构建本来会全绿。"
            exit 1
        fi
        echo "🔓 发布面匿名可读（public）：${publish}"
        ;;
    404)
        echo "::error::匿名读 ${publish} 得到 HTTP 404 ⇒ 它是**私有仓**，或者那个仓不存在。"
        echo "::error::  私有仓的 Release 资产匿名下载就是 404：CI 会全绿、Release 也建得出来，"
        echo "::error::  只有用户点下载那一刻才是假话 ⇒ 这一发不许发出去。"
        echo "::error::  修法二选一：把 ${publish} 设成 public，或把 build.publish 指到一个 public 的纯产物仓。"
        exit 1
        ;;
    *)
        echo "::error::读不到发布面（${publish}）的可见性：HTTP 码念出来是「${face_code:-（空）}」。"
        echo "::error::  可能是这台 runner 出不了网，也可能是 API 限流（403）——两者都不等于「发布面是私有」，"
        echo "::error::  但也不等于它没问题。宁可红一次让人手工确认，不许拿沉默当通过。"
        exit 1
        ;;
esac

# ── 2c. 本次的号必须在**发布面**也存在：那是 Release 唯一的挂点 ──────────
# 产地是 v1.0.5 那一发：包建出来了（`building target=nsis …-Setup-1.0.5-x64.exe`），
# 红在 `PublishManager.awaitTasks`，而日志里 dump 的是一段 GitHub API **响应头**
# （`x-ratelimit-limit: 5000 / used: 1` ⇒ 那次请求带着一个**被接受**的 token）。
# 同日另一条独立读数把病定死：`GET /repos/{发布面}/git/refs` 念回 409「Git Repository is empty」
# ⇒ 那个仓里连一颗 commit 都没有，而 Release 必须挂在指向**该仓内 commit** 的 ref 上。
# ⚠️ 这一格刻意**不带 token**：判的是"对外看得见的那个号在不在"，带上 token 就读成了
#   "有权限的人看得见"——那是上一格（2b）已经吃过一次的同一个形状。
if [[ "${GITHUB_REF:-}" == refs/tags/v* ]]; then
    want_ref="${GITHUB_REF_NAME:-${GITHUB_REF#refs/tags/}}"
    ref_code="$(curl -sS --max-time 20 -o "$face_body" -w '%{http_code}' \
        "https://api.github.com/repos/${publish}/git/ref/tags/${want_ref}" 2>/dev/null || echo "000")"
    case "$ref_code" in
        200)
            echo "🔗 发布面上有 ref「${want_ref}」⇒ 这一发的 Release 有地方挂（由 prepare 那一格落上去）"
            ;;
        404 | 409)
            echo "::error::发布面（${publish}）上读不到 ref「${want_ref}」：HTTP ${ref_code}。"
            echo "::error::  ⇒ electron-builder 那个 `POST /releases {tag_name}` 一定建不出来，"
            echo "::error::    而红会长成一段 GitHub 响应头（v1.0.5 那一发就是这样，读起来像代码或网络坏了）。"
            echo "::error::  ⚠️ 这条红不是没配 token：这一行请求没带任何 token，而 v1.0.5 那次带着被接受的认证 token。"
            echo "::error::  两种可能，按顺序看：① 上面那个 prepare job（scripts/ci-ensure-publish-tag.sh）没跑或红了；"
            echo "::error::    ② 发布面还是个空仓 ⇒ 一次性往它推一颗 commit（哪怕只有一份说明产物仓用途的 README）。"
            exit 1
            ;;
        *)
            # 「读不到」有第二种问法，而且它不吃 REST 配额：**匿名走 git 传输**问一次同一件事。
            # 产地是 v1.1.0 那一发：2c 拿到 403，而那个号**真的在**（同日从另一台机器匿名读
            # 同一个端点念回 200）。GitHub 对**匿名** REST 请求限的是 60/小时/**出口 IP**，
            # 而 GitHub 托管的 runner 共用出口 IP 池 —— 于是这条判据的读数取决于"今天这条
            # IP 被谁用过"，而不是取决于"号在不在"。它把整条链卡在第一个 build job，
            # macos/linux/notes 全被 needs 挡掉：一个假红停掉了一次真发布。
            # ⚠️ 只有"读不到"这一类码才回退（403 / 429 / 000 / 空）。404 与 409 是 API **答上了**
            #   的读数，走上面那一支，不许被回退糊掉——那正是 v1.0.5 那颗雷的读数形状。
            # ⚠️ 回退必须**同样匿名**。而 git 这条路比 curl 更容易悄悄漏，因为漏在配置里、
            #   命令行上看不见：`actions/checkout` 默认 `persist-credentials: true`，它往
            #   **当前仓的 `.git/config`** 里写
            #   `http."https://github.com/".extraheader = authorization: Basic …`，
            #   而本脚本第 16 行就 `cd "$PROJECT_ROOT"` ⇒ 在仓内跑 `git ls-remote` 会带上 runner
            #   那份 GITHUB_TOKEN。那时读回来的"匿名"其实是"有权限的人看得见"——
            #   而私有仓在有权限时读起来完全正常。这正是 2b 那句警告要拦的形状，只是换了条路。
            #   ⇒ 四条护栏各堵一个漏点，判据是 `test_the_preflight_git_fallback_stays_anonymous`：
            #     ① cwd 挪到仓外的临时目录（挡掉仓内 local config 那条 extraheader）
            #     ② `GIT_CONFIG_NOSYSTEM=1`（挡 runner 镜像的 /etc/gitconfig）
            #     ③ `-c credential.helper=`（空值**重置** helper 列表，挡镜像与 HOME 里的 helper）
            #     ④ `GIT_TERMINAL_PROMPT=0` + `GCM_INTERACTIVE=never`（读不到就响亮失败，
            #        不许挂在一个人机交互上 —— Windows runner 的 GCM 会弹窗）
            probe_dir="$(mktemp -d)"
            trap 'rm -f "$face_body"; rm -rf "$probe_dir"' EXIT
            git_rc=0
            git_out="$(cd "$probe_dir" \
                && GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1 GCM_INTERACTIVE=never \
                   git -c credential.helper= ls-remote "https://github.com/${publish}.git" \
                       "refs/tags/${want_ref}" 2>"${probe_dir}/err")" || git_rc=$?
            git_err="$(head -c 240 "${probe_dir}/err" 2>/dev/null | tr '\n\r' '  ' || true)"
            if [ "$git_rc" -eq 0 ] && [ -n "$git_out" ]; then
                echo "🔗 发布面上有 ref「${want_ref}」（匿名 REST 念回 ${ref_code} ⇒ 改走 git 传输复核，"
                echo "    它不吃 api.github.com 的匿名配额；回读：${git_out%%[[:space:]]*}）"
            else
                echo "::error::读不到发布面的 ref「${want_ref}」，两条匿名问法各念回一种读不到："
                echo "::error::  · REST：HTTP 码「${ref_code}」"
                echo "::error::  · git 传输：退出码 ${git_rc}，输出「${git_out:-（空）}」，stderr「${git_err:-（空）}」"
                echo "::error::  可能是这台 runner 出不了网，也可能是限流（403）——两者都不等于「号不在」，"
                echo "::error::  但也不等于它在那儿。宁可红一次让人手工确认，不许拿沉默当通过。"
                echo "::error::  手工确认的问法（任一条从**你自己的**机器上跑，那个 IP 没被 runner 共用）："
                echo "::error::    git ls-remote https://github.com/${publish}.git refs/tags/${want_ref}"
                echo "::error::    curl -s -o /dev/null -w '%{http_code}\n' https://api.github.com/repos/${publish}/git/ref/tags/${want_ref}"
                exit 1
            fi
            ;;
    esac
fi

# ── 3. 跨仓发布要的是发布面的写权限 ─────────────────────────
# workflow 自带的 GITHUB_TOKEN 只对当前仓有效 ⇒ 必须有 PAT。
publish_token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
if [[ "${GITHUB_REF:-}" == refs/tags/v* ]] && [ -z "$publish_token" ]; then
    echo "::error::tag 触发要发 Release，而 GH_TOKEN / GITHUB_TOKEN 都是空的。"
    echo "::error::  这一步需要的是**发布面那个仓**（${publish}）的 Contents: Write 权限，"
    echo "::error::  而自带 token 只管当前仓 ⇒ 请在**本仓**的 secrets 里配 RELEASE_PAT。"
    echo "::error::没有它，electron-builder 报的是 GitHub API 的 401/404，读起来像仓不存在——所以在这里先说清。"
    exit 1
fi
if [[ "${GITHUB_REF:-}" == refs/tags/v* ]]; then
    echo "✅ 发布面 token 已给（长度 ${#publish_token}，值不外泄）"
fi

# ── 4. 签名参数：给了搭档就必须给本体 ────────────────────────
# 有没有证书本身不拦路：没证书就出未签名的内测包，措辞由 `SIGNING.json` 那份读数决定。
# 但**只配了一半**是危险形状：electron-builder 遇到缺项的做法是**静默跳过**签名/公证，
# 于是产出一个"退出码 0、文件名对、版本号对、看起来完全正常"的包，
# 而它到用户手里撞的是 Gatekeeper 判死 / SmartScreen 拦停。
require_together() {  # require_together <本体> <搭档> <这件事是什么>
    # ⚠️ 两个方向都要判。第一版只判了"有搭档没本体"，于是测试里给的
    # `CSC_LINK 有、CSC_KEY_PASSWORD 没有` 这一半被放行了——而它坏得一模一样：
    # 工具照样**静默跳过**签名。"给了一半"不是一个方向的事。
    local self="$1" buddy="$2" why="$3"
    local has_self="" has_buddy=""
    [ -n "${!self:-}" ] && has_self=yes
    [ -n "${!buddy:-}" ] && has_buddy=yes
    if [ "$has_self" != "$has_buddy" ]; then
        local missing="$self" present="$buddy"
        [ -z "$has_self" ] || { missing="$buddy"; present="$self"; }
        echo "::error::${why}：给了 ${present}，却没给 ${missing}。"
        echo "::error::  「给了一半」这条路不会红：工具会**静默跳过**签名或公证，"
        echo "::error::  产出一个看起来正常而实际未签名的包。补齐 ${missing}，或者两样都撤掉。"
        exit 1
    fi
}
require_together CSC_LINK CSC_KEY_PASSWORD "代码签名要证书也要它的口令"
require_together APPLE_ID APPLE_TEAM_ID "Apple 公证要 Apple ID 也要 Team ID"
require_together APPLE_ID APPLE_APP_SPECIFIC_PASSWORD "Apple 公证要 Apple ID 也要 app 专用口令"

echo "🔐 签名前提：CSC_LINK=$([ -n "${CSC_LINK:-}" ] && echo 已配 || echo 未配)，" \
     "APPLE_ID=$([ -n "${APPLE_ID:-}" ] && echo 已配 || echo 未配)"

echo "✅ 交付前提预检通过"
