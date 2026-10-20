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
from typing import Dict, List, Tuple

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
        ("依赖锁与声明同步（uv lock --check）", ["uv", "lock", "--check"], BACKEND),
        ("后端测试全套", [_pick_python(), "-m", "pytest", "-q", "-p", "no:randomly"], BACKEND),
        # 跑的是**打包脚本将要跑的那条命令**，不是它的一个子集。
        # 实测教训（2026-10-16）：这里原先是 `npx tsc --noEmit`，而 `build-electron.sh` 跑的是
        # `pnpm run build`——那条因为 pnpm-workspace.yaml 缺 `packages` 直接挂掉，而门禁五步全绿。
        # `pnpm run build` 是 `tsc && vite build`，类型检查一分不少，还顺手把"产物造得出来"覆盖了。
        ("前端产物构建（打包脚本用的同一条）", ["pnpm", "run", "build"], FRONTEND),
        # 同一条律的第二次兑现，对象是**官网**（对外门面）：这一步之前完全没有，
        # 于是 23 个模块 import 一个不存在的 `@/lib/utils`、`tsc -b` 退出码 1、
        # `frontend-web/Dockerfile:21` 那条 `pnpm run build` 在镜像里必挂，而门禁五步全绿。
        # 这里跑的就是 Dockerfile 里那一条，不是它的子集。
        ("官网产物构建（Dockerfile 里跑的同一条）", ["pnpm", "run", "build"], FRONTEND_WEB),
        ("前端纯函数测试", ["npm", "run", "test:lib"], FRONTEND),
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
    · 被忽略 + **已经在库里** ⇒ 问题反过来了（那是不该提交的东西提交进去了，比如
      `backend/app/.secrets.toml` 与 `.env.py` 里躺着的历史凭据）⇒ 那是 L0-6 的射程，
      已有 `tests/test_model_key_leak.py` 钉着，不该由这条判据冒充（同一处红两种病，
      下一个人会去修错的那一个）。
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
            )
            if not ok:
                gaps.append(f"{path} 被 .gitignore 吃掉：别人 clone 出来就缺这个文件")
    return gaps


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
            if line.lstrip().startswith(_COMMENT_LINE_PREFIXES):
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

    gaps = web_artifact_link_gaps(FRONTEND_WEB / "src", FRONTEND_WEB / "public")
    if gaps:
        print("❌ 官网写给作者的下载链接或静态资产没有产地（点下去是 404、看起来是破图）：")
        for gap in gaps:
            print("   " + gap)
        print("   要么把文件真放到 frontend-web/public/ 对应路径下，要么别放这个引用。")
        return 1
    print("✅ 官网链接与静态资产对账（安装包链接与页面引用的图片都真有产地）")

    eaten = ignored_source_gaps(ROOT)
    if eaten:
        print("❌ 源码根里有文件被 .gitignore 吃掉（别人 clone 出来就缺它）：")
        for line in eaten:
            print("   " + line)
        print("   修的是 .gitignore（把命中源码的那条锚到仓根或删掉），不是把文件挪走。")
        return 1
    print("✅ 源码没被 .gitignore 吃掉（backend/app、两个前端 src、scripts 全扫一遍）")

    failed = False
    for name, code, tail in gate_test_suites():
        mark = "✅" if code == 0 else "❌"
        print(f"{mark} {name}（退出码 {code}）{'' if code == 0 else '：' + tail}")
        failed = failed or code != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
