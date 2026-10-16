#!/usr/bin/env python3
"""发布门禁：把"能不能打包"从人的记性挪进一条命令（上线清单 L0-4 第一格）。

**为什么是脚本而不是 CI 配置**：实测过仓库的远端只有 gitee（`git remote -v`），
`.github/workflows` 加了不会有任何东西执行。⇒ 门禁必须挂在"发布"这个**必经动作**上
（`scripts/build-electron.sh` 一开头就调它），而不是挂在某个平台身上。
这是本仓那条老判据的第 N 次兑现：**没人走的通路等于没有那条通路**。

**门禁必须第一天就绿**（用户定的尺子）。实测基线（2026-10-15 与本周起点 `e76f174bc` 对照）：
`ruff check .` 233 → 234（既有债，本周一条没还）、`npm run lint` 恒为 150 项含 5 errors ⇒
现成的检查**本身就是红的**。所以这里不假装干净，用的是**台账棘轮**：

· 机械可修的先自动修完（190 条 ruff + 5 条 eslint，本仓已经做完）；
· 剩下的既有债逐条进 `lint_baseline.json`，按 `(文件, 规则)` 记数；
· **只减不增**：新增条目或某条目计数上升 ⇒ 门禁红；计数下降 ⇒ 绿并提示可以下调台账。

为什么按 `(文件, 规则)` 而不是按总数：只看总数时，"修掉一条 + 引入一条"计数不变就混过去了。
为什么台账不许手工加条目：加条目 = 给那个文件那条规则**永久失明**，那正是本项目
"存在即信任 / 静默降级"反复钉的东西。唯一合法路径是 `--update` 之后看 diff 复核。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend-electron"
BASELINE_PATH = Path(__file__).resolve().parent / "lint_baseline.json"

#: 台账里的键形状：`"<文件相对路径>|<规则码>" -> 条数`。
#: 相对路径而不是绝对路径：台账要进版本库，任何含用户名的绝对路径都会让它不可复现。
Key = str
Counts = Dict[Key, int]
Item = Tuple[Key, int]  # (台账键, 当前条数)


def repo_relative(absolute_path: str) -> str:
    """把工具输出的绝对路径折成仓内相对路径。

    折不动（真在仓外，比如 node_modules 里的产物）就保留原样并加一个前缀标记：
    宁可让台账里出现一条显眼的怪键，也不要静默地把 `..` 拼出一个跨越仓库边界的相对路径——
    那种键每台机器不一样，台账当天就失去可比性。
    """
    p = Path(absolute_path)
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return f"OUTSIDE_REPO/{p.name}"


def ruff_counts(raw_json: str) -> Counts:
    """把 `ruff check --output-format=json` 折成台账形状。"""
    out: Counts = {}
    for finding in json.loads(raw_json or "[]"):
        key = f"{repo_relative(finding['filename'])}|{finding.get('code') or 'E000'}"
        out[key] = out.get(key, 0) + 1
    return out


def eslint_counts(raw_json: str) -> Counts:
    """把 `eslint -f json` 折成台账形状（含 error 与 warning，门禁不看严重级别）。

    刻意不按 severity 过滤：`--max-warnings 0` 那种"警告也算红"的口径正是本仓今天做不到的那条，
    而台账棘轮管的是**有没有变多**，两者不冲突。
    """
    out: Counts = {}
    for file_result in json.loads(raw_json or "[]"):
        for msg in file_result.get("messages", []):
            rule = msg.get("ruleId") or "parse-error"
            key = f"{repo_relative(file_result['filePath'])}|{rule}"
            out[key] = out.get(key, 0) + 1
    return out


def regressions(baseline: Counts, current: Counts) -> List[str]:
    """比出台账**变差**的部分。这是整条纪律唯一的产地，所以它必须是纯函数、必须被测。

    返回可读的行（`键 台账 N → 现在 M`），空列表 = 绿。
    注意方向：**减少是好事，不进这个列表**；新增的键（基线里根本没有）按 0 算，必然被抓。
    """
    bad: List[str] = []
    for key, now in sorted(current.items()):
        allowed = baseline.get(key, 0)
        if now > allowed:
            bad.append(f"{key}: 台账 {allowed} → 现在 {now}（多了 {now - allowed} 条）")
    return bad


def stale_keys(baseline: Counts, current: Counts) -> List[str]:
    """台账里已经不存在于当前代码的键，或计数已经低于台账的键 ⇒ 该下调了。

    它单独列出来是因为**方向相反**：这些不是错误，是"债真的少了"。不提示的话，
    台账会越用越松（每次有人修掉一条但没下调，下一个人新增一条就照样绿）。
    """
    loose: List[str] = []
    for key, allowed in sorted(baseline.items()):
        now = current.get(key, 0)
        if now < allowed:
            loose.append(f"{key}: 台账 {allowed} → 现在 {now}")
    return loose


def merged_baseline(ruff: Counts, eslint: Counts) -> Counts:
    """两份工具的输出并成一份台账，键带上工具前缀免得 `E501` 这类名字互相撞。"""
    merged: Counts = {}
    for source, counts in (("ruff", ruff), ("eslint", eslint)):
        for key, n in counts.items():
            merged[f"{source}:{key}"] = n
    return merged


def split_merged(merged: Counts) -> Tuple[Counts, Counts]:
    """`--update` 读旧台账时用：把带前缀的键还原成两份。"""
    ruff: Counts = {}
    eslint: Counts = {}
    for key, n in merged.items():
        if key.startswith("ruff:"):
            ruff[key[len("ruff:") :]] = n
        elif key.startswith("eslint:"):
            eslint[key[len("eslint:") :]] = n
    return ruff, eslint


# ═══════════════════════════════════════════════════════════
# 跑：把工具的输出接进上面那些纯函数
# ═══════════════════════════════════════════════════════════


def _run(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def _pick_python() -> str:
    """必须用 `backend/.venv` 里那个解释器（本仓规矩：Python 只在 .venv 里跑）。"""
    venv_py = BACKEND / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


def current_lint_counts() -> Tuple[Counts, int, str]:
    """跑 ruff + eslint，返回合并台账形状 + 一个"工具本身有没有崩"的退出码。

    ⚠️ ruff / eslint **有违规时退出码非零是正常行为**，不能当门禁崩掉处理——
    这里只取它们的标准输出（JSON），退出码只用来识别"工具压根没跑起来"（那才是真失败）。
    """
    notes: List[str] = []

    py = _pick_python()
    rc, out, err = _run([py, "-m", "ruff", "check", ".", "--output-format=json"], BACKEND)
    if rc not in (0, 1):
        return {}, rc, f"ruff 没跑起来（rc={rc}）：{err[:400]}"
    ruff = ruff_counts(out)

    rc2, out2, err2 = _run(
        ["npx", "eslint", ".", "--ext", "ts,tsx", "--report-unused-disable-directives", "-f", "json"],
        FRONTEND,
    )
    if not out2.strip():
        return {}, rc2, f"eslint 没跑起来（rc={rc2}）：{err2[:400]}"
    eslint = eslint_counts(out2)

    if rc2 not in (0, 1, 2):
        notes.append(f"eslint 退出码异常（{rc2}）")

    return merged_baseline(ruff, eslint), 0, "\n".join(notes)


def load_baseline() -> Counts:
    if not BASELINE_PATH.exists():
        return {}
    data = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    return {k: int(v) for k, v in data.get("lint", {}).items()}


def write_baseline(counts: Counts) -> None:
    payload = {
        "_说明": (
            "lint 台账：按 `工具:文件相对路径|规则码` 记条数。**只许减不许增**——"
            "新增条目等于让那个文件那条规则永久失明。合法的重生成路径只有一个："
            "`python scripts/release_gate.py --update`，然后 review diff。"
        ),
        "lint": dict(sorted(counts.items())),
    }
    BASELINE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def gate_test_suites() -> List[Tuple[str, int, str]]:
    """四套"能不能跑起来 / 能不能复现"的硬检查。返回 [(名字, 退出码, 尾部输出)]。

    顺序按**便宜且致命**排：锁校验最便宜，而它红意味着"装出来的东西根本不一样"，
    后面那三套跑通了也不代表发布的是同一个东西。

    ⚠️ 守卫：这里跑的是**包含本文件在内的整套后端测试**。若从 pytest 进程内部把它叫起来，
    就会再嵌套一层整套跑（实测能把一台机器挂住十几分钟）。所以直接拒绝，而不是靠人记得。
    """
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError(
            "gate_test_suites 不能在 pytest 里调用（会自我递归跑整套测试）。"
            "测试要验它的行为请 monkeypatch 掉它。"
        )
    checks: List[Tuple[str, List[str], Path]] = [
        ("依赖锁与声明同步（uv lock --check）", ["uv", "lock", "--check"], BACKEND),
        ("后端测试全套", [_pick_python(), "-m", "pytest", "-q", "-p", "no:randomly"], BACKEND),
        # 跑的是**打包脚本将要跑的那条命令**，不是它的一个子集。
        # 实测教训（2026-10-16）：这里原先是 `npx tsc --noEmit`，而 `build-electron.sh` 跑的是
        # `pnpm run build`——那条因为 pnpm-workspace.yaml 缺 `packages` 直接挂掉，而门禁五步全绿。
        # `pnpm run build` 是 `tsc && vite build`，类型检查一分不少，还顺手把"产物造得出来"覆盖了。
        ("前端产物构建（打包脚本用的同一条）", ["pnpm", "run", "build"], FRONTEND),
        ("前端纯函数测试", ["npm", "run", "test:lib"], FRONTEND),
    ]
    results: List[Tuple[str, int, str]] = []
    for name, cmd, cwd in checks:
        rc, out, err = _run(cmd, cwd)
        tail = (out or err).strip().splitlines()[-3:]
        results.append((name, rc, " / ".join(tail)))
    return results


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="发布门禁（打包必经）")
    parser.add_argument("--lint-only", action="store_true", help="只比 lint 台账，不跑测试套件")
    parser.add_argument("--update", action="store_true", help="把当前 lint 计数写回台账（只许变少）")
    args = parser.parse_args(argv)

    counts, rc, note = current_lint_counts()
    if rc != 0:
        print(f"❌ {note}", file=sys.stderr)
        return 1

    baseline = load_baseline()
    bad = regressions(baseline, counts)
    loose = stale_keys(baseline, counts)

    if args.update:
        if bad and not baseline:
            print("⚠️ 台账为空而当前有违规——这是**首次建台账**，直接写入。")
        elif bad:
            print("❌ 当前违规比台账多，拒绝更新（棘轮不许放宽）。变差的部分：")
            for line in bad:
                print("   " + line)
            return 1
        write_baseline(counts)
        print(f"✅ 台账已更新：{len(counts)} 个键、合计 {sum(counts.values())} 条")
        return 0

    if bad:
        print("❌ lint 台账被突破（只减不增）。变差的部分：")
        for line in bad:
            print("   " + line)
        print("   修掉它们；若确属新增规则，改的是代码，不是台账。")
        return 1

    print(f"✅ lint 台账对账通过（当前合计 {sum(counts.values())} 条，均不高于台账）")
    if loose:
        print(
            f"⚠️ 有 {len(loose)} 个键的条数已经低于台账（债真的少了）。"
            "跑 `python scripts/release_gate.py --update` 下调，别让台账空着口子。"
        )

    if args.lint_only:
        return 0

    failed = False
    for name, code, tail in gate_test_suites():
        mark = "✅" if code == 0 else "❌"
        print(f"{mark} {name}（退出码 {code}）{'' if code == 0 else '：' + tail}")
        failed = failed or code != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
