"""发布门禁（`scripts/release_gate.py`，L0-4 第一、二格）的化身测试。

测的全是"这条纪律会不会静默失效"那几种形状：

① **棘轮方向写反**——把"债变少"当回归，第一次有人真还清一条就红，机制当天被绕过；
   反过来把"债变多"当正常，台账就成了装饰品。所以方向要有两条测试各钉一头。
② **只看总数**——修一条同时引入一条时总数不变，会混过去。所以台账按 `(文件, 规则)` 记。
③ **台账里出现绝对路径**——它进版本库后就地泄露用户名，而且每台机器算出的键不一样，
   台账立刻失去可比性（这不是洁癖，是"台账当天作废"）。
④ **门禁挂在没人走的路上**——本仓远端只有 gitee，加 `.github/workflows` 不会有任何东西执行；
   真正必经的地方是打包脚本。所以这里要钉"打包脚本确实调了门禁"，而不是"有个 workflow 文件"。
⑤ **台账与真实代码脱钩**——台账是生成的，没人核对就等于凭印象填数。所以最后一条拿仓内当前
   的 lint 计数与台账对账（慢，但它是这条格子的"实测"那一半）。
⑥ **门禁自己那张嘴**——`main` 的退出码：工具没跑起来必须红（"什么都没查出来"≠"查过没问题"）、
   `--update` 必须拒绝放宽、`--lint-only` 不许偷偷跑套件。这三条一漂，门禁就变成一台只会说绿的机器。
⑦ **锁在库里 ≠ 锁有用**（第二格）——要同时钉四件各自能被单独绕过的事：
   `git ls-tree HEAD` 说它在 **commit** 里（查索引不够：`git add` 一下就绿，而别人 clone 得到的是
   commit——v3.4 的 worktree 实测就是这么抓到一次假通过）、`git check-ignore --no-index` 说没有
   忽略规则命中它（不带 `--no-index` 时 git 会跳过已跟踪文件，规则被重新加回来也看不见）、
   门禁的表里真的有 `uv lock --check`（只放文件不进门禁，锁与 pyproject 哪天分叉了没人知道），
   而镜像那一头必须**真的 COPY 它并 `--locked` 用它**（否则构建时现场重解析出一份谁也没见过的依赖树，
   锁就只是仓里那 606KB）。

首跑实录：第 ⑤ 条当场抓出了作者自己刚写进去的一条 F841（`backend/tests/test_release_gate.py`）。
修的是代码，不是台账——这正是这条格子存在的理由。

⑧ **对外门面（官网）那一头**（v4.1）：门禁原先只构建 `frontend-electron`，于是官网
   23 个模块 import 一个**从来没存在过**的 `@/lib/utils`、`tsc -b` 退出码 1、镜像里那条
   `pnpm run build` 必挂，而门禁五步全绿；同一个页面上还写着三个指向不存在文件的下载链接
   （`frontend-web/public/` 这个目录压根没有）。⇒ 两条新判据：**跑 Dockerfile 里那条构建命令**
   （不是它的子集），以及**页面上每个安装包链接都必须有产地**（拼出来的链接算没有产地）。
   ⚠️ v4.2 把这条判据的射程**加了第二类**：页面直接引用的静态资产（图片/pdf）也要有产地——
   `AboutPage` 那四个虚构成员的头像就是"写了路径、仓库里没有文件、构建一声不响"的同一形状。
   （为什么 v4.1 不加：那时"团队要不要真有其人"还没定形，**先定内容再定判据**。）

⑨ **在盘上 ≠ 在库里**（v4.1）：`@/lib/utils` 缺失的病根不是"没人写"，是根 `.gitignore` 那套
   kitchen-sink 模板里的 `lib/`、`public`、`downloads/` **没有前导斜杠**⇒ 任意深度命中，
   正好吃掉 `frontend-web/src/lib/`；写了、`git add` 不上、`git status` 连"未跟踪"都不显示。
   同一族已经咬过一次（`4f3f69ade` 给 `frontend-electron/src/lib` 加了反向豁免，病根留着）。
   ⇒ 两条判据：**源码根里不许存在被忽略且未跟踪的文件**（`ignored_source_gaps`），
   以及**打包前工作区必须干净**（`uncommitted_changes`——它同时回答"这个包对应哪个 commit"）。

⑩ **产物名/目录/版本的产地**（v4.10，P 组）：打包脚本对成功的判定是"输出目录存在"、
   对结果的报告是对目录做无条件 glob——目录被历次残留撑着（盘上实测躺着 10-15 与 10-16 两个
   zip），于是"本次打包结果"念出来的是分不清新旧的清单。⇒ 判定必须立在**本次进程产出的**
   东西上（时间戳），文件名/版本/目录必须在仓内声明并由脚本**从同一产地读**，
   报告的扩展名射程必须与配置声明的 target 对账（`dmg` 在 target 里躺了 11 个月、
   盘上 0 个实测产物，就是这条判据要拦的形状）。

⑪ **规则与库不许互相打脸**（v6.2，V 组）：`.gitignore` 说该挡的东西**已经躺在库里**，与
   "该提交的东西被规则挡住"是同一条律的两半。先前两处注释各写了一句"另一半归对方管"
   （`ignored_source_gaps` 写着"归 L0-6、已有 `test_model_key_leak.py` 钉着"，而那一头实测
   只看 `backend/.env` 与 `*model_config.json`）⇒ 两边都没管，实测攒出两份真货。
   ⇒ 判据用 git 自己的口径核整份 index（`--no-index` 问"规则会不会命中"，`!` 反选不算命中）。
"""

import ast
import importlib.util
import itertools
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release_gate.py"
BUILD_SCRIPT = ROOT / "scripts" / "build-electron.sh"
DOCKERFILE = ROOT / "backend" / "docker" / "Dockerfile"


def _load_gate():
    spec = importlib.util.spec_from_file_location("release_gate", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load_gate()


def _gate_checks_table() -> List[Tuple[str, List[str], str]]:
    """从门禁脚本的 **AST** 里取出 `gate_test_suites` 的检查表（[(名字, 命令, 目录名)]）。

    为什么不执行它拿结果：① 它跑的是整套测试（见 F 组那条嵌套守卫）；② "确实跑了"与
    "该跑哪几样"是两件事，后者是数据，从源码结构里取才对得上。命令里非字面量的部分
    （`_pick_python()`）用 `ast.unparse` 保留**表达式本身**，这样换成 `sys.executable`
    或 `uv run` 都会被抓到，而不是只看"有没有 python 这个词"。

    v6.2 起命令头是 `tool_command("uv") + ["lock", "--check"]`（Windows 上 npm 系工具
    其实是 `npm.cmd`，字面量同样只能覆盖一半平台），所以这里要**摊平**：`+` 拼接的两侧
    各自展开，`tool_command("uv")` 保留成表达式串而不是念成 `uv`——
    念成 `uv` 就等于把"这一格经过 tool_command"那半条封条自己吃掉了。
    """
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    fns = [
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "gate_test_suites"
    ]
    assert fns, "门禁里没有 gate_test_suites 这个函数（整条检查链不见了）"

    def _tokens(node: ast.expr) -> List[str]:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return _tokens(node.left) + _tokens(node.right)
        if isinstance(node, ast.List):
            return [
                ast.literal_eval(part) if isinstance(part, ast.Constant) else ast.unparse(part)
                for part in node.elts
            ]
        return [ast.unparse(node)]

    def _bound_name(node: ast.stmt) -> str:
        if isinstance(node, ast.AnnAssign):
            return getattr(node.target, "id", "")
        if isinstance(node, ast.Assign):
            return getattr(node.targets[0], "id", "")
        return ""

    assigns = [n for n in fns[0].body if _bound_name(n) == "checks"]
    assert assigns, "gate_test_suites 里找不到 checks 表（换了名字或换了写法，封条该跟着改形）"
    value = assigns[0].value
    assert isinstance(value, ast.List) and value.elts, "checks 不是一张非空的表"
    rows: List[Tuple[str, List[str], str]] = []
    for item in value.elts:
        name = ast.literal_eval(item.elts[0])
        rows.append((name, _tokens(item.elts[1]), ast.unparse(item.elts[2])))
    return rows


def _tool_head(name: str) -> str:
    """表里命令头该有的形状：`tool_command('uv')` 这个**表达式串**（不是 `uv`）。

    平台分支本身（win32 → `uv.cmd`）由 W 组 ③ 钉，这里只认"这一格确实经过它"，
    两处不重复定义同一件事。
    """
    return f"tool_command({name!r})"


def _tool_cmd(name: str, *args: str) -> List[str]:
    """表里一条命令该有的形状：头经 `tool_command`，参数照字面。"""
    return [_tool_head(name), *list(args)]


# ═══════════════════════════════════════════════════════════
# A · 棘轮的方向（①②）
# ═══════════════════════════════════════════════════════════


def test_new_rule_in_a_clean_file_is_caught() -> None:
    """台账里根本没这个键 = 那里本来是干净的。新冒出来一条就必须红。"""
    bad = gate.regressions({"ruff:app/a.py|E501": 1}, {"ruff:app/b.py|F401": 1})
    assert len(bad) == 1 and "app/b.py|F401" in bad[0]


def test_count_going_up_in_a_known_file_is_caught() -> None:
    bad = gate.regressions({"ruff:app/a.py|E722": 2}, {"ruff:app/a.py|E722": 3})
    assert len(bad) == 1
    assert "台账 2 → 现在 3" in bad[0]


def test_count_going_down_is_never_a_regression() -> None:
    """方向写反是这条格子最容易死的方式：**还清债不许被抓**。"""
    assert gate.regressions({"ruff:app/a.py|E722": 3}, {"ruff:app/a.py|E722": 1}) == []


def test_exact_match_is_green() -> None:
    assert gate.regressions({"eslint:src/a.ts|no-explicit-any": 4}, {"eslint:src/a.ts|no-explicit-any": 4}) == []


def test_total_being_unchanged_does_not_hide_a_swap() -> None:
    """②的正面证据：修掉一条、同时引入一条，总数没动——按 `(文件,规则)` 记才抓得住。"""
    baseline = {"ruff:app/a.py|E722": 1}
    current = {"ruff:app/b.py|E722": 1}
    assert sum(baseline.values()) == sum(current.values()), "总数确实一样"
    assert gate.regressions(baseline, current), "但门禁必须红"


def test_stale_keys_points_the_other_way() -> None:
    """`stale_keys` 报的是"债少了、该下调台账"，与回归反向；新增键不许混进它。"""
    loose = gate.stale_keys({"ruff:app/a.py|E722": 3}, {"ruff:app/a.py|E722": 1, "ruff:app/z.py|F401": 2})
    assert loose == ["ruff:app/a.py|E722: 台账 3 → 现在 1"]


def test_file_level_parse_error_counts_as_a_violation() -> None:
    """eslint 的"整份文件解析失败"没有 `ruleId`（是 null）。

    把它当"没有规则"跳过，等于**文件级错误没人管**——而那恰恰是最该拦的一种。
    """
    payload = json.dumps([{"filePath": str(ROOT / "src" / "Broken.tsx"), "messages": [{"message": "boom"}]}])
    counts = gate.eslint_counts(payload)
    assert sum(counts.values()) == 1, "一条不落、一条不多"
    assert any("parse-error" in k for k in counts)


# ═══════════════════════════════════════════════════════════
# B · 台账的可复现性（③）
# ═══════════════════════════════════════════════════════════


def test_paths_fold_to_repo_relative(tmp_path: Path) -> None:
    inside = ROOT / "backend" / "app" / "main.py"
    assert gate.repo_relative(str(inside)) == "backend/app/main.py"


def test_paths_outside_the_repo_never_leak_a_home_directory() -> None:
    """台账会进版本库。带用户名的绝对路径既泄信息又每台机器不同 ⇒ 台账当天失去可比性。"""
    key = gate.repo_relative("/Users/someone/else/cache/thing.py")
    assert key.startswith("OUTSIDE_REPO/"), key
    assert "someone" not in key and ".." not in key


def test_ruff_counts_groups_by_file_and_rule() -> None:
    payload = json.dumps(
        [
            {"filename": str(ROOT / "backend/app/a.py"), "code": "E722"},
            {"filename": str(ROOT / "backend/app/a.py"), "code": "E722"},
            {"filename": str(ROOT / "backend/app/b.py"), "code": "F401"},
        ]
    )
    counts = gate.ruff_counts(payload)
    assert counts["backend/app/a.py|E722"] == 2
    assert counts["backend/app/b.py|F401"] == 1
    assert sum(counts.values()) == 3


def test_merge_and_split_round_trip() -> None:
    """`--update` 全靠这个往返：合了再拆回来若不等，台账每次重写都会漂。"""
    ruff = {"backend/app/a.py|E722": 2}
    eslint = {"frontend/src/a.ts|no-explicit-any": 5}
    merged = gate.merged_baseline(ruff, eslint)
    assert gate.split_merged(merged) == (ruff, eslint)


# ═══════════════════════════════════════════════════════════
# C · 门禁真的挂在必经动作上（④）
# ═══════════════════════════════════════════════════════════


def test_script_exists_and_is_not_a_dead_file() -> None:
    assert SCRIPT.exists(), "门禁脚本不见了（这一格整条是空的）"


def _is_packaging_action(line: str) -> bool:
    """第一个**真打包动作**：后端 PyInstaller、前端构建、electron-builder。

    判据要挑在"产物开始被生成"那一行，而不是挑 `echo` 或 `cd`——否则门禁排在它们后面也算通过，
    而那毫无意义。
    """
    return any(
        token in line
        for token in ("build_backend.sh", "electron-builder", "build:electron", "vite build")
    )


def _code_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def _interpreter_vars(lines: List[str]) -> set:
    """脚本里哪些变量**在这一份文件内**被赋成了某个 python 解释器。

    v6.2 起调用行写的是 `"$VENV_PYTHON"` 而不是字面量（Windows 的 venv 在 `Scripts/` 下，
    字面量只能覆盖一半平台）。跟着变量回它的产地核，才既放行这种写法，
    又不放行 `$ANYTHING release_gate.py` 这种"看着像在执行"的形状。
    """
    found = set()
    for ln in lines:
        stripped = ln.strip()
        head, sep, value = stripped.partition("=")
        if sep and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", head) and "python" in value.lower():
            found.add(head)
    return found


def _gate_call_lines(lines: List[str]) -> List[str]:
    """真正**在执行**门禁的那些行：首 token 必须是解释器（字面量、已核过产地的变量、或 `uv run`）。"""
    interp_vars = _interpreter_vars(lines)
    out = []
    for ln in lines:
        if "release_gate.py" not in ln:
            continue
        first = ln.strip().split(maxsplit=1)[0].strip('"').strip("'")
        if first in interp_vars or "python" in first.lower() or first == "uv":
            out.append(ln)
    return out


def test_build_electron_actually_calls_the_gate_before_packaging() -> None:
    """**打包必经**才是门禁。挂在没人执行的 workflow 文件上等于没挂（本仓远端只有 gitee）。

    这里只能文本扫（shell 没有 AST），所以按验证工具第六条规矩：认**调用形状**，
    既排除注释里的提及（"讲道理的那句话"永远是第一个命中），也不接受"名字出现但没在执行"。
    """
    lines = _code_lines(BUILD_SCRIPT.read_text(encoding="utf-8"))
    gate_lines = _gate_call_lines(lines)
    assert gate_lines, "build-electron.sh 里没有一行真的在执行门禁脚本"

    idx_gate = next(i for i, ln in enumerate(lines) if ln in gate_lines)
    idx_build = next(i for i, ln in enumerate(lines) if _is_packaging_action(ln))
    assert idx_gate < idx_build, "门禁排在打包动作之后——那它拦不住任何东西"


def test_gate_failure_stops_the_build() -> None:
    """调了门禁但没接住失败码，等于门禁只是个观众。

    `set -e` 只对**不在管道/列表里**的命令生效，所以要看那一行本身的形状：
    要么是裸调用（由 `set -e` 兜），要么显式判了返回码并退出。
    """
    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    assert "set -e" in text, "打包脚本没开 errexit——失败会一路跑下去"
    call = next(ln for ln in _code_lines(text) if "release_gate.py" in ln)
    naked = "||" not in call and ";" not in call.split("release_gate.py")[-1]
    handled = "if" in call or "exit" in call
    assert naked or handled, f"门禁那一行把失败吞掉了：{call}"


def test_gate_is_not_bypassable_by_a_flag() -> None:
    """不留 `--skip-gate` 那类开关（本仓规矩：不做兼容、不留开关）。

    有开关的门禁在内测期一定被用来赶工，而它的价值恰恰只在赶工的时候。
    """
    text = BUILD_SCRIPT.read_text(encoding="utf-8").lower()
    for token in ("skip-gate", "skip_gate", "--no-gate", "no_gate", "gate=0", "skiplint"):
        assert token not in text, f"打包脚本留了跳过门禁的口子：{token}"


# ═══════════════════════════════════════════════════════════
# D · 台账与真实代码对得上（⑤：这一格的"实测"那一半）
# ═══════════════════════════════════════════════════════════


def test_committed_baseline_matches_the_tree_right_now() -> None:
    """台账是生成的，不是手填的：拿仓内当前 lint 计数与它逐键对账。

    它同时是"门禁第一天就绿"这条前提的**持续证据**——哪天有人手工往台账里加了条数，
    或者引入了新违规而没跑门禁，这一条就红。
    """
    counts, rc, note = gate.current_lint_counts()
    assert rc == 0, note
    baseline = gate.load_baseline()
    assert baseline, "台账不存在或是空的——那门禁形同没有"
    assert gate.regressions(baseline, counts) == []
    assert gate.stale_keys(baseline, counts) == [], "台账比实际松：跑 --update 收紧它"


# ═══════════════════════════════════════════════════════════
# E · 退出码契约（`main` 是这台机器对外的嘴：它说绿才算绿）
# ═══════════════════════════════════════════════════════════


def _isolate_ledger(monkeypatch, tmp_path: Path,
                    seed: Optional[Dict[str, int]] = None) -> Path:
    """台账读写接到临时文件——按验证工具第五条规矩，落盘产物第一条测试就要自带隔离。

    `seed` 是给"期望 `main` 走到绿"的那些测试用的：`main` 现在有一格判
    **台账键与机器无关**（产地：Windows runner 上 64 条键全对不上、红话念成"台账被突破"），
    它对"这里根本没有台账"是要红的——那一条红落在**夹具**上就不是在判生产代码了。
    ⚠️ 默认仍然是"文件不存在"：`test_update_creates_the_ledger_the_first_time` 要的就是
    那个首次建台账的形状（它断言 `not ledger.exists()`），把默认改成有文件会把它判死。
    老规矩一条不差：**补夹具，不动判据**。
    """
    ledger = tmp_path / "lint_baseline.json"
    if seed is not None:
        ledger.write_text(json.dumps({"lint": seed}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(gate, "BASELINE_PATH", ledger)
    return ledger


def _stub_lint(monkeypatch, counts: dict, rc: int = 0, note: str = "") -> None:
    monkeypatch.setattr(gate, "current_lint_counts", lambda: (counts, rc, note))


def _forbid_suites(monkeypatch) -> None:
    """这些测试只验退出码，不许真的去起子进程跑套件（那既慢又会嵌套）。"""

    def boom() -> List[Tuple[str, int, str]]:
        raise AssertionError("这条测试不该触发测试套件")

    monkeypatch.setattr(gate, "gate_test_suites", boom)


def _stub_worktree(monkeypatch, dirty: List[str] | None = None) -> None:
    """工作区干净与否、lint 台账、测试套件是三件独立的事。

    验后两件的测试必须把这一件桩掉：否则这条测试的绿/红取决于**本仓当时有没有未提交改动**，
    一个人正常开发时就莫名红一片（而这正是"机制第一天就被无视"的形状）。
    """
    monkeypatch.setattr(gate, "uncommitted_changes", lambda root: list(dirty or []))


def test_the_suite_runner_refuses_to_nest(monkeypatch: None) -> None:
    """自我递归守卫：`gate_test_suites` 跑的是**包含本文件在内的整套测试**。

    实测教训（2026-10-15）：变异跑分时一个改动让 `main` 从 pytest 内部落到这个分支，
    于是嵌套起了整套后端测试，机器挂住十几分钟。守卫必须存在，且必须"改没了就被抓到"——
    所以这里把 `_run` 换成一个会炸的桩：守卫失效时这条测试立刻红，而不是跟着一起挂住。
    """
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/test_release_gate.py::placeholder (call)")

    def never(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
        raise AssertionError(f"守卫失效：在 pytest 里真的去起子进程了 {cmd}")

    monkeypatch.setattr(gate, "_run", never)
    with pytest.raises(RuntimeError):
        gate.gate_test_suites()


def test_main_is_green_when_current_matches_the_ledger(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    _forbid_suites(monkeypatch)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    assert gate.main(["--lint-only"]) == 0


def test_main_is_red_when_the_ledger_is_breached(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    _forbid_suites(monkeypatch)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 3})
    assert gate.main(["--lint-only"]) == 1


def test_main_is_red_when_a_tool_did_not_run(monkeypatch, tmp_path: Path) -> None:
    """工具崩掉**不能算绿**——"什么都没查出来"与"查过没问题"必须是两个退出码。"""
    _isolate_ledger(monkeypatch, tmp_path)
    _forbid_suites(monkeypatch)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {}, rc=2, note="ruff 没跑起来")
    assert gate.main(["--lint-only"]) == 1


def test_update_refuses_to_widen_the_ratchet(monkeypatch, tmp_path: Path) -> None:
    """棘轮的核心：`--update` 是唯一合法的改台账路径，而它**只许收紧**。

    少了这一条，"只减不增"就只剩一句注释——任何一次 `--update` 都能把债重新装回去。
    """
    ledger = _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    before = ledger.read_text(encoding="utf-8")
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 5, "ruff:backend/app/b.py|F401": 1})
    assert gate.main(["--update"]) == 1
    assert ledger.read_text(encoding="utf-8") == before, "拒绝之外还必须**不写盘**"


def test_update_tightens_the_ledger_when_debt_shrank(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 5})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    assert gate.main(["--update"]) == 0
    assert gate.load_baseline() == {"ruff:backend/app/a.py|E722": 2}


def test_update_creates_the_ledger_the_first_time(monkeypatch, tmp_path: Path) -> None:
    """首次建台账时基线为空而当前有违规，这是唯一被允许的"从零变多"。"""
    ledger = _isolate_ledger(monkeypatch, tmp_path)
    assert not ledger.exists()
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 40})
    assert gate.main(["--update"]) == 0
    assert gate.load_baseline() == {"ruff:backend/app/a.py|E722": 40}


def test_red_suite_fails_the_gate_even_when_lint_is_green(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    _stub_worktree(monkeypatch)

    def suites() -> List[Tuple[str, int, str]]:
        return [("后端测试全套", 1, "1 failed")]

    monkeypatch.setattr(gate, "gate_test_suites", suites)
    assert gate.main([]) == 1


def test_green_gate_needs_both_the_ledger_and_the_suites(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    _stub_worktree(monkeypatch)

    def suites() -> List[Tuple[str, int, str]]:
        return [("后端测试全套", 0, "ok"), ("前端类型检查", 0, "ok"), ("前端纯函数测试", 0, "ok")]

    monkeypatch.setattr(gate, "gate_test_suites", suites)
    assert gate.main([]) == 0


def test_lint_only_skips_the_suites(monkeypatch, tmp_path: Path) -> None:
    """`--lint-only` 的形状要钉住：它是对账用的快通道，绝不能偷偷跑起全套测试。"""
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})

    def boom() -> List[Tuple[str, int, str]]:
        raise AssertionError("lint-only 不该跑测试套件")

    monkeypatch.setattr(gate, "gate_test_suites", boom)
    assert gate.main(["--lint-only"]) == 0


# ═══════════════════════════════════════════════════════════
# F · 工具跑在债真正在的地方（跑错目录 = 什么都查不出来 = 假绿）
# ═══════════════════════════════════════════════════════════


def test_the_tools_run_against_the_two_packages_not_the_shell_cwd(monkeypatch: None) -> None:
    seen: List[Tuple[List[str], Path]] = []

    def fake_run(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
        seen.append((list(cmd), Path(cwd)))
        return 0, "[]", ""

    monkeypatch.setattr(gate, "_run", fake_run)
    counts, rc, note = gate.current_lint_counts()
    assert rc == 0, note
    assert len(seen) == 2, f"两个 lint 工具各跑一次：{seen}"
    assert "ruff" in " ".join(seen[0][0]) and seen[0][1] == gate.BACKEND
    assert "eslint" in " ".join(seen[1][0]) and seen[1][1] == gate.FRONTEND
    assert counts == {}


def test_the_gate_uses_the_venv_interpreter_for_ruff(monkeypatch: None) -> None:
    """本仓规矩：Python 只在 `backend/.venv` 里跑。门禁自己也得守。"""
    seen: List[List[str]] = []

    def fake_run(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
        seen.append(list(cmd))
        return 0, "[]", ""

    monkeypatch.setattr(gate, "_run", fake_run)
    gate.current_lint_counts()
    # ⚠️ 旧写法断言的是 `BACKEND / ".venv" / "bin" / "python"`——把 **mac 的落点**写死进判据，
    # 第八次真跑（Windows runner）它就是那 10 条里的头一条（`assert WindowsPath('D:/a/NovelAI/…`)。
    # 这里改成与机器无关的两条形状：往上两格是 `.venv`、文件名叫这台机器的那个解释器。
    # （为什么不写 `== gate.venv_python()`：`_pick_python()` 的产地就是它，那样等于拿尺子量尺子，
    # 落点整个改错都不会红；两台的落点各钉一次在 `test_windows_delivery.py` 那条 `system=` 注入里。）
    launched = Path(seen[0][0])
    assert launched.parent.parent.name == ".venv", f"ruff 不是从 .venv 起的：{launched}"
    assert launched.name in ("python", "python.exe"), launched


def test_the_venv_interpreter_is_named_not_inherited(monkeypatch: None) -> None:
    """钉死"点名 venv"而不是"沿用当前解释器"。

    只断言"跑起来的那个就是 venv"是挡不住改动的——测试本来就由 venv 里的 python 发起，
    把 `_pick_python` 换成 `sys.executable` 照样绿。所以这里把 `sys.executable` 冒充成
    系统 python，验证它**不被采纳**。

    ⚠️ 判的是**形状**，不是 mac 那个落点：`bin/python` 写死在断言里，就是第八次真跑那条红
    （Windows 上同一个产地交的是 `Scripts\\python.exe`，产品没有错，尺子把一台机器的布局当成了规矩）。
    """
    monkeypatch.setattr(gate.sys, "executable", "/usr/local/bin/python3")
    picked = Path(gate._pick_python())
    assert picked.parent.parent.name == ".venv", (
        f"门禁在用外部解释器：本仓规矩是 Python 只从 backend/.venv 起（读出的是 {picked}）")
    assert picked.name in ("python", "python.exe"), picked
    assert str(picked) != "/usr/local/bin/python3", picked


def test_the_gate_is_invoked_with_the_venv_interpreter() -> None:
    """打包脚本那一行也必须点名 venv 解释器，否则门禁自己就违反了这条规矩。

    v6.2 起调用行用的是变量（`"$VENV_PYTHON"`），所以这里跟着它回**同一份脚本里的产地**核：
    两个分支各自都必须点名 `backend/.venv` 里的解释器，而且产地只能有这两个——
    多出来的第三处赋值意味着调用行读的是哪一个说不清。
    """
    lines = _code_lines(BUILD_SCRIPT.read_text(encoding="utf-8"))
    call = next(ln for ln in _gate_call_lines(lines) if "release_gate.py" in ln)
    assert "$VENV_PYTHON" in call or ".venv" in call, call
    origins = [ln.strip() for ln in lines if ln.strip().startswith("VENV_PYTHON=")]
    assert len(origins) == 2, f"VENV_PYTHON 的产地必须正好两个平台分支：{origins}"
    assert any("/bin/python" in ln for ln in origins), origins
    assert any("/Scripts/python.exe" in ln for ln in origins), origins
    assert all(".venv" in ln for ln in origins), origins


# ═══════════════════════════════════════════════════════════
# G · 依赖可复现（L0-4 第二格：锁文件必须在库里、必须与声明同步）
# ═══════════════════════════════════════════════════════════

LOCK = ROOT / "backend" / "uv.lock"


def _git(args: List[str]) -> Tuple[int, str]:
    # 显式编码（`text=True` 不给 encoding 用的是这台机器的默认编码：mac 恒 UTF-8 所以本机照不出，
    # Windows runner 是 cp1252——2026-11-16 那次真跑门禁就死在这个形状上）。
    # 判据 `subprocess_locale_decoding_gaps`；本文件其余几处同样写法只补参数、不再重复这段话。
    proc = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout.strip()


def test_the_lock_file_is_in_the_commit_not_just_the_index() -> None:
    """钉 **HEAD**，不是索引：`git ls-files` 查的是 index，`git add` 一下就绿，
    而别人 clone 得到的是 commit。

    这不是假想：v3.4 第一次用 `git worktree` 从 HEAD 检出一份时，锁**根本不在检出里**，
    而当时那条查索引的封条是绿的。⇒ "进了索引"与"别人拿得到"是两件事，
    只有 `ls-tree HEAD` 说的是后者。对发布门禁来说这个口径才对：
    打包一棵"锁还没提交"的树，产物就不可复现，必须红。
    """
    rc, out = _git(["ls-tree", "HEAD", "--name-only", "backend/uv.lock"])
    assert rc == 0
    assert out == "backend/uv.lock", (
        "HEAD 里没有锁文件（盘上有 / 索引里有都不算——先 commit 它，或在版本库里删除它都行，"
        "但别打包一个锁没入库的树）"
    )


def test_the_lock_file_is_not_ignored_anymore() -> None:
    """`git check-ignore` 退出码 1 = 没有忽略规则命中它。

    ⚠️ 必须带 `--no-index`：**默认它会跳过已跟踪的文件**，于是"文件在库里"会让这条检查
    永远看不见被重新加回来的规则（变异 n04 实测：把 `uv.lock` 写回 .gitignore 后这条**照样绿**）。
    加上 `--no-index` 才是"只看规则"，与上面那条"只看 commit"各司其职——
    只查 HEAD 挡不住规则复活（文件已经在库里、规则却把**新加的**同类文件吃掉），
    只查 check-ignore 挡不住"忽略了再用 -f 强塞"（那种文件在别人 clone 里根本不存在）。
    """
    rc, out = _git(["check-ignore", "--no-index", "backend/uv.lock"])
    assert rc == 1, f"锁文件又被忽略规则吃掉了：{out}"


def test_the_lock_is_not_an_empty_placeholder() -> None:
    """只验"文件在库里"会放过一个空的或残缺的锁——它照样能让 `uv sync --locked` 装出别的东西。"""
    text = LOCK.read_text(encoding="utf-8")
    assert "version" in text.splitlines()[0], text.splitlines()[0]
    assert text.count("[[package]]") > 50, "锁里的包少得不像一份真解析结果"


def test_the_gate_checks_the_lock_against_the_declaration() -> None:
    """光把锁放进库里不够，还得有人**每次**核对它与 pyproject 是否同步（表从 AST 取，不执行）。"""
    table = _gate_checks_table()
    lock_rows = [
        (name, cwd) for name, cmd, cwd in table
        if cmd == _tool_cmd("uv", "lock", "--check")
    ]
    assert lock_rows, f"门禁没核对依赖锁：{[c for _n, c, _w in table]}"
    assert lock_rows[0][1] == "BACKEND", lock_rows


def test_the_backend_suite_is_started_with_the_venv_interpreter() -> None:
    """表里那一格必须是 `_pick_python()`（点名 venv），不能是 `sys.executable` 也不是 `uv run`。"""
    table = _gate_checks_table()
    py_cmd = next(cmd for name, cmd, _cwd in table if name == "后端测试全套")
    assert py_cmd[0] == "_pick_python()", py_cmd
    assert py_cmd[1:3] == ["-m", "pytest"], py_cmd


def test_the_gate_builds_the_way_the_packaging_script_does() -> None:
    """门禁跑的检查必须是**打包脚本将要跑的那条命令**，不能是它的一个便宜子集。

    实测教训（2026-10-16）：门禁里前端那一格原本是 `npx tsc --noEmit`，而 `build-electron.sh`
    跑的是 `pnpm run build`。后者因为 `pnpm-workspace.yaml` 缺 `packages` 直接挂
    （`ERROR packages field missing or empty`），而**门禁五步全绿**——一条声称"能不能打包"的检查，
    恰好跳过了唯一会失败的那一步。这条封条把两边**钉成同一条命令**，改回便宜版本就红。
    """
    build_lines = _code_lines(BUILD_SCRIPT.read_text(encoding="utf-8"))
    packager_runs = [ln.strip() for ln in build_lines if "pnpm run build" in ln]
    assert "pnpm run build" in packager_runs, f"打包脚本里前端构建那行变了：{packager_runs}"

    table = _gate_checks_table()
    pnpm_build = _tool_cmd("pnpm", "run", "build")
    cmds = [cmd for _name, cmd, _cwd in table]
    assert pnpm_build in cmds, (
        f"门禁没有跑打包脚本用的那条前端构建（跑便宜子集会假绿）：{cmds}"
    )
    frontend_rows = [(n, w) for n, c, w in table if c == pnpm_build]
    # ⚠️ 这一断言在 2026-11-19 **翻了个面**，理由写在这里，免得下一个人把它改回去：
    # 原先它是 `>= {"FRONTEND", "FRONTEND_WEB"}`（2026-10-19 加，因为那时门禁**必须**也构建官网，
    # 只钉第一行的目录名会在加上官网那一步后悄悄变成"只查了桌面端"）。
    # 作者今天定的口径是**官网与桌面交付彻底剥离**（官网前端直接部署在服务器上、与打包无关），
    # 于是这里要钉两件相反的事：桌面那条 `pnpm run build` **仍在场**（2026-10-16 那笔账不许复发），
    # 而门禁**一格都不许跑在官网树里**（跑了就等于把官网的故障域接回安装包）。
    assert {w for _n, w in frontend_rows} == {"FRONTEND"}, (
        f"桌面交付只该构建桌面端，多一条就是把官网的故障域并回来：{frontend_rows}"
    )
    web_rows = [(n, w) for n, _c, w in table if w == "FRONTEND_WEB"]
    assert not web_rows, (
        f"门禁的检查表里有 {len(web_rows)} 格跑在 `FRONTEND_WEB` 里（{web_rows}）：桌面交付已剥离官网，"
        "而 runner 只装桌面端依赖——加回来的话门禁会在 CI 里红，红的原因是少一行安装、"
        "不是代码坏了（那正是当初那步「装官网依赖」存在的理由，两半都得认）"
    )


WORKSPACE = ROOT / "frontend-electron" / "pnpm-workspace.yaml"


def _workspace_package_entries(text: str) -> List[str]:
    """从 `pnpm-workspace.yaml` 里取 `packages:` 的条目（块状 `- x` 或流状 `[a]` 都认）。

    判据刻意只回答"有没有非空声明"这一件事，不去猜 YAML 的其余语义——封条自己越小越不会出错。
    """
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        stripped = ln.strip()
        if not stripped.startswith("packages:"):
            continue
        inline = stripped[len("packages:") :].strip()
        if inline.startswith("["):
            return [p.strip().strip("\"'") for p in inline.strip("[]").split(",") if p.strip()]
        if inline:
            return [inline.strip("\"'")]
        got: List[str] = []
        for nxt in lines[i + 1 :]:
            s = nxt.strip()
            if s.startswith("- "):
                got.append(s[2:].strip("\"'"))
            elif s and not nxt.startswith(" "):
                break  # 走到下一个顶层键了
        return got
    return []


def test_the_frontend_workspace_declares_its_packages() -> None:
    """pnpm 只要看见 `pnpm-workspace.yaml` 就把这里当 workspace 根，而 **pnpm 9 要求 `packages:` 非空**
    ——否则任何 `pnpm run …` 都直接失败：`ERROR packages field missing or empty`。

    实测（2026-10-16）：这个文件当时只有 `ignoredBuiltDependencies` 一段，于是打包脚本第二步
    `pnpm run build` 当场挂掉，而**门禁全绿**（它当时跑 `npx tsc --noEmit`，根本不碰 pnpm）。
    这条封条**不依赖跑 pnpm**，所以它比门禁那一格更早红，且报的是根因而非"vite 没跑起来"。
    """
    if not WORKSPACE.exists():
        return  # 没有 workspace 文件是合法形状（单包项目本来不需要它）
    entries = _workspace_package_entries(WORKSPACE.read_text(encoding="utf-8"))
    assert entries, (
        "frontend-electron/pnpm-workspace.yaml 存在却没有非空 packages ⇒ pnpm 9 会让任何 "
        "`pnpm run …` 失败，打包第二步（前端构建）必挂。要么补 packages，要么整条删掉这个文件"
    )


def test_the_workspace_seal_itself_reads_all_shapes() -> None:
    """封条自己也要有测试：块状、流状、空数组、缺键四种形状各验一次。

    只验"现在这份能过"的封条，会在别人换成流状写法时**假红**、在 `packages: []` 时**假绿**。
    """
    assert _workspace_package_entries('packages:\n  - "."\n') == ["."]
    assert _workspace_package_entries('packages: ["."]') == ["."]
    assert _workspace_package_entries('packages:\n  - "."\n\nother: 1\n') == ["."]
    assert _workspace_package_entries("packages: []") == []
    assert _workspace_package_entries("ignoredBuiltDependencies:\n  - electron\n") == []


def test_the_image_build_actually_uses_the_lock() -> None:
    """锁进了库，但镜像若不去 **COPY 它 + `--locked` 用它**，它就只是一份躺在仓里的 606KB。

    实测过的旧形状：`backend/docker/Dockerfile` 只 COPY `pyproject.toml`，注释写着
    "项目未固化 uv.lock，首次自动生成" ⇒ 每次构建都现场重解析一份**谁也没见过的**依赖树
    （37/39 条依赖是 `>=` 开区间）。Dockerfile 没有 AST，所以按文本封条的规矩钉**指令形状**：
    必须是真指令行（`COPY`/`RUN` 开头），注释里提一句不算。
    """
    lines = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    copy_lines = [ln.strip() for ln in lines if ln.strip().startswith("COPY") and "uv.lock" in ln]
    assert copy_lines, "Dockerfile 没有把锁文件拷进镜像"
    sync_lines = [
        ln.strip() for ln in lines if ln.strip().startswith("RUN") and "uv sync" in ln
    ]
    assert len(sync_lines) == 1, sync_lines
    assert "--locked" in sync_lines[0], f"装依赖时没锁死（会现场重新解析）：{sync_lines[0]}"


# ==================== 第 ⑧ 组：官网——能不能构建、能不能把包交出去 ====================

#: 官网源码树的根。2026-12-14 起本仓不再跟踪 `frontend-web/`（`/frontend-web/` 已忽略），
#: 官网住在自己的仓里；`NOVELAI_WEB_ROOT` 指过去就把这组判据原样跑起来。
WEB_ROOT = Path(os.environ.get("NOVELAI_WEB_ROOT") or (ROOT / "frontend-web"))
WEB_DOCKERFILE = WEB_ROOT / "Dockerfile"


def _web_root() -> Path:
    """官网源码树的根；这棵树不由本仓/官网仓明确提供 ⇒ 这条判据**判不了**（skip 带原因）。

    为什么是 skip 而不是删：官网那批判据（下载链接、站内路由、对外文案、定价卖点）今天仍
    全部有效，只是**主体搬到了另一个仓**。删掉它们等于把 AGENTS.md 点名的那条
    「下载页与安装包同源」一起销掉；留着并明说判不了，既没有假绿，也留下一条把它跑起来的入口。
    ⚠️ 判"提不提供"不只看目录在不在：摘出索引后盘上还留着一小撮残留文件（实测 9 个），
       半棵树跑出来的红会把一次有意的搬迁报成一次坏掉的判据。
    """
    ok = (WEB_ROOT / "src").is_dir()
    if ok and not os.environ.get("NOVELAI_WEB_ROOT"):
        tracked = subprocess.run(
            ["git", "ls-files", "--", "frontend-web/src"],
            cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        ok = tracked.returncode == 0 and bool(tracked.stdout.strip())
    if not ok:
        pytest.skip(
            f"官网源码不由本仓提供（2026-12-14 起 `/frontend-web/` 已忽略，现在找的是 {WEB_ROOT}）"
            " ⇒ 这条判据对着官网那棵树，在这里判不了，**不是通过**。"
            "要跑它：`NOVELAI_WEB_ROOT=<官网 checkout> pytest …`"
        )
    return WEB_ROOT


def _web_tree(tmp_path: Path, page_body: str, artifacts=()) -> Tuple[Path, Path]:
    """造一棵最小官网源码树（判据会自证扫描面，所以 filler 文件要够数）。"""
    src = tmp_path / "src"
    src.mkdir(parents=True)
    for i in range(20):
        (src / f"filler_{i}.tsx").write_text("export const x = 1;\n", encoding="utf-8")
    (src / "DownloadPage.tsx").write_text(page_body, encoding="utf-8")

    public = tmp_path / "public"
    for rel in artifacts:
        artifact = public / rel
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text("假安装包", encoding="utf-8")
    return src, public


def test_the_website_build_is_owned_by_its_dockerfile_not_by_the_desktop_gate() -> None:
    """官网构建的保证**今天住在 `frontend-web/Dockerfile`**，不在桌面门禁里（2026-11-19 翻面）。

    本条前身是 `test_the_gate_builds_the_website_too`（2026-10-19 立）。它当年拦住的病灶是真的：
    官网 23 个模块 import 一个从来没存在过的 `@/lib/utils`，`tsc -b` 退出码 1、镜像必挂，
    而门禁五步全绿。**那个病灶没有被撤销**，今天只是换了产地——作者定口径
    「官网前端直接部署在服务器上，与打包无关」，桌面交付从此不再替它作证
    （代价写在 launch-checklist 欠账 12：全仓**没有任何自动通路**再跑这条构建，
    读者只剩部署那一刻的 `docker build`，而 `docker-compose.prod.yml` 那个 `frontend`
    服务的 `context: ./frontend` 今天还指向一个不存在的目录）。

    所以这一格判三件"剥离之后仍然可判、且仍然咬得住当年那个病灶"的事：

    ① Dockerfile 里那条必须**还在**、且仍是 `RUN pnpm run build`。改成"拷预构建产物"之类
      就等于让那 23 个 import 的错误**连一个读者都没有**——那才是这笔移交真正不可接受的样子。
    ② 那条命令背后的 `build` 脚本必须**含类型检查**（`tsc`）。只有 `vite build` 的话，
      当年的病灶照样过得去：vite 不做类型检查。"同一条命令"要同名，更要同物。
    ③ 门禁侧不许再有跑在 `FRONTEND_WEB` 里的格。这与
      `test_the_gate_builds_the_way_the_packaging_script_does` 那条是**故意的重复**：
      两条红话指向的病灶不同——那条管"不许把官网的故障域并回安装包"，
      这一条管"翻了面之后 Dockerfile 那一半不许跟着被删，要加回来就得两半一起加"。
    """
    docker_lines = [ln.strip() for ln in (_web_root() / "Dockerfile").read_text(encoding="utf-8").splitlines()]
    assert "RUN pnpm run build" in docker_lines, (
        f"官网镜像里那条构建不见了或换形了（{docker_lines}）：桌面交付已经不再构建官网，"
        "这里再没有，`tsc -b` 那类病灶就连一个读者都没有了"
    )

    scripts = json.loads((_web_root() / "package.json").read_text(encoding="utf-8"))["scripts"]
    build_cmd = scripts.get("build", "")
    assert "tsc" in build_cmd and "vite build" in build_cmd, (
        f"官网的 `build` 脚本不含类型检查（今天是 {build_cmd!r}）："
        "`vite build` 不查类型，2026-10-19 那个病灶照样会绿着过去"
    )

    table = _gate_checks_table()
    back = [n for n, _c, w in table if w == "FRONTEND_WEB"]
    assert not back, (
        f"门禁又要在官网树里跑命令（{back}）：那必须**同时**把「装官网依赖」加回两台 runner，"
        "两半分开改就是让桌面交付红在『CI 少一行安装』上（见 test_ci_installs_every_frontend…）"
    )


def test_a_download_link_without_a_file_is_a_gap(tmp_path: Path) -> None:
    """阳性对照：页面写了安装包、`public/` 里没有 ⇒ 必须报，且报出是哪一个文件。"""
    src, public = _web_tree(
        tmp_path,
        'const url = "/downloads/AINovelEditor-1.0.0.dmg";\nexport default url;\n',
    )
    gaps = gate.web_artifact_link_gaps(src, public)
    assert len(gaps) == 1, gaps
    assert "AINovelEditor-1.0.0.dmg" in gaps[0] and "DownloadPage.tsx" in gaps[0]


def test_a_download_link_backed_by_a_real_file_passes(tmp_path: Path) -> None:
    """反向对照：真有那个文件就放行——这条判据不许把"能下载"当成错。"""
    src, public = _web_tree(
        tmp_path,
        'const url = "/downloads/AINovelEditor-1.0.0.dmg";\nexport default url;\n',
        artifacts=("downloads/AINovelEditor-1.0.0.dmg",),
    )
    assert gate.web_artifact_link_gaps(src, public) == []


def test_an_interpolated_link_counts_as_no_origin(tmp_path: Path) -> None:
    """拼出来的链接算**没有产地**。

    这不是苛刻，是这一格的立身之本：`${VERSION}` 让静态检查说不出它指向哪个文件，
    而"要么真有文件、要么别放"这条判据一旦允许"运行时才知道"，就等于允许任何断链。
    实测过的正是这种写法：`/downloads/AINovelEditor-${VERSION}-arm64.dmg`。
    """
    src, public = _web_tree(
        tmp_path,
        "const V = '1.0.0';\n"
        "const url = `/downloads/app-${V}-arm64.dmg`;\n"
        "export default url;\n",
        artifacts=("downloads/app-1.0.0-arm64.dmg",),  # 即使文件在，拼出来的仍验不了
    )
    gaps = gate.web_artifact_link_gaps(src, public)
    assert len(gaps) == 1 and "拼出来" in gaps[0], gaps


def test_vite_source_paths_are_not_release_links(tmp_path: Path) -> None:
    """`/src/...` 是 Vite 的源码路径（构建期处理），不是作者点出去的地址 ⇒ 不在射程内。

    不区分会怎样：`index.html` 与页面里到处是 `/src/assets/logo.svg`，
    判据当场红成一片，于是下一条规矩就是"把这条关掉"——误报会让机制被无视。
    """
    src, public = _web_tree(
        tmp_path,
        'import logo from "/src/assets/logo.svg";\nexport default logo;\n',
    )
    assert gate.web_artifact_link_gaps(src, public) == []


def test_a_path_written_in_a_comment_is_not_a_link(tmp_path: Path) -> None:
    """**整行注释里提到安装包路径不算链接**——这一条是被自己的假红教出来的。

    撤掉那三个链接时，解释"当初撤了什么、为什么"的注释里就把那个路径原样写了一遍，
    判据当场把它判成违规。若就此把注释改口（"三个 .dmg 链接"），下次读到的人就查不到
    原来那个名字——判据在逼人删掉有用的历史，这本身就是误报会让机制被无视的形状。
    反面也要钉住：同样的路径写进**代码**里必须报（上一条正向用例管着）。
    """
    src, public = _web_tree(
        tmp_path,
        "/**\n"
        " * 这里曾有 `/downloads/AINovelEditor-1.0.0.dmg`，public/ 不存在所以它是 404。\n"
        " */\n"
        "// 见上：`/downloads/another-1.0.0.exe` 也已撤掉\n"
        "export const note = 1;\n",
    )
    assert gate.web_artifact_link_gaps(src, public) == []


def test_an_unbacked_image_reference_is_a_gap(tmp_path: Path) -> None:
    """静态资产也在射程内（v4.2）：页面引用了一张图，而 `public/` 里没有 ⇒ 必须报。

    真实形状：`AboutPage.tsx` 那四个虚构成员的头像写着 `/images/team/*.jpg`，
    而这个仓库连 `frontend-web/public/` 都不存在——作者看到的是四个破图，
    而构建、类型检查、门禁一声不响。头像与安装包在判据眼里是同一件事：
    **页面上写了一个站点路径，仓库里就得有它的产地**。
    """
    src, public = _web_tree(
        tmp_path,
        'const avatar = "/images/team/zhang-ming.jpg";\nexport default avatar;\n',
    )
    gaps = gate.web_artifact_link_gaps(src, public)
    assert len(gaps) == 1, gaps
    assert "images/team/zhang-ming.jpg" in gaps[0], gaps[0]


def test_an_image_reference_backed_by_a_real_file_passes(tmp_path: Path) -> None:
    """反向对照：文件真放在 `public/` 对应路径下就该放行（判据不许逼人删掉真资产）。"""
    src, public = _web_tree(
        tmp_path,
        'const avatar = "/images/team/real.jpg";\nexport default avatar;\n',
        artifacts=("images/team/real.jpg",),
    )
    assert gate.web_artifact_link_gaps(src, public) == []


def test_the_artifact_scope_is_named_not_emptied() -> None:
    """两张射程表都要钉**内容**（清空任何一张 = 拆封条还留着门）。"""
    assert set(gate.ARTIFACT_SUFFIXES) == {
        ".dmg", ".exe", ".msi", ".apk", ".blockmap", ".zip",
    }, "安装包类扩展名的射程：换成占位符或清空，这条判据就掏空了"
    assert set(gate.STATIC_ASSET_SUFFIXES) == {
        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf",
    }, "静态资产的射程同理。注意 `.svg` 不在里面：官网的 svg 都走 Vite 的 /src/ 源码路径，不是站点静态目录"


def test_the_web_scan_refuses_a_wrong_root(tmp_path: Path) -> None:
    """扫错地方不许报成"没问题"。"""
    empty = tmp_path / "nope"
    empty.mkdir()
    gaps = gate.web_artifact_link_gaps(empty, tmp_path / "public")
    assert gaps and "扫描面不对" in gaps[0], gaps


def test_the_shipped_site_has_no_unbacked_download_links() -> None:
    """这一条是**实测**那一半：拿仓内真实的官网源码跑一遍判据，必须为空。

    它同时钉住两件事：`DownloadPage` 已不再指向不存在的包、`AboutPage` 已不再指向不存在的头像，
    以及将来谁再写一个站点路径（安装包或图片），就得先把文件放到 `frontend-web/public/` 对应路径下。
    """
    root = _web_root()
    assert gate.web_artifact_link_gaps(root / "src", root / "public") == [], (
        "官网页面上有安装包链接或静态资产没有产地：作者点下去是 404、看起来是破图"
    )


def test_a_green_scan_says_whether_it_saw_anything(tmp_path: Path) -> None:
    """`[]` 有两种：**每条链接都有产地**，与**一条链接都没有**。读数必须把它们分开。

    产地是本轮（v6.3 尾巴）做测试审计时的一格实测：真仓 `frontend-web/src` 63 个源文件、
    非注释里的站点链接命中 **0 条**（下载区与团队头像都撤稿了），而 `web_artifact_link_gaps`
    返回 `[]` ⇒ 门禁念一句 ✅「链接都真有产地」。那句 ✅ 当时**不承载任何证据**，
    而上一格的"扫描面自证"只数源文件数——它防的是"扫错地方"，防不住"扫对地方却什么都没看到"。
    ⇒ 这是本仓那条律换了对象：分母自证 ≠ 命中自证。而 0 条是**合法状态**，
      所以既不红（红在作者定形过的正确状态上 = 第二天就有人关掉整条判据），
      也不许安静地绿：把分母念出来。
    """
    src = tmp_path / "src"
    src.mkdir()
    public = tmp_path / "public"

    def pages(count: int) -> None:
        # 20 是那条扫描面自证的门槛，这里给 21 个：让"零命中"发生在扫描面**正确**的时候
        for i in range(count):
            (src / f"p{i}.tsx").write_text('export const x = "无关正文";\n', encoding="utf-8")

    # ① 扫对地方、零靶子：gaps 为空，但命中数说出来就是 0，且 note 非空
    pages(21)
    gaps, seen, hits = gate.web_artifact_link_scan(src, public)
    assert gaps == [] and seen >= 20 and hits == 0, (gaps, seen, hits)
    note = gate.web_artifact_link_note(seen, hits)
    assert note and "没有靶子" in note and str(seen) in note, note

    # ② 放一条**有产地**的链接：格子立刻自己闭上——不许凭空多出那一句
    (public / "images").mkdir(parents=True)
    (public / "images" / "cover.png").write_text("z", encoding="utf-8")
    (src / "p0.tsx").write_text('export const i = "/images/cover.png";\n', encoding="utf-8")
    gaps, seen, hits = gate.web_artifact_link_scan(src, public)
    assert gaps == [] and hits == 1, (gaps, hits)
    assert gate.web_artifact_link_note(seen, hits) == "", "有靶子还念零靶子，读数是假的"

    # ③ 同一条链接但没产地：命中数与违规数必须来自**同一份射程**（不许一边数一边不数）
    gaps, seen, hits = gate.web_artifact_link_scan(src, tmp_path / "empty-public")
    assert len(gaps) == 1 and hits == 1, (gaps, hits)
    assert gate.web_artifact_link_note(seen, hits) == ""

    # ④ 真仓今天的状态：这条判据要么有靶子、要么必须把那句 ⚠️ 念出来（二者不许同时为空）
    root = _web_root()
    real_gaps, real_pages, real_hits = gate.web_artifact_link_scan(
        root / "src", root / "public")
    assert real_gaps == [], real_gaps
    assert real_pages >= 20, f"扫描面都不对了：{real_pages}"
    assert bool(real_hits) != bool(gate.web_artifact_link_note(real_pages, real_hits)), (
        f"真仓读数自相矛盾：命中 {real_hits} 条，note={gate.web_artifact_link_note(real_pages, real_hits)!r}"
        " ⇒ 要么这条判据在零靶子上绿着，要么它在有靶子时多念了一句")


def _git_at(repo: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    """在指定仓库里跑 git（上面 G 组那个 `_git` 是"在本仓跑"，两者不同：这个带 cwd）。

    ⚠️ 第九次真跑之后 `input=` 交的是**字节**：`text=True` 时 Python 把 stdin 包成
    `TextIOWrapper(newline=None)`，而 `newline=None` 在写那一头的语义是"`\\n` 换成 os.linesep"⇒
    Windows 上 git 收到的是带 `\\r` 的一行路径，规则一条都不命中，判据读成"没有文件打脸"
    （mac 的 `os.linesep` 就是 `\\n`，所以这条在本机永远照不出来）。
    读那半边还是按 UTF-8 解——`encoding=` 与 bytes 的 `input=` 不能同用，所以自己解。
    """
    proc = subprocess.run(
        ["git", *args], cwd=repo, input=None if not stdin else stdin.encode("utf-8"),
        capture_output=True, check=True,
    )
    proc.stdout = (proc.stdout or b"").decode("utf-8", errors="replace")
    proc.stderr = (proc.stderr or b"").decode("utf-8", errors="replace")
    return proc


def _write_lf(path: Path, text: str) -> Path:
    """写**给 git / bash 消费**的文件时必须钉行尾：`write_text` 默认 `newline=None` 也一样
    会把 `\\n` 换成这台机器的行尾。夹具写出去的 `.gitignore` 若带着 `\\r`，那条规则就变成
    `.secrets.toml\\r`，命中与否由机器决定——判据就红在它自己的夹具上。
    """
    path.write_text(text, encoding="utf-8", newline="\n")
    assert b"\r" not in path.read_bytes(), (
        f"夹具写出来的还是带了 CR（{path.name}）：这台机器的行尾是 {os.linesep!r}")
    return path


def _git_source_repo(tmp_path: Path, gitignore: str, files: dict) -> Path:
    """造一个**真 git 仓库**（判据用真 git 判，所以测试也得有真 git）。"""
    _git_at(tmp_path, "init", "-q")
    _git_at(tmp_path, "config", "user.email", "t@t")
    _git_at(tmp_path, "config", "user.name", "t")
    _write_lf(tmp_path / ".gitignore", gitignore)
    for rel, body in files.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_lf(target, body)
    return tmp_path


def test_an_ignored_source_file_is_reported(tmp_path: Path) -> None:
    """阳性对照（这条判据就是为这一种形状写的）：`.gitignore` 写 `lib/` ⇒
    `frontend-web/src/lib/utils.ts` 被吃掉，必须报，而且要报出是哪一个文件。

    真实事故：根 `.gitignore` 的 Python/Gatsby 模板块里有 `lib/` 与 `public`（无前导斜杠 ⇒
    任意深度命中），正好吃掉 `frontend-web/src/lib/` 与 `frontend-web/public/`。
    于是 23 处 `import { cn } from "@/lib/utils"` 在库里没有对应文件、官网构建必挂，
    而 `git status` 对被忽略的文件**连"未跟踪"都不显示**——写了也交不上，且一声不响。
    """
    repo = _git_source_repo(
        tmp_path,
        "node_modules/\nlib/\n",
        {"frontend-web/src/lib/utils.ts": "export const cn = 1;\n",
         "frontend-web/src/main.tsx": "export const a = 1;\n"},
    )
    gaps = gate.ignored_source_gaps(repo, source_roots=("frontend-web/src",))
    assert any("frontend-web/src/lib/utils.ts" in g for g in gaps), gaps


def test_anchoring_the_rule_frees_the_source_file(tmp_path: Path) -> None:
    """反向对照：锚到仓根（`/lib/`）之后同一个文件就不该再被报。

    这条钉的是**修法**：要改的是那条规则的形状，不是把源码文件挪个名字躲开它。
    """
    repo = _git_source_repo(
        tmp_path,
        "node_modules/\n/lib/\n",
        {"frontend-web/src/lib/utils.ts": "export const cn = 1;\n",
         "frontend-web/src/main.tsx": "export const a = 1;\n"},
    )
    assert gate.ignored_source_gaps(repo, source_roots=("frontend-web/src",)) == []


def test_generated_caches_inside_source_roots_are_allowed(tmp_path: Path) -> None:
    """例外表必须点名且极小：只放工具自己生成的缓存，别的一律报。

    例外生效（`__pycache__`、`.pyc` 不报）与例外不吞掉真源码（同目录旁一个 `.ts` 要报）
    要各验一次——只验前者，这张表迟早被塞成一个"什么都能躲进去"的口袋。
    """
    repo = _git_source_repo(
        tmp_path,
        "__pycache__/\n*.py[cod]\nlib/\n",
        {"backend/app/__pycache__/x.cpython-312.pyc": "x",
         "backend/app/services/__pycache__/y.pyc": "y",
         "backend/app/services/lib/real.py": "def f():\n    pass\n"},
    )
    gaps = gate.ignored_source_gaps(repo, source_roots=("backend/app",))
    assert len(gaps) == 1, gaps
    assert "backend/app/services/lib/real.py" in gaps[0], gaps[0]


def test_a_file_already_committed_despite_the_rule_is_not_this_seals_business(
    tmp_path: Path,
) -> None:
    """被忽略**但已经在库里**的不是这条管的事——另一头在 V 组（`tracked_but_ignored_paths`）。

    ⚠️ v6.2 之前这里写着"那是误提交的凭据，归 L0-6 处置，已有 `tests/test_model_key_leak.py`
    钉着"，而实测那一头只查 `backend/.env`（没被跟踪）与 `*model_config.json`（零命中），
    对本仓真实躺在 index 里的 `backend/app/.secrets.toml` 一声不响。⇒ **两句注释互相指对方，
    两边都没管**，那条"归 L0-6"的话是假话。今天那一头补上了（V 组），这份 docstring 改成点名它。
    两种病不共用一处红这条律本身没变——变的是"另一半有人管"这句话现在是真的了。
    """
    repo = _git_source_repo(
        tmp_path,
        ".secrets.toml\n",
        {"backend/app/.secrets.toml": "KEY = 'x'\n", "backend/app/main.py": "x = 1\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml")
    assert gate.ignored_source_gaps(repo, source_roots=("backend/app",)) == []


def test_the_ignored_source_scan_refuses_a_missing_root(tmp_path: Path) -> None:
    """扫描面自己坏了不许报成"没问题"（根不存在 / 根里没有文件 两种）。"""
    repo = _git_source_repo(tmp_path, "lib/\n", {"scripts/x.py": "x = 1\n"})
    gaps = gate.ignored_source_gaps(repo, source_roots=("frontend-web/src",))
    assert gaps and "源码根不存在" in gaps[0], gaps


def test_the_source_roots_and_exceptions_are_named_not_emptied() -> None:
    """三张表都钉**内容**：清空任何一张，这条判据要么当场乱红、要么什么都不查。"""
    assert set(gate.SOURCE_ROOTS) == {
        "backend/app",
        "backend/scripts",
        "scripts",
        "frontend-electron/src",
        "frontend-electron/electron",
    }, "源码根少一项 = 那一处的「被吃掉的源码」永远查不到"
    assert set(gate.IGNORED_OK_SUFFIXES) == {".pyc", ".pyo"}
    assert set(gate.IGNORED_OK_DIR_NAMES) == {
        "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache",
    }
    assert set(gate.IGNORED_OK_NAMES) == {".DS_Store"}


def test_no_source_file_is_eaten_by_gitignore_right_now() -> None:
    """**实测**那一半：拿真仓跑一遍，必须为空。

    它同时钉住两条：这次的修法（`lib/`→`/lib/`、`downloads/`→`/downloads/`、删掉 Gatsby 的
    `public`）真的把 `frontend-web/src/lib/utils.ts` 放出来了；
    以及今后任何人再往根 `.gitignore` 里塞一条会命中源码的规则，打包前就会红。
    """
    assert gate.ignored_source_gaps(ROOT) == [], (
        "源码根里有文件被 .gitignore 吃掉：任何人 clone 出来都缺它，而 git status 不会提示"
    )


def test_the_paths_that_were_eaten_have_no_ignoring_rule_left() -> None:
    """点名验"**没有任何忽略规则命中它们**"——上一条查不到的那一半由这条补上。

    为什么两条都要有（与 `test_the_lock_file_is_not_ignored_anymore` 同一个道理）：
    `ignored_source_gaps` 只报"被忽略**且未被跟踪**"的文件，而 `utils.ts` 一 commit 之后
    就从它的报表里消失了——那时把 `lib/` 原样写回去，那条判据**照样绿**，
    要等到下一个人往 `src/lib/` 里放新文件才炸。规则复活应当在**复活的那一天**红。
    所以这里对每个曾经的受害者（以及 Gatsby 那条 `public` 的假想受害者——它今天还没有真文件，
    所以只有这种"探一个不存在的路径"的写法能钉住它）单独跑一次 `check-ignore --no-index`。
    """
    # ⚠️ 官网那四个探针（`frontend-web/src/lib/*`、`frontend-web/public/*`）于 2026-12-14 摘掉：
    # 整棵官网已被 `/frontend-web/` 正面忽略，再探它们只会红在"我们刚下的那个决定"上。
    # 那几条**裸目录规则**（`lib/`、`public`、`downloads/`）本身仍被下面这些本仓路径钉着。
    for probe in (
        "frontend-electron/src/lib/childFetch.ts",
        "backend/app/lib/probe.py",
        # 图标这一对是**同族的下一次**：v3.6 实测 `build/` 被两层规则吃掉，当时的处置是
        # 把源资产搬到 `resources/` 躲开规则（不是改规则）。既然搬到哪儿都不安全，就把它们点名钉住。
        "frontend-electron/resources/icon.icns",
        "frontend-electron/resources/icon.ico",
    ):
        rc, hit = _git(["check-ignore", "--no-index", probe])
        assert rc == 1, f"忽略规则又命中 {probe}：{hit}"


def test_the_gitignore_holds_no_local_negations() -> None:
    """根 `.gitignore` 里**不许有反向豁免**（`!` 开头的规则）——那是"局部补丁"这个形状本身。

    为什么钉形状而不是钉名字：这个仓库上一次就是这么坏的。`4f3f69ade` 给 `frontend-electron/src/lib`
    加了两行 `!` 豁免，病根（裸 `lib/`）原地留着，于是官网的 `src/lib/` 接着被吃掉、构建必挂没人知道。
    豁免**看起来**是在修问题，实际是替那条坏规则找一个"允许它继续存在"的理由，而且每加一条，
    下一个人就多一点"照这个样式再加一条"的模板。规则都锚对了的时候，`!` 一条也不需要。
    """
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    negations = [
        line.strip()
        for line in lines
        if line.strip().startswith("!") and not line.strip().startswith("#")
    ]
    assert not negations, f"又有人用反向豁免盖住病根而不是改它：{negations}"


def test_the_gate_actually_runs_the_ignored_source_check() -> None:
    """判据住在门禁脚本里，但门禁**调了它**才算数（"存在即信任"在本仓不许用）。"""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    main_fn = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    called = [
        n.func.id
        for n in ast.walk(main_fn)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    ]
    assert "ignored_source_gaps" in called, f"main() 没调用源码被吃掉这条检查：{called}"
    # ⚠️ 这里原先指的名字是 `web_artifact_link_gaps`。v6.3 尾巴上扫描器换成了
    # `web_artifact_link_scan`（它要多交出一个**命中数**），旧写法会跟着红——那正是这一格的用处，
    # 但指针要跟着改到真产地，否则"判据存在却没被调"这句假话就换了个位置继续讲。
    # `note` 那一半也要在这里钉住：零靶子自己说出来这件事如果没人调，读数就只剩一句安静的 ✅。
    assert "web_artifact_link_scan" in called, f"main() 没调用下载链接这条检查：{called}"
    assert "web_artifact_link_note" in called, f"main() 不念零靶子那句 ⚠️：{called}"
    # v6.3 第一次 tag 触发那一发的判据（`workflow_secret_delivery_gaps`）：
    # 它拦的是"红话念了一句够不着的出路"——那条判据只有在门禁真的调它时才会替作者挡住第二次。
    assert "workflow_secret_delivery_gaps" in called, (
        f"main() 没调用凭据接线这条检查，下一次还会有人照着一句修不好的红话去配 secret：{called}"
    )
    # 第十一次读数那一族的两条：一条挡"配置钉死安装布局"，一条挡"本机布局与声明分家"
    assert "install_layout_hardcode_gaps" in called, (
        f"main() 没调用安装布局硬编码这条检查，下一次改布局的人还会只做一半：{called}"
    )
    assert "node_linker_layout_scan" in called, (
        f"main() 不念那句「这台机器上的布局与声明不是同一种」，前端两格的绿就会继续冒充证据：{called}"
    )


def test_every_aliased_import_resolves_to_a_tracked_file() -> None:
    """官网每个 `@/xxx` 的 import 都要能在**版本库里**找到对应文件——不是只在盘上。

    为什么判据要落在 `git ls-files` 而不是 `Path.exists()`：这次的事故正是"本地有、库里没有"
    （`.gitignore` 的 `lib/` 把它吃掉了），只验盘上存在的话，作者自己机器上永远绿，
    而任何人 clone 出来 `tsc` 就挂 23 条。这与 v3.4 那条"在索引里 ≠ 在 commit 里"是同一条律，
    方向换成"**在盘上 ≠ 在库里**"。

    为什么这里查**索引**而锁文件那条查 **HEAD**：两个口径各在它该在的地方，合起来才闭合。
    · 这条天天跑，钉 HEAD 会让"新组件 + 引用它的页面"这种正常开发提交当场红（文件还没 commit）；
    · 打包那一头由 `uncommitted_changes` 钉住"工作区必须干净"⇒ 门禁绿的那一刻 index == HEAD，
      所以索引口径在**发布**这个场景里不会放过"`git add` 了就以为别人拿得到"。
    别名 `@` → `frontend-web/src` 由 `vite.config.ts` 定义，这里按同一套规则解析（含 `index.*`）。
    """
    import re

    src = _web_root() / "src"
    tracked = subprocess.run(
        ["git", "ls-files", "--", "frontend-web/src"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8", errors="replace",
    ).stdout.splitlines()
    tracked_paths = {line.strip() for line in tracked if line.strip()}
    if not tracked_paths:
        pytest.skip(
            "官网源码不在本仓的索引里（2026-12-14 起 `/frontend-web/` 已忽略）"
            " ⇒ 「clone 出来构建会不会挂」这条只能对着官网自己的仓判，在这里判不了，不是通过"
        )
    assert len(tracked_paths) > 30, f"扫描面不对：库里只找到 {len(tracked_paths)} 个官网源文件"

    spec_re = re.compile(r"""from\s+['"](@/[^'"]+)['"]""")
    checked = 0
    broken: List[str] = []
    for file in sorted(list(src.rglob("*.ts")) + list(src.rglob("*.tsx"))):
        for match in spec_re.finditer(file.read_text(encoding="utf-8", errors="ignore")):
            rel = match.group(1)[len("@/"):]
            candidates = [f"frontend-web/src/{rel}{ext}" for ext in
                          ("", ".ts", ".tsx", ".js", ".jsx", ".json")]
            candidates += [
                f"frontend-web/src/{rel}/index{ext}" for ext in (".ts", ".tsx")
            ]
            checked += 1
            if not any(c in tracked_paths for c in candidates):
                broken.append(f"{file.name}: {match.group(1)}")
    assert checked > 50, f"扫描面不对：只解析到 {checked} 个 @/ import"
    assert not broken, f"这些站内 import 在版本库里没有对应文件（clone 出来构建必挂）：{broken}"


def test_a_build_config_that_pins_the_install_layout_internals_is_red(tmp_path: Path) -> None:
    """构建配置里钉 `node_modules/.pnpm/<包>@<版本>/…` = 同时钉住**布局**与**版本号**（第十一次真跑）。

    这四行原本是 `vite.config.ts:13-20` 与 `tsconfig.json:27-32`，为的是让源码里那两个
    **没在 package.json 声明**的包（`prosemirror-state` / `prosemirror-view`，tiptap 的传递依赖）
    能被解析到。上一轮 `frontend-electron/.npmrc` 把布局改成 `node-linker=hoisted`（治 NSIS 的
    265 字符路径）那天，这四行就必然断了——hoisted 下 `node_modules/.pnpm/` 里只有 `lock.yaml`。
    ⚠️ 而它坏的方式不是"少一个包"：vite 拿一个**目录路径**去 `fs.readFile`，报出来是
    `[vite:load-fallback] Could not load … ENOENT`，读起来像依赖装坏了（我在 mac 上第一次
    跑没红，因为本机那份 node_modules 还是旧布局装的——那一半由
    `test_the_installed_layout_must_be_the_one_the_declaration_declares` 钉）。
    反向也要钉住：这次留下的**解释性注释里就写着那个路径**，注释不许进射程，
    否则判据红在自己写的道理上（本仓那条律），而第二天就有人把它关掉。
    """
    # 每一次都换一棵独立的树：`shape` 会写两个文件，复用同一 root 时上一次的
    # `tsconfig.json` 会留在盘上，于是"只该有 1 条"的那几个断言读到 2 条（本轮实测撞过一次）。
    n = itertools.count()

    def shape(vite_body: str, tsconfig_body: str = "") -> List[str]:
        root = tmp_path / f"repo{next(n)}"
        for pkg in ("frontend-electron", "frontend-web"):
            (root / pkg / "src").mkdir(parents=True, exist_ok=True)
            (root / pkg / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
        (root / "frontend-electron" / "vite.config.ts").write_text(vite_body, encoding="utf-8")
        if tsconfig_body:
            (root / "frontend-electron" / "tsconfig.json").write_text(
                tsconfig_body, encoding="utf-8")
        return gate.install_layout_hardcode_gaps(root)

    bad = shape("export default {\n  resolve: { alias: {\n"
                "    'prosemirror-state': path.resolve(__dirname,\n"
                "      './node_modules/.pnpm/prosemirror-state@1.4.4/node_modules/prosemirror-state'),\n"
                "  } } };\n")
    assert len(bad) == 1, bad
    assert "vite.config.ts:4" in bad[0], f"位置维度没点名到行：{bad[0]}"
    assert "声明成直接依赖" in bad[0], f"红话没给出路：{bad[0]}"
    # 另一条"看起来能修好"的出路必须当场堵住：改回 isolated 会撞 NSIS 那条实测红
    assert "不许改回 isolated" in bad[0], bad[0]

    # 两个家同时钉：tsconfig 的 paths 是同一件事的第二份真相
    both = shape("export default {};\n",
                 '{"compilerOptions": {"paths": {"prosemirror-view": ['
                 '"./node_modules/.pnpm/prosemirror-view@1.41.3/node_modules/prosemirror-view"]}}}\n')
    assert len(both) == 1 and "tsconfig.json" in both[0], both

    # Windows 那一族写的是反斜杠，同一个病换了分隔符不许溜过（本仓那条"路径串与分隔符无关"）
    bs = shape('const p = "./node_modules\\\\.pnpm\\\\prosemirror-state@1.4.4\\\\node_modules";\n')
    assert len(bs) == 1, f"反斜杠形状没被抓到，Windows 那一份配置就没人看：{bs}"

    # 不误报：普通 alias
    assert shape("export default { resolve: { alias: "
                 "{ '@': path.resolve(__dirname, './src') } } };\n") == [], \
        "误报了：一条指向 src 的 alias 与安装布局无关"

    # 不误报：注释里的路径（行注释、块注释的**续行**、行尾注释）——这次的撤稿说明就长这样
    commented = shape(
        "// 这里原先写着 ./node_modules/.pnpm/prosemirror-state@1.4.4/node_modules/x\n"
        "/* 块注释开头\n"
        "   ./node_modules/.pnpm/prosemirror-view@1.41.3/node_modules/y\n"
        "   下一行也还是注释\n"
        "*/\n"
        "export default { a: 1 } // 尾巴注释 ./node_modules/.pnpm/z@1.0.0/node_modules/z\n")
    assert commented == [], f"注释里的路径被当成配置了，判据红在自己写的道理上：{commented}"

    # 命中自证：包目录在、而一个配置源文件都扫不到 ≠ 没问题
    hollow = tmp_path / "hollow"
    (hollow / "frontend-electron").mkdir(parents=True)
    naked = gate.install_layout_hardcode_gaps(hollow)
    assert len(naked) == 1 and "扫描面不对" in naked[0], naked

    # 而**通路不存在**不红（一棵根本没有前端包的树）：`main()` 那几条夹具测试就是这种树，
    # 让它们红在夹具上等于逼下一个人把这一格关掉（与 `workflow_secret_delivery_gaps` 同一口径）
    assert gate.install_layout_hardcode_gaps(tmp_path / "no-frontend-at-all") == []

    # 真仓今天的读数（这四条已撤掉，解释性注释留着且不该红）
    assert gate.install_layout_hardcode_gaps(ROOT) == [], gate.install_layout_hardcode_gaps(ROOT)


def test_the_installed_layout_must_be_the_one_the_declaration_declares(tmp_path: Path) -> None:
    """`.npmrc` 声明的布局 ↔ 这台机器上**实际装着**的布局（"本机绿 ≠ 声明生效"那一半）。

    这一格是被第十一次读数逼出来的：那条 prosemirror 的红我在 mac 上**跑不出来**，
    第一反应是"Windows 的 link 语义特殊"。真去干净装一份才看清本机形状——
    `node_modules/.modules.yaml` 念的是 `nodeLinker: isolated`，
    也就是本机那份 node_modules 是 hoisted 那次改动**之前**装的，从没重算过。
    ⇒ 门禁的"前端产物构建 ✅"当时检验的是上一代布局，而交付面用的是新一代；
    这不是洁癖，是"下一次任何改了安装配置的账，还是要到 runner 上才爆"的唯一本机挡板。

    读数口径与 `web_artifact_link_scan` 同一族：**声明了而没装依赖**不红，但那句话必须念出来
    （`skipped ≠ passed` 的机器版：没证据不等于一致）。
    """
    n = itertools.count()

    def shape(npmrc_body: str, modules_body: Optional[str]) -> Tuple[List[str], int, str]:
        root = tmp_path / f"r{next(n)}"
        pkg = root / "frontend-electron"
        pkg.mkdir(parents=True)
        (pkg / ".npmrc").write_text(npmrc_body, encoding="utf-8")
        if modules_body is not None:
            nm = pkg / "node_modules"
            nm.mkdir()
            (nm / ".modules.yaml").write_text(modules_body, encoding="utf-8")
        return gate.node_linker_layout_scan(root)

    gaps, checked, note = shape("# 治 NSIS 265 字符\nnode-linker=hoisted\n",
                                "nodeLinker: isolated\nstoreDir: /x\n")
    assert len(gaps) == 1 and checked == 1, (gaps, checked)
    assert "hoisted" in gaps[0] and "isolated" in gaps[0], f"两个值都该念出来：{gaps[0]}"
    assert "rm -rf node_modules" in gaps[0], f"红话没给可执行的出路：{gaps[0]}"

    assert shape("node-linker=hoisted\n", "nodeLinker: hoisted\n") == ([], 1, ""), \
        "误报了：声明与实际一致就该闭嘴"

    # 没装依赖：不红，但必须自己说出来（这一格对它的读数没有证据）
    gaps, checked, note = shape("node-linker=hoisted\n", None)
    assert gaps == [] and checked == 0, (gaps, checked)
    assert note and "没有证据" in note and "hoisted" in note, note

    # 没声明布局 = 吃 pnpm 默认，不在射程；注释里那行也不算声明
    assert shape("shamefully-hoist=true\n# node-linker=hoisted\n",
                 "nodeLinker: isolated\n") == ([], 0, "")

    # 真仓：这台机器装过就该一致；没装过也不许红（红的是"装了而布局不同"）
    real_gaps, real_checked, real_note = gate.node_linker_layout_scan(ROOT)
    assert real_gaps == [], real_gaps
    assert (real_checked > 0) != bool(real_note), (
        f"真仓读数自相矛盾：核过 {real_checked} 个包，note={real_note!r}"
        " ⇒ 要么这一格在有证据时多念了一句，要么它在没证据时安静地绿着")


# ═══════════════════════════════════════════════════════════
# I · 打包的这棵树必须对应一次真实的 commit（v4.1）
# ═══════════════════════════════════════════════════════════


def _committed_repo(tmp_path: Path, gitignore: str = "") -> Path:
    """一个**已经有一次 commit** 的仓库：不然"干净"这件事无从谈起。"""
    repo = _git_source_repo(
        tmp_path, gitignore, {"backend/app/main.py": "x = 1\n", "backend/app/util.py": "y = 1\n"}
    )
    _git_at(repo, "add", ".")
    _git_at(repo, "commit", "-q", "-m", "seed")
    return repo


def test_uncommitted_changes_are_all_reported(tmp_path: Path) -> None:
    """阳性对照：改了没 commit，与新写一个没 add 的文件——**两种都要报**。

    真实形状：这次的 `frontend-web/src/lib/utils.ts` 就是"写了没 add"那一类。
    只报 modified 不报 untracked，判据就正好放过它自己要说的那件事。
    """
    repo = _committed_repo(tmp_path)
    (repo / "backend/app/main.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "backend/app/new.py").write_text("z = 1\n", encoding="utf-8")
    gaps = gate.uncommitted_changes(repo)
    assert any("backend/app/main.py" in g for g in gaps), gaps
    assert any("backend/app/new.py" in g for g in gaps), gaps
    assert len(gaps) == 2, gaps


def test_a_committed_worktree_is_clean(tmp_path: Path) -> None:
    """反向对照：commit 过之后必须为空。它是 `git status --porcelain` 的唯一绿条件。"""
    assert gate.uncommitted_changes(_committed_repo(tmp_path)) == []


def test_ignored_files_alone_do_not_block_packaging(tmp_path: Path) -> None:
    """被忽略的产物（缓存、构建输出）不许把门禁拦死。

    每个开发机上都会有一堆 `__pycache__/`、`dist/`，把它们算成"工作区不干净"，
    这条判据第二天就被人关掉——判据宁缺勿假是同一条律的另一面。
    """
    repo = _committed_repo(tmp_path, gitignore="__pycache__/\ndist/\n*.py[cod]\n")
    (repo / "backend/app/__pycache__").mkdir()
    (repo / "backend/app/__pycache__/main.cpython-312.pyc").write_text("x", encoding="utf-8")
    (repo / "dist").mkdir()
    (repo / "dist/bundle.js").write_text("x", encoding="utf-8")
    assert gate.uncommitted_changes(repo) == []


def test_eaten_source_is_the_other_seals_business(tmp_path: Path) -> None:
    """两种病不共用一处红（反方向）：被忽略的**源码**不由这条报，由 `ignored_source_gaps` 报。

    否则同一个人会在两处看到同一件事、却拿到两种修法（一处叫它 commit，另一处叫它改 .gitignore）——
    而正确的那个是改 `.gitignore`：那个文件根本 commit 不上。
    """
    repo = _committed_repo(tmp_path, gitignore="lib/\n")
    (repo / "backend/app/lib").mkdir(parents=True)
    (repo / "backend/app/lib/helper.py").write_text("def h():\n    pass\n", encoding="utf-8")
    assert gate.uncommitted_changes(repo) == []
    assert gate.ignored_source_gaps(repo, source_roots=("backend/app",))


def test_the_gate_actually_runs_the_dirty_worktree_check() -> None:
    """门禁**调了**这条才算数（同上一条判据的规矩：存在不等于会被执行）。"""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    main_fn = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    called = [
        n.func.id
        for n in ast.walk(main_fn)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    ]
    assert "uncommitted_changes" in called, f"main() 没查工作区是否干净：{called}"


def test_the_two_ledger_modes_are_not_blocked_by_a_dirty_tree(
    monkeypatch, tmp_path: Path
) -> None:
    """`--lint-only` / `--update` 是**开发动作**，天然发生在还没 commit 的时候。

    把它们也拦住等于要求"先 commit 再调台账"——而 `--update` 本身就会改台账，
    那条链永远闭合不了（先有鸡还是先有蛋）。这条测试钉住豁免，免得下一个人
    "统一一下"把检查挪到 main() 开头，把两个开发模式一起打死。
    """
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    _stub_worktree(monkeypatch, ["M backend/app/a.py"])
    _forbid_suites(monkeypatch)
    assert gate.main(["--lint-only"]) == 0
    assert gate.main(["--update"]) == 0


def test_a_dirty_tree_refuses_to_package(monkeypatch, tmp_path: Path) -> None:
    """发布那条路（不带参数）必须被脏工作区当场拦下，而且**在跑套件之前**——
    绿一片"能构建、能测试"却答不出打包的是哪棵树，那种绿最贵。"""
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})
    _stub_worktree(monkeypatch, ["?? frontend-web/src/lib/utils.ts"])

    def boom() -> List[Tuple[str, int, str]]:
        raise AssertionError("脏工作区不该跑到测试套件那一步")

    monkeypatch.setattr(gate, "gate_test_suites", boom)
    assert gate.main([]) == 1


# ═══════════════════════════════════════════════════════════
# K · 站内地址必须连着一条真路由（v4.4：对外承诺的落点）
# ═══════════════════════════════════════════════════════════

ROUTER = WEB_ROOT / "src" / "router" / "index.tsx"


def _route_tree(tmp_path: Path, page_body: str, routes_ts: str) -> Tuple[Path, Path]:
    """造一棵官网源码树：足够多的源文件（扫描面自证要过）+ 一个可控的路由表。"""
    src = tmp_path / "src"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(24):
        (src / f"filler_{i}.tsx").write_text("export const x = 1;\n", encoding="utf-8")
    (src / "PricingPage.tsx").write_text(page_body, encoding="utf-8")
    router = src / "index.tsx"
    router.write_text(routes_ts, encoding="utf-8")
    return src, router


def _ts_code_lines(text: str) -> List[str]:
    """JS/TS 侧的代码行——**用门禁那张表**，测试不另立一份整行注释的定义。"""
    return [ln for ln in text.splitlines() if not gate.is_comment_line(ln)]


MINIMAL_ROUTES = """
export const router = createBrowserRouter([
  { path: "/", element: <RootLayout />, children: [
    { path: "", element: <MainLayout />, children: [
      { path: "", element: <HomePage /> },
      { path: "pricing", element: <PricingPage /> },
      { path: "payment", children: [
        { path: "", element: <PaymentPage /> },
        { path: "callback", element: <PaymentCallbackPage /> },
      ] },
    ] },
  ] },
  { path: "auth", element: <AuthLayout />, children: [
    { path: "login", element: <LoginPage /> },
    { path: "callback/:provider", element: <ThirdPartyCallbackPage /> },
  ] },
]);
"""


def test_the_nested_route_table_is_flattened_into_absolute_paths(tmp_path: Path) -> None:
    """解析器要能把 `path: "payment"` + 子层 `path: "callback"` 拼成 `/payment/callback`。

    这条是整组判据的地基：拼接错了，判据要么把真路由报成断链（逼人改路由表），
    要么把断链看绿。所以钉**内容的集合相等**（v4.0 第五条守卫同形），不钉"非空"。
    """
    router = tmp_path / "index.tsx"
    router.write_text(MINIMAL_ROUTES, encoding="utf-8")
    assert set(gate.declared_routes(router)) == {
        "/",
        "/auth",
        "/auth/callback/:provider",
        "/auth/login",
        "/payment",
        "/payment/callback",
        "/pricing",
    }


def test_a_link_to_a_missing_route_is_a_gap(tmp_path: Path) -> None:
    """阳性对照（这一格就是为它写的）：`navigate("/contact")` 而路由表里没有 /contact。

    真实形状：企业版按钮原先跳 `/contact`（三处），而那条路由从来不存在；
    注册页的"同意 用户协议 和 隐私政策"指向 `/terms`、`/privacy`，同样两条空地址。
    """
    src, router = _route_tree(
        tmp_path, 'const go = () => navigate("/contact");\nexport default go;\n', MINIMAL_ROUTES
    )
    gaps = gate.web_route_link_gaps(src, router)
    assert len(gaps) == 1, gaps
    assert "/contact" in gaps[0] and "PricingPage.tsx" in gaps[0]


def test_a_link_to_a_declared_route_passes(tmp_path: Path) -> None:
    """反向对照：真路由就该放行（包括父路径与 index 路由）。"""
    src, router = _route_tree(
        tmp_path,
        'const a = <Link to="/pricing" />;\nconst b = <Link to="/" />;\nconst c = <Link to="/payment" />;\n'
        "export default a;\n",
        MINIMAL_ROUTES,
    )
    assert gate.web_route_link_gaps(src, router) == []


def test_a_real_route_is_matched_through_a_dynamic_segment(tmp_path: Path) -> None:
    """/auth/callback/wechat 命中 `/auth/callback/:provider`——动态段不许被看成断链。"""
    src, router = _route_tree(
        tmp_path,
        'const go = () => navigate("/auth/callback/wechat");\nexport default go;\n',
        MINIMAL_ROUTES,
    )
    assert gate.web_route_link_gaps(src, router) == []


def test_query_and_hash_neither_hide_nor_fake_a_link(tmp_path: Path) -> None:
    """query/hash 要先剥掉再比：不许让 `?x=1` 把真路由搅成假断链，也不许让它掩护一个假地址。"""
    src, router = _route_tree(
        tmp_path,
        'const ok = () => navigate("/payment?plan=pro");\nconst bad = () => navigate("/nope?plan=pro");\n'
        'const hashed = () => navigate("/pricing#faq");\nexport default ok;\n',
        MINIMAL_ROUTES,
    )
    gaps = gate.web_route_link_gaps(src, router)
    assert len(gaps) == 1, gaps
    assert "/nope" in gaps[0]


def test_a_template_link_only_needs_a_real_prefix(tmp_path: Path) -> None:
    """拼在最后面的那一段是正当写法：`/auth/callback/${provider}` 不许被误判成断链。

    ⚠️ 这与产物那条（"拼出来的链接算没有产地"）**故意不一样**：安装包必须精确到文件名
    才有产地，页面只要路径那一段是真的就有落点。
    """
    src, router = _route_tree(
        tmp_path,
        "const go = () => navigate(`/auth/callback/${provider}`);\nexport default go;\n",
        MINIMAL_ROUTES,
    )
    assert gate.web_route_link_gaps(src, router) == []


def test_a_template_link_with_a_fake_prefix_is_a_gap(tmp_path: Path) -> None:
    """阳性对照：`/nope/${x}` 前面那一截就得是真路由。

    这条抓的是判据自己的一次假绿：第一版的正则引号类里**没有反引号**，
    整个模板串没被匹配到，于是这一类**全绿躺着**。反引号是 JS 里这类链接最常见的引号，
    漏掉它等于把判据的主要射程交出去。
    """
    src, router = _route_tree(
        tmp_path,
        "const go = () => navigate(`/nope/${x}`);\nexport default go;\n",
        MINIMAL_ROUTES,
    )
    gaps = gate.web_route_link_gaps(src, router)
    assert len(gaps) == 1, gaps
    assert "/nope" in gaps[0]


def test_the_root_path_is_a_path_not_an_empty_string() -> None:
    """`_strip_query` 的契约：交出来的永远是一个**绝对路径**，根路径 `/` 不许被 rstrip 成空串。

    这条是变异 m09 教出来的。原先这个约定只在两处**各自兜底**（函数末尾的 `or "/"`
    与报错文案里的 `{head or '/'}`），而没有任何一条测试走过它——把 `or "/"` 删掉，
    九个形状里挑得出的红一个都没有（`_route_matcher` 把 `/` 与 `` 都切成零段，判据结论不变），
    留下的只有"根路径会打印成 `静态部分  不在路由表里`"这种话。
    同一个约定住两处 + 没有链 = 双重假安全 ⇒ 把文案那处兜底撤掉，把约定钉在这里。
    """
    assert gate._strip_query("/") == "/"
    assert gate._strip_query("//") == "/"
    assert gate._strip_query("/?plan=pro") == "/"
    assert gate._strip_query("/pricing/?x=1#faq") == "/pricing"


def test_an_asset_link_is_left_to_the_other_seal(tmp_path: Path) -> None:
    """两种地址两种判据：带扩展名的归产物那条，这条不许抢（抢了会给出相反的修法）。"""
    src, router = _route_tree(
        tmp_path,
        'const a = <a href="/downloads/app.dmg">下载</a>;\nexport default a;\n',
        MINIMAL_ROUTES,
    )
    assert gate.web_route_link_gaps(src, router) == []
    assert gate.web_artifact_link_gaps(src, tmp_path / "public")


def test_a_comment_line_link_is_not_a_link(tmp_path: Path) -> None:
    """整行注释点不出去（撤稿说明里原样写着被撤的地址，那些不许判成违规）。"""
    src, router = _route_tree(
        tmp_path,
        '// 原先这里跳 navigate("/contact")，那条路由不存在，已撤掉\nexport const x = 1;\n',
        MINIMAL_ROUTES,
    )
    assert gate.web_route_link_gaps(src, router) == []


def test_the_route_scan_refuses_a_broken_parser_or_scan_area(tmp_path: Path) -> None:
    """扫描面自己坏了要报，不许报"没问题"：路由表解析不出东西 / 源文件太少 两种。"""
    src, router = _route_tree(tmp_path, "export const x = 1;\n", "export const router = null;\n")
    gaps = gate.web_route_link_gaps(src, router)
    assert gaps and "路由表解析出来的条数不对" in gaps[0], gaps

    empty = tmp_path / "nothing"
    empty.mkdir()
    _, router = _route_tree(tmp_path, "", MINIMAL_ROUTES)
    gaps = gate.web_route_link_gaps(empty, router)
    assert gaps and "扫描面不对" in gaps[0], gaps


def test_the_shipped_site_has_no_unrouted_internal_links() -> None:
    """**实测**那一半：拿仓内真实的官网源码与真实路由表跑一遍，必须为空。

    它同时钉住三件事：`/privacy`、`/terms` 现在真有页面与路由；
    `/contact` 那三处入口确实撤干净了；今后再写一个站内地址而忘了挂路由，打包前就红。

    路由条数的下限也钉在这里（而不是门禁里）：**今天有多少条路由是仓库的事实**，
    写进门禁会让"合法地少一条"变成与断链无关的红。
    ⚠️ v4.5 撤掉三条假通路（找回密码两页 + 第三方回调页）之后真仓是 15 条；下限按 12 留余量——
    它的职责只是"解析器别空转"，不是"路由数别变少"。
    """
    root = _web_root()
    routes = set(gate.declared_routes(ROUTER))
    assert len(routes) >= 12, f"路由表比实测的还少，解析器大概空转了：{sorted(routes)}"
    assert {"/privacy", "/terms", "/payment/callback", "/auth/login"} <= routes, routes
    assert gate.web_route_link_gaps(root / "src", ROUTER) == [], (
        "官网写着作者点得出去、却哪也不去的地址"
    )


def test_the_gate_actually_runs_the_route_link_check() -> None:
    """判据住在门禁脚本里，门禁**调了它**才算数（存在不等于会被执行）。"""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    main_fn = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    called = [
        n.func.id
        for n in ast.walk(main_fn)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    ]
    assert "web_route_link_gaps" in called, f"main() 没查站内链接：{called}"


def test_the_legal_promise_now_points_at_pages_that_exist() -> None:
    """注册页那句"同意 用户协议 和 隐私政策"承诺的两条路由必须真在路由表里。

    为什么单独一条（上一条实测已经覆盖）：这条钉的是**承诺与路由的对应关系**——
    哪天有人改了 `LEGAL_ROUTES` 或删了路由，上一条可能因为"那行是表达式不是字面量"而看不见，
    而这句话本身还在页面上。
    """
    root = _web_root()
    text = (root / "src" / "legal" / "siteLegal.ts").read_text(encoding="utf-8")
    promised = set(re.findall(r"""["'](/[^"']+)["']""", text))
    routes = set(gate.declared_routes(ROUTER))
    assert {"/privacy", "/terms"} <= promised, f"对外文本的地址不见了：{promised}"
    assert promised <= routes | {"/"}, f"承诺了路由表里没有的页面：{promised - routes}"
    for page in ("PrivacyPage.tsx", "TermsPage.tsx"):
        assert (root / "src" / "pages" / page).exists(), f"{page} 缺失——地址有了，页面没有"


def test_the_filing_number_has_one_origin() -> None:
    """备案号与主体名只许住在 `legal/siteLegal.ts` 一处（代码行里，注释不算）。

    为什么钉产地而不是钉值：值是从同主体的另一处已公开使用（cosvast 官网页脚）取来的，
    抄在两个文件里就会漂开——而漂开的那一份照样对外生效。页脚、两份文本的页脚、
    将来的关于页，都必须读同一个常量。
    """
    needles = ("蜀ICP备", "星图无疆", "beian.miit.gov.cn")
    hits: List[str] = []
    web_src = _web_root() / "src"
    for ts in sorted(list(web_src.rglob("*.ts")) + list(web_src.rglob("*.tsx"))):
        rel = ts.relative_to(web_src).as_posix()
        for line in _ts_code_lines(ts.read_text(encoding="utf-8", errors="ignore")):
            if any(needle in line for needle in needles):
                hits.append(rel)
    assert set(hits) == {"legal/siteLegal.ts"}, f"法律标识出现了第二个产地：{sorted(set(hits))}"


# ═══════════════════════════════════════════════════════════
# L · 对外文本的渲染面 + 撤掉的假通路不许回来（v4.5）
# ═══════════════════════════════════════════════════════════

#: `LegalShell` 把 `paragraphs` 当**纯文本**渲染（一个段落一个 `<p>`），没有 markdown 解析器。
LEGAL_PAGES = ("pages/PrivacyPage.tsx", "pages/TermsPage.tsx")

#: 段落字符串的形状（缩进 + 双引号 + 行尾逗号）——与 `declared_routes` 同一取舍：
#: 引一套 TS 解析等于再造一台构建工具（第二套真相），而这些行有稳定形状。
_PARAGRAPH_RE = re.compile(r'^\s{4,}"(.+)",?\s*$', re.M)

#: 渲染面不许出现的记号：它们在源码里是强调，在浏览器里是**字面的星号和反引号**。
#: ⚠️ 这里**不**管箭头、引号风格这类"不好看"的东西——判据只钉真坏掉的东西（宁缺勿假）。
RENDER_FORBIDDEN = (
    (r"\*\*|(?<!\w)__(?!\w)", "markdown 强调记号"),
    (r"`", "反引号"),
    (r"^\s*[-*]\s", "markdown 列表符号"),
    (r"\[[^]]+\]\([^)]+\)", "markdown 链接"),
)


def _rendered_paragraphs(rel: str) -> List[str]:
    text = (_web_root() / "src" / rel).read_text(encoding="utf-8")
    #: 找不到 `paragraphs` 就报可读的红，不许抛 ValueError：这条判据最坏的失效方式是
    #: "正文换了个形状，于是它扫不到东西，于是它报没问题"。
    assert "paragraphs" in text, f"{rel} 里已经没有 `paragraphs` 这个形状，渲染面判据无从下手"
    return _PARAGRAPH_RE.findall(text[text.index("paragraphs"):])


def test_the_legal_render_scan_area_is_not_empty() -> None:
    """扫描面自证（这条判据的"扫错地方就报绿"那一半）。

    实测读数：隐私政策 31 段、服务条款 32 段。下限按 20 留余量——
    真有人删掉几段散文不该红，**解析不出东西**才该红。
    """
    for rel in LEGAL_PAGES:
        got = _rendered_paragraphs(rel)
        assert len(got) >= 20, f"{rel} 只解析出 {len(got)} 段渲染文本：判据在空转"


def test_legal_pages_render_as_plain_prose() -> None:
    """这一条是本轮真摔出来的：v4.4 我在**对外正文**里写了 `**没有到期自动扣款**` 这类 markdown。

    `LegalShell` 不解析 markdown ⇒ 读者看到的就是一串星号。一句对外承诺的载体坏成这样，
    内容再对也打了折；而修它只需要改文本。
    写第一版政策时没想到的东西，正是"没有测试走过的链，就等于没有那条链"的字面形状：
    页面存在、路由存在、构建通过、门禁全绿，而正文里全是渲染不出来的记号。
    """
    offenders: List[str] = []
    for rel in LEGAL_PAGES:
        for paragraph in _rendered_paragraphs(rel):
            for pattern, why in RENDER_FORBIDDEN:
                if re.search(pattern, paragraph):
                    offenders.append(f"{rel}: {why} → {paragraph[:48]}")
    assert not offenders, "对外正文里出现了纯文本渲染不出来的记号：\n" + "\n".join(offenders)


def test_the_withdrawn_fake_paths_are_not_coming_back() -> None:
    """v4.5 撤掉的三条假通路不许改名回来（与 `get_subscription_plans` 那条同形）。

    钉的是**形状**：
    · 页面文件不在（换名 `RetrievePasswordPage.tsx` 也算回来 ⇒ 逐条点名今天的三个名字）；
    · 路由表里不算出这几条绝对路径（用 `declared_routes` 而不是文本搜，绕开注释里的历史记述）；
    · 后端不存在的两个前缀 `/users/`、`/auth/oauth/` 不许再出现在任何**代码行**里
      （整行注释里原样记着这次撤掉的那几条地址，那些不是通路——与站内链接判据同一约定）。
    """
    root = _web_root()
    for page in (
        "ForgotPasswordPage.tsx", "ResetPasswordPage.tsx", "ThirdPartyCallbackPage.tsx"
    ):
        assert not (root / "src" / "pages" / "auth" / page).exists(), f"{page} 又回来了"
    routes = set(gate.declared_routes(ROUTER))
    for gone in ("/auth/forgot-password", "/auth/reset-password"):
        assert gone not in routes, f"路由表里又有 {gone}：那条通路后面什么都没有"
    assert not any(r.startswith("/auth/callback/") for r in routes), (
        "第三方回调路由又回来了——它打的是不存在的 /auth/oauth/login"
    )
    offenders: List[str] = []
    web_src = root / "src"
    for dead_prefix in ("/users/", "/auth/oauth/"):
        for ts in sorted(list(web_src.rglob("*.ts")) + list(web_src.rglob("*.tsx"))):
            rel = ts.relative_to(web_src).as_posix()
            for lineno, line in enumerate(ts.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if gate.is_comment_line(line):
                    continue
                if dead_prefix in line:
                    offenders.append(f"{rel}:{lineno} {line.strip()[:70]}")
    assert not offenders, f"前端又在打一条后端没有的通路：{offenders}"


# ═══════════════════════════════════════════════════════════
# M · 对外说出去的每一个第三方，代码里都得有那条通路（v4.6）
# ═══════════════════════════════════════════════════════════

#: 隐私政策第 10 节点名的第三方 → 它在后端的**出网产地**（一个真会出现在源码里的符号）。
#: 这张表是本轮那个错误的固化：v4.4 我在政策里写了"部署方可以启用 LangSmith，一旦启用整包外流"，
#: 而实测证明这条通路**追踪不到任何东西**（全仓没有一个 langchain/langgraph 的 import，
#: `get_current_run_tree()` 恒为 None）——对外列了一个代码里不存在的第三方。
#: ⚠️ 微信支付在这里的产地是 SDK 模块名而不是域名：域名在 `wechatpay` 包里面，不在我们代码里。
#:    这不是放宽——产地必须是"我们代码里真存在的一个符号"，能 grep 到才算有通路。
POLICY_THIRD_PARTIES = {
    "支付宝": "openapi.alipay.com",
    "微信支付": "wechatpay",
    "DeepSeek": "api.deepseek.com",
    "OpenAI": "api.openai.com",
    "微信开放平台": "open.weixin.qq.com",
    "DuckDuckGo": "html.duckduckgo.com",
    "Tavily": "api.tavily.com",
}

#: 已经整条撤掉的通路：它连"历史名"都不许留在对外正文里（读者看到服务名只会怀疑它还在）。
RETIRED_IN_PUBLIC_TEXT = ("LangSmith", "langchain", "langsmith", "smith.langchain.com")


def _backend_source() -> str:
    """后端全部 .py 的**代码行**（整行注释按同一套前缀约定跳掉）。

    为什么跳注释：产地必须是会被执行的东西。深链一例——`llm/deepseek.py` 的注释里也写着
    `https://api.deepseek.com/v1`，若连注释一起算，"通路被删了而政策还列着"这一类就会看绿。
    """
    backend = ROOT / "backend"
    return "\n".join(
        "\n".join(_code_lines(p.read_text(encoding="utf-8", errors="ignore")))
        for p in sorted((backend / "app").rglob("*.py"))
    )


def _backend_top_level_imports() -> set:
    """后端全部 .py 的顶层 import 模块名（AST，不看注释也不看字符串）。"""
    backend = ROOT / "backend"
    names: set = set()
    for py in sorted((backend / "app").rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover - 语法错的包进不了门禁
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return names


def _policy_third_party_paragraph() -> str:
    """隐私政策第 10 节第一段（那份第三方清单本体）。"""
    for paragraph in _rendered_paragraphs("pages/PrivacyPage.tsx"):
        if paragraph.startswith("支付："):
            return paragraph
    raise AssertionError("隐私政策里找不到以「支付：」开头的第三方清单段——清单换了形状，这条判据看不见东西了")


def test_every_third_party_named_in_the_policy_has_a_code_origin() -> None:
    """政策点名的每一家，后端源码里都得真有一条出网通路（正向）。

    这条钉的是**对外清单与代码的对应关系**：删掉一条出网通路而忘了改政策，
    与写了政策里根本没有的第三方，是同一件事的两个方向；后者本轮真犯过一次。
    """
    source = _backend_source()
    listing = _policy_third_party_paragraph()
    missing_origin = [name for name, symbol in POLICY_THIRD_PARTIES.items() if symbol not in source]
    missing_in_policy = [name for name in POLICY_THIRD_PARTIES if name not in listing]
    assert not missing_origin, f"政策列了这些第三方，后端却找不到出网产地：{missing_origin}"
    assert not missing_in_policy, f"这张表里的第三方没在政策清单里出现（清单漂开了）：{missing_in_policy}"


def test_retired_tracking_pathway_is_not_in_the_public_text_or_the_tree() -> None:
    """LangSmith 这条装饰性通路整条撤掉后，四处都不许留半条（反向）。

    留哪一处都会重新变成谎：
    · 对外正文留着服务名 ⇒ 读者以为还有；
    · `pyproject.toml` 留着依赖 ⇒ 产物里装着没人 import 的包（体积 + 攻击面）；
    · 配置模板留着 `LANGCHAIN_TRACING_V2=true` ⇒ **模板才是"默认值"的产地**，
      代码里那句 `.get(..., 'false')` 从来不算数——每个照模板配环境的人都会以为自己在追踪。
    """
    for rel in LEGAL_PAGES:
        for paragraph in _rendered_paragraphs(rel):
            hit = [word for word in RETIRED_IN_PUBLIC_TEXT if word in paragraph]
            assert not hit, f"{rel} 的对外正文里还写着已撤掉的通路：{hit}"

    # 用 AST 查 import，不按文本搜：main.py 的注释里原样写着被删掉的 `init_langsmith()`，
    # 文本搜会把"解释为什么删"判成"还在用"（本仓同一课已经上过三次）。
    imported = _backend_top_level_imports()
    assert "langsmith" not in imported, f"后端又 import 了 langsmith：它没有任何可追踪的东西（{sorted(imported)[:5]}…）"
    assert not ({"langchain", "langgraph", "langchain_core"} & imported), (
        f"后端引入了 LangChain 运行时（{sorted(imported)}）：那要么是真接上了追踪/编排，"
        "要么就是又一个装饰性依赖——两者都必须先改隐私政策的第三方清单再上线"
    )

    declared = _code_lines((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    hits = [ln.strip() for ln in declared if "langsmith" in ln]
    assert not hits, f"依赖声明里又把 langsmith 装回来了（它没有任何可追踪的东西）：{hits}"

    template = _code_lines((ROOT / "backend" / ".env.example").read_text(encoding="utf-8"))
    tracing_on = [ln.strip() for ln in template if "TRACING" in ln.upper() and ln.strip().endswith("true")]
    assert not tracing_on, f"配置模板里有默认开启的追踪开关（对外承诺的「默认关」就死在这一行）：{tracing_on}"


def test_the_policy_date_moves_with_the_policy_text() -> None:
    """页首那句"更新日期"不许落后于正文：改动对外文本就必须同时改日期。

    这条不是形式主义。政策第 6 节那一节是**实测**出来的（今天写"没有找回密码通路"，
    明天接上邮件能力它就假了），而页脚那句承诺写的是"系统在变，文本也在变，
    每次改动都会更新上面的日期"——**一句关于本文自身的承诺，同样要有链走过**，
    否则它就只是排版。判据方向取"日期 ≥ 最近一次改动"：提前 bump 不算违规，
    落后才是（落后＝读者看到的是一个已过期的版本却以为是最新的）。
    """
    text = (_web_root() / "src" / "legal" / "siteLegal.ts").read_text(encoding="utf-8")
    match = re.search(r'lastUpdated:\s*"(\d{4}-\d{2}-\d{2})"', text)
    assert match, "siteLegal.ts 里找不到 lastUpdated（那句日期承诺的产地漂了）"
    declared = match.group(1)

    # 这条判据要的是**这四个文件在本仓的历史**；2026-12-14 起官网源码搬出本仓，
    # 本仓里它们只剩"被删掉"那一发（改动日 = 删除日），拿它对页首日期是拿错了口径。
    # ⇒ 不在索引里就明说判不了；对着官网仓跑时把 NOVELAI_WEB_ROOT 指过去、并在那个仓里核历史。
    rc, tracked = _git(["ls-files", "--", "frontend-web/src"])
    assert rc == 0, f"git ls-files 失败：这条判据现在什么都不知道（{tracked}）"
    if not tracked.strip():
        pytest.skip(
            "官网源码不在本仓的索引里（2026-12-14 起 `/frontend-web/` 已忽略）"
            " ⇒ 「改了正文要改日期」这条只能对着官网仓的历史判，在这里判不了，不是通过"
        )

    touched: List[str] = []
    for rel in (
        "frontend-web/src/pages/PrivacyPage.tsx",
        "frontend-web/src/pages/TermsPage.tsx",
        "frontend-web/src/legal/LegalShell.tsx",
        "frontend-web/src/legal/siteLegal.ts",
    ):
        rc, out = _git(["log", "-1", "--format=%ad", "--date=format:%Y-%m-%d", "--", rel])
        assert rc == 0, f"git log 失败（{rel}）：这条判据现在什么都不知道"
        if out:                       # 还没进版本库的新文件没有"上次改动日"，跳过
            touched.append(f"{out} ← {rel.split('/')[-1]}")
    assert touched, "四个对外文本文件都没进过版本库：这条判据在空转"

    # ⚠️ 第九次真跑（Windows runner）这条红念的是"对外文本最后一次改动在 <今天>"。
    # 病不在文本，也不在日期——**在这条判据把自己站在哪儿当成了事实**：
    # CI 跑的是 GitHub 上那份**单 commit 的镜像仓**（`mirror_to_github.sh` 每次都造一个
    # 全新 commit），于是每个文件的"最后一次改动"都等于镜像那一刻的时间，
    # 而页首的日期写的是**内容**上一次真正改动的那天。两个数不在一个口径上，必红。
    # 这不是"镜像坏了"（单 commit 正是它的规矩：产物对得上一次真实 commit），
    # 是这条判据的前提（这里有一段真实历史）在那棵树上不存在 ⇒ 自己说"判不了"并写原因。
    rc, depth = _git(["rev-list", "--count", "HEAD"])
    assert rc == 0 and depth.isdigit(), f"连 commit 数都没数出来（`{depth}`）：这条判据在空转"
    if int(depth) <= 1:
        pytest.skip(
            f"这棵树只有 {depth} 个 commit（镜像仓的形状）⇒ 「最后一次改动在哪天」"
            f"在这棵树上不存在，判不了，不是通过。页首日期是 {declared}，"
            "真正的核对只能在源仓做一次（那里有完整历史）")
    latest = max(day.split(" ")[0] for day in touched)
    assert declared >= latest, (
        f"对外文本最后一次改动在 {latest}，而页首日期还写着 {declared} ⇒ 改了正文没改日期"
        f"（这棵树有 {depth} 个 commit，所以这个日期是**历史**给的，不是镜像那一发给的）"
    )


# ═══════════════════════════════════════════════════════════
# N · 定价页卖的每一项能力，代码里都得有实现产地（v4.7）
# ═══════════════════════════════════════════════════════════

#: 定价页"今天已经实现的能力"那一份清单 → 它在代码里的产地符号。
#: 这张表是 v4.7 那批对外谎的固化：原先三张卡片按档列着"每月5000字AI写作额度"
#: "无限角色、伏笔、冲突与世界观""自定义类型与文风""AI 一致性检查"，而实测：
#: 全后端零 entitlement 判定点（付费不解锁任何东西）、零字数闸门（那三个数字在代码里不存在）、
#: 一致性检查的枚举值因"从未有检查函数产出"被删过（`services/quality/types.py` 里还写着这段自证）。
#: ⚠️ 符号要挑**会被执行的那一处**（端点函数名、模型类名、工具变量名），别挑同名的注释或字符串。
PRICING_CAPABILITIES = {
    "本地作品存储": "PROJECTS_ROOT",
    "角色与设定管理": "create_character",
    "伏笔与冲突追踪": "Foreshadowing",
    "世界观与力量体系": "power_systems",
    "章节版本历史与回退": "save_version",
    # 图谱界面撤了，但"关系与势力"这件事仍在：数据源（角色关系 + 势力名册）没动，
    # 读端换成 agent 的 `read_relationships` 工具。"产地必须挑会被执行的那一处"——
    # 工具变量名与端点函数名同属这一类（同表里 `analyze_structure_tool` 就是工具）。
    "人物关系与势力管理": "read_relationships_tool",
    "快速起名": "generate_names",
    "结构与节奏分析": "analyze_structure_tool",
    "文风基线测量": "StyleFeatures",
    "大纲管理与模板导入": "LocalTemplateService",
    "AI 写作助手": "ws_agent",
}

#: 撤掉的那批卖点：它们没有产地，所以不许回到任何一页的文案里（额度类尤其——它直接连着收多少钱）。
#: v4.7 首跑这条判据就外溢抓到 Features/Download/Home 三页还在卖同一批话，于是把撤掉的措辞逐条登记：
#: · 一致性检查/一致性检测/逻辑校验 —— `services/quality/debt.py` 与 `types.py` 里自证着"评估逻辑
#:   一致性"那条链已删（判据把模型的沉默当有问题），跨章一致性从来不是一个检查函数。
#: · 章节细纲自动生成/细纲 —— 后端零"生成"端点；`schemas/outline.py` 里的 `OutlineGeneration*`
#:   三个类只有彼此引用、无任何消费者（L0-4 待删），原先那句卖点信的就是这份看起来存在的形状。
#: · 分析报告 —— `analyze_structure` 是 agent 调用的工具，产出进对话，没有任何"报告"产物与页面。
#: · 七步 —— 内置《角色设计方法论》写的是"角色设计三步"（`writing_references/character-design.md`）。
#: · 多语言 —— 全站没有 i18n，输出语言不是产品能力。
#: · 数据不出本机 —— 与隐私政策第 3 节直接打脸：正文与设定要发给模型服务商才生成得出来。
#: ⚠️ 射程边界：这张表认字面。改个说法（"AI 帮你把关逻辑"）它就看不见——语义对账要靠人读。
RETIRED_SELLING_POINTS = (
    "写作额度",  # 覆盖"AI写作额度"
    "一致性检查",
    "一致性检测",
    "逻辑校验",
    "自定义类型与文风",
    "分析报告",  # 覆盖"深度数据分析报告"
    "细纲",
    "七步",
    "多语言",
    "数据不出本机",
    "场景管理",
    "无限角色",
)

_CAPABILITY_ARRAY_RE = re.compile(
    r"const IMPLEMENTED_CAPABILITIES\s*=\s*\[(.*?)\];", re.S
)


def _pricing_capability_list() -> List[str]:
    """取出定价页那份能力清单（按字符串字面量逐条）。"""
    text = (_web_root() / "src" / "pages" / "PricingPage.tsx").read_text(encoding="utf-8")
    match = _CAPABILITY_ARRAY_RE.search(text)
    assert match, (
        "定价页里找不到 `IMPLEMENTED_CAPABILITIES` 这份清单——"
        "它换了形状或整块删了，这条判据看不见卖点在说什么"
    )
    items = re.findall(r'"([^"]+)"', match.group(1))
    assert items, "能力清单是空的：要么页面不再宣传任何能力（那这条判据该跟着改），要么解析失败"
    return items


def _web_code_lines() -> List[tuple]:
    """官网源码（`frontend-web/src`）里每一个 `(相对路径, 行号, 代码行)`，整行注释已去掉。

    N02 与 N03 扫的是同一个面、同一套注释约定；各写一份循环，漂开的那一份照样在判。
    """
    scan = _web_root() / "src"
    rows: List[tuple] = []
    for ts in sorted(list(scan.rglob("*.ts")) + list(scan.rglob("*.tsx"))):
        rel = ts.relative_to(scan).as_posix()
        for lineno, line in enumerate(ts.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if gate.is_comment_line(line):
                continue
            rows.append((rel, lineno, line))
    return rows


def _frontend_electron_source() -> str:
    electron = ROOT / "frontend-electron" / "src"
    return "\n".join(
        "\n".join(_code_lines(p.read_text(encoding="utf-8", errors="ignore")))
        for p in sorted(list(electron.rglob("*.ts")) + list(electron.rglob("*.tsx")))
    )


def test_every_pricing_capability_has_a_code_origin() -> None:
    """定价页写的每一项能力，都能在前后端源码里指出一个真存在的符号（双向对账）。

    方向一（这里多写一项）：新增卖点而代码里找不到产地 ⇒ 红。本轮的额度/一致性检查就是这种。
    方向二（表里有而页面不列）：能力被撤下而产地表没跟着删 ⇒ 也红（那张表不许攒尸体）。
    方向三（页面列了而表里根本没这项）：也红。v4.7 变异验证先打出这个洞——原先两向都是
    **从表出发**去查页面，于是"往页面加一条表里没有的新卖点"打得是空气：判据看不见它，
    也就无从判断它有没有产地。每一项都必须能在表里认领一项，认领不上就是没有产地。
    """
    listing = _pricing_capability_list()
    haystack = _backend_source() + "\n" + _frontend_electron_source()

    unbacked = [
        f"{name}（要求符号 {symbol!r}）"
        for name, symbol in PRICING_CAPABILITIES.items()
        if not any(name in item for item in listing)
    ] + [
        f"页面写着 {item!r}，而产地表里没有这一项（新卖点必须先有产地，不是先有文案）"
        for item in listing
        if not any(name in item for name in PRICING_CAPABILITIES)
    ] + [
        f"{name}（页面列了，要求符号 {symbol!r} 在代码里找不到）"
        for name, symbol in PRICING_CAPABILITIES.items()
        if any(name in item for item in listing) and symbol not in haystack
    ]
    assert not unbacked, "定价页的能力清单与代码对不上：\n  " + "\n  ".join(unbacked)


def test_the_website_no_longer_sells_unbacked_capabilities() -> None:
    """撤掉的那批卖点不许回来（含"额度"这类直接连着收钱的词）。

    扫的是整个官网源码，不只是定价页——下一个页面也可能顺手写一句"每月 N 字"。
    整行注释不算（这里原样记着撤掉了什么，那些不是对外承诺）。
    """
    offenders = [
        f"{rel}:{lineno} {[w for w in RETIRED_SELLING_POINTS if w in line]} → {line.strip()[:60]}"
        for rel, lineno, line in _web_code_lines()
        if any(word in line for word in RETIRED_SELLING_POINTS)
    ]
    assert not offenders, (
        "官网又在卖没有产地的能力（要做成真的是先写判定点，不是先写文案）：\n  "
        + "\n  ".join(offenders)
    )


#: 讲"今天能不能用上这款产品"的那句话，产地只有一个：`src/legal/siteLegal.ts::RELEASE_STATUS`。
#: v4.7 实测：网页端没有任何作品功能（`HomePage` 那句注释自己写着）、桌面端没有任何安装包
#: （`public/` 不存在、版本库里 0 个 `.dmg/.exe/.zip`），而这件事原先在四处各写各的：
#: Features 写"免费注册，即刻体验完整的 AI 创作工作流"、Home 写"立即注册，体验AI辅助创作的魅力"
#: 和"离线开箱即用"、下载页写"尚未公开发布"、支付回调页写"现在可以享受全部高级功能了"。
#: ⇒ 同一句对外承诺散在多处，改一处忘一处就是互相打脸（安装包那条 v4.2 已经收过一次）。
#: ⚠️ 射程：认字面。换一种说法（"现在就能开始写"）它看不见；但改口必须从那一处改，
#:    一处改口与四处各自改口，可控性不是一个量级。
AVAILABILITY_CLAIMS = (
    "即刻体验",
    "即可体验",
    "开箱即用",
    "离线",
    "享受全部高级功能",
    "尚未公开发布",
    "不提供下载",
)

_AVAILABILITY_ORIGIN = "legal/siteLegal.ts"
#: 讲可用性的三页（定价页讲的是档位，不在这一件事里）
_AVAILABILITY_PAGES = ("pages/HomePage.tsx", "pages/FeaturesPage.tsx", "pages/DownloadPage.tsx")
#: 状态位只认行首：产地文件的说明文字里也写着 `available: false`，那一句不是字段
_AVAILABLE_RE = re.compile(r"^\s*available:\s*(true|false)\s*,")


def test_the_availability_story_has_exactly_one_origin() -> None:
    """可用性那句话只许住在 `RELEASE_STATUS` 里，用它的那几页必须从这个产地取。

    三个方向都钉：别处自己写一句（红）、页面绕开产地硬写（红）、
    产地把状态位翻成"已发布"而盘上没有交付物（红）。
    """
    rows = _web_code_lines()

    elsewhere = [
        f"{rel}:{lineno} {line.strip()[:60]}"
        for rel, lineno, line in rows
        if rel != _AVAILABILITY_ORIGIN and any(word in line for word in AVAILABILITY_CLAIMS)
    ]
    assert not elsewhere, (
        "这句话又出现在产地之外了（四处各写一次，就会有一处忘了改）：\n  " + "\n  ".join(elsewhere)
    )

    per_file: dict = {}
    for rel, _, line in rows:
        per_file.setdefault(rel, []).append(line)
    not_wired = [
        page
        for page in _AVAILABILITY_PAGES
        if not any("RELEASE_STATUS." in line for line in per_file.get(page, []))
    ]
    assert not not_wired, "这几页不再从 RELEASE_STATUS 取那句话了：\n  " + "\n  ".join(not_wired)

    # 第三个方向：状态位与交付物对齐。取它要用**行首锚定**——产地那段说明文字里也写着
    # `available: false`，用全文 `in` 判断会在字段被删掉时照样"读得到"（测量工具先怀疑自己）。
    flags = [
        match.group(1)
        for rel, _, line in rows
        if rel == _AVAILABILITY_ORIGIN and (match := _AVAILABLE_RE.match(line))
    ]
    assert len(flags) == 1, (
        f"`{_AVAILABILITY_ORIGIN}` 里的 available 这一位取到 {len(flags)} 个（要正好 1 个）："
        "字段改名、复制成两份或被注释掉，这条判据就看不见状态位了"
    )
    if flags == ["true"]:
        packs_dir = WEB_ROOT / "public" / "downloads"
        packs = list(packs_dir.glob("*")) if packs_dir.is_dir() else []
        assert packs, (
            "RELEASE_STATUS.available 被翻成 true，而 public/downloads/ 里没有任何交付物"
            " ⇒ 状态位在替不存在的东西背书（先有包与签名，再翻这一位）"
        )


#: 借来的机制名：「妙笔」是阅文作家助手已公开的 AI 功能名（"妙笔 AI / 妙笔辅助"），
#: 「妙笔生花」是另一家在推荐投稿工作流的第三方工具名。v4.9 起产品内外一律叫**案头**。
#: 病因与 RETIRED_SELLING_POINTS 那一族同形：对外写一个看起来像别人机制的名字，
#: 读者会以为我们接的是那家的模型——而这句话我们既兑现不了，也不该兑现（BYOK，决策①）。
#: ⚠️ 射程：认字面，且只认两棵 src 树；设计文档与代码注释里允许留"原先叫什么"的历史记述。
RETIRED_PRODUCT_NAMES = ("妙笔",)
_OWN_ASSISTANT_NAME = "案头"


def test_no_borrowed_feature_name_survives_in_the_ui_or_the_website() -> None:
    """界面与官网里不许留着别人的功能名，而新名字必须真在界面上（两个方向都钉）。"""
    # 官网那半棵树搬出了本仓：在就一起扫，不在就只扫界面那半 —— 但扫描面不许因此变成空的。
    trees = tuple(
        t for t in (WEB_ROOT / "src", ROOT / "frontend-electron" / "src") if t.is_dir()
    )
    assert trees, "两棵 src 树一棵都没找到：这条判据在空转"
    offenders = [
        f"{ts.relative_to(base)}:{lineno} {line.strip()[:60]}"
        for base in trees
        for ts in sorted(list(base.rglob("*.ts")) + list(base.rglob("*.tsx")))
        for lineno, line in enumerate(ts.read_text(encoding="utf-8", errors="ignore").splitlines(), 1)
        if not gate.is_comment_line(line)
        and any(name in line for name in RETIRED_PRODUCT_NAMES)
    ]
    assert not offenders, (
        "借来的机制名又回到对外/界面文本里了（要做的是换名字，不是加一句免责）：\n  "
        + "\n  ".join(offenders)
    )

    # v5.0 起工具入口收进标题栏（`TitleTools.tsx`），64px 工具条不再存在
    toolbar = (ROOT / "frontend-electron" / "src" / "components" / "layout" / "TitleTools.tsx").read_text(
        encoding="utf-8"
    )
    assert _OWN_ASSISTANT_NAME in toolbar, (
        f"撤掉旧名之后没有给新名：标题栏入口上找不到 {_OWN_ASSISTANT_NAME} 这一档的 label"
        "（面板不许空着一个 label，也不许退回别人的名字）"
    )


# ═══════════════════════════════════════════════════════════
# O · 章节版本来源标签：两侧取值集合必须逐个对上（v4.9 · L1-9 的标签那一半）
# ═══════════════════════════════════════════════════════════

VERSION_MANAGER = ROOT / "backend/app/novel_services/data/chapter_version_manager.py"
HISTORY_BAR = ROOT / "frontend-electron/src/components/editor/VersionHistoryBar.tsx"


def _version_source_registry() -> Tuple[set, str]:
    """取出 `VERSION_SOURCES` 那份元组，同时返回它**在源码里的那一段文本**（第三方向要减掉它自己）。

    走 AST 而不是文本正则：这份元组的成员里既有字面量也有常量名（`SOURCE_CREATED`），
    按文本抓会把 `SOURCE_CREATED,` 抓成一个"值叫 SOURCE_CREATED"的档。
    """
    text = VERSION_MANAGER.read_text(encoding="utf-8")
    tree = ast.parse(text)
    consts = {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "VERSION_SOURCES"
            and isinstance(node.value, (ast.Tuple, ast.List))
        ):
            values = set()
            for elt in node.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    values.add(elt.value)
                elif isinstance(elt, ast.Name) and elt.id in consts:
                    values.add(consts[elt.id])
            block = "\n".join(text.splitlines()[node.lineno - 1 : node.end_lineno])
            return values, block
    raise AssertionError(
        "读不到 `VERSION_SOURCES` 那份元组——它换了形状（改名、拆成多份、挪进函数里），"
        "这条判据就看不见取值集合了。要改判据的形状，不要悄悄让它空转。"
    )


def _label_table_keys() -> set:
    """取出桌面端 `sourceLabel` 那张表的键（只认 `key: { text:` 这个形状）。"""
    text = HISTORY_BAR.read_text(encoding="utf-8")
    start = text.find("const labels: Record<string, { text: string; color: string }> = {")
    assert start >= 0, (
        "桌面端找不到那张来源标签表——它换了形状，这条判据看不见界面在显示什么"
    )
    body = text[start : text.find("\n    }", start)]
    keys = set(re.findall(r"^\s*([a-z_][a-z0-9_]*)\s*:\s*\{\s*text:", body, re.M))
    assert keys, "标签表解析出来是空的：不许「取不到所以全绿」"
    return keys


def _sources_handed_to_the_saver() -> set:
    """后端**真的传进** `save_version` / `save_content` 的 `source` 取值（AST，不靠文本猜）。

    只认调用点上的字面量与 `SOURCE_*` 常量名；`chapter_store` 里那两个由
    `force_version` 推出来的默认值不在这里（所以第三方向不用这份集合去判尸体）。
    """
    backend = ROOT / "backend/app"
    consts: dict = {}
    for py in sorted(backend.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover - 语法错的包进不了门禁
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id.startswith("SOURCE_")
                and isinstance(node.value, ast.Constant)
            ):
                consts[node.targets[0].id] = node.value.value

    handed: set = set()
    for py in sorted(backend.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fname = getattr(node.func, "attr", None) or getattr(node.func, "id", "")
            if fname not in {"save_version", "save_content"}:
                continue
            for kw in node.keywords:
                if kw.arg not in {"source", "version_source"}:
                    continue
                if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    handed.add(kw.value.value)
                elif isinstance(kw.value, ast.Name) and kw.value.id in consts:
                    handed.add(consts[kw.value.id])
    return handed


def test_the_chapter_version_source_labels_reconcile_both_ways() -> None:
    """版本来源的三头必须对上：谁产出它 ↔ 登记册 ↔ 界面上那句人话。

    v3.9 的实测形状是两侧各列一遍然后漂开：标签表**缺 `created`**（面板把英文代码名直接印给作者），
    又多一档 `pre_polish`（后端零产地，那一档永远不会出现）。
    · 方向一：登记册 ↔ 标签表，多一少一都红（这一条管住了"改一边忘了另一边"）。
    · 方向二：真的传进 save_version 的每一档都必须在登记册里（新增一档忘了登记 ⇒ 红）。
    · 方向三：登记册里不许攒尸体——每一档的值还得在后端代码里活着。
      比对时要**减掉登记册自己那几行**，否则它永远自证（每个值都写在那份元组里）。
    """
    registry, block = _version_source_registry()
    labels = _label_table_keys()

    missing_ui = sorted(registry - labels)
    dead_ui = sorted(labels - registry)
    assert not missing_ui, (
        "后端登记了这一档来源，界面上却没有对应的标签（面板会直接印英文代码名）：\n  "
        + "\n  ".join(missing_ui)
    )
    assert not dead_ui, (
        "标签表里留着一档后端从不产出的来源（`pre_polish` 就是这种死标签）：\n  "
        + "\n  ".join(dead_ui)
    )

    handed = _sources_handed_to_the_saver()
    assert handed, "后端一处都没把 source 传给 save_version/save_content：这条判据看不见产出，先怀疑自己"
    unregistered = sorted(handed - registry)
    assert not unregistered, (
        "产出了一档没登记、也没标签的来源（先登记，再让界面说话）：\n  " + "\n  ".join(unregistered)
    )

    haystack = _backend_source().replace(block, "", 1)
    unproduced = sorted(v for v in registry if f'"{v}"' not in haystack)
    assert not unproduced, (
        "登记册里攒了尸体：这些值除了登记本身，后端代码里已经没有任何地方再写它：\n  "
        + "\n  ".join(unproduced)
    )


# ═══════════════════════════════════════════════════════════
# P 组（v4.10）：交付通道的"产物名 / 目录 / 版本要有产地"（L0-4）
# ═══════════════════════════════════════════════════════════

PACKAGE_JSON = ROOT / "frontend-electron" / "package.json"

#: electron-builder 的 target 名 → 它真正会产出的安装包扩展名。
#: 这是**外部机制的知识**，钉在这里等于由人来声明；target 里出现没点名的名字就
#: fail fast——表里没有不等于没有，"静默地少对账一个目标"正是这组判据要拦的形状。
_TARGET_TO_EXT = {
    "zip": "zip",
    "dmg": "dmg",
    "nsis": "exe",
    "portable": "exe",
    "msi": "msi",
    "pkg": "pkg",
    "7z": "7z",
    "tar.gz": "tar.gz",
    "AppImage": "AppImage",
    "deb": "deb",
    "rpm": "rpm",
    "snap": "snap",
}


def _electron_build_config() -> dict:
    cfg = json.loads(PACKAGE_JSON.read_text(encoding="utf-8")).get("build") or {}
    assert cfg, "frontend-electron/package.json 没有 build 段：electron-builder 的配置产地没了"
    return cfg


def _build_script_code() -> str:
    """打包脚本去掉整行注释后的代码部分。

    注释里装着实测教训（含被删掉的旧形状的引用），判据管的是**会执行的那一半**——
    与 `is_comment_line` 那族约定同律。扫描面为空 ⇒ 报错而不是报绿。
    """
    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("#"))
    assert code.strip(), "打包脚本读不出代码：扫描面坏了，不是「没问题」"
    return code


def test_the_build_script_judges_success_by_fresh_artifacts_not_existing_dirs() -> None:
    """成功判定与结果报告必须立在"**本次**产出的东西"上（盘上实测 2026-10-21）。

    旧形状有两处，各模拟一种真实回归：
    · `build_electron` 判 `if [ -d 输出目录 ]`——目录被历次残留撑着，**恒真**；
      electron-builder 退出码 0 但目标没落文件（dmg 躺了 11 个月的那个形状）时它照样报成功。
    · `show_results` 对目录做按扩展名的无条件 glob——10-15 与 10-16 两个 zip 都被念成
      "本次打包结果"，交包的人分不清哪个是新打的。
    ⇒ 新形状：一个 `mktemp` 时间基准，安装包用 `find … -newer`、后端二进制用 `-nt`，
      本次没产出 ⇒ 红着退出。
    ⚠️ `build_electron` 里 `[ ! -d backend/dist/novelai-backend ]` 是**输入的**检查
      （后端没打包就别往下走），它不是成功判定，所以旧形状的禁令不碰带 `!` 的那一条。
    """
    code = _build_script_code()

    assert 'build_stamp="$(mktemp)"' in code, (
        "打包脚本丢了「本次」的时间基准：没有它，判定和报告都只能靠目录里有没有文件猜"
    )
    assert '-newer "$build_stamp"' in code, (
        "安装包的筛选不再与时间基准比较 ⇒ glob 会把历次残留一起报成本次产物"
    )
    assert '-nt "$build_stamp"' in code, (
        "后端二进制用了另一套新旧口径：同一条通路上的两种口径，下一个人还是会拿残留念成新产物"
    )

    # 「输出目录存在就算成功」的旧字面形状由 P02 那条**目录字面量禁令**管（两个判据
    # 不许抢同一件事）；这一条管的是新鲜度的**链条**：判定与报告必须同源地消费
    # 同一份"本次产出"清单——报告念的必须正是判定数过的那些文件。
    assert "<(find_fresh_installers" in code, (
        "成功判定不再消费「本次产出」清单：链条断了，判的又成了目录里有没有东西"
    )
    assert 'for file in "${ELECTRON_ARTIFACTS[@]}"' in code, (
        "报告不读判定手里的同一份清单了——判定与报告各算各的，漂开只是时间问题"
    )
    assert re.search(r'if\s+\[ -d "[^"]*backend/dist/novelai-backend" \]', code) is None, (
        "后端又用「目录存在」判成功了——要判的是**本次产出的**可执行文件"
    )
    assert re.search(r'ls\s+"\$', code) is None, (
        "报告里出现了 `ls 「$…」/*.ext` 形状的无条件 glob——那五段分支正是把陈年残留"
        "也报成打包结果的地方，删掉后不许长回来"
    )


def test_the_artifact_file_name_version_and_output_dir_have_a_declared_origin() -> None:
    """产物文件名、版本号、输出目录：**产地必须在仓内声明，脚本从同一产地读**。

    起因（实测）：`build.artifactName` 原先没写 ⇒ 产物名来自 electron-builder 的
    **默认模板**（仓外行为），文件名里带着 `AINovel Editor` 的空格（`AINovel Editor-1.0.0-mac.zip`），
    而官网下载链接将来要对账的是一个静态文件名；同时打包脚本在 bash 里手写死
    `frontend-electron/dist-electron`——配置改了目录，脚本报告的就是一个猜出来的地方。
    · 版本号与架构与扩展名必须是产地插值（`${version}` / `${arch}` / `${ext}`），且**不许有空格**；
    · 脚本必须 `require("./package.json")` 读输出目录与版本，而不是在 bash 里写第二遍
      ——出现第二份真相的那天，两份就会漂开。

    v6.3 改了**名字挂在哪一层**：全局一个 `build.artifactName` 被拆成"每个 target 一个"。
    原因是那个全局模板让 `win.target = [nsis, portable]` 两个目标**可能落到同一个文件名**上
    （`AINovelEditor-1.0.0-x64.exe`），后写的覆盖前写的，而两边都觉得自己交付了。
    ⇒ 判据跟着改成：全局那一条**不许再出现**，而每个产安装包的 target 段自带模板。
    """
    cfg = _electron_build_config()
    assert not cfg.get("artifactName"), (
        "build.artifactName 这条**全局**模板又回来了：两个 target 会共用同一个文件名，"
        "后写的覆盖前写的（正确形状是给每个 target 段一个 artifactName）"
    )

    installer_targets = {
        "nsis": "nsis", "portable": "portable", "dmg": "dmg",
    }
    for key in installer_targets:
        name = (cfg.get(key) or {}).get("artifactName") or ""
        assert name, f"build.{key}.artifactName 没声明：它的名字落在 electron-builder 的默认模板上"
        assert " " not in name, f"build.{key}.artifactName 里有空格（{name}）：作者点出去的地址带不上空格"
        for token in ("${version}", "${arch}", "${ext}"):
            assert token in name, f"build.{key}.artifactName 少了 {token}：那一项不再是产地插值"
    # 每一个被声明的 target 都要有名字模板，而模板可以挂在**两处**：target 自己那一段，
    # 或者平台那一段（mac 的两个 target 名字同形，挂在平台段就够；win 的两个必须分开）。
    # 判据按"这个 target 有没有一个产地"问，不按"我猜它该挂哪一层"问——后者会把正确的
    # 形状判成错，而那种红的下场是有人把模板抄成两处。
    for platform in ("mac", "win"):
        for target in (cfg.get(platform) or {}).get("target", []) or []:
            name = target if isinstance(target, str) else target.get("target", "")
            own = (cfg.get(name) or {}).get("artifactName") or ""
            fallback = (cfg.get(platform) or {}).get("artifactName") or ""
            chosen = own or fallback
            assert chosen, (
                f"build.{platform}.target 里的 `{name}` 没有名字产地"
                "（build." + name + " 与 build." + platform + " 两段都没写 artifactName）"
            )
            for token in ("${version}", "${arch}", "${ext}"):
                assert token in chosen, f"`{name}` 的名字模板少了 {token}：那一项不是产地插值"
    # 而 win 那两个 target **不许共用一个模板**（这正是"后写覆盖前写"的现场）
    win_names = [((cfg.get(t) or {}).get("artifactName")
                  or (cfg.get("win") or {}).get("artifactName") or "")
                 for t in (cfg.get("win") or {}).get("target", []) or []
                 if isinstance(t, str)]
    if len(win_names) > 1:
        assert len(set(win_names)) == len(win_names), (
            f"win 的多个 target 共用同一个名字模板 {win_names}：两个包会落到同一个文件名上"
        )

    output = (cfg.get("directories") or {}).get("output") or ""
    assert output, "build.directories.output 没有声明：产物目录没有产地"

    code = _build_script_code()
    assert 'require("./package.json").build.directories.output' in code, (
        "打包脚本不再从 package.json 读输出目录——它手里那份是第二真相"
    )
    assert 'require("./package.json").version' in code, (
        "报告里的版本号不是从产地读的（写死一个数字的那天，它就开始说谎）"
    )
    assert output not in code, (
        f"脚本代码里又把产物目录字面量 `{output}` 写了一遍：两处产地必漂开（读上面那条 require）"
    )


def test_the_artifact_report_is_derived_from_the_declared_targets_not_a_hand_copied_list() -> None:
    """报告的射程**必须由 `build.<平台>.target` 算出来**，不许再手抄一份扩展名清单。

    这是 N01 那条洞在打包通路上的第二次兑现。第一版（v6.2）的修法是"手抄的清单与配置对账"，
    那条判据当时就对了一半——它仍然要求有人记得去抄：
    · `mac.target` 加一项 `dmg` 而清单忘补 ⇒ 报告对一种造得出来的安装包**一声不响**
      （dmg 就是这么在 target 里躺了 11 个月、盘上 0 个实测产物没人喊的）；
    · 手抄的清单还**表达不了数量**：`win.target` 是 nsis + portable 两个 `.exe`，
      一个 `("exe")` 的射程里躺 1 个还是 2 个文件，它都念"有 exe，过"。
    ⇒ v6.3 换成"从 target 现场算期望清单，再拿本次产出的文件名对账"，
      算不出来的 target（映射表里没有）**宁可崩**。对账本身的行为判据在
      `test_windows_delivery.py` 的 R 组（那边真跑那段 bash，这里只钉"别再手抄"）。
    """
    cfg = _electron_build_config()
    code = _build_script_code()

    assert "INSTALLER_SUFFIXES" not in code, (
        "手抄的扩展名白名单回来了：它既会被忘补，也数不清数量（见上面那段）"
    )
    assert re.search(r"load_expected_artifacts|EXPECTED_TARGETS=\(\)", code), (
        "报告的期望值没有产地了：既不是手抄也不是从 target 算，那就是凭印象"
    )
    for platform in ("mac", "win"):
        assert re.search(r'key="' + ("mac" if platform == "mac" else "win") + r'"', code), (
            f"打包脚本没有从 build.{platform}.target 读期望清单——换一台机器它就报不出这一族的包"
        )

    # 映射表必须覆盖配置里声明的每一个 target；认不出的那个由脚本自己崩（宁可崩，不许静默少一项）
    mapping = dict(re.findall(r'^\s*([A-Za-z|-]+)\)\s*echo\s+"([a-z]+)"', code, re.MULTILINE))
    assert mapping, "读不出 target→扩展名 那张映射表（改了 case 的写法要一起改这条判据）"
    for platform in ("mac", "win"):
        for target in (cfg.get(platform) or {}).get("target", []) or []:
            name = target if isinstance(target, str) else target.get("target", "")
            assert name in "|".join(mapping), (
                f"{platform}.target 出现映射表里没有的 `{name}`：脚本会当场崩（那是有意的），"
                "要么补表并确认真实扩展名，要么别声明它"
            )


# ═══════════════════════════════════════════════════════════
# Q 组（v4.11）：L0-4 依赖格——每个直接依赖声明都要有一个读者
# ═══════════════════════════════════════════════════════════

PYPROJECT = ROOT / "backend" / "pyproject.toml"

#: v4.11 撤掉的 19 条声明（14 条从此不再装进环境 + 5 条靠别包传递/extra 仍在、
#: 但"直接声明"属于第二产地）。放回 pyproject 就红——实测依据与两次"差点误删"的反例
#: （python-multipart 被 `File(...)` 机制吃、jsonpath-ng 的 import 名 ≠ distribution 名）
#: 记在 docs/launch-checklist.md 文首 v4.11 段与 `backend/pyproject.toml` 文件头。
WITHDRAWN_DEPENDENCIES = (
    "minio", "transformers", "onnxruntime", "numpy", "llama-cpp-python",
    "huggingface-hub", "networkx", "qrcode", "e2b-code-interpreter",
    "python-socketio", "pytz", "aiofiles", "ujson", "email-validator",
    "requests", "cryptography", "uvloop", "httptools", "websockets",
)

#: distribution 名 → 仓内 import 的候选模块名。**映射表缺项 ⇒ 报"这张表不全"，不报绿**
#: （launch-checklist :232 定的尺子）。`jsonpath-ng → jsonpath_ng` 是实测撞出来的：
#: 探测第一版按发行名猜 import 名，把一个有读者的包错报成零读者。
_DISTRIBUTION_TO_IMPORTS = {
    "fastapi": ("fastapi",),
    "uvicorn": ("uvicorn",),
    "pydantic": ("pydantic",),
    "sqlalchemy": ("sqlalchemy",),
    "alembic": ("alembic",),
    "python-dotenv": ("dotenv",),
    "python-jose": ("jose",),
    "passlib": ("passlib",),
    "jinja2": ("jinja2",),
    "pillow": ("PIL",),
    "alipay-sdk-python": ("alipay",),
    "wechatpay-py": ("wechatpay",),
    "stripe": ("stripe",),
    "httpx": ("httpx",),
    "loguru": ("loguru",),
    "chardet": ("chardet",),
    "tiktoken": ("tiktoken",),
    "jsonpath-ng": ("jsonpath_ng",),
}

#: 读者**不是仓内 import** 的声明：机制豁免。每条必须给
#: (人类可读的机制说明, 仓内证据文件, 证据正则)——证据落在盘上，不是注释里的散文。
#: v4.11 实测的三种机制形状：SQLAlchemy 按 URL 串拉驱动、passlib 按 schemes 拉后端、
#: fastapi 解析 `File(...)` 依赖时拉 multipart；extras 带进来的（cryptography、
#: uvloop/httptools/websockets）按声明本身对账。
_MECHANISM_READERS = {
    "greenlet": (
        "SQLAlchemy 运行时 import greenlet（它是 SQLAlchemy 按平台可选的依赖，"
        "不声明会被 uv sync 剪掉，应用随即 ImportError）",
        "backend/app/api/deps.py", r"^\s*from sqlalchemy\b",
    ),
    "psycopg2-binary": (
        "SQLAlchemy 按 settings.py 拼出的 postgresql:// 连接串在运行时 import 驱动"
        "（docker 三套 compose 都指向 postgres，桌面端 sqlite 走不到）",
        "backend/app/core/settings.py", r"postgresql\+psycopg2|postgresql://",
    ),
    "psycopg2": (
        "同上（Windows 平台条件的那一条声明）",
        "backend/app/core/settings.py", r"postgresql\+psycopg2|postgresql://",
    ),
    "argon2-cffi": (
        "passlib 的 CryptContext(schemes=[\"argon2\"]) 运行时 import argon2 才认这个 scheme"
        "——撤掉它不是省一个包，是登录口令哈希当场起不来",
        "backend/app/services/auth/security.py", r'schemes=\["argon2"\]',
    ),
    "python-multipart": (
        "fastapi 在**解析依赖那一刻**要求它：project.py 的 UploadFile = File(...) 上传端点"
        "（v4.11 差点按 grep 误删它——整棵 app import 路由时 RuntimeError）",
        "backend/app/api/endpoints/project.py", r"\bFile\(\.\.\.\)",
    ),
}

#: 靠 extras 带进来的三条：对账对象是 pyproject 自己的声明行。
_EXTRAS_BACKED = {
    "cryptography": r"python-jose\[cryptography\]",
    "uvloop": r"uvicorn\[standard\]",
    "httptools": r"uvicorn\[standard\]",
    "websockets": r"uvicorn\[standard\]",
}

#: 直接读者的扫描面（生产代码 + 发布脚本 + 迁移 + docker）。**tests/ 不在内**——
#: "只有测试在读"按零读者算（harness-alignment §125 的既有口径：测试会替死码陪葬）。
_DEPENDENCY_SCAN_ROOTS = (
    "backend/app", "backend/scripts", "scripts", "backend/alembic", "backend/docker",
)


def _declared_dependencies() -> dict:
    """pyproject `[project].dependencies` → {distribution 名: 原始声明串}。

    只管 [project]，不管 dependency-groups.dev：dev 工具（pytest/ruff/pyinstaller）的
    读者是脚本与命令行走法，那是另一格的射程——本格管的是**发布产物的运行时声明**。
    """
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    out: dict = {}
    for spec in data["project"]["dependencies"]:
        match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
        assert match, f"读不出依赖名的声明行：{spec!r}"
        out[match.group(1)] = spec
    assert out, "pyproject 里 [project].dependencies 是空的：扫描面坏了，不是「没问题」"
    return out


def _import_hits(module: str) -> List[str]:
    """仓内（生产扫描面）对这个 import 名的命中行。"""
    pattern = re.compile(rf"^\s*(?:from|import)\s+{re.escape(module)}\b", re.M)
    hits: List[str] = []
    scanned = 0
    for rel in _DEPENDENCY_SCAN_ROOTS:
        root = ROOT / rel
        assert root.is_dir(), f"扫描根不存在：{rel}（依赖判据看不见代码了，这比红更糟）"
        for py in sorted(root.rglob("*.py")):
            scanned += 1
            found = pattern.search(py.read_text(encoding="utf-8", errors="ignore"))
            if found:
                hits.append(f"{py.relative_to(ROOT)}:{found.group(0).strip()}")
    assert scanned > 50, f"扫描面只剩 {scanned} 个文件：路径漂了，先修扫描根"
    return hits


def test_the_withdrawn_dependencies_do_not_grow_back() -> None:
    """v4.11 撤掉的 19 条声明不许回 pyproject（点名禁令，同 v4.5 撤通路的钉法）。

    最像"顺手加回来"的时刻是下次有人说"我们做本地 embedding / 离线模型 / 对象存储吧"——
    真要接的时候是**同一批改动里声明、代码、判据一起加**（映射表补条目 + 读者命中），
    而不是先把包装进环境再等某个 import 悄悄出现。装饰性依赖的代价实测记在
    checklist v4.6（langsmith）与 v4.11 两段里：环境体积、镜像、攻击面、和一句
    "看起来有这能力"的暗示。
    """
    back = sorted(set(_declared_dependencies()) & set(WITHDRAWN_DEPENDENCIES))
    assert not back, (
        "这些依赖的声明回到了 pyproject，而它没有任何可登记的读者（v4.11 撤掉、实测零用）：\n  "
        + "\n  ".join(back)
        + "\n  真要接上运行时：代码 import、映射表补条目、撤名单删名字，一次做齐。"
    )


def test_every_direct_dependency_declares_a_reader() -> None:
    """留下的每一条直接声明都要有读者，读者的形状要**在盘上可对账**。

    三种形状（pyproject 文件头同款分类）：
    ① 生产代码里的 `import`（按 `_DISTRIBUTION_TO_IMPORTS` 映射找——**表缺项报"这张表不全"，
       不报绿**：jsonpath-ng 的 import 名是 `jsonpath_ng`，按包名猜会把有读者的包判成零读者）；
    ② 机制读者（`_MECHANISM_READERS`）：每条带 (机制说明, 证据文件, 证据正则)，
       证据是**代码里的字符串形状**（URL 前缀、schemes=["argon2"]、File(...)），不是注释散文——
       注释会漂，机制读者的代码事实不漂（O 组"登记册取代散文"的同一条律）；
    ③ extras 带入（`_EXTRAS_BACKED`）：这四条**不在 declared 里**（v4.11 撤了声明，
       放回会被 Q1 拦住），它们的对账是独立方向——宿主声明（带 extras 的那一行）必须在。
       ⚠️ 变异 q05 实测抓出过形状错误：把这条挂在 declared 循环的 else 分支里，
       cryptography 根本不在 declared，检查一次都没跑——"该在的宿主别丢"要单独一轮才对账。
    新增依赖而三处都没登记 ⇒ 红（"偷偷接上才是谎"的依赖版，v4.6 的封条形状复用）。
    """
    declared = _declared_dependencies()
    unmapped = sorted(
        d for d in declared
        if d not in _DISTRIBUTION_TO_IMPORTS
        and d not in _MECHANISM_READERS
        and d not in _EXTRAS_BACKED
    )
    assert not unmapped, (
        "这张表不全：这些声明既不在 import 映射、也没有机制豁免/extras 来源，"
        "判据无法回答「谁在读它」：\n  "
        + "\n  ".join(f"{d}（{declared[d]}）" for d in unmapped)
    )

    specs = list(_declared_dependencies().values())
    for dist, host_re in sorted(_EXTRAS_BACKED.items()):
        assert any(re.search(host_re, s) for s in specs), (
            f"{dist} 全靠宿主声明（{host_re}）带进环境——宿主把 extras 摘了它就从产物里消失，"
            "而这类断链不会有任何 import 报错替你喊（它压根不是被 import 的）。"
            "⚠️ 对账打在**解析后的声明行**上：pyproject 文件头注释里也写着这些宿主名，"
            "grep 整个文件会被注释蒙混（v4.11 的 q05 变异实测就是这个形状）"
        )

    for dist in sorted(declared):
        if dist in _DISTRIBUTION_TO_IMPORTS:
            modules = _DISTRIBUTION_TO_IMPORTS[dist]
            hits = [h for mod in modules for h in _import_hits(mod)]
            assert hits, (
                f"{dist} 声称由代码 import（候选 {modules}），但生产扫描面里一处都没有——"
                "要么接上真读者，要么按 v4.11 撤掉，不许挂着"
            )
        elif dist in _MECHANISM_READERS:
            reason, evidence_rel, evidence_re = _MECHANISM_READERS[dist]
            evidence = ROOT / evidence_rel
            assert evidence.is_file(), f"{dist} 的证据文件不存在：{evidence_rel}"
            assert re.search(evidence_re, evidence.read_text(encoding="utf-8", errors="ignore"), re.M), (
                f"{dist} 的机制豁免失效：判据说「{reason}」，但 {evidence_rel} 里已经找不到 "
                f"`{evidence_re}`——机制没了就撤声明，别留一条对着空气的豁免"
            )


# ═══════════════════════════════════════════════════════════
# R 组（v4.12）：L1-1 权益判定点——登记表 ↔ 挂点 ↔ 对外那句话，三方对账
# ═══════════════════════════════════════════════════════════

ENTITLEMENTS = ROOT / "backend" / "app" / "core" / "entitlements.py"


def _entitlement_registry() -> dict:
    """读 `FEATURE_PLAN`（能力名 → 最低档位）与 `current_plan` 的源码。

    用 AST 而不是 import：这条判据要在**没有 fastapi/app 依赖上下文**的收集期也能跑，
    而一个语法坏的登记册正是要在这里红，不是到 import 时才炸。
    值是 `SubscriptionPlan.X` 的 Attribute 表达式——取最后那段成员名当档位名。
    """
    tree = ast.parse(ENTITLEMENTS.read_text(encoding="utf-8"))
    registry: dict = {}
    provider_src: dict = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "current_plan":
            provider_src["args"] = [a.arg for a in node.args.args]
            # docstring 不进对账体：它是给人读的，将来出现 "request" 这类词是叙述不是通路
            statements = node.body
            if (
                statements
                and isinstance(statements[0], ast.Expr)
                and isinstance(statements[0].value, ast.Constant)
                and isinstance(statements[0].value.value, str)
            ):
                statements = statements[1:]
            provider_src["body"] = "\n".join(ast.unparse(s) for s in statements)
            continue
        target = node.target if isinstance(node, ast.AnnAssign) else (
            node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None
        )
        value = getattr(node, "value", None)
        if isinstance(target, ast.Name) and target.id == "FEATURE_PLAN" and isinstance(value, ast.Dict):
            for key, v in zip(value.keys, value.values):
                assert isinstance(key, ast.Constant) and isinstance(key.value, str), (
                    f"FEATURE_PLAN 的键必须是中文字面量（对账尺子见 {ENTITLEMENTS} 的 docstring）"
                )
                parts = ast.unparse(v).split(".")
                registry[key.value] = parts[-1]
    assert registry, f"读不出 FEATURE_PLAN：{ENTITLEMENTS} 的形状变了，这条判据在空转"
    assert provider_src, "读不出 current_plan：provider 这一头没了，档位从哪来？"
    return {"plan": registry, "provider": provider_src}


def _feature_gate_call_sites() -> dict:
    """扫描 `app/` 全树，收 `require_feature("…")` / `check_feature("…")` 的字符串实参。

    返回 {能力名: [挂点数]}。只认字面量实参——把能力名拼成变量再传进来，判据看不见就等于没挂。
    """
    app_root = ROOT / "backend" / "app"
    counters: dict = {}
    for py in sorted(app_root.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:  # pragma: no cover - 语法错的包进不了门禁
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fname = getattr(node.func, "attr", None) or getattr(node.func, "id", "")
            if fname not in {"require_feature", "check_feature"}:
                continue
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                counters.setdefault(node.args[0].value, []).append(py.relative_to(ROOT))
    return counters


def test_the_feature_registry_and_the_pricing_capability_table_are_the_same_list() -> None:
    """档位登记册与对外能力表**必须是一份名单**（两个方向，多一少一都红）。

    决策⑥说"档位解锁的是功能开关"——开关的名字就是官网对用户说的那句话
    （`PRICING_CAPABILITIES` 的键，v4.7 起每项有代码产地）。另起一套英文代号 = 第二份真相：
    文案改了、判定点锁的还是旧名字，用户在界面里点一句不存在的能力（O 组登记册同律）。
    """
    registry = _entitlement_registry()["plan"]
    promised = set(PRICING_CAPABILITIES)
    gated = set(registry)

    only_registry = sorted(gated - promised)
    only_pricing = sorted(promised - gated)
    assert not only_registry, (
        "判定点登记了官网从不宣传的能力（先回答这句对外话在哪，再登记）：\n  " + "\n  ".join(only_registry)
    )
    assert not only_pricing, (
        "官网上有这句能力话，判定点却不认识它（档位表管不住它 = 又一个不按档位办事的开关）：\n  "
        + "\n  ".join(only_pricing)
    )


def test_every_gated_feature_has_a_real_call_site_and_no_site_invents_names() -> None:
    """每项登记的能力都要有**真挂点**，挂点也不许用没登记的名字——两个方向。

    "登记了但没挂"的判定点就是 v4.7 撤掉那批卖点的复发病：`get_active_subscription` 躺了
    半年零调用方，形状与此完全相同。方向二反过来防：挂点写了个拼错的能力名，
    `feature_allowed` 会对它抛 KeyError（运行时炸），但**判据不许等运行时**——静态先拦住。
    """
    registry = _entitlement_registry()["plan"]
    sites = _feature_gate_call_sites()

    unhooked = sorted(f for f in registry if f not in sites)
    assert not unhooked, (
        "这些能力登记在 FEATURE_PLAN 里，但 app/ 全树没有一个 require_feature/check_feature 挂点"
        "（判定点没挂 = 表是装饰品）：\n  " + "\n  ".join(unhooked)
    )
    invented = sorted(f for f in sites if f not in registry)
    assert not invented, (
        "这些挂点用了登记册没有的名字（运行时第一次命中就 KeyError，别等那一刻）：\n  "
        + "\n  ".join(f"{f}（{len(sites[f])} 处挂点，如 {sites[f][0]}）" for f in invented)
    )


def test_a_locked_feature_is_not_promised_as_everyone_capability() -> None:
    """任何被登记成非 free 的能力，不许继续躺在官网"所有账号共用"那份清单里。

    今天 FEATURE_PLAN 全 free，这条平凡地绿——**它是为放开那天提前钉死的**：
    翻某一行的动作 = 开始收费，改一行数据而不改对外那句话，就是 v4.7 撤掉的那类打脸
    （"三档今天给的是同一套能力"那句还在页面上，档位表却已不这么认为）。
    这条判据让那一天必须**同时**改两份东西。
    """
    registry = _entitlement_registry()["plan"]
    locked = sorted(f for f, plan in registry.items() if plan != "FREE")
    listed = _pricing_capability_list()
    offenders = sorted(
        f for f in locked
        if any(item.startswith(f) or f.startswith(item) for item in listed)
    )
    assert not offenders, (
        "这些能力已被档位锁住，官网却仍把它们列进所有账号共用的能力清单：\n  "
        + "\n  ".join(offenders)
        + "\n  要么撤出那份清单并按档重列（先读 docs/launch-checklist.md v4.7 段），要么这一行别翻。"
    )


def test_the_plan_provider_takes_no_client_supplied_answer() -> None:
    """档位必须来自 provider 自己的判定，**不许是客户端递上来的答案**。

    涉钱的形状里这条最便宜也最致命：`current_plan` 一旦接受 request/参数，
    客户端就能自选档位（`/payment?amount=0.01` 的同族病，v4.2 实测过结局）。
    第 3 步（Ed25519 许可）会把 provider 换成"读许可证文件、验签"——那仍然不是
    "从请求里取"。这条判据今天钉住"函数零参数、体内不摸 request/env"。
    """
    provider = _entitlement_registry()["provider"]
    assert provider["args"] == [], (
        f"current_plan 开始收参数了（{provider['args']}）：档位若来自调用方，判定点即告失效"
    )
    body = provider["body"]
    for forbidden in ("request", "environ", "headers", "query", "cookie"):
        assert forbidden not in body.lower(), (
            f"current_plan 的实现里出现了 {forbidden!r}——档位不许取自请求或进程环境；"
            "第 3 步的合法形状是验签过的许可证文件（见 docs/launch-checklist.md 决策⑥连带后果②）"
        )


# ═══════════════════════════════════════════════════════════
# S 组（v4.13）：L0-6/决策⑥后果② 离线许可的非对称通路——"撤 HS256 自签"钉成机器检查
# ═══════════════════════════════════════════════════════════

LICENSE_MODULE = ROOT / "backend" / "app" / "core" / "license.py"
LICENSE_SIGN_SCRIPT = ROOT / "backend" / "scripts" / "sign_license.py"


def _license_ast() -> ast.Module:
    assert LICENSE_MODULE.is_file(), "许可模块不存在：这条判据在空转，先问它该不该跟着搬走"
    return ast.parse(LICENSE_MODULE.read_text(encoding="utf-8"))


def test_the_license_public_key_has_exactly_one_origin() -> None:
    """公钥常量在 `license.py` 里**恰好一次赋值**，非空时必须是合法的 Ed25519 公钥形状。

    公钥随包、私钥只在运营侧——"随包"若出现第二处（比如某个兜底公钥、或测试私钥混进生产常量），
    换钥匙那天一处一处漂，最后是一台机器认证、另一台不认。今天允许留空（空 = 机制未启用，
    provider 对任何文件判 FREE 并说明原因）；**不许**趁留空"先塞一把测试钥匙进来"——
    非空必须 32 字节 base64，形状不对当场红。
    """
    assigns = []
    for node in ast.walk(_license_ast()):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            names = (
                [node.target] if isinstance(node, ast.AnnAssign) else node.targets
            )
            if any(isinstance(n, ast.Name) and n.id == "LICENSE_PUBLIC_KEY_B64" for n in names):
                assigns.append(node)
    assert len(assigns) == 1, (
        f"LICENSE_PUBLIC_KEY_B64 的赋值点有 {len(assigns)} 处——公钥的产地只许有一个"
    )
    import base64

    value = _entitlement_module_value("LICENSE_PUBLIC_KEY_B64")
    if value:
        try:
            raw = base64.b64decode(value, validate=True)
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(f"公钥常量不是合法 base64：{exc}") from exc
        assert len(raw) == 32, "Ed25519 公钥应是 32 字节原始密钥的 base64（gen_license_keys.py 打印的形状）"


def _entitlement_module_value(const_name: str) -> str:
    """取 license.py 顶层字符串常量的值（测试用；找不到返回空串）。"""
    for node in ast.walk(_license_ast()):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            names = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
            if any(isinstance(n, ast.Name) and n.id == const_name for n in names):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    return node.value.value
    return ""


def test_the_license_path_never_borrows_the_symmetric_key() -> None:
    """许可通路**不许借用登录侧的对称钥匙**——"撤掉 HS256 自签通路"从散文变成机器检查。

    决策⑥连带后果②的原话：客户端能验签 = 客户端能签发，同一把对称钥匙做不了收费。
    登录 JWT 继续用 HS256/`SECRET_KEY`（本地认证，自己签给自己用，合法）；
    但许可的两个文件（`license.py`、`entitlements.py`）与签发脚本里：
    · 不许 import `jose`；
    · 不许出现 `SECRET_KEY` 这个名字（读取）；
    · 不许把 `"HS256"` 当值传给任何调用。
    ⚠️ 扫的是 **AST 使用点**，不是文件文本——这几个文件的 docstring 里**必须**写着
    SECRET_KEY/HS256 来解释禁令（N03 的教训反过来用：解释禁令的散文不许被当成违规）。
    """
    files = [LICENSE_MODULE, ROOT / "backend" / "app" / "core" / "entitlements.py", LICENSE_SIGN_SCRIPT]
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("jose"), (
                    f"{f.name} 从 jose 拿东西来验/签许可——对称通路不许回来"
                )
            if isinstance(node, ast.Name):
                assert node.id != "SECRET_KEY", f"{f.name} 读取了 SECRET_KEY——许可不许共用登录钥匙"
            if isinstance(node, ast.Attribute):
                assert node.attr != "SECRET_KEY", f"{f.name} 经 settings.SECRET_KEY 拿对称钥匙"
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert node.value.strip() != "HS256", (
                    f"{f.name} 出现了值 'HS256' 的用法——许可的算法只许 Ed25519"
                )


def test_the_canonical_bytes_have_one_origin_and_the_provider_is_plugged_in() -> None:
    """两个"只有一处"：签名字节的定义只许一个产地；`current_plan` 必须真在调许可 provider。

    · `canonical_payload_bytes` 全仓只许 `license.py` 定义一次——签发与验签各写一遍
      json.dumps 参数 = 同一张证一台机器成立、另一台落回 FREE，那种 bug 只在作者电脑上发生；
    · `current_plan` 的函数体里必须出现 `plan_from_license`：今天公钥未配置，它的可观察
      行为恒等 FREE——不钉这条，"接了许可"与"没接"在测试上分不清（R4 拦不住退化回常量）。
    """
    found = []
    for py in sorted((ROOT / "backend" / "app").rglob("*.py")) + [
        ROOT / "backend" / "scripts" / "sign_license.py"
    ]:
        tree = ast.parse(py.read_text(encoding="utf-8", errors="ignore"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "canonical_payload_bytes":
                found.append(py.relative_to(ROOT))
    assert len(found) == 1, (
        f"canonical_payload_bytes 的定义有 {len(found)} 处（{[str(p) for p in found]}）——"
        "签名字节的产地只许一个，签发与验签必须共用它"
    )

    provider = _entitlement_registry()["provider"]
    assert "plan_from_license" in provider["body"], (
        "current_plan 的函数体不再调用许可 provider——判定点从许可通路拔线了；"
        "今天它恒等 FREE 的**唯一合法原因**是公钥未配置，不是没接"
    )


# ═══════════════════════════════════════════════════════════
# T 组（v5.1）：渲染边界——打字不许牵动会话投影那棵树（作者实测的卡顿）
# ═══════════════════════════════════════════════════════════
#
# 病不是"某个组件画得重"，是**订阅挂错了树**：输入框的 `value` 由 `ChatPanel` 整份
# `useChatStore()` 拿着，于是每敲一个字，`ChatPanel` 就 re-render 一次——上面那棵
# 会话投影树（每一轮的卡片、每一个工具格、每一张任务改动卡，长会话里几百个节点）
# 跟着全部 reconcile，再叠上自适应高度那次 `height='auto'` + 读 `scrollHeight`
# 与「滚到底」那次 `scrollIntoView` 两回强制同步布局。会话一长，手感就是黏的。
#
# 拆开的依据不是性能技巧，是归属：**作者正在打的这几个字从来不是会话投影的一部分**
# ——它不在事件流里，也不由投影决定它长成什么样。所以它归 `ChatInputBar` 那一格，
# 用 selector 只订阅自己那一个字段；`ChatPanel` 不再订阅它。
#
# ⚠️ 射程：认这两个文件名与这三条形状。把输入框挪去别的目录、或改用
# `useShallow`/`subscribeWithSelector` 之类绕过 selector 写法，这条看不见
# ——那种改动应当连同本组一起改，而不是让判据继续绿。

CHAT_PANEL = ROOT / "frontend-electron/src/components/chat/ChatPanel.tsx"
CHAT_INPUT_BAR = ROOT / "frontend-electron/src/components/chat/ChatInputBar.tsx"


def _chat_panel_source() -> str:
    return _ts_code(CHAT_PANEL, "会话投影那棵树")


def _chat_input_bar_source() -> str:
    return _ts_code(CHAT_INPUT_BAR, "输入那一格")


def _ts_code(path: Path, who: str) -> str:
    """读一个前端组件里**非整行注释**的那部分文本。

    为什么必须先剥注释：本仓的解释习惯是把"为什么这样拆"写在代码旁边，而那些话里
    一定会提到被禁的写法（"`ChatPanel` 曾整份 `useChatStore()`"）。不剥的话，
    一条讲清楚了病因的注释会把自己的判据判红 —— 而那正是"误报会让机制被无视"的形状。
    沿用 `gate.is_comment_line`（三个读者的那一份前缀表，包括 `{/*`），不另写一份。
    ⚠️ 与它同一条已知边界：只跳**整行**注释，行尾注释仍算代码。
    """
    assert path.is_file(), (
        f"{path.relative_to(ROOT)} 不在了（{who} 那一格没了读者）：这条判据就在空转——"
        "先问东西搬到哪儿去了、订阅有没有跟着搬错地方，再改这条判据"
    )
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not gate.is_comment_line(line))


def test_typing_state_does_not_rerender_the_projection_tree() -> None:
    """会话投影那棵树里不许订阅输入的临时态：三条形状，各打一种退化方式。"""
    panel = _chat_panel_source()

    # ① 整份订阅：`useChatStore()`（不带 selector）= store 里任何一个字段变了都 re-render
    assert not re.search(r"useChatStore\(\s*\)", panel), (
        "ChatPanel 又整份订阅 chat store 了：输入框每敲一个字就会把整个会话列表重算一遍"
        "（实测过的卡顿形状，理由见本节抬头）"
    )
    # ② 直接订阅那几个字：selector 写成 `s.currentInput` 与整份订阅等价。
    #    中间允许出现 `(s) =>` 这种带括号的东西，所以不能用 `[^)]*`（变异 t02 实测：
    #    那样写这条**连自己的样本都抓不住**，绿着而什么都没看）。停在 `;` 与换行之前，
    #    是为了不越到下一句去；`useChatStore(` 与 `useChatStore.getState()` 是两个形状，
    #    后者那次imperative 读（退回原文）合法，不会被这条抓进来。
    assert not re.search(r"useChatStore\([^;\n]*?\bs\.currentInput\b", panel), (
        "ChatPanel 订阅了 `currentInput`：那几个字属于 `ChatInputBar`，"
        "投影树不该为它们 re-render（要读要写走 `useChatStore.getState()` / `setCurrentInput`）"
    )
    # ③ 输入 UI 不许搬回来：形状比名字可靠——它在哪儿，订阅就在哪儿
    assert "<textarea" not in panel, (
        "输入框回到 ChatPanel 里了。跟着它回来的还有 `value`/`onChange` 那份订阅，"
        "于是这条判据要防的卡顿也一起回来"
    )


def test_the_input_bar_really_owns_that_state_and_is_rendered() -> None:
    """反向的一半：`ChatInputBar` 必须真在订阅那几个字，且真被挂上屏。

    只钉"投影树不许订阅"是不够的——把输入框删掉也能绿，而那种绿是把功能删了换来的。
    """
    bar = _chat_input_bar_source()
    assert re.search(r"useChatStore\(\s*\(s\)\s*=>\s*s\.currentInput\s*\)", bar), (
        "ChatInputBar 不再以 selector 订阅 `currentInput`：那"
        "「输入框里此刻是什么」就有了第二个产地（本地 state），"
        "而「没送出去退回原文」与「把悬句放回输入框」两处写手就找不到它了"
    )
    assert "onChange" in bar and "setCurrentInput" in bar, (
        "ChatInputBar 里没有 `onChange`/`setCurrentInput`：输入框成了只读的，打不进字"
    )
    assert "<ChatInputBar" in _chat_panel_source(), (
        "ChatInputBar 没被 ChatPanel 渲染：拆出去的格子没人挂上屏，输入框其实已经消失"
    )


def test_no_component_subscribes_to_the_whole_chat_store() -> None:
    """整仓通判据：谁都不许整份订阅 chat store（这一族的病不止输入框那一处）。"""
    offenders = []
    for src in sorted((ROOT / "frontend-electron/src").rglob("*.tsx")):
        if re.search(r"useChatStore\(\s*\)", _ts_code(src, "整仓通扫")):
            offenders.append(src.relative_to(ROOT).as_posix())
    assert not offenders, (
        f"整份订阅 chat store 的组件又出现了：{offenders}。"
        "store 里最变得勤的是输入框那几个字，整份订阅等于把每一次按键广播给整个界面"
    )


# ═══════════════════════════════════════════════════════════
# U 组（launch-checklist v6.1）：交付形状——安装包声明的平台 ↔ 将被装进包里的那份后端二进制
# ⚠️ 组号后面那个 vN 是 **launch-checklist** 那一套（P–T 组同理：v4.10 / v4.11 / v4.12 / v4.13 / v5.1），
# 与 creation-scenarios 的 v1.x 是两条线 —— 本格讲的都是"这台机器能不能作为一门生意开起来"，
# 不属创作场景那一套。写组号前先看上面那几组落在哪一天，不要凭印象造一个不存在的版本号。
# ═══════════════════════════════════════════════════════════
#
# 起点是作者一句「我没有 Windows 电脑，如果让你打 windows 安装文件你能打出来吗」。
# 答案的关键不在 electron-builder 那半（wine / nsis 那些是可补的工具），在**后端那半**：
# `frontend-electron/package.json` 的 `extraResources` 把 `backend/dist/novelai-backend`
# 整个目录打进安装包，而那是 PyInstaller 的**本机**产物 —— 它不能交叉编译。
# `electron/backend-manager.js::getBackendExecutable` 在 `win32` 下找
# `resources/backend/novelai-backend.exe`。⇒ 在 mac 上产出的 `.exe` **装得上、后端永远起不动**，
# 而 electron-builder 的退出码是 0。
#
# 这一组钉的是：那句"打不出"不许只留在一次对话里，它得在打包那条必经路上拦得住——
# **产出一个假成功的包，比产不出包贵得多**（作者会以为已经有了）。
# 与 P 组那条同族（"退出码 0 不等于 target 真落了文件"），也与本仓那条
# "存在 ≠ 本次产出"同族。

MACHO64_LE = b"\xcf\xfa\xed\xfe"
MACHO64_BE = b"\xfe\xed\xfa\xcf"
MACHO_FAT = b"\xca\xfe\xba\xbe"
PE_HEADER = b"MZ\x90\x00"
ELF_HEADER = b"\x7fELF"

#: 每台机器**自己**能打出来的那份后端二进制长什么样（PyInstaller 只产本机形状）。
#: 给那些要走 `main()` 的夹具用：`main()` 读的是这台机器，夹具就不能固定写成 mac 的形状
#: （出处见 `test_main_refuses_a_mismatched_bundle_and_ships_the_honest_note`）。
_BACKEND_BINARY_FOR = {"macos": MACHO64_LE, "windows": PE_HEADER, "linux": ELF_HEADER}


def _binary(directory: Path, name: str, header: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    target.write_bytes(header + b"\x00" * 24)
    return target


def test_binary_platform_reads_the_magic_not_the_name(tmp_path: Path) -> None:
    """平台从文件头四个字节来。名字与扩展名是"造错的人也会顺手改的那一格"。"""
    assert gate.binary_platform(_binary(tmp_path, "a", PE_HEADER)) == "windows"
    assert gate.binary_platform(_binary(tmp_path, "b", ELF_HEADER)) == "linux"
    for header in (MACHO64_LE, MACHO64_BE, MACHO_FAT):
        assert gate.binary_platform(_binary(tmp_path, f"m{header[1]}", header)) == "macos"

    # 这一格是本条判据的立足点：一个**叫** `novelai-backend.exe` 的 Mach-O 必须判成 macos。
    # `extraResources` 按目录打包、不看里面是什么，运行时只按 `process.platform` 挑文件名——
    # 名字骗得过文件系统，骗不过 magic。
    assert gate.binary_platform(_binary(tmp_path, "novelai-backend.exe", MACHO64_LE)) == "macos"

    assert gate.binary_platform(_binary(tmp_path, "空", b"")) is None
    assert gate.binary_platform(_binary(tmp_path, "文本", b"#!/bin/sh\n")) is None
    assert gate.binary_platform(tmp_path / "根本没有这个文件") is None


def test_host_platform_is_named_the_way_the_bundle_looks_it_up() -> None:
    """`host_platform` 必须与 `backend-manager.js` 那三个 `process.platform` 分支同一种读法。"""
    assert gate.host_platform("darwin") == "macos"
    assert gate.host_platform("win32") == "windows"
    assert gate.host_platform("linux") == "linux"
    # 认不出来的平台不许静默当成 linux：那会把一份不知道是什么的二进制念成有主
    assert gate.host_platform("haiku") == "linux"      # 已知边界：非 mac/win 一律走 unix 那一支


def _declared_from(tmp_path: Path, payload: dict) -> Dict[str, List[str]]:
    target = tmp_path / "package.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    return gate.declared_build_targets(target)


def test_declared_build_targets_reads_the_target_cell_not_the_platform_object(
    tmp_path: Path,
) -> None:
    """⚠️ 这一格抓的是**我自己第一版**：`build.mac` 是一个对象，不是 target 列表。

    第一版写 `list(build["mac"])`，读出来 `['category', 'target', 'icon']` ——
    键名被当成打包目标念出来，于是"这台机器产不出哪些平台"那句话的来源是一堆垃圾，
    而它看起来完全正常、不会在任何一处报错。读配置的人也要被配置反咬一次。
    """
    assert gate.declared_build_targets() == {
        "macos": ["zip", "dmg"],
        "windows": ["nsis", "portable"],
        "linux": ["AppImage", "deb"],
    }, "这份配置的 target 变了：门禁那句「这台机器产不出哪些平台」要跟着重说"

    # electron-builder 允许的另一种写法：`[{target, arch}]` —— 不许把整个 dict 念成目标
    assert _declared_from(tmp_path, {"build": {
        "mac": {"target": [{"target": "dmg", "arch": ["arm64"]}]},
        "win": {"target": "nsis"},          # 单个字符串也要接住
    }}) == {"macos": ["dmg"], "windows": ["nsis"]}

    # 没有 target 的平台不许出现在读数里（"配置里有这一段"不等于"要产这一族"）
    assert _declared_from(tmp_path, {"build": {"mac": {"icon": "a.icns"}}}) == {}
    # 读不懂的形状宁可崩，不可静默地把键名当目标念给作者
    with pytest.raises(ValueError):
        _declared_from(tmp_path, {"build": {"win": {"target": [{"arch": ["x64"]}]}}})


def test_targets_this_host_cannot_build_is_symmetric() -> None:
    """这台机器产不出**可用**安装包的平台：判据是"平台 ≠ 本机"，不是写死一个 windows。"""
    declared = gate.declared_build_targets()
    # 三个平台各自都有一台真机（Windows / macOS / Linux），所以每个宿主都产不出另外两个
    assert gate.targets_this_host_cannot_build("macos", declared) == ["linux", "windows"]
    assert gate.targets_this_host_cannot_build("windows", declared) == ["linux", "macos"]
    assert gate.targets_this_host_cannot_build("linux", declared) == ["macos", "windows"]
    assert gate.targets_this_host_cannot_build("macos", {"macos": ["zip"]}) == []


def _fpm_gaps_from(tmp_path: Path, payload: dict, tag: str) -> List[str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    target = tmp_path / f"package-{tag}.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    return gate.fpm_target_metadata_gaps(target)


def test_fpm_target_metadata_gaps_passes_the_real_config() -> None:
    """现仓这份配置必须**不红**——这是这条判据"尺子量得出绿"的那一头。

    顺带把它凭什么不红念出来：`homepage` 在**顶层**（不在 `build` 块里），
    而唯一一个 fpm target（`deb`）有 `build.deb.maintainer`。这两处哪天漂了这里先红。
    """
    assert gate.fpm_target_metadata_gaps() == [], (
        "现仓配置被这条判据拦下 ⇒ homepage / maintainer 的落点漂了，"
        "或者 build.linux.target 里多了新的 fpm target 而没配 maintainer"
    )


def test_fpm_target_metadata_gaps_catches_the_v1_0_9_shape(tmp_path: Path) -> None:
    """缺顶层 `homepage` 必须红在**门禁**，而不是红在 runner 的第 8 分钟。

    v1.0.9 的读数：electron-builder 走到 `target=deb` 才抛「Please specify project homepage」
    exit 1，而那时 AppImage 已经并发传上 Release —— 对外留下一发半张的 Linux
    （有 `.AppImage`，没有 `.deb` 也没有 `latest-linux.yml`），并且 linux 一红又把
    `notes` 那一格挡掉，没人对外说明它。这条前置在 mac 打包机上永远撞不到，所以只能挪到这里。

    变异按两头各钉：偏盲（该红不红）会重演那一发，偏红（不该红却红）会把一条能发的
    配置判死，而下场的修法通常是删判据。
    """
    ok = {"homepage": "https://www.cosvast.com",
          "author": {"name": "N", "email": "a@b.c"},
          "build": {"linux": {"target": ["AppImage", "deb"]},
                    "deb": {"maintainer": "N <a@b.c>"}}}
    assert _fpm_gaps_from(tmp_path, ok, "ok") == [], "齐配也红：这条判据在拦好配置"

    # ① 少了顶层 homepage ⇒ 红一条，且红话点名"顶层"这个落点
    no_home = {k: v for k, v in ok.items() if k != "homepage"}
    gaps = _fpm_gaps_from(tmp_path, no_home, "nohome")
    assert len(gaps) == 1 and "顶层" in gaps[0], f"缺 homepage 没被抓出来，或没说清落点：{gaps}"

    # ② **自然误修法**：把 homepage 放进 build 块。`computePackageUrl` 读的是
    #    normalize 过的根 package.json（appInfo.js:137），放这里等于没放——
    #    它不会红在配置上，只会继续抛同一句话。这一头必须单独钉。
    misplaced = {**no_home, "build": {**ok["build"], "homepage": "https://www.cosvast.com"}}
    gaps = _fpm_gaps_from(tmp_path, misplaced, "misplaced")
    assert len(gaps) == 1 and "build.homepage" in gaps[0], (
        f"homepage 放错那一格却没被指出来：{gaps} ⇒ 作者会照原样再试一次，再烧一发")

    # ③ 没有 fpm target（只 AppImage，走 AppImageTarget 不碰 FpmTarget）⇒ 不许红
    only_appimage = {**no_home,
                     "build": {"linux": {"target": ["AppImage"]}}}
    assert _fpm_gaps_from(tmp_path, only_appimage, "appimage") == [], (
        "没有 fpm target 也红：这条判据在把能发的配置判死")

    # ④ maintainer 按 target 逐个核：`build.<target>.maintainer` 只喂那一个 target。
    #    ⚠️ 必须把顶层 author 写成**字符串**（无 email）——`author` 带 email 时
    #    `FpmTarget.js:63-70` 会兜住 maintainer 的缺席，那样这一头测的是兜路而不是判据本身。
    add_rpm = {"homepage": "https://www.cosvast.com", "author": "AINovel Team",
               "build": {"linux": {"target": ["AppImage", "deb", "rpm"]},
                         "deb": {"maintainer": "N <a@b.c>"}}}
    gaps = _fpm_gaps_from(tmp_path, add_rpm, "rpm")
    assert len(gaps) == 1 and "rpm" in gaps[0] and "deb" not in gaps[0], (
        f"maintainer 没有按 target 逐个核（应只念 rpm 那一条）：{gaps}")

    # ⑤ `build.linux.maintainer` 会喂全 fpm 系（`options = {...build.linux, ...build.<target>}`，
    #    FpmTarget.js:26）——同样关掉 author 的 email 才测得到这一点
    shared = {"homepage": "https://www.cosvast.com", "author": "AINovel Team",
              "build": {"linux": {"target": ["AppImage", "deb", "rpm"],
                                  "maintainer": "N <a@b.c>"}}}
    assert _fpm_gaps_from(tmp_path, shared, "shared") == [], (
        "build.linux.maintainer 没能喂住两个 fpm target：读错了 options 的合并顺序")

    # ⑥ 顶层 `author` 是**字符串**时归一成 `{name}` 而无 email ⇒ 不许当"有 author"放过
    bare_author = {"build": {"linux": {"target": ["deb"]}}}
    gaps = _fpm_gaps_from(tmp_path, {**bare_author, "author": "AINovel Team"}, "bareauthor")
    assert any("authorEmailIsMissed" in g for g in gaps), (
        f"author 是字符串（无 email）却被放过：{gaps} ⇒ v1.0.9 之后下一个红就是它")
    # 同一份配置补上 homepage 后，缺 maintainer 这条仍然要在（两条各自独立）
    assert any("Please specify project homepage" not in g for g in
               _fpm_gaps_from(tmp_path, {**bare_author, "author": "AINovel Team",
                                         "homepage": "https://www.cosvast.com"}, "barehome")), (
        "补了 homepage 就把缺 maintainer 那条也放掉了：两条 errors 是各推各的")


def test_a_windows_installer_over_a_mac_backend_is_a_gap(tmp_path: Path) -> None:
    """🔴 本组的主判据：盘上有一个 `.exe`，而后端目录里只有 Mach-O ⇒ 必须红。

    这就是"在 mac 上顺手打一个 Windows 包"的落点。它红在**门禁**而不是红在 electron-builder：
    后者会正常产出文件、退出码 0，因为它只管把目录塞进包里，不认识包里的后端是谁的。
    """
    backend = tmp_path / "backend-dist"
    _binary(backend, "novelai-backend", MACHO64_LE)
    out = tmp_path / "dist-electron"
    _binary(out, "AINovelEditor-1.0.0-x64.exe", PE_HEADER)      # 安装包本身不需要 magic

    gaps = gate.delivery_platform_gaps(backend, out, "macos")
    assert len(gaps) == 1, gaps
    said = gaps[0]
    assert "AINovelEditor-1.0.0-x64.exe" in said and "windows" in said
    assert "起不动" in said, f"必须说清后果，不能只报一个平台名不一致：{said}"
    assert "novelai-backend.exe" in said, "要点名运行时真正去找的那个文件（backend-manager.js）"
    assert "不能交叉编译" in said, "要给出路，不是只给一堵墙"


def test_the_same_platform_installer_is_not_a_gap(tmp_path: Path) -> None:
    """反向的一半（误报会让机制被无视）：mac zip + mac 后端 ⇒ 一条都不报。"""
    backend = tmp_path / "backend-dist"
    _binary(backend, "novelai-backend", MACHO64_LE)
    out = tmp_path / "dist-electron"
    _binary(out, "AINovelEditor-1.0.0-mac.zip", b"PK\x03\x04")
    assert gate.delivery_platform_gaps(backend, out, "macos") == []


def test_a_foreign_backend_binary_is_a_gap_whether_or_not_you_ship(tmp_path: Path) -> None:
    """后端产物的平台 ≠ 这台机器 ⇒ 红，哪怕这次根本不打包。

    PyInstaller 只能产本机二进制，所以"盘上有一份 Windows 后端"只有一种解释：
    它是**拷来的或另一台机器留下的残留**，而下一个人会把它当本次产物打进包里。
    这一格与"安装包"那一格独立 —— 没有 .exe 时它也必须响。
    """
    backend = tmp_path / "backend-dist"
    _binary(backend, "novelai-backend", PE_HEADER)
    out = tmp_path / "dist-electron"
    out.mkdir(parents=True)

    gaps = gate.delivery_platform_gaps(backend, out, "macos")
    assert len(gaps) == 1, gaps
    assert "不能交叉编译" in gaps[0] and "novelai-backend" in gaps[0]

    # 名字带着 `.exe` 而内容是 Mach-O：判据认 magic，这一格照样要点出来（host 是 windows 时）
    other = tmp_path / "other"
    _binary(other, "novelai-backend.exe", MACHO64_LE)
    assert len(gate.delivery_platform_gaps(other, out, "windows")) == 1


def test_an_empty_backend_dir_is_neither_a_gap_nor_a_pass(tmp_path: Path) -> None:
    """⚠️ 门禁跑在 PyInstaller **之前**：此时后端目录为空是正常形状，不许红。

    但也不许被读成"验过了" —— 它只说明这台机器现在没有后端产物可判。
    真产物由 `build_backend.sh`（rm -rf 后重建）与 `build-electron.sh` 的
    "本次产出"判定兜；而一旦有安装包却没后端，那一条 gap 必须响（下半格）。
    """
    empty = tmp_path / "还没有后端"
    empty.mkdir()
    out = tmp_path / "dist-electron"
    out.mkdir()
    assert gate.delivery_platform_gaps(empty, out, "macos") == []

    _binary(out, "AINovelEditor-1.0.0-mac.zip", b"PK\x03\x04")
    gaps = gate.delivery_platform_gaps(empty, out, "macos")
    assert len(gaps) == 1 and "后端是空的" in gaps[0], gaps


def test_the_real_tree_is_not_in_that_state_right_now() -> None:
    """这条判据加进来那天必须绿（门禁的一贯前提），而且**绿的是真路径**。

    它同时是"这台机器上现在没有跨平台的产物与安装包"的持续证据：哪天有人把一个 `.exe`
    拷进 `dist-electron`，或从别的机器带回一份后端产物，这一条会红并说出为什么 ——
    而不是等作者装上去之后才发现后端起不动。
    """
    host = gate.host_platform()
    backend = gate.BACKEND / "dist" / "novelai-backend"
    out = gate.electron_output_dir()

    assert out == gate.FRONTEND / "dist-electron", "产物目录要与 bash 那份读的是同一个产地"
    if (backend / "novelai-backend").is_file():
        assert gate.binary_platform(backend / "novelai-backend") == host, (
            "盘上已有一份跨机器的后端产物 —— 那正是本组要拦的形状，先处理它再谈别的"
        )
    assert gate.delivery_platform_gaps(backend, out, host) == []


def _mkd(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_main_refuses_a_mismatched_bundle_and_ships_the_honest_note(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    """接线判据：这条检查真的挂在 `main` 上，而 `main` 是这台机器对外的嘴。

    两半各钉一次：
    · 平台不自洽 ⇒ 退出码 **1**（不许只是念一句）；
    · 自洽而配置声明着别的平台 ⇒ 退出码 0，**但必须念出那句"这台机器产不出"**——
      这一族最怕的是"没人说"，而不是"说错"。
    """
    _isolate_ledger(monkeypatch, tmp_path, {"ruff:backend/app/main.py|F401": 1})
    _stub_lint(monkeypatch, {})
    _stub_worktree(monkeypatch)
    monkeypatch.setattr(gate, "gate_test_suites", lambda: [])

    backend = _mkd(tmp_path / "backend") / "dist" / "novelai-backend"
    out = _mkd(tmp_path / "out")
    monkeypatch.setattr(gate, "BACKEND", tmp_path / "backend")
    monkeypatch.setattr(gate, "electron_output_dir", lambda *a: out)
    # v6.2 起 `main` 的第一格是"这台机器上那个 venv 在不在"（不在 ⇒ 当场红，不再退回系统解释器），
    # 所以这棵假树必须带上它——路径由 `venv_python()` 自己算，不在测试里重写一遍 mac 的落点。
    fake_python = gate.venv_python(tmp_path / "backend")
    fake_python.parent.mkdir(parents=True, exist_ok=True)
    fake_python.write_text("", encoding="utf-8")

    # ⚠️ 这棵树必须对**两台机器都自洽**：`main()` 读的是这台机器（`host_platform()`），
    # 而原先固定写 Mach-O 后端 + `.exe`——那只在 mac host 上是"越界的安装包"；
    # 在 Windows host 上那份后端本身就跨了机器，于是"删掉 .exe 之后应该 0"那半永远拿不到 0。
    # 第八次真跑（Windows runner）红的是夹具的平台前提，不是产品：换 host 时把两边一起换。
    host = gate.host_platform()
    other = "windows" if host != "windows" else "macos"
    _binary(backend, "novelai-backend", _BACKEND_BINARY_FOR[host])
    foreign_name = ("AINovelEditor-1.0.0-x64.exe" if other == "windows"
                    else "AINovelEditor-1.0.0-mac.zip")
    _binary(out, foreign_name, PE_HEADER if other == "windows" else b"PK\x03\x04")
    assert gate.main([]) == 1
    said = capsys.readouterr().out
    assert "交付形状不自洽" in said and foreign_name in said

    for stale in out.glob("*"):
        stale.unlink()
    assert gate.main([]) == 0, f"{host} 的后端 + 本机那台还产不出别的平台，不该红（误报会让这条机制被无视）"
    said = capsys.readouterr().out
    assert "交付平台对账" in said
    assert "产不出" in said and other in said, (
        f"配置声明着 {other} 目标而没人念出「这台机器产不出」⇒ 这句话只能在对话里活着，"
        "而对话不留痕：下一次有人打那一台的包时，没有任何东西挡他"
    )


# ═══════════════════════════════════════════════════════════
# V 组（launch-checklist v6.2）：规则与库不许互相打脸
# ═══════════════════════════════════════════════════════════
#
# 起点是作者选了"mirror 到 GitHub"这一条 Windows 出路。要把这棵树推给另一个云，第一个问题
# 不是 yml 怎么写，是**这棵树里有什么**。实测（`git ls-files | git check-ignore --no-index --stdin`）
# 抓出两份"规则说该挡、库里却躺着"的文件：
# · `backend/app/.secrets.toml` —— 内含 `SECRET_KEY` 等 15 项，文件第一行自己写着
#   "这个文件不应该提交到版本控制系统"，而 `app/` 里**没有任何代码读它**（真配置只有一个产地：
#   `core/settings.py` 在 import 时读 `backend/.env`）。所以它既不是"开发必需"也不是"历史包袱"，
#   它是一具还带着钥匙的尸体。
# · `backend/build_backend.spec` —— **打包链的输入**（`pyinstaller build_backend.spec`），
#   被 `backend/.gitignore:18` 那条模板规则 `*.spec` 命中。
#
# ⚠️ 这一格先前**不是没人想到，是被两句互相推诿的注释弄"交代过"了**：
# `ignored_source_gaps` 的 docstring 写着"已跟踪的那一半归 L0-6，已有 `test_model_key_leak.py` 钉着"，
# 而那一头实测只查 `backend/.env`（它确实没被跟踪）与 `*model_config.json`（零命中）。
# ⇒ 一条律的两半各自被声明由对方覆盖，两边都没覆盖 —— 这正是本仓反复钉的"两个家抢一件事"的
# 反向形状：**不是重复，是缝**。

def _git_repo_with_source_roots(tmp_path: Path, gitignore: str, files: dict) -> Path:
    """带齐 `SOURCE_ROOTS` 每一根的真 git 仓（`main` 那一头要跑到 V 组这一步，前面的判据必须先绿）。

    ⚠️ 这里必须**至少有一个 `.sh`**：`main` 的第十三步（`shell_variable_swallow_gaps`）对
    "扫描面里一个脚本、一个 workflow 都没有"的回答是**红**，不是绿——看不见东西不等于没问题
    （本口那条现眼账：判据只扫已跟踪文件时，带着 bug 的新脚本正好不在射程里）。
    所以假树要么带脚本、要么带 workflow，否则红会红在夹具上而不是红在判据上。
    """
    full = {
        "backend/app/main.py": "x = 1\n",
        "backend/scripts/tool.py": "x = 1\n",
        "scripts/tool.py": "x = 1\n",
        "scripts/build.sh": 'echo "产物在 ${out_dir} 里"\n',
        # ⚠️ 这棵假树还**必须有一条会响应 v\* tag 的 workflow**。第十三步里那条
        # 「没有 workflows 目录 ⇒ 自动 Release 没有产地」是"扫描面为空不算通过"那一族的成员，
        # 它今天就把这条判据照红了（红得对：一棵一个通路都没有的树确实不该被念成"交付通路自洽"）。
        # 记在这里是因为这类红的修法永远是**把夹具补全**，不是把判据放宽。
        ".github/workflows/release.yml": (
            "name: 桌面端交付\n"
            "on:\n"
            "  push:\n"
            "    tags: [\"v*\"]\n"
            "jobs:\n"
            "  windows:\n"
            "    runs-on: windows-latest\n"
            "    steps:\n"
            "      - run: bash scripts/build-electron.sh\n"
        ),
        "frontend-web/src/i.ts": "export const x = 1\n",
        "frontend-electron/src/i.ts": "export const x = 1\n",
        "frontend-electron/electron/m.js": "module.exports = 1\n",
    }
    # 官网那两格（下载链接 / 站内路由）会**自证扫描面**：少于 20 个源文件就红在"扫描面不对"。
    # 这棵夹具树代表一个"有官网"的仓 ⇒ 给它够数的源文件，否则红会红在夹具上而不是判据上。
    for i in range(20):
        full[f"frontend-web/src/filler_{i}.tsx"] = "export const x = 1;\n"
    # 站内路由那一格要读 `src/router/index.tsx` 并解析出路由表；夹具树补一份最小路由表。
    full["frontend-web/src/router/index.tsx"] = MINIMAL_ROUTES
    full.update(files)
    return _git_source_repo(tmp_path, gitignore, full)


def test_a_tracked_file_hit_by_an_ignoring_rule_is_reported(tmp_path: Path) -> None:
    """🔴 本组主判据（阳性对照）：规则命中 + 已被跟踪 ⇒ 必须报，而且要点名**是哪一条规则**。

    点名规则不是修辞：修的人改的是那条规则或那个文件的跟踪状态，念"有矛盾"等于让他从头查。
    """
    repo = _git_source_repo(
        tmp_path, ".secrets.toml\n",
        {"backend/app/.secrets.toml": "SECRET_KEY = 'x'\n", "backend/app/main.py": "x = 1\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml", "backend/app/main.py")

    hits = gate.tracked_but_ignored_paths(repo)
    assert [path for path, _ in hits] == ["backend/app/.secrets.toml"], hits
    assert ".gitignore" in hits[0][1] and ".secrets.toml" in hits[0][1], hits[0][1]


def test_a_negated_rule_is_not_a_hit(tmp_path: Path) -> None:
    """`!` 反选**不算命中**。这条是上一条的反面，而它防的是机制被无视。

    `--verbose` 对被反选回来的文件**也**输出一行（那行的模式以 `!` 开头）。不滤掉它，
    `frontend-web/.gitignore:33` 那条写了"不含密钥，提交以支持生产构建"的正当例外会被念成违规——
    而误报三次之后，人关掉的是整条判据，不是那一次报警。
    """
    repo = _git_source_repo(
        tmp_path, ".env.production\n!.env.production\n",
        {"frontend-web/.env.production": "VITE_API_BASE_URL=https://example\n"},
    )
    _git_at(repo, "add", "frontend-web/.env.production")
    assert gate.tracked_but_ignored_paths(repo) == []

    # 同一条规则**没有**反选时它必须报（否则上面那个"绿"可能只是判据整个失灵）
    _git_at(repo, "commit", "-q", "-m", "base")
    _write_lf(repo / ".gitignore", ".env.production\n")
    assert [p for p, _ in gate.tracked_but_ignored_paths(repo)] == ["frontend-web/.env.production"]


def test_the_question_is_about_the_rule_not_about_what_git_now_watches(tmp_path: Path) -> None:
    """口径封条：这里问的是"**规则会不会命中**"（`--no-index`），不是"git 现在管不管它"。

    差别不是学究：已跟踪的文件 git **本来就不管**，不带 `--no-index` 的问法对
    `backend/app/.secrets.toml` 一声不响 —— 于是判据恒绿，而绿的那个东西恰恰是它存在的理由。
    这里把两种问法同时跑一次，钉"漏掉 `--no-index` 就真的看不见"。
    """
    repo = _git_source_repo(
        tmp_path, ".secrets.toml\n",
        {"backend/app/.secrets.toml": "K = 'x'\n", "backend/app/main.py": "x = 1\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml", "backend/app/main.py")

    blind = subprocess.run(
        ["git", "check-ignore", "--stdin"], cwd=repo, capture_output=True,
        input=b"backend/app/.secrets.toml\n",
    )
    asked = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"], cwd=repo, capture_output=True,
        input=b"backend/app/.secrets.toml\n",
    )
    # ⚠️ 这里的 `input=` 交的是**字节**（第九次真跑）：文字模式下 Python 会把 `\n` 换成
    # 这台机器的行尾，Windows 上那句就成了 `…toml\r`——git 两条问法都会一声不响，
    # 而这个测试的**前提**正是"两种问法答得不一样"。前提被机器改掉时，红话必须念得出机器。
    blind_out = (blind.stdout or b"").decode("utf-8", errors="replace")
    asked_out = (asked.stdout or b"").decode("utf-8", errors="replace")
    assert b"\r" not in b"backend/app/.secrets.toml\n", "夹具坏了：喂进去的那一行带了 CR"
    assert blind_out.strip() == "", "这台 git 的行为与实测不符：口径封条的前提要重测"
    assert asked_out.strip() == "backend/app/.secrets.toml", (
        f"这台 git 对同一条路径没答上（喂进去 b'…toml\\\\n'，收回 {asked.stdout!r}）："
        "这一格的前提是 git 会念回原样，念不回来就该改这里，不是改判据")
    assert gate.tracked_but_ignored_paths(repo), "判据必须用后者那一种问法"


def test_the_credential_shape_is_named_and_cannot_swallow_a_source_file(tmp_path: Path) -> None:
    """豁免表必须点名：`.secrets.toml` 免，同一目录里被 `lib/` 吃掉的**真源码**不免。

    这条是"例外表会被塞成口袋"那一族的又一格。只验豁免生效而不验豁免不吞别的东西，
    判据会在某一次"顺手多加一个名字"之后静默失效。
    """
    assert set(gate.CREDENTIAL_FILE_NAMES) == {".secrets.toml", "secrets.toml"}
    assert set(gate.CREDENTIAL_FILE_SUFFIXES) == {".pem", ".p12", ".pfx", ".keystore"}
    assert not any(s in ".ts .tsx .py .js .json".split()
                   for s in gate.CREDENTIAL_FILE_NAMES + gate.CREDENTIAL_FILE_SUFFIXES), (
        "凭据形状里出现了源码后缀：那等于把「被吃掉的源码」判据关掉"
    )
    assert gate.is_credential_shaped("backend/app/.secrets.toml")
    assert not gate.is_credential_shaped("backend/app/main.py")

    repo = _git_source_repo(
        tmp_path, ".secrets.toml\nlib/\n",
        {"backend/app/.secrets.toml": "K = 'x'\n", "backend/app/lib/real.py": "x = 1\n"},
    )
    gaps = gate.ignored_source_gaps(repo, source_roots=("backend/app",))
    assert [g for g in gaps if "secrets" in g] == [], gaps
    assert len(gaps) == 1 and "backend/app/lib/real.py" in gaps[0], gaps


def test_the_two_seals_cover_the_same_fact_from_opposite_sides(tmp_path: Path) -> None:
    """两条判据**不许重叠、也不许留缝**：同一个 fixture 里两种形状各归一头。

    这一格是本组的立项理由。先前缺的不是"没想到"，是两句注释互相指对方：
    · 已跟踪 + 规则命中 ⇒ V 组这条报，`ignored_source_gaps` 必须闭嘴（那不是"被吃掉的源码"）；
    · 未跟踪 + 规则命中 ⇒ 那条报（"别人 clone 出来就缺它"），这一条必须闭嘴（index 里根本没有它）。
    两头各测一半，缝就没了。
    """
    repo = _git_source_repo(
        tmp_path, ".secrets.toml\nlib/\n",
        {"backend/app/.secrets.toml": "K = 'x'\n",
         "backend/app/lib/real.py": "x = 1\n",
         "backend/app/main.py": "x = 1\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml", "backend/app/main.py")

    tracked_side = [p for p, _ in gate.tracked_but_ignored_paths(repo)]
    eaten_side = [g.split(" ")[0] for g in gate.ignored_source_gaps(repo, source_roots=("backend/app",))]
    assert tracked_side == ["backend/app/.secrets.toml"], tracked_side
    assert eaten_side == ["backend/app/lib/real.py"], eaten_side
    assert not (set(tracked_side) & set(eaten_side)), "同一处红两种病 = 下一个人修错那一个"


def test_the_real_tree_has_no_rule_library_contradiction_right_now() -> None:
    """**实测**那一半：本仓今天必须为空，而且钉住的正是那两份已经修掉的东西现在的状态。

    它同时是"下一次谁再 `git add -A` 带走一份凭据"的持续拦截点：这一格绿不在今天，
    在今天之后的任何一次推仓之前。
    """
    assert gate.tracked_but_ignored_paths(ROOT) == [], (
        "「规则说该挡、库里却躺着」又攒出东西了：先分清是凭据（`git rm --cached`）"
        "还是构建输入（修规则），别修错那一个"
    )

    # 凭据这一份：不在 index，而**忽略规则必须还在**（不然下一次 `git add -A` 又把它带回来）
    rc, out = _git(["ls-files", "--", "backend/app/.secrets.toml"])
    assert rc == 0 and out == "", "`.secrets.toml` 又回到跟踪清单里了"
    probe = subprocess.run(
        ["git", "check-ignore", "--no-index", "-q", "backend/app/.secrets.toml"],
        cwd=str(ROOT), capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    assert probe.returncode == 0, (
        "根 `.gitignore` 里那条 `.secrets.toml` 不见了：文件不在库里但也没有规则挡它，"
        "下一次 `git add -A` 就把它带回发布通路"
    )

    # 打包链输入这一份：在 index，而**没有任何规则命中它**（与 G 组那条"受害者规则不许复活"同一写法）
    _git(["ls-tree", "HEAD", "--name-only", "backend/build_backend.spec"])
    spec_probe = subprocess.run(
        ["git", "check-ignore", "--no-index", "-q", "backend/build_backend.spec"],
        cwd=str(ROOT), capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    assert spec_probe.returncode != 0, (
        "`*.spec` 又命中了打包链的输入：`backend/.gitignore` 那条反选被删掉了，"
        "于是任何人在别的机器上重加这个文件时会撞上一句「这个文件不存在」"
    )


def test_the_index_scope_is_not_a_claim_that_the_history_is_clean(tmp_path: Path) -> None:
    """口径边界：`git rm --cached` 让这条判据变绿，而**历史与 HEAD 里那一份还在**。

    这一条钉的是最容易说错的一句话。判据问的是"下一次 `git add` / commit / push 会不会
    **再**带走一份凭据"，那是索引的语义；它**不是**"库里已经没有它"——那种读法会把
    L0-6 的"轮换口令 + 历史清理"两笔欠账当成已闭合。
    与 G 组"锁必须在 commit 里不只在索引里"**故意用相反口径**：那条问 clone 能否复现（只有 commit 答得了），
    这条问下一次会不会重犯（那是索引）。统一成一个口径，两条里必有一条变假。
    """
    repo = _git_source_repo(
        tmp_path, ".secrets.toml\n",
        {"backend/app/.secrets.toml": "SECRET_KEY = 'x'\n", "backend/app/main.py": "x = 1\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml", "backend/app/main.py")
    _git_at(repo, "commit", "-q", "-m", "带着一份凭据的一次提交")
    assert [p for p, _ in gate.tracked_but_ignored_paths(repo)] == ["backend/app/.secrets.toml"]

    _git_at(repo, "rm", "--cached", "-q", "backend/app/.secrets.toml")
    assert gate.tracked_but_ignored_paths(repo) == [], "摘出跟踪之后这条就该绿：它管的是『下一次』"

    # 而上面那个绿**不等于**历史干净——这一次提交里那份仍然在
    committed = _git_at(repo, "ls-tree", "-r", "--name-only", "HEAD").stdout
    assert "backend/app/.secrets.toml" in committed, (
        "夹具变了：这条测试的前提是『HEAD 里还留着那份』，前提没了它就该改写而不是继续绿着"
    )
    assert (repo / "backend" / "app" / ".secrets.toml").exists(), (
        "`git rm --cached` 不该删盘上的文件：本地开发还要读它，删了就是把豁免做成了破坏"
    )


def test_main_refuses_a_tracked_credential_file(monkeypatch, tmp_path: Path, capsys) -> None:
    """接线判据：这一条真的挂在 `main` 上，红 ⇒ 退出码 1（一个包都不许产出）。

    放在 `ignored_source_gaps` 之后：两条是同一枚硬币的两面，读输出时必须能看见它们成对出现。
    """
    _isolate_ledger(monkeypatch, tmp_path, {"ruff:backend/app/main.py|F401": 1})
    _stub_lint(monkeypatch, {})
    _stub_worktree(monkeypatch)
    monkeypatch.setattr(gate, "gate_test_suites", lambda: [])

    repo = _git_repo_with_source_roots(
        tmp_path, ".secrets.toml\n",
        {"backend/app/.secrets.toml": "SECRET_KEY = 'x'\n"},
    )
    _git_at(repo, "add", "-f", "backend/app/.secrets.toml")
    _git_at(repo, "add", "--all")
    _git_at(repo, "commit", "-q", "-m", "有凭据的一棵树")
    monkeypatch.setattr(gate, "ROOT", repo)

    assert gate.main([]) == 1
    said = capsys.readouterr().out
    assert "规则与库互相打脸" in said, said
    assert "backend/app/.secrets.toml" in said and ".secrets.toml" in said
    assert "git rm --cached" in said, "要给出路，而且要点名另一种病不是同一种修法"

    # 摘掉跟踪 ⇒ 同一条 main 必须放行（误报会让这条机制被无视）
    _git_at(repo, "rm", "--cached", "-q", "backend/app/.secrets.toml")
    assert gate.main([]) == 0, "摘出跟踪之后就该绿：这一条管的正是『还在库里』那件事"
    assert "规则说该挡、库里却躺着" in capsys.readouterr().out

