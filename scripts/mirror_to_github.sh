#!/bin/bash
# 把这棵树推成 GitHub 上的**单 commit 镜像**（上线清单 L0-4：桌面端交付需要一台真 Windows
# 机器与一台真 macOS 机器，而后端是 PyInstaller 现场产出的、不能交叉编译）
#
# 为什么是"单 commit 镜像"而不是 push 全历史：
# · `.git` 331M，历史里躺着当年误提交的 `backend/venv/` 整棵树与 `frontend/.env`；
# · 推上去的东西只需要回答"这棵树能不能构建"，不需要回答"它是怎么长成这样的"——
#   历史由 gitee 那个远端继续持有，两个远端各管一件事，比互相抄一遍可靠。
# · ⚠️ 这不是清理：`backend/app/.secrets.toml` 在 HEAD 与历史里**都还在**（v6.2 只把它摘出跟踪）。
#   本脚本保证的是"**这次推出去的树里没有它**"，不是"这份凭据已经不存在了"。
#
# 为什么清单来自 git 而不是 rsync 的一串 --exclude：
# 排除清单是第二套真相，它会与真 git 漂开（本仓那条"不自己实现 .gitignore 匹配器"的原话）。
# `git ls-files --cached --others --exclude-standard` 就是"跟踪的 + 没被规则挡住的未跟踪文件"，
# 也就是这棵树对外交付的全部内容。
#
# 用法：
#   bash scripts/mirror_to_github.sh --remote <git-url>            # 先看（dry-run，默认）
#   bash scripts/mirror_to_github.sh --remote <git-url> --push     # 真推分支
#   bash scripts/mirror_to_github.sh --remote <git-url> --push --release
#                                                                  # 顺带打 v<version> tag ⇒ 触发桌面端交付，产物由
#                                                                  # electron-builder 的 publish 发到 build.publish 那个仓
# ⚠️ 默认**不推**：把一个仓交给另一个云是不可逆动作，必须显式批准。
# ⚠️ `--release` 比 `--push` 更硬：tag 说的是"这一棵树就是 v1.0.0"，所以它**拒绝脏树**
#    （带着未提交改动打的 tag，指着一棵别人 checkout 不出来的树）。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

REMOTE_URL=""
DO_PUSH=0
DO_RELEASE=0
tag_name=""
# 产物名里的版本、Release 标题里的版本、tag 名**只有一个产地**：package.json 的 version。
# 在这里手打一个 "v1.0.0" 就是第二个家——下一次改版本号时，tag 与包名会各说各话。
VERSION_SOURCE="frontend-electron/package.json"

while [ $# -gt 0 ]; do
    case "$1" in
        --remote) REMOTE_URL="${2:-}"; shift 2 ;;
        --push) DO_PUSH=1; shift ;;
        --release) DO_RELEASE=1; shift ;;
        *) echo "❌ 不认识的参数：$1（用法见文件头）"; exit 2 ;;
    esac
done

if [ -z "$REMOTE_URL" ]; then
    echo "❌ 没给 --remote。这一步不许有一个默认远端：写死一个 URL 等于替下一个人在决定'交给哪个云'。"
    exit 2
fi

# Windows 的 Git Bash **不自带 rsync**；缺了它下面第 1 步会以 "rsync: command not found"
# 退出 127，而那读起来像仓库坏了。这里提前把"这台机器不具备发布条件"说清楚。
if ! command -v rsync > /dev/null 2>&1; then
    echo "❌ 找不到 rsync：这条发布通路需要它（macOS/Linux 自带，Windows 的 Git Bash 默认没有）。"
    echo "   换一台带 rsync 的机器触发发布，或先给 Git Bash 安装 rsync 再重试。"
    exit 1
fi

# venv 的落点按这台机器算（与 `build-electron.sh` 顶部那一格同一个形状，v6.2 修的四处之一）。
# ⚠️ 写死 mac 路径的后果不是崩，是那一句**假话**：Windows 上真正该找的是 `Scripts/python.exe`，
# 而报出来的会是"缺 backend/.venv，先去跑 uv sync"——照着做的人白跑一趟。
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) PY="$PROJECT_ROOT/backend/.venv/Scripts/python.exe" ;;
    *)                    PY="$PROJECT_ROOT/backend/.venv/bin/python" ;;
esac
# 预检要 import 门禁本体（判据不许有第二份），而那时 cwd 在 staging 里 ⇒ 路径必须绝对。
export MIRROR_SCRIPTS="$SCRIPT_DIR"
if [ ! -x "$PY" ]; then
    echo "❌ 缺 backend/.venv（本仓规矩：Python 只从 .venv 起）。先在 backend/ 跑 uv sync。"
    exit 1
fi

staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT

# ── 1. 内容清单：git 说了算 ────────────────────────────────────
git ls-files -z --cached --others --exclude-standard > "$staging/.filelist"
rsync -a --files-from="$staging/.filelist" -0 ./ "$staging/tree/"

file_count="$(tr -cd '\0' < "$staging/.filelist" | wc -c | tr -d ' ')"
tree_size="$(du -sh "$staging/tree" | cut -f1)"
echo "📦 这次要交出去的内容：${file_count} 个文件、${tree_size}"

# ── 1.4 源仓身份：镜像唯一对得上的东西 ──────────────────────────
head_rev="$(git rev-parse --short HEAD)"
head_subject="$(git log -1 --pretty=%s)"

# ── 1.5 这份内容与源仓 HEAD 的差：必须数出来，不许含糊 ─────────────
# ⚠️ 搬的是**工作区**（rsync 从 ./ 拷），既不是 HEAD 的树也不完全是 index：
# 未 add 的修改会跟着走，未跟踪而未被规则挡住的新文件也会跟着走。
# 所以「镜像 = 本仓 <head_rev>」这句只有在下面两个数都为零时才是真话；
# 不为零就必须把数字写进 commit 说明——镜像没有历史，那句话是它唯一的可考之处
# （v3.3 记的原话：产物对应哪个 commit，今天没有任何地方写着）。
dirty_count="$(git diff HEAD --name-only | wc -l | tr -d ' ')"
extra_count="$(git ls-files --others --exclude-standard | wc -l | tr -d ' ')"
if [ "$dirty_count" != "0" ]; then
    echo "⚠️ 其中 ${dirty_count} 个文件与源仓 HEAD 不同（工作区已改、未 commit）："
    git --no-pager diff HEAD --name-only | sed 's/^/     /'
fi
if [ "$extra_count" != "0" ]; then
    echo "⚠️ 另有 ${extra_count} 个未跟踪的新文件也会被推出去（清单来自 git 的 --others）："
    git ls-files --others --exclude-standard | sed 's/^/     /'
fi
if [ "$dirty_count" = "0" ] && [ "$extra_count" = "0" ]; then
    echo "🧼 这份内容与源仓 HEAD 逐字节相同：镜像可以直接对上 ${head_rev} 那次 commit。"
fi

# ── 1.6 `--release`：tag 名从版本号的产地来，且**拒绝脏树** ───────────
# tag 比分支 push 说的硬度高一级：它指着"这一棵树就是 v1.0.0"。
# 带着未提交的改动打 tag，别人按着 tag checkout 拿到的是**另一棵树**，
# 而那次构建的产物名里写的还是这个号——"包对应哪次 commit"那笔债换个远端重签一张。
if [ "$DO_RELEASE" -eq 1 ]; then
    if [ "$dirty_count" != "0" ] || [ "$extra_count" != "0" ]; then
        echo "❌ 要打 tag，工作区必须先干净：现在相对 ${head_rev} 还差 ${dirty_count} 处改动、${extra_count} 个未跟踪文件。"
        echo "   先 commit（这些改动会跟着 tag 一起变成'v1.0.0 的内容'），再回来跑 --release。"
        exit 1
    fi
    version="$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1], encoding='utf-8'))['version'])" "$PROJECT_ROOT/$VERSION_SOURCE")"
    if [ -z "$version" ]; then
        echo "❌ 从 ${VERSION_SOURCE} 读不出 version ⇒ 没有 tag 名可造，也不再手打一个"
        exit 1
    fi
    tag_name="v${version}"
    echo "🏷️  要打的 tag：${tag_name}（产地 ${VERSION_SOURCE} 的 version=${version}，与产物名里那个号同源）"
    # 下载源**不写死在这里**：它的产地是 package.json 的 build.publish（同一个产地也喂给
    # ci-preflight.sh 与 ci-r2-publish.mjs）。这里念一句，是因为这个动作会**对外**——
    # 而"对外的产物落到哪个地址"这件事，在按下 --push 之前必须是看得见的。
    publish_feed="$("$PY" -c "
import json,sys
p = json.load(open(sys.argv[1], encoding='utf-8'))['build']['publish']
print(p['provider'] + ' ' + p['url'])
" "$PROJECT_ROOT/$VERSION_SOURCE" 2>/dev/null || echo '（读不出 build.publish）')"
    echo "🚚 这一发的安装包会传到：${publish_feed}（不是当前这个镜像仓 ⇒ 用户才能匿名直接下载）"
fi

# ── 2. 造那**一个** commit（先有 git 仓，判据才问得出问题）──────────
cd "$staging/tree"
git init -q
git add -A
git -c user.name="mirror" -c user.email="mirror@localhost" \
    commit -q -m "单 commit 镜像：源仓 ${head_rev}（${head_subject}）+ 工作区改动

内容 = \`git ls-files --cached --others --exclude-standard\` 的清单（跟踪的 + 未被规则挡住的），
文件**内容**取自工作区（未 commit 的修改也在里面）。相对 ${head_rev}：
  与 HEAD 不同的 ${dirty_count} 个文件、未跟踪而一并推出的 ${extra_count} 个文件。
历史在 gitee 那个远端；这个仓只用来让 GitHub 的 runner 替我们**原生**构建桌面安装包
（Windows 与 macOS 各一台——后端是 PyInstaller 当场产的，换一台机器就是另一个二进制）。"
echo "🧷 镜像 commit 已造好（源仓 HEAD = ${head_rev} ${head_subject}）"

# ── 3. 预检：对**将要推出去的那棵树**核一次，不是对本仓 ──────────
# 口径必须是 staging 这一份：本仓的 index 与它可能不同（比如刚刚 `git rm --cached` 过什么）。
# ⚠️ 空清单**不算通过**：`tracked_ignore_gaps` 在"没有 git 仓"与"很干净"两种情况下都返回空，
# 拿它当预检而不先看条数，就等于把预检做成一句恒真的绿（本仓"扫描面自己坏了不许报成没问题"那条律）。
"$PY" -c "
import os, sys
sys.path.insert(0, os.environ['MIRROR_SCRIPTS'])
import subprocess
from pathlib import Path
import release_gate as gate

tree = Path(sys.argv[1])
listing = subprocess.run(['git', '-C', str(tree), 'ls-files'],
                         capture_output=True, text=True,
                         encoding='utf-8', errors='replace')
if listing.returncode != 0:
    print('❌ 预检跑不了 git：' + listing.stderr.strip())
    raise SystemExit(1)
names = [n for n in listing.stdout.splitlines() if n.strip()]
if len(names) == 0:
    print('❌ 将要推出去的清单是空的——这是扫描面坏了，不是干净')
    raise SystemExit(1)

bad = gate.tracked_ignore_gaps(tree)
if bad:
    print('❌ 将要推出去的这棵树里有「规则说该挡、库里却躺着」的文件：')
    for line in bad:
        print('   ' + line)
    print('   一个字节都不推。先分清是凭据（git rm --cached）还是那条规则写错射程（锚定或反选）。')
    raise SystemExit(1)
cred = [p for p in names if gate.is_credential_shaped(p)]
if cred:
    print('❌ 将要推出去的树里有凭据形状的文件：' + ', '.join(cred))
    raise SystemExit(1)
print(f'✅ 预检通过：{len(names)} 个文件，没有规则与库打脸的东西，也没有凭据形状的文件')
" "$staging/tree"

cd "$PROJECT_ROOT"

if [ "$DO_PUSH" -ne 1 ]; then
    echo "👀 dry-run：没有推送任何东西。要真推，加 --push（这是不可逆动作，要显式批准）。"
    exit 0
fi

mirror_rev="$(git -C "$staging/tree" rev-parse HEAD)"
# 长连接在部分线路上会被中途 reset（本轮第一次真推实测：`Read from remote host ssh.github.com:
# Connection reset by peer`），而那时 `| tail` 把 shell 看到的退出码换成了 tail 的 0 ⇒ 看着像成功。
# ⇒ 判据不许信 push 那句话：保持连接 + 推完**回读远端的 ref**，对不上就是没推上。
GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh} -o ServerAliveInterval=20 -o ServerAliveCountMax=6" \
    git -C "$staging/tree" push --force "$REMOTE_URL" "HEAD:refs/heads/main"
remote_rev="$(git ls-remote "$REMOTE_URL" refs/heads/main | cut -f1)"
if [ "$remote_rev" != "$mirror_rev" ]; then
    echo "❌ 推完回读：远端 refs/heads/main = ${remote_rev:-（没有这个 ref）}，而刚造的那颗是 ${mirror_rev}"
    echo "   远端未被改动，或改动未知——先去远端核对，再决定重推。"
    exit 1
fi
echo "✅ 已推成单 commit 镜像，且远端回读一致：$REMOTE_URL 的 main = ${remote_rev}"
echo "   ⚠️ 这条通路今天仍然没被验证：本机能验的只有 yml 与脚本的形状（test_release_gate.py W 组、"
echo "   test_windows_delivery.py R 组），真产物要等两台 runner 各跑完一次才算。"

# ── 4. tag：桌面端交付与 Release 的扳机（`--release` 才做）──────────
# workflow 只认两种触发：手动 dispatch 与 `v*` tag。不推 tag 它就永远不动，
# 而"通路存在"与"通路跑过"是两件事（本仓那条老律）——这一步就是为了把后者变成可观察的。
# 回读的口径与上面一致：**tag 推上去之后回远端确认那个号真的在那儿**，不确认就不算推。
if [ "$DO_RELEASE" -eq 1 ]; then
    git -C "$staging/tree" tag "$tag_name"
    GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh} -o ServerAliveInterval=20 -o ServerAliveCountMax=6" \
        git -C "$staging/tree" push --force "$REMOTE_URL" "refs/tags/${tag_name}"
    remote_tag="$(git ls-remote "$REMOTE_URL" "refs/tags/${tag_name}" | cut -f1)"
    if [ "$remote_tag" != "$mirror_rev" ]; then
        echo "❌ 回读 ${tag_name}：远端 = ${remote_tag:-（没有这个 tag）}，刚打的却是 ${mirror_rev}"
        echo "   tag 没落上去 ⇒ 那条监听 v* 的 workflow 不会被触发。远端未改动或改动未知，先核对再重来。"
        exit 1
    fi
    echo "🏷️  ${tag_name} 已落在远端并回读一致 ⇒ 那条监听 v* 的 workflow 会被这次 tag 触发"
    echo "   ⏳ 但要看到红绿得去 Actions 页面：本机 gh 未登录，脚本读不到 runner 的日志；"
    echo "   而「成功」的定义不是那条绿，是 ${publish_feed} 那个地址上能匿名下到清单里那几个文件。"
fi
