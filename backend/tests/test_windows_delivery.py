"""W 组（launch-checklist v6.2）：把 Windows 交付那一口需要的前提钉成机器检查。

下面各组，各自都不是修辞（不写条数：这条律见 launch-checklist v6.2，计数总会比正文先过期）：

① `shell_variable_swallow_gaps` —— bash 里 `$name` 紧跟一个非 ASCII 字符时，**那个字符会被吃进变量名**。
   本仓的脚本注释全是中文，于是 `$out_dir（产物目录）` 念出来是**空**——脚本没开 `set -u`
   （打包脚本只有 `set -e`），所以既不崩也不报错：报告里那一格从此是空白，而它看起来完全正常。
   实测这一族在本仓有 10 处（`build-electron.sh` 3 处、`deploy-auth.sh` 5 处、其余 2 处），
   其中一条正好在 P 组那句"产物要有产地"自己念出来的那行上。⇒ 修法只有一个：写成 `${name}`。

② `windows_workflow_gaps` —— Windows 交付的唯一正确形状是**在一台真 Windows 机器上原生产出**
   （照 HGhub：`runs-on: windows-latest` + 原生构建，全仓零 wine、零 `--win`）。
   这条不判"有没有 workflow"（那属"没人走的通路等于没有那条通路"那一族，见文件头），
   它判的是：凡是要交 Windows 安装包的那一步，**必须落在 Windows runner 上**，
   且不许走 wine，也不许绕开 `scripts/build-electron.sh` 另拼一套打包命令。

③ 平台分支不许写死 mac/unix 那一半：`venv_python` / `tool_command` / `BACKEND_BINARY_NAME`
   三个产地各钉一次，且钉"在 win32 上它们真的换了一套读数"（这是本口唯一能在 mac 上验 Windows 行为的地方）。

④ `scripts/mirror_to_github.sh` —— Windows runner 在 GitHub 上，而远端只有 gitee，
   所以要先有一面 GitHub 镜像。这口交出去的是**没有历史的单 commit**，
   于是"这棵树对应哪次 commit"全押在那句说明上：说明必须报出源仓 HEAD，
   并报出这棵树比那次 HEAD 多了什么（搬运取的是工作区，未 commit 的改动跟着走）。
   推之前还要对**将要推出去的那棵树**核一次门禁——对本仓 index 核等于没核，
   因为"摘出跟踪"恰恰只改了 index。

⑤ R 组（v6.3 定形，2026-11-25 换介质：桌面交付做成"打个 tag 就自动出可下载的产物"）——
   这一口那几条判据各自钉一件事，且**能用行为判的都做成行为判**（在 tmp 里造一棵假树、
   真跑那段 bash / 那段 node，读它的退出码与输出）：
   · 一个 `v*` tag 只能有**一条** workflow 接着（两条通路各传一次同一个下载源，后写的覆盖前写的）；
   · 对外那句"能下到"必须有**匿名读数**兜着：发布面上判仓的可见性，换介质之后判下载源
     （没开公开读 = 传得上去而用户读到 403，而 CI 全绿——同一件事换了个问法）；
   · 签名只认**产物写的读数**：`SIGNING.json` 不在、字段不是 signed/unsigned、
     配了证书却读成 unsigned，三种都要红；
   · **该交出去哪些文件**的产地是更新索引本身（`latest*.yml` 的 `files:` 与 `blockMapSize`），
     对外清单由真产物生成，两处都不许手抄；
   · 自动更新装新版之前必须等到后端进程**真退出**（`stop()` 说的是"下过命令"）。

⑥ 时间戳当身份（第七次真跑）—— 那台机器的 `datetime.now()` 只有系统 tick（≈15.6 ms）的粒度，
   `%f` 是格式不是分辨率。本机是 ns 级钟 ⇒ 这类假设在 mac 上**永远绿**，
   所以这一族既要把粗钟搬进来判一次（`conftest.windows_tick_clock`），
   也要一条静态封条拦住第三个自己拼 µs 身份的地方。
"""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Dict, List, Optional

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release_gate.py"
BUILD_SCRIPT = ROOT / "scripts" / "build-electron.sh"
DESKTOP_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
MIRROR_SCRIPT = ROOT / "scripts" / "mirror_to_github.sh"
PREFLIGHT_SCRIPT = ROOT / "scripts" / "ci-preflight.sh"
VERDICT_SCRIPT = ROOT / "scripts" / "ci-signing-verdict.sh"
COLLECT_SCRIPT = ROOT / "scripts" / "ci-collect-artifacts.sh"
MERGE_MAC_SCRIPT = ROOT / "scripts" / "ci-merge-mac-update-yml.mjs"
# 2026-11-25 换介质：产物不再由 electron-builder 贴到 GitHub Release，改成这一格传上下载源。
# `ci-ensure-publish-tag.sh`（在发布面建 tag）与 `ci-release-notes.sh`（写 Release 正文）
# 随介质一起去掉了 —— 下载源上既没有"挂 Release 的 ref"，也没有"一条 Release 的正文"。
PUBLISH_SCRIPT = ROOT / "scripts" / "ci-r2-publish.mjs"
UPDATE_INDEX_MODULE = ROOT / "scripts" / "ci-update-index.mjs"
#: 官网源码树的根。2026-12-14 起本仓不再跟踪 `frontend-web/`（`/frontend-web/` 已忽略），
#: 官网住在自己的仓里；`NOVELAI_WEB_ROOT` 指过去，下面那条同源对账就照旧跑。
WEB_ROOT = Path(os.environ.get("NOVELAI_WEB_ROOT") or (ROOT / "frontend-web"))
WEB_DOWNLOAD_PAGE = WEB_ROOT / "src" / "pages" / "DownloadPage.tsx"
WEB_LEGAL = WEB_ROOT / "src" / "legal" / "siteLegal.ts"
WEB_RELEASE_LIB = WEB_ROOT / "src" / "lib" / "desktopRelease.ts"


def _web_tree_is_authoritative() -> bool:
    """官网这棵树是否由本仓/官网仓明确提供（只看目录在不在会被残留文件骗过去）。"""
    if not (WEB_ROOT / "src").is_dir():
        return False
    if os.environ.get("NOVELAI_WEB_ROOT"):
        return True
    tracked = subprocess.run(
        ["git", "ls-files", "--", "frontend-web/src"],
        cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return tracked.returncode == 0 and bool(tracked.stdout.strip())
UPDATER_JS = ROOT / "frontend-electron" / "electron" / "updater.js"
BACKEND_MANAGER_JS = ROOT / "frontend-electron" / "electron" / "backend-manager.js"
PACKAGE_JSON = ROOT / "frontend-electron" / "package.json"

# 与上面 import 的是同一份门禁模块（本仓已有先例：test_outline_view.py 就从
# tests.test_asset_unreadable import 判据本体）——判据只有一个产地，这里不重新 load 一遍。
from tests.test_release_gate import (  # noqa: E402
    _build_script_code,
    _gate_checks_table,
    _isolate_ledger,
    gate,
)


def _tracked_shell_files(repo: Path = ROOT) -> List[str]:
    out = subprocess.run(["git", "ls-files", "-z", "--", "*.sh"], cwd=str(repo),
                         capture_output=True)
    return sorted(n.decode() for n in out.stdout.split(b"\0") if n.strip())


def _bash(script: Path) -> subprocess.CompletedProcess:
    """跑一段 bash 并把输出按 utf-8 取回来（用的是 `_bash_exe()` 选出的那把，不是 PATH 第一个）。

    ⚠️ 这里必须显式 `errors="replace"`：被吞进变量名的那一串是残缺的 UTF-8，
    bash 报错时会把那半个字节直接写进 stderr，默认严格解码会炸在解码上而不是炸在断言上
    （实测：`UnicodeDecodeError: 0xef` ——看似的工具问题，其实正是被测的那个 bug 的形状）。
    """
    return subprocess.run([_bash_or_skip(), str(script)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def _bash_version() -> str:
    out = subprocess.run([_bash_exe(), "--version"], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    return (out.stdout or out.stderr).splitlines()[0] if out.stdout or out.stderr else "bash ?"


#: `{候选路径: 它的 `--version` 读数}`，顺序 = PATH 顺序。跑一次缓存住（每个候选都要 exec 一次）。
_BASH_ANSWERS: Optional[Dict[str, str]] = None


def _bash_answers() -> Dict[str, str]:
    global _BASH_ANSWERS
    if _BASH_ANSWERS is None:
        answers: Dict[str, str] = {}
        for cand in _bash_candidates():
            out = subprocess.run([cand, "--version"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace")
            answers[cand] = (out.stdout or "") + (out.stderr or "")
        _BASH_ANSWERS = answers
    return _BASH_ANSWERS


def _picked_bash(answers: Optional[Dict[str, str]] = None) -> Optional[str]:
    """PATH 顺序里第一把**真** GNU bash；一把都没有 ⇒ None（不退回桩）。"""
    return gate.gnu_bash_from(_bash_answers() if answers is None else answers)


def _bash_or_skip() -> str:
    """这一族判据要用的那把 bash。拿不到 GNU bash ⇒ **skip 并念出候选清单**，不是拿桩跑一遍。

    产地是 v1.0.4 那发 Windows 的四条红：那台机器 PATH 第一个 `bash` 是
    `C:\\Windows\\System32\\bash.exe`（WSL 启动器，镜像没装发行版时只念一句 UTF-16 的消息），
    真 bash 排在后面 ⇒ 四条红的全是**工具拿错了**，不是脚本坏了。
    ⚠️ 为什么不退回第一个：退回桩 = 拿桩当真 bash 跑，那四条就变成四句莫名其妙的红（上一发的形状）；
    也不许悄悄放宽成"读不出来就算过"。skip 会被门禁的「判不了 N 条」点名（skipped ≠ passed），
    而**真正该红的是** `test_the_bash_this_lane_runs_is_a_real_gnu_bash`——那条不 skip。
    """
    picked = _picked_bash()
    if picked:
        return picked
    answers = _bash_answers()
    first = next(iter(answers)) if answers else "（PATH 上扫不到 bash）"
    pytest.skip(
        f"这台机器问不到 GNU bash：候选={ {k: gate.collapse_nuls(v, 60) for k, v in answers.items()} }"
        f"、PATH 第一个={first!r} ⇒ 这一族'真跑 bash'的判据在这台机器上判不了，"
        "不是通过；环境缺前提由 `test_the_bash_this_lane_runs_is_a_real_gnu_bash` 红出来")


def _bash_exe() -> str:
    """给**读数**用的那把 bash（红话里不许 skip，所以这里必须有值可念）。"""
    picked = _picked_bash()
    if picked:
        return picked
    return _first_bash_candidate()


def _first_bash_candidate() -> str:
    cands = _bash_candidates()
    return cands[0] if cands else "bash"


def _bash_candidates() -> List[str]:
    """PATH 上**按顺序**扫到的每一个 `bash`（Windows 要连着 `PATHEXT` 的扩展名一起认）。

    为什么不能只用 `shutil.which`：它只给第一个命中，而"第一个命中是谁"恰恰是这条判据的**全部信息**
    （v1.0.4 那发 Windows 读数：第一个是 `C:\\Windows\\System32\\bash.exe`（WSL 启动器），
    而 Git 的那个排在后面 ⇒ 只报第一个会念成"这台机器有 bash"，只报个数会念成"用错了哪一个"）。
    """
    names = ["bash"]
    if os.name == "nt":
        # `PATHEXT` 在 Windows 上**恒以分号分隔**（与 `PATH` 的 `os.pathsep` 不是同一个分隔符）
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e]
        names = ["bash" + e.lower() for e in exts] + names
    found: List[str] = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        for name in names:
            cand = Path(entry) / name
            if cand.is_file() and os.access(cand, os.X_OK):
                found.append(str(cand))
                break
    return found


def _machine_note(path: Optional[Path] = None) -> str:
    """把"这台机器"的四件事挤进红话：**行尾、那台 bash 的版本、它是哪个文件、盘上的前几个字节**。

    第九次真跑那 6 条 `test_windows_delivery.py` 红我只拿到名字与一句断言，
    而它们全是"真跑 bash / 真跑 git"的判据——同一个形状既可能是脚本被写成了 CRLF、
    也可能是那台 bash 不认某个旗标、还可能是 PATH 上没有 bash。三种病的修法完全不同，
    一句 `SyntaxError` 分不出来 ⇒ 读数必须自己把这几样带回来，不然又是一轮猜测。

    ⚠️ 第十次补的是我当时漏掉的那一种：**PATH 上有 bash，但那不是 bash**。
    v1.0.4 那发 Windows 的四条红只念出 `stdout="W\\x00i\\x00n\\x00…"`，因为红话里只有版本号、
    没有"这个版本字符串是从哪个文件来的"——而 `C:\\Windows\\System32\\bash.exe` 是 WSL 启动器，
    它的 `--version` 根本不报版本。⇒ 产地那一维现在单独成格（`bash_lane_gaps` 判的就是它）。
    """
    head = ""
    if path is not None:
        try:
            raw = path.read_bytes()[:48]
            head = f"、盘上 `{path.name}` 的前 48 字节={raw!r}（含 CR={b'\\r' in raw}）"
        except OSError as exc:
            head = f"、盘上读不到 `{path.name}`（{exc}）"
    cands = _bash_candidates()
    where = (f"bash={cands[0] if cands else '（PATH 上扫不到）'}、候选 {len(cands)} 个、"
             f"选用={_bash_exe()}")
    return (f"〔linesep={os.linesep!r}、{os.name}、"
            f"{gate.collapse_nuls(_bash_version())}、{where}{head}〕")


def _write_lf(path: Path, text: str) -> Path:
    """写**给 bash / git 消费**的文件必须钉行尾（v6.3，第九次真跑）。

    `write_text` 与 `open(..., "w")` 默认 `newline=None`，其语义是"写的时候把 `\\n` 换成
    `os.linesep`"：mac 上那恰好就是 `\\n`，所以本机的每一次绿都不算数；Windows 上
    `set -euo pipefail` 会变成 `set -euo pipefail\\r`，bash 报的是"invalid option"，
    而红话念出来像代码坏了。写完之后**当场读字节**——这一半在 runner 上才是真判据。
    """
    path.write_text(text, encoding="utf-8", newline="\n")
    raw = path.read_bytes()
    assert b"\r" not in raw, (
        f"夹具写出去的文件带了 CR：`{path.name}` {_machine_note(path)}"
        "——那不是脚本坏了，是这台机器的行尾被 `write_text` 顺手换掉了（出路：`newline=\"\\n\"`）")
    return path


def test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name(tmp_path: Path) -> None:
    """① 的**行为**判据：不是我以为，是这台机器上的 bash 真这么干——而"这台"只是一个读数。

    没有这一格，另外两条都只是"读代码读出来的说法"——而这一族 bug 的症状恰恰是
    "脚本照常跑完、只有一格念出空白"，肉眼永远不会把它当成 bug。

    ⚠️ 第八次真跑（Windows runner）念回来的就是本条：`这台 bash 不再吞变量名了`。
    那一头的 Git Bash 没有把 `（` 的字节吞进变量名 ⇒ **前提在那台机器上不存在**，
    而判据把"病灶没复现"报成了病灶——红在自己写的那句道理上（本仓那条律不许破）。
    ⇒ 于是这一族里与机器无关的两格放在最前面，两边都真跑、真断：
      · 修好的写法 `${name}（…）` 必须念回 `[AINovel（tail）]`；
      · 真正挡住交付的是**形状**判据 `shell_variable_swallow_gaps`（纯文本，不依赖任何 bash）。
    "旧写法吞不吞"按这台机器的读数分岔：吞 ⇒ 断下病灶的形状；不吞 ⇒ 明说这一半在这台机器
    **判不了**并带上那台 bash 的版本号。`skipped` 不是 `passed`：读数里不许把"没验"洗成"已验"。
    """
    # 与机器无关：正确写法在两边的 bash 上都必须念对（这条不许被下面的分岔带走）
    script = _write_lf(tmp_path / "p.sh",
                       'set -euo pipefail\nname="AINovel"\necho "[${name}（tail）]"\n')
    fixed = _bash(script)
    assert fixed.returncode == 0 and fixed.stdout.strip() == "[AINovel（tail）]", (
        f"修好的写法在那台 bash 上没念对：stdout={fixed.stdout!r} stderr={fixed.stderr!r}"
        f"{_machine_note(script)}")

    _write_lf(script, 'set -euo pipefail\nname="AINovel"\necho "[$name（tail）]"\n')
    with_error = _bash(script)
    if with_error.returncode == 0 and "unbound variable" not in with_error.stderr:
        pytest.skip(
            f"这台 bash 没把非 ASCII 字节吞进变量名（读数 {with_error.stdout!r}，"
            f"{_machine_note(script)}）⇒ 「旧写法会炸」这一半在这台机器上判不了，不是通过。"
            "与机器无关的那两格在上面已经真跑过；挡住交付的是形状判据 `shell_variable_swallow_gaps`。")
    assert with_error.returncode != 0 and "unbound variable" in with_error.stderr, (
        f"这台 bash 说它不吞变量名，那本组判据的前提要重测：{with_error.stderr!r}")

    # 没开 `set -u` 时（本仓的打包脚本就是这种）同一个错误**不报错，只念空**
    quiet = _write_lf(tmp_path / "q.sh",
                      'name="AINovel"\necho "产物目录: $name（本次）"\n')
    silent = _bash(quiet)
    assert silent.returncode == 0, "它不该崩——它静默"
    # 断言的是**那一格没了**，不是它变成了什么样子：被吃进去的是 `（` 的头一个字节，
    # 剩下的两个字节是残缺 UTF-8，念出来是替换符。想断"变成空字符串"会断在一个假前提上。
    assert "AINovel" not in silent.stdout, (
        f"实测读数是 {silent.stdout!r}：变量的值没被念出来，这就是那一格空白长什么样"
    )
    assert "产物目录:" in silent.stdout, "行还在（所以人看得见它、看不出它坏了）"


def test_the_shell_swallow_check_fires_on_the_real_shape(tmp_path: Path) -> None:
    """①的判据本体：阳性（`$name（`）报、修好的写法（`${name}（`）不报、ASCII 后随不报。

    四个文件同时进一份仓——`ok-brace.sh` 与 `ok-ascii.sh` 是**误报的一半**：
    把 `${name}（` 也判成违规，就等于判死唯一正确写法，第二天就会有人把这条关掉。
    """
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "bad.sh").write_text('echo "a $x（b）"\n', encoding="utf-8")
    (tmp_path / "ok-brace.sh").write_text('echo "a ${x}（b）"\n', encoding="utf-8")
    (tmp_path / "ok-ascii.sh").write_text('echo "a $x/b $x, c"\n', encoding="utf-8")
    (tmp_path / "comment.sh").write_text('# 注释里的 $x（不会被念出来）\n', encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    gaps = gate.shell_variable_swallow_gaps(tmp_path)
    assert [g.split(":")[0] for g in gaps] == ["bad.sh"], gaps
    assert "$x" in gaps[0] and "改成 `${x}`" in gaps[0], gaps[0]


def test_no_shell_script_in_the_repo_borrows_a_non_ascii_character_into_a_name() -> None:
    """①的实测那一半：全仓 `*.sh` 今天必须干净，而且**扫描面本身**也要钉住。

    本口实测抓到 10 处（含 `build-electron.sh:297` 那处——它正好在 P 组新加的"本次产出的
    安装包"报告行上：脚本一直在念 `产物目录: ` 后面跟着空气）。
    """
    files = _tracked_shell_files()
    assert len(files) >= 8, f"扫描面缩小了（只找到 {len(files)} 个 .sh）：这条判据要看全仓"
    assert gate.shell_variable_swallow_gaps(ROOT) == [], (
        "有脚本把中文吞进了变量名：那一格会静默念出空白。改成 ${name}"
    )


#: v1.0.4 那发 Windows 读数里那句 `bash --version` 的形状（**句子来自作者贴回的两处读数**：
#: `stdout="Wi ndo ws Subsys…"` 那串每字符之间夹一个 NUL，而那条
#: `curl 桩没被这台 bash 认出：Windows Subsystem for Linux has no installed distrib…`
#: 把整句话补齐了）。它就是 UTF-16LE 的 ASCII 串按 utf-8 解码的结果。
_WSL_STUB_SENTENCE = "Windows Subsystem for Linux has no installed distributions."
_WSL_STUB_READING = _WSL_STUB_SENTENCE.encode("utf-16-le").decode("utf-8")
#: 同一个串**进过 pytest 的 repr** 之后的形状——`suite_tail` 读到的那行文本是这一种：
#: NUL 不再是字节，而是 `\x00` 这四个字符。作者贴回的原文正是这种，所以预算也是被它吃干的。
_WSL_STUB_ESCAPED = "".join(c + "\\x00" for c in _WSL_STUB_SENTENCE)
#: Windows runner 上 PATH 里那两个 bash 的真实位置（第一个命中就是判据拿到的那一个）
_WSL_STUB_BASH = "C:\\Windows\\System32\\bash.exe"
_GIT_BASH = "C:\\Program Files\\Git\\bin\\bash.exe"


def test_the_bash_this_lane_runs_is_a_real_gnu_bash() -> None:
    """这一族"真跑 bash"的判据，用的必须是 GNU bash——先把工具问清，红才有意义。

    ⚠️ 判的是"**选用**的那一把"，不是"PATH 第一个"。v1.0.4 那发 Windows 上第一个是
    `C:\\Windows\\System32\\bash.exe`（WSL 启动器）而真 bash 排在后面——那种机器**不该红**，
    因为判据已经改用真 bash 了。该红的是"这台机器一把 GNU bash 都问不到"：
    那是**环境缺前提**，而缺前提不许读成通过，也不许读成病灶（那四条会集体变成莫名其妙的红）。
    接线本身也钉一次：`_bash_or_skip()` 必须等于 `gnu_bash_from` 的答案。

    这一条在 mac 上必然绿，所以它**本机不算数**；它的靶子在 Windows runner 上。
    """
    answers = _bash_answers()
    picked = _picked_bash(answers)
    assert picked, (f"这台机器问不到任何一把 GNU bash：候选={list(answers)}、各自读数="
                    f"{ {k: gate.collapse_nuls(v, 80) for k, v in answers.items()} }、"
                    f"PATH 第一个={_first_bash_candidate()!r} ⇒ 这一族判据没有靶子（不是通过）")
    assert _bash_or_skip() == picked, f"选用={_bash_or_skip()} 而该用={picked}：判据拿错了工具"
    # 产地仍然要有人念：PATH 第一个不是真 bash 时，`bash_lane_gaps` 那句话就是下一发的线索
    lanes = gate.bash_lane_gaps(list(answers), _bash_version())
    if lanes:
        assert picked not in list(answers)[:1], lanes[0]


#: 判据里**不许再出现**的写法：向 PATH 直接要一个叫 bash 的东西（那在 Windows runner 上是桩）。
#: 两条 needle 都拼出来写：判据自己的说明里不留那个字面形状，否则这条会红在自己写的道理上。
_BARE_BASH_NEEDLE = '["' + 'bash", '
_BASH_ARGV0 = "[" + "_bash_or_skip(), "
#: 这一族执行点的**个数**下限：语法两格（yml 与 scripts/）、产物对账、变量吞字节、
#: curl 桩那一族的可达性与诊断两处。不写死上限——计数总比正文先过期。
_BASH_LANE_SITES = 7


def test_no_judgment_borrows_the_first_bash_on_path_anymore() -> None:
    """本文件里不许再有"直接向 PATH 要 bash"的执行点：一律经 `_bash_or_skip()`。

    v1.0.4 那发 Windows 的四条红就是这么来的（PATH 第一个是 WSL 启动器）。
    这条是**防漂**的封条：接线一旦被改回去，本机照样全绿（mac 的 PATH 第一个就是真 bash），
    只有下一发 Windows 会红——那正是本仓最贵的一种"本机绿 ≠ 声明生效"。
    ⚠️ 只看非 `#` 开头的行，且两条 needle 都是拼出来的（见上）。与 `release.yml` 那两条同族。
    """
    lines = [ln.strip() for ln in Path(__file__).read_text(encoding="utf-8").splitlines()]
    code = [ln for ln in lines if not ln.startswith("#")]
    offenders = [ln for ln in code if _BARE_BASH_NEEDLE in ln]
    assert not offenders, f"这些执行点又直接向 PATH 要 bash 了：{offenders}"
    wired = [ln for ln in code if _BASH_ARGV0 in ln]
    assert len(wired) >= _BASH_LANE_SITES, (
        f"经 `_bash_or_skip()` 的执行点只剩 {len(wired)} 处（下限 {_BASH_LANE_SITES}）："
        "射程缩了就意味着某一族又回到了'拿 PATH 第一个当真 bash'")


def test_a_machine_without_gnu_bash_gets_skipped_not_the_stub(monkeypatch) -> None:
    """问不到 GNU bash 的那台机器：这一族**skip 并念出候选**，不许拿 WSL 桩跑一遍再红。

    这条是接线的一半，另一半在上面那条里。少了它，"`_bash_or_skip` 拿不到就退回第一个"
    这种写法今天照样绿——而那正是 v1.0.4 那发四条莫名其妙的红的来源。
    """
    monkeypatch.setattr(sys.modules[__name__], "_bash_answers",
                        lambda: {_WSL_STUB_BASH: _WSL_STUB_READING})
    with pytest.raises(pytest.skip.Exception) as caught:
        _bash_or_skip()
    reason = str(caught.value)
    assert "GNU bash" in reason and "System32" in reason and "bash.exe" in reason, reason
    assert "不是通过" in reason, reason
    assert "test_the_bash_this_lane_runs_is_a_real_gnu_bash" in reason, reason


def test_the_bash_lane_judges_the_stub_and_the_real_thing_apart() -> None:
    """`bash_lane_gaps` 的三向，缺一向就会红在道理上：
    真 GNU bash ⇒ 不报（误报的一半）；WSL 桩 ⇒ 恰报一条并点到产地；
    PATH 上根本没有 bash ⇒ 报"没有靶子"，而不是拿一句 `bash ?` 冒充读数。
    """
    assert gate.bash_lane_gaps(
        ["/bin/bash"], "GNU bash, version 5.2.15(1)-release (x86_64-apple-darwin23.0)") == []

    gaps = gate.bash_lane_gaps([_WSL_STUB_BASH, _GIT_BASH], _WSL_STUB_READING)
    assert len(gaps) == 1, gaps
    assert _WSL_STUB_BASH in gaps[0], gaps[0]
    assert "GNU bash" in gaps[0] and _WSL_STUB_SENTENCE in gaps[0], gaps[0]
    # 折叠必须**发生在读数里**：NUL 留在里面等于把预算烧在看不见的字节上
    assert "\x00" not in gaps[0] and "UTF-16" in gaps[0], gaps[0]

    empty = gate.bash_lane_gaps([], "bash ?")
    assert len(empty) == 1 and "没有靶子" in empty[0], empty


def test_the_bash_lane_picks_the_real_one_and_never_falls_back_to_the_stub() -> None:
    """`gnu_bash_from` 的三个形状：桩在前真在后 ⇒ 选真那把；全是桩 ⇒ None（**不许退回第一个**）；
    两把都真 ⇒ 按给进来的顺序取第一把（runner 上装了两套时读数不许漂）。
    """
    assert gate.gnu_bash_from({_WSL_STUB_BASH: _WSL_STUB_READING,
                               _GIT_BASH: "GNU bash, version 5.2.15(1)-release"}) == _GIT_BASH
    assert gate.gnu_bash_from({_WSL_STUB_BASH: _WSL_STUB_READING}) is None
    assert gate.gnu_bash_from({}) is None
    assert gate.gnu_bash_from({"/bin/bash": "GNU bash, version 3.2.57(1)-release",
                               "/usr/local/bin/bash": "GNU bash, version 5.2.15(1)-release"}
                              ) == "/bin/bash"


def test_both_nul_shapes_get_folded_and_plain_text_does_not() -> None:
    r"""`collapse_nuls` 的两路一止：真 NUL 字节折、`\x00` 转义串也折，普通文本**一个字都不许动**。

    ⚠️ 这一格是先红过一次的账：我第一版只认字节那一路，于是预算那条测试
    `assert "\x00" not in 读数` **恒真**（读数里躺的是四字符转义，不是字节）——
    判据说没问题，窗口照样被吃干。⇒ 两种形状都得有断言，且必须断**折完念得出那句话**。
    """
    folded_bytes = gate.collapse_nuls(_WSL_STUB_READING)
    folded_repr = gate.collapse_nuls(_WSL_STUB_ESCAPED)
    for folded in (folded_bytes, folded_repr):
        assert _WSL_STUB_SENTENCE in folded, folded
        assert "UTF-16" in folded, folded
    assert "\x00" not in folded_bytes and "\\x00" not in folded_repr, (folded_bytes, folded_repr)
    # 止：不误伤。折叠是个**标注**，不是清洗——普通读数进去必须原样出来
    plain = "AssertionError: 产物少了一个：NovelAI Setup 1.0.4.exe"
    assert gate.collapse_nuls(plain) == plain


def test_a_utf16_reading_does_not_eat_the_budget_for_invisible_bytes() -> None:
    """一条 UTF-16 的红不许把 `stderr=` 与机器附注挤出读数（v1.0.4 那发就是被挤掉的）。

    夹具的两半都有产地：`stdout=` 那一串是上面那个**进过 repr 的真形状**，断言文本与机器附注是
    本仓 `test_a_non_ascii_character_after_a_variable_…` 那格的模板（`:153-155`）。
    判的是**来路**而不是"名字在不在"：`bash=` 那一维原先根本进不了 110 字的窗口。
    """
    note = "〔linesep、nt、WSL bash、bash=" + _WSL_STUB_BASH + "、候选 2 个〕"
    body = ("AssertionError: 修好的写法在那台 bash 上没念对：stdout=\""
            + _WSL_STUB_ESCAPED + "\" stderr='' " + note)
    line = ("FAILED tests\\test_windows_delivery.py::"
            "test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name - " + body)
    # 三个产地**都**喂进真形状：点名那一栏、`判不了` 那一栏、`收尾` 那三行
    skip_line = ("SKIPPED [1] tests\\test_windows_delivery.py:639: curl 桩没被这台 bash 认出："
                 + _WSL_STUB_ESCAPED)
    reading = "\n".join((line, skip_line,
                         "1 failed, 2473 passed, 1 skipped in 387.72s (0:06:27)"))
    tail = gate.suite_tail(reading, "", 1)
    assert "\\x00" not in tail, tail
    assert tail.count("UTF-16") >= 3, f"三个产地里折叠出现的次数：{tail.count('UTF-16')}\n{tail}"
    assert "bash=" + _WSL_STUB_BASH in tail, tail
    assert "1 failed, 2473 passed" in tail, tail

    # 兜底那一支（捞不到 FAILED 行 ⇒ 退回最后十二行）也得有读者，否则"每个产地都折"
    # 这句写出来的话只覆盖了三个产地里的三个
    fallback = gate.suite_tail("WARN " + _WSL_STUB_ESCAPED + "\n1 failed, 2 passed in 1s", "", 1)
    assert "\\x00" not in fallback, fallback
    # 第二层兜底（`f` 没生效 ⇒ 认 FAILURES 段标题）里那句 `收尾` 同样要折
    by_section = gate.suite_tail("________ test_the_one_that_is_red ________\nWARN "
                                 + _WSL_STUB_ESCAPED + "\n1 failed in 1s", "", 1)
    assert "取自 FAILURES 段标题" in by_section, by_section
    assert "\\x00" not in by_section, by_section


def _win32_readings(monkeypatch) -> Dict[str, str]:
    """在 mac 上把这台机器**冒充**成 win32，读那几个产地的输出。

    这是本口唯一能验 Windows 行为的手段——它验的不是"Windows 上真的能跑"，
    而是"分支确实换了一套值"，而那正是原来会静默走错的那一格。
    ⚠️ `tool_command` 现在**不猜扩展名**，它问这台机器的 PATH/PATHEXT（`locate`）。
    冒充另一台机器时不能拿 mac 的 PATH 冒充（那会把"问到了什么"变成假读数），
    所以这里注入的是"那台机器会怎么答"——注意这是**夹具**，不是对 runner 的声称：
    真机上 npm/uv 各自叫什么，现在由那台机器当场回答（第五次真跑的读数说明它们**不是一种形状**）。
    """
    monkeypatch.setattr(gate.sys, "platform", "win32")

    def answers(name: str) -> str:
        return f"{name}.cmd" if name in ("npm", "npx", "pnpm", "yarn") else f"{name}.exe"

    return {
        "venv": str(gate.venv_python()),
        "npx": " ".join(gate.tool_command("npx", locate=answers)),
        "pnpm": " ".join(gate.tool_command("pnpm", locate=answers)),
        "uv": " ".join(gate.tool_command("uv", locate=answers)),
    }


def test_tool_command_asks_the_machine_for_the_extension_instead_of_guessing_it() -> None:
    """Windows 上那条命令叫什么，必须由**那台机器**回答（第五次真跑的读数打的脸）。

    产地：门禁死在 `FileNotFoundError: [WinError 2]`，而 `gate_test_suites` 的第一条命令是
    `tool_command("uv") + ["lock", "--check"]` = **`uv.cmd`**——旧代码那张表
    （"npm/pnpm/npx/uv 都发 `.cmd` 垫片"）是文档印象：`npm`/`npx` 确实是 Node 装的 `.cmd`，
    而 `uv` 是 astral-sh/setup-uv 放的**原生 exe**。两种形状混成一张表，就是必红一次。
    ⇒ 现在代码里**没有那张表**：`shutil.which` 认 PATH 与 PATHEXT，它答什么就用什么。
    """
    assert gate.tool_command("uv", system="win32",
                             locate=lambda n: r"C:\tools\uv\0.9.9\uv.exe") == \
        [r"C:\tools\uv\0.9.9\uv.exe"], "uv 是 exe，不是 cmd：那次 WinError 2 就是这个形状"
    assert gate.tool_command("npx", system="win32",
                             locate=lambda n: r"C:\node\npx.cmd") == [r"C:\node\npx.cmd"], \
        "Node 那侧确实是 .cmd（旧表在这上面对过，别把它一起丢掉）"

    # 问不到 ⇒ 原样交出去，由 `_capture` 那句**点名命令**的红来接（绝不许在这里猜一个 .cmd
    # 然后崩：那正是"该说话的工具死了，说的话是 Python 栈"那一族）
    assert gate.tool_command("uv", system="win32", locate=lambda n: None) == ["uv"]

    # 非 win32 不改名。
    # ⚠️ 这一格我**第三次**犯同一个错，所以把错处写在代码旁边：第八次真跑红在
    # `venv_python()` 不传 `system=`，第九次真跑红在 `tool_command("npm")` 不传 `system=`
    # （第十次读数点名了它）。"两台的判据"里只要有一行沿用本机，那一行就只在**写下它的那台机器**
    # 上成立——它在另一台上读的是那台机器的 PATH/PATHEXT，Windows 上 `npm` 答 `npm.cmd`，
    # 于是 `== "npm"` 恒红，而且红的还是"这台的读数"，下一次照样看不出来。
    # 结论：本函数里**每一次** `tool_command` / `venv_python` 调用都必须显式带 `system=`；
    # 不许有"默认就是这台机器"的调用留在跨机判据里。
    assert gate.tool_command("uv", system="darwin", locate=lambda n: "不该被调用") == ["uv"]
    assert gate.tool_command("npm", system="darwin",
                             locate=lambda n: "不该被调用")[0] == "npm"


def test_a_tool_that_is_not_installed_names_itself_instead_of_throwing_a_traceback() -> None:
    """工具不在 ⇒ rc=127 + 一句"是哪一条命令"，不许把 traceback 抛穿 `main`。

    第五次真跑念回来的只有 `FileNotFoundError` 与一个行号；五条套件命令里到底哪一条找不到，
    **没有任何读数**——那等于下一次还要再来一轮。mac 上也能造这个条件（一个不存在的可执行名），
    所以这一格是真跑出来的行为判，不是字符串扫。
    """
    missing = "novelai-gate-no-such-tool-xyz"
    proc = gate._capture([missing, "--version"], cwd=ROOT)
    assert proc.returncode == 127, proc.returncode
    assert missing in proc.stderr, f"红话没点名是哪条命令：{proc.stderr!r}"
    assert "这台机器" in proc.stderr and "WinError 2" in proc.stderr, proc.stderr
    assert "tool_command" in proc.stderr, f"红话没给出路：{proc.stderr}"
    # stdout 也得是文字（不许 None 那一族回来）
    rc, out, err = gate._run([missing], ROOT)
    assert rc == 127 and isinstance(out, str) and isinstance(err, str), (rc, out, err)


def test_the_venv_and_tool_names_switch_on_the_platform_not_on_a_mac_default(monkeypatch) -> None:
    """③：三处硬编码里 python 侧的两处（venv 落点、外部工具名）在 win32 上必须换值。

    ⚠️ 断言按**形状**（父目录名 + 文件名）而不是整条字符串：本仓的判据不许反过来犯它抓的错——
    把 mac 的分隔符写死进断言，就等于在 Windows 上必挂的那一行上加一道"只能在一台机器上验"。
    ⚠️ 工具名那一半的口径变了（第五次真跑改的）：原先这里断言"win32 上一律 `.cmd`"，
    而那条**就是** runner 上 `uv.cmd` 报 WinError 2 的来源——代码里现在没有那张表，
    只有"问这台机器"。所以这一格断的是**分支换了一套值**（含 `uv` 那一半换成 exe），
    不是"某个扩展名永远对"；扩展名本身归下面那条 `locate=` 的判据管。
    """
    # ⚠️ 这两行**也必须注入**：第八次真跑（Windows runner）红的就是这一格——
    # 原先写的是 `gate.venv_python()`（不传 `system=`），于是"mac 那一行"读的是**这台机器**，
    # 在 Windows 上它交出 `Scripts\python.exe`，`parent.name == "bin"` 当场挂。
    # 一条"两台的值不一样"的判据，两台都得用假平台读；任何一行沿用本机，那一行就只在一台机器上成立。
    mac = {"venv": gate.venv_python(system="darwin"),
           "npx": gate.tool_command("npx", system="darwin")[0]}
    assert mac["venv"].parent.name == "bin" and mac["venv"].name == "python", mac["venv"]
    assert mac["npx"] == "npx", mac["npx"]

    win = _win32_readings(monkeypatch)
    venv = Path(win["venv"])
    assert venv.parent.name == "Scripts", venv
    assert venv.name == "python.exe", venv
    assert venv.parent.parent.name == ".venv", venv
    assert win["npx"] == "npx.cmd" and win["pnpm"] == "pnpm.cmd", win
    assert win["uv"] == "uv.exe", f"uv 与 Node 那几个垫片**不是一种形状**：{win['uv']}"


def test_a_missing_venv_fails_loud_instead_of_borrowing_the_system_python(monkeypatch,
                                                                         tmp_path: Path,
                                                                         capsys) -> None:
    """③的另一半（本口最该钉的一条）：venv 不在 ⇒ **红并说人话**，不许退回 `sys.executable`。

    原来 `return str(venv_py) if venv_py.exists() else sys.executable` 在 Windows 上是恒假分支
    （venv 装着，只是落在 `Scripts\\`），于是门禁一路用外部解释器跑完还全绿——
    直接违反作者那条"python 启动必须在 .venv 中"。变异检验：把那行退回旧写法，
    本条判据当场红（因为它钉的是"缺 venv 时 main 的读数"，不是"这台机器碰巧有 venv"）。
    """
    _isolate_ledger(monkeypatch, tmp_path)
    empty_backend = tmp_path / "backend"
    (empty_backend / ".venv").mkdir(parents=True)
    monkeypatch.setattr(gate, "BACKEND", empty_backend)
    monkeypatch.setattr(gate.sys, "platform", "win32")   # Windows 上的真实形状：没有 bin/python

    assert gate.main([]) == 1
    said = capsys.readouterr().out
    assert "没有这个虚拟环境" in said, said
    assert str(empty_backend / ".venv" / "Scripts" / "python.exe") in said, (
        "要把这台机器真正会去找的那个路径念出来，否则下一个人只会怀疑自己装错了"
    )
    assert "sys.executable" not in said, "退回系统解释器就是本口要治的那件事，不许出现在出路里"


def test_the_windows_workflow_builds_on_a_windows_runner_with_no_wine_and_one_command() -> None:
    """②：Windows 那一口必须落在一台真 Windows 机器上，走同一条打包命令，且不碰 wine。

    ⚠️ 这里**不**对 yml 全文做 `wine` / `--win` 的字面扫描：本文件的第一职责就是把
    "为什么不用 wine、不加 `--win`"讲清楚，那些字必须出现在**注释**里。
    判据读的是被执行的命令（`windows_workflow_gaps` 已经按这个口径切好），
    拿全文 substring 当判据，红一次之后就有人删道理留命令。
    """
    assert DESKTOP_WORKFLOW.is_file(), "Windows 交付通路没有落进任何会执行它的地方 = 没有那条通路"
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")

    assert gate.windows_workflow_gaps(ROOT) == [], gate.windows_workflow_gaps(ROOT)
    assert "runs-on: windows-latest" in text
    assert "scripts/build-electron.sh" in text, "必须跑本机同一条命令，不在 yml 里另拼一套"


def test_a_comment_explaining_why_not_wine_is_not_a_violation(tmp_path: Path) -> None:
    """②的反面（同一族的"注释不该被判成命令"）：解释性文字里出现 `wine` / `--win` 不算违规。

    这一格是把上一条测试的做法**搬到判据本体上**验一次：只靠测试里不 substring 是不够的，
    下一个人把注释过滤删掉，判据就会红在文档上（然后文档被删，道理就没了）。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    # ⚠️ 注释必须落在 `runs-on:` **之后**：判据只在切出来的段里扫，
    # 第一版这条 fixture 把 `--win` 那句写在 `runs-on:` 之前，变异（把注释过滤删掉）
    # 实测**不红**——因为那一行根本不在任何段里，等于没测。
    (wd / "a.yml").write_text(
        "name: x\njobs:\n  w:\n"
        "    runs-on: windows-latest\n"
        "    steps:\n"
        "      # 不用 wine：PyInstaller 不能交叉编译，救不了后端那一半\n"
        "      - run: bash scripts/build-electron.sh\n"
        "      # 同理也不加 --win：在这台机器上打出来的包后端永远起不动\n",
        encoding="utf-8",
    )
    assert gate.windows_workflow_gaps(tmp_path) == []

    # 而同样这些字出现在**被执行的命令**里，必须红（否则上面那个"绿"只是判据没在看东西）
    (wd / "a.yml").write_text(
        "name: x\njobs:\n  w:\n    runs-on: macos-latest\n    steps:\n"
        "      - run: electron-builder --win\n",
        encoding="utf-8",
    )
    gaps = gate.windows_workflow_gaps(tmp_path)
    assert len(gaps) == 1 and "--win" in gaps[0], gaps


def test_the_workflow_check_fires_on_each_of_the_three_fake_paths(tmp_path: Path) -> None:
    """②的判据本体：三种假路各造一个 yml，**每个只让它犯一条**，必须各红一次。

    一条 fixture 里塞两种错，就只知道"这里红了"，不知道是哪条规则红的——
    而这三条的修法完全不同（换 runner / 撤 wine / 改回同一条脚本）。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)

    def only(text: str) -> List[str]:
        for stale in wd.glob("*.yml"):
            stale.unlink()
        (wd / "a.yml").write_text(text, encoding="utf-8")
        return gate.windows_workflow_gaps(tmp_path)

    gaps = only('name: x\njobs:\n  w:\n    runs-on: macos-latest\n    steps:\n'
                '      - run: pnpm exec electron-builder --win\n')
    assert len(gaps) == 1 and "macos-latest" in gaps[0] and "--win" in gaps[0], gaps

    gaps = only('name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n'
                '      - run: bash scripts/build-electron.sh\n'
                '      - run: choco install wine\n')
    assert len(gaps) == 1 and "wine" in gaps[0], gaps

    gaps = only('name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n'
                '      - run: pnpm build && electron-builder\n')
    assert len(gaps) == 1 and "build-electron.sh" in gaps[0], gaps

    assert only('name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n'
                '      - run: bash scripts/build-electron.sh\n') == []


def test_a_real_workflow_shape_does_not_invent_jobs_that_are_not_there(tmp_path: Path) -> None:
    """②的反面（本口我自己踩进去过一次）：中间键不许被当成 job 边界。

    第一版按"以冒号结尾的一行"切段，`jobs:` / `steps:` / `with:` 全是这种行，
    于是真实 yml 里每个 job 的头部被切出一个**空段**，报出"这一步没走 build-electron.sh"——
    一个不存在的 job。判据在这种形状下红三次，人就会去信那个不存在的 job。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    (wd / "a.yml").write_text(
        "name: 交付\n"
        "on:\n"
        "  workflow_dispatch:\n"
        "env:\n"
        "  CI: \"true\"\n"
        "jobs:\n"
        "  windows:\n"
        "    name: Windows\n"
        "    runs-on: windows-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - name: 装依赖\n"
        "        with:\n"
        "          node-version: 22\n"
        "      - run: bash scripts/build-electron.sh\n",
        encoding="utf-8",
    )
    assert gate.windows_workflow_gaps(tmp_path) == []


def test_ci_installs_every_frontend_that_the_gate_will_build(tmp_path: Path) -> None:
    """CI 的装依赖清单必须由**门禁将要构建的那些目录**倒推，且**每台构建机器都要装齐**。

    实测形状（v6.2 下半口，本条就是为它写的）：yml 只 `pnpm install` 了桌面端，
    而门禁的检查表里有**两条** `pnpm run build`——桌面端与官网各一条。
    `build-electron.sh` 第一件事就是门禁 ⇒ runner 会在"官网产物构建"那一步撞
    `node_modules` 不存在 ⇒ 门禁红 ⇒ **一个安装包都不产出**，而红的原因是 CI 少一行安装。
    这条判据不写死目录名：它从 `gate_test_suites` 的表里读出"要在哪些前端目录跑命令"，
    再问 yml 装没装那些目录——**表加了目录而 yml 没跟着装，这里就红**。

    v6.3 加了第二个平台（macOS runner），于是"装了几次"也进了射程：
    只给 Windows 那一边装、mac 那一边漏一个目录，症状是一边绿一边红——
    而红的那半边看起来像"mac 特有的问题"，实际是 yml 少一行。⇒ 数量与 build job 数对账。
    """
    rows = _gate_checks_table()
    wanted = {
        # `as_posix()`：这一份要与 yml 里那行 `working-directory:`（与机器无关的 posix 字面量）对账，
        # 用这台机器的分隔符拼出来的键在 Windows 上永远对不上 —— 判据 `path_key_separator_gaps`
        getattr(gate, cwd_name).relative_to(ROOT).as_posix()
        for _name, _cmd, cwd_name in rows
        if cwd_name in ("FRONTEND", "FRONTEND_WEB")
    }
    assert wanted, f"门禁表里一条前端构建都没有，判据的射程就空了：{[r[2] for r in rows]}"
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines()]

    # build job 的个数 = **真跑打包命令**的 job 数（macOS 那一格是矩阵：一个 job 两个 runner，
    # 但每个矩阵实例都会各自 `pnpm install`，所以按 job 数对账就是对的）。
    # ⚠️ 不再按 `runs-on:` 的字面量数：mac 矩阵写的是 `${{ matrix.runner }}`，
    # Linux 那台是 `ubuntu-latest`——按 runner 名数会把它们全部漏掉，判据就只剩 Windows 一台。
    builders = [ln for ln in lines if ln == "run: bash scripts/build-electron.sh"]
    assert len(builders) >= 3, f"桌面交付只剩 {len(builders)} 台构建机：这条判据的口径要一起改"
    for d in sorted(wanted):
        at = [i for i, ln in enumerate(lines) if ln == f"working-directory: {d}"]
        assert len(at) == len(builders), (
            f"{d} 只在 {len(at)} 台构建机上装了，而 build job 有 {len(builders)} 台"
            f"：漏掉的那台会在门禁里红，看起来像那个前端自己的问题"
        )
        for i in at:
            # 那一格的下一条 run 必须是**按锁装**（`uv sync --locked` 同一条律：不许现场解析）
            following = " ".join(lines[i: i + 3])
            assert "install" in following and "--frozen-lockfile" in following, (
                f"{d} 装依赖的写法不照锁：{following}"
            )


def test_the_desktop_build_jobs_do_not_install_website_dependencies() -> None:
    """桌面交付的两台 runner **不许再装官网依赖**（2026-11-19 作者定口径：彻底剥离）。

    它是上面那条 `test_ci_installs_every_frontend_that_the_gate_will_build` 的**反面**：
    那条管"门禁要构建的目录必须装齐"（少装 = 门禁红 = 一个包都不出），这一条管
    "门禁不要的东西别顺手装"（多装 = 白付额度 + 把官网锁文件的故障接进桌面交付）。
    两头都钉，才不存在"把官网加回门禁然后顺势补一行 install"这条路——那一行 install
    一旦自己漂回来，上一条判据还会替它作证。

    产地是本轮的对话：作者问「我看打包还装官网依赖是什么意思？我们的官网单独部署前端，
    不需要打包在软件中吧？」——读数确认了三件事：`build.files` 里没有官网、门禁那一格
    是唯一的理由、而 `.github/workflows/` 只有 `release.yml` 一条通路。

    ⚠️ 只看**非注释行**：本文件现在满纸都在讲"原先有一步装官网依赖"，那是必须留下的道理；
    拿全文判 substring 会红在自己写的道理上（本仓那条律的第三次兑现）。
    正例同样在场：没有 `frontend-electron` 的 install、或者两个 build job 干脆不见了，
    都不许被读成"剥离成功"。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines()]
    code = [ln for ln in lines if not ln.startswith("#")]

    builders = [ln for ln in code if ln == "run: bash scripts/build-electron.sh"]
    assert len(builders) >= 3, f"桌面交付只剩 {len(builders)} 台构建机，判据的口径要一起改"

    # 反面：官网那一步与它的锁，一行都不许在执行面里出现
    web_dirs = [ln for ln in code if ln == "working-directory: frontend-web"]
    assert not web_dirs, (
        f"桌面 job 里又出现了 {len(web_dirs)} 处 `working-directory: frontend-web`："
        "门禁的检查表里已经没有官网那一格（见 test_release_gate 那条翻面的封条），"
        "这一步今天纯属开销，还会把官网锁文件的问题接进桌面交付"
    )
    web_locks = [ln for ln in code if "frontend-web/pnpm-lock.yaml" in ln]
    assert not web_locks, f"pnpm 缓存还按着官网的锁算 cache key：{web_locks}"

    # 正面：桌面端自己的 install 必须**每台构建机都有**，且是按锁装的
    fe = [i for i, ln in enumerate(code) if ln == "working-directory: frontend-electron"]
    assert len(fe) >= len(builders), (
        f"`frontend-electron` 的 install 只有 {len(fe)} 处，而 build job 有 {len(builders)} 台"
        "：不许把『没装官网』读成『什么都没装』"
    )
    for i in fe:
        following = " ".join(code[i: i + 3])
        assert "install" in following and "--frozen-lockfile" in following, (
            f"桌面端装依赖的写法不照锁：{following}"
        )


def test_nothing_reaches_the_outside_except_the_one_delivery_job() -> None:
    """交付通路的**形状**（2026-11-25 换介质之后）：build job 一个字节都不对外写，
    对外的动作集中在最后一格，而那一格「该交出去哪些文件」的产地是**更新索引本身**。

    旧形状里 electron-builder 自己把包与 `latest*.yml` 贴到发布面仓的 Release 上，
    于是"名字与哈希"只有一套真相；撤掉那条通路**不等于**可以手拼产物——
    `latest*.yml` 里写着**文件名 + sha512 + blockmap**，那才是 electron-updater 认的东西，
    谁在 CI 里再拼一遍名字与哈希，谁就是第二套真相（真发出去的文件与更新元数据说的可以不同，
    用户端表现为"检查到新版本，下载失败"）。索引与包出自同一次产出，
    所以下载源上该有什么，只能从**那份索引**读（`ci-r2-publish.mjs` 就是这么做的）。

    于是这一格判五件事：
    · 被执行的部分里不许出现 `gh release` / `RELEASE_PAT` / `GH_TOKEN`（2026-12-18 起
      GitHub Release 恢复为交付目标，但只许走 `softprops/action-gh-release` + 默认
      `GITHUB_TOKEN` 的 `contents: write` 权限，不再手传、不借 PAT）；
    · `build.publish` 是 generic + https + 带 path，而**地址只在 package.json 里**：
      yml 的可执行部分不许出现那个域名，桶名也只许以 `vars.R2_BUCKET` 的形式进来；
    · build job 不许自己传：只有交付那一格对外写，而它排在三个平台**之后**——
      半套 `latest*.yml`（索引说有个文件而它不在）比不发坏得多；
    · `--push` 只绑在 tag 上：`workflow_dispatch` 那一次"我就看看红不红"不许对外发东西；
    · tag 名只有一个产地（`github.ref_name`），yml 里不许手打版本号。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines()]
    # ⚠️ 下面这些 substring 判的是**被执行的那部分**。本文件第一职责是把"为什么不用
    # `gh release create`、为什么发布面是另一个仓"讲清楚，那些字必须出现在**注释**里；
    # 拿全文当判据，红就会红在自己写的道理上（那种红的下场是被人删掉那句道理）。
    # 这条律在 `windows_workflow_gaps` 里已经兑现过一次，这里是同一族的第二次。
    code = "\n".join(ln for ln in lines if not ln.startswith("#"))

    for gone in ("gh release", "RELEASE_PAT", "GH_TOKEN"):
        assert gone not in code, (
            f"CI 的可执行部分里又出现了「{gone}」：GitHub Release 只许走 "
            "softprops/action-gh-release + 默认 GITHUB_TOKEN 权限，不许手传或借 PAT")

    cfg = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
    publish = (cfg["build"].get("publish") or {})
    assert publish.get("provider") == "generic", f"下载源的 provider 不是 generic：{publish}"
    url = str(publish.get("url") or "")
    assert url.startswith("https://"), f"更新源必须是 https（更新器要拿它下载可执行文件）：{url}"
    assert url.split("/", 3)[3:4] != [""], f"build.publish.url 没有 path（{url}）⇒ 产物会被倒进桶根"
    host = url.split("//", 1)[1].split("/")[0]
    # 域名与被执行的部分：地址只有一个产地（package.json），yml 抄一遍就会漂
    assert host not in code, (
        "release.yml 的可执行部分里又写了一遍下载源的域名：它与 package.json 会漂开，"
        "而漂开之后 CI 照样绿（传错地方这件事没有读数）")
    assert "vars.R2_BUCKET" in code, "桶名没有产地（它必须从 vars 读进来，而不是在 yml 里硬写一个桶名）"
    assert "ELECTRON_BUILDER_PUBLISH" not in code, (
        "这一发不该再让 electron-builder 决定发不发：provider 是 generic 时它只生成索引、不上传，"
        "传由 ci-r2-publish.mjs 负责。留着这一行只会让人以为打包那一步会对外写东西")

    # 交付那一格是本文件**最后一个** job，也是唯一对外写东西的一格 ⇒ 按 job 名切它，
    # 不按行号取窗口（`notes_at + 40` 那种定长窗口红起来没人看得出来）。
    # ⚠️ 这条判据曾用 `notes_at + 40` 的定长窗口取 job：那一轮往格子里加了两行**注释**，
    # `github.ref_name` 就被挤出窗外，于是一条没动的配置红在别人的笔上。
    # 定长窗口红起来没人看得出来（它的下场是被改成 `+ 200`，然后照样漂）；
    # 判"最后一段"就取到末尾，判"某一段"要按缩进切，别按行数。
    joined = "\n".join(_workflow_job_block("delivery"))
    for job in ("windows", "macos", "linux"):
        assert job in joined.split("needs:", 1)[-1].split("\n")[0], \
            f"交付没有等 {job}：少一个平台的产物也会被贴上半套索引"
    assert "--push" in joined, "交付那一格没有真传的那一步：这条通路一个字节都交不出去"
    assert "refs/tags/v" in joined, "--push 没有绑在 tag 上：手动 dispatch 那一次也会真的对外发"
    assert "ci-r2-publish.mjs" in joined, "对外清单不是那个脚本产的（手抄一份文件名 = 第二个产地）"
    assert "github.ref_name" in joined, "tag 名没有产地，只能靠手打一个版本号"


def test_the_build_jobs_never_upload_themselves() -> None:
    """三个 build job 里不许出现任何对外交付的动作。

    为什么单独一条而不并进上面那格：上面判的是"交付那一格等齐了三个"，
    这一格判的是反方向 —— **"半套通道"这个形状根本不存在**，而不是"存在但被顺序挡住了"。
    旧形状里三个 job 各自 publish，于是必须串成一条链（v1.0.5 与 v1.0.9 各为它付过一次账）；
    介质换成对象存储之后，唯一对外写的那一步只剩一次，链子可以拆掉，
    但拆掉的前提正是这一格：谁哪天往 build job 里加一句上传，串行链就欠它一条 needs。
    """
    for name in ("windows", "macos", "linux"):
        body = "\n".join(_workflow_job_block(name))
        code = "\n".join(ln for ln in body.splitlines() if not ln.startswith("#"))
        for needle in ("aws s3", "ci-r2-publish.mjs", "--push"):
            assert needle not in code, f"build job「{name}」里有「{needle}」：它自己就对外传了"


def test_the_download_page_and_the_installer_point_at_the_same_feed() -> None:
    """官网读安装包的位置必须是**当前仓库**自己的 GitHub Releases（2026-12-14 起）。

    发布面从旧的独立仓 `NovelAI-public` 收回到当前仓（本仓 `origin` 的 `owner/repo`）：
    官网侧只有一个产地 `RELEASE_REPO`，它必须与本仓 origin 的 slug 逐字相同；
    接口地址与 Release 页面地址都由这一格派生，库与页面里不另写域名。
    漂开的下场是"网页上给的包，不是当前仓库发的那些"。
    """
    if not _web_tree_is_authoritative():
        pytest.skip(
            f"官网源码不由本仓提供（2026-12-14 起 `/frontend-web/` 已忽略，现在找的是 {WEB_ROOT}）"
            " ⇒ 下载页与当前仓库 Releases 同源这条**判不了**，不是通过；"
            "要跑它：`NOVELAI_WEB_ROOT=<官网 checkout> pytest …`"
        )

    legal = WEB_LEGAL.read_text(encoding="utf-8")
    m = re.search(r'const RELEASE_REPO\s*=\s*"([^"]+)"', legal)
    assert m, "官网侧的分发仓格子（RELEASE_REPO）被改名或删了：这条对账的靶子没了"
    site_repo = m.group(1).strip()

    remote = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=str(ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    slug = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?\s*$", remote.stdout.strip())
    assert slug, f"读不出本仓 origin 的 GitHub slug：{remote.stdout!r}"
    own_repo = slug.group(1)
    assert site_repo == own_repo, (
        f"官网读的是 {site_repo} 的 Releases，而当前仓库是 {own_repo}："
        "官网给出的安装包不是当前仓库发布的那些")

    assert "releasePageUrl: `https://github.com/${RELEASE_REPO}/releases/latest`" in legal, \
        "Release 页面地址不是从 RELEASE_REPO 派生的"
    assert "releaseApiUrl: `https://api.github.com/repos/${RELEASE_REPO}/releases/latest`" in legal, \
        "Release API 地址不是从 RELEASE_REPO 派生的"

    # 地址必须从那一格派生，而不是又在库/页面里拼一遍域名
    lib = WEB_RELEASE_LIB.read_text(encoding="utf-8")
    assert "RELEASE_STATUS.releaseApiUrl" in lib, \
        "官网读 Release 的地址不是从产地来的（在这里再拼一遍域名 = 第二个家）"
    assert "github.com" not in lib, \
        "desktopRelease.ts 里硬写了 GitHub 地址：地址只许从 RELEASE_STATUS 派生"
    page = WEB_DOWNLOAD_PAGE.read_text(encoding="utf-8")
    assert "RELEASE_STATUS.releasePageUrl" in page, \
        "下载页没有从 RELEASE_STATUS 取 Release 页面地址"
    assert "github.com" not in page, \
        "DownloadPage.tsx 里硬写了 GitHub 地址：地址只许从 RELEASE_STATUS 派生"
    for text, name in ((legal, WEB_LEGAL.name), (lib, "desktopRelease.ts"), (page, "DownloadPage.tsx")):
        assert "dl.cosvast.cn" not in text and "manifest.json" not in text, \
            f"{name} 里还留着旧的下载源/清单地址：官网读的还是那份 404 的 manifest"


def _fake_delivery_tree(tmp_path: Path, *, version: str = "1.0.0",
                        publish: dict | None = None, output_dir: str = "dist-electron") -> Path:
    """造一棵**只装交付脚本要读的那几样**的假树：`<tree>/scripts/<脚本>` + `<tree>/frontend-electron/package.json`。

    为什么不是直接在真仓里跑：这几个脚本会读盘、会写 notes.md、会按 `GITHUB_*` 改变行为。
    判据要的是"给它一个坏形状它红、给它一个好形状它绿"，那只能拿可造的树来撞。
    """
    tree = tmp_path
    (tree / "scripts").mkdir(parents=True, exist_ok=True)
    (tree / "frontend-electron").mkdir(parents=True, exist_ok=True)
    build: Dict = {"directories": {"output": output_dir}, "mac": {"target": ["zip", "dmg"]}}
    if publish is not None:
        build["publish"] = publish
    (tree / "frontend-electron" / "package.json").write_text(
        json.dumps({"name": "fake", "version": version, "build": build}, ensure_ascii=False),
        encoding="utf-8",
    )
    return tree


def _run_script(tree: Path, script: Path, env: Dict[str, str],
                args: List[str] | None = None, *,
                http_code: str = "200", body: str = '{"private": false}',
                seq: str | None = None,
                git_rc: str = "128", git_out: str = "") -> subprocess.CompletedProcess:
    """把交付脚本搬进假树的 `scripts/` 再跑（脚本自己按 `BASH_SOURCE` 找 PROJECT_ROOT）。

    ⚠️ 清掉 `GITHUB_*`、下载源那四个与签名那几样：本机 shell 里万一带着它们，判据会红在
    环境上而不是红在树上（而"CI 专属变量"这件事本来就该由参数注入，不该由父进程漏下来）。

    ⚠️ 这里还**必须**在 PATH 最前面放一个假 `curl`：预检会匿名读一次下载源，
    那是这段脚本里唯一出门的一行。不打桩的话，判据会跟着真实网络一起漂
    （DNS、断网、以及最糟的一种：那个桶哪天真开了公开读，红就变成了绿）。
    打桩之后"网络说了什么"由判据自己决定，而**默认值是一份在位的索引**——
    因为这一格要被拦的形状是"读不到 / 读到的是别的东西"，不是"读到了"。

    `seq`（第十二次加）：一个脚本会**按顺序发好几次不同的请求**，单一的 `http_code`
    分不开它们。给了 `seq` 就按顺序逐次回放 `"200:{...}|404:|201:{...}"` 这样的条目；
    **序列用完**回 599 并留一句人话——因为"请求比预想的多了一次"本身就是要被读出来的事，
    不能悄悄复用最后一条糊过去。
    """
    dst = tree / "scripts" / script.name
    _write_lf(dst, script.read_text(encoding="utf-8"))

    stub_dir = tree / "_stubbin"
    stub_dir.mkdir(parents=True, exist_ok=True)
    _write_lf(stub_dir / "curl",
              "#!/bin/bash\n"
              "# 假 curl：只认 `-o <file>` 与 `-w %{http_code}` 这两样（预检用的就是这两样）\n"
              "out=\"\"\nprev=\"\"\nfor a in \"$@\"; do\n"
              "  if [ \"$prev\" = \"-o\" ]; then out=\"$a\"; fi\n"
              "  prev=\"$a\"\ndone\n"
              "code=\"${STUB_HTTP_CODE}\"; payload=\"${STUB_BODY}\"\n"
              "if [ -n \"${STUB_SEQ:-}\" ]; then\n"
              "  n=0; [ -f \"${STUB_SEQ_IDX}\" ] && n=\"$(cat \"${STUB_SEQ_IDX}\")\"\n"
              "  i=$((n+1)); printf '%s' \"$i\" > \"${STUB_SEQ_IDX}\"\n"
              "  entry=\"$(printf '%s' \"${STUB_SEQ}\" | awk -F'|' -v k=\"$i\" '{print $k}')\"\n"
              "  if [ -z \"$entry\" ]; then code=599; payload=\"假 curl 的序列用完了：第 $i 次请求没有对应读数\"; "
              "else code=\"${entry%%:*}\"; payload=\"${entry#*:}\"; fi\n"
              "fi\n"
              "if [ -n \"$out\" ]; then printf '%s' \"$payload\" > \"$out\"; fi\n"
              # 把收到的 argv 抄一份出来（**逐次追加**）：有一条判据要核的是"这些请求都没带 token"，
              # 覆盖写就只能看到最后一次请求，那等于把判据缩到"最后一次没带"
              "if [ -n \"${STUB_ARGV_DUMP:-}\" ]; then printf '%s\\n' \"$@\" >> \"$STUB_ARGV_DUMP\"; fi\n"
              "if [ \"$code\" = \"000\" ]; then exit 6; fi\n"
              "printf '%s' \"$code\"\n")
    (stub_dir / "curl").chmod(0o755)

    # 假 `git`：交付脚本会读镜像 commit 的说明，而预检旧形状里那格"改走 git 传输复核"
    # 已随发布面一起撤了（下载源没有 ref 这件事）。桩留着是有用的：任何一步在判据里摸到真仓
    # 的 git 状态，读数就会跟着本机那棵树漂——而漂的方向恰好是把红变成绿。
    # ⚠️ 这个桩**必须透明**：只截 `ls-remote`，其余原样 exec 给真 git。第一版无脑接管，
    #   当场咬到隔壁 —— `ci-release-notes.sh` 也经 `_run_script` 跑（它调 `git log -1`），
    #   于是那条判据红成 `returncode=128, stdout='', stderr=''`：一个 git 的退出码，
    #   一句与"正文的措辞来自读数"毫无关系的话。PATH 上放同名桩的代价就落在这里。
    # ⚠️ 默认 **rc=128 + 空输出 = "读不到"**：这条回退要拦的形状恰恰是"两条匿名问法都没读到"，
    #   把默认值设成"读到了"会让那条红成为不可达的出路（本仓那条"红话在一根没接的线上"）。
    real_git = shutil.which("git") or ""     # 空 ⇒ 下面 exec "" 响亮失败，不许回落到名字上递归
    _write_lf(stub_dir / "git", (
        "#!/bin/bash\n"
        "# 透明桩：从 `git -c k=v sub …` 里认出真正的子命令，只管 ls-remote。\n"
        'sub=""; skip=0\n'
        'for a in "$@"; do\n'
        '  if [ "$skip" = 1 ]; then skip=0; continue; fi\n'
        '  case "$a" in -c) skip=1; continue ;; esac\n'
        '  sub="$a"; break\n'
        'done\n'
        f'if [ "$sub" != "ls-remote" ]; then exec "{real_git}" "$@"; fi\n'
        "# 把 CWD、三条匿名护栏的环境变量与逐条 argv 各抄一份：最危险的那个漏点**在 git\n"
        "# 配置里、命令行上看不见**（见 2c 那段 ⚠️），所以不能只抄 argv。\n"
        "if [ -n \"${STUB_GIT_DUMP:-}\" ]; then\n"
        "  {\n"
        "    printf 'CWD=%s\\n' \"$PWD\"\n"
        "    for k in GIT_TERMINAL_PROMPT GIT_CONFIG_NOSYSTEM GCM_INTERACTIVE; do\n"
        "      eval \"v=\\${$k-}\"\n"
        "      printf 'ENV_%s=%s\\n' \"$k\" \"$v\"\n"
        "    done\n"
        "    printf 'ARG=%s\\n' \"$@\"\n"
        "  } >> \"${STUB_GIT_DUMP}\"\n"
        "fi\n"
        "printf '%s' \"${STUB_GIT_OUT:-}\"\n"
        "exit \"${STUB_GIT_RC:-128}\"\n"
    ))
    (stub_dir / "git").chmod(0o755)

    full = dict(os.environ)
    for k in ("GITHUB_REF", "GITHUB_REF_NAME", "GITHUB_REPOSITORY", "GH_TOKEN", "GITHUB_TOKEN",
              # 下载源那四个也一样：本机 shell 里带着真的 R2 凭据时，"缺凭据"那一格的红
              # 会变成不可达的出路，而判据读的正是那条出路（同一族病，换个通道名而已）
              "R2_BUCKET", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL",
              "CSC_LINK", "CSC_KEY_PASSWORD", "CSC_NAME", "APPLE_ID", "APPLE_TEAM_ID",
              "APPLE_APP_SPECIFIC_PASSWORD", "WIN_SIGNING", "MAC_SIGNING", "TAG", "DL_DIR",
              "GITHUB_OUTPUT"):
        full.pop(k, None)
    full["PATH"] = str(stub_dir) + os.pathsep + full["PATH"]
    full["STUB_HTTP_CODE"] = http_code
    full["STUB_BODY"] = body
    full["STUB_GIT_RC"] = git_rc
    full["STUB_GIT_OUT"] = git_out
    git_dump = tree / "_stubgit.txt"
    git_dump.unlink(missing_ok=True)
    full["STUB_GIT_DUMP"] = str(git_dump)
    if seq is not None:
        # 每次调用都从序列第一条重放：同一个 tmp_path 里连跑两次判据（绿一头 + 红一头）时，
        # 计数器若延续，第二次会从"第 3 条"开始 ⇒ 红在夹具的游标上而不是红在被测的事上
        # （本机实测：`假 curl 的序列用完了：第 6 次请求`）。
        (tree / "_stubseq").unlink(missing_ok=True)
        full["STUB_SEQ"] = seq
        full["STUB_SEQ_IDX"] = str(tree / "_stubseq")
    full.update(env)

    # ⚠️ 桩**必须真的被这台 bash 认作 curl**，否则预检读的是真 curl（或根本没有 curl），
    # 下面那十几条判据全部红在环境上，而红话念的是一句与 curl 无关的断言——
    # 这正是"前提不满足时报错报成病灶"的形状（第八次真跑那 16 条里就埋着这一族）。
    # `chmod(0o755)` 在 NTFS 上是空操作（POSIX mode 没那套语义），`os.pathsep` 也换成了 `;`：
    # 所以这里不问"我改了什么"，问"那台 bash 说 curl 住在哪"。它说不是这个桩 ⇒ **判不了**，
    # 不许读成通过，也不许冒充病灶。
    reach = subprocess.run([_bash_or_skip(), "-c", "command -v curl"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=full, cwd=str(tree))
    got = (reach.stdout or "").strip().replace("\\", "/").lower()
    want = str(stub_dir / "curl").replace("\\", "/").lower()
    if got != want and not got.endswith("_stubbin/curl"):
        # 这一发在 Windows runner 上真遇见过（第十一次读数：`curl` 被认成 WSL 那句
        # `windows subsystem for linux has no installed distributions`，而且吐的是 **UTF-16**，
        # 于是这一条 skip 的理由把整份门禁读数挤掉了一段）。
        # 光念"认成了什么"修不动它——下一次点的人还得再猜一轮。所以这次把**能定位的形状**一起取回来：
        # `type -a curl` 分得开"文件 / alias / 函数"，PATH 前三段说清是谁赢的，
        # `-x` 与 `uname` 说清这台 bash 到底把那个桩当不当可执行。
        diag = subprocess.run(
            [_bash_or_skip(), "-c",
             'echo "TYPE=[$(type -a curl 2>&1)]"; echo "UNAME=[$(uname -s)]"; '
             'echo "PATH3=[$(echo "$PATH" | tr ":" "\\n" | head -3 | tr "\\n" "|")]"; '
             'echo "STUB_X=[$([ -x "$0" ] && echo yes || echo no)]"; '
             'echo "LS=[$(ls -l "$0" 2>&1)]"', str(stub_dir / "curl")],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=full, cwd=str(tree)
        ).stdout.strip()
        pytest.skip(
            # ⚠️ 语序是刻意的：门禁的 `suite_tail` 每条 SKIPPED 只留 170 字，
            # 所以**能定位的现场必须排在前面**——上一发那句"{got!r} 开头"把整段 UTF-16 垃圾
            # 顶在最前，真正有用的信息一个字都读不到，而读数被它挤掉了一整格。
            f"curl 桩没被这台 bash 认出：{diag.replace(chr(10), ' | ')[:240]} ⇒ "
            f"`command -v curl` 念到 {got[:50]!r}，期望的是 `{stub_dir.name}/curl`。"
            f"这一组「预检读发布面」的判据在这台机器上**判不了，不是通过**。{_machine_note()} "
            "出路不是放宽判据，是让桩在那台机器上真能被认出来（名字/扩展名/PATH 形状），"
            "改的应该是上面那两行注入。")
    return subprocess.run([_bash_or_skip(), str(dst)] + list(args or []), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=full,
                          cwd=str(tree))



def test_only_one_workflow_listens_for_a_version_tag(tmp_path: Path) -> None:
    """一个 `v*` tag 只能被**一条** workflow 接着（判据本体，含"一条都没有"那一半）。

    两份构建抢的是同一个 tag、同一个 Release：分钟翻倍还是小事，
    真正的问题是两边都往同一个 Release 上发资产，而后写的那一份**不会红**。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    head = "name: x\non:\n  push:\n    tags: [\"v*\"]\njobs:\n  w:\n    runs-on: windows-latest\n"
    (wd / "a.yml").write_text(head + "    steps:\n      - run: bash scripts/build-electron.sh\n",
                              encoding="utf-8")
    assert gate.release_tag_trigger_gaps(tmp_path) == []

    (wd / "b.yml").write_text(head + "    steps:\n      - run: bash scripts/build-electron.sh\n",
                              encoding="utf-8")
    gaps = gate.release_tag_trigger_gaps(tmp_path)
    assert len(gaps) == 1 and "a.yml" in gaps[0] and "b.yml" in gaps[0], gaps

    for stale in wd.glob("*.yml"):
        stale.unlink()
    (wd / "c.yml").write_text("name: x\non:\n  workflow_dispatch:\njobs:\n  w:\n"
                              "    runs-on: windows-latest\n"
                              "    steps:\n      - run: bash scripts/build-electron.sh\n",
                              encoding="utf-8")
    gaps = gate.release_tag_trigger_gaps(tmp_path)
    assert len(gaps) == 1 and "没有任何 workflow" in gaps[0], f"一条扳机都没有却被念成干净：{gaps}"


def test_a_publishing_workflow_may_not_cancel_itself_mid_flight(tmp_path: Path) -> None:
    """会发布 Release 的那条通路不许 `cancel-in-progress: true`。

    取消点落在哪一步是随机的，而落在 `publish` 中间留下的是**对外的半成品**：
    包传上去了一半、`latest.yml` 没写，页面看起来是一次成功的发布。
    省几分钟不值得换这个形状（同一口里 updater 那条"半新半旧的安装目录比没更新上贵"是同一条律）。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    head = ('name: x\non:\n  push:\n    tags: ["v*"]\n'
            'concurrency:\n  group: g\n  cancel-in-progress: {flag}\n'
            'jobs:\n  w:\n    runs-on: windows-latest\n'
            '    steps:\n      - run: bash scripts/build-electron.sh\n')
    (wd / "a.yml").write_text(head.replace("{flag}", "true"), encoding="utf-8")
    gaps = gate.release_tag_trigger_gaps(tmp_path)
    assert len(gaps) == 1 and "cancel-in-progress" in gaps[0], gaps
    (wd / "a.yml").write_text(head.replace("{flag}", "false"), encoding="utf-8")
    assert gate.release_tag_trigger_gaps(tmp_path) == []
    # 不发布的那条通路（没有 v* 扳机）想怎么取消都随它：判据不许越界。
    # ⚠️ 这里不能写成 `assert gaps`——那会被"一条扳机都没有"那条红满足，
    # 判的就不是"取消这一格没有越界"了。要挑的是**红话里不许出现 cancel**。
    (wd / "a.yml").write_text(head.replace('tags: ["v*"]', "branches: [main]")
                              .replace("{flag}", "true"), encoding="utf-8")
    gaps = gate.release_tag_trigger_gaps(tmp_path)
    assert not [g for g in gaps if "cancel-in-progress" in g], (
        f"一条不发布 Release 的通路被判了取消策略：判据越界了 → {gaps}"
    )


def test_ci_config_paths_point_at_files_that_exist(tmp_path: Path) -> None:
    """CI 配置里"某个文件在某某路径"的那些参数，本机也要能验它的**地址有落点**。

    产地是第一次真跑（Windows runner）红回来的那句：
    `No pnpm version is specified … in the package.json with the key "packageManager"`。
    根因不是 pnpm 坏了，是**地址**：`pnpm/action-setup` 默认读 `<仓根>/package.json`，
    而本仓根没有那个文件（backend 与两个前端各自独立、没有 pnpm workspace）。
    ⚠️ 这类错误本机看不到任何痕迹——那一段 yml 只在 runner 上执行，
    而 yml 里那句注释（"版本取自 frontend-electron/package.json 的 packageManager 字段"）
    写的**不是那个 action 的行为**，是我以为的行为。 ⇒ 判据必须在本机把地址核一遍。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    (tmp_path / "frontend-electron").mkdir()

    def only(text: str) -> List[str]:
        for stale in wd.glob("*.yml"):
            stale.unlink()
        (wd / "a.yml").write_text(text, encoding="utf-8")
        return gate.workflow_config_path_gaps(tmp_path)

    head = "name: x\non: workflow_dispatch\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"

    # ① 今天 CI 红的这个形状：既没 version 也没 package_json_file
    gaps = only(head + "      - uses: pnpm/action-setup@v4\n")
    assert len(gaps) == 1 and "No pnpm version is specified" in gaps[0], gaps

    # ② 正路：把地址给它，而那个文件真的有 packageManager
    (tmp_path / "frontend-electron" / "package.json").write_text(
        json.dumps({"packageManager": "pnpm@9.7.0+sha1.abc"}), encoding="utf-8")
    assert only(head + "      - uses: pnpm/action-setup@v4\n        with:\n"
                "          package_json_file: frontend-electron/package.json\n") == [], \
        "误报了正路：这条判据的出路就是把地址指给产地"

    # ③ 地址写错（文件名打错、目录挪走）⇒ 报"没有落点"，不是沉默
    gaps = only(head + "      - uses: pnpm/action-setup@v4\n        with:\n"
                "          package_json_file: frontend/package.json\n")
    assert gaps and "不存在" in gaps[0], gaps

    # ④ 地址对、但那个文件里没有 packageManager ⇒ 同一句英文会原样回来
    (tmp_path / "frontend-web").mkdir()
    (tmp_path / "frontend-web" / "package.json").write_text('{"name":"web"}', encoding="utf-8")
    gaps = only(head + "      - uses: pnpm/action-setup@v4\n        with:\n"
                "          package_json_file: frontend-web/package.json\n")
    assert gaps and "packageManager" in gaps[0], gaps

    # ⑤ 多行块式的 cache-dependency-path 也要逐个核（这是 setup-node 那种写法）
    # ⚠️ 顺序：先把锁文件放上去再判绿。反过来第一条会红在"夹具还没造完"上，
    # 而那种红第二天就被人改成 `or True`。
    (tmp_path / "frontend-electron" / "pnpm-lock.yaml").write_text("lockfileVersion: '9'\n",
                                                                  encoding="utf-8")
    assert only(head + "      - uses: actions/setup-node@v4\n        with:\n"
                "          cache: pnpm\n          cache-dependency-path: |\n"
                "            frontend-electron/pnpm-lock.yaml\n") == []
    gaps = only(head + "      - uses: actions/setup-node@v4\n        with:\n"
                "          cache: pnpm\n          cache-dependency-path: |\n"
                "            frontend-electron/pnpm-lock.yaml\n"
                "            frontend-web/pnpm-lock.yaml\n")
    assert len(gaps) == 1 and "frontend-web/pnpm-lock.yaml" in gaps[0], gaps

    # ⑥ 版本号不许有两个家：yml 里再 pin 一个与 packageManager 不一致的号 ⇒ 红
    gaps = only(head + "      - uses: pnpm/action-setup@v4\n        with:\n"
                "          version: \"8\"\n"
                "          package_json_file: frontend-electron/package.json\n")
    assert len(gaps) == 1 and "两个家" in gaps[0], gaps
    assert only(head + "      - uses: pnpm/action-setup@v4\n        with:\n"
                "          version: \"9.7.0\"\n"
                "          package_json_file: frontend-electron/package.json\n") == []


def test_today_ci_config_paths_all_land() -> None:
    """本仓今天的读数：release.yml 里那些地址都有落点（旧那条红形状不许回来）。"""
    assert gate.workflow_config_path_gaps(ROOT) == [], gate.workflow_config_path_gaps(ROOT)
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines() if not ln.strip().startswith("#")]
    pinned = [ln for ln in lines if ln.startswith("package_json_file:")]
    assert len(pinned) == 3, f"三个 build job 都该把 pnpm 的地址指给产地，读出 {len(pinned)} 行"


def test_ci_actions_are_not_the_generation_bound_to_node20(tmp_path: Path) -> None:
    """workflow 引用的 action，major 不许停在**实测绑在 Node 20 上**的那一代（v6.3）。

    产地是第一次真跑念回来的**第二句**（同一次运行，Windows runner，2026-11-16）：

        Node.js 20 is deprecated. The following actions target Node.js 20 but are being
        forced to run on Node.js 24: actions/checkout@v4, actions/setup-python@v5,
        pnpm/action-setup@v4.

    它今天**不红**：GitHub 把那些步骤强推到 Node 24 上跑，那一步绿、包照出。这条判据管的是
    "今天不红的读数"唯一的下场——官方 changelog（2025-09-19，2026-02-25 更新过迁移日期）写的
    移除点是 2026 年秋（今天已过），它给的退路自己注明只撑到 runner 删掉 Node 20 那天，
    而上一代 node16/node12 今天的形状是**硬失败**。⇒ 不修的落点不是"日志多一行"，
    是某一发**跑到一半的发布**红在 setup 那一步，那种红与代码无关，看起来却像通路坏了。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)

    def only(text: str) -> List[str]:
        for stale in wd.glob("*.yml"):
            stale.unlink()
        (wd / "a.yml").write_text(text, encoding="utf-8")
        return gate.workflow_action_runtime_gaps(tmp_path)

    head = "name: x\non: workflow_dispatch\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"

    # ① runner 今天念回来的那个形状：点名那句原文 + 给出路（实测第一个 node24 的 major）
    gaps = only(head + "      - uses: actions/checkout@v4\n")
    assert len(gaps) == 1 and "Node.js 20 is deprecated" in gaps[0], gaps
    assert "@v5" in gaps[0], f"红话没给出路：{gaps[0]}"

    # ② 下限不许被冤枉红：台账记的是**下限**而不是"必须是这个号"。
    # 记恰好号的那天（人家发 v8）这条会红在一条好配置上，而那种红的下场是这句道理被人删掉。
    assert only(head + "      - uses: actions/checkout@v5\n") == []
    assert only(head + "      - uses: actions/checkout@v99\n") == []

    # ③ 下限**逐家不同**（各 major 的 runs.using 一个个 tag 拉过）：
    # download-artifact 的 node24 从 v7 起（v6 实测还是 node20），setup-uv 从 v7 起。
    # 一张表全填同一个号会同时犯两种错：放绿 download@v6，或冤枉红 setup-uv@v7。
    gaps = only(head + "      - uses: actions/download-artifact@v6\n")
    assert len(gaps) == 1 and "download-artifact@v6" in gaps[0], gaps
    assert only(head + "      - uses: astral-sh/setup-uv@v7\n") == []

    # ④ 台账里没有的 action 不判：本仓没实测过它的 runs.using ⇒ 宁可少判，不可猜
    assert only(head + "      - uses: someone/else-action@v1\n") == []

    # ⑤ ref 读不出 major 时**念出来**，不静默跳过（"看不见"在这里不等于"没问题"）
    gaps = only(head + "      - uses: actions/checkout@08cba96769de5b29407a76d4c82fc7130070b0a9\n")
    assert len(gaps) == 1 and "读不出 major" in gaps[0], gaps

    # ⑥ 注释里写着旧号**不许红**：本仓的 yml 必须能在文件里解释"原先用的什么、为什么升"，
    # 把那段道理当配置扫，判据就会红在自己身上（这一族本轮已撞过三次）
    assert only(head + "      # 原先这里是 actions/checkout@v4，2026-11-16 升上来的\n"
                "      - uses: actions/checkout@v7\n") == []


def test_today_ci_actions_are_all_off_the_node20_generation() -> None:
    """本仓今天的读数：release.yml 里那些 action 全在实测 node24 的那一代之后。

    ⚠️ 这里钉的是**今天选定的号**，不是判据的尺子（尺子在 `workflow_action_runtime_gaps`）。
    哪天升到更高的 major，改的是这一行读数；判据那边不动（它判的是下限）。
    """
    assert gate.workflow_action_runtime_gaps(ROOT) == [], gate.workflow_action_runtime_gaps(ROOT)
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    body = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("#"))
    refs = sorted(set(gate._USES_RE.findall(body)))
    expected = sorted({
        ("actions/checkout", "v7"),
        ("actions/download-artifact", "v8"),
        ("actions/setup-node", "v7"),
        ("actions/setup-python", "v7"),
        ("actions/upload-artifact", "v7"),
        ("astral-sh/setup-uv", "v7"),
        ("pnpm/action-setup", "v6"),
        ("softprops/action-gh-release", "v2"),
    })
    assert refs == expected, f"CI 引用的 action 读数漂了：{refs}"


def test_a_text_capture_without_an_explicit_encoding_is_a_shape_not_a_runtime(tmp_path: Path) -> None:
    """`.py` 里把子进程输出当文字读、却不写 `encoding=` 的写法 = 一条判得出的**形状**（v6.3）。

    产地是第三次真跑（Windows runner，2026-11-16，红在 `Run bash scripts/build-electron.sh`）：

        Exception in thread Thread-3 (_readerthread): ... encodings\\cp1252.py ...
        UnicodeDecodeError: 'charmap' codec can't decode byte 0x81 in position 3252
        File "D:\\a\\NovelAI\\NovelAI\\scripts\\release_gate.py", line 194, in current_lint_counts
            if not out2.strip():
        AttributeError: 'NoneType' object has no attribute 'strip'

    **这一段在本机照不出来**：`text=True` 不给 encoding 用的是"这台机器的默认编码"，
    mac 上它恒是 UTF-8，同一段代码在 mac 上跑一万次都不会红。
    ⇒ 判据只能是形状判（那两个关键字写没写），与今天这台机器的编码无关——
    这正是"本机执行不到的东西，判据必须在本机把它的形状核一遍"那条律的第 N 次兑现。
    ⚠️ 而它最贵的地方不是崩：门禁是**该说话的那个工具**，它死了以后说出来的一句 Python 栈
    把真正要念的病灶（哪一条 lint、哪一次构建）整个盖住。报错报错了，比不报错更难查。
    """
    def git_run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")

    # ⚠️ 这条判据读的是 `git ls-files` 的输出 ⇒ 夹具必须是一棵**真 git 仓**，
    # 否则它红在"问不了 git"那一格上，而不是红在它要判的形状上（那种红第二天就没人信了）。
    git_run("init", "-q")
    target = tmp_path / "a.py"

    def gaps_of(source: str) -> List[str]:
        target.write_text(source, encoding="utf-8")
        git_run("add", "-f", "a.py")
        return gate.subprocess_locale_decoding_gaps(tmp_path)

    bare = ("import subprocess\n"
            "p = subprocess.run(['git', 'status'], capture_output=True, text=True)\n")
    bad = gaps_of(bare)
    assert len(bad) == 1 and "encoding" in bad[0], bad
    assert "默认编码" in bad[0], f"红话没讲清这是**换机器**才现形的病：{bad[0]}"

    # 只给 encoding 不给 errors 仍然会在"对方写的不是 UTF-8 字节"时崩（strict 是默认）
    assert len(gaps_of("import subprocess\np = subprocess.run(['x'], text=True, "
                       "encoding='utf-8')\n")) == 1

    assert gaps_of("import subprocess\np = subprocess.run(['x'], text=True, "
                   "encoding='utf-8', errors='replace')\n") == [], "误报了正路"

    # bytes 模式不解码 ⇒ 不受这台机器的默认编码影响，不在射程里（判多了明天就有人连正路一起关掉）
    assert gaps_of("import subprocess\np = subprocess.run(['x'], capture_output=True)\n") == []
    assert gaps_of("import subprocess\np = subprocess.run(['x'], text=False, "
                   "capture_output=True)\n") == []

    # `text=某个读不出的东西` 一律当真判（偏严不静默）
    assert len(gaps_of("import subprocess\nflag = runtime_flag\n"
                       "p = subprocess.run(['x'], text=flag, capture_output=True)\n")) == 1

    # 扫描面为空不算通过（本仓那条老律）：仓是真的，只是里面一个 .py 都没有
    git_run("rm", "--cached", "-q", "a.py")
    target.unlink()
    empty = gate.subprocess_locale_decoding_gaps(tmp_path)
    assert len(empty) == 1 and "扫描面" in empty[0], empty

    # 本仓今天的读数：全仓 0 处，且扫描面不是空的（这条判据确实在看东西）
    assert gate.subprocess_locale_decoding_gaps(ROOT) == []
    tracked = subprocess.run(["git", "ls-files", "--", "*.py", "*.sh"], cwd=str(ROOT),
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout.splitlines()
    assert len(tracked) > 100, f"扫描面只有 {len(tracked)} 个文件，这条判据近乎空转"
    # 扫描面**含 `.sh`** 不是顺手加的：第七次真跑之后核这把尺子时，
    # `scripts/mirror_to_github.sh` 里就真躺着一处 `subprocess.run(..., text=True)` 没写 encoding
    # ——它跑的正是"把要构建的那棵树推给 CI"那一步。只扫 `.py` 时这一格对它整个是瞎的。
    shells = [n for n in tracked if n.endswith(".sh")]
    assert shells, "扫描面里一个 `.sh` 都没有 ⇒ 上面那句『含 shell 内嵌的 python』是假的"
    assert any(n.endswith("mirror_to_github.sh") for n in shells), shells


def test_reading_or_writing_text_without_an_encoding_is_a_shape_not_a_runtime(
        tmp_path: Path) -> None:
    """`open()` / `read_text()` / `write_text()` 不写 `encoding=` —— 同样只能是**形状判**（v6.3）。

    产地是第七次真跑（Windows runner）点名念回来的三条同根红：

        tests/test_conflict_delete.py×3｜UnicodeDecodeError: 'charmap' codec can't decode byt…

    三条红只有一个产地：那个文件里的 `disk_ids()` 用了 `(book / CONF_FILE).read_text()`，
    而盘上那一份是**作者资产**（满是中文）。mac 上 `locale.getpreferredencoding()` 恒是
    UTF-8 ⇒ 这一行在本机跑一万次都不会红；英文区域的 Windows 上是 cp1252 ⇒ 当场炸。
    ⇒ 与 `_capture` 那一族同一条律：判据不许依赖今天这台机器的编码。

    ⚠️ 这一格特意**不**由"门禁替子进程把编码设成 UTF-8"解决：上一次改的是 stdio
    （`_CHILD_ENV` 只钉 `PYTHONIOENCODING`），为的就是让这里的读数在那台机器上继续红得出来。
    真去开 PEP 540 的 UTF-8 模式，这三条会静默而病还在源码里——那是抹读数。
    """
    def git_run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")

    git_run("init", "-q")

    def py_gaps(source: str) -> List[str]:
        (tmp_path / "a.py").write_text(source, encoding="utf-8")
        git_run("add", "-f", "a.py")
        return gate.text_io_without_encoding_gaps(tmp_path)

    # ① 三种"把文字按默认编码读/写"的形状都得红
    assert len(py_gaps("import json\njson.loads(open('a.json').read())\n")) == 1
    assert len(py_gaps("from pathlib import Path\nPath('a.json').read_text()\n")) == 1
    assert len(py_gaps("from pathlib import Path\nPath('a.json').write_text('正文')\n")) == 1
    first = py_gaps("from pathlib import Path\nPath('a.json').read_text()\n")[0]
    assert "默认编码" in first and "cp1252" in first, (
        f"红话没讲清这是**换机器**才现形的病：{first}")

    # ② `encoding=None` 与不写是同一件事（拿这台机器的默认去解）
    assert len(py_gaps("open('a.txt', encoding=None)\n")) == 1
    # ③ bytes 那一族不解码 ⇒ 不在射程里（判多了明天就有人连正路一起关掉）
    assert py_gaps("open('a.bin', 'rb').read()\n") == []
    assert py_gaps("open('a.bin', mode='wb').write(b'x')\n") == []
    assert py_gaps("from pathlib import Path\nPath('a.bin').read_bytes()\n") == []
    # ④ 正路：关键字与位置参数两种写法都算写了
    assert py_gaps("open('a.txt', encoding='utf-8')\n") == []
    assert py_gaps("from pathlib import Path\nPath('a.txt').read_text('utf-8')\n") == []
    assert py_gaps("from pathlib import Path\n"
                   "Path('a.txt').write_text('正文', encoding='utf-8')\n") == []
    # ⑤ 别人的 `.open()` 不是 builtin 的那个出口（zipfile / tarfile 都是 bytes 语义）
    assert py_gaps("import zipfile\nzipfile.ZipFile('a').open('b')\n") == []

    # ⑥ **shell 里内嵌的那段 python 也在射程里**，而且行号指回 `.sh` 的那一行
    #    （只扫 `.py` 时，第七次真跑之后核出来的那两处就永远没人看：见 `_py_units`）
    (tmp_path / "b.sh").write_text(
        '#!/bin/bash\n"$PY" -c "\nfrom pathlib import Path\n'
        'print(Path(\'x\').read_text())"\n', encoding="utf-8")
    git_run("add", "-f", "b.sh")
    in_shell = gate.text_io_without_encoding_gaps(tmp_path)
    assert len(in_shell) == 1 and in_shell[0].startswith("b.sh:4:"), (
        f"shell 里内嵌的那段 python 没进射程（或行号没折回 `.sh` 的行）：{in_shell}")

    # ⑦ 扫描面为空不算通过
    git_run("rm", "--cached", "-q", "a.py")
    git_run("rm", "--cached", "-q", "b.sh")
    (tmp_path / "a.py").unlink()
    (tmp_path / "b.sh").unlink()
    empty = gate.text_io_without_encoding_gaps(tmp_path)
    assert len(empty) == 1 and "扫描面" in empty[0], empty

    # ⑧ 本仓今天的读数：0 处，且这把尺子确实在量东西（376 个 `.py` + 内嵌段）
    assert gate.text_io_without_encoding_gaps(ROOT) == []
    units, unreadable, blocked = gate._scanned_python(ROOT)
    assert not blocked and len(units) > 100, (blocked, len(units))
    assert not unreadable, f"这些文件解不出 AST ⇒ 这一格对它们是瞎的：{unreadable[:5]}"


def test_the_gate_still_talks_on_a_cp1252_console() -> None:
    """门禁必须在一台 cp1252 的机器上**还说得出读数**（修读那一边不够，写的这一边同一次真跑里也会炸）。

    本机就能复现那个条件——`PYTHONIOENCODING=cp1252` 在 mac 上也生效，这是这一格的价值：
    修之前跑它是 `UnicodeEncodeError: 'charmap' codec can't encode character '\\u274c'`
    （❌ 正是门禁每一句读数的开头），修之后它照常念台账。
    不修这一半的话，下一次红仍然是"栈盖住病灶"，只是换了一个字节位置。
    """
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    proc = subprocess.run([sys.executable, str(SCRIPT), "--lint-only"], cwd=str(ROOT),
                          env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert "UnicodeEncodeError" not in proc.stderr, proc.stderr[-800:]
    assert proc.returncode == 0, f"cp1252 控制台下门禁没念完读数（rc={proc.returncode}）：\n" \
                                 f"{proc.stdout[-800:]}\n{proc.stderr[-800:]}"
    assert "台账" in proc.stdout, f"它没说话（读数丢了）：{proc.stdout[-400:]}"


def test_undecodable_bytes_in_a_childs_output_do_not_kill_the_reader() -> None:
    """`_capture` 拿到**解不出来的字节**时必须返回文字（坏字节变 U+FFFD），不许再交出 None。

    那次真跑的第二段 traceback 是 `AttributeError: 'NoneType' object has no attribute 'strip'`——
    读线程炸掉之后 `proc.stdout` 是 None，而下一行把它当一个空串用了。
    两种病都在这一格里钉：坏字节要能读、能读出的是文字而不是 None。
    正路也钉一次：真的 UTF-8 中文必须**原样**读回来（不许把 errors=replace 用成"什么都替换"）。
    """
    code = "import sys; sys.stdout.buffer.write(b'ok' + bytes([0x81]) + b'end')"
    proc = gate._capture([sys.executable, "-c", code], cwd=ROOT)
    assert isinstance(proc.stdout, str), "读回来的不是文字：又是 None 那一族"
    assert proc.stdout.startswith("ok") and proc.stdout.endswith("end"), repr(proc.stdout)
    assert "\ufffd" in proc.stdout, f"坏字节没被替换掉，而是把整段读数丢了：{proc.stdout!r}"

    zh = gate._capture([sys.executable, "-c",
                        "import sys; sys.stdout.buffer.write('产物目录对账'.encode('utf-8'))"],
                       cwd=ROOT)
    assert zh.stdout == "产物目录对账", f"正路的中文被替换坏了：{zh.stdout!r}"


def test_the_gate_hands_its_children_a_utf8_stdio_without_switching_utf8_mode(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """子进程那头的**写**：门禁给它钉 UTF-8 的 stdio，但**不许**顺手开整个 UTF-8 模式。

    两半各钉一件事，缺一半就退化成另一种病：

    ① 读数要**读得懂**。第七次真跑（Windows runner）念回来的二十几组红话长这样：
       `AssertionError: \\u683c\\u540d\\u51fa\\u73b0\\u4e86\\u7b2c\\u2026`
       ——pytest 写自己的 stdout 用的是那台机器的默认编码（cp1252），中文全被折成
       反斜杠 u 六个字符。不丢命，但 `suite_tail` 那 1600 字的点名窗口被吃掉六倍，
       红话捞不全 = 读数形状坏了（"读数的形状也是交付物"）。
       ⇒ 把这台机器的默认搬进本机判一次：`PYTHONIOENCODING=cp1252` 在 mac 上同样生效，
       不注入的子进程当场 `UnicodeEncodeError`（这条断言就是这么被证伪的）。
    ② 但**只许改 stdio**。`PYTHONUTF8=1`（PEP 540）会把 `locale.getpreferredencoding()`
       与文件系统的默认编码一起改掉，于是"读文件不写 `encoding=`"这一族在 runner 上的症状
       ——同一次真跑里 `test_conflict_delete` 那三条 `UnicodeDecodeError: 'charmap'`——
       被门禁顺手抹掉。**门禁的职责是把读数念清楚，不是把读数变得看不见。**
    """
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    # 判的是**门禁注入了什么**，不是这台机器的 locale 恰好让 `sys.flags.utf8_mode` 是几
    # （mac 上 locale 为 C/POSIX 时解释器自己会开 UTF-8 模式，那与门禁无关，先清场）
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    probe = ("import os; "
             "print(os.environ.get('PYTHONIOENCODING', '<未设>')); "
             "print(os.environ.get('PYTHONUTF8', '<未设>')); "
             "print('封条：格式名出现了第二个产地')")
    proc = gate._capture([sys.executable, "-c", probe], cwd=ROOT)

    assert "UnicodeEncodeError" not in proc.stderr, (
        f"① 子进程还是用它那台机器的默认编码在写，读数会整段变成转义：{proc.stderr[-400:]}")
    assert proc.returncode == 0, f"① 子进程没跑完：{proc.stdout!r} / {proc.stderr[-400:]}"
    declared, utf8_mode, line = proc.stdout.splitlines()
    assert (declared, utf8_mode) == ("utf-8", "<未设>"), (
        f"② 门禁给子进程注入的不是『只有 stdio』那一份：{declared=} / {utf8_mode=}"
        "（带上 PYTHONUTF8 就是把『读文件不写 encoding』那一族的读数顺手抹掉）")
    assert line == "封条：格式名出现了第二个产地", f"① 中文读数没原样到：{line!r}"


def test_a_ledger_key_is_the_same_string_on_either_machine() -> None:
    """台账的键必须与"这次在哪台机器上数"无关——把 Windows 的形状搬进本机判一次（v6.3）。

    产地是第四次真跑（Windows runner，2026-11-16）那 64 行红话：
    `eslint:frontend-electron\\src\\api\\client.ts|@typescript-eslint/no-explicit-any: 台账 0 → 现在 6`。
    计数与 mac 的台账**一字不差**（6、15、2、5、4、1 都对得上），唯一的差别是分隔符：
    `str(Windows 的 Path)` 出来是反斜杠，而台账在 mac 上写的是 `/` ⇒ 每一条都成了"新增"，
    于是红话说的是"lint 台账被突破"，真实的病是一个分隔符。
    ⚠️ 这台 mac 上 `str(Path(...))` **永远不会**产生反斜杠 ⇒ 只在本机跑这段代码，
    把它改回 `str(...)` 也不会红。所以另一台机器的形状要**搬进来判**
    （`path_cls` / `root` 这两个参数只为这一件事存在，与 `venv_python(system=...)` 同一个办法）。
    """
    posix = gate.repo_relative(str(ROOT / "frontend-electron/src/api/client.ts"))
    win = gate.repo_relative(
        r"D:\a\NovelAI\NovelAI\frontend-electron\src\api\client.ts",
        root=PureWindowsPath(r"D:\a\NovelAI\NovelAI"), path_cls=PureWindowsPath)
    assert posix == "frontend-electron/src/api/client.ts", posix
    assert win == posix, f"同一个文件在两台机器上产出台账里两个不同的键：{win!r} ≠ {posix!r}"
    assert "\\" not in win, f"键里漏出了这台机器的分隔符：{win!r}"

    # ruff 那一侧走的是同一条路（它的 JSON 里是 `filename`，绝对路径；
    # `ruff:` 前缀是 `merged_baseline` 那一格加的，这里不重复钉它）
    counts = gate.ruff_counts(json.dumps(
        [{"filename": str(ROOT / "backend/app/api/endpoints/global_index.py"), "code": "E722"},
         {"filename": str(ROOT / "backend/app/api/endpoints/global_index.py"), "code": "E722"}]))
    assert counts == {"backend/app/api/endpoints/global_index.py|E722": 2}, counts

    # 折不动那一头也必须是同一个形状：显眼的怪键是**设计**，不是一台机器一个样
    outside = gate.repo_relative(r"D:\other\x.py",
                                 root=PureWindowsPath(r"D:\a\NovelAI\NovelAI"),
                                 path_cls=PureWindowsPath)
    assert outside == "OUTSIDE_REPO/x.py", outside


def test_the_ledger_itself_is_machine_neutral(tmp_path: Path) -> None:
    """台账文件里的每条键都要过"与机器无关"那个形状（判的是**台账本身**，不只是生产者）。

    为什么两头都要判：生产者在 Windows 上写错时，红的是"台账被突破"（假红），
    而下一个人对着假红最自然的动作就是 `--update` ——那一次会把 Windows 形状的键**固化进台账**，
    从此 mac 这一侧每一条真债都读成"新增"而没人再看。棘轮被一次看起来很合理的操作掏空，
    这正是本仓"台账不许手工加条目"防的同一件事，所以要有一格站在台账这一头拦。
    """
    def only(lint: dict) -> List[str]:
        target = tmp_path / "lint_baseline.json"
        target.write_text(json.dumps({"lint": lint}), encoding="utf-8")
        return gate.ledger_key_shape_gaps(ROOT, target)

    # ⚠️ 先造夹具再判绿（上一条那起"判据红在夹具还没建完"的事故，规矩写在这里）
    good = only({"eslint:frontend-electron/src/api/client.ts|@typescript-eslint/no-explicit-any": 6,
                 "ruff:backend/app/core/settings.py|E721": 5})
    assert good == [], good

    # ① 今天 runner 上真实出现过的形状
    bad = only({"eslint:frontend-electron\\src\\api\\client.ts|@typescript-eslint/no-explicit-any": 6})
    assert len(bad) == 1 and "与机器无关" in bad[0], bad
    assert "repo_relative" in bad[0], f"红话没给出路：{bad[0]}"

    # ② 绝对路径（台账进版本库 = 每台机器不一样，本仓那条老律）
    assert len(only({"ruff:/Users/someone/backend/x.py|F401": 1})) == 1
    # ③ 带盘符的那一种（Windows 的绝对路径）
    assert len(only({"ruff:C:\\a\\NovelAI\\backend\\x.py|F401": 1})) == 1
    # ④ `..` 拼出来的跨越仓外的键
    assert len(only({"eslint:frontend-electron/../secrets/x.ts|no-explicit-any": 1})) == 1
    # ⑤ 前缀读不出工具（`merged_baseline` 只会写 ruff:/eslint:，别的都是第二套真相）
    assert len(only({"pylint:backend/x.py|W0611": 1})) == 1
    # ⑥ 没有规则码（`|` 后面是空）
    assert len(only({"ruff:backend/x.py|": 1})) == 1
    # ⑦ 扫描面为空不算通过
    empty = only({})
    assert len(empty) == 1 and "扫描面" in empty[0], empty
    missing = gate.ledger_key_shape_gaps(ROOT, tmp_path / "没有这个文件.json")
    assert len(missing) == 1 and "没有台账文件" in missing[0], missing

    # ⑧ 显眼的怪键是设计：`OUTSIDE_REPO/<文件名>` 不许被这条判据判死（它正是"折不动"那条出路）
    assert only({"ruff:OUTSIDE_REPO/weird.js|F401": 1}) == [], "误报了唯一的合法例外"

    # 本仓今天的读数
    assert gate.ledger_key_shape_gaps(ROOT, gate.BASELINE_PATH) == []


def test_the_asset_guard_recognizes_the_same_target_on_a_windows_shaped_prefix(
        monkeypatch) -> None:
    """作者资产那条"覆盖前留底"的防线，落点判据在 Windows 的形状上必须认得同一个人（v6.3）。

    产地是第六次真跑（Windows runner）：后端套件 `156 failed, 2281 passed, 20 errors`，
    样本两行都是 `ValueError: 不是受保护的作者资产落点，不该走这条防线: 'conflicts'`。
    病在这一句：`PurePosixPath(str(relative)).parts` —— Windows 上那个 `str(...)` 是
    `.novelai\\world_bible\\conflicts.json`，而 `PurePosixPath` **不认反斜杠是分隔符**，
    整串变成一段 ⇒ 前缀比对恒假 ⇒ 这条防线在那台机器上**每一次都认不出落点**（mac 恒绿）。
    这不是测试的债：同一份代码装在 Windows 用户机器上，AI 整份盖掉 `outline.json` 之前
    不会留底，而 L0-8 那条"作者退得回去"的承诺正是靠它。
    """
    from app.services.world_bible import assets

    # 把这台机器冒充成那台：`_RELATIVE_WB` 换成 Windows 那一种 Path 对象
    monkeypatch.setattr(assets, "_RELATIVE_WB", PureWindowsPath(".novelai/world_bible"))
    assert assets.target_from_name("conflicts") == "conflicts.json", \
        "Windows 形状的前缀下认不出落点 ⇒ 就是那 156 条红的形状"
    assert assets.target_from_name("story_outline.md") == "story_outline.md"
    assert assets.target_from_name("../x") is None, "归一以后也不许放行仓外的名字"
    # 账本里**已经写下的**反斜杠形状（Windows 用户的事件记录）也要认得：读回不认=那张卡静默空
    assert assets.target_from_relative_path(r".novelai\world_bible\outline.json") == \
        "outline.json"

    monkeypatch.undo()
    assert assets.target_from_name("conflicts") == "conflicts.json", "mac 那一侧不许被改坏"
    assert assets.target_from_relative_path(".novelai/world_bible/outline.json") == "outline.json"


def test_a_posix_read_of_an_os_path_is_a_shape_not_a_runtime(tmp_path: Path) -> None:
    """把这台机器的路径形状当字符串的四种写法，要红在门禁里，而不是等另一台机器报一片（v6.3）。

    `str(Path)` 在 mac 上永远产出 `/` ⇒ 这些代码在本机跑一万次都是绿的：又一次"本机照不出来"。
    所以判的是**写法**（AST），四条各对一个产地：

    ① `PurePosixPath(str(...))` —— 第六次真跑 `156 failed`（判据本体见上一条测试）。
    ② `str(<X>.relative_to(<Y>))` —— 第七次真跑点名念回来的五组：
       `{'langgraph_agent\\transcript.py': 1}`、`格式名出现了第二个产地`、
       `改法的形状长出第二个…`、`埋点入口长出了第…`、`拿身份证号（身份号…`。
       根因是同一个：**封条的键由这台机器造**，换一台机器就是另一批键，
       于是"只有一处产地"被读成"长出了第二处"。本仓这类键有 54 处（已全部改成 `as_posix()`）。
    ③ TS 侧的 `.slice(<根>.length)` —— 同一次真跑前端栏里那四条 `not ok`。
    ④ 带段边界的 `/` 字面量去含 `str(路径)`（或它喂出来的名字）—— 第八次真跑那两条
       `tests/test_module_imports.py`：病在**豁免条件**里。①②③ 红的是判据，这次红的是
       "判据少看了一眼"：豁免瞎了，测试里的输入样本就被当病灶抓走。
    """
    def git_run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")

    git_run("init", "-q")
    target = tmp_path / "a.py"

    def gaps_of(source: str) -> List[str]:
        target.write_text(source, encoding="utf-8")
        git_run("add", "-f", "a.py")
        # 只看①②那两半（`.ts` 那一份此刻还没有文件，它的"扫描面空了"由下面第③段单独判）
        return [g for g in gate.path_key_separator_gaps(tmp_path) if g.startswith("a.py:")]

    bad = gaps_of("from pathlib import PurePosixPath\n"
                  "def f(rel):\n    return PurePosixPath(str(rel)).parts\n")
    assert len(bad) == 1 and "PurePosixPath" in bad[0], bad
    assert "as_posix" in bad[0], f"红话没给出路：{bad[0]}"

    # 正路两种：生产端就折成 posix；边界上显式把两种分隔符都认（assets._relative_parts 那种）
    assert gaps_of("from pathlib import PurePosixPath\n"
                   "def f(p):\n    return PurePosixPath(p.as_posix()).parts\n") == []
    assert gaps_of("from pathlib import PurePosixPath\n"
                   "def f(rel):\n    return PurePosixPath(str(rel).replace('\\\\', '/')).parts\n") == [], \
        "误报了那条**显式折分隔符**的边界：它正是这次修完的形状"

    # ② 第七次真跑那五组点名（`{'langgraph_agent\\transcript.py': 1}` 那一族）：
    #    封条的**键**由这台机器的 `str(relative_to(...))` 造出来 ⇒ 换一台机器就是另一批键。
    leak = gaps_of("def f(p, root):\n    return str(p.relative_to(root))\n")
    assert len(leak) == 1 and "relative_to" in leak[0], leak
    assert "as_posix" in leak[0], f"红话没给出路：{leak[0]}"
    assert gaps_of("def f(p, root):\n"
                   "    return p.relative_to(root).as_posix()\n") == [], "误报了正路"
    # ⚠️ 这三种"嵌套 / 换行"的写法必须一起抓住：我用一把**正则**扫全仓改这 54 处时，
    # 恰好漏掉了下面前两种（`Path(project_path)` 里那对括号、以及跨行的 `str(`）——
    # 判据按 AST 走，正是它比正则强的地方，这条不是装饰。
    nested = gaps_of("from pathlib import Path\n"
                     "def f(p, root):\n    return str(p.relative_to(Path(root)))\n")
    assert len(nested) == 1, f"嵌套一层括号就漏掉了：{nested}"
    multiline = gaps_of("def f(p, root):\n    return str(\n        p.relative_to(root)\n    )\n")
    assert len(multiline) == 1, f"换成三行写法就漏掉了：{multiline}"
    # 与本轮无关的 `str(...)` 不许顺手判进来（判多了，第二天就有人整条关掉）
    assert gaps_of("def f(x):\n    return str(x)\n") == []

    # ④ 第八次真跑那两条（`['backend\\tests\\t…`）：**豁免条件**带了这台机器的分隔符。
    #    它与 ② 同一个病、不同形状——这里没有 `relative_to`，`str()` 先落进了一个名字，
    #    所以 ② 抓不到它。把当初那两行原样搬进来判一次，改回去就必须红。
    regrowth = ("def _own_py_files():\n    return []\n\n"
                "def _code(root):\n"
                "    for p in _own_py_files():\n"
                "        rel = str(p)\n"
                "        if \"/tests/\" in rel:\n"
                "            continue\n"
                "        yield p\n")
    leak4 = gaps_of(regrowth)
    assert len(leak4) == 1 and "豁免" in leak4[0], leak4
    assert "as_posix" in leak4[0], f"红话没给出路：{leak4[0]}"
    # 不落名字、当场就比对的写法，同一把尺子也要抓住
    assert len(gaps_of("def f(root):\n"
                       "    for p in root.rglob(\"*.py\"):\n"
                       "        if \"/tests/\" in str(p):\n"
                       "            return True\n")) == 1, "换成 `in str(p)` 就漏掉了"
    # 前缀判法同理：`str(路径)` 的形状在 Windows 上是反斜杠，`endswith("/dist/")` 恒假
    assert len(gaps_of("def f(root):\n"
                       "    for p in root.rglob(\"*.js\"):\n"
                       "        if str(p).endswith(\"/dist/index.js\"):\n"
                       "            return p\n")) == 1, "`endswith` 那一半是 `str(路径)` 时漏掉了"
    # 正路两条：先折形状，或干脆按段判（`parts` 与机器无关）
    assert gaps_of("def f(p):\n    rel = p.as_posix()\n"
                   "    return \"/tests/\" in rel\n") == [], "误报了这次修完的正路"
    assert gaps_of("def f(p):\n    return \"tests\" in p.parts\n") == [], "误报了按段判的正路"
    # ⚠️ 反向的一半（本轮实测撞上的三条）：**读异常消息**的断言里也有 `in str(...)`，
    # 但那一句里没有路径 ⇒ 判进来就是按误报在跑。第一版正是按"任何 `str(x)`"判的，
    # 全仓当场红 3 条；误报的下一步一定是放宽判据，所以这里把三条原样钉住。
    messages = (
        "def f(exc):\n    assert \"pro/monthly\" in str(exc.value.detail)\n\n"
        "def g(refused):\n    reason = str(refused.value)\n"
        "    assert \"bible/entry/adoption\" in reason\n\n"
        "def h(caught):\n    assert \"/api/bible/entry/proposal\" in str(caught.value)\n")
    assert gaps_of(messages) == [], \
        f"把读异常消息的断言判进来了（本轮那 3 条误报）：{gaps_of(messages)}"
    # 路由字符串住在源码里，与这台机器无关 ⇒ 同样不许判进来
    assert gaps_of("def f(paths):\n    return [p for p in paths if \"/ws-agent\" in p]\n") == [], \
        "把路由前缀判成路径了"

    # ③ TS 那一侧的同一族（第七次真跑前端栏里那四条 `not ok`）：封条把绝对路径
    #    折成 `src` 之下的相对名时，`fileURLToPath` 给的是**这台机器**的分隔符。
    def ts_gaps_of(source: str) -> List[str]:
        (tmp_path / "seal.ts").write_text(source, encoding="utf-8")
        git_run("add", "-f", "seal.ts")
        return [g for g in gate.path_key_separator_gaps(tmp_path) if g.startswith("seal.ts")]

    bad_ts = ts_gaps_of("const SRC_ROOT = fileURLToPath(new URL('../', import.meta.url))\n"
                        "const SOURCES = walk(dir).map((f) => f.slice(SRC_ROOT.length))\n")
    assert len(bad_ts) == 1 and "slice" in bad_ts[0], bad_ts
    assert ts_gaps_of("const relOf = (abs: string) =>\n"
                      "  abs.slice(SRC_ROOT.length).split('\\\\').join('/')\n") == [], \
        "误报了本仓修完之后那个形状（折符紧跟在 slice 后面）"
    # ⚠️ 反向的一半：**不许**把"剥前缀"这个常规写法一起抓进来。
    # 第一版按 `[A-Za-z_$]\\w*\\.length` 扫，当场红在两处与路径无关的产品代码上
    # （`GHOST_PREFIX`、`displayValues`）—— 误报的下一步一定是放宽判据，所以这里钉住不误报。
    assert ts_gaps_of("const name = link.target.slice(GHOST_PREFIX.length)\n"
                      "const rest = values.slice(displayValues.length)\n") == [], \
        "把 TS 里\"剥前缀\"的常规写法判进来了 ⇒ 这条尺子按误报在跑"

    # 扫描面为空不算通过
    git_run("rm", "--cached", "-q", "a.py")
    target.unlink()
    git_run("rm", "--cached", "-q", "seal.ts")
    (tmp_path / "seal.ts").unlink()
    empty = gate.path_key_separator_gaps(tmp_path)
    assert len(empty) == 2 and all("扫描面" in g for g in empty), \
        f"两半（python 那一份与 `.ts` 那一份）都要各自喊出\"扫描面空了\"：{empty}"

    # 本仓今天的读数（全仓一处都不许剩）
    assert gate.path_key_separator_gaps(ROOT) == []


def test_the_gate_names_which_tests_failed_instead_of_the_last_three_lines() -> None:
    """一次套件红了，读数必须**点名到哪些测试**，而不是最后三行（v6.3）。

    产地还是第六次真跑那两句：
    · 后端 `156 failed` 只剩两条 ERROR，而且是**同一个原因的两遍**——散在哪些文件、有几种病，
      一个字都没有；
    · 前端 `# skipped 0 / # todo 0 / # duration_ms 3772.8668`：最后三行是三个**计数器**，
      连"哪一条挂了"都不说。
    ⇒ 这是本口反复在修的同一件事（红要红在能被读到的地方），只不过这次的读者是**下一次的我**：
    读数不够，下一轮就还是"改一条、再跑一轮"。
    """
    py = "\n".join([
        "FAILED tests/test_a.py::test_one - ValueError: 不是受保护的作者资产落点",
        "FAILED tests/test_a.py::test_two - ValueError: 不是受保护的作者资产落点",
        "ERROR tests/test_b.py::test_three - KeyError: 'x'",
        "156 failed, 2281 passed, 20 errors in 231.84s",
    ])
    tail = gate.suite_tail(py, "", 1)
    assert "tests/test_a.py×2" in tail, tail
    assert "tests/test_b.py×1" in tail, tail
    assert "156 failed" in tail, f"总量那句 summary 丢了：{tail}"

    # node --test 那种：旧写法念出来的就是这次的三个计数器
    node = "\n".join(["not ok 3 - lib parses the outline", "# fail 3",
                      "# skipped 0", "# todo 0", "# duration_ms 3772.8668"])
    node_tail = gate.suite_tail(node, "", 1)
    assert "not ok 3" in node_tail, node_tail
    assert "# fail 3" in node_tail, node_tail

    # 绿的时候别把日志刷爆：还是最后三行
    assert gate.suite_tail("a\nb\nc\nd", "", 0) == "b / c / d"

    # 捞不到可点名的行 ⇒ 退回"最后十二行"，绝不退回空串（空串读起来像"没问题"）
    fallback = gate.suite_tail("\n".join(str(i) for i in range(30)), "", 1)
    assert fallback and "29" in fallback and "18" in fallback, fallback
    assert " 17" not in f" {fallback}", "退回时也不该把整段日志倒出来（只取最后十二行）"
    assert gate.suite_tail("", "", 1) == ""

    # ⚠️ 第八次真跑吃的账：一个文件红了 16 条，读数只带了**第一条**的原文，
    # 剩下 15 条是谁全靠猜（还派了个子代理去那两个文件里推断名单）。
    # `×N` 说数量、原文说性质，只有**名字**说位置——三者缺一，下一轮就还是"改一条、再跑一轮"。
    many = "\n".join(
        f"FAILED tests/big.py::test_number_{i} - AssertionError: 同一个原因的第 {i} 遍"
        for i in range(1, 13)
    )
    named = gate.suite_tail(many, "", 1)
    for i in range(1, 13):
        assert f"test_number_{i}" in named, f"这一条没被点到名（只剩一条代表）：{named}"
    assert "tests/big.py×12" in named, named
    # node 那一侧同理：`not ok 12 - 名字` 里的名字就是唯一可用的位置信息
    node = gate.suite_tail("not ok 12 - 封条：路径只有一个构造点\nnot ok 13 - 防抖那段界\n"
                           "# fail 2\n", "", 1)
    assert "封条：路径只有一个构造点" in node and "防抖那段界" in node, node

    # ⚠️ 第九次真跑吃的第二笔账：`14 failed, 2445 passed, 10 skipped`。
    # 那 10 条 skipped 是**上一轮我亲手改出来的**（前提在那台机器上不存在的红 ⇒ `skip` + 理由），
    # 而读数只给了我一个计数器——哪 10 条、各自说了什么"为什么判不了"，一个字都没有。
    # 这与 `# skipped 0 / # todo 0 / # duration_ms` 是同一个病，只是换了主体：
    # 这一族的"判不了"本来就**只有那句理由**是读数，念不出来等于这一格白改。
    # ⚠️ 形状以**真读数**为准，不按想象写（第十次真跑之后由下面那条探针格实测订正）：
    # pytest 的 FAILED 行是 `文件::测试名 - 断言`，而 SKIPPED 行是 `SKIPPED [1] 文件:行号: 理由`
    # ——**没有 `::测试名`**。上一轮我手写的样本编成了 `SKIPPED 文件::名字 - 理由`，
    # 于是这一格绿在一段 pytest 永远不会吐出的文本上（"验了怎么念，没验是不是这样"）。
    # 位置那一维因此只能落在 `文件:行号` 上——它同样定位得准，但别假装那里有名字。
    mixed = "\n".join([
        "FAILED tests/test_a.py::test_one - AssertionError: 真病灶",
        "SKIPPED [1] tests/test_b.py:120: 这台 bash 不吞非 ASCII 字节〔linesep='\\r\\n』",
        "SKIPPED [1] tests/test_c.py:1772: 这棵树只有 1 个 commit ⇒ 日期判不了",
        "1 failed, 2 passed, 10 skipped in 236.46s",
    ])
    both = gate.suite_tail(mixed, "", 1)
    assert "判不了 2 条" in both, both
    assert "test_b.py:120" in both and "test_c.py:1772" in both, f"skipped 没点名到位置：{both}"
    assert "个 commit" in both, f"skipped 的理由没带回来（只有位置等于没说）：{both}"
    # 而"一条都没跳过"时不许凭空多出这一栏（读数里不许有编出来的格子）
    assert "判不了" not in gate.suite_tail("FAILED tests/test_a.py::test_one - x\n", "", 1)

    # ⚠️ 第十次真跑暴露的**是我上一轮自己造的回归**：名字列全之后，窗口里那条"代表原文"
    # 仍然以 `FAILED 文件::测试名 - ` 开头，而那条吞字测试的名字本身就有 108 字 ⇒
    # 110 字的窗口被标识符吃干，**断言正文一个字都没回来**，我上一轮特意加进去的
    # `_machine_note()`（linesep / os.name / bash 版本）全部被截掉。
    # 三维各占一格：`×N` 数量、名单位置、这一截性质——补一维把另一维挤掉等于没补。
    long_name = "test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name"
    assert len(f"tests/test_windows_delivery.py::{long_name}") > 100, "夹具前提：名字确实很长"
    eaten = gate.suite_tail(
        f"FAILED tests/test_windows_delivery.py::{long_name} - "
        "AssertionError: linesep='\\r\\n' bash=GNU bash 5.2.0 前48字节=b'set -euo'\n", "", 1)
    assert "linesep" in eaten and "bash 5.2" in eaten, f"标识符又把断言挤掉了：{eaten}"
    assert long_name in eaten or long_name in gate.suite_tail(
        f"FAILED tests/test_windows_delivery.py::{long_name} - ok\n", "", 1), "名字那一栏不许丢"
    # 没有 " - 断言" 的那种行（`FAILED 文件::名字` 裸行）不许被剥成空串
    bare = gate.suite_tail(f"FAILED tests/x.py::{long_name}\n", "", 1)
    assert long_name in bare, f"剥前缀把整行剥没了：{bare}"


def test_the_gate_pytest_command_actually_produces_skipped_lines(tmp_path: Path) -> None:
    """门禁那条 pytest 命令必须**真的吐出 SKIPPED 行**（第十次真跑吃的那笔账）。

    第九轮我把 6 条"前提在这台机器上不存在"的红改成 `skip` + 理由，又在 `suite_tail`
    加了「判不了 N 条（skipped ≠ passed）」那一栏——本机夹具喂的是**我手写的** SKIPPED 行，
    两条都绿。第十次真跑的读数却证明那一栏**一次也不会出现**：pytest 的 `-q` 默认
    不把 SKIPPED 写进 stdout，`11 skipped` 只是一个计数器。
    ⇒ 这是本口那条律的又一次兑现：**判据不许红在一段根本没有读数的文本上**；
      而夹具也不许绿在一段**永远不会有**的文本上——手写的样本只验了"怎么念"，没验"有没有"。
    所以这一格不扫字符串：它拿门禁表里那**一串参数**去跑一个真会 skip 的探针文件，
    再把真输出喂给 `suite_tail`。删掉 `-rs` ⇒ 这一格当场红（而不是下一轮 Actions 红）。
    """
    rows = [r for r in _gate_checks_table() if "pytest" in " ".join(r[1])]
    assert rows, f"门禁检查表里没有后端套件那一行：{[r[0] for r in _gate_checks_table()]}"
    cmd = rows[0][1]
    flags = cmd[cmd.index("pytest") + 1:]
    assert flags, "门禁那行 pytest 没有任何参数（读数无从产生）"

    probe = _write_lf(
        tmp_path / "test_probe_reading.py",
        "import pytest\n\n\n"
        "def test_probe_skipped():\n"
        '    pytest.skip("夹具：这台机器上没有那个前提")\n\n\n'
        "def test_probe_passed():\n    assert True\n",
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    proc = subprocess.run([sys.executable, "-m", "pytest", *flags, str(probe)],
                          cwd=str(tmp_path), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
    assert proc.returncode == 0, f"探针本身没跑起来（rc={proc.returncode}）：{proc.stdout} {proc.stderr}"
    # 自证一：探针**真的**跳过了（否则"没有 SKIPPED 行"是假绿——什么都没发生的那种安静）
    assert "1 skipped" in proc.stdout, f"夹具失效：探针没跳过，读数无从谈起：{proc.stdout!r}"
    # 自证二：跳过这件事在 stdout 里**有一行**，而且带着理由
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("SKIPPED")]
    assert lines, (
        f"门禁的 pytest 参数 {flags} 跑出来的 stdout 里**没有一行 SKIPPED** ⇒ "
        "『判不了 N 条』那一栏在这台机器上永远不会出现，跳过的理由一条也读不到"
        f"（skipped ≠ passed）：{proc.stdout[-400:]!r}")
    assert "这台机器上没有那个前提" in lines[0], f"SKIPPED 行里没带理由：{lines[0]!r}"

    # 合起来判一次：真读数 + 一条真红 ⇒ suite_tail 必须把两栏都念出来。
    # 位置那一维按**真形状**断（`文件:行号`）：pytest 在 SKIPPED 行里不给 `::测试名`，
    # 上一轮手写夹具给的就是一个不存在的名字——这一格就是为了让那种编出来的形状无处藏。
    mixed = "FAILED tests/test_a.py::test_one - AssertionError: 真病灶\n" + proc.stdout
    tail = gate.suite_tail(mixed, "", 1)
    assert "判不了 1 条" in tail, f"SKIPPED 行有了但那一栏没被念出来：{tail}"
    assert "test_probe_reading.py:" in tail and "这台机器上没有那个前提" in tail, (
        f"读数里的位置/理由与真输出对不上形状：{tail}")


def test_a_real_failure_gets_named_by_the_gate_reading(tmp_path: Path) -> None:
    """一次真红必须**点到名**。这一格的产地是第一次 tag 触发（v1.0.4）的 Windows 读数。

    那一发 `后端测试全套` 退出码 1，念回来的一整串却用 ` / ` 分隔——那是 `suite_tail` 的
    兜底分支（"捞不到可点名的行 ⇒ 最后十二行"），里面只有 warning 与 SKIPPED，
    **一条红都没点到**。根因与第十次那笔账一模一样，只是换了个面：`-q -rs` 不会把
    `FAILED 文件::测试 - 原因` 写进 stdout，而 `_NAMED_FAILURE_RE` 只认那个开头。
    上一轮我给 SKIPPED 补了 `-rs`，却没给 FAILED 补 `-rf` ⇒ **同一枚硬币只翻了一面**。

    所以这一格不喂手写样本（那样只验"怎么念"，不验"有没有"，正是上一轮的病）：
    拿门禁表里那一串**真参数**去跑一个真会红的探针文件，再问三件事——
    ① stdout 里有没有 `FAILED ` 行（`-rsf` 里那一维的产地自证）；② `suite_tail` 有没有点到那个名字；
    ③ 总量那一维在不在最前（被 `_NAMED_TAIL_CHARS` 截掉就等于没说）。
    最后把 `FAILED ` 行**全删**模拟"那一维哪天不生效"：那也必须还能点名
    （FAILURES 段的标题行 `___ 测试名 ___` 是第二层产地）。

    变异读数（三发，都是本机实跑，各红在自己的点上）：
    · 把命令里的 `-rsf` 拆成 `-rs -rf` ⇒ **本格与 `..._produces_skipped_lines` 一起红**
      ——`-r` 的字符集是**覆盖**不是叠加，两面旗写法会让 SKIPPED 那一栏永远消失；
    · 撤掉 `suite_tail` 的段标题兜底 ⇒ 最后那一断言红；
    · 第一版把总量写成"必须带 `=+` 装饰"⇒ 本格红在 `没数到总量那一行`（`-q` 不给装饰）。

    ⚠️ 2026-12-04 第二次红**不在本机**：作者那台跑门禁时它红了一次（`1 failed, 2709 passed`），
    而同一棵树在本机裸跑两次全绿（`2710 passed`）、走真门禁也绿 —— 总量对得上（2711 收集数一致），
    说明不是版本漂移，是**那台机器的环境**。而 `suite_tail` 只回传了尾巴，断言正文被截掉，
    于是"红在哪一道"这件事当时没人答得上来。所以本格补一条：**红话自带证据**。
    它不是放宽判据（四道断言一条没动），而是让下一次红自己说明解释器、参数、返回码、
    影响 pytest 的环境变量与原文末尾——省掉一轮来回，也不再靠猜。
    """
    rows = [r for r in _gate_checks_table() if "pytest" in " ".join(r[1])]
    assert rows, f"门禁检查表里没有后端套件那一行：{[r[0] for r in _gate_checks_table()]}"
    cmd = rows[0][1]
    flags = cmd[cmd.index("pytest") + 1:]

    probe = _write_lf(
        tmp_path / "test_probe_red_reading.py",
        "def test_the_one_that_is_red():\n"
        '    assert 1 == 2, "探针：这条必须红"\n\n\n'
        "def test_the_one_that_passes():\n    assert True\n",
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    proc = subprocess.run([sys.executable, "-m", "pytest", *flags, str(probe)],
                          cwd=str(tmp_path), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
    out = proc.stdout + proc.stderr

    # 红话自带证据：任何一个断言红，都把这次真跑的环境与原文一起印出来。
    # 只印"没点到名"是不够的——2026-12-04 作者那台红了一次，而本机同一棵树全绿，
    # 那一轮就卡在"到底哪一道红、那台机器有什么不一样"，两轮都没问出来。
    def diag() -> str:
        watched = ("PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONWARNINGS",
                   "PYTHONOPTIMIZE", "PYTHONIOENCODING", "LC_ALL", "LANG", "TZ",
                   "CI", "TERM", "COLUMNS", "HOME", "TMPDIR")
        seen = {k: env[k] for k in watched if env.get(k)}
        return ("\n   ── 这一次真跑的读数 ──"
                f"\n   解释器：{sys.executable}（{sys.version.split()[0]}）"
                f"\n   参数：{flags}"
                f"\n   返回码：{proc.returncode}｜stdout {len(proc.stdout)} 字符｜stderr {len(proc.stderr)} 字符"
                f"\n   环境（只列影响 pytest 读数的）：{seen or '（一个都没设）'}"
                f"\n   原文末尾：\n{out[-1500:]}")

    # 自证零：探针**真的**红了（否则"点名到了"是拿一段什么都没发生的安静造出来的绿）
    assert proc.returncode != 0 and "1 failed" in out, (
        f"夹具失效：探针没红。rc={proc.returncode}，尾部：{out[-300:]!r}{diag()}")

    failed_lines = [ln for ln in out.splitlines() if ln.strip().startswith("FAILED ")]
    assert failed_lines, (
        f"门禁的 pytest 参数 {flags} 跑出来的 stdout 里**没有一行 FAILED** ⇒ "
        "`suite_tail` 无米下锅，一轮真红只会退回『最后十二行』（v1.0.4 那一发的病）"
        f"{diag()}")

    tail = gate.suite_tail(out, "", proc.returncode)
    assert "test_the_one_that_is_red" in tail, f"一次真红没被点到名：{tail}{diag()}"
    assert tail.startswith("总量：") and "1 failed" in tail.split(";;")[0], (
        f"总量那一维没排在最前：{tail}{diag()}")
    assert "这条必须红" in tail, f"点到了名却没说性质（断言正文丢了）：{tail}{diag()}"

    stripped = "\n".join(ln for ln in out.splitlines()
                         if not ln.strip().startswith("FAILED "))
    assert not any(ln.strip().startswith("FAILED ") for ln in stripped.splitlines())
    tail2 = gate.suite_tail(stripped, "", proc.returncode)
    # ⚠️ 只断"名字在读数里"是**假绿**：本机实测过一次——撤掉段标题那一层之后本格仍然通过，
    # 因为兜底的"最后十二行"里恰好印着 `def test_the_one_that_is_red():` 那行源码。
    # 所以要断的是**来路**：点名必须写明它取自 FAILURES 段标题，而不是撞上的。
    assert "取自 FAILURES 段标题" in tail2 and "test_the_one_that_is_red" in tail2, (
        f"`-rsf` 的 f 缺席时没走第二层产地（或走了却没自报来路）：{tail2}")


def test_the_workflow_has_no_cache_config_that_does_nothing(tmp_path: Path) -> None:
    """`cache:` 写在**不认它的 action** 上 = 死配置。这一格的产地是作者从 Actions 日志念回来的那句。

    形状：`actions/setup-python` 上写 `cache: uv` + `cache-dependency-path: backend/uv.lock`，
    而那个 action 不实现 uv ⇒ 日志念 `Caching for 'uv' is not supported`。
    ⚠️ 它**不是红**：那一步绿、包照样装、退出码 0，只是一次缓存都没发生过。
    所以这条属于"看起来完全正常的两句同时成立的话"那一族：
    "我们缓存了 uv"（那两行 yml 说的）与"从来没缓存过"（实际耗时说的）——
    而下一个人只会相信配置里写着的东西，不会去量缓存命中。
    正反两半一起钉：`cache: pip`（那个 action 真认识的）与 `setup-uv` 的 `enable-cache`（正路）不许被误报。
    """
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)

    def only(text: str) -> List[str]:
        for stale in wd.glob("*.yml"):
            stale.unlink()
        (wd / "a.yml").write_text(text, encoding="utf-8")
        return gate.workflow_dead_cache_gaps(tmp_path)

    bad = only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
               "      - uses: actions/setup-python@v5\n        with:\n"
               "          python-version: \"3.12\"\n          cache: uv\n"
               "          cache-dependency-path: backend/uv.lock\n")
    assert len(bad) == 1 and "is not supported" in bad[0], bad
    assert "setup-uv" in bad[0], f"红话没给出路（uv 的缓存该由谁管）：{bad[0]}"

    assert only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
                "      - uses: actions/setup-python@v5\n        with:\n"
                "          python-version: \"3.12\"\n          cache: pip\n"
                "          cache-dependency-path: backend/requirements.txt\n") == [], \
        "误报了：pip 正是那个 action 实现的缓存后端"

    assert only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
                "      - uses: astral-sh/setup-uv@v7\n        with:\n"
                "          enable-cache: true\n") == [], "误报了正路：uv 的缓存就该写在这里"

    assert only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
                "      - uses: actions/setup-node@v7\n        with:\n"
                "          node-version: 22\n          cache: pnpm\n") == [], \
        "误报了：setup-node 认识 pnpm，而这里写的正是它"

    # ⚠️ 这张"谁认识哪些值"的表**双向错过**：上一版把 npm/yarn/pnpm 记在 setup-python 名下
    # （那是文档印象），错的方向有两个——`cache: poetry`（v5 与 v7 的 action.yml 里
    # `inputs.cache.description` 那句 `Supported values: pip, pipenv, poetry` 都列着它）会被冤枉红，
    # 而 `cache: pnpm` 会被放绿：恰恰是这条判据生下来要抓的那个形状。两个方向各钉一次。
    assert only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
                "      - uses: actions/setup-python@v7\n        with:\n"
                "          python-version: \"3.12\"\n          cache: poetry\n"
                "          cache-dependency-path: backend/poetry.lock\n") == [], \
        "误报了：poetry 在 setup-python 那句 Supported values 里，实测读数（2026-11-16）"

    bad = only("name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
               "      - uses: actions/setup-python@v7\n        with:\n"
               "          python-version: \"3.12\"\n          cache: pnpm\n")
    assert len(bad) == 1 and "is not supported" in bad[0], bad
    assert "setup-node" in bad[0], f"红话没给出路（node 系的缓存该写在哪一格）：{bad[0]}"

    # 本仓今天的读数：那两行死配置已经摘掉，只剩 setup-uv 那一处产地
    assert gate.workflow_dead_cache_gaps(ROOT) == [], gate.workflow_dead_cache_gaps(ROOT)


#: 一份"形状与 `ci-preflight.sh` 同一族"的最小脚本：读的是发布面 token 那一族。
#: 注释里那句 `GITHUB_TOKEN` 是给"注释不算读取"这一半当靶子用的。
_PREFLIGHTISH_SCRIPT = (
    "#!/usr/bin/env bash\n"
    "# 注释里提一句 AWS_SECRET_ACCESS_KEY 不算它在读\n"
    'if [[ "${GITHUB_REF:-}" == refs/tags/v* ]] && [ -z "${AWS_SECRET_ACCESS_KEY:-}" ]; then\n'
    '    echo "::error::去配 R2 的写凭据"; exit 1\n'
    "fi\n"
)
# 一个脚本读**两条通道**：换介质之后这是常态（桶名 + 密钥不是一回事），
# 而它正是旧那条"同通道给一个就算递到"的口径失效的地方。
_PREFLIGHTISH_TWO = (
    "#!/usr/bin/env bash\n"
    '[ -n "${R2_BUCKET:-}" ] || { echo "::error::缺桶名"; exit 1; }\n'
    '[ -n "${AWS_SECRET_ACCESS_KEY:-}" ] || { echo "::error::缺密钥"; exit 1; }\n'
)


def _delivery_gaps(tmp_path: Path, workflow_text: str, script_text: str = _PREFLIGHTISH_SCRIPT,
                   script_name: str = "p.sh") -> List[str]:
    """摆一个"workflow + 它调的那条脚本"的最小现场，把判据的读数原样交回去。"""
    wd = tmp_path / ".github" / "workflows"
    sd = tmp_path / "scripts"
    wd.mkdir(parents=True, exist_ok=True)
    sd.mkdir(parents=True, exist_ok=True)
    for stale in wd.glob("*.yml"):
        stale.unlink()
    (sd / script_name).write_text(script_text, encoding="utf-8")
    (wd / "a.yml").write_text(workflow_text, encoding="utf-8")
    return gate.workflow_secret_delivery_gaps(tmp_path)


def test_a_step_that_runs_a_credential_script_but_never_gets_the_secret_is_red(
        tmp_path: Path) -> None:
    """**这一格生下来的那一天就抓到了它要抓的东西**：v1.0.1 那一发的预检步骤只有 `run:`。

    `run:` 步骤不会自动拿到 secret —— 不写 `env:` 时脚本读到的是空串。
    于是那条判据念的「请去配 RELEASE_PAT」是一句**够不着的出路**：作者照做、重跑，
    读数一字未变。这一族红比漏判贵，因为它把"照着红话做事的人"挡在门外，
    而第二天就会有人嫌这一格碍事把它关掉。
    正反两半一起钉：给了任意一个同通道别名就算递到（脚本本来就写成一级 fallback），
    job 级 `env:` 同样算（步骤继承它），多行 `run: |` 里的脚本引用也照样看得见。
    """
    head = "name: x\njobs:\n  windows:\n    runs-on: windows-latest\n    steps:\n"
    step = ("      - name: 交付前提预检\n        id: preflight\n        shell: bash\n"
            "        run: bash scripts/p.sh\n")

    bad = _delivery_gaps(tmp_path, head + step)
    assert len(bad) == 1, f"一步一次只该念一条（那一格只读一条通道）：{bad}"
    assert "交付前提预检" in bad[0] and "scripts/p.sh" in bad[0], bad[0]
    assert "AWS_SECRET_ACCESS_KEY" in bad[0], f"红话没点出是哪个变量：{bad[0]}"
    assert "env:" in bad[0], f"红话没给出路（先把名字递进这一步）：{bad[0]}"

    # 出路写了就绿：脚本读哪个名字，就得把哪个名字递进来
    assert _delivery_gaps(tmp_path, head +
                          "      - name: 交付前提预检\n        env:\n"
                          "          AWS_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_ACCESS_KEY }}\n"
                          "        shell: bash\n        run: bash scripts/p.sh\n") == [], \
        "误报了：AWS_SECRET_ACCESS_KEY 正是脚本读的那个名字"

    # **一个名字一条通道**（换介质之后改的就是这一条口径）：
    # 旧那一族里 `GH_TOKEN`/`GITHUB_TOKEN` 是脚本自己写的一级 fallback，给一个就算递到；
    # 今天桶名与密钥不是彼此的 fallback —— 只递一样，另一样在脚本里还是空串。
    # 把它们归成一个通道就会把"少配一样"读成"这条通道配过了"。
    two = "      - name: 交付前提预检\n        env:\n" \
          "          AWS_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_ACCESS_KEY }}\n" \
          "        shell: bash\n        run: bash scripts/p.sh\n"
    half = _delivery_gaps(tmp_path, head + two, script_text=_PREFLIGHTISH_TWO)
    assert len(half) == 1 and "R2_BUCKET" in half[0], (
        f"只递了密钥没递桶名，这一格却没念出缺桶名：{half}")
    both = ("      - name: 交付前提预检\n        env:\n"
            "          AWS_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_ACCESS_KEY }}\n"
            "          R2_BUCKET: ${{ vars.R2_BUCKET }}\n"
            "        shell: bash\n        run: bash scripts/p.sh\n")
    assert _delivery_gaps(tmp_path, head + both, script_text=_PREFLIGHTISH_TWO) == [], \
        "两样都递了还红：那这条判据拦的是它自己"

    # job 级 env 同样算递到（步骤继承 job 的环境）
    assert _delivery_gaps(tmp_path,
                          "name: x\njobs:\n  windows:\n    runs-on: windows-latest\n"
                          "    env:\n      AWS_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_ACCESS_KEY }}\n"
                          "    steps:\n"
                          "      - name: 交付前提预检\n        run: bash scripts/p.sh\n") == [], \
        "误报了 job 级 env：步骤继承它，脚本读得到"

    # 多行 `run: |`：脚本引用在正文里而不在 `run:` 那一行——漏了它这一格就等于没在看
    bad = _delivery_gaps(tmp_path, head +
                         "      - name: 交付前提预检\n        shell: bash\n        run: |\n"
                         "          set -euo pipefail\n          bash scripts/p.sh\n")
    assert len(bad) == 1, f"多行 run 里的脚本引用没被看见，这一格是假绿：{bad}"

    # 单行 `- run: bash scripts/p.sh`（没有 `name:`）：正文在这一行本身。
    # 第一版把整条当 `name` 收，`run` 恒空 ⇒ 这种最常见的简写在这一格里是**静默盲区**；
    # 照出它的是既有夹具 `_git_repo_with_source_roots`，不是我为自己写的形状。
    bad = _delivery_gaps(tmp_path, head + "      - run: bash scripts/p.sh\n")
    assert len(bad) == 1 and "scripts/p.sh" in bad[0], (
        f"单行 `- run:` 没被看见 ⇒ 这一格对这种写法什么都没扫：{bad}")

    # 不读凭据的脚本不许被牵连：否则下一次没人敢在 workflow 里跑 scripts/*.sh
    assert _delivery_gaps(tmp_path, head + step,
                          script_text="#!/usr/bin/env bash\necho 只念版本号\n") == [], \
        "误报了：这条脚本一个凭据变量都不读"

    # 本仓今天的读数：两处预检都接了线（v1.0.1 那一发缺的就是这两行）
    assert gate.workflow_secret_delivery_gaps(ROOT) == [], gate.workflow_secret_delivery_gaps(ROOT)


def test_the_credential_scope_deliberately_excludes_the_signing_family(tmp_path: Path) -> None:
    """射程是判据的**命门**：签名那一组"未配"是定形过的合法态，不许被这条判据判成病。

    `ci-preflight.sh:140-145` 对 `CSC_LINK` / `APPLE_*` 只判**成对**，未配就出未签名内测包；
    而发布面 token 未配时脚本**直接 exit 1**。两种"未配"不是同一件事，
    把它们套进同一条判据，这条判据就会红在自己写的道理上——本仓那条律说的正是：
    不许让判据红在一条好配置上。
    `*_PAT` 这一族必须在射程内（它就是发布面 token 的另一种写法）。
    """
    reads = gate._credential_env_read_by

    sd = tmp_path / "scripts"
    sd.mkdir(parents=True, exist_ok=True)

    def probe(body: str) -> List[str]:
        p = sd / f"s{len(list(sd.glob('*.sh')))}.sh"
        p.write_text(body, encoding="utf-8")
        return sorted(reads(p))

    assert probe('x="${AWS_SECRET_ACCESS_KEY:-${AWS_ACCESS_KEY_ID:-}}"\n') == \
        ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]
    # 签名组：脚本真的读了它们（预检最后那几行就是），而这条判据刻意不收
    assert probe('echo "CSC_LINK=${CSC_LINK:-}" "APPLE_ID=${APPLE_ID:-}"\n') == []
    # 注释里的名字不算读取（否则每个解释性注释都会把自己判成有病）
    assert probe("# AWS_SECRET_ACCESS_KEY 这里没接线\nx=1\n") == []
    # 脚本自己赋值的变量不算"需要从外面递进来"
    assert probe('export AWS_SECRET_ACCESS_KEY="现场拼的"\nif [ -n "$AWS_SECRET_ACCESS_KEY" ]; then :; fi\n') == []
    # Node 那一侧同样在射程内（交付那一格是 .mjs，读法完全不同）
    assert probe('const k = process.env.AWS_SECRET_ACCESS_KEY ?? ""\n') == ["AWS_SECRET_ACCESS_KEY"]
    assert probe('const BUCKET = process.env.R2_BUCKET ?? ""\nprocess.stdout.write(BUCKET)\n') == ["R2_BUCKET"]
    assert probe('// process.env.AWS_SECRET_ACCESS_KEY 只是注释\nx = 1\n') == []
    # **旧那一族今天已出射程**：没有任何交付脚本再读它们（`release.yml` 里也不许出现，
    # 由 `test_nothing_reaches_the_outside_except_the_one_delivery_job` 钉着）。
    # 留着它们只会让人以为那条通路还被看着。
    assert probe('x="${GH_TOKEN:-${GITHUB_TOKEN:-}}" t="${RELEASE_PAT:-}"\n') == []

    # 端到端再走一次：射程内的名字没接线必须红（红话里要念出那个名字与出路）
    head = "name: x\njobs:\n  windows:\n    runs-on: windows-latest\n    steps:\n"
    step = ("      - name: 交付前提预检\n        shell: bash\n"
            "        run: bash scripts/p.sh\n")
    bad = _delivery_gaps(tmp_path, head + step, script_text='b="${R2_BUCKET:-}"\n')
    assert len(bad) == 1 and "R2_BUCKET" in bad[0], bad

    # Node 那一格也一样：交付步骤跑的是 `node scripts/*.mjs`，只扫 `.sh` 就漏掉了它
    mjs = _delivery_gaps(tmp_path, head +
                         "      - name: 交付\n        shell: bash\n"
                         "        run: node scripts/p.mjs\n",
                         script_text='const b = process.env.R2_BUCKET ?? ""\n',
                         script_name="p.mjs")
    assert len(mjs) == 1 and "R2_BUCKET" in mjs[0], \
        f"交付那一格（Node 写的）不在这条判据的射程里：{mjs}"


def test_a_credential_check_with_nothing_to_look_at_says_so(tmp_path: Path) -> None:
    """分母自证之外还要**命中自证**：扫不到任何"跑脚本的步骤"时不许念成"没问题"。

    这一格有过一次前科（`web_artifact_link_gaps` 返回 `[]` 有两种含义），
    所以这里把第二种含义单独钉住：解析器切不出步骤、或者 workflow 里根本没跑 `scripts/*.sh`
    ⇒ 必须红一句"扫描面不对"，而不是安安静静绿着。
    """
    gaps = _delivery_gaps(tmp_path,
                          "name: x\njobs:\n  windows:\n    runs-on: windows-latest\n    steps:\n"
                          "      - uses: actions/checkout@v7\n")
    assert len(gaps) == 1 and "扫描面不对" in gaps[0], gaps

    # 反面对照一：通路在、只是**引用的那条脚本不在这棵树上** ⇒ 不许念"没在看东西"。
    # 这一半是既有夹具 `_git_repo_with_source_roots` 替我照红的：它的 workflow 引用
    # `scripts/build-electron.sh`，而那棵假树里没有这个文件 ⇒ 第一版把分母定义成
    # "存在且被引用"，于是别人的好夹具红在我这句话上。扫描面的分母是**步骤里的引用**。
    wd = tmp_path / ".github" / "workflows"
    (wd / "a.yml").write_text(
        "name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
        "      - name: 打包\n        run: bash scripts/not-in-this-tree.sh\n", encoding="utf-8")
    assert gate.workflow_secret_delivery_gaps(tmp_path) == [], (
        "误报了：路径写错那一族由 runner 自己报，这一格管的是"
        "「脚本读凭据而那一步没把凭据递进去」")

    # 反面对照二：整棵树上**一个 workflow 都没有** ⇒ 没有这条通路，不判
    # （与 `workflow_dead_cache_gaps` 同一律；误报的代价是下一个人把整格关掉）
    empty = tmp_path / "clean"
    (empty / ".github" / "workflows").mkdir(parents=True)
    assert gate.workflow_secret_delivery_gaps(empty) == []
    assert gate.workflow_secret_delivery_gaps(tmp_path / "no-such-repo") == []


#: 归一那块在 build-electron.sh 里的边界标记（测试**取原文那一块**跑，不在这里抄第二份）
NORMALIZE_BEGIN = "# BEGIN 签名环境归一"
NORMALIZE_END = "# END 签名环境归一"


def _normalize_block() -> str:
    """从真脚本里原样取出"签名环境归一"那一段（产地只有一处，这里不重抄）。"""
    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    start = text.index(NORMALIZE_BEGIN)
    end = text.index(NORMALIZE_END, start) + len(NORMALIZE_END)
    return text[start:end]


def test_an_empty_signing_env_is_treated_as_not_configured(tmp_path: Path) -> None:
    """空串的签名变量必须被归一成"这个变量不存在"——v1.0.6 的 macOS 就是红在这儿。

    读数（作者贴回的 macOS job，`步骤 3/3`）：
        • empty password will be used for code signing  reason=CSC_KEY_PASSWORD is not defined
      ⨯ /Users/runner/work/NovelAI/NovelAI/frontend-electron not a file
    病不是证书，是"未配"的三种说法。链条逐格都有**读数**（本机 app-builder-lib 25.1.8 的产物源码）：
    · `platformPackager.js:604` `chooseNotNull(v1,v2) => v1 == null ? v2 : v1`——**空串不是 null**；
    · `macPackager.js:27` `if (cscLink == null || process.platform !== "darwin") return null`——
      只有这一道闸，所以 `CSC_LINK=""` 过关，被当成"给了一份证书文件"；
    · `codesign.js:36-44` `file = cscLink; file = path.resolve(currentDir, file)`，而
      `path.resolve(项目目录, "") = 项目目录` ⇒ `stat` 存在但 `!isFile()` ⇒ `throw "… not a file"`。
      报错里那个路径正是 `frontend-electron`（**目录**），与读数字字对上。
    ⚠️ 反过来这条推断才是硬的：若 `CSC_LINK` 真的**没定义**，`== null` 就返回 null，走不到签名那步、
    也就念不出这句话 ⇒ "`not a file` + 一个目录路径"本身就是"空串"的指纹。
    ⚠️ 而 `empty password will be used for code signing / reason=CSC_KEY_PASSWORD is not defined`
    **不区分**未定义与空串（`platformPackager.js:69` 用的是 `isEmptyOrSpaces`）——别把它当证据用。
    Windows 那半边同一次读回 `cscInfo=null`：`windowsSignToolManager.js:85` 多判了一个 `|| cscLink === ""`。
    ⇒ 同一个库对同一件事在两个平台上口径不同，本脚本的 `-z` 是第三种口径；坑只在 mac 咬人，
    "另一个平台绿过"不能替这个平台作证（本仓那条律的形状）。

    两个方向都判：空串 ⇒ unset 且关掉自动发现；真给了证书 ⇒ 一个字都不许动
    （归一不是清洗，把配好的证书 unset 掉等于把签名静默丢掉——那比红贵得多）。
    """
    harness = tmp_path / "n.sh"
    probe = ("for n in CSC_LINK CSC_KEY_PASSWORD CSC_NAME APPLE_ID; do\n"
             '  eval "v=\\${$n+set}"\n'
             '  echo "$n:set=$([ -n "$v" ] && echo yes || echo no)"\n'
             "done\n"
             'echo "autodiscovery=${CSC_IDENTITY_AUTO_DISCOVERY:-（未设）}"\n')
    _write_lf(harness, "set -euo pipefail\nprint_info() { echo \"ℹ️  $*\"; }\n"
                       + _normalize_block() + "\nnormalize_signing_env\n" + probe)

    # Actions 的形状就是"变量在、值是空串"，所以这里给的是空串而不是干脆不给
    out = subprocess.run([_bash_or_skip(), str(harness)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace",
                         env={"PATH": os.environ["PATH"], "CSC_LINK": "",
                              "CSC_KEY_PASSWORD": "", "CSC_NAME": "", "APPLE_ID": "",
                              "APPLE_TEAM_ID": "", "APPLE_APP_SPECIFIC_PASSWORD": ""})
    assert out.returncode == 0, out.stdout + out.stderr
    for n in ("CSC_LINK", "CSC_KEY_PASSWORD", "CSC_NAME", "APPLE_ID"):
        assert f"{n}:set=no" in out.stdout, f"{n} 的空串没被归一成不存在：{out.stdout}"
    assert "autodiscovery=false" in out.stdout, (
        f"没配证书却没关掉自动发现（mac runner 上 `security find-identity` 可能翻出机器自带的身份，"
        f"于是那一发签了个与我们无关的证书而没人知道）：{out.stdout}")
    assert "签名环境归一" in out.stdout, f"归一了却不吭声：{out.stdout}"

    configured = subprocess.run(
        [_bash_or_skip(), str(harness)], capture_output=True, text=True,
        encoding="utf-8", errors="replace",
        env={"PATH": os.environ["PATH"], "CSC_LINK": "/tmp/developer.p12",
             "CSC_KEY_PASSWORD": "pw", "CSC_NAME": "Developer ID Application: X (TEAM)"})
    assert configured.returncode == 0, configured.stdout + configured.stderr
    assert "CSC_LINK:set=yes" in configured.stdout and "CSC_NAME:set=yes" in configured.stdout, (
        f"配好的证书被归一动过了：那等于把签名静默丢掉 → {configured.stdout}")
    assert "autodiscovery=（未设）" in configured.stdout, (
        f"配了证书还去关自动发现：{configured.stdout}")


def test_every_signing_var_the_ci_maps_is_covered_by_the_normalizer() -> None:
    """CI 递进打包步骤的**每一个**签名变量都必须在归一清单里；清单也不许有没出处的名字。

    为什么两头都钉：少一个名字不会今天红——那个空串照样递给 electron-builder，
    下一发就红在 mac 那个 `not a file` 上（今天就是 `CSC_NAME` 这类名字漏掉时的形状）。
    反过来，清单里躺一个谁也没映射、脚本也不读的名字，说明它在漂成第二个家。
    """
    yml = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    mapped = set(re.findall(
        r"^ {10}([A-Z][A-Z0-9_]+): \$\{\{ secrets\.[A-Z0-9_]+ \}\}$", yml, re.M))
    signing = {n for n in mapped if n.startswith(("CSC_", "APPLE_", "WIN_CSC_"))}
    assert signing, f"没从 yml 里认出任何签名变量：映射形状变了，这条判据的射程空了（{sorted(mapped)}）"

    script = BUILD_SCRIPT.read_text(encoding="utf-8")
    listed = set(re.findall(r"SIGNING_ENV_NAMES=\(([^)]*)\)", script, re.S)[0].split())
    missing = signing - listed
    assert not missing, (
        f"CI 把这些签名变量递进了打包步骤，却在归一清单外：{sorted(missing)}"
        "——空串会原样递给 electron-builder，红成 mac 那个「not a file」")

    # 反向：清单里的每一项都要**有出处**——要么 yml 把它作为 env 名映射进来，要么本脚本自己读它。
    # ⚠️ 出处问的是 **env 名**，不是 secret 名：yml 写的是 `APPLE_ID: ${{ secrets.MAC_APPLE_ID }}`，
    # 拿 `secrets.APPLE_ID` 去字符串里找是问错了命名空间（我第一版就是这么写的，
    # 于是三个明明在射程里的名字被判成"没出处"——判据红在自己的解析上）。
    mapped_names = set(re.findall(r"^ {10}([A-Z][A-Z0-9_]+): \$\{\{", yml, re.M))
    orphan = [n for n in listed
              if n not in mapped_names and f"{n}:-" not in script and f"${n}" not in script]
    assert not orphan, (
        f"归一清单里躺着没出处的名字：{orphan}"
        "（yml 没把它映射进 env、脚本也不读它 ⇒ 它要么在漂成第二个家，要么该删）")


def test_the_normalizer_is_wired_before_the_invocation_it_protects() -> None:
    """归一必须在 `pnpm run pack` **之前**被真调用一次——块写对了却没接线，等于没写。

    上面两条判据跑的是从脚本里切出来的**那一块**（在 harness 里由我们自己调用）。这留下一个空洞：
    把 `normalize_signing_env` 那行删掉、或挪到 `pnpm run pack` 之后，那两条判据照样绿，
    而 v1.0.6 的 mac 会**原样**红回去。同一族形状本仓已经吃过（八处 bash 站点各有一条接线封条）。
    """
    lines = BUILD_SCRIPT.read_text(encoding="utf-8").splitlines()
    call = [i for i, ln in enumerate(lines) if ln.strip() == "normalize_signing_env"]
    assert len(call) == 1, (
        f"归一在真脚本里被调用 {len(call)} 次（应当恰好 1 次；`name() {{` 那行是定义，不算调用）")

    pack = next((i for i, ln in enumerate(lines) if ln.strip().startswith("pnpm run pack")), None)
    assert pack is not None, "找不到 `pnpm run pack`：electron-builder 的入口换了形状，这条判据的锚要跟着改"
    assert call[0] < pack, (
        f"归一在第 {call[0] + 1} 行、打包调用在第 {pack + 1} 行：调用在后面 ⇒ 空串已经原样递给 "
        "electron-builder 了（v1.0.6 的 mac 正是死在这一步）")
    assert "normalize_signing_env" in _shell_function("build_electron"), (
        "归一没落在 `build_electron()` 里：它会在别的上下文跑到，那里 `print_info` "
        "与那些变量未必还在射程内")


def test_the_publish_decision_is_made_explicitly_not_inherited_from_a_default() -> None:
    """打包那条命令必须**显式**给 `--publish`，而 CI 那一侧今天不许再提这个开关。

    这一格是被本机实跑**打出来的**（2026-11-16），而因果要说准：
    我以为"配了 `build.publish` 而没给 `--publish` 时，electron-builder 按 `onTagOrDraft`
    自己判、非 tag 不发"。真跑一次：那条打包命令走到发布那一步报
    `GitHub Personal Access Token is not set`（栈顶正是 `artifactCreatedWithoutExplicitPublishConfig`），
    **包全打出来了却一个都拿不到**。触发条件是**这台执行环境里 `CI=true`**（实测 `echo $CI`），
    而 `onTagOrDraft` 在"CI 已检测到"时就把发布这条路打开 ⇒
    作者在**自己的终端**里不一定复现，但 GitHub Actions 上 `CI` 恒为 true，
    所以真正的病形状在 CI 那一侧：连 `workflow_dispatch` 那次"我就看看红不红"的点击
    都会去**尝试对外发布**（把一次验证说成一次发布）。⇒ 两边都不许吃默认值。

    2026-11-25 换介质之后这条律换了问法：`build.publish` 现在是 generic 下载源，
    electron-builder 对它**只生成索引、不上传**（`PublishManager.js` 的 `scheduleUpload`
    对 provider generic 直接 return），所以"这一发发不发"不再需要由 CI 说定。
    反过来，yml 里若还出现这个名字，读的人会以为**打包那一步会对外写东西**
    —— 而今天对外动作只有一个产地：交付那一格。所以判两句：
      · 脚本里那个 `${ELECTRON_BUILDER_PUBLISH:-never}` 不许丢（它仍是"别吃工具默认值"那道闸）；
      · yml 的可执行部分里不许再出现它。
    """
    code = _build_script_code()
    assert re.search(r'ELECTRON_BUILDER_PUBLISH:-never', code), (
        "本机那条命令又去吃 electron-builder 的 publish 默认值了：CI 一旦检测到它就会去发"
    )
    assert re.search(r'--publish\s+"\$\{?publish_mode', code), (
        "读出了 publish_mode 却没传给 electron-builder：那这行只是个装饰"
    )
    # 参数中间**不许夹一个 `--`**（实测：`pnpm run x -- --publish never` 把那个 `--`
    # 原样传给子进程，`GOT: ["--","--publish","never"]`）。这个形状最坏的地方是**它不报错**：
    # electron-builder 照打他的包，只是把那条 publish 参数当成别的东西读了。
    assert 'build:electron -- --publish' not in code.replace("\n", " "), (
        "`pnpm run build:electron --` 后面跟参数：那个 `--` 会原样进到 electron-builder 的 argv 里，"
        "而 pnpm 本来就会把脚本名之后的参数转过去（实测两种写法各传了什么）"
    )

    lines = [ln.strip() for ln in DESKTOP_WORKFLOW.read_text(encoding="utf-8").splitlines()
             if not ln.strip().startswith("#")]
    echoed = [ln for ln in lines if ln.startswith("ELECTRON_BUILDER_PUBLISH:")]
    assert not echoed, (
        f"CI 又把 publish 开关接回来了（{echoed}）：介质换成 generic 下载源之后 electron-builder"
        "一个字节都不往外传，这一行只会让人误以为打包那一步会对外写东西")




def test_the_repo_has_exactly_one_tag_trigger_today() -> None:
    """本仓今天的读数：那条 `v*` 通路有且只有 `release.yml`（`build-windows.yml` 已撤）。

    为什么单独钉这一格：上一条判的是**规则**，这一条判的是**当下的树**。
    v6.2 留下的 `build-windows.yml` 与 v6.3 新写的 `release.yml` 都监听 `v*`，
    两个文件都各自完全正确——撞在一起才出事，而那次撞在纸面上看不出来（要等打完 tag）。
    """
    assert gate.release_tag_trigger_gaps(ROOT) == [], gate.release_tag_trigger_gaps(ROOT)
    assert not (ROOT / ".github" / "workflows" / "build-windows.yml").exists(), (
        "`build-windows.yml` 又回来了：它与 release.yml 里的 windows job 是同一件事的两个家"
    )


def test_a_run_block_in_the_workflow_is_scanned_for_the_same_swallow_bug(
    tmp_path: Path,
) -> None:
    """yml 里的 `run:` 跑的是真 bash，`$name（` 那个坑一字不差地照用 ⇒ 必须进射程。

    反面同时钉：`${{ }}` 那种 GitHub 表达式不能被念成违规（否则第一天的红全是误报）。
    """
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    wd = tmp_path / ".github" / "workflows"
    wd.mkdir(parents=True)
    (wd / "a.yml").write_text(
        "name: x\njobs:\n  w:\n    runs-on: windows-latest\n    steps:\n"
        "      - run: |\n"
        '          echo "产物目录: $out（本次）"\n'
        '          echo "修好的: ${ok}（不违规）"\n'
        '          echo "GitHub 表达式: ${{ github.ref_name }}（不违规）"\n',
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    gaps = gate.shell_variable_swallow_gaps(tmp_path)
    assert len(gaps) == 1, gaps
    assert gaps[0].startswith(".github/workflows/a.yml:"), gaps[0]
    assert "$out" in gaps[0], gaps[0]

    # 扫描面自己坏了不许念成"没问题"（改名、挪目录、pathspec 打错都长这样）。
    # ⚠️ 这一棵假树**不能**长在上一棵里面：外层那个仓里有 `a.yml`，
    # 内层仓的 `git ls-files` 只看自己的 index，可一旦"嵌套"这件事出错，
    # 红就会红在夹具上而不是红在判据上——所以单开一棵真的空仓。
    empty = tmp_path.parent / f"{tmp_path.name}-empty"
    empty.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=empty, check=True)
    (empty / "README.md").write_text("x", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=empty, check=True)
    assert gate.shell_variable_swallow_gaps(empty), "一个脚本一个 workflow 都没有，那不是干净"


def _run_blocks(text: str) -> List[str]:
    """从 yml 里切出 `run: |` 的每一段正文（按缩进 dedent）。

    为什么不用 yaml 库：`PyYAML` 不是本仓声明的依赖，判据不该为了切一段文本往 pyproject 里加包
    （与本仓"不自己实现 .gitignore 匹配器"那条律相反的方向——那条是"git 已经会算的别重写"，
    这里是"这里要的只是缩进，不值得为此多一个依赖"）。
    """
    lines = text.split("\n")
    blocks: List[str] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() != "run: |":
            i += 1
            continue
        head_indent = len(lines[i]) - len(lines[i].lstrip())
        body: List[str] = []
        i += 1
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                body.append("")
                i += 1
                continue
            indent = len(ln) - len(ln.lstrip())
            if indent <= head_indent:
                break
            body.append(ln)
            i += 1
        inner = min(len(b) - len(b.lstrip()) for b in body if b.strip())
        blocks.append("\n".join(b[inner:] if b.strip() else "" for b in body))
    return blocks


def _shell_function(name: str) -> str:
    """从 `build-electron.sh` 里切出一个函数定义（`name() {` 到第一个独占一行的 `}`）。

    为什么这样切而不是照抄一份进判据：照抄 = 判据与本体漂开，而漂开之后这条判据只是在
    替**旧的那一版**作证。切出来跑，测的才是今天盘上这份代码。
    """
    lines = BUILD_SCRIPT.read_text(encoding="utf-8").splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith(f"{name}() {{")), None)
    assert start is not None, f"build-electron.sh 里没有 {name}()：判据的口径要跟着改"
    body = [lines[start]]
    for ln in lines[start + 1:]:
        body.append(ln)
        if ln == "}":
            return "\n".join(body)
    raise AssertionError(name + "() 没有收口的花括号：切不出来")


def _run_reconcile(tmp_path: Path, targets: List[str], produced: List[str]
                   ) -> subprocess.CompletedProcess:
    """在假树上**真跑**一次产物对账：`targets` 写进假 package.json，`produced` 当作本次产物传进去。"""
    tree = _fake_delivery_tree(tmp_path)
    pkg = tree / "frontend-electron" / "package.json"
    cfg = json.loads(pkg.read_text(encoding="utf-8"))
    cfg["build"]["mac"]["target"] = targets
    pkg.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    out_dir = tree / "frontend-electron" / "dist-electron"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in produced:
        (out_dir / name).write_text("x", encoding="utf-8")

    harness = tree / "harness.sh"
    _write_lf(harness,
              "set -uo pipefail\n"
              # PROJECT_ROOT 在真脚本里是**仓根**（`electron_output_dir` 自己再拼 frontend-electron），
              # 这里必须照同一个口径，否则测的是另一条路径。
              # ⚠️ 而且要写成 `/` 那个形状再交给 bash：这台机器的临时目录在 Windows 上是
              # `C:\Users\RUNNER~1\AppData\Local\Temp\…`，Git Bash 在双引号里把它当**一段相对路径**
              # 看待，于是 `mkdir -p "$PROJECT_ROOT…"` 造出一棵树里谁也不认识的目录名，
              # 后面那句 `: > "$out/ARTIFACTS.txt"` 就红在一句与判据无关的地方
              # （与 `as_posix()` 那一族同一条律：交给另一个解释器的路径必须用**它的**形状）。
              f'PROJECT_ROOT="{PurePosixPath(str(tree).replace(chr(92), "/"))}"\n'  # noqa: UP034
              'HOST_OS=macos\n'
              'print_error() { echo "❌ $*"; }\n'
              'print_success() { echo "✅ $*"; }\n'
              'print_info() { echo "ℹ️ $*"; }\n'
              "EXPECTED_TARGETS=()\nEXPECTED_SUFFIXES=()\n\n"
              + _shell_function("target_suffix") + "\n"
              + _shell_function("electron_output_dir") + "\n"
              + _shell_function("load_expected_artifacts") + "\n"
              + _shell_function("reconcile_artifacts") + "\n"
              + 'out="$(electron_output_dir)"\n: > "$out/ARTIFACTS.txt"\n'
                'load_expected_artifacts\n'
              # 传进去的必须是**全路径**——真脚本里那份列表是 find 的结果（find_fresh_installers）
              'args=()\nfor f in "$@"; do args+=("$out/$f"); done\n'
              'reconcile_artifacts "${args[@]}"\n')
    return subprocess.run([_bash_or_skip(), str(harness)] + list(produced),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_the_artifact_reconciliation_is_judged_by_running_it(tmp_path: Path) -> None:
    """产物对账**真跑**出来的四种读数（本机是 mac，Windows 那两个包产不出，但这段逻辑与平台无关）。

    起因：`build.win.target = ["nsis", "portable"]` 两个目标，而 `build.artifactName` 原先是
    **全局**一个模板 —— 两个目标有可能落到同一个文件名上，后写的把前写的覆盖掉。
    只看"有没有 .exe"永远绿，所以判的是**数量**（去重后的文件名个数）与**每种扩展名**两条。
    本机产不出那两个包 ⇒ 这条不可能今天用真打包证伪；但那段逻辑可以单独拿出来喂文件列表跑，
    于是"不可知"换成了"可观察"（照抄断言进判据只会替旧版本作证，所以这里切函数出来真跑）。
    """
    ok = _run_reconcile(tmp_path / "pass", ["zip", "dmg"], ["a-1.0.0-arm64.zip", "a-1.0.0-arm64.dmg"])
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "对账通过" in ok.stdout, ok.stdout

    listing = tmp_path / "pass" / "frontend-electron" / "dist-electron" / "ARTIFACTS.txt"
    assert listing.read_text(encoding="utf-8").split() == ["a-1.0.0-arm64.zip", "a-1.0.0-arm64.dmg"], (
        "清单不是** basename** 或不是那两个文件：CI 会照它搬东西，路径写错它就搬不到"
    )

    short = _run_reconcile(tmp_path / "short", ["zip", "dmg"], ["a-1.0.0-arm64.dmg"])
    assert short.returncode != 0, "声明两个目标、只产出一个，却放行 = 两个 target 撞同一个名字的现场"
    assert "覆盖" in short.stdout, f"红话没把最可能的形状念出来：{short.stdout}"

    # 数量对得上、扩展名却少一种（zip 那条交付没了）——只看数量拦不住这一种
    wrong_kind = _run_reconcile(tmp_path / "kind", ["zip", "dmg"],
                                ["a-1.0.0-arm64.dmg", "a-1.0.0-x64.dmg"])
    assert wrong_kind.returncode != 0, "两个 dmg 顶掉了 zip 那条交付，数量却是 2"
    assert ".zip" in wrong_kind.stdout, f"没念出是哪种扩展名缺失：{wrong_kind.stdout}"

    unknown = _run_reconcile(tmp_path / "unknown", ["pkg"], ["a.pkg"])
    assert unknown.returncode != 0, "认不出的 target 被静默跳过了 ⇒ 那种包从此不在射程里"
    assert "不许猜" in unknown.stdout, unknown.stdout


def test_the_workflow_collects_via_the_script_not_a_duplicated_inline_block() -> None:
    """每个 build job 收产物必须调**同一个脚本**，不许各自抄一段 inline bash。

    起因就在本口：v6.3 第一版把那段"照清单搬运"的逻辑在 windows 与 macos 两个 job 里
    各写了一遍（两份 30 行的 `run: |`）。它今天没错，而它正是"改了一处忘了另一处"的形状——
    而 build job 唯一的区别就应该是平台，不该是搬运算法。
    v6.3 加成四平台后是**三个** job（macOS 矩阵是一个 job 两个 runner）⇒ 调用次数跟着变 3。
    逻辑本身的行为判据在下一条（那边真跑那个脚本）。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    calls = [ln.strip() for ln in text.splitlines()
             if "ci-collect-artifacts.sh" in ln and not ln.strip().startswith("#")]
    assert len(calls) == 3, f"三个 build job 该各调一次收产物脚本，读出 {len(calls)} 次"
    assert all(c.endswith("bash scripts/ci-collect-artifacts.sh artifacts") for c in calls), calls
    for block in _run_blocks(text):
        assert "ARTIFACTS.txt" not in block, (
            "搬运的逻辑又回到 yml 里了：那段 bash 只能有一个产地（scripts/ 下那个脚本）"
        )


def test_the_collect_step_ships_the_reconciled_list_not_a_glob(tmp_path: Path) -> None:
    """收产物只认 `ARTIFACTS.txt`：空清单红、清单与盘上不一致红、tag 少 latest*.yml 红。

    对账在打包脚本里做，清单是它做完**之后**才落盘的；CI 若再 glob 一次目录，
    就把"历次残留"与"没被对账过的文件"一起发出去了——报告说 2 个、Release 上 5 个，
    而这两句话可以同时成立（两个家）。
    ⚠️ 这一格还顺手钉住**产物目录的解析口径**：`build.directories.output` 是相对
    `frontend-electron/` 的。写成相对仓根的话，读到的永远是"清单不存在"，
    而那句话说得像"打包没跑"。上一条行为判（签名读数）用的是同一个口径，两边一起红才收得住。
    """
    def tree_with(name: str, listing: str, *, signing: bool = True,
                  latest: bool = True) -> Path:
        t = _fake_delivery_tree(tmp_path / name)
        out = t / "frontend-electron" / "dist-electron"
        out.mkdir(parents=True, exist_ok=True)
        # ⚠️ 清单是**给 bash 按行读**的（`while IFS= read -r name`），行尾必须钉成 `\n`：
        # `write_text` 的默认 `newline=None` 在 Windows 上写出 `\r\n`，于是每个文件名都带一个
        # 尾随 `\r`，`[ -f "$out_dir/$name" ]` 恒假——症状是「清单里写着 X，盘上却没有」，
        # 读起来像产物漂开，其实是夹具的行尾。与 `_write_lf` 那条同一个原因。
        _write_lf(out / "ARTIFACTS.txt", listing)
        (out / "AINovelEditor-1.0.0-arm64.zip").write_text("z", encoding="utf-8")
        (out / "AINovelEditor-1.0.0-arm64.dmg").write_text("d", encoding="utf-8")
        if signing:
            (out / "SIGNING.json").write_text(json.dumps(
                {"platform": "macos", "backend_binary": "b",
                 "backend_signing": "unsigned", "note": ""}), encoding="utf-8")
        if latest:
            (out / "latest-mac.yml").write_text("version: 1.0.0\n", encoding="utf-8")
        return t

    ok = tree_with("ok", "AINovelEditor-1.0.0-arm64.zip\nAINovelEditor-1.0.0-arm64.dmg\n")
    r = _run_script(ok, COLLECT_SCRIPT, {}, ["artifacts"])
    assert r.returncode == 0, r.stdout + r.stderr
    shipped = sorted(p.name for p in (ok / "artifacts").iterdir())
    assert shipped == ["AINovelEditor-1.0.0-arm64.dmg", "AINovelEditor-1.0.0-arm64.zip",
                       "SIGNING.json", "latest-mac.yml"], shipped

    empty = tree_with("empty", "")
    r = _run_script(empty, COLLECT_SCRIPT, {}, ["artifacts"])
    assert r.returncode != 0, "空清单（中途崩过的读数）被放行了"
    assert "glob" in r.stdout, f"红话没堵住那条错修法（补一个 glob 就把残留收回来了）：{r.stdout}"

    drifted = tree_with("drifted", "AINovelEditor-1.0.0-x64.zip\n")
    r = _run_script(drifted, COLLECT_SCRIPT, {}, ["artifacts"])
    assert r.returncode != 0, "清单写着盘上没有的文件，却照样发出去"
    assert "漂开" in r.stdout, r.stdout

    no_meta = tree_with("nometa", "AINovelEditor-1.0.0-arm64.zip\n", latest=False)
    r = _run_script(no_meta, COLLECT_SCRIPT, {"GITHUB_REF": "refs/tags/v1.0.0"}, ["artifacts"])
    assert r.returncode != 0, "tag 那一发没有更新元数据：装旧版的人收不到这次更新"
    assert "自动更新" in r.stdout, r.stdout
    r = _run_script(no_meta, COLLECT_SCRIPT, {}, ["artifacts"])
    assert r.returncode == 0, "非 tag 触发（不对外）却把缺元数据判成红：那会拦掉每次手动验证"


def test_every_bash_step_in_the_workflow_parses_as_bash(tmp_path: Path) -> None:
    """yml 里 `run:` 那段是真 bash（步骤上写着 `shell: bash`），所以它必须过 `bash -n`。

    为什么这一格值得在本机验：这是**唯一一处** yml 里的东西能在本机执行的判据——
    Windows runner 我看不到、日志我读不到，而 `run:` 的正文与本仓那些 `.sh` 是同一类文件。
    少一个引号、heredoc 没收口，症状不会是"CI 把语法错念给我听"，而是那一步红在别处
    （而红在别处的第一步，人第一反应都是代码坏了）。
    ⚠️ 切不出任何一段**不算通过**：那说明这个切法本身坏了（改成 `run: >-` 之类就静默清空射程）。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    blocks = _run_blocks(text)
    declared = len(re.findall(r"^\s*run: \|\s*$", text, re.MULTILINE))
    assert declared > 0 and len(blocks) == declared, (
        f"文里写着 {declared} 段 inline bash，切出来 {len(blocks)} 段：切法与文件已经对不上，"
        "这条判据等于没在看东西"
    )

    for n, script in enumerate(blocks, 1):
        probe = _write_lf(tmp_path / f"probe{n}.sh", script)
        # 显式编码：`text=True` 不给 encoding 时用的是这台机器的默认编码。mac 上那个默认恒是
        # UTF-8 ⇒ 本机照不出；Windows runner 上是 cp1252，而这些 bash 的 stderr 里全是中文，
        # 于是"测试红了"会变成"测试自己崩了"（2026-11-16 门禁就是这么死的）。
        # 判据 `subprocess_locale_decoding_gaps`；本文件其余几处同样写法只补参数。
        proc = subprocess.run([_bash_or_skip(), "-n", str(probe)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        assert proc.returncode == 0, (
            f"CI 里第 {n} 段 inline bash 语法不过：{proc.stderr.strip()}"
            f"{_machine_note(probe)}\n---- 那段 ----\n{script}")


def test_every_ci_script_in_scripts_dir_parses_as_bash(tmp_path: Path) -> None:
    """`scripts/` 下每一个 CI 专属脚本都要过语法闸——包括**只在 CI 上才会被执行**的那几个。

    为什么单开一格而不是并入上一条：上一条管 yml 里的 inline 段（只有 release.yml 一个文件），
    这一条管仓里所有真脚本。`ci-*` 这一族在本机永远没人跑，
    它们坏了的第一现场是 runner 上某一步红在别处，而那次红的解释成本全在人对日志上。

    2026-11-25 换介质之后这一族多了 `.mjs` 那几个（交付与索引那两格是 Node 写的），
    而 `bash -n` 不认识它们 ⇒ 射程必须跟着换介质一起扩，否则新脚本落在判据外面：
    那正是本仓最恨的形状——一条通路看起来被守着，实际一个字节都没被读过。
    `node --check` 读的是文件（不是模块图），所以 `import` 语句也算语法过。
    """
    scripts = sorted((ROOT / "scripts").glob("*.sh"))
    assert len(scripts) >= 5, f"scripts/ 下的脚本少到 {len(scripts)} 个：这条判据的射程空了"
    ci_scripts = [s for s in scripts if s.name.startswith("ci-")]
    # 三个：`ci-preflight.sh`（动手前的那几眼）、`ci-collect-artifacts.sh`（照对账过的清单收货）、
    # `ci-signing-verdict.sh`（签没签由产物说）。
    # 原先的 `ci-ensure-publish-tag.sh` 与 `ci-release-notes.sh` 随介质一起撤了：
    # 下载源上既没有"挂 Release 的 ref"，也没有"一条 Release 的正文"。
    assert len(ci_scripts) == 3, (
        f"CI 专属的 shell 脚本有 {len(ci_scripts)} 个（{[s.name for s in ci_scripts]}）："
        "加一个就要在这里一起加，因为它同样只会在 runner 上第一次被执行"
    )
    for script in scripts:
        # 先分清"盘上这棵树被 checkout 成了 CRLF"与"脚本真的坏了"——那是两种病，
        # 而 `bash -n` 只念一句语法错，人就会去改脚本（第九次真跑我没有这一格的读数）。
        raw = script.read_bytes()
        assert b"\r" not in raw, (
            f"{script.name} 在这台机器上是**带 CR 的**（前 48 字节={raw[:48]!r}）："
            "那台机器的 checkout 或写它的工具把行尾换了 ⇒ bash 的每一行末尾多一个 `\\r`。"
            f"{_machine_note()}——这一条不是脚本坏了，先修 checkout（`.gitattributes`），"
            "别去改脚本正文")
        proc = subprocess.run([_bash_or_skip(), "-n", str(script)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        assert proc.returncode == 0, (
            f"{script.name} 语法不过：{proc.stderr.strip()}{_machine_note(script)}")

    ci_nodes = sorted(s for s in (ROOT / "scripts").glob("*.mjs") if s.name.startswith("ci-"))
    assert len(ci_nodes) == 3, (
        f"CI 专属的 Node 脚本有 {len(ci_nodes)} 个（{[s.name for s in ci_nodes]}）："
        "交付与索引那几格是 Node 写的，同样只在 runner 上第一次被执行"
    )
    node = shutil.which("node")
    if node is None:
        pytest.skip("这台机器上没有 node ⇒ 那一族的语法读不到（不是通过）")
    for script in ci_nodes:
        proc = subprocess.run([node, "--check", str(script)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        assert proc.returncode == 0, (
            f"{script.name} 语法不过：{(proc.stderr or proc.stdout).strip()[:400]}")




def test_the_repo_not_that_machines_git_config_decides_line_endings(tmp_path: Path) -> None:
    """checkout 出来带不带 `\\r`，必须由**仓**说，不能让那台机器的 `core.autocrlf` 说。

    产地是第十次真跑：`test_every_ci_script_in_scripts_dir_parses_as_bash` 红在我**上一轮刚加的
    那句 CR 预检**上，而那句红话写的是"这一条不是脚本坏了，先修 checkout（`.gitattributes`）"——
    红话告诉人该怎么修、仓里却没有那个东西，这本身就归本仓"存在即信任"那一族（说了就得有）。

    ⚠️ Windows runner 上那个值我**看不到**，但它的**后果**本机能量：
    `git -c core.autocrlf=true clone` 在 mac 上同样把 LF 换成 CRLF（2026-11-17 实测），
    所以这不是猜——是把那台机器的形状搬进本机判一次（本口那条律的第四次换主体）。
    实测到的形状还有一格值得钉在这里：**`bash -n` 对带 CR 的脚本退出码 0**，
    真跑才炸 `set: pipefail\\r: invalid option name`。也就是说上一条那格 `parses_as_bash`
    不会因为 CRLF 红，会红的是"跑它的那一步"——而那次红的现场指纹是"语法全绿、红在别处"。
    """
    attrs = ROOT / ".gitattributes"
    assert attrs.exists(), (
        "仓里没有 `.gitattributes` ⇒ 行尾交给那台机器的 git 配置决定：Windows runner 上"
        "自带 `core.autocrlf=true`，脚本会落地成带 CR 的，而 mac 上永远照不出来")
    text = attrs.read_text(encoding="utf-8")
    for pattern in ("*.sh", "*.yml"):
        assert re.search(rf"^{re.escape(pattern)}\b.*eol=lf", text, re.MULTILINE), (
            f"`.gitattributes` 没管住 {pattern} 的行尾（会被 bash / 本口的 yml 解析器消费）")

    def scratch(with_attrs: bool, tag: str) -> Path:
        origin = tmp_path / f"origin{tag}"
        origin.mkdir(parents=True)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t",
               "-c", "core.autocrlf=true", "-c", "init.defaultBranch=main"]
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)

        def run(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
            # 不写 `text=`：这里只看退出码，字节不进断言（进了就要按那台机器的编码解）
            return subprocess.run(git + args, cwd=str(cwd), capture_output=True, env=env)

        assert run(["init", "-q"], origin).returncode == 0
        _write_lf(origin / "a.sh", 'set -euo pipefail\nname="AINovel"\necho "[${name}（tail）]"\n')
        _write_lf(origin / "b.yml", 'name: x\njobs:\n  w:\n    steps:\n      - run: |\n'
                  '          echo "产物目录: $out（本次）"\n')
        if with_attrs:
            (origin / ".gitattributes").write_text(text, encoding="utf-8", newline="\n")
        assert run(["add", "-A"], origin).returncode == 0
        assert run(["commit", "-q", "-m", "base"], origin).returncode == 0
        clone = tmp_path / f"clone{tag}"
        cp = subprocess.run(git + ["clone", "-q", str(origin), str(clone)],
                            cwd=str(tmp_path), capture_output=True, env=env)
        assert cp.returncode == 0, f"克隆没跑起来：{cp.stderr!r}"
        return clone

    # 自证：这个实验**不是空转**——不带属性文件时，那台机器的配置真的会把行尾换掉。
    # 换不掉就说明这台 git 根本没启用转换 ⇒ 这一半在这台机器上**判不了**，明说，不算通过。
    blind = scratch(False, "-noattrs")
    raw = (blind / "a.sh").read_bytes()
    if b"\r" not in raw:
        head = repr(raw[:24])
        pytest.skip(
            "这台机器的 git 在 `core.autocrlf=true` 下克隆出来仍不带 CR ⇒ "
            "『属性文件压过机器配置』这一半在这里判不了，不是通过（那台 runner 上是否转换"
            f"只能等下一次真跑读数：{head}）")
    assert b"\r" in (blind / "b.yml").read_bytes(), "夹具前提：yml 也得是被换的那一类"

    fixed = scratch(True, "-attrs")
    for name in ("a.sh", "b.yml"):
        got = (fixed / name).read_bytes()
        assert b"\r" not in got, (
            f"带了 `.gitattributes` 还是落地成带 CR 的 {name}：{got[:32]!r}"
            "——那说明 eol=lf 没压过机器配置，这条修等于没修")

    # 真实仓里的两个真消费者：属性必须已经生效（不是只在一个临时克隆里生效）
    for target in ("scripts/ci-preflight.sh", ".github/workflows/release.yml"):
        out = subprocess.run(["git", "check-attr", "text", "eol", "--", target],
                             cwd=str(ROOT), capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        assert "eol: lf" in out.stdout, (
            f"仓里的 {target} 仍由机器配置决定行尾：{out.stdout.strip()!r}")


def test_the_release_flag_tags_from_the_version_origin_and_refuses_a_dirty_tree() -> None:
    """`--release` 的三条：tag 名只有一个产地、脏树不许打 tag、tag 推完也要回读。

    为什么 tag 比分支 push 需要一条自己的判据：workflow 的 Release 标题里那个版本号
    **必须**与产物文件名里的号是同一个号，而它们的产地是 `package.json` 的 `version`。
    脚本里手打一个 `v1.0.0`，下一次改版本号时 tag 与包名就各说各话——
    而 release 页面看起来完全正常（同一条"念出来像真话"的律）。

    另一半：tag 说的是"这一棵树就是 v1.0.0"，比"main 现在是这棵树"硬一级。
    带着未提交改动打出去的 tag，别人按它 checkout 到的是**另一棵树**，
    而那次 CI 构建的产物名里写的还是这个号 ⇒ "包对应哪次 commit"那笔债换个远端重签一张。
    """
    text = MIRROR_SCRIPT.read_text(encoding="utf-8")
    code = [ln.strip() for ln in text.splitlines() if ln.strip()
            and not ln.strip().startswith("#")]
    body = "\n".join(code)

    assert 'VERSION_SOURCE="frontend-electron/package.json"' in body, "版本号没有产地"
    assert 'tag_name="v${version}"' in body, "tag 名不是从产地算出来的"
    assert re.search(r"git[ -]tag[ =]*v?\d", body) is None, "脚本里出现了手打的版本号"

    release_at = body.index('if [ "$DO_RELEASE" -eq 1 ]')
    guard = body[release_at: release_at + 900]
    assert "$dirty_count" in guard and "$extra_count" in guard, "脏树照样打 tag"
    assert "exit 1" in guard, "拒了却没红：念一句就往下走"
    assert release_at < body.index("commit -q -m"), (
        "tag 的拒绝排在镜像 commit 之后：该在动手造那颗 commit 之前问"
    )

    tail = body[body.index("refs/tags/"):]
    assert "git ls-remote" in tail, (
        "tag 没有回读：push 说了什么都不算（与本口那条 connection reset 同族）"
    )
    assert "exit 1" in tail, "回读到了别的 sha 却不红"


def test_the_mirror_preflight_refuses_a_tree_that_still_carries_credentials(
    tmp_path: Path, monkeypatch
) -> None:
    """推镜像之前先对**将要推出去的那棵树**核一次——预检不许问本仓。

    起因是本口那两条打脸判据的口径（index）与"将要被推出去的内容"不是一回事：
    镜像的内容来自 `git ls-files --cached --others --exclude-standard`，
    所以预检必须在**造好那份清单之后**、对那份清单核。
    这里造一份"凭据在清单里"的树 ⇒ 预检必须红。
    """
    tree = tmp_path / "tree"
    (tree / "app").mkdir(parents=True)
    _write_lf(tree / ".gitignore", ".secrets.toml\n")
    _write_lf(tree / "app" / ".secrets.toml", "SECRET_KEY = 'x'\n")
    _write_lf(tree / "app" / "main.py", "x = 1\n")
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
    subprocess.run(["git", "add", "-f", "."], cwd=tree, check=True)

    hits = gate.tracked_but_ignored_paths(tree)
    assert [p for p, _ in hits] == ["app/.secrets.toml"], hits
    assert gate.is_credential_shaped("app/.secrets.toml")

    # 而"摘出跟踪"这一格在镜像里必须是**真的没进清单**（`--exclude-standard` 会把它挡掉）
    subprocess.run(["git", "rm", "--cached", "-q", "app/.secrets.toml"], cwd=tree, check=True)
    staged = subprocess.run(["git", "ls-files"], cwd=tree, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    assert ".secrets.toml" not in staged.stdout
    assert gate.tracked_but_ignored_paths(tree) == []

    # ⚠️ 空树不许被读成通过：`tracked_ignore_gaps` 在"没有 git 仓"与"很干净"两种情况下都返回 []
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=empty, check=True)
    assert gate.tracked_ignore_gaps(empty) == [], "判据本身分不清这两种，脚本才必须先看条数"
    listing = subprocess.run(["git", "-C", str(empty), "ls-files"],
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    assert listing.stdout.strip() == "", "夹具不对：这份树本来就该是空的"


def test_the_mirror_content_is_a_subtree_of_head_plus_declared_additions(
    tmp_path: Path,
) -> None:
    """镜像交出去的内容必须能被回答"它对应哪一次 commit"——这是 v3.3 那条老债的现在式。

    判据读的是 `--cached --others`（跟踪的 **+ 未被规则挡住的未跟踪文件**），所以它比 HEAD 的树
    多得出东西。多出来的那一些**今天在本仓就有**：这条判据要钉的是"多出来的必须数得清"，
    而不是假装等于 HEAD（写一条 `== HEAD 的树` 的断言，在有未跟踪交付物的当天就红，
    而红的东西会被改掉——改的通常是断言）。
    """
    repo = tmp_path
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "tracked.sh").write_text('echo "ok ${x}"\n', encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    # 一个新写的脚本：还没 add，而它就是判据原来看不见的那一批
    (repo / "brand-new.sh").write_text('echo "产物目录: $out（本次）"\n', encoding="utf-8")

    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "*.sh"],
        cwd=repo, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    ).stdout.split()
    assert sorted(listed) == ["brand-new.sh", "tracked.sh"], listed

    # ⚠️ 同一个 `-- "*.sh"` 在这两条命令里语义不同：`ls-files` 会按通配匹配，
    # `ls-tree` 不会（真机上 `git ls-tree -r --name-only HEAD -- '*.py'` 返回空，
    # 而全仓有上百个 .py）。所以 HEAD 这一侧只列全树、在这里自己筛——
    # 否则这条判据会恒红在"HEAD 里一个脚本也没有"这种假话上。
    head_tree = [
        p for p in subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", "HEAD"],
            cwd=repo, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        ).stdout.split() if p.endswith(".sh")
    ]
    assert head_tree == ["tracked.sh"], head_tree

    # 上面两行成立 = 判据能看见未跟踪的新脚本，而 HEAD 看不见 ⇒ 镜像必须把这份差登记出来
    gaps = gate.shell_variable_swallow_gaps(repo)
    assert len(gaps) == 1 and gaps[0].startswith("brand-new.sh:1:"), gaps


def test_the_mirror_commit_message_states_how_far_the_tree_is_from_head() -> None:
    """镜像那句说明必须**自己说清它比源仓 HEAD 多了什么**，不能只报一个 rev。

    搬运取的是工作区（`rsync ./`），既不是 `git archive HEAD` 也不是 index 的快照：
    未 commit 的改动、以及未跟踪而未被规则挡住的新文件，都会跟着推出去。
    今天本仓正是这种状态（二十几个已改未 commit + 十几个新文件），
    所以只写「单 commit 镜像：源仓 9b1f283」的那颗 commit **是假的**——
    照着它 `git checkout` 拿不到构建用的那棵树。
    """
    text = MIRROR_SCRIPT.read_text(encoding="utf-8")
    assert 'git diff HEAD --name-only' in text, "工作区与 HEAD 的差要数出来"
    assert 'git ls-files --others --exclude-standard' in text, "未跟踪那一半也要数出来"
    for counter in ("${dirty_count}", "${extra_count}"):
        assert text.count(counter) >= 2, f"{counter} 只出现在一处：算完没念给任何人"

    commit_msg = re.search(r'commit -q -m "(.*?)"', text, re.DOTALL)
    assert commit_msg is not None, "读不到那句 commit 说明"
    for counter in ("${dirty_count}", "${extra_count}"):
        assert counter in commit_msg.group(1), (
            f"{counter} 没进 commit 说明：镜像没有历史，那句话是它唯一的出处"
        )


def test_the_mirror_script_carries_the_source_commit_into_the_mirror(tmp_path: Path) -> None:
    """镜像那一颗 commit 的**说明里必须写着源仓的 HEAD**，否则"包对应哪次 commit"这笔债照旧。

    不钉这一格，推上去的树就是一个无源可考的单 commit：CI 绿了也说不出它是哪棵树打的
    （v3.3 记的原话：产物对应哪个 commit，今天没有任何地方写着）。
    """
    script = (ROOT / "scripts" / "mirror_to_github.sh").read_text(encoding="utf-8")
    assert "git rev-parse --short HEAD" in script
    assert "单 commit 镜像" in script and "$head_rev" in script.replace("${head_rev}", "$head_rev"), (
        "commit 说明里要带上源 HEAD：镜像没有历史，这是它唯一的可考之处"
    )


def test_the_mirror_script_uses_git_as_the_source_of_its_content_list() -> None:
    """镜像脚本不许自带一份排除清单（那是第二套真相，会与真 git 漂开）。"""
    script = (ROOT / "scripts" / "mirror_to_github.sh").read_text(encoding="utf-8")
    assert "git ls-files -z --cached --others --exclude-standard" in script, (
        "内容清单必须由 git 回答；自己写 --exclude 列表迟早与 .gitignore 漂开"
    )
    assert "rsync" in script and "--files-from" in script, (
        "搬运必须照那份清单搬：`rsync --files-from` 是唯一不重复定义内容的写法"
    )
    for forbidden in ("--delete", "--exclude ", "--exclude="):
        assert forbidden not in script, f"镜像脚本里出现了 {forbidden}：又在第二处定义什么算交付内容"
    assert "set -euo pipefail" in script, (
        "这一步会造 commit 也会推仓：任何一步软失败都必须立刻红，"
        "不能带着半个仓往下走（本仓那条「退出码 0 不等于真落了文件」同族）"
    )
    assert "--push" in script and "dry-run" in script, (
        "推一个仓给另一个云是不可逆动作：默认必须只看不动，显式批准才推"
    )


def test_the_push_is_judged_by_reading_the_remote_back_not_by_its_exit_code() -> None:
    """推完必须**回读远端那个 ref**；push 自己说什么都不算。

    本口第一次真推实测：`Read from remote host ssh.github.com: Connection reset by peer`
    + `send-pack: unexpected disconnect`，`ls-remote` 确认远端**一个 ref 都没有**（没推上）；
    而我当时的调用写法是 `... --push 2>&1 | tail -20`，管道把 shell 看到的退出码换成了
    `tail` 的 0 ⇒ 一次彻底的失败在终端上长得和成功一模一样。
    ⇒ 与 P 组那条「退出码 0 不等于 target 真落了文件」同族，只不过对象换成了远端：
    唯一的判据是再问一次远端"你的 main 是哪一颗"。
    """
    script = MIRROR_SCRIPT.read_text(encoding="utf-8")
    push_at = script.index("push --force")
    after = script[push_at:]
    assert "git ls-remote" in after, "push 之后没有回读远端"
    assert "mirror_rev" in after and "remote_rev" in after, "回读的必须是刚造的那颗 commit"
    tail_lines = [ln for ln in after.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    compared = [i for i, ln in enumerate(tail_lines) if '!= "$mirror_rev"' in ln]
    assert compared, "回读到了 remote_rev 却没有跟刚造的那颗比"
    assert any("exit 1" in ln for ln in tail_lines[compared[0]:]), (
        "对不上却没有红：回读做了而结果没人管"
    )


def _write_signing(tree: Path, payload: Dict) -> Path:
    out_dir = tree / "frontend-electron" / "dist-electron"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "SIGNING.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return out_dir


def test_the_signing_verdict_refuses_to_invent_a_reading(tmp_path: Path) -> None:
    """签名读数那一步：**没有读数就是没有读数**，三种坏形状各红一次。

    为什么这条值得单独一格：Release 正文里"签了/没签"是这一发**唯一一句对外的事实性承诺**，
    而它的产地只有打包脚本写下的那份 `SIGNING.json`。这一格若做成"读不到就当 unsigned"，
    那么"脚本忘了写文件"与"这台机器真没证书"就长得一模一样——
    前者会被念成一句**看起来诚实**的"这是内测包"，而实际上一份签名都没试过。
    """
    base = {"platform": "windows", "backend_binary": "novelai-backend.exe",
            "backend_signing": "unsigned", "note": "cert not configured"}

    good = _fake_delivery_tree(tmp_path / "ok")
    _write_signing(good, base)
    r = _run_script(good, VERDICT_SCRIPT, {})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "backend_signing=unsigned" in r.stdout, r.stdout

    missing = _fake_delivery_tree(tmp_path / "missing")
    r = _run_script(missing, VERDICT_SCRIPT, {})
    assert r.returncode != 0, "文件不存在却被念成「没签名」：那是把通路坏了说成降级"
    assert "没有读数" in r.stdout, f"红话没念出这是「缺读数」：{r.stdout}"

    bogus = _fake_delivery_tree(tmp_path / "bogus")
    _write_signing(bogus, {**base, "backend_signing": "maybe"})
    r = _run_script(bogus, VERDICT_SCRIPT, {})
    assert r.returncode != 0, "读数既不是 signed 也不是 unsigned 却放行"
    assert "maybe" in r.stdout, "没把那个读不懂的值原样念出来"

    # 配了证书却读成 unsigned：这是"静默不签"那条路，必须红（见 build-electron.sh 的规矩①）
    lie = _fake_delivery_tree(tmp_path / "lie")
    _write_signing(lie, base)
    r = _run_script(lie, VERDICT_SCRIPT, {"CSC_LINK": "file.pfx",
                                          "CSC_KEY_PASSWORD": "pw"})
    assert r.returncode != 0, "配了证书、读数却是 unsigned，这一发不许发出去"
    assert "CSC_LINK" in r.stdout, f"没念出是证书这一对的事：{r.stdout}"



def test_the_mac_update_index_is_merged_across_architectures(tmp_path: Path) -> None:
    """两份 `latest-mac.yml` 必须合成一份：electron-updater 在 mac 上按 url 里有没有 `arm64` 挑包。

    症状不是"下载失败"，是更安静的那一种：后 publish 的那台机器**覆盖**了另一台的索引，
    于是另一个架构的更新器读到"这一发没有我的包"，永远停在旧版本，而发布本身全绿。
    ⇒ 合成时哈希/大小/文件名**原样取用**（它们出自 electron-builder 的同一次产出），
    版本不一致与"只剩一种架构"都必须红。
    """
    def index(version: str, entries: List[tuple]) -> str:
        files = "\n".join(f"  - url: {u}\n    sha512: {s}\n    size: {n}" for u, s, n in entries)
        return (f"version: {version}\nfiles:\n{files}\n"
                f"path: {entries[0][0]}\nsha512: {entries[0][1]}\n"
                "releaseDate: '2026-11-20T00:00:00.000Z'\n")

    arm_entries = [("AINovelEditor-1.0.7-arm64.zip", "a" * 86, 100),
                   ("AINovelEditor-1.0.7-arm64.dmg", "b" * 86, 200)]
    x64_entries = [("AINovelEditor-1.0.7-x64.zip", "c" * 86, 300),
                   ("AINovelEditor-1.0.7-x64.dmg", "d" * 86, 400)]

    def run(first: str, second: str) -> tuple[subprocess.CompletedProcess, Path]:
        a_path = tmp_path / "a.yml"
        b_path = tmp_path / "b.yml"
        out = tmp_path / "merged" / "latest-mac.yml"
        a_path.write_text(first, encoding="utf-8")
        b_path.write_text(second, encoding="utf-8")
        proc = subprocess.run(["node", str(MERGE_MAC_SCRIPT), str(a_path), str(b_path), str(out)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc, out

    ok, out = run(index("1.0.7", arm_entries), index("1.0.7", x64_entries))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    merged = out.read_text(encoding="utf-8")
    assert "version: 1.0.7" in merged
    assert f"path: {arm_entries[0][0]}" in merged, "顶层 path 丢了：老格式的更新器会读到一个不存在的行"
    for url, sha, _size in arm_entries + x64_entries:
        assert url in merged, f"{url} 没进合并后的索引：那个架构会认为没有更新"
        assert sha in merged, f"{url} 的 sha512 被重算了——它必须原样来自 electron-builder 的产出"

    mismatch, _ = run(index("1.0.7", arm_entries), index("1.0.8", x64_entries))
    assert mismatch.returncode != 0, "两台 runner 的版本号不一样却合并成功：同一发 Release 两个版本"
    assert "版本不一致" in (mismatch.stdout + mismatch.stderr)

    one_arch, _ = run(index("1.0.7", arm_entries), index("1.0.7", arm_entries))
    assert one_arch.returncode != 0, "只有一种架构却合并成功：另一个架构永远收不到更新"
    assert "arm64" in (one_arch.stdout + one_arch.stderr)


def test_the_workflow_builds_both_mac_architectures_and_linux() -> None:
    """四平台交付通路的形状：mac 两个架构各一台真机、Linux 一台、索引在交付格里合一次。

    这些都不是"风格"：后端由 PyInstaller 在**本机**产出 ⇒ 每个平台必须原生跑；
    而 mac 两个架构各写一份只列自己那个架构的 `latest-mac.yml` ⇒ 必须有人把两份合回去，
    否则后落的那一份覆盖前一份，另一个架构永远收不到更新（发布本身全绿）。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("#"))

    assert re.search(r"runner:\s*macos-15-intel\b", code), "macOS 的 Intel runner 不见了"
    assert re.search(r"runner:\s*macos-15\b", code), "macOS 的 Apple 芯片 runner 不见了"
    assert "arch: x64" in code and "arch: arm64" in code, "矩阵没有把 arch 分出来：两个架构会撞名"
    assert re.search(r"linux:\n(?:.*\n)*?\s+runs-on: ubuntu-latest", code), "Linux 没有真 linux 机器"

    delivery = "\n".join(_workflow_job_block("delivery"))
    assert "ci-merge-mac-update-yml.mjs" in delivery, \
        "两份 latest-mac.yml 没有合并的落点：后传的那一份会覆盖另一架构的索引"
    assert "ci-r2-publish.mjs" in delivery, "交付那一格不产清单：对外那些文件名与校验和就没有产地"
    # 这一格不再有 `max-parallel: 1`：那一条押的是"两台 publish 抢同一个 Release"。
    # 今天两个架构只是各交一份产物（文件名里带 `${arch}`，本来就不撞名），
    # 对外写东西的动作只剩交付那一格一次。
    macos = "\n".join(_workflow_job_block("macos"))
    assert "max-parallel" not in macos, (
        "mac 矩阵又串起来了：那个理由（两台同时 publish 同一个对外目标）今天已经不存在，"
        "留着它只是白等一台 runner 的分钟")


def test_the_mac_index_merge_lives_where_its_inputs_are() -> None:
    """合并索引这一步必须与它的输入在**同一格**里；独立成一格反而欠一条边。

    旧形状里 `mac-update-index` 是一个独立 job，于是产生了一条只关乎顺序、不关乎数据的
    `needs` 边。v1.0.9 那一发量到的代价就是这条边：deb 红在缺顶层 `homepage` ⇒
    linux 红 ⇒ 这一格被 needs 挡掉（needs 失败时下游是 **skipped**，不是 failed）⇒
    对外那份 `latest-mac.yml` 停在 arm64 的单架构版本（509 B，时间戳就在 linux 失败之前）
    ⇒ **是 macOS 的用户在为 Linux 的失败买单，而两个 job 之间没有任何数据依赖。**

    换介质之后这件事结构上没了：合并、核对、上传都在交付那一格，而它等齐四个平台是
    **有数据依赖**的（清单要列四份产物）。所以这里判两句：
      · 合并的落点在那一格里面（不是又拆出一个独立 job，那会把老问题请回来）；
      · 不再存在那个只为顺序而存在的 job。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if re.match(r"^  [\w-]+:$", ln)]
    jobs = [lines[i].strip()[:-1] for i in starts]
    assert "mac-update-index" not in jobs, (
        f"那个独立索引格又回来了（jobs={jobs}）：它欠一条没有数据依赖的 needs 边，"
        "而那条边的代价 v1.0.9 已经付过一次")
    delivery = "\n".join(_workflow_job_block("delivery"))
    at = delivery.find("ci-merge-mac-update-yml.mjs")
    assert at != -1 and delivery.find("ci-r2-publish.mjs") > at, \
        "合并索引排在了交付之后：传上去的还是两台各自那份单架构索引"
    head = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("#"))
    assert "mac-update-index" not in head, "被执行的部分里还挂着一个 mac-update-index job"






def _node_stop_and_wait(tmp_path: Path, mode: str) -> Dict:
    """用一段真 node 把 `stopAndWait` 跑起来：假子进程、真 Promise、真超时。

    为什么不用 jsdom / 不引新依赖：这里要验的只有一件事——**退出事件到底收不收得到**，
    而那是 `EventEmitter` + `setTimeout` 的语义，node 自带就够。
    `electron` 这个模块用 `Module._load` 拦掉（本文件不装 electron 运行时）。
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    harness = tmp_path / "harness.cjs"
    harness.write_text(
        "const Module = require('module');\n"
        "const { EventEmitter } = require('events');\n"
        "const orig = Module._load;\n"
        "Module._load = function (request) {\n"
        "  if (request === 'electron') {\n"
        "    return { app: { isPackaged: false, getPath: () => require('os').tmpdir() },\n"
        "           dialog: { showMessageBox: async () => ({ response: 0 }) } };\n"
        "  }\n"
        "  return orig.apply(this, arguments);\n"
        "};\n"
        "const BackendManager = require(process.argv[2]);\n"
        "const mode = process.argv[3];\n"
        "const mgr = new BackendManager();\n"
        "if (mode !== 'none') {\n"
        "  const proc = new EventEmitter();\n"
        "  proc.stdout = new EventEmitter();\n"
        "  proc.stderr = new EventEmitter();\n"
        "  proc.exitCode = mode === 'already' ? 0 : null;\n"
        "  proc.signalCode = null;\n"
        "  proc.killed = false;\n"
        "  proc.kill = (sig) => {\n"
        "    proc.killed = true;\n"
        "    if (mode === 'exits') setImmediate(() => proc.emit('exit', null, sig));\n"
        "    return true;\n"
        "  };\n"
        "  mgr.process = proc;\n"
        "}\n"
        "mgr.stopAndWait(300).then((v) => {\n"
        "  process.stdout.write(JSON.stringify(v));\n"
        "}).catch((e) => { process.stderr.write(String(e)); process.exit(1); });\n",
        encoding="utf-8",
    )
    proc = subprocess.run(["node", str(harness), str(BACKEND_MANAGER_JS), mode],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, f"{mode}: {proc.stdout}{proc.stderr}"
    # `stop()` 自己会往 stdout 念两行人话（那正是"看起来正常"的部分），
    # 所以读数取**最后一行**，不是整个 stdout。
    last = proc.stdout.strip().splitlines()[-1]
    try:
        return json.loads(last)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"{mode} 的读数不是 JSON：{last!r}\n---- 全部输出 ----\n{proc.stdout}") from exc


def test_the_updater_acts_on_whether_the_backend_really_exited(tmp_path: Path) -> None:
    """⑤ 的最后一条：`stopAndWait` 的四种真读数，以及 updater 只认这个读数。

    为什么要为一句"顺序"写一整格行为判据：`stop()` 里那句 `removeAllListeners()`
    会把**先挂上去**的 exit 监听吃掉（那是为了防 EPIPE 加的）。第一版正是先挂后 stop，
    它的症状不是崩，是 `exited` 永远不 resolve ⇒ 每次都走超时那条 ⇒
    自动更新**永远**停在"后端没退出，所以我不装"，而看起来像网络或版本问题。
    本口把它挂上判据的当天就靠这段真跑把这个顺序撞出来了（把两行换回去，`exits` 立刻变 false）。
    """
    exited = _node_stop_and_wait(tmp_path / "exits", "exits")
    assert exited["stopped"] is True, f"进程退了却没读到：{exited}（监听器被 stop() 摘掉了？）"
    assert "exit code=" in exited["reason"], exited

    hung = _node_stop_and_wait(tmp_path / "hung", "hangs")
    assert hung["stopped"] is False, f"它根本没退，却被念成退了：{hung}"

    gone = _node_stop_and_wait(tmp_path / "gone", "already")
    assert gone["stopped"] is True, f"下命令前就退了，这件事也要读成退了：{gone}"

    none = _node_stop_and_wait(tmp_path / "none", "none")
    assert none["stopped"] is True, "根本没有后端进程 = 没有东西占着文件，这一发必须放行"

    src = UPDATER_JS.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("//"))
    assert "hooks.stopBackend()" in code, "更新前没调那条可等待的停后端（before-quit 是兜底不是主路径）"
    guard = code.index("hooks.stopBackend()")
    assert "stopped === false" in code[guard:guard + 400], "读了返回值却没判：那等于白等"
    assert code.index("stopped === false") < code.index("quitAndInstall"), (
        "`quitAndInstall` 排在读数判定之前：那正好是半新半旧那个形状"
    )
    # ②更新源不许有第二个产地
    assert "setFeedURL" not in code, "又在这里指了一次更新源（产地是 package.json 的 build.publish）"
    cfg = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
    feed = str((cfg["build"].get("publish") or {}).get("url") or "")
    assert feed, "产地那一格读不到 url ⇒ 下面这三句判的是空集（旧写法读 repo/owner，换介质后它们恒缺）"
    host = feed.split("//", 1)[1].split("/")[0]
    # 只看被执行的那部分：解释性注释里提到"下载源"这个概念是这份文件的职责，不算接线
    body = "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("//"))
    for leak in (host, feed, "/novel"):
        assert leak not in body, (
            f"updater.js 里出现了对外地址的一部分「{leak}」：换下载源时这一处必定被忘——"
            "被抄的那一份永远是漏的那一份，而更新器真正读的是 electron-builder 生成的 app-update.yml")


# ══════════ ⑥ 时间戳当身份：把 Windows 那个粗钟搬进本机判一次（第七次真跑） ══════════


def _strftime_micro_second_lines(path: Path) -> List[str]:
    """这个文件在**代码里**用 `strftime` 格式化带 `%f` 的模式串 —— 返回可点名的位置。

    按 AST 而不是按字符串扫，理由与 `test_clock_authority._offenders` 同一条（那里踩过）：
    `clock.py` 与 `event_log.py` 里都留着「`%f` 是格式不是分辨率」那句证词，
    按字符串抓会把证词当罪行，而下一次有人为了让封条变绿就会把注释删掉。
    解析不了的文件**报出来**而不是跳过：量不了的东西不能说成"干净"。
    """
    out: List[str] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as exc:
        return [f"解析不了（无法验证）：{exc}"]
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr != "strftime" or not node.args:
            continue
        first = node.args[0]
        is_micro = isinstance(first, ast.Constant) and isinstance(first.value, str)
        if is_micro and "%f" in first.value:
            out.append(str(node.lineno))
    return out


def _calls(path: Path, func_name: str) -> bool:
    """这个文件在**代码里**叫了 `func_name(...)` 吗（同样只认 AST）。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            tail = node.func
            name = tail.attr if isinstance(tail, ast.Attribute) else getattr(tail, "id", "")
            if name == func_name:
                return True
    return False


def test_a_microsecond_identity_has_exactly_one_producer(tmp_path: Path) -> None:
    """µs 时间戳被当**身份**用的那件事，产地只有 `clock.unique_stamp` 一个。

    第七次真跑一次念回两条同根的红（会话号 `assert 200 == 2000`、基线名额数出 1 份），
    根因是同一句假设：「`datetime.now()` 读到微秒，所以微秒级不会撞」。
    本机（mac）那个钟是 ns 级 ⇒ 这句假设在这里**永远成立、永远测不出来**，
    所以除了行为判据，还得有一条静态封条拦住第三个自拼 µs 的地方。
    """
    app_dir = ROOT / "backend" / "app"
    scanned = sorted(app_dir.rglob("*.py"))
    leakers = [f"{p.relative_to(app_dir).as_posix()}:{ln}"
               for p in scanned for ln in _strftime_micro_second_lines(p)]
    assert not leakers, f"绕开 clock.unique_stamp 自己把时刻格式化成 µs 身份：{leakers}"

    # 反向：封条不许恒假，也不许是量了个空集
    producers = {p.relative_to(app_dir).as_posix() for p in scanned if _calls(p, "unique_stamp")}
    assert {"langgraph_agent/event_log.py",
            "services/world_bible/storage.py"} <= producers, (
        f"两个消费者没接上这个产地 ⇒ 上面那句「唯一」是量了个空集量出来的：{sorted(producers)}")
    decoy = tmp_path / "leaked.py"
    decoy.write_text('def leak(now):\n    return now.strftime("%Y%m%d%H%M%S%f")\n', encoding="utf-8")
    assert _strftime_micro_second_lines(decoy), "① 这条封连一个明晃晃的绕过都抓不住 = 它恒假"
    witness = tmp_path / "witness.py"
    witness.write_text('"""原先这里是 now.strftime("%Y%m%d%H%M%S%f")，粗钟下会撞。"""\n',
                       encoding="utf-8")
    assert not _strftime_micro_second_lines(witness), \
        "② 注释里的证词被当成代码抓走 —— 下次没人写这种注释了"


def test_the_one_producer_stays_unique_under_a_windows_tick_clock(
        windows_tick_clock) -> None:
    """`unique_stamp` 在那台机器的钟上的三条承诺：仍然唯一、仍然按序、仍然是那个形状。

    上面那条静态封条只保证没有第二个产地，**不保证这个产地在那台机器上是对的**；
    而它唯一的失效现场在 Windows 上，本机跑一万次都是绿的。
    所以把第七次真跑读数里那个 ≈15.6 ms 的 tick 量化成假钟，在这儿判一次。
    """
    from app.core import clock

    coarse = windows_tick_clock
    raw = {coarse.now().strftime("%Y%m%d%H%M%S%f") for _ in range(2000)}
    assert len(raw) < 2000, (
        f"这把假钟根本没变粗（2000 次读数是 {len(raw)} 个不同的串）⇒ 下面的断言是在量一个空集")

    stamps = [clock.unique_stamp("%Y%m%d%H%M%S%f") for _ in range(2000)]
    assert len(set(stamps)) == 2000, (
        "同一 tick 内撞了车：两个窗口会把两条对话写进同一个 jsonl，而每一格看起来都很正常")
    assert stamps == sorted(stamps), "字典序不再是时间序：下游「按名字排=按落下先后排」全错"
    assert all(re.fullmatch(r"\d{8}\d{6}\d{6}", s) for s in stamps), \
        "形状变了（glob 与正则都按这个定宽写）"


# ═════════════ R2 组（2026-11-25 换介质）：下载源、匿名那一眼、对外清单 ═════════════
# 旧那一族（发布面是个公开仓 / Release 得挂在有 commit 的 ref 上 / 正文贴回那条 Release）
# 随介质一起删了。这里补回来的是**同一批事实**在新介质上的问法：
#   · "用户点下载下得到" ← 不带任何凭据去读一次下载源；
#   · "装上旧版的人收得到这一发" ← 索引点名的每个文件（含 blockmap）都真在要交出去的东西里；
#   · "这一发对外叫什么" ← 只有一个产地（package.json 的 url + tag），CI 里不许再抄一遍。

def _workflow_job_block(job: str) -> List[str]:
    """取 release.yml 里某个 job 的那一段（**按缩进切**，不是定长窗口）。

    为什么不用 `+40` 那种窗口：本文件已经吃过一次——往别处加几行注释就把要读的那几行挤出窗外，
    于是一条没动的配置红在别人的笔上（而且漂得无声）。job 键恒在缩进 2，下一个 job 键也在缩进 2，
    这一段就到那里为止。
    """
    lines = DESKTOP_WORKFLOW.read_text(encoding="utf-8").splitlines()
    starts = [i for i, ln in enumerate(lines) if re.match(r"^  [\w-]+:$", ln)]
    hit = [i for i in starts if lines[i].strip() == f"{job}:"]
    assert hit, f"release.yml 里没有 job「{job}」：它要么被改名要么被删了，这条判据的靶子没了"
    begin = hit[0]
    after = [i for i in starts if i > begin]
    return lines[begin:after[0]] if after else lines[begin:]


# 判据里的下载源一律用这个假域：curl 在 `_run_script` 里打了桩，它不会真出门，
# 而万一哪天桩没生效，`dl.example.test` 会响亮地连不上，而不是悄悄摸到真的下载地址上。
FEED = {"provider": "generic", "url": "https://dl.example.test/novel"}
# 预检 2b 拿 `^version:` 判"读到的是不是更新索引"，所以打桩的 200 默认值必须是一份索引
FEED_INDEX = "version: 0.9.9\nfiles:\n  - url: NovelAI-0.9.9-win-x64.exe\n    sha512: a\n    size: 1\n"

#: R2 在「对象不存在」时自己回的那一页（2026-11-25 匿名读到 `dl.cosvast.cn/novel/latest.yml`，
#: 原话抄在这里）。它同时写着「does not exist **or** is not publicly accessible」⇒
#: 这份 404 能证明域名接到了 R2，却证明不了公开读开没开。
R2_MISSING_PAGE = (
    "<!doctype html><title>Not Found</title>Error 404 Object not found "
    "This object does not exist or is not publicly accessible at this URL. "
    "Check the URL of the object that you're looking for or contact the owner to enable Public access."
)


def test_the_big_artifacts_do_not_outlive_the_run() -> None:
    """三个平台交回的中间产物必须**短命**：它们只活到同一发的 `交付` 那一格。

    为什么这也要判：这三份各自两三百 MB，而 GitHub 默认留 **90 天**。2026-11-26 实测
    那颗仓上躺着 14 个旧 artifact 合计 **4.76 GB**，Free 的 0.5 GB artifact 配额顶成 100% ——
    症状不是红，是**下一发跑不动**（额度那一格红了，而红话只说"付费/限额"，看不出是这个原因）。
    所以判据放在这里：这一条要是被谁删了，配额会以"慢慢长回去"的方式复发，没有别的信号。

    只判 `*-run` 那三格；`published-manifest` 只有几 KB、且是给人事后核的，不算在射程里。
    """
    for job in ("windows", "macos", "linux"):
        block = "\n".join(_workflow_job_block(job))
        assert "upload-artifact" in block, f"{job} 那格不再交产物：这条判据的靶子没了"
        # 那个 upload 步骤的 `with:` 里必须是 1（且不许是 0 —— 0 是"用仓默认"，
        # 而仓默认就是 90 天，等于没写）
        found = re.search(r"retention-days:\s*(\d+)", block)
        assert found, (
            f"{job} 那格交的产物没有写 retention-days ⇒ 走仓默认（90 天），"
            f"一发就是两三百 MB ⇒ 几发就把 artifact 配额顶满，而没有任何东西会红")
        days = int(found.group(1))
        assert 1 <= days <= 3, (
            f"{job} 那格的 retention-days 是 {days}：它只需要活到同一发的「交付」那一格"
            f"（几分钟后），留久了就是在给配额攒账单")


def test_the_preflight_refuses_a_feed_that_cannot_host_artifacts(tmp_path: Path) -> None:
    """`build.publish` 那三种"看着像配了、其实交不出去"的形状都要在动手之前红。

    为什么不是偏好：换介质之后，"发到哪儿"这一格同时是**安装包里那条更新源**。
    它配错的下场不是红，是"包传到了一个没人会去读的地方"——CI 全绿，
    而装上旧版本的人永远等不到这一发。三种坏形状各自对应一种错法：
      · provider 还是 `github`：介质没换干净，electron-builder 会去发一条已不存在的 Release；
      · url 是 `http`：更新器下载可执行文件走明文；
      · url 没有 path：s3 前缀为空，产物被倒进桶根，与清单上那个地址不是同一件事。
    """
    stale = _fake_delivery_tree(tmp_path / "github",
                                publish={"provider": "github", "owner": "o", "repo": "r"})
    r = _run_script(stale, PREFLIGHT_SCRIPT, {})
    assert r.returncode != 0, "provider 还是 github 却放行了：那条通路已经撤了"
    assert "generic" in (r.stdout + r.stderr), f"红话没念出该换成什么：{r.stdout}"

    plain = _fake_delivery_tree(tmp_path / "http",
                                publish={"provider": "generic", "url": "http://dl.example.test/novel"})
    r = _run_script(plain, PREFLIGHT_SCRIPT, {})
    assert r.returncode != 0, "http 的更新源放行了"
    assert "https" in (r.stdout + r.stderr)

    root = _fake_delivery_tree(tmp_path / "noroot",
                               publish={"provider": "generic", "url": "https://dl.example.test"})
    r = _run_script(root, PREFLIGHT_SCRIPT, {})
    assert r.returncode != 0, "url 没有 path 却放行：产物会被倒进桶根"
    assert "path" in (r.stdout + r.stderr), f"红话没说出是 path 这一格的事：{r.stdout}"


def test_the_preflight_reads_the_feed_anonymously(tmp_path: Path) -> None:
    """「用户下得到」必须被换成一次**匿名**读数，而不是"我们配过公开读了吧"。

    五种出口各撞一次（与旧那一格的四种同一条律，只是问的对象从仓的可见性换成了下载地址）：
      · 200 且读得到 `version:` ⇒ 绿，念出在位的旧版本；
      · 200 但**不是索引** ⇒ 红——那个地址上躺着别的东西，指错了桶/前缀；
      · 403 ⇒ 红并念"公开读"：**包照样传得上去**（写权限是另一回事），而用户读到 403；
      · 404 且回话的是 R2 那份「对象不存在」页 ⇒ 放行但明说"这是往该前缀的第一发"，
        并明说它**不**证明公开读（那句话自己写着"不存在或不公开"两种可能）；
      · 404 而回话的不是 R2 ⇒ 红——域名没接到桶上时它长得一模一样，而放行它的代价是
        第一发传上一个谁也都读不到的地方；
      · 连不上 ⇒ 红并念"不许拿沉默当通过"（它既不等于坏了，也不等于没问题）。
    """
    tree = _fake_delivery_tree(tmp_path / "feed", publish=FEED)

    ok = _run_script(tree, PREFLIGHT_SCRIPT, {}, body=FEED_INDEX)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "匿名可读" in ok.stdout, f"没念出这一格量的是匿名可读：{ok.stdout}"
    assert "0.9.9" in ok.stdout, f"没把在位的版本念回来（那是这一眼唯一读到的东西）：{ok.stdout}"

    wrong = _run_script(tree, PREFLIGHT_SCRIPT, {}, body="not an index at all")
    assert wrong.returncode != 0, "读到 200 就当没问题：那个地址上可能放着一份别的东西"
    assert "不是更新索引" in wrong.stdout, wrong.stdout

    locked = _run_script(tree, PREFLIGHT_SCRIPT, {}, http_code="403")
    assert locked.returncode != 0, "桶没开公开读却放行 ⇒ 传上去而用户 403，CI 全绿"
    assert "公开" in locked.stdout, f"红话没念出是公开读这一件事：{locked.stdout}"

    first = _run_script(tree, PREFLIGHT_SCRIPT, {}, http_code="404", body=R2_MISSING_PAGE)
    assert first.returncode == 0, f"第一次往这个前缀发就拦路：404 是「还没有」，不是「读不到」\n{first.stdout}"
    assert "第一发" in first.stdout, f"放行却没说清它读到了什么：{first.stdout}"
    assert "公开" in first.stdout, f"放行时没说不等于验过：公开读那一格会被这句 404 顶替掉\n{first.stdout}"

    # 404 的**身份**要认，不能拿状态码当证据：指错地方的记录（域名没接到桶、接到了别的桶）
    # 照样回一份 404，而它既不代表「还没有第一发」，也不代表将来传上去的东西读得到。
    stray = _run_script(tree, PREFLIGHT_SCRIPT, {}, http_code="404",
                        body="<title>error 1001</title>DNS resolution error")
    assert stray.returncode != 0, "回话的不是 R2 那份「对象不存在」页，却照样放行 ⇒ 域名接错了地方也看不见"
    assert "没接到桶" in stray.stdout, f"红话没念出可能的病因：{stray.stdout}"

    dark = _run_script(tree, PREFLIGHT_SCRIPT, {}, http_code="000")
    assert dark.returncode != 0, "连不上当通过：那正是「以为验过了」的形状"
    assert "沉默" in dark.stdout, f"红话没念出宁可红一次的态度：{dark.stdout}"


def test_the_feed_probe_carries_no_credentials(tmp_path: Path) -> None:
    """那一次匿名读**不许带任何凭据**——带上就读成了"有权限的人读得到"。

    旧那一格（判发布面 public）吃过这个形状：私有仓在带 token 时读起来完全正常。
    R2 这边同构：桶没开公开读时，带签名的请求照样 200。
    所以这里不看"脚本里有没有写 token"，看**桩真收到的 argv**：
    既不许出现凭据的值，也不许出现 `-H` / `--header` / `-u` / netrc 这些"顺手带上"的写法。
    """
    tree = _fake_delivery_tree(tmp_path / "argv", publish=FEED)
    dump = tree / "_stubargv.txt"
    dump.unlink(missing_ok=True)
    r = _run_script(tree, PREFLIGHT_SCRIPT,
                    {"R2_BUCKET": "b", "AWS_ACCESS_KEY_ID": "AKIA-SUPER-SECRET",
                     "AWS_SECRET_ACCESS_KEY": "sk-super-secret",
                     "AWS_ENDPOINT_URL": "https://acct.r2.cloudflarestorage.com",
                     "STUB_ARGV_DUMP": str(dump),
                     "GITHUB_REF": "refs/tags/v1.0.0", "GITHUB_REF_NAME": "v1.0.0"},
                    body=FEED_INDEX)
    assert r.returncode == 0, r.stdout + r.stderr
    argv = dump.read_text(encoding="utf-8") if dump.exists() else ""
    assert argv, "桩没收到任何 curl 请求：这一格的靶子不在了（预检不再匿名读下载源？）"
    assert "dl.example.test/novel/latest.yml" in argv, \
        f"预检问的不是**索引本身**：对象存储的目录没有 index，拿目录问必然 404\n{argv}"
    for leak in ("AKIA-SUPER-SECRET", "sk-super-secret", "-H", "--header", "-u", "--netrc",
                 "Authorization"):
        assert leak not in argv, f"那次匿名读带上了「{leak}」：读到的就不是用户那一眼了"


def test_the_preflight_names_the_credentials_the_delivery_needs(tmp_path: Path) -> None:
    """tag 那一发要往外传，而 `run:` 步骤不写 `env:` 就拿不到 secret（v1.0.1 那一发的病灶）。

    这一格判的不是"配得对不对"，是**那句话在一根接上的线上说不说得出口**：
    缺凭据时红话必须点名要配哪几个名字，否则作者只能猜。
    """
    tree = _fake_delivery_tree(tmp_path / "cred", publish=FEED)
    bare = _run_script(tree, PREFLIGHT_SCRIPT,
                       {"GITHUB_REF": "refs/tags/v1.0.0", "GITHUB_REF_NAME": "v1.0.0"},
                       body=FEED_INDEX)
    assert bare.returncode != 0, "tag 触发、凭据全空却放行：红会落在整条链的最后一格"
    for name in ("R2_BUCKET", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL"):
        assert name in bare.stdout, f"红话没点名 {name}：作者只能猜要配哪一样\n{bare.stdout}"
    assert "RELEASE_PAT" not in bare.stdout, "红话还在教人配那个已经不用的 GitHub PAT"

    given = _run_script(tree, PREFLIGHT_SCRIPT,
                        {"R2_BUCKET": "my-bucket", "AWS_ACCESS_KEY_ID": "ak",
                         "AWS_SECRET_ACCESS_KEY": "sk", "AWS_ENDPOINT_URL": "https://e",
                         "GITHUB_REF": "refs/tags/v1.0.0", "GITHUB_REF_NAME": "v1.0.0"},
                        body=FEED_INDEX)
    assert given.returncode == 0, given.stdout + given.stderr
    assert "写凭据已给" in given.stdout, given.stdout

    # 非 tag 那一发不拦路，但**读数要念出来**：作者刚配完这四样，而 `workflow_dispatch`
    # 是烧四台 runner 之前唯一一次能确认"这一步真收到了"的机会（`env:` 漏写时它们全是空串）。
    dry = _run_script(tree, PREFLIGHT_SCRIPT, {}, body=FEED_INDEX)
    assert dry.returncode == 0, f"非 tag 触发不该拦路：{dry.stdout}{dry.stderr}"
    for name in ("R2_BUCKET", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL"):
        assert name in dry.stdout, f"空跑那一发没念出 {name} 的读数 ⇒ 配没配上只能靠猜\n{dry.stdout}"
    assert "空" in dry.stdout, f"四样全空却念成已给：这一句会替漏配作保\n{dry.stdout}"

    half = _run_script(tree, PREFLIGHT_SCRIPT, {"R2_BUCKET": "my-bucket"}, body=FEED_INDEX)
    assert "R2_BUCKET=已给" in half.stdout and "my-bucket" in half.stdout, half.stdout
    assert "没配 或 没递进" in half.stdout, \
        f"另外三样仍是空，可没人说清「空」有两种来历（没配 / 配了没递进来）：{half.stdout}"


def test_the_preflight_refuses_a_tag_that_disagrees_with_the_version_origin(tmp_path: Path) -> None:
    """tag 与 `package.json` 的 version 不等 ⇒ 红（版本号的产地是 package.json）。

    坏的形状不是"发不出去"，是**发出去之后两种说法**：产物文件名里印的是 package.json 的号，
    对外的号是 tag 的号，而 `latest*.yml` 里的 `version` 又是第三个（electron-builder 读
    package.json）—— 更新器比出来的"有没有新版"于是与用户看到的号不一致。
    这条与介质无关，换 R2 之后更要判：R2 上没有任何东西会替你核对名字。
    """
    tree = _fake_delivery_tree(tmp_path, version="1.0.0", publish=FEED)
    r = _run_script(tree, PREFLIGHT_SCRIPT,
                    {"GITHUB_REF": "refs/tags/v9.9.9", "GITHUB_REF_NAME": "v9.9.9"},
                    body=FEED_INDEX)
    assert r.returncode != 0, "tag 与版本产地不一致却放行"
    assert "9.9.9" in r.stdout and "1.0.0" in r.stdout, r.stdout
    assert "不许" in r.stdout or "后门" in r.stdout, \
        f"红话没拦住那个最省事的改法（拿 tag 覆盖 package.json = 给漂开留后门）：{r.stdout}"


def test_the_preflight_refuses_a_half_configured_certificate(tmp_path: Path) -> None:
    """签名参数只给一半 = 红。工具对缺项的做法是**静默跳过**，产出看着完全正常的包。

    两个方向都要判（第一版只判了"有搭档没本体"那一半，于是测试里的另一半被放行了）：
    `CSC_LINK` 有而口令没有、口令有而证书没有，坏得一模一样。
    """
    tree = _fake_delivery_tree(tmp_path, publish=FEED)
    half = _run_script(tree, PREFLIGHT_SCRIPT, {"CSC_LINK": "file.p12"}, body=FEED_INDEX)
    assert half.returncode != 0, "只给证书没给口令却放行"
    assert "CSC_KEY_PASSWORD" in half.stdout, half.stdout
    reverse = _run_script(tree, PREFLIGHT_SCRIPT, {"CSC_KEY_PASSWORD": "pw"}, body=FEED_INDEX)
    assert reverse.returncode != 0, "只给口令没给证书却放行（同一个形状，方向相反）"
    assert "CSC_LINK" in reverse.stdout, reverse.stdout
    none = _run_script(tree, PREFLIGHT_SCRIPT, {}, body=FEED_INDEX)
    assert none.returncode == 0 and "未配" in none.stdout, f"两样都没给是合法态：{none.stdout}"


# ── 对外清单与"该交出去哪些文件"（`ci-r2-publish.mjs`）────────────────
def _fake_dl(tmp_path: Path, *, with_index: bool = True, with_blockmap: bool = True,
             mac_two_arch: bool = True, win_verdict: str = "1.0.0") -> Path:
    """造一棵 download-artifact 的落点：`dl/<job 名>/<包 + 索引 + SIGNING.json>`。

    只放交付脚本要读的那几样，且**故意让索引点名一个 blockmap**：
    那一格是换介质之后新出现的漏点（`ARTIFACTS.txt` 按扩展名列包，blockmap 从来不在里面），
    所以它必须有判据，而且必须在旧代码上会红。
    """
    dl = tmp_path / "dl"
    win = dl / "windows-run"
    win.mkdir(parents=True)
    (win / "NovelAI-1.0.0-win-x64.exe").write_bytes(b"setup-bytes")
    if with_blockmap:
        (win / "NovelAI-1.0.0-win-x64.exe.blockmap").write_bytes(b"map-bytes")
    (win / "SIGNING.json").write_text(
        json.dumps({"platform": "windows", "arch": "x64", "backend_signing": "signed"}),
        encoding="utf-8")
    if with_index:
        (win / "latest.yml").write_text(
            f"version: {win_verdict}\n"
            "files:\n"
            "  - url: NovelAI-1.0.0-win-x64.exe\n"
            "    sha512: aaa\n"
            "    size: 11\n"
            "    blockMapSize: 9\n"
            "path: NovelAI-1.0.0-win-x64.exe\n"
            "releaseDate: '2026-11-25T00:00:00.000Z'\n",
            encoding="utf-8")
    for arch in (("arm64", "x64") if mac_two_arch else ("arm64",)):
        mac = dl / f"macos-{arch}-run"
        mac.mkdir()
        (mac / f"NovelAI-1.0.0-mac-{arch}.zip").write_bytes(f"zip-{arch}".encode())
        (mac / f"NovelAI-1.0.0-mac-{arch}.dmg").write_bytes(f"dmg-{arch}".encode())
        (mac / "SIGNING.json").write_text(
            json.dumps({"platform": "macos", "arch": arch,
                        "backend_signing": "signed" if arch == "arm64" else "unsigned"}),
            encoding="utf-8")
        (mac / "latest-mac.yml").write_text(
            f"version: 1.0.0\nfiles:\n  - url: NovelAI-1.0.0-mac-{arch}.zip\n"
            f"    sha512: s{arch}\n    size: 6\npath: NovelAI-1.0.0-mac-{arch}.zip\n",
            encoding="utf-8")
    lin = dl / "linux-run"
    lin.mkdir()
    (lin / "NovelAI-1.0.0-linux.AppImage").write_bytes(b"appimage-bytes")
    (lin / "NovelAI-1.0.0-linux.deb").write_bytes(b"deb-bytes")
    (lin / "SIGNING.json").write_text(
        json.dumps({"platform": "linux", "backend_signing": "unsigned"}), encoding="utf-8")
    (lin / "latest-linux.yml").write_text(
        "version: 1.0.0\nfiles:\n  - url: NovelAI-1.0.0-linux.AppImage\n"
        "    sha512: lll\n    size: 14\npath: NovelAI-1.0.0-linux.AppImage\n",
        encoding="utf-8")
    return dl


def _merged_mac(tree: Path, dl: Path) -> Path:
    """真跑一次合并脚本，产出交给 publisher 的那一份 `latest-mac.yml`。"""
    out = tree / "merged" / "latest-mac.yml"
    r = subprocess.run(
        ["node", str(MERGE_MAC_SCRIPT), str(dl / "macos-arm64-run" / "latest-mac.yml"),
         str(dl / "macos-x64-run" / "latest-mac.yml"), str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(tree))
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def _run_publish(tree: Path, dl: Path, extra: List[str] | None = None,
                 env: Dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """把 publisher 连它依赖的那个索引模块一起搬进假树再跑。

    脚本按 `import.meta.url` 找仓根，于是读的是假树里那份 package.json —— 这正是
    "地址与版本只有一个产地"要判的东西。假树不在任何 git 里，
    所以 `sourceCommitNote` 走的是"读不到"那一档（顺手也撞了一次那一档）。
    """
    scripts = tree / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    for script in (PUBLISH_SCRIPT, UPDATE_INDEX_MODULE):
        _write_lf(scripts / script.name, script.read_text(encoding="utf-8"))
    full = dict(os.environ)
    for k in ("R2_BUCKET", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL",
              "GITHUB_REF", "GITHUB_REF_NAME", "TAG"):
        full.pop(k, None)
    full.update(env or {})
    args = [str(scripts / PUBLISH_SCRIPT.name), f"--dl={dl}", f"--out={tree / 'out'}"]
    return subprocess.run(["node"] + args + list(extra or []), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=full, cwd=str(tree))


def test_the_delivery_asks_the_index_what_must_ship(tmp_path: Path) -> None:
    """该交出去哪些文件，产地是**索引本身**：它点名的包与 blockmap 必须都在，缺就红。

    这是换介质新引入的那一格。旧形状里 electron-builder 一边写索引一边把它点名的东西
    都传了，两者不会漂；现在"传什么"由我们这个脚本决定，于是：
      · 索引点名一个盘上没有的文件 ⇒ 红（症状是"检查到新版本，下载失败"）；
      · 带 `blockMapSize` 而 `.blockmap` 不在 ⇒ 同一格拦住，而它**不在 `ARTIFACTS.txt` 里**
        （那份名单按打包目标的扩展名生成），所以这是最容易静默漏掉的一类文件；
      · 索引本身都不在 ⇒ 红一句"对外不会有更新元数据"（包能下载，但没人知道有新包）。
    """
    # `tmp_path` 这棵树是给后面几个出口用的（scripts/ 与假 package.json 都得先有）
    _fake_delivery_tree(tmp_path, publish=FEED)

    bare_tree = _fake_delivery_tree(tmp_path / "bare", publish=FEED)
    no_index = tmp_path / "bare" / "dl"
    (no_index / "windows-run").mkdir(parents=True)
    (no_index / "windows-run" / "NovelAI-1.0.0-win-x64.exe").write_bytes(b"x")
    r = _run_publish(bare_tree, no_index)
    assert r.returncode != 0, "一个索引都没有也算交付成功：对外那句「会自动更新」就这么发出去了"
    assert "latest" in r.stderr, f"红话没念出缺的是更新索引：{r.stderr}"

    dl = _fake_dl(tmp_path)
    ok = _run_publish(tmp_path, dl, [f"--merged-mac={_merged_mac(tmp_path, dl)}"])
    assert ok.returncode == 0, ok.stdout + ok.stderr
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8"))
    listed = {item["name"]: item for item in manifest["files"]}
    # 索引点名的（含 blockmap）+ 索引没列但人要手装的（dmg / deb）都得到
    for name in ("NovelAI-1.0.0-win-x64.exe", "NovelAI-1.0.0-win-x64.exe.blockmap",
                 "latest.yml", "latest-mac.yml", "latest-linux.yml",
                 "NovelAI-1.0.0-mac-arm64.dmg", "NovelAI-1.0.0-linux.deb"):
        assert name in listed, f"{name} 没进要交出去的清单：{sorted(listed)}"
    # 校验和与大小是**真算出来的**，不是抄索引里的 sha512（那是另一种编码、另一种用途）
    for name, item in listed.items():
        if name.startswith("latest"):
            continue  # 索引本身的名字会漂（合并那份与两台各自那份不同），只验它进了清单
        local = next((p for p in dl.rglob(name) if p.is_file()), None)
        assert local is not None, f"{name} 在清单里却没有本地文件"
        assert item["size"] == local.stat().st_size, f"{name} 的大小不对"
        assert item["sha256"] == hashlib.sha256(local.read_bytes()).hexdigest(), f"{name} 的 sha256 不对"
    # 地址只有一个产地：清单里每条 url 都从 package.json 那个 url 起
    assert all(item["url"].startswith("https://dl.example.test/novel/")
               for item in manifest["files"]), "清单上的地址不是从产地推的"
    # GitHub Release 与 R2 同一批交付物：资产目录按清单整理好，workflow 不再 glob
    assets_dir = tmp_path / "out" / "assets"
    assert (assets_dir / "manifest.json").is_file(), \
        "GitHub Release 资产目录缺 manifest.json：两个出口交的不是同一批东西"
    for name in listed:
        assert (assets_dir / name).is_file(), \
            f"{name} 没有整理进 GitHub Release 资产目录：Release 会少资产"

    bare_map = _fake_delivery_tree(tmp_path / "nomap", publish=FEED)
    dl_missing_map = _fake_dl(tmp_path / "nomap", with_blockmap=False)
    r = _run_publish(bare_map, dl_missing_map,
                     [f"--merged-mac={_merged_mac(bare_map, dl_missing_map)}"])
    assert r.returncode != 0, "索引要 blockmap 而盘上没有，却照样交付：增量下载红在用户机器上"
    assert ".blockmap" in r.stderr, f"红话没念出漏的是 blockmap：{r.stderr}"


def test_the_manifest_words_the_signing_reading_per_arch(tmp_path: Path) -> None:
    """签名那一格按 **(平台, 架构)** 两维读，且缺读数念成「读不到」而不是「签了」。

    与旧的 Release 正文同一条律：两台 mac runner 各交一份 `SIGNING.json`，而两份的
    `platform` 都是 `macos`（`uname -s` 在两种芯片上都念 Darwin）。只按平台挑有两个下场，
    一个比一个坏：撞上"同一个键两份"这条判据（响的，能接受），或者有人为了不让它响
    而"取第一份"⇒ Intel 那一行念出来的是 Apple 芯片那台的读数（不响，才是本仓最恨的）。
    """
    tree = _fake_delivery_tree(tmp_path, publish=FEED)
    dl = _fake_dl(tmp_path)
    r = _run_publish(tree, dl, [f"--merged-mac={_merged_mac(tree, dl)}"])
    assert r.returncode == 0, r.stdout + r.stderr
    manifest = json.loads((tree / "out" / "manifest.json").read_text(encoding="utf-8"))
    by_key = {item["key"]: item["verdict"] for item in manifest["signing"]}
    assert by_key["macos/arm64"] == "signed", by_key
    assert by_key["macos/x64"] == "unsigned", "两个架构被读成了同一个答案：先到那一台赢了"
    assert by_key["windows/x64"] == "signed"
    assert by_key["linux/"] == "unsigned", by_key
    assert manifest["sourceCommitNote"] is None, \
        "读不到源仓出处却被当成读到了（假树不在任何 git 里）：那一句得留白，不许猜"

    # 同一个键两份不同读数 = 两个家，必须红。做法是再交一份**同平台同架构**的读数
    # （另一台 runner 的目录里）：只按平台挑的话这两份会合成一个答案，而那正是这条判据要拦的。
    (dl / "macos-arm64-run" / "SIGNING.json").write_text(
        json.dumps({"platform": "macos", "arch": "arm64", "backend_signing": "unsigned"}),
        encoding="utf-8")
    twin = dl / "macos-arm64-run-second"
    twin.mkdir()
    (twin / "SIGNING.json").write_text(
        json.dumps({"platform": "macos", "arch": "arm64", "backend_signing": "signed"}),
        encoding="utf-8")
    r = _run_publish(tree, dl, [f"--merged-mac={_merged_mac(tree, dl)}"])
    assert r.returncode != 0, "同一个 (平台, 架构) 有两份不同读数却放行"
    assert "两个家" in r.stderr, f"红话没念出这是两个产地：{r.stderr}"


def test_two_differing_mac_indices_must_be_merged_first(tmp_path: Path) -> None:
    """两台 mac runner 各写一份只列自己架构的 `latest-mac.yml`，不许挑一份发出去。

    这正是 v1.0.7 那一格的账：直接发出去的话，后传的那份覆盖先传的，
    于是另一个架构的更新器读到"这一发没有我的包"——发布全绿，而它永远停在旧版本。
    合并的产地是 `ci-merge-mac-update-yml.mjs`；这里判的是**没合并就传**这条路被堵住。
    """
    tree = _fake_delivery_tree(tmp_path, publish=FEED)
    dl = _fake_dl(tmp_path)
    r = _run_publish(tree, dl)
    assert r.returncode != 0, "两份不一致的 latest-mac.yml 被放行了：其中一个架构会收不到更新"
    assert "ci-merge-mac-update-yml.mjs" in r.stderr, \
        f"红话没给出路（该先合并）：{r.stderr}"


def test_the_index_version_must_match_the_version_origin(tmp_path: Path) -> None:
    """索引里那个 `version:` 必须与 `package.json` 一致：更新器拿它比"有没有新版"。

    它漂了不会有人喊 —— 包名里的号、索引里的号、tag 的号是三个不同的产地，
    而用户端只看得见"有新版本"与"下载失败"两件事。tag ↔ package.json 由预检对账，
    索引 ↔ package.json 由这一格对账（第三条边 `latest*.yml` ↔ 文件名 由 electron-builder
    的同一次产出保证，不在这里再判一遍）。
    """
    tree = _fake_delivery_tree(tmp_path, publish=FEED)
    dl = _fake_dl(tmp_path, win_verdict="1.0.7")
    r = _run_publish(tree, dl, [f"--merged-mac={_merged_mac(tree, dl)}"])
    assert r.returncode != 0, "索引写 1.0.7 而版本产地是 1.0.0，却照样交付"
    assert "1.0.7" in r.stderr and "1.0.0" in r.stderr, f"红话没念出两个号：{r.stderr}"


def test_a_write_to_the_channel_has_to_carry_a_release_tag(tmp_path: Path) -> None:
    """真往外写（`--push`）而手上没有一个 tag 形状的号 ⇒ 红在传之前。

    对象存储没有 Release 那一层可以把文件挂到某次发布上，`manifest.json` 里的 `tag`
    就是"下载源上这批东西属于哪一发"唯一的记录。旧形状里这件事由 GitHub 白送
    （Release 本身就是那个挂载点），换介质之后它变成必须自己判的一格。

    这里只判**形状**；号与 package.json 对不对的产地是 `ci-preflight.sh`（上面那条），
    两处判的不是同一件事。
    """
    tree = _fake_delivery_tree(tmp_path, publish=FEED)
    dl = _fake_dl(tmp_path)
    merged = f"--merged-mac={_merged_mac(tree, dl)}"
    # 凭据齐备，好让红只能来自 tag 那一格（缺凭据是另一条已判的通路）
    creds = {"R2_BUCKET": "novel", "AWS_ACCESS_KEY_ID": "ak",
             "AWS_SECRET_ACCESS_KEY": "sk", "AWS_ENDPOINT_URL": "https://r2.example.test"}
    for tag in ("master", ""):
        r = _run_publish(tree, dl, [merged, "--push", f"--tag={tag}"], env=creds)
        assert r.returncode != 0, f"--push 带着 `{tag or '（空）'}` 也算过：通道会被写上一批对不上发布号的产物"
        assert "tag" in r.stderr, f"红话没念出缺的是 tag：{r.stderr}"
        assert "⬆️" not in r.stdout, f"红之前已经动手传了：{r.stdout}"


def test_the_delivery_never_reads_a_verdict_from_a_job_output() -> None:
    """签名状态只认产物交回的那份文件，不许走 job output 注入。

    为什么这条判据换了介质还得留着（原先它盯着 `ci-release-notes.sh`）：
    `macos` 是**矩阵 job**，一个 job 的 output 对应多次运行，**不是一个字符串**。
    把那种东西注入给对外那一格，等于赌一个我们没读过的平台行为；
    而 v1.0.7 之后并进主干的四平台通路让这件事从"别扭"变成"必错"。
    读数本来就在 `dl/*/SIGNING.json` 里（平台与架构都在字段里），走 env 是第二个产地。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    # ⚠️ 判的是被执行的那部分：本文件第一职责就是"为什么不能用矩阵 job 的 output"，
    # 那句话必须留在注释里（拿全文判，红就红在自己写的道理上）
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    assert "outputs:" not in code, "build job 又开始往外传 output 了（矩阵 job 的 output 不是一个字符串）"
    assert not re.search(r"^\s+\w*SIGNING\w*:\s*\$\{\{", text, re.MULTILINE), \
        "yml 又把签名读数当 env 注进交付那一格：那是第二个产地"
    script = PUBLISH_SCRIPT.read_text(encoding="utf-8")
    for name in ("WIN_SIGNING", "MAC_SIGNING", "LINUX_SIGNING"):
        assert name not in script, f"接线撤了而脚本还在读 {name}：留着一条随时能被重新接上的后门（死码）"
    assert "SIGNING.json" in script, "交付那一格不再扫 SIGNING.json ⇒ 判据的对象已经不存在，去查接线是不是回来了"


# ══════════════════════ S 组（2026-12-04：本机发布那一条通路）══════════════════════
#
# 起因是定形「甲」：本机是什么环境就交什么架构，打完自动传 R2，而 CI 的 `交付` 那一格默认关。
# 这一组钉的是四件会静默的事：
#   · **包内架构与包名不一致** —— 2026-12-04 在 `frontend-electron/dist-electron/` 里当场抓到一份
#     `AINovel Editor-1.0.0-arm64-mac.zip`（2026-10-15 产的）：顶层主程序与 helper 的 Mach-O 是
#     `arm64`（cputype `0x0100000c`），而 `Contents/Resources/backend/novelai-backend` 是
#     `x86_64`（`0x01000007`）。electron-builder 当时**退出码 0**。这就是 workflow 注释①
#     那句话换了个形状重演（不是 mac 打 `.exe`，而是同族机器跨架构）：装得上、界面能开，
#     后端在未装 Rosetta 的 Apple 芯片上起不动。⇒ 判 Mach-O，不判文件名。
#   · **交出去的那一份必须是判过的那一份** —— `clean_build` 不清 `dist-electron`（那脚本自己的
#     注释就写着），所以 glob 一次目录收进去的是**历次残留**，上面那份坏包正是这么差点上车的。
#   · **认不出的参数不许被咽下** —— 一条会往外发的命令，多打一个 flag 必须红，不能"忽略它继续发"。
#   · **给 mjs 传值必须用等号形式** —— 它的 `opt()` 只认 `--name=value`；用空格形式时
#     `--merged-mac` 读成 null，于是"两份索引要先合并"这件事根本没发生，那一格**遇到真 tag 必红**。
#     这条不是推演：2026-12-04 拿夹具两种形状各跑了一次，读数写在下面那条判据里。

LOCAL_SCRIPT = ROOT / "scripts" / "publish-local.sh"

_MACHO = {"arm64": "cffaedfe0c000001", "x64": "cffaedfe07000001", "fat": "cafebabe00000000"}


def _fake_mac_zip(path: Path, main_arch: str, backend_arch: str | None) -> None:
    """造一个只装了 Mach-O 头八字节的假 mac 包（条目名与真包同形状，含 Frameworks 里的 helper）。"""
    import zipfile

    entries = {
        "NovelAI.app/Contents/MacOS/NovelAI": main_arch,
        "NovelAI.app/Contents/Frameworks/NovelAI Helper (GPU).app/Contents/MacOS/NovelAI Helper (GPU)": "arm64",
    }
    if backend_arch is not None:
        entries["NovelAI.app/Contents/Resources/backend/novelai-backend"] = backend_arch
    with zipfile.ZipFile(path, "w") as zf:
        for name, arch in entries.items():
            zf.writestr(name, bytes.fromhex(_MACHO[arch]))


def _run_check_zip_arch(tmp_path: Path, zip_path: Path, want: str, backend: str) -> subprocess.CompletedProcess:
    """从 `publish-local.sh` 里**切出那一组函数**真跑一遍（照 `_shell_function` 那条律：
    照抄一份进判据 = 判据从此只替旧版本作证）。"""
    text = LOCAL_SCRIPT.read_text(encoding="utf-8")
    lines = text.splitlines()

    def cut(name: str) -> str:
        start = next((i for i, ln in enumerate(lines) if ln.startswith(f"{name}() {{")), None)
        assert start is not None, f"publish-local.sh 里没有 {name}()：判据的口径要跟着改"
        body = [lines[start]]
        for ln in lines[start + 1:]:
            body.append(ln)
            if ln == "}":
                return "\n".join(body)
        raise AssertionError(f"{name}() 没有收口的花括号")

    helpers = ("arch_from_macho", "_pick_zip_python", "_zip_list_entries", "_zip_entry_head", "check_zip_arch")
    for fn in helpers:
        assert fn in text, f"publish-local.sh 里没有 {fn}()：判据的口径要跟着改"

    harness = tmp_path / "harness.sh"
    _write_lf(harness, "set -u\n" + "\n".join(cut(fn) for fn in helpers) + "\n"
                       'check_zip_arch "$1" "$2" "$3"\n')
    return subprocess.run([_bash_or_skip(), str(harness), str(zip_path), want, backend],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_the_arch_assertion_judges_macho_not_the_file_name(tmp_path: Path) -> None:
    """包名写着 arm64 而里面装着 x64 后端 —— 这一发必须红，且红话点名到那一件东西。"""
    bad = tmp_path / "NovelAI-1.2.1-mac-arm64.zip"
    _fake_mac_zip(bad, main_arch="arm64", backend_arch="x64")
    r = _run_check_zip_arch(tmp_path, bad, "arm64", "novelai-backend")
    assert "novelai-backend" in r.stdout, f"后端架构不对却没念出来：{r.stdout!r}"
    assert "→ x64" in r.stdout, r.stdout
    assert "Frameworks" not in r.stdout, "helper 被算进射程了（那里归 electron 的 prebuild 管）"

    good = tmp_path / "NovelAI-1.2.1-mac-arm64-ok.zip"
    _fake_mac_zip(good, main_arch="arm64", backend_arch="arm64")
    clean = _run_check_zip_arch(tmp_path, good, "arm64", "novelai-backend")
    assert clean.stdout.strip() == "", f"两个 Mach-O 都是 arm64，却被判了违规：{clean.stdout!r}"

    both = tmp_path / "NovelAI-1.2.1-mac-universal.zip"
    _fake_mac_zip(both, main_arch="fat", backend_arch="fat")
    uni = _run_check_zip_arch(tmp_path, both, "arm64", "novelai-backend")
    assert uni.stdout.strip() == "", "universal（fat）包里两个架构都在，不该算错：\n" + uni.stdout

    hollow = tmp_path / "NovelAI-1.2.1-mac-arm64-hollow.zip"
    _fake_mac_zip(hollow, main_arch="arm64", backend_arch=None)
    empty = _run_check_zip_arch(tmp_path, hollow, "arm64", "novelai-backend")
    assert "包里没有" in empty.stdout, f"后端根本没进包，却一句话都没念：{empty.stdout!r}"


def test_the_local_publisher_ships_the_judged_listing_not_a_glob() -> None:
    """本机通路交出去的文件名单必须来自 `ARTIFACTS.txt`（调现成的收集脚本），不是 glob 目录。"""
    text = LOCAL_SCRIPT.read_text(encoding="utf-8")
    assert "ci-collect-artifacts.sh" in text, \
        "本机通路自己搬文件 ⇒ 清单就有了第二个产地（而旧产地的注释明写 clean_build 不清产物目录）"
    for glob_shape in ('cp "$pkg_dir/$out_dir"/', "cp -r " + '"$pkg_dir/$out_dir"', "dist-electron/*"):
        assert glob_shape not in text, f"本机通路里出现了按目录倒东西的写法：{glob_shape}"


def test_a_stray_flag_on_the_publisher_is_refused_before_anything_heavy() -> None:
    """一条会往外发的命令，认不出的参数必须**立刻**红——不许"忽略它继续打包"。"""
    if not LOCAL_SCRIPT.exists():
        raise AssertionError("scripts/publish-local.sh 不在了")
    r = subprocess.run([_bash_or_skip(), str(LOCAL_SCRIPT), "--push-instead"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 2, f"多打一个 flag 被咽下了（退出码 {r.returncode}）⇒ 它会带着错参数往下走\n{r.stdout}"
    assert "不认识的参数" in r.stdout, r.stdout
    assert "打包" not in r.stdout, f"红之前已经开始干活了（参数解析必须排在最前）：\n{r.stdout}"


def test_a_value_needs_an_equals_sign_or_the_merged_index_is_silently_dropped(tmp_path: Path) -> None:
    """两种传参形状各跑一次 `ci-r2-publish.mjs`：空格形式**根本没用到合并结果**。

    这不是推演。夹具：`dl/` 下两份内容不同的 `latest-mac.yml`（就是两台 mac runner 各交一份的
    形状）+ 一份合并好的 `merged/latest-mac.yml`。
    """
    tree = tmp_path
    for job, url in (("j1", "NovelAI-1.2.1-mac-arm64.zip"), ("j2", "NovelAI-1.2.1-mac-x64.zip")):
        d = tree / "dl" / job
        d.mkdir(parents=True)
        (d / "latest-mac.yml").write_text(
            f"version: 1.2.1\nfiles:\n  - url: {url}\n    sha512: a\n    size: 1\n", encoding="utf-8")
    merged = tree / "merged" / "latest-mac.yml"
    merged.parent.mkdir()
    merged.write_text("version: 1.2.1\nfiles:\n"
                      "  - url: NovelAI-1.2.1-mac-arm64.zip\n    sha512: a\n    size: 1\n"
                      "  - url: NovelAI-1.2.1-mac-x64.zip\n    sha512: b\n    size: 1\n", encoding="utf-8")
    pkg = tree / "frontend-electron"
    pkg.mkdir()
    (pkg / "package.json").write_text(json.dumps(
        {"version": "1.2.1", "build": {"publish": FEED}}), encoding="utf-8")
    # 脚本按 import.meta.url 找 PROJECT_ROOT：必须把它连同索引模块搬进假树，
    # 否则它读的是本仓的 package.json 版本，夹具会跟着版本号升一次红一次。
    scripts = tree / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    for script in (PUBLISH_SCRIPT, UPDATE_INDEX_MODULE):
        _write_lf(scripts / script.name, script.read_text(encoding="utf-8"))

    def run(*extra: str) -> str:
        r = subprocess.run(["node", str(scripts / PUBLISH_SCRIPT.name), *extra],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(tree), timeout=120)
        return r.stdout + r.stderr

    spaced = run("--dl=dl", "--merged-mac", str(merged), "--out=out", "--tag=v1.2.1")
    assert "有 2 份而内容不一致" in spaced, \
        f"空格形式的 --merged-mac 本该让脚本以为没给合并结果：\n{spaced}"

    equaled = run("--dl=dl", f"--merged-mac={merged}", "--out=out", "--tag=v1.2.1")
    assert "有 2 份而内容不一致" not in equaled, \
        f"等号形式却还红在那一句 ⇒ 合并结果仍然没被用上：\n{equaled}"
    # 下一道门（索引点名的包不在夹具里）——到这儿才算真的用上了那份合并结果
    assert "必须交出去的文件" in equaled, \
        "过了合并那道门之后应当红在下一道（夹具里确实没有包）：\n" + equaled


def test_every_value_handed_to_the_publisher_uses_the_equals_form() -> None:
    """两支调用 `ci-r2-publish.mjs` 的通路（本机与 CI）都必须用等号形式传值。

    钉这一条而不是钉"脚本能跑"：`opt()` 读不到值时**回落默认值**，`--dl dl` 恰好撞对，
    于是那一格看起来完全正常，只有 `--merged-mac` 露馅——正是最坏的那种错（一半对一半错）。
    """
    for src, label in ((LOCAL_SCRIPT, "scripts/publish-local.sh"),
                       (DESKTOP_WORKFLOW, ".github/workflows/release.yml")):
        text = src.read_text(encoding="utf-8")
        for ln in text.splitlines():
            if "--dl" not in ln or ln.strip().startswith("#"):
                continue
            for needle in ("--dl ", "--out ", "--tag ", "--merged-mac "):
                assert needle not in ln, f"{label} 里用空格给 mjs 传值（{needle}…）：那一格会被读成没给\n{ln}"


def test_the_ci_delivery_publishes_both_r2_and_github_release() -> None:
    """2026-12-18：tag 触发的交付同时写 R2 与当前仓库 GitHub Release（对齐 Voxril）。

    旧门 `vars.CI_R2_WRITER == 'on'` 让 action 全绿而 `交付` 整格 skipped ——
    构建结果上了 artifact 就没人接，既没有新 R2 产物也没有新 GitHub Release。
    现在 tag 触发默认执行交付，R2 与 GitHub Release 交同一份 `out/assets/*`，
    并用 `contents: write` + 默认 GITHUB_TOKEN（不需要 PAT）。
    """
    text = DESKTOP_WORKFLOW.read_text(encoding="utf-8")
    delivery = "\n".join(_workflow_job_block("delivery"))
    assert "if: vars.CI_R2_WRITER == 'on'" not in text, \
        "旧的 CI_R2_WRITER 门又回来了：action 会全绿而交付被 skipped"
    assert "contents: write" in delivery, \
        "交付 job 没有 contents: write：softprops/action-gh-release 建 Release 会 403"
    assert "softprops/action-gh-release@v2" in delivery, \
        "交付那一格没有发布 GitHub Release 的步骤"
    assert "files: out/assets/*" in delivery, \
        "GitHub Release 上传的不是 ci-r2-publish.mjs 整理好的同一批资产"
    assert "generate_release_notes: true" in delivery, "GitHub Release 没有生成更新说明"
    assert "fail_on_unmatched_files: true" in delivery, \
        "GitHub Release 空资产也会静默成功：那一发看起来发了、实际没有安装包"
    assert "if: startsWith(github.ref, 'refs/tags/v')" in delivery, \
        "GitHub Release 步骤没有绑在 tag 上：workflow_dispatch 也会对外建 Release"
    assert "ci-r2-publish.mjs" in delivery, "R2 那一路被 GitHub Release 顶掉了"
    assert "publish-local.sh" in text, "yml 里没指路本机兜底通路"


def test_the_anonymous_readback_probes_the_indexes_this_run_actually_shipped() -> None:
    """探针名单的产地是"这一发交了的索引"，不是写死的 `latest.yml`。

    本机只出 mac 一族 ⇒ 盘上没有 `latest.yml`；按旧写法那一格被 `continue` 跳过，
    于是"桌面端读得到更新数据吗"这个本案唯一要保的问题，一次匿名读数都没有。
    """
    text = PUBLISH_SCRIPT.read_text(encoding="utf-8")
    assert "['manifest.json', 'latest.yml']" not in text, \
        "探针名单写死回四平台时代的形状了：mac-only 那一发将没有任何索引被匿名回读"
    assert "indices.map((item) => item.name)" in text, "探针名单不再从真交出去的索引取（第二个家）"
