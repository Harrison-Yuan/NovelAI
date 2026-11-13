#!/bin/bash
# 把这棵树推成 GitHub 上的**单 commit 镜像**（上线清单 L0-4：Windows 交付需要一台 Windows 机器）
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
#   bash scripts/mirror_to_github.sh --remote <git-url> --push     # 真推
# ⚠️ 默认**不推**：把一个仓交给另一个云是不可逆动作，必须显式批准。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

REMOTE_URL=""
DO_PUSH=0

while [ $# -gt 0 ]; do
    case "$1" in
        --remote) REMOTE_URL="${2:-}"; shift 2 ;;
        --push) DO_PUSH=1; shift ;;
        *) echo "❌ 不认识的参数：$1（用法见文件头）"; exit 2 ;;
    esac
done

if [ -z "$REMOTE_URL" ]; then
    echo "❌ 没给 --remote。这一步不许有一个默认远端：写死一个 URL 等于替下一个人在决定'交给哪个云'。"
    exit 2
fi

PY="$PROJECT_ROOT/backend/.venv/bin/python"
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

# ── 2. 造那**一个** commit（先有 git 仓，判据才问得出问题）──────────
cd "$staging/tree"
git init -q
git add -A
git -c user.name="mirror" -c user.email="mirror@localhost" \
    commit -q -m "单 commit 镜像：源仓 ${head_rev}（${head_subject}）+ 工作区改动

内容 = \`git ls-files --cached --others --exclude-standard\` 的清单（跟踪的 + 未被规则挡住的），
文件**内容**取自工作区（未 commit 的修改也在里面）。相对 ${head_rev}：
  与 HEAD 不同的 ${dirty_count} 个文件、未跟踪而一并推出的 ${extra_count} 个文件。
历史在 gitee 那个远端；这个仓只用来让一台 Windows 机器替我们跑一次构建。"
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
                         capture_output=True, text=True)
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
echo "   ⚠️ 这条通路今天仍然没被验证：本机能验的只有 yml 的形状（test_release_gate.py W 组），"
echo "   真产物要等 Windows runner 跑完那次才算。"
