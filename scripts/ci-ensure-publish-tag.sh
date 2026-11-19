#!/bin/bash
# 在**发布面那个仓**里确保有本次的 tag —— v1.0.5 那一发红在发布，教的就是这一格不存在。
#
# 为什么必须有这一步（产地是那次真跑，不是我对 GitHub 的理解）：
# v1.0.5 的 Windows job 走到 `步骤 3/3`，electron-builder 把 nsis 的包建了出来
# （`building target=nsis file=…\AINovelEditor-Setup-1.0.5-x64.exe`），然后在
# `PublishManager.awaitTasks` 里死掉，dump 出来的是一段 GitHub API 响应头
# （`x-ratelimit-limit: 5000 / used: 1` ⇒ token 是被接受的那个，**不是没配 RELEASE_PAT**）。
# 同日另一个读数把病定死：
#     GET /repos/Harrison-Yuan/NovelAI-public/git/refs → 409 {"message":"Git Repository is empty."}
# ⇒ 发布面仓里**一颗 commit 都没有**，而 Release 必须挂在一个指向**该仓内 commit** 的 ref 上；
# 那颗 tag 今天只存在于源码镜像仓。所以 `POST /releases {tag_name}` 永远建不出来，
# 这条跨仓发布的形状**一次都不可能被跑通**——它此前每次都在更早的门禁上红，所以一直没露脸。
#
# 为什么这一格单独成一个 job、排在两台 runner 之前：
# · 建 ref 是**对外不可逆**的动作（tag 一旦落在那儿就成了一个对外说过的号），
#   它必须只发生一次、发生在一台机器上，而不是 Windows 与 macOS 各试一次；
# · 本文件的两个 build job 今天是串行的（macOS `needs: windows`），但把"只发生一次"
#   押在 needs 的顺序上是**拿配置的表达方式当保证**；一个前置 job 才是这件事的形状。
# · 也因为它，`ci-preflight.sh` 里那一格"发布面能不能挂 Release"才有一个可依赖的前提：
#   预检在两台 runner 上都跑，而它读到的 tag 在不在，说的是这里做过没做过。
#
# 幂等是硬要求：同一发重跑（Re-run jobs）不许把 tag 挪走、也不许因为"已经在了"而红。
# 挪 tag 的代价是别人已经下载过的那一发换了目标——比红贵得多。
#
# 用法（CI 里由 prepare job 调用；本机不跑，它要的是发布面的写权限）：
#   需要 GITHUB_REF / GITHUB_REF_NAME（tag 名产地）与 GH_TOKEN（= secrets.RELEASE_PAT）。
#   非 tag 触发 ⇒ 什么都不做并退出 0：workflow_dispatch 那一发不对外（见 release.yml 第 ③ 条）。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

PKG="frontend-electron/package.json"

# ── 1. tag 名：只有一个产地 ────────────────────────────────────
tag="${GITHUB_REF_NAME:-}"
case "${GITHUB_REF:-}" in
    refs/tags/v*)
        [ -n "$tag" ] || tag="${GITHUB_REF#refs/tags/}"
        ;;
    *)
        echo "ℹ️  非 tag 触发（GITHUB_REF=${GITHUB_REF:-（空）}）⇒ 这一发不对外，不在发布面建 tag"
        exit 0
        ;;
esac
if [[ "$tag" != v* ]]; then
    echo "::error::tag 名读出来是「${tag}」，不是一个 `v` 开头的号 ⇒ 无法决定要建哪个 ref。"
    echo "::error::  产地是 GITHUB_REF_NAME / GITHUB_REF（与产物名、Release 标题同一个号），这里不补第二个家。"
    exit 1
fi
echo "🏷️  要在发布面确保存在的 tag：${tag}（产地 GITHUB_REF_NAME=${GITHUB_REF_NAME:-（空）}）"

# ── 2. 发布面：从 build.publish 读，不在这里写第二遍仓名 ────────
publish="$(node -e '
const p = require("./'"$PKG"'").build.publish;
if (!p || p.provider !== "github") { console.error("build.publish 不是 provider github"); process.exit(1); }
process.stdout.write(`${p.owner}/${p.repo}`);
')"
api="https://api.github.com/repos/${publish}"
echo "🚚 发布面（产地 ${PKG} 的 build.publish）：${publish}"

token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
if [ -z "$token" ]; then
    echo "::error::这一步没有 token（GH_TOKEN / GITHUB_TOKEN 都是空的）⇒ 建不了对外的 ref。"
    echo "::error::  需要的是**发布面那个仓**（${publish}）的 Contents: Write，在**本仓**的 secrets 里配 RELEASE_PAT。"
    echo "::error::⚠️ 这与 v1.0.5 那一发的红**不是同一件事**：那次请求带着一个被接受的认证 token（限流 5000），"
    echo "::error::  病是发布面没有可挂 Release 的 ref。别把这两条混成"配个 secret 就好"。"
    exit 1
fi

body="$(mktemp)"
trap 'rm -f "$body"' EXIT

# ── 3. 发布面必须先有一颗 commit ──────────────────────────────
# 这一步的读法刻意是"读不到就当红"：409/404 在这里的含义不是网络问题，而是那个仓是空的，
# 而空仓**没有出路可绕**（Release 一定要挂在指向该仓 commit 的 ref 上）。
face_code="$(curl -sS --max-time 20 -o "$body" -w '%{http_code}' \
    -H "Authorization: Bearer ${token}" "${api}" 2>/dev/null || echo "000")"
if [ "$face_code" != "200" ]; then
    echo "::error::读不到发布面 ${publish}：HTTP ${face_code}。"
    echo "::error::  响应念回来的是：$(head -c 200 "$body")"
    echo "::error::  可能是那个仓不存在，也可能是这个 token 对它没有读权限——两者都建不出 Release。"
    exit 1
fi
branch="$(node -e '
const fs = require("fs");
const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
process.stdout.write(String(j.default_branch || ""));
' "$body")"
if [ -z "$branch" ]; then
    echo "::error::${publish} 没有 default_branch ⇒ 那是个**空仓**（一次 commit 都没推过）。"
    echo "::error::  GitHub 的 Release 必须挂在一个指向该仓内 commit 的 ref 上，空仓里连 ref 都建不出来："
    echo "::error::  这正是 v1.0.5 那一发红的原因（`GET ${api}/git/refs` 当时念回 409「Git Repository is empty」）。"
    echo "::error::  出路只有一条，而且是**一次性的**：往 ${publish} 推一颗 commit——"
    echo "::error::  哪怕只放一份说明「这个仓只装桌面端安装包与自动更新元数据」的 README。源码不要放进来。"
    exit 1
fi

ref_code="$(curl -sS --max-time 20 -o "$body" -w '%{http_code}' \
    -H "Authorization: Bearer ${token}" "${api}/git/ref/heads/${branch}" 2>/dev/null || echo "000")"
if [ "$ref_code" != "200" ]; then
    echo "::error::读不到 ${publish} 的 ${branch} 那一支：HTTP ${ref_code}，响应：$(head -c 200 "$body")"
    echo "::error::  没有可指向的 commit 就建不出 tag，也就建不出 Release。先确认那个仓真的推过东西。"
    exit 1
fi
head_sha="$(node -e '
const fs = require("fs");
const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
process.stdout.write(String((j.object && j.object.sha) || ""));
' "$body")"
echo "📍 发布面 ${publish} 的 ${branch} 指向 ${head_sha}"

# ── 4. tag 在不在 ⇒ 幂等 ─────────────────────────────────────
get_tag_sha() {
    curl -sS --max-time 20 -o "$body" -w '%{http_code}' \
        -H "Authorization: Bearer ${token}" "${api}/git/ref/tags/${tag}" 2>/dev/null || echo "000"
}
tag_code="$(get_tag_sha || true)"
if [ "$tag_code" = "200" ]; then
    old_sha="$(node -e '
const fs = require("fs");
const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
process.stdout.write(String((j.object && j.object.sha) || ""));
' "$body")"
    # 422 的那一发就是"同一个号已经存在"吗？不是——今天的形状是它**根本不存在**。
    # 这一支留在这里，是因为重跑（Re-run jobs）一定会走到它。
    echo "✅ ${publish} 上有 tag ${tag} 了（指向 ${old_sha}）⇒ 不动它（挪 tag 等于换掉别人已下载那一发的目标）"
    exit 0
fi

post_code="$(curl -sS --max-time 20 -o "$body" -w '%{http_code}' -X POST \
    -H "Authorization: Bearer ${token}" \
    -H "Accept: application/vnd.github+json" \
    -d "{\"ref\":\"refs/tags/${tag}\",\"sha\":\"${head_sha}\"}" \
    "${api}/git/refs" 2>/dev/null || echo "000")"
if [ "$post_code" != "201" ]; then
    echo "::error::在 ${publish} 上建 ${tag} 失败：HTTP ${post_code}。"
    echo "::error::  响应念回来的是：$(head -c 300 "$body")"
    echo "::error::  这一步不做猜"多半是没权限"的事——上面那行响应里 GitHub 写的是它自己的说法，照它改。"
    exit 1
fi
echo "🏷️  ${publish} 上的 ${tag} 已建（指向 ${head_sha}）"

# ── 5. 回读：写了就要认（本仓那条"推上去之后回远端确认"）────────
back_code="$(get_tag_sha || true)"
if [ "$back_code" != "200" ]; then
    echo "::error::回读 ${publish} 的 ${tag}：HTTP ${back_code}（建的时候明明念 201）"
    echo "::error::  没落上就是没落上。electron-builder 接下来会照着同一个 422 死，而那句死法读起来像代码坏了。"
    exit 1
fi
back_sha="$(node -e '
const fs = require("fs");
const j = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
process.stdout.write(String((j.object && j.object.sha) || ""));
' "$body")"
if [ "$back_sha" != "$head_sha" ]; then
    echo "::error::回读到的 ${tag} 指向 ${back_sha}，而刚建的是 ${head_sha} ⇒ 那个号在发布面上另有其树"
    echo "::error::  不许继续：这一发的 Release 会挂到一棵与本次构建无关的 commit 上。"
    exit 1
fi
echo "✅ 已回读一致：${publish} 的 ${tag} → ${back_sha} ⇒ Release 有地方可挂了"
