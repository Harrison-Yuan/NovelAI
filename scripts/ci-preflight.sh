#!/bin/bash
# CI 的交付前提预检（v6.3 定的形，2026-11-25 换介质）——把"这一步今天能不能成"里**不属于代码**的那几样先量一遍
#
# 为什么要单独一格：这几样的失败形状全都长得像"代码坏了"。
#   · tag 是 v9.9.9 而 package.json 写着 1.0.0 ⇒ 对外那个号叫 9.9.9，
#     而**产物文件名里印的是 1.0.0**：同一件事两种说法，而 CI 全绿（本仓那条"两个家"律）；
#   · 下载源没开公开读（或域名没指过来）⇒ 包传上去了而匿名读不到，
#     "用户直接下载"与"自动更新"当场是假话，而构建与上传两步都不红；
#   · 缺 R2 的凭据或桶名 ⇒ 红的是通路最后一格，前面四台 runner 的分钟已经烧完。
# ⇒ 三条都在动手之前判，并把修法念出来。
#
# 2026-11-25 换的是介质：产物不再发到 GitHub 仓的 Release（那个额度到了上限），
# 而是传到一个匿名可读的对象存储上（Cloudflare R2 + 自定义域）。于是这一格里
# "发布面是个公开仓"那一族判据换成了"下载源匿名读得到"，
# 而**它要保的那件事一个字没变**：对外那句"能下到"必须有一次匿名读数兜着。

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
            echo "::error::产物文件名印的是 ${version}，对外那个号却是 ${tag_ver} —— 同一件事两种说法。"
            echo "::error:: 修法二选一：改 package.json 的 version 再重新打 tag；或者删掉这个 tag。"
            echo "::error:: 不许把这里的比较改成'取 tag 的号覆盖 package.json'：那是给漂开留后门。"
            exit 1
        fi
        echo "✅ tag 与版本产地一致：${version}"
        ;;
    *)
        echo "ℹ️  非 tag 触发（GITHUB_REF=${GITHUB_REF:-（空）}）：不对外发布，版本号对账跳过"
        ;;
esac

# ── 2. 下载源的产地：build.publish 必须是 generic + https + 带 path ────────
# 这一格同时是"更新源只有一个产地"那件事的守门人：安装包里那条 `app-update.yml`
# 由 electron-builder 从这一格抄，官网下载页读的是同一格派生出的 manifest.json。
# 这里若允许 provider 是别的东西，"发到哪儿"就又有了第二个答案。
feed="$(node -e '
const p = require("./'"$PKG"'").build.publish;
if (!p || p.provider !== "generic" || !p.url) {
    console.error("build.publish 必须是 { provider: \"generic\", url }，读到 " + JSON.stringify(p ?? null));
    process.exit(1);
}
let u;
try { u = new URL(p.url); } catch (e) { console.error("url 解析不出来：" + p.url); process.exit(1); }
if (u.protocol !== "https:") { console.error("url 必须是 https（更新器要拿它下载可执行文件）：" + p.url); process.exit(1); }
if (u.pathname.replace(/^\/+|\/+$/g, "") === "") {
    console.error("url 没有 path（" + p.url + "）⇒ 产物会被倒进桶根，与清单上的地址不是同一件事");
    process.exit(1);
}
process.stdout.write(u.origin + u.pathname.replace(/\/+$/, ""));
')"
echo "🚚 下载源（产地 ${PKG} 的 build.publish）：${feed}"

# ── 2b. 这个下载源今天**匿名读得到**吗 ──────────────────────────
# 为什么不判"桶存在"而判"匿名读得到"：R2 没有"仓可见性"那一个字段，
# 而对外那句"能下到"的可观察形式就是——不带任何凭据去问一次，它答不答。
# ⚠️ 这一次请求**不许带任何 token 或签名**：带上就变成"有权限的人读得到"，
#   而没开公开读的桶在带签名时读起来完全正常——那正是旧那一格（发布面 public）吃过的同一个形状。
if ! command -v curl >/dev/null 2>&1; then
    echo "::error::这台 runner 上没有 curl ⇒ 读不到下载源的可见性，而这一格判的是对外的承诺。"
    echo "::error::  不许因为工具不在就当它没问题。"
    exit 1
fi
probe_body="$(mktemp)"
trap 'rm -f "$probe_body"' EXIT
feed_host="${feed#*://}"
feed_host="${feed_host%%/*}"
# 问的是**索引本身**（`latest.yml`），不是那个目录：对象存储的"目录"没有 index，
# 拿它问必然 404，而那既不等于"读不到"也不等于"能读到"。
probe_code="$(curl -sS --max-time 20 -o "$probe_body" -w '%{http_code}' "${feed}/latest.yml" 2>/dev/null || echo "000")"
case "$probe_code" in
    200)
        # 读到了旧版本的索引：顺手确认它是 electron-builder 写的那种形状。
        # 读不懂不当成"没问题"——这一格之后所有判断都建立在"这个地址上放的就是更新索引"上。
        if grep -q '^version:' "$probe_body"; then
            old_ver="$(head -1 "$probe_body" | cut -d: -f2- | tr -d ' ')"
            echo "🔓 下载源匿名可读（已有 ${old_ver} 的索引在位）：${feed}"
        else
            echo "::error::匿名读 ${feed}/latest.yml 得到 200，但它不是更新索引（没有 version 行）"
            echo "::error::  ⇒ 那个地址上躺着别的东西，或它指错了桶/前缀。这一发不许往外发。"
            exit 1
        fi
        ;;
    404)
        # 「没有」与「读不到」是两件事（本仓那条律）：404 是源在答话而内容还没有 ⇒
        # 第一次往这个前缀发就是这一支，放行但要明说，别让它长成"以为验过了"。
        # ⚠️ 可"答话的是 R2"本身也得有证据，不能拿状态码当身份：一个指错地方的记录
        #   （`dl` 漏指到官网源站、或域名字段填错）照样回 404，而这里读到的 HTML 与
        #   R2 那份完全不同。实测（2026-11-25）R2 自己那页的原话是
        #   `Object not found … does not exist or is not publicly accessible`，
        #   而同一个 zone 下的野路径回的是 403 —— 两种形状都撞过，所以认那句话而不是认码。
        if grep -qi 'Object not found' "$probe_body"; then
            echo "ℹ️ 下载源答话了（404，R2 的「对象不存在」页）而 ${feed}/latest.yml 还不在 ⇒ 这是往该前缀的第一发。"
            echo "ℹ️  这一句只证明「域名接到了 R2」：R2 那句话自己同时写着「不存在**或**不公开」，"
            echo "ℹ️  所以 404 **不能**证明公开读已开到位 —— 那一格由传完的回读定（ci-r2-publish.mjs）。"
        else
            echo "::error::匿名读 ${feed}/latest.yml 得到 404，可回话的不是 R2 那份「对象不存在」页"
            echo "::error::  ⇒ ${feed_host} 可能没接到桶上（指到别处的 404 长这样），"
            echo "::error::  也可能桶换过名 / 域名接的是别的桶。这两种都不是「还没有第一发」。"
            echo "::error::  手工确认：curl -i ${feed}/latest.yml（看回话的是不是 R2），"
            echo "::error::  以及 R2 面板里那个桶的 Settings → Domain(s) 是否列着 ${feed_host}。"
            exit 1
        fi
        ;;
    403)
        echo "::error::匿名读 ${feed}/latest.yml 得到 HTTP 403 ⇒ 这个桶**没有开公开读**。"
        echo "::error::  包照样传得上去（写权限是另一回事），而用户点下载就是 403 —— CI 会全绿。"
        echo "::error::  修法：在 R2 上给这个桶开公开访问，并把自定义域 ${feed_host} 指过去。"
        exit 1
        ;;
    000)
        echo "::error::读不到下载源（${feed}）：curl 连上都没连上。"
        echo "::error::  可能是这台 runner 出不了网，也可能是域名还没指到桶 —— 两者都不等于它没问题，"
        echo "::error::  也不等于它坏了。宁可红一次让人手工确认，不许拿沉默当通过。"
        echo "::error::  手工确认的问法（从**你自己的**机器上）：curl -I ${feed}/latest.yml"
        exit 1
        ;;
    *)
        echo "::error::匿名读 ${feed}/latest.yml 得到 HTTP ${probe_code}：既不是在位，也不是还没有。"
        echo "::error::  宁可红一次让人手工确认，不许拿沉默当通过。"
        exit 1
        ;;
esac

# ── 3. 往外传要的是 R2 的凭据与桶名 ─────────────────────────
# 这一格只判"配了没"（`run:` 步骤不写 `env:` 就拿不到 secret —— v1.0.1 那一发的病灶）。
# 真用到它们的是最后一格 `scripts/ci-r2-publish.mjs --push`，它自己还会再判一次；
# 两处判的是同一批变量的**不同时刻**（动手前 / 动手时），不是两个家。
if [[ "${GITHUB_REF:-}" == refs/tags/v* ]]; then
    # 四个名字**各写一行 `${NAME}`**，不许折成 `for name in …; do [ -n "${!name}" ]`：
    # 门禁的 `workflow_secret_delivery_gaps` 读的是"脚本里真的展开了读过的变量名"，
    # 间接展开 `${!name}` 在它眼里没有名字 ⇒ 这条通路会**静默脱管**（判据还在，射程空了）。
    missing=""
    [ -n "${R2_BUCKET:-}" ] || missing="${missing} R2_BUCKET"
    [ -n "${AWS_ACCESS_KEY_ID:-}" ] || missing="${missing} AWS_ACCESS_KEY_ID"
    [ -n "${AWS_SECRET_ACCESS_KEY:-}" ] || missing="${missing} AWS_SECRET_ACCESS_KEY"
    [ -n "${AWS_ENDPOINT_URL:-}" ] || missing="${missing} AWS_ENDPOINT_URL"
    if [ -n "$missing" ]; then
        echo "::error::tag 触发要把产物传到下载源，而这些环境变量是空的：${missing# }"
        echo "::error::  在**本仓**配：secrets 的 R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY / R2_ENDPOINT，"
        echo "::error::  与 vars 的 R2_BUCKET（桶名不是秘密，但它与 build.publish 指的那个桶必须是同一个）。"
        echo "::error::  没有它们，红会落在整条链的最后一格 —— 那时四台 runner 的构建分钟已经烧完了。"
        exit 1
    fi
    echo "✅ 下载源的写凭据已给（R2_BUCKET=${R2_BUCKET}，密钥长度 ${#AWS_SECRET_ACCESS_KEY}，值不外泄）"
else
    # 非 tag 触发**不拦路**，但四样的读数要念出来：作者刚配完 vars/secrets，而
    # `workflow_dispatch` 那一发是他在烧四台 runner 之前唯一能看一眼的机会。
    # ⚠️ 这里念的是「这一步收到了没」，不是「仓里配了没」：`run:` 步骤不写 `env:` 时
    #   脚本拿到的就是空串，两种空在这里长得一样 ⇒ 所以措辞按"读到空"说，不写"你没配"。
    # 四个名字照样各写一行 `${NAME}`（同上：折进循环会让门禁的射程变空）。
    read_state() { if [ -n "$1" ]; then echo 已给; else echo "空（没配 或 没递进这一步的 env）"; fi; }
    echo "ℹ️ 非 tag 触发：不往外发，凭据这一格不拦路。四样的读数——"
    echo "ℹ️   R2_BUCKET=$(read_state "${R2_BUCKET:-}")${R2_BUCKET:+（${R2_BUCKET}）}"
    echo "ℹ️   AWS_ACCESS_KEY_ID=$(read_state "${AWS_ACCESS_KEY_ID:-}")"
    echo "ℹ️   AWS_SECRET_ACCESS_KEY=$(read_state "${AWS_SECRET_ACCESS_KEY:-}")"
    echo "ℹ️   AWS_ENDPOINT_URL=$(read_state "${AWS_ENDPOINT_URL:-}")"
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
        local missing_var="$self" present="$buddy"
        [ -z "$has_self" ] || { missing_var="$buddy"; present="$self"; }
        echo "::error::${why}：给了 ${present}，却没给 ${missing_var}。"
        echo "::error::  「给了一半」这条路不会红：工具会**静默跳过**签名或公证，"
        echo "::error::  产出一个看起来正常而实际未签名的包。补齐 ${missing_var}，或者两样都撤掉。"
        exit 1
    fi
}
require_together CSC_LINK CSC_KEY_PASSWORD "代码签名要证书也要它的口令"
require_together APPLE_ID APPLE_TEAM_ID "Apple 公证要 Apple ID 也要 Team ID"
require_together APPLE_ID APPLE_APP_SPECIFIC_PASSWORD "Apple 公证要 Apple ID 也要 app 专用口令"

echo "🔐 签名前提：CSC_LINK=$([ -n "${CSC_LINK:-}" ] && echo 已配 || echo 未配)，" \
     "APPLE_ID=$([ -n "${APPLE_ID:-}" ] && echo 已配 || echo 未配)"

echo "✅ 交付前提预检通过"
