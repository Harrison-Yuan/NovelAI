"""发布门禁（`scripts/release_gate.py`，L0-4 第一格）的化身测试。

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

首跑实录：第 ⑤ 条当场抓出了作者自己刚写进去的一条 F841（`backend/tests/test_release_gate.py`）。
修的是代码，不是台账——这正是这条格子存在的理由。
"""

import importlib.util
import json
from pathlib import Path
from typing import List, Tuple

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release_gate.py"
BUILD_SCRIPT = ROOT / "scripts" / "build-electron.sh"


def _load_gate():
    spec = importlib.util.spec_from_file_location("release_gate", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load_gate()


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


def test_build_electron_actually_calls_the_gate_before_packaging() -> None:
    """**打包必经**才是门禁。挂在没人执行的 workflow 文件上等于没挂（本仓远端只有 gitee）。

    这里只能文本扫（shell 没有 AST），所以按验证工具第六条规矩：认**调用形状**，
    既排除注释里的提及（"讲道理的那句话"永远是第一个命中），也不接受"名字出现但没在执行"。
    """
    lines = _code_lines(BUILD_SCRIPT.read_text(encoding="utf-8"))
    gate_lines = [ln for ln in lines if "release_gate.py" in ln]
    assert gate_lines, "build-electron.sh 里没有一行真的在执行门禁脚本"
    assert any(
        ("python" in ln or "uv run" in ln) and "release_gate.py" in ln for ln in gate_lines
    ), f"门禁的名字出现了但不是在执行它：{gate_lines}"

    idx_gate = next(i for i, ln in enumerate(lines) if "release_gate.py" in ln)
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


def _isolate_ledger(monkeypatch, tmp_path: Path) -> Path:
    """台账读写接到临时文件——按验证工具第五条规矩，落盘产物第一条测试就要自带隔离。"""
    ledger = tmp_path / "lint_baseline.json"
    monkeypatch.setattr(gate, "BASELINE_PATH", ledger)
    return ledger


def _stub_lint(monkeypatch, counts: dict, rc: int = 0, note: str = "") -> None:
    monkeypatch.setattr(gate, "current_lint_counts", lambda: (counts, rc, note))


def _forbid_suites(monkeypatch) -> None:
    """这些测试只验退出码，不许真的去起子进程跑套件（那既慢又会嵌套）。"""

    def boom() -> List[Tuple[str, int, str]]:
        raise AssertionError("这条测试不该触发测试套件")

    monkeypatch.setattr(gate, "gate_test_suites", boom)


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

    def suites() -> List[Tuple[str, int, str]]:
        return [("后端测试全套", 1, "1 failed")]

    monkeypatch.setattr(gate, "gate_test_suites", suites)
    assert gate.main([]) == 1


def test_green_gate_needs_both_the_ledger_and_the_suites(monkeypatch, tmp_path: Path) -> None:
    _isolate_ledger(monkeypatch, tmp_path)
    gate.write_baseline({"ruff:backend/app/a.py|E722": 2})
    _stub_lint(monkeypatch, {"ruff:backend/app/a.py|E722": 2})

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
    assert Path(seen[0][0]) == gate.BACKEND / ".venv" / "bin" / "python"


def test_the_venv_interpreter_is_named_not_inherited(monkeypatch: None) -> None:
    """钉死"点名 venv"而不是"沿用当前解释器"。

    只断言"跑起来的那个就是 venv"是挡不住改动的——测试本来就由 venv 里的 python 发起，
    把 `_pick_python` 换成 `sys.executable` 照样绿。所以这里把 `sys.executable` 冒充成
    系统 python，验证它**不被采纳**。
    """
    monkeypatch.setattr(gate.sys, "executable", "/usr/local/bin/python3")
    assert gate._pick_python() == str(gate.BACKEND / ".venv" / "bin" / "python"), (
        "门禁在用外部解释器：本仓规矩是 Python 只从 backend/.venv 起"
    )


def test_the_gate_is_invoked_with_the_venv_interpreter() -> None:
    """打包脚本那一行也必须点名 venv 解释器，否则门禁自己就违反了这条规矩。"""
    lines = _code_lines(BUILD_SCRIPT.read_text(encoding="utf-8"))
    call = next(ln for ln in lines if "release_gate.py" in ln)
    assert "backend/.venv/bin/python" in call, call
