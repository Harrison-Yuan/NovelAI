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
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend-electron"
FRONTEND_WEB = ROOT / "frontend-web"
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


#: 这台机器上 venv 解释器的落点。Windows 的布局是 `Scripts\python.exe`，其余是 `bin/python`
#: ——这不是修辞：v6.2 实测本仓四处硬编码里有两处就是把 mac/unix 那一半当成唯一形状写死的
#: （`build-electron.sh:62` 与这里原来的 `_pick_python`）。判据的产地只在这一格，别处只许读它。
def venv_python(backend_dir: Optional[Path] = None, system: Optional[str] = None) -> Path:
    root = backend_dir if backend_dir is not None else BACKEND
    if (system or sys.platform) == "win32":
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def tool_command(name: str, system: Optional[str] = None) -> List[str]:
    """把外部工具名折成这台机器上**真能 exec 的**那一个。

    Windows 上 `npm` / `pnpm` / `npx` / `uv` 发的是 `.cmd` 垫片，而 `subprocess` 不带
    `shell=True` 时不会补扩展名 ⇒ `FileNotFoundError`：报出来是"门禁自己崩了"，
    而不是"哪一步没装 / 哪一层的名字写错了"。宁可现在多这一层，也不要下一次拿崩当结论。
    """
    return [f"{name}.cmd" if (system or sys.platform) == "win32" else name]


def _pick_python() -> str:
    """点名 `backend/.venv` 里那个解释器（本仓规矩：Python 只在 .venv 里跑）。

    ⚠️ v6.2 改掉一处**静默降级**：这里原来写死 mac 布局 `bin/python`，探不到就
    `return sys.executable`。在 Windows 上那是恒假（venv 明明装着，只是落在 `Scripts` 目录下），
    于是门禁一路用外部解释器跑完，而它看起来完全正常——正对着作者那条"python 必须在 .venv 里启动"的规矩。
    现在：路径按这台机器算（`venv_python`），探不到**不再退回**，由 `main` 那一步当场红并说人话
    （`test_a_missing_venv_fails_loud_instead_of_borrowing_the_system_python`）。
    """
    return str(venv_python())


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
        tool_command("npx") + ["eslint", ".", "--ext", "ts,tsx",
                               "--report-unused-disable-directives", "-f", "json"],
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
    """五套"能不能跑起来 / 能不能复现"的硬检查。返回 [(名字, 退出码, 尾部输出)]。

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
        ("依赖锁与声明同步（uv lock --check）", tool_command("uv") + ["lock", "--check"], BACKEND),
        ("后端测试全套", [_pick_python(), "-m", "pytest", "-q", "-p", "no:randomly"], BACKEND),
        # 跑的是**打包脚本将要跑的那条命令**，不是它的一个子集。
        # 实测教训（2026-10-16）：这里原先是 `npx tsc --noEmit`，而 `build-electron.sh` 跑的是
        # `pnpm run build`——那条因为 pnpm-workspace.yaml 缺 `packages` 直接挂掉，而门禁五步全绿。
        # `pnpm run build` 是 `tsc && vite build`，类型检查一分不少，还顺手把"产物造得出来"覆盖了。
        ("前端产物构建（打包脚本用的同一条）", tool_command("pnpm") + ["run", "build"], FRONTEND),
        # 同一条律的第二次兑现，对象是**官网**（对外门面）：这一步之前完全没有，
        # 于是 23 个模块 import 一个不存在的 `@/lib/utils`、`tsc -b` 退出码 1、
        # `frontend-web/Dockerfile:21` 那条 `pnpm run build` 在镜像里必挂，而门禁五步全绿。
        # 这里跑的就是 Dockerfile 里那一条，不是它的子集。
        ("官网产物构建（Dockerfile 里跑的同一条）", tool_command("pnpm") + ["run", "build"], FRONTEND_WEB),
        ("前端纯函数测试", tool_command("npm") + ["run", "test:lib"], FRONTEND),
    ]
    results: List[Tuple[str, int, str]] = []
    for name, cmd, cwd in checks:
        rc, out, err = _run(cmd, cwd)
        tail = (out or err).strip().splitlines()[-3:]
        results.append((name, rc, " / ".join(tail)))
    return results


#: 官网页面上"点出去或看得到就为了拿一个文件"的那类链接的扩展名。这张表是判据的**射程**，不许清空。
ARTIFACT_SUFFIXES = (".dmg", ".exe", ".msi", ".apk", ".blockmap", ".zip")

#: 第二类射程（v4.2）：**页面上直接引用的静态资产**（图片、图标、pdf）。
#: 起因是 AboutPage 那四张 `/images/team/*.jpg`——头像与安装包在判据眼里是同一件事：
#: 页面写了一个站点路径，而仓库里没有它的产地，作者看到的就是一个破图。
#: （本轮先由用户定完内容——四个虚构成员整段撤掉——再补这条判据：
#: 先定内容再定判据，否则判据会把一个待定形的东西判成既成事实。）
STATIC_ASSET_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf")

_LINK_SUFFIXES = ARTIFACT_SUFFIXES + STATIC_ASSET_SUFFIXES

#: 行首是这些的一行**不算链接**：判据管的是"作者点得出去的东西"，注释里的路径点不出去。
#: 不设这条的后果实测撞过一次——解释这次撤稿的那段注释里就写着被撤掉的那个路径。
#: ⚠️ 只跳**整行注释**：行尾注释（`code // "/downloads/a.dmg"`）仍会被算成链接。
#: 这是刻意选的保守方向：宁可假红一次（改一下写法就绿），不可假绿（断链躺在代码里没人知道）。
_COMMENT_LINE_PREFIXES = ("//", "*", "/*", "*/", "{/*", "<!--")


def is_comment_line(line: str) -> bool:
    """整行注释的判定（v4.4 提出来给测试用）。

    这条约定现在有**三个读者**（产物链接判据、站内链接判据、测试里的前端扫描）。
    各写一份前缀表迟早漂开——而漂开的那一份照样在判，判出的是各自想象中的规则。
    """
    return line.strip().startswith(_COMMENT_LINE_PREFIXES)

_ARTIFACT_LINK_RE = re.compile(
    r"""['"`](/[^'"`\n]*?\.(?:""" + "|".join(s[1:] for s in _LINK_SUFFIXES) + r"""))['"`]"""
)

#: 这些目录里的每一个文件都**必须是可提交的**：源码、样式、静态资产都算。
#: 少一条根 = 那条根里的"被忽略的源码"永远查不到（v3.8 第二条守卫同形：扫描面要钉死）。
SOURCE_ROOTS = (
    "backend/app",
    "backend/scripts",
    "scripts",
    "frontend-web/src",
    "frontend-electron/src",
    "frontend-electron/electron",
)

#: 源码根里**允许**被 git 忽略的东西：只有解释器/工具自己生成的缓存与系统垃圾。
#: 这张表是判据的例外，不是判据的一部分——它必须小、必须点名、不许清空
#: （清空 = 门禁当天红在一片 `__pycache__` 上，第二天就有人把整条判据关掉）。
IGNORED_OK_SUFFIXES = (".pyc", ".pyo")
IGNORED_OK_DIR_NAMES = ("__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache")
IGNORED_OK_NAMES = (".DS_Store",)

#: 凭据落点的**文件名形状**（v6.2）。**只有一个读者**：`ignored_source_gaps` 用它答反面——
#: 这种东西被忽略是**设计**，不是事故；"别人 clone 出来就缺这个文件"那句话对凭据不成立，
#: 缺它才叫对。没有这条豁免，把 `backend/app/.secrets.toml` 摘出跟踪的**下一步**就会红在那句假话上
#: （实测：临时仓里 `git rm --cached` 之后它当场报"被吃掉"）。
#:
#: ⚠️ 另一头（`tracked_but_ignored_paths`）**故意不读这张表**：那一头问的是"规则说该挡的东西
#: 库里有没有"，oracle 是 git 自己；在这里再套一层名字表，等于把判据的射程缩成"我只认识这两种名字"，
#: 而规则与库打脸的形状远不止凭据（本轮实测的第二条就是 `backend/build_backend.spec` 被 `*.spec` 命中——
#: 它是打包链的输入，不是凭据，照样该红）。
#:
#: 为什么按名字而不是按"内容里有没有 key"：后者要开文件、要定什么叫"像 key"，那是第二套真相，
#: 而且一份空模板和一份填了真凭据的同名文件在判据里会长得一样。
CREDENTIAL_FILE_NAMES = (".secrets.toml", "secrets.toml")
CREDENTIAL_FILE_SUFFIXES = (".pem", ".p12", ".pfx", ".keystore")


def is_credential_shaped(relative_path: str) -> bool:
    """这个**路径**长得像凭据落点吗？判据本体就是上面那两张表，别处不许再抄一份形状。"""
    name = Path(relative_path).name
    return name in CREDENTIAL_FILE_NAMES or name.endswith(CREDENTIAL_FILE_SUFFIXES)


def ignored_source_gaps(repo_root: Path, source_roots=SOURCE_ROOTS) -> List[str]:
    """源码根里**不许存在被 git 忽略的文件**——除非它是上面那张例外表点名的产物。

    这一条是 v4.1 实测教出来的：根 `.gitignore` 是套 kitchen-sink 模板，里面的
    `lib/`（Python 块）与 `public`（Gatsby 块）都**没有前导斜杠**，于是会在任意深度命中，
    正好吃掉本仓两个源码目录 `frontend-web/src/lib/` 与 `frontend-web/public/`：
    23 个模块 `import { cn } from "@/lib/utils"` 而那个文件在仓库里"不存在"——
    **不是没人写，是写了进不了库**，而且 `git status` 对被忽略的文件一声不响
    （它连"未跟踪"都不显示）。⇒ 官网当时 `tsc -b` 退出码 1、根本构建不出来。
    同一族还有一条：`.gitignore:19` 的 `downloads/` 会吃掉 `frontend-web/public/downloads/`，
    所以那句"把产物放进 public/downloads/ 即可生效"就算照做也进不了版本库。

    为什么不自己实现 `.gitignore` 匹配器：那是第二套真相，它会与真 git 漂开（v3.8 的原话）。
    ⇒ 用 `git check-ignore --stdin` 判，并带 `--no-index`（口径写清楚：这里问的是"规则会不会命中"，
    不是"git 会不会管这个文件"）。⚠️ 但真正把这四种情况分开的是下面那道 **tracked 过滤**——
    本函数里 `--no-index` 其实是冗余的（已跟踪的文件随后就被滤掉了），别照抄它当理由；
    它真正不可省的地方在 `test_the_paths_that_were_eaten_have_no_ignoring_rule_left`：
    那里探的**一半是已跟踪的受害者**，不带 `--no-index` 时 git 会直接跳过它们 ⇒ 封条悄悄少掉三个探针
    （与 v3.4 锁文件那条变异 n04 同形：不是全空，是**空了一半而没人看得出**）。

    ⚠️ 只报**被忽略且未被跟踪**的文件，两件事要分开：
    · 被忽略 + 没进库 + 住在源码根里 ⇒ 就是 `utils.ts` 那种"写了也交不上"的源码 ⇒ 本条管；
    · 被忽略 + **已经在库里** ⇒ 问题反过来了（那是不该提交的东西提交进去了）⇒ 那是
      `tracked_but_ignored_paths` 那一头的射程（v6.2 之前这里写着"归 L0-6 处置、已有
      `tests/test_model_key_leak.py` 钉着"——**那句是假的**：实测那个文件只查 `backend/.env`
      （它没被跟踪）与 `*model_config.json`（零命中），对本仓真实躺在 index 里的
      `backend/app/.secrets.toml` 一声不响。两个判据各自声明对方在管，而两边都没管）。
    """
    gaps: List[str] = []
    tracked = subprocess.run(
        ["git", "ls-files", "--", *source_roots],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    if tracked.returncode != 0:
        return [f"git ls-files 没跑起来：{tracked.stderr.strip()}"]
    tracked_paths = {line.strip() for line in tracked.stdout.splitlines() if line.strip()}

    for rel in source_roots:
        root = repo_root / rel
        if not root.is_dir():
            gaps.append(f"源码根不存在：{rel}（扫描面坏了，不是「没问题」）")
            continue
        files = [p for p in sorted(root.rglob("*")) if p.is_file()]
        if not files:
            gaps.append(f"源码根里一个文件都没有：{rel}（扫描面坏了）")
            continue
        probe = subprocess.run(
            ["git", "check-ignore", "--no-index", "--stdin"],
            cwd=repo_root,
            input="\n".join(str(p.relative_to(repo_root)) for p in files),
            capture_output=True,
            text=True,
        )
        if probe.returncode not in (0, 1):  # 1 = 没有任何命中，是正常的绿
            gaps.append(f"git check-ignore 在 {rel} 上没跑起来：{probe.stderr.strip()}")
            continue
        for line in probe.stdout.splitlines():
            path = line.strip()
            if not path or path in tracked_paths:
                continue
            parts = Path(path).parts
            name = Path(path).name
            ok = (
                Path(path).suffix in IGNORED_OK_SUFFIXES
                or name in IGNORED_OK_NAMES
                or any(d in IGNORED_OK_DIR_NAMES for d in parts)
                or is_credential_shaped(path)
            )
            if not ok:
                gaps.append(f"{path} 被 .gitignore 吃掉：别人 clone 出来就缺这个文件")
    return gaps


def tracked_but_ignored_paths(repo_root: Path) -> List[Tuple[str, str]]:
    """已被 git **跟踪**、却同时被某条忽略规则**正面命中**的文件 ⇒ `(路径, 命中它的规则)`。

    这条补的是两条既有判据之间那个**谁的射程都不覆盖**的洞（v6.2 实测）：

    · `ignored_source_gaps` 反过来只管"被忽略**且未被跟踪**"（那种是"写了也交不上"的源码），
      而它**刻意**放过已跟踪的那一半——docstring 里写着"那是误提交的凭据，归 L0-6"；
    · L0-6 那一头到今天也没把这一格钉成机器检查：`test_model_key_leak.py` 查的是
      `backend/.env`（没被跟踪）与 `*model_config.json`（零命中），**根本不看这份**。

    ⇒ 于是"规则说这是敏感文件、库里却躺着它"这件事，仓里有两个判据各自声明对方在管，
    而两边都没管。实测抓出来的两份都不是假想：
    `backend/app/.secrets.toml`（内含 `SECRET_KEY` 等，第一行自己写着"不应该提交到版本控制系统"，
    而 `app/` 里**没有任何代码读它**）与 `backend/build_backend.spec`（**打包链的输入**被
    `backend/.gitignore:18` 那条 `*.spec` 当成产物）。

    ⚠️ 两条口径少一条这条判据就是错的，而两条都是实测出来的：
    · **`--no-index`**：问的是"规则会不会命中"，不是"git 现在管不管它"——已跟踪的文件 git 本来就不管，
      不带这个旗标时它对 `.secrets.toml` 一声不响，判据会恒绿。
    · **判定只认 git 的权威输出，不认规则字符串**：`--verbose` 对被 `!` 反选回来的文件**也**输出一行，
      所以拿它当"命中清单"会把 `frontend-web/.env.production` 那种正当例外
      （`.gitignore:33` 写着 `!.env.production`，注释是"不含密钥，提交以支持生产构建"）念成违规。
      这里因此跑两次：不带 `--verbose` 的那次给出"**真被忽略**"的集合（唯一判据），
      带 `--verbose` 的那次只用来把规则串**念给人听**。
      曾经在这里读过的第三种写法（`-z --verbose` 下按"规则串 + 制表符 + 路径"切）是**假的**：
      实测 `-z` 下 git 是把四个字段各用一个 NUL 分开，解析形状完全不同——
      而全局忽略文件那条的来源路径在 Windows 上还会带盘符冒号，任何按冒号切的写法都会漂。

    ⚠️ **口径是 index，不是 HEAD，也不是历史**——这一条不许被读成"库里已经没有它"：
    `git rm --cached` 之后，`HEAD` 里那一份与 1199 个 commit 的全部历史**都还带着它**，
    本口不动历史（那是 L0-6 的"轮换口令 + 历史清理"两笔欠账，见 `launch-checklist.md` 同条）。
    与 G 组"锁文件要在 commit 里不只在索引里"那条**故意用不同口径**，理由也不同：
    那条问的是"别人 clone 下来能不能复现这棵树的依赖"（只有 commit 回答得了），
    这条问的是"**下一次** `git add` / commit / push 会不会再带走一份凭据"——那是索引的语义。
    把两条统一成一个口径，就会有一条变成假的：只看 HEAD 时，刚 `git add` 进来的凭据**看不见**；
    只看索引时，"已经 commit 过的那一份"又**显得已经处理完了**。
    """
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=str(repo_root), capture_output=True, text=True
    )
    if tracked.returncode != 0 or not tracked.stdout.strip():
        return []
    names = tracked.stdout

    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=str(repo_root), input=names, capture_output=True, text=True,
    )
    if ignored.returncode not in (0, 1):  # 1 = 没有任何命中，那是正常的绿
        return []
    hit_paths = {line.strip() for line in ignored.stdout.splitlines() if line.strip()}
    if not hit_paths:
        return []

    # 规则串只为"说出是哪一条"服务；读不出（比如这次调用崩了）不影响判定本身。
    rules: Dict[str, str] = {}
    verbose = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "--verbose"],
        cwd=str(repo_root), input=names, capture_output=True, text=True,
    )
    if verbose.returncode in (0, 1):
        for line in verbose.stdout.splitlines():
            rule, _, path = line.partition("\t")
            if path.strip() in hit_paths:
                rules[path.strip()] = rule

    return sorted((path, rules.get(path, "（规则串没读出来，但 git 判定它被忽略）"))
                  for path in hit_paths)


def tracked_ignore_gaps(repo_root: Path) -> List[str]:
    """把上面那份读数念成**人话**：每一条都点名"是哪个文件的哪一条规则"，因为修的人要改的是那条规则。

    为什么单独一层（而不是让 `main` 直接格式化）：判据要能拿临时仓测（`test_release_gate.py` V 组），
    而临时仓里没有任何真凭据——被测的必须是"路径 + 规则"这两格都在话里，不然测不出它有没有念错人。
    """
    return [
        f"{path} 已被跟踪，而 {rule} 说它该被忽略"
        for path, rule in tracked_but_ignored_paths(repo_root)
    ]


def uncommitted_changes(repo_root: Path) -> List[str]:
    """要打包的这棵树**必须已经提交**：返回工作区里未提交的东西（modified / staged / 未跟踪）。

    为什么单列一条，而不是让每条判据自己去查 `git ls-tree HEAD`：
    "在盘上 ≠ 在库里"这条律有两种口径，各在它该在的地方——
    · **测试**查"索引里有没有"（`git ls-files`）：它天天跑，若钉 HEAD，
      任何"新增一个组件 + 引用它的页面"的开发提交都会被这条红卡住（文件还没 commit）；
    · **打包**必须钉 HEAD：只有 commit 才回答"别人 clone 下来拿到什么"（v3.4 的锁文件教训）；
      而让 commit 之前必须过的那道门禁先验"工作区干净"，index 口径与 HEAD 口径当场重合，
      两条判据拼起来才是完整的：不会出现"`git add` 一下就绿，clone 出来却缺文件"。

    这同时钉住另一件更要紧的事：**产物对应哪个 commit**。今天没有任何地方把
    `git rev-parse HEAD` 写进构建信息（实测 `build-electron.sh` 里没有 status/rev-parse 字样），
    于是一个装了未提交改动的包，事后既说不清它是什么、也复现不出来。工作区干净是唯一可行的尺子。

    空列表 = 干净。忽略的文件不算（`git status` 本来就不显示它们）——
    它们由 `ignored_source_gaps` 那一头管：被忽略的源码是另一种病，两种病不共用一处红。
    """
    proc = subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo_root, capture_output=True, text=True
    )
    if proc.returncode != 0:
        return [f"git status 没跑起来：{proc.stderr.strip()}"]
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


#: 站内路由引用（v4.4）：`to=`、`href=`、`navigate("…")`、`location.href = "…"`、`push("…")`
#: 后面跟一个以 `/` 开头的字符串字面量。
#: ⚠️ 引号类里**必须有反引号**：JS 的模板串（`` navigate(`/auth/callback/${p}`) ``）是这一族里
#: 最常见的一种写法。第一版漏掉它时，"`/nope/${x}` 这种假路由前段"实测**判成绿**——
#: 判据看着还在，实际把最需要它的那一类整个放过去了。
_INTERNAL_LINK_RE = re.compile(
    r"""(?:\bto=|\bhref=|\bnavigate\(|\.push\(|location\.href\s*=\s*)"""
    r"""(['"`])(/[^'"`\n]*)\1"""
)

#: `path: "…"` 字面量（路由表用它，解析也用它）
_PATH_LITERAL_RE = re.compile(r"""\bpath:\s*(['"])([^'"]*)\1""")


def declared_routes(router_file: Path) -> List[str]:
    """从 `router/index.tsx` 的**嵌套结构**里算出完整的绝对路径清单。

    做法：从 `createBrowserRouter(` 起扫字符，遇 `{` 压一层、读到 `path: "…"` 就填进当前层、
    遇 `}` 弹层并把"父链各层的段"拼成这一条的绝对路径。
    为什么不在 Python 里用真解析器：那是 TypeScript + JSX，引一套 TS 解析等于再造一台构建工具
    （第二套真相，v3.8 的原话）。为什么这个扫描够用：路由文件里 `path:` 与它的 `{}` 都在同一行，
    而 `element: <X />` 不带花括号；真出现带 `{}` 的 JSX 时多算出来的条目等于它的父路径，
    去重之后不影响判据。

    ⚠️ 解析结果必须能自证（见 `web_route_link_gaps` 里的数量下限）：
    **路由表形状一改、解析器空转，而判据报"没问题"，是最贵的那种假。**
    """
    text = router_file.read_text(encoding="utf-8")
    start = text.find("createBrowserRouter(")
    if start < 0:
        return []

    routes: List[str] = []
    frames: List[str] = []          # 每一层对象已读到的 path 段（没读到 = ""）
    i = start
    while i < len(text):
        char = text[i]
        if char == "{":
            frames.append("")
        elif char == "}":
            if frames:
                segment = frames.pop()
                routes.append(_join_route(_join_chain(frames), segment))
        elif text.startswith("path:", i):
            match = _PATH_LITERAL_RE.match(text, i)
            if match and frames:
                frames[-1] = match.group(2)
                i = match.end()
                continue
        i += 1
    return sorted(set(routes))


def _join_chain(frames: List[str]) -> str:
    """把栈里各层的段依次拼起来（父链的绝对路径）。"""
    absolute = ""
    for segment in frames:
        absolute = _join_route(absolute, segment)
    return absolute


def _join_route(parent: str, segment: str) -> str:
    """把嵌套的一段拼到父路径上（`path: ""` 就是父路径本身，即 index 路由）。"""
    if not segment:
        return parent or "/"
    return "/" + f"{parent.strip('/')}/{segment.strip('/')}".strip("/")


def _route_matcher(pattern: str):
    """一条路由变成一个匹配器：按段比长度比内容，`:xxx` 那一段匹配任何东西。

    必须有动态段支持，否则 `/auth/callback/wechat` 这种"运行时才知道的那一段"
    会被判成断链——而它是真路由。
    """
    segments = [s for s in pattern.split("/") if s]

    def matches(target: str) -> bool:
        parts = [s for s in target.split("/") if s]
        if len(parts) != len(segments):
            return False
        return all(own.startswith(":") or own == other
                   for own, other in zip(segments, parts))

    return matches


def web_route_link_gaps(src_dir: Path, router_file: Path) -> List[str]:
    """页面上写出去的每一个**站内绝对路径**，都必须在路由表里真的有一条路由。

    起因（实测，v4.4）：`RegisterPage.tsx` 写着"注册即表示同意 用户协议 和 隐私政策"，
    而 `/terms`、`/privacy` 既没有页面也没有路由——一句对外承诺连着两个不存在的地址；
    `/contact` 同理有三处（其中一处是企业版唯一的"购买通路"）。这类链接是字符串，
    Vite 与 tsc 都不解析它的目标，所以**构建全绿而作者点下去是空白页**。

    与下载链接那条（`web_artifact_link_gaps`）的分工：那条管"指向文件的地址"（最后一段带扩展名），
    这条管"指向页面的地址"。带扩展名的在这里跳过——两个判据不许抢同一件事，
    否则同一个人会在两处看到同一个链接被报红、却拿到两种相反的修法。

    三条口径（前两条沿用下载链接那条的实测教训，第三条是这一条自己的判断）：
    · **整行注释不算链接**（讲历史的注释点不出去），行尾注释仍算：宁可假红不可假绿；
    · 外链（`http:`、`//cdn…`）不在射程内——它们不归这页的路由表管；
    · **模板串只验"静态那一截"**：`/auth/callback/${provider}` 这种是正当的动态段，
      要求整条可静态验会把它判成违规。所以这里要求的是"拼在最后面的那段之前，
      必须命中一条真路由"——落点存在即可。
      ⚠️ 这与产物那条判据（"拼出来的链接算没有产地"）**故意不一样**：
      安装包必须精确到文件名才有产地，页面只要那一段路径是真的就有落点。
      `to={某个变量}` 这类整个是表达式的地址今天还看不见，由 `LEGAL_ROUTES` 那条封条补一半。
    """
    routes = declared_routes(router_file)
    # 这里的下限只管"解析器空转"这一种假（0 条、或根路径都没认出来）。
    # **今天有多少条路由是仓库的事实，不是判据**：它钉在测试里（真仓 ≥ 15 且必须含 /privacy、/terms），
    # 因为把 18 写进门禁会让"合法地少一条路由"变成红，而那条红跟断链这件事没关系。
    if len(routes) < 3 or "/" not in routes:
        return [
            f"路由表解析出来的条数不对（{len(routes)} 条，且必须含根路径 /）："
            f"{router_file} 的形状变了，这条判据现在是空转，先修解析器再说"
        ]
    pages = sorted(src_dir.rglob("*.tsx")) + sorted(src_dir.rglob("*.ts"))
    if len(pages) < 20:
        return [f"扫描面不对：{src_dir} 下只找到 {len(pages)} 个源文件"]

    matchers = [_route_matcher(item) for item in routes]
    gaps: List[str] = []
    for page in pages:
        text = page.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), 1):
            if is_comment_line(line):
                continue
            for match in _INTERNAL_LINK_RE.finditer(line):
                link = match.group(2)
                if link.startswith("//"):
                    continue
                if "${" in link:
                    head = _strip_query(link.split("${", 1)[0])
                    if not any(route == head or route.startswith(head + "/") for route in routes):
                        gaps.append(
                            f"{page}:{lineno} 站内链接 {link} 拼出来的那一截前面没有真路由"
                            f"（静态部分 {head} 不在路由表里）"
                        )
                    continue
                target = _strip_query(link)
                last = target.rstrip("/").split("/")[-1]
                if "." in last:
                    continue  # 指向文件的地址由 web_artifact_link_gaps 管
                if not any(matcher(target) for matcher in matchers):
                    gaps.append(
                        f"{page}:{lineno} 站内链接 {link} 在路由表里没有对应路由"
                        "（作者点下去是空白页）"
                    )
    return gaps


def _strip_query(link: str) -> str:
    """剥掉 query 与 hash，并保证根路径 `/` 不会被 rstrip 成空串。"""
    base = link.split("?", 1)[0].split("#", 1)[0]
    return base.rstrip("/") or "/"


def web_artifact_link_gaps(src_dir: Path, public_dir: Path) -> List[str]:
    """官网源码里写给作者的**安装包链接与静态资产路径**，逐个要求在 `public/` 下有真文件。

    两类射程（`ARTIFACT_SUFFIXES` + `STATIC_ASSET_SUFFIXES`）在判据眼里是同一件事：
    页面上出现了一个站点绝对路径，而仓库里没有它的产地——安装包点下去是 404，
    图片渲染出来是一个破图（`AboutPage` 那四张 `/images/team/*.jpg` 就是这么躺着的）。

    为什么单独一条，而构建步骤抓不住它：这类链接是运行期赋给 `window.location.href` 的字符串，
    Vite 与 tsc 都不解析它的目标是否存在，所以**构建全绿而作者点下去是 404**。
    实测过的形状（v4.1 撤掉）：`DownloadPage.tsx` 把
    `/downloads/AINovelEditor-${VERSION}-arm64.dmg` 一类三个路径写死在按钮上，
    而 `frontend-web/public/` 这个目录根本不存在、整个版本库里 0 个 `.dmg/.exe/.zip`。

    三条判据：
    · **拼出来的链接一律算没有产地**（`${...}` 在字符串里，静态检查验不了它指向哪个文件；
      验不了就等于没有——这一格的前提是"链接要么真有文件，要么别放"）；
    · 静态链接必须在 `public_dir` 下真存在（Vite 把 `public/` 原样搬到站点根，路径同形）；
    · **整行注释里的路径不算链接**（判据管的是作者点得出去的东西；把讲历史的注释判成违规，
      等于逼注释改口，而那条判据本来要防的事一件也没少）。

    `/src/` 开头的跳过：那是 Vite 的源码路径，构建期就被处理掉，不是运行期点出去的地址。
    扫描面本身也要自证：找不到足够多的源文件就报——扫错地方时的"全绿"是最贵的那种假。
    """
    pages = sorted(src_dir.rglob("*.tsx")) + sorted(src_dir.rglob("*.ts"))
    if len(pages) < 20:
        return [f"扫描面不对：{src_dir} 下只找到 {len(pages)} 个源文件"]

    gaps: List[str] = []
    for page in pages:
        text = page.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), 1):
            if is_comment_line(line):
                continue
            for match in _ARTIFACT_LINK_RE.finditer(line):
                link = match.group(1)
                if link.startswith("/src/"):
                    continue
                if "${" in link:
                    gaps.append(
                        f"{page}:{lineno} 链接 {link} 是拼出来的 ⇒ 静态检查验不了它的产地"
                    )
                    continue
                if not (public_dir / link.lstrip("/")).is_file():
                    gaps.append(
                        f"{page}:{lineno} 链接 {link} 在 {public_dir} 下没有对应文件"
                        "（作者点下去是 404）"
                    )
    return gaps


# ═══════════════════════════════════════════════════════════
# 交付形状：安装包声明的平台 ↔ 将被装进包里的那份后端二进制
#
# 起点是作者一句「我没有 Windows 电脑，如果让你打 windows 安装文件你能打出来吗」。
# 清点出来的事实是：这不是 Electron 那一半的事。`frontend-electron/package.json` 的
# `extraResources` 把 `backend/dist/novelai-backend` 整个目录打进安装包，而那是
# **PyInstaller 的本机产物 —— 它不能交叉编译**；`electron/backend-manager.js`
# 的 `getBackendExecutable()` 在 `win32` 下找 `resources/backend/novelai-backend.exe`。
# ⇒ 在 mac 上产出的 `.exe` 装得上，后端永远起不动，而 electron-builder 的退出码是 0。
#
# 所以这条把那句口头的"打不出"变成机器检查：**平台不匹配就红**，而不是产出一个看起来
# 成功的安装包。与 P 组那条同族（"electron-builder 退出码 0 不等于 target 真落了文件"）。
# ═══════════════════════════════════════════════════════════

#: magic → 平台。**只认文件头四个字节，不认文件名也不认扩展名**：`novelai-backend.exe`
#: 可以被 `cp` 进 mac 的产物目录，而 `extraResources` 只按目录打包、不看里面是什么 ——
#: 名字与扩展名恰恰是"造错的人也会顺手改的那一格"。
_BINARY_MAGICS: Tuple[Tuple[bytes, str], ...] = (
    (b"MZ", "windows"),
    (b"\x7fELF", "linux"),
    (b"\xcf\xfa\xed\xfe", "macos"),   # Mach-O 64 位小头
    (b"\xfe\xed\xfa\xcf", "macos"),   # Mach-O 64 位大头
    (b"\xca\xfe\xba\xbe", "macos"),   # Mach-O fat —— 与 Java class 文件同 magic。
    (b"\xbe\xba\xfe\xca", "macos"),   # 这里判的是后端可执行文件，够格；别拿它去判任意文件。
)

#: `package.json` 的 `build` 那一段里的平台键 → 这套判据用的平台名。
_BUILD_KEY_TO_PLATFORM = {"mac": "macos", "win": "windows", "linux": "linux"}

#: 安装包扩展名 → 它对外声明的平台。**本仓的射程**：mac 的 target 只有 `zip`、win 的是
#: `nsis` + `portable`（两者都落 `.exe`），所以这里的 `zip → macos` 不是通用真理，
#: 是这份配置的读数；有人给 win 加 zip 目标时这张表要跟着改（改的依据仍是配置）。
#: `.blockmap` 是 electron-builder 的增量元数据，不是交付物，不在射程内。
_INSTALLER_SUFFIX_TO_PLATFORM = {
    ".exe": "windows",
    ".zip": "macos",
    ".dmg": "macos",
    ".AppImage": "linux",
    ".deb": "linux",
    ".snap": "linux",
}

#: `extraResources` 里那份后端可执行文件的两个可能名字（Windows 带 `.exe`，其余不带）。
_BACKEND_BINARY_NAMES = ("novelai-backend", "novelai-backend.exe")


def binary_platform(path: Path) -> Optional[str]:
    """这份文件是哪个平台的可执行文件？读不出来或不是已知格式 → None（**None 不是"随便"**）。

    只读四个字节：那是一份二十多兆的后端二进制，整份读进门禁每跑一次就多一次无谓 IO。
    """
    try:
        with path.open("rb") as handle:
            head = handle.read(4)
    except OSError:
        return None
    for magic, platform in _BINARY_MAGICS:
        if head.startswith(magic):
            return platform
    return None


def host_platform(system: Optional[str] = None) -> str:
    """跑这次构建的这台机器是哪个平台 —— 后端产物**只能**是这个平台。"""
    return {"darwin": "macos", "win32": "windows"}.get(system or sys.platform, "linux")


def electron_output_dir(package_json: Path = FRONTEND / "package.json") -> Path:
    """产物目录：产地是 `package.json` 的 `build.directories.output`（bash 那份读的也是它）。"""
    raw = str(json.loads(package_json.read_text(encoding="utf-8"))
              .get("build", {}).get("directories", {}).get("output", "")).strip()
    if not raw:
        raise ValueError(
            f"读不出 {package_json} 的 build.directories.output —— 产物目录没有产地，"
            "安装包射程无从谈起（这条宁可崩，不可静默地扫错目录）"
        )
    return Path(raw) if raw.startswith("/") else FRONTEND / raw


def declared_build_targets(package_json: Path = FRONTEND / "package.json") -> Dict[str, List[str]]:
    """配置声明了哪些平台的哪些 target：`{"macos": ["zip"], "windows": ["nsis", "portable"]}`。

    ⚠️ target 藏在 `build.<平台>.target` 那一格里，不是 `build.<平台>` 本身 —— 后者是一个
    **对象**（`{"category": ..., "target": [...], "icon": ...}`）。第一版在这里直接
    `list(build["mac"])`，读出来的是 `['category', 'target', 'icon']`：键名被当成打包目标，
    于是"这台机器产不出哪些平台"那句实话的来源是一堆垃圾。读配置的人也要被配置反咬一次，
    所以这条的形状由 `test_release_gate.py` 的 U 组钉着。
    electron-builder 还允许 `[{"target": "dmg", "arch": [...]}]` 这种写法，一并接住。
    """
    build = json.loads(package_json.read_text(encoding="utf-8")).get("build", {})
    out: Dict[str, List[str]] = {}
    for key, platform in _BUILD_KEY_TO_PLATFORM.items():
        section = build.get(key)
        if not section:
            continue
        raw = section.get("target") if isinstance(section, dict) else section
        if isinstance(raw, str):
            raw = [raw]
        if raw is None:
            continue
        targets: List[str] = []
        for item in raw:
            if isinstance(item, str):
                targets.append(item)
            elif isinstance(item, dict) and isinstance(item.get("target"), str):
                targets.append(item["target"])
            else:
                raise ValueError(
                    f"{package_json} 的 build.{key}.target 里出现读不懂的形状：{item!r} —— "
                    "宁可崩，不可把键名当目标念给作者"
                )
        if targets:
            out[platform] = targets
    return out


def targets_this_host_cannot_build(host: str, declared: Dict[str, List[str]]) -> List[str]:
    """这台机器产不出**可用**安装包的平台（注意：不是"electron-builder 不认这个 target"）。

    差的只有后端那一半：`extraResources` 打的是 PyInstaller 的本机产物，而它不能交叉编译。
    """
    return sorted(platform for platform in declared if platform != host)


def delivery_platform_gaps(backend_dist: Path, out_dir: Path, host: str) -> List[str]:
    """盘上的安装包与将被打进包里的后端二进制，两边的平台必须自洽。三个方向各一条：

    · **越界的安装包**：盘上躺着一个 `.exe`，而后端不是 Windows 二进制 ⇒ 这个包装得上、
      后端起不动。这就是"在 mac 上顺手打个 Windows 包"的落点，而它**不会**在任何
      electron-builder 的退出码里喊；
    · **跨机器的后端**：后端二进制的平台 ≠ 这台机器 ⇒ PyInstaller 产不出跨平台产物，
      这份只能是拷来的或另一台机器留下的残留，而下一个人会把它当本次产物；
    · **包里没有后端**：盘上有安装包而后端目录里一个可执行文件都没有 ⇒ 交付是空壳。

    ⚠️ 后端还没打（`backend/dist` 空）**不算 gap**，也不算通过：门禁跑在
    `scripts/build-electron.sh` 的第一步，PyInstaller 还没动手，此时目录为空是正常形状。
    这一格不许被读成"验过了"——它只说"这台机器现在没有后端产物可判"，
    真产物由 `build_backend.sh` 与 `build-electron.sh` 各自的"本次产出"判定兜。
    """
    installers = sorted(
        ((platform, str(path))
         for suffix, platform in _INSTALLER_SUFFIX_TO_PLATFORM.items()
         for path in out_dir.glob(f"*{suffix}")),
        key=lambda item: item[1],
    ) if out_dir.is_dir() else []
    binaries = [
        path for name in _BACKEND_BINARY_NAMES
        if (path := backend_dist / name).is_file()
    ] if backend_dist.is_dir() else []

    if not binaries:
        if installers:
            return [
                f"{out_dir} 里有 {len(installers)} 个安装包，而后端目录 {backend_dist} 里"
                "一个可执行文件都没有 ⇒ 这些包里的后端是空的（作者装上后打不开作品）"
            ]
        return []

    platforms = {path: binary_platform(path) for path in binaries}
    gaps: List[str] = []
    for path, platform in platforms.items():
        if platform is None:
            gaps.append(
                f"{path} 读不出平台（文件头不是 MZ / ELF / Mach-O 任何一种）⇒ "
                "不敢当成任何平台的后端，请重打而不是留着"
            )
            continue
        if platform != host:
            gaps.append(
                f"{path.name} 是 {platform} 的二进制，而跑这次构建的机器是 {host} ⇒ "
                "PyInstaller 不能交叉编译，这份不是本机产的（拷来的或残留）。"
                "`extraResources` 按目录打包，不看里面是谁，会把它原样装进包里"
            )

    # 一个安装包能不能用，只看一件事实：**它要的那个平台的后端，在不在要被打进包里的那份目录里**。
    # （`extraResources` 打的是整个目录，运行时按 `process.platform` 挑文件名 —— 目录里没有
    #  对应平台的二进制，装上去就是"应用开着、后端起不动"。）
    present = {platform for platform in platforms.values() if platform}
    for platform, installer in installers:
        if platform in present:
            continue
        gaps.append(
            f"{Path(installer).name} 对外声明的是 {platform} 交付物，而后端目录里读得出的"
            f"平台只有 {sorted(present) or '（一个都没有）'} ⇒ 装得上、后端永远起不动"
            "（`backend-manager.js::getBackendExecutable` 在 win32 下找 "
            "`resources/backend/novelai-backend.exe`）。后端不能交叉编译：这条交付要一台 "
            f"{platform} 的机器或 CI 来产出，不是在这里加一个 --win"
        )
    return gaps


#: `$name` 后面紧跟一个非 ASCII 字符时，bash 会把那个字符**吃进变量名**（实测：`echo "$x（a）"`
#: 找的是名为 `x（a` 的变量）。打包脚本没有开 `set -u`，于是症状不是崩，是**那一格静默念出空白**
#: ——而本仓的脚本注释、报告、面向作者的输出全是中文，这个坑几乎是必踩的。
#: 修法只有一个：`${name}`。
#: ⚠️ 判据就是下面这一个正则，别把它"改好"成"先抓所有 `$name` 再看后面"：
#: 那种写法会把 `${name}（` 也判成违规（实测错过一次），而 `${}` 恰恰是唯一正确写法。
#: 两个捕获组：`$name` 与被吃掉的那个字符——**出路要念的是前者**，
#: 把整段匹配当变量名报（第一版就这么错）会念出 `${x（}` 这种根本不该存在的"修法"。
_SHELL_SWALLOW_RE = re.compile(r"(\$[A-Za-z_][A-Za-z0-9_]*)([^\x00-\x7F])")


def shell_variable_swallow_gaps(repo_root: Path) -> List[str]:
    """**将要交付的那批** `*.sh` 里，有没有 `$name` 紧跟非 ASCII 字符。

    清单是 `git ls-files --cached --others --exclude-standard`，不是 `--cached` 单独的：
    只看 index 会漏掉"新写的、还没来得及 add 的那个脚本"——本口就是现眼例子，
    `mirror_to_github.sh` 自己带着这个 bug 跑了两轮，判据一声不响，因为它当时只扫已跟踪的文件。
    而这恰好也是镜像与打包实际交出去的内容（与 `scripts/mirror_to_github.sh` 同一份清单、同一个产地）。
    被 `.gitignore` 挡住的仍然不在射程里：那些东西交不出去，也就伤不到别人。

    `.github/workflows/*.yml` 也在射程里：那里的 `run: |` 跑的是真 bash（`shell: bash` 写在步骤上），
    同一个坑一字不差地照用；`${{ }}` 那种 GitHub 表达式不会被这个正则命中（`$` 后面是 `{`）。
    """
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
         "--", "*.sh", ".github/workflows"],
        cwd=str(repo_root), capture_output=True,
    )
    if listed.returncode != 0:
        return [f"git ls-files 没跑起来：{listed.stderr.decode(errors='replace').strip()}"]
    gaps: List[str] = []
    candidates = sorted(n.decode() for n in listed.stdout.split(b"\0") if n.strip())
    rels = [r for r in candidates
            if r.endswith(".sh") or (r.startswith(".github/workflows/")
                                     and r.endswith((".yml", ".yaml")))]
    # 空清单**不算通过**：扫描面自己坏了（改名、挪目录、pathspec 打错）不能念成"没有问题"。
    if not rels:
        return ["扫描面里一个 `.sh` 也没有、一个 workflow 也没有——这不是干净，这是判据看不见东西了"]
    for rel in rels:
        path = repo_root / rel
        if not path.is_file():
            gaps.append(f"{rel}: 在 index 里却不在盘上（扫描面与库不一致，先修这个）")
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue          # 注释里的 `$x（` 不会被 bash 念出来
            for swallowed, eaten in _SHELL_SWALLOW_RE.findall(line):
                gaps.append(
                    f"{rel}:{lineno}: `{swallowed}{eaten}` 里 bash 把 `{eaten}` 吃进了变量名 ⇒ "
                    f"这一格找的是名为 `{swallowed[1:]}{eaten}` 的变量，静默念出空值"
                    f"（脚本没开 set -u，所以不报错）。改成 `${{{swallowed[1:]}}}`"
                )
    return gaps


#: Windows 交付的正确形状只有一种（v6.2，照 HGhub）：**在一台真 Windows 机器上原生产出**。
#: 这条判据不判"有没有 workflow"——那属"没人走的通路等于没有那条通路"那一族；
#: 它判的是三种"看起来照样能出包"的假路，每一种都在 v6.1 那条封条的射程里（假成功比打不出贵）。
#: ⚠️ `--win` 单独列出来处理：它既可能是假路（在 mac 上请求），也是"这个 job 要交 Windows 包"的
#: 唯一另一个信号（`runs-on` 里带不带 `windows` 之外）。
_FAKE_WINDOWS_PATHS = ("--win", "wine", "mono", "xwin")


def windows_workflow_gaps(repo_root: Path) -> List[str]:
    """`.github/workflows/*.yml` 里凡是要交 Windows 包的那一步，形状必须自洽。

    不写 YAML 解析器：这里只需要三件事——这一步跑在哪台机器上、它的命令里有没有假路标记、
    它有没有走**本机同一条**打包命令。
    切法：**在每个 `runs-on:` 处切一刀**，那一刀之后到下一刀之前的所有行都算这台机器的。
    ⚠️ 第一版在这里用"`^[\\w-]+:$` 就是一段"切，被真实 yml 当场打死：`jobs:` / `steps:` / `windows:`
    这些**中间键**也是"以冒号结尾的一行"，于是每个 job 的头部被切成一个空块，报出"这一步没走
    build-electron.sh"——一个不存在的 job。按 `runs-on:` 切才是"一个 job 一台机器"的形状。
    代价：一个 job 里写多个 `runs-on:`（矩阵 include 之类）会被切成多段而**各自判**，
    那是偏严的方向（多报不静默）；没有 `runs-on:` 的 job **不在射程里**（宁可少判，不可猜机器）。
    """
    wf_dir = repo_root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    gaps: List[str] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        runner: Optional[str] = None
        segments: List[Tuple[str, List[str]]] = []
        for line in yml.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("runs-on:"):
                runner = stripped.split(":", 1)[1].strip().strip("\"'")
                segments.append((runner, []))
                continue
            if runner is not None:
                segments[-1][1].append(line)

        for runner, block in segments:
            # 注释行不进判据：本仓的 yml **必须**能在文件头解释"为什么不用 wine、不加 --win"，
            # 把说明文字也当命令扫，判据就会红在它自己写的道理上——那种红的下场是被人删掉那句道理。
            body = "\n".join(ln for ln in block if not ln.strip().startswith("#"))
            wants_windows = "--win" in body or "windows" in runner
            if not wants_windows:
                continue
            borrowed = [m for m in _FAKE_WINDOWS_PATHS if m != "--win" and m in body]
            if "windows" in runner and borrowed:
                gaps.append(
                    f"{yml.name}（runner={runner}）：出现了 {borrowed[0]} —— wine/mono 救不了"
                    "后端那一半：`backend/dist` 里那份是 PyInstaller 为**当前这台机器**产的，"
                    "而它不能交叉编译。Windows 交付只有一条正路：在那台机器上原生产"
                )
            if "windows" not in runner and "--win" in body:
                gaps.append(
                    f"{yml.name}（runner={runner}）：在非 Windows 机器上请求 `--win` ⇒ "
                    "electron-builder 退出码 0 也会产出一个「装得上、后端永远起不动」的包"
                    "（v6.1 那条封条拦的就是这个形状）"
                )
            if "windows" in runner and "build-electron.sh" not in body:
                gaps.append(
                    f"{yml.name}：这一步没走 `scripts/build-electron.sh` ⇒ yml 里另拼一套打包命令"
                    "就是两个家：CI 绿而本机打不出（或反过来），而下一个人只相信自己跑过的那一条；"
                    "而且绕开那条脚本就等于绕开发布门禁"
                )
    return gaps


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="发布门禁（打包必经）")
    parser.add_argument("--lint-only", action="store_true", help="只比 lint 台账，不跑测试套件")
    parser.add_argument("--update", action="store_true", help="把当前 lint 计数写回台账（只许变少）")
    args = parser.parse_args(argv)

    # 第一件事不是检查，是**能不能开始检查**：`_pick_python()` 现在只点名不退回，
    # 所以 venv 不在时后面那次 `_run` 会直接抛 FileNotFoundError（崩，报的是 Python 的栈，不是人话）。
    # 这一格红在 v6.2 之前是**静默**的（退回系统解释器照样跑完、照样绿），而它对着的是作者那条规矩。
    if not venv_python().exists():
        print(
            f"❌ 没有这个虚拟环境：{venv_python()}\n"
            "   本仓的规矩是 Python 只从 `backend/.venv` 起（不是「沿用当前解释器」）——"
            "先在 backend/ 跑 `uv sync` 再打包。\n"
            f"   这台机器是 {host_platform()}，venv 的落点按它算；若你觉得「路径明明是对的」，"
            "别在调用处补一条 `.exists()` 退回，改的是 `venv_python()` 那一格。"
        )
        return 1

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

    # ↓ 以下只在"要发布"这条路上跑（`--lint-only` / `--update` 是两种调台账的开发动作，
    #   它们天然发生在工作区还没提交的时候，拿这条去拦等于逼人把台账改动先 commit 再调台账）。
    dirty = uncommitted_changes(ROOT)
    if dirty:
        print("❌ 工作区不干净：现在打包出来的东西不对应任何一次 commit，事后复现不出来。")
        for line in dirty[:30]:
            print("   " + line)
        if len(dirty) > 30:
            print(f"   …另有 {len(dirty) - 30} 条")
        print("   commit 掉它们（或明确地 stash 掉），再打包。门禁不替你决定留不留这些改动。")
        return 1
    print("✅ 工作区干净（要打包的这棵树对应一次真实的 commit）")

    host = host_platform()
    platform_gaps = delivery_platform_gaps(
        BACKEND / "dist" / "novelai-backend", electron_output_dir(), host
    )
    if platform_gaps:
        print("❌ 交付形状不自洽（盘上的安装包与将被打进包里的后端二进制不是同一个平台）：")
        for line in platform_gaps:
            print("   " + line)
        print(
            "   后端那一半不能交叉编译（PyInstaller 按当前机器产当前机器的二进制）——\n"
            "   要这条交付，得有一台该平台的机器或 CI；不是在这台机器上加一个 --win，"
            "也不是把别处拷来的产物放进 backend/dist。"
        )
        return 1
    print(f"✅ 交付平台对账（这台机器是 {host}，盘上的安装包没有越出它能产出的平台）")
    blocked = targets_this_host_cannot_build(host, declared_build_targets())
    if blocked:
        print(
            f"⚠️ 配置里声明着这些平台的安装包目标：{'、'.join(blocked)} —— "
            f"而这台机器（{host}）产不出它们的**可用**版本（后端不能交叉编译）。"
            "本条不红，因为默认构建不请求它们；红的是「不知情的情况下产出一个装得上、"
            "后端起不动的包」。要真交付那一族，先决定：找一台该平台的机器 / 上 CI / "
            "还是把这条声明从交付面撤掉。"
        )

    gaps = web_artifact_link_gaps(FRONTEND_WEB / "src", FRONTEND_WEB / "public")
    if gaps:
        print("❌ 官网写给作者的下载链接或静态资产没有产地（点下去是 404、看起来是破图）：")
        for gap in gaps:
            print("   " + gap)
        print("   要么把文件真放到 frontend-web/public/ 对应路径下，要么别放这个引用。")
        return 1
    print("✅ 官网链接与静态资产对账（安装包链接与页面引用的图片都真有产地）")

    broken_links = web_route_link_gaps(
        FRONTEND_WEB / "src", FRONTEND_WEB / "src" / "router" / "index.tsx"
    )
    if broken_links:
        print("❌ 官网写出去的站内地址在路由表里没有对应路由（点下去是空白页）：")
        for line in broken_links:
            print("   " + line)
        print("   要么补上那条路由与页面，要么把这个入口撤掉——不许留一个点了没反应的入口。")
        return 1
    print("✅ 站内链接对账（页面上每个站内地址都有一条真路由）")

    eaten = ignored_source_gaps(ROOT)
    if eaten:
        print("❌ 源码根里有文件被 .gitignore 吃掉（别人 clone 出来就缺它）：")
        for line in eaten:
            print("   " + line)
        print("   修的是 .gitignore（把命中源码的那条锚到仓根或删掉），不是把文件挪走。")
        return 1
    print("✅ 源码没被 .gitignore 吃掉（backend/app、两个前端 src、scripts 全扫一遍）")

    # 与上一条是同一枚硬币的两面：那条管"规则挡住了本该提交的源码"，这条管"规则说该挡的东西
    # 已经躺在库里"。两条各查一半、口径相反（这条**只**看已跟踪的），合起来才覆盖整件事。
    contradictions = tracked_ignore_gaps(ROOT)
    if contradictions:
        print("❌ 这些文件已被 git 跟踪，而 .gitignore 的规则说它们不该进库（规则与库互相打脸）：")
        for line in contradictions:
            print("   " + line)
        print(
            "   这一步红在打包之前，不只在打包之前：把仓推给任何一个远端之前，"
            "这里念出来的每一份凭据都跟着上去，而私有仓不等于加密——任何有读权限的人都拿得到。\n"
            "   两种病各自修法不同，别修错那一个：是凭据 ⇒ `git rm --cached <路径>`（文件留在盘上，"
            "只是从此不再被跟踪）；是构建输入 ⇒ 修那条规则（锚定或反选 `!`，"
            "现成的正确形状见 frontend-web/.gitignore:33），不是把文件挪走。"
        )
        return 1
    print("✅ 没有「规则说该挡、库里却躺着」的文件（拿 git 自己的判定核对整份 index）")

    # 第十三步：交付通路自己的形状（v6.2，为 Windows 那一口）。两件事同一枚硬币：
    # 交给**另一台机器**去做打包时，"哪台机器、走哪条命令、念不念得出路径"都必须自洽。
    channel_gaps = shell_variable_swallow_gaps(ROOT) + windows_workflow_gaps(ROOT)
    if channel_gaps:
        print("❌ 交付通路形状不自洽（打包脚本与 CI 的读数对不上）：")
        for line in channel_gaps:
            print("   " + line)
        print("   这一格红的时候，后面那些绿只说明**这台机器**上没事；"
              "Windows 那一口要的恰恰是另一台机器上的读数。")
        return 1
    print("✅ 交付通路形状自洽（*.sh 的变量插值读得出值；Windows 那一步落在真 Windows 机器上"
          "且走同一条打包命令）")

    failed = False
    for name, code, tail in gate_test_suites():
        mark = "✅" if code == 0 else "❌"
        print(f"{mark} {name}（退出码 {code}）{'' if code == 0 else '：' + tail}")
        failed = failed or code != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
