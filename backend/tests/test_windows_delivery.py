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
"""

import re
import subprocess
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release_gate.py"
BUILD_SCRIPT = ROOT / "scripts" / "build-electron.sh"
WINDOWS_WORKFLOW = ROOT / ".github" / "workflows" / "build-windows.yml"
MIRROR_SCRIPT = ROOT / "scripts" / "mirror_to_github.sh"

# 与上面 import 的是同一份门禁模块（本仓已有先例：test_outline_view.py 就从
# tests.test_asset_unreadable import 判据本体）——判据只有一个产地，这里不重新 load 一遍。
from tests.test_release_gate import _gate_checks_table, _isolate_ledger, gate  # noqa: E402


def _tracked_shell_files(repo: Path = ROOT) -> List[str]:
    out = subprocess.run(["git", "ls-files", "-z", "--", "*.sh"], cwd=str(repo),
                         capture_output=True)
    return sorted(n.decode() for n in out.stdout.split(b"\0") if n.strip())


def _bash(script: Path) -> subprocess.CompletedProcess:
    """跑一段 bash 并把输出按 utf-8 取回来。

    ⚠️ 这里必须显式 `errors="replace"`：被吞进变量名的那一串是残缺的 UTF-8，
    bash 报错时会把那半个字节直接写进 stderr，默认严格解码会炸在解码上而不是炸在断言上
    （实测：`UnicodeDecodeError: 0xef` ——看似的工具问题，其实正是被测的那个 bug 的形状）。
    """
    return subprocess.run(["bash", str(script)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name(tmp_path: Path) -> None:
    """① 的**行为**判据：不是我以为，是这台机器上的 bash 真这么干。

    没有这一格，另外两条都只是"读代码读出来的说法"——而这一族 bug 的症状恰恰是
    "脚本照常跑完、只有一格念出空白"，肉眼永远不会把它当成 bug。
    """
    script = tmp_path / "p.sh"
    script.write_text('set -euo pipefail\nname="AINovel"\necho "[$name（tail）]"\n',
                      encoding="utf-8")
    with_error = _bash(script)
    assert with_error.returncode != 0 and "unbound variable" in with_error.stderr, (
        "这台 bash 不再吞变量名了：本组判据的前提要重测"
    )

    script.write_text('set -euo pipefail\nname="AINovel"\necho "[${name}（tail）]"\n',
                      encoding="utf-8")
    fixed = _bash(script)
    assert fixed.returncode == 0 and fixed.stdout.strip() == "[AINovel（tail）]", fixed.stdout

    # 没开 `set -u` 时（本仓的打包脚本就是这种）同一个错误**不报错，只念空**
    quiet = tmp_path / "q.sh"
    quiet.write_text('name="AINovel"\necho "产物目录: $name（本次）"\n', encoding="utf-8")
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


def _win32_readings(monkeypatch) -> Dict[str, str]:
    """在 mac 上把这台机器**冒充**成 win32，读那三个产地的输出。

    这是本口唯一能验 Windows 行为的手段——它验的不是"Windows 上真的能跑"，
    而是"分支确实换了一套值"，而那正是原来会静默走错的那一格。
    """
    monkeypatch.setattr(gate.sys, "platform", "win32")
    return {
        "venv": str(gate.venv_python()),
        "npx": " ".join(gate.tool_command("npx")),
        "pnpm": " ".join(gate.tool_command("pnpm")),
    }


def test_the_venv_and_tool_names_switch_on_the_platform_not_on_a_mac_default(monkeypatch) -> None:
    """③：三处硬编码里 python 侧的两处（venv 落点、`.cmd` 垫片）在 win32 上必须换值。

    ⚠️ 断言按**形状**（父目录名 + 文件名）而不是整条字符串：本仓的判据不许反过来犯它抓的错——
    把 mac 的分隔符写死进断言，就等于在 Windows 上必挂的那一行上加一道"只能在一台机器上验"。
    """
    mac = {"venv": gate.venv_python(), "npx": gate.tool_command("npx")[0]}
    assert mac["venv"].parent.name == "bin" and mac["venv"].name == "python", mac["venv"]
    assert mac["npx"] == "npx", mac["npx"]

    win = _win32_readings(monkeypatch)
    venv = Path(win["venv"])
    assert venv.parent.name == "Scripts", venv
    assert venv.name == "python.exe", venv
    assert venv.parent.parent.name == ".venv", venv
    assert win["npx"] == "npx.cmd" and win["pnpm"] == "pnpm.cmd", win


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
    assert WINDOWS_WORKFLOW.is_file(), "Windows 交付通路没有落进任何会执行它的地方 = 没有那条通路"
    text = WINDOWS_WORKFLOW.read_text(encoding="utf-8")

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
    """CI 的装依赖清单必须由**门禁将要构建的那些目录**倒推，不许照印象写。

    实测形状（v6.2 下半口，本条就是为它写的）：yml 只 `pnpm install` 了桌面端，
    而门禁的检查表里有**两条** `pnpm run build`——桌面端与官网各一条。
    `build-electron.sh` 第一件事就是门禁 ⇒ runner 会在"官网产物构建"那一步撞
    `node_modules` 不存在 ⇒ 门禁红 ⇒ **一个安装包都不产出**，而红的原因是 CI 少一行安装。
    这条判据不写死目录名：它从 `gate_test_suites` 的表里读出"要在哪些前端目录跑命令"，
    再问 yml 装没装那些目录——**表加了目录而 yml 没跟着装，这里就红**。
    """
    rows = _gate_checks_table()
    wanted = {
        str(getattr(gate, cwd_name).relative_to(ROOT))
        for _name, _cmd, cwd_name in rows
        if cwd_name in ("FRONTEND", "FRONTEND_WEB")
    }
    assert wanted, f"门禁表里一条前端构建都没有，判据的射程就空了：{[r[2] for r in rows]}"
    lines = [ln.strip() for ln in WINDOWS_WORKFLOW.read_text(encoding="utf-8").splitlines()]
    for d in sorted(wanted):
        at = [i for i, ln in enumerate(lines) if ln == f"working-directory: {d}"]
        assert at, f"CI 里没有一步在 {d} 里跑：门禁要构建它，runner 上它就没有 node_modules"
        # 那一格的下一条 run 必须是**按锁装**（`uv sync --locked` 同一条律：不许现场解析）
        following = " ".join(lines[at[0]: at[0] + 3])
        assert "install" in following and "--frozen-lockfile" in following, (
            f"{d} 装依赖的写法不照锁：{following}"
        )


def test_the_release_step_only_fires_on_a_tag_and_says_it_is_unsigned() -> None:
    """Release 那一步的四个形状，缺一个就变成一句对外谎话。

    · **只在 tag 上跑**：`workflow_dispatch` 是"我要看看通路红不红"，
      让每次手动点击都挂出一个带版本号的 release，等于把验证说成发布；
    · **必须给 `contents: write`**：默认 GITHUB_TOKEN 只读 ⇒ 那一步只会 403，
      而 403 前面每一步都是绿的，看起来像"打包成功、发布失败"；
    · **正文必须有那句未签名**：runner 上没有代码签名证书，产物必然撞 SmartScreen；
      不写，release 页面本身就是"下载即可用"那句假话（与 mac 侧 `spctl -a` 判死同一条债）；
    · **版本号不许在这里有第二个产地**：标题里的号必须来自 tag 名（`github.ref_name`），
      而不是 yml 里手打一个 `1.0.0`——那样"release 说的版本"与"产物名的版本"可以各说各话。
    """
    text = WINDOWS_WORKFLOW.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines()]
    assert "permissions:" in text and "contents: write" in text, "建 release 的那一步权限不够"

    release_at = next(i for i, ln in enumerate(lines) if ln.startswith("- name: 建 Release"))
    gate_at = next(i for i, ln in enumerate(lines) if ln.startswith("- name: 收产物"))
    block = lines[release_at: release_at + 30]
    assert gate_at < release_at, "Release 排在收产物之前：那次上传的东西还没被证明存在"

    cond = next((ln for ln in block if ln.startswith("if:")), "")
    assert "github.event_name == 'push'" in cond and "refs/tags/v" in cond, (
        f"建 Release 没有只绑在 tag 上：{cond}"
    )
    joined = "\n".join(block)
    assert "未签名" in joined, "release 正文里没有那句未签名（SmartScreen 一定会拦）"
    assert "github.ref_name" in joined and "$TAG" in joined, "tag 名没有产地，只能靠手打"
    assert "gh release create" in joined and "artifacts/" in joined, "产物没挂到 release 上"
    assert "git log -1" in joined, (
        "正文没把那颗 commit 的说明贴进去：单 commit 镜像的 release 若说不出源仓出处，"
        "就又是一次'产物对应哪个 commit 没人知道'"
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


def test_the_artifact_step_reconciles_the_count_against_the_declared_targets() -> None:
    """收产物那一步必须按 `win.target` **声明的数量**对账，不是"有一个 .exe 就算过"。

    起因：`build.win.target = ["nsis", "portable"]` 两个目标，而 `build.artifactName` 是
    **全局**一个模板（`AINovelEditor-${version}-${arch}.${ext}`）——两个目标有可能落到同一个文件名上，
    后写的那个把前一个覆盖掉。本机是 mac，**产不出这两个文件**，所以这条不可能今天用实验证伪；
    但"不可知"不等于可以放过：把它换成 runner 上的一次可观察对账（少一个就红，红话把怀疑的形状念出来）。
    与 P 组那条同族：报告的射程必须与配置声明的 target 对账（`dmg` 在 target 里躺了 11 个月那次）。
    """
    import json

    cfg = json.loads((ROOT / "frontend-electron" / "package.json").read_text(encoding="utf-8"))
    targets = cfg["build"]["win"]["target"]
    assert len(targets) > 1, (
        "这条判据的射程建立在'声明了多个 win.target'上；改成只剩一个目标时，"
        "请把这条一起改掉（而不是让它恒绿）"
    )
    text = WINDOWS_WORKFLOW.read_text(encoding="utf-8")
    assert "build.win.target.length" in text, "声明的数量没有产地：yml 里没读 package.json"
    assert "found=$((found + 1))" in text, "found 是个开关而不是计数 ⇒ 数量对不上也照绿"
    assert '"$found" != "$declared"' in text, "算了两个数却没比"
    block = text[text.index("- name: 收产物"): text.index("- uses: actions/upload-artifact")]
    assert "exit 1" in block[block.index('"$found" != "$declared"'):], "对不上不红 = 白对"
    assert "覆盖" in block, "红话没把最可能的形状念出来，下一个人还得从头猜"


def test_every_bash_step_in_the_workflow_parses_as_bash(tmp_path: Path) -> None:
    """yml 里 `run:` 那段是真 bash（步骤上写着 `shell: bash`），所以它必须过 `bash -n`。

    为什么这一格值得在本机验：这是**唯一一处** yml 里的东西能在本机执行的判据——
    Windows runner 我看不到、日志我读不到，而 `run:` 的正文与本仓那些 `.sh` 是同一类文件。
    少一个引号、heredoc 没收口，症状不会是"CI 把语法错念给我听"，而是那一步红在别处
    （而红在别处的第一步，人第一反应都是代码坏了）。
    ⚠️ 切不出任何一段**不算通过**：那说明这个切法本身坏了（改成 `run: >-` 之类就静默清空射程）。
    """
    blocks = _run_blocks(WINDOWS_WORKFLOW.read_text(encoding="utf-8"))
    assert len(blocks) == 2, f"这个文件里该有两段 inline bash，读出 {len(blocks)} 段：{blocks}"

    for n, script in enumerate(blocks, 1):
        probe = tmp_path / f"probe{n}.sh"
        probe.write_text(script, encoding="utf-8")
        proc = subprocess.run(["bash", "-n", str(probe)], capture_output=True, text=True)
        assert proc.returncode == 0, (
            f"CI 里第 {n} 段 inline bash 语法不过：{proc.stderr.strip()}\n"
            f"---- 那段 ----\n{script}"
        )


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
    (tree / ".gitignore").write_text(".secrets.toml\n", encoding="utf-8")
    (tree / "app" / ".secrets.toml").write_text("SECRET_KEY = 'x'\n", encoding="utf-8")
    (tree / "app" / "main.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
    subprocess.run(["git", "add", "-f", "."], cwd=tree, check=True)

    hits = gate.tracked_but_ignored_paths(tree)
    assert [p for p, _ in hits] == ["app/.secrets.toml"], hits
    assert gate.is_credential_shaped("app/.secrets.toml")

    # 而"摘出跟踪"这一格在镜像里必须是**真的没进清单**（`--exclude-standard` 会把它挡掉）
    subprocess.run(["git", "rm", "--cached", "-q", "app/.secrets.toml"], cwd=tree, check=True)
    staged = subprocess.run(["git", "ls-files"], cwd=tree, capture_output=True, text=True)
    assert ".secrets.toml" not in staged.stdout
    assert gate.tracked_but_ignored_paths(tree) == []

    # ⚠️ 空树不许被读成通过：`tracked_ignore_gaps` 在"没有 git 仓"与"很干净"两种情况下都返回 []
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=empty, check=True)
    assert gate.tracked_ignore_gaps(empty) == [], "判据本身分不清这两种，脚本才必须先看条数"
    listing = subprocess.run(["git", "-C", str(empty), "ls-files"],
                             capture_output=True, text=True)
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
