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
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend-electron"


def web_root_for(repo_root: Path) -> Path:
    """官网源码树的根。2026-12-14 起本仓**不再跟踪** `frontend-web/`（`/frontend-web/` 已忽略），
    官网住在自己的仓里；要把下面那两格官网判据跑起来，用 `NOVELAI_WEB_ROOT` 指到那份 checkout。
    不设时仍先找仓内那份 —— 判据没有第二条产地。

    ⚠️ 必须每次从 `repo_root` 现算，不许在模块级缓存一个常量：夹具把 `gate.ROOT` 指到临时树时，
    那个常量还指着真仓——官网扫描就会拿真仓的文件去对临时树的结论
    （2026-12-14 实测：`test_main_refuses_a_tracked_credential_file` 红在这里）。
    """
    return Path(os.environ.get("NOVELAI_WEB_ROOT") or (repo_root / "frontend-web"))


def web_tree_is_authoritative(repo_root: Optional[Path] = None) -> bool:
    """官网源码树是否**由本仓或多仓 checkout 明确提供**。

    只看目录在不在不够：2026-12-14 官网摘出索引之后，盘上还留着一小撮"别再引用它"的残留
    文件（实测 9 个）——半棵树跑扫描只会得到「扫描面不对」的红，而那句话会把一次有意的搬迁
    报成一次坏掉的门禁。判据：`NOVELAI_WEB_ROOT` 指了就算（那是官网仓自己的树）；
    否则要求这棵树**在这一次要判的那个仓的索引里**（`git ls-files` 非空）。
    """
    root = ROOT if repo_root is None else repo_root
    web = web_root_for(root)
    if not (web / "src").is_dir():
        return False
    if os.environ.get("NOVELAI_WEB_ROOT"):
        return True
    tracked = _capture(["git", "ls-files", "--", "frontend-web/src"], cwd=root)
    return tracked.returncode == 0 and bool(tracked.stdout.strip())
BASELINE_PATH = Path(__file__).resolve().parent / "lint_baseline.json"

#: 台账里的键形状：`"<文件相对路径>|<规则码>" -> 条数`。
#: 相对路径而不是绝对路径：台账要进版本库，任何含用户名的绝对路径都会让它不可复现。
Key = str
Counts = Dict[Key, int]
Item = Tuple[Key, int]  # (台账键, 当前条数)


def repo_relative(absolute_path: str, *, root: Path = ROOT,
                  path_cls: Any = Path) -> str:
    """把工具输出的绝对路径折成仓内相对路径，并且**永远用 `/`**。

    折不动（真在仓外，比如 node_modules 里的产物）就保留原样并加一个前缀标记：
    宁可让台账里出现一条显眼的怪键，也不要静默地把 `..` 拼出一个跨越仓库边界的相对路径——
    那种键每台机器不一样，台账当天就失去可比性。
    ⚠️ `as_posix()` 不是美化，是这一格的存在理由（第四次真跑，Windows runner，2026-11-16）：
    `str(Windows 的 Path)` 出来的是 `frontend-electron\\src\\api\\client.ts`，而台账是在 mac 上
    写成 `frontend-electron/src/api/client.ts` 的 ⇒ 64 条键**一条都对不上**，棘轮把它们全读成
    "台账 0 → 现在 N（新增）"，于是念出来的红话是"lint 台账被突破"，而真实的病是**分隔符**。
    键是台账唯一的身份：身份必须与"这次在哪台机器上数"无关（`Key` 那行的注释说的就是这件事）。
    同一个道理还管着另一头：`OUTSIDE_REPO/...` 那一条也必须走 `as_posix()`，
    否则它照样是一台机器一个样。

    `root` / `path_cls` 不是给生产用的开关，是让**另一台机器的形状能被搬进来判一次**：
    这台 mac 上 `str(PurePath)` 永远不会产生反斜杠 ⇒ 光在本机跑这段代码，改回 `str(...)`
    也不会红（与 `venv_python(system=...)`、`tool_command(system=...)` 同一条办法，
    见 `test_a_ledger_key_is_the_same_string_on_either_machine`）。
    纯路径类（`PureWindowsPath`）没有 `resolve()`，也不需要：它没有文件系统语义，
    也就没有 symlink 要折。
    """
    p = path_cls(absolute_path)
    if hasattr(p, "resolve"):
        p = p.resolve()             # 折 symlink：工具输出的绝对路径可能走的是别名那一条
    try:
        return p.relative_to(root).as_posix()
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


#: 给子进程的 stdio 编码。只钉这一件，**故意不开** PEP 540 的 UTF-8 模式（`PYTHONUTF8=1`）。
#:
#: 为什么不是 `PYTHONUTF8`：那个开关会连 `locale.getpreferredencoding()` 与文件系统的默认编码
#: 一起改掉，于是"**读文件不写 encoding**"这一族在 runner 上的症状被顺手抹掉 ——
#: 第七次真跑里 `tests/test_conflict_delete.py` 那三条
#: `UnicodeDecodeError: 'charmap' codec can't decode byt…` 就是这么来的，
#: 而它们要的修法是在**那一行**补上 `encoding="utf-8"`（判据见 `text_io_without_encoding_gaps`）。
#: 门禁的职责是把读数念清楚，不是把读数变得看不见 ⇒ 只改 stdio 这一半。
#: 封条：`test_the_gate_hands_its_children_a_utf8_stdio_without_switching_utf8_mode`。
_CHILD_ENV = {"PYTHONIOENCODING": "utf-8"}


def _capture(cmd: List[str], *, cwd: Path, input: Optional[str] = None) -> subprocess.CompletedProcess:
    """跑一个外部工具，把它的输出**按 UTF-8** 读回来（本文件唯一的 subprocess 出口）。

    产地是 Windows runner 那次真跑（2026-11-16，`Run bash scripts/build-electron.sh`）念回来的两段：

        Exception in thread Thread-3 (_readerthread): ...
          File "C:\\hostedtoolcache\\windows\\Python\\3.12.10\\x64\\Lib\\encodings\\cp1252.py", line 23, in decode
        UnicodeDecodeError: 'charmap' codec can't decode byte 0x81 in position 3252
        ...
          File "...release_gate.py", line 194, in current_lint_counts
            if not out2.strip():
        AttributeError: 'NoneType' object has no attribute 'strip'

    两件事是**同一个病**的两段：`text=True` 不写 `encoding=` 时，Python 用**这台机器的默认编码**
    去解子进程的输出。mac 上那个默认恒是 UTF-8 ⇒ 本机永远看不见这个形状；Windows runner 上是
    cp1252 ⇒ ruff / eslint 把源码那一行原样印进 JSON（本仓的源码里满是中文），读线程当场炸，
    炸完 `proc.stdout` 是 **None**，于是下一行 `.strip()` 又崩一次。
    ⇒ **该说话的那个工具死了，说的话是一句 Python 栈**，而它本来要念的病灶（哪一条 lint、
    哪一次构建）一个字都没出来。这不是"报错"，这是报错报错了。

    两条选择都有代价，取的是"读数不许丢"：
    · `errors="replace"`：坏字节念成 U+FFFD，而不是在"读别人的输出"这一步崩。
      JSON 真因此解析不了，会走到下面"工具没跑起来"那条**有人话**的红，而不是栈。
    · 读出 `None` 时**当场崩并说人话**（`_need_text`）：不许把"没接上"当成"空输出"往下走——
      那正是这次事故里第二条 traceback 干的事（把 None 当一个空串用）。
    · 工具**在这台机器上不存在**时不抛栈，改成 rc=127 + 一句点名到人话：
      第五次真跑（Windows runner）就是死在这里 ——`FileNotFoundError: [WinError 2]` 从这一行
      一路抛穿 `main`，念回来的只有一句 traceback 加一个行号，而"**是哪一条命令**找不到"
      这件事没有任何读数（`gate_test_suites` 那几条命令里到底哪一条红了，只能靠这一格自己说）。

    ⚠️ 第七次真跑补的是**另一头**：读这半边修好了，写那半边还在机器手里。那次念回来的
    二十几组红话长这样 —— `AssertionError: \\u683c\\u540d\\u51fa\\u73b0\\u4e86…`，
    全是反斜杠 u 转义。子进程（pytest）往它自己的 stdout 写中文时用的是**它那台机器的**
    默认编码，于是每一句中文读数都被折成六个 ASCII 字符：不丢命，但**丢可读性**
    （一串转义把 1600 字的点名窗口吃掉六倍，红话捞不全）。⇒ 子进程的 stdio 由 `_CHILD_ENV` 钉死。
    ⚠️ 第九次真跑补的是**第三条**：`input=` 这条通路（把路径清单喂给 `git check-ignore --stdin`）。
    `text=True` 时 Python 把 stdin 包成 `TextIOWrapper(newline=None)`，而 `newline=None` 的语义是
    "**写的时候把 `\\n` 换成这台机器的行尾**"——mac 上 `os.linesep` 就是 `\\n`，所以本机照不出来；
    Windows 上那句喂进去的是 `backend/app/.secrets.toml\\r`，git 拿它当一个**带 CR 的文件名**去比规则 ⇒
    一条都不命中 ⇒ 判据读成"没有文件被规则命中"。⇒ 现在**自己编码成 bytes 再交**：
    交出去的就是那串字节，`\\n` 就是 `\\n`，与跑在哪台无关（`_capture` 的调用方全都不知道
    子进程会拿到几个字节，这本身就是不该有的状态）。
    """
    try:
        proc = subprocess.run(cmd, cwd=str(cwd),
                              input=None if input is None else input.encode("utf-8"),
                              capture_output=True, env={**os.environ, **_CHILD_ENV})
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            cmd, 127, "",
            f"命令在这台机器上不存在：`{cmd[0]}`（cwd=`{cwd}`）—— CreateProcess 报 WinError 2。"
            "这是**这台机器**的读数，不是代码的：要么那个工具没装（CI 少一步安装），"
            "要么它的名字按这台机器的形状写错了（Windows 上 `npm`/`npx` 是 `.cmd` 垫片而 `uv` 是 "
            "`uv.exe`，正路是让 `tool_command()` 去问 PATH/PATHEXT，不许在这里猜扩展名）。"
            "上面那几行 ✅ 与这条红在同一次运行里：别把它读成代码坏了。",
        )
    proc.stdout = _need_text(proc.stdout, cmd)
    proc.stderr = _need_text(proc.stderr, cmd)
    return proc


def _need_text(value: Any, cmd: List[str]) -> str:
    """捕获没接上时**不许**静默成空串（空输出与"根本没读到"是两种病，混起来第二种就消失了）。

    第九次起这里是 bytes：`_capture` 不再让 Python 顺手挑编码（读那半边）与行尾（写那半边）。
    解不出来不崩——`errors="replace"` 把坏字节念成 U+FFFD，真因此解析不了 JSON，
    会走到调用方那句"工具没跑起来"的**有人话**的红。
    """
    if value is None:
        raise RuntimeError(
            f"`{cmd[0]}` 的输出读不出来（stdout/stderr 是 None）⇒ 这次调用没把捕获接上，"
            "别把『没读到』当成『没有内容』继续往下判"
        )
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _force_utf8_stdio() -> None:
    """让门禁**说得出台词**：不显式改 stdio 时，它用的也是这台机器的默认编码。

    同一次 Windows runner 读数里，那句 traceback 指明默认编码是 **cp1252**；
    而本文件每一句读数都是"中文 + ❌✅"。⇒ 只修读那一边（`_capture`）不够：
    下一次它会红在**写**那一边——`UnicodeEncodeError` 盖掉的正是它想念出来的那条病灶。
    本机复现得到（mac 上也成立，这是这格的价值）：
    `PYTHONIOENCODING=cp1252 python scripts/release_gate.py --lint-only` ⇒ 修前一条
    `UnicodeEncodeError: 'charmap' codec can't encode character '\\u274c'`，修后照常念读数。
    落到真 Windows 控制台时中文会以 UTF-8 写出去（Actions 的日志就是 UTF-8），
    而在一个 cp1252 的交互终端里最坏是变成 `?`——**读数残缺比读数丢失便宜**。
    只给真有 `reconfigure` 的流做（测试里被换成 StringIO / 捕获对象的不动它）。
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _run(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    proc = _capture(cmd, cwd=cwd)
    return proc.returncode, proc.stdout, proc.stderr


#: 这台机器上 venv 解释器的落点。Windows 的布局是 `Scripts\python.exe`，其余是 `bin/python`
#: ——这不是修辞：v6.2 实测本仓四处硬编码里有两处就是把 mac/unix 那一半当成唯一形状写死的
#: （`build-electron.sh:62` 与这里原来的 `_pick_python`）。判据的产地只在这一格，别处只许读它。
def venv_python(backend_dir: Optional[Path] = None, system: Optional[str] = None) -> Path:
    root = backend_dir if backend_dir is not None else BACKEND
    if (system or sys.platform) == "win32":
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def tool_command(name: str, system: Optional[str] = None,
                 locate: Callable[[str], Optional[str]] = shutil.which) -> List[str]:
    """把外部工具名折成这台机器上**真能 exec 的**那一个。

    Windows 上 `subprocess` 不带 `shell=True` 时不补扩展名，而那里的工具**不是一种形状**：
    `npm` / `npx` 是 Node 装的 `.cmd` 垫片，`uv` 是 astral-sh/setup-uv 放的**原生 `uv.exe`**。
    ⚠️ 这一格原先写的是"npm/pnpm/npx/uv 都发 `.cmd`"——那是**文档印象**，
    唯一的真读数来自第五次真跑（Windows runner）：门禁死在
    `FileNotFoundError: [WinError 2] The system cannot find the file specified`，
    而 `gate_test_suites` 的第一条命令正是 `uv.cmd lock --check`。
    ⇒ 不猜扩展名：**问这台机器**（`shutil.which` 认 `PATH` 与 `PATHEXT`），
    它说叫什么就叫什么；问不到就原样交给 `_capture`，那里的红话会点名是哪一条命令。
    `locate` 这个参数只为"把另一台机器的答案搬进来判一次"存在（与 `system=` 同一个理由）：
    mac 上 `shutil.which("uv")` 说的是 mac 的事，不能拿它冒充 Windows 的 PATH。
    """
    if (system or sys.platform) != "win32":
        return [name]
    found = locate(name)
    return [found] if found else [name]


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
    """四套"能不能跑起来 / 能不能复现"的硬检查。返回 [(名字, 退出码, 尾部输出)]。

    这里是**四套**而不是五套：官网构建那一格 2026-11-19 按作者口径移出了桌面交付，
    数量写在 docstring 里就是为了被下一次剥离/新增时改到——改它的人必须同时改
    `test_ci_installs_every_frontend_that_the_gate_will_build` 的射程。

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
        # ⚠️ `-rs` 不是装饰，它是 `suite_tail` 里「判不了 N 条」那一栏的**唯一产地**。
        # 第十次真跑实证过缺它的后果：读数写着 `11 skipped`，而那一栏**一次都没出现**——
        # 因为 pytest 的 `-q` 默认不把 SKIPPED 行打进 stdout（第九轮我改的那 6 条 skip
        # 的理由就此永远读不到）。上一轮修的是"怎么念 SKIPPED 行"，这一轮修的是"SKIPPED 行从哪来"：
        # 判据不许红在一段根本没有读数的文本上（`suite_tail` 认不到格子就等于判不了）。
        # 形状由 `test_the_gate_pytest_command_actually_produces_skipped_lines` 钉住。
        # ⚠️ `-rsf` 是**一个** `-r`，不是 `-rs -rf` 两面旗。这个坑是我本轮自己踩的：先写 `-rs`
        # 再补 `-rf`，而 `-r` 的字符集是**覆盖**不是叠加 ⇒ short summary 只剩 FAILED，
        # SKIPPED 那一栏从此永远消失。是新加的那格（拿真参数跑真探针）当场念红的，不是我想起的。
        # ⚠️ `f` 这一维是**同一笔账的第二遍**，产地是第一次 tag 触发（v1.0.4）的 Windows 读数：
        # 那一格退出码 1，而念回来的整串用 ` / ` 分隔——那是 `suite_tail` 的**兜底分支**
        # （"捞不到可点名的行 ⇒ 最后十二行"）。原因：`-q -rs` 的 short summary 只列 SKIPPED，
        # **没有 `FAILED 文件::测试 - 原因` 这种行**，而 `_NAMED_FAILURE_RE` 只认那个开头 ⇒
        # 一轮真红一个字都没点到，落回"最后十二行"里捞到的全是 warning 与 SKIPPED。
        # 上一轮我给 SKIPPED 补了产地，却没给 FAILED 补——**同一枚硬币只翻了一面**。
        ("后端测试全套",
         [_pick_python(), "-m", "pytest", "-q", "-rsf", "-p", "no:randomly"], BACKEND),
        # 跑的是**打包脚本将要跑的那条命令**，不是它的一个子集。
        # 实测教训（2026-10-16）：这里原先是 `npx tsc --noEmit`，而 `build-electron.sh` 跑的是
        # `pnpm run build`——那条因为 pnpm-workspace.yaml 缺 `packages` 直接挂掉，而门禁五步全绿。
        # `pnpm run build` 是 `tsc && vite build`，类型检查一分不少，还顺手把"产物造得出来"覆盖了。
        ("前端产物构建（打包脚本用的同一条）", tool_command("pnpm") + ["run", "build"], FRONTEND),
        # ⚠️ 这里**原先还有一格**：`("官网产物构建（Dockerfile 里跑的同一条）", pnpm run build, FRONTEND_WEB)`
        # （2026-10-19 进、2026-11-19 撤）。进的理由是一笔真账：那阵子官网 23 个模块 import 一个
        # 不存在的 `@/lib/utils`、`tsc -b` 退出码 1、`frontend-web/Dockerfile:21` 那条 `pnpm run build`
        # 在镜像里必挂，而**门禁五步全绿**——是同一条"不许跑便宜子集"的律第二次兑现，不是顺手加的。
        # 撤的理由是作者今天定的口径：**官网前端直接部署在服务器上，与打包无关**。让桌面包的交付
        # 被官网的构建结果挡住，等于把两个故障域并成一个：红出来读起来像"交付通路坏了"，
        # 而根因在官网某个面板，于是每一次官网的坏都要重新付一遍桌面交付的时间去查。
        # ⚠️ 这笔移交**变窄了什么必须写在脸上**：撤掉之后，全仓**没有任何自动通路**再跑官网那条构建——
        # `.github/workflows/` 只有 `release.yml` 一条；`backend/docker/docker-compose.prod.yml:198`
        # 那个 `frontend` 服务写的是 `context: ./frontend`，而**这个目录不存在**（老名，已改成 `frontend-web`），
        # 那条"服务器形态的官网部署"今天是死的。所以官网写坏了将在**部署那一刻**由 Docker 里的
        # `pnpm run build` 暴露：比今天晚一步，但它落在真正要发布官网的那个动作上，
        # 而不是落在一个与官网无关的安装包上。
        # 反向封条在 `backend/tests/test_release_gate.py`：钉住"门禁的检查表不许有任何一格跑在
        # `FRONTEND_WEB` 里"与"`release.yml` 的桌面 job 不许再装官网依赖"——否则下一个人会以为
        # 把官网加回桌面门禁是"更安全"，而那正是本口撤掉的东西。
        ("前端纯函数测试", tool_command("npm") + ["run", "test:lib"], FRONTEND),
    ]
    results: List[Tuple[str, int, str]] = []
    for name, cmd, cwd in checks:
        rc, out, err = _run(cmd, cwd)
        results.append((name, rc, suite_tail(out, err, rc)))
    return results


#: 一次套件输出里"点名到某一条测试"的那些行的开头（pytest 的 `FAILED/ERROR`、
#: node --test 的 `not ok` / `✖` / `# fail`）。这张表管的是**读数从哪儿来**，不是判据射程。
_NAMED_FAILURE_RE = re.compile(r"^(FAILED|ERROR|not ok|# fail|✖|×)\b")
#: 归并每组时保留的第一条原文长度、每组分到的测试名个数、总长度上限
#: （Actions 一行别炸成几千字，也别被截成看不见）。
_NAMED_LINE_CHARS = 110
#: 只有一组时给正文的宽度。产地是 v1.0.4 那发的 Windows 读数：四条红**全在同一组**
#: （`test_windows_delivery.py×4`，同一个根因），于是原文那一栏只装了**一条**断言的开头，
#: 而那开头是 `stdout="W\x00i\x00n\x00…"` ——110 字里一半是 NUL，后面的 `stderr=` 与
#: 机器附注（linesep / bash 版本 / 盘上前 48 字节）**一个字都没进来**，正好把唯一能定形的两维挤掉。
#: ⇒ 预算跟着组数走：多组时保持窄（否则总长先炸），单组时放宽。
_NAMED_SINGLE_GROUP_CHARS = 420
_NAMED_PER_GROUP = 20
_NAMED_TAIL_CHARS = 2600
#: `收尾` 与兜底那几行**每条**给多少字。它们只是"读数最后长什么样"的回声，
#: 而每一行都可能带 NUL 转义（v1.0.4 那发的 `收尾` 就是这样：正文折好了，`收尾` 那栏照样
#: 躺着一串 `\x00`，把 `_NAMED_TAIL_CHARS` 的总预算又烧掉一半）。
#: ⇒ 折叠必须发生在**每个产地上**，不是只发生在点名那一栏。
_TAIL_LINE_CHARS = 140
#: 「判不了」那一栏每条留多少字（理由本身是一句话，比红话短，但必须含那句"为什么判不了"）
_SKIPPED_LINE_CHARS = 170

#: UTF-16LE 的 ASCII 字符是"一个字节 + 一个 NUL"，所以那句 wsl.exe 的消息按 utf-8 取回来时
#: **每个字符占两格**。读数要量的是信息量，不是字节数 ⇒ 先把 NUL 折掉再截，
#: 并把"它是这个形状"念出来：这个形状本身就是产地（Windows 上 PATH 里第一个 `bash`
#: 若是 `C:\Windows\System32\bash.exe`（WSL 启动器）且没装发行版，只会打这种东西）。
#:
#: ⚠️ **两种形状都得折，而它们各有产地**：
#: · 真 NUL 字节（`_machine_note` 与 `bash_lane_gaps` 拿到的那一份，直接从子进程来的）；
#: · 文本里的 `\x00` 四字符转义（作者贴回的读数原文 `stdout="W\x00i\x00n\x00…"` 是这种——
#:   pytest 把断言消息 **repr 过**才写进 short summary，而 `suite_tail` 读到的就是那行文本）。
#: 我第一版只认前者，于是 `"\x00" not in 读数` 那条自证**假绿**：窗口被 4 字符转义照样吃干，
#: 而判据说没问题。这是本仓那条律的又一次兑现——夹具不许按想象中的输出形状写。
_NUL_RUN_RE = re.compile(r"\x00+")
_ESCAPED_NUL_RE = re.compile(r"(?:\\x00)+")


def collapse_nuls(text: str, limit: int = 160) -> str:
    """把 UTF-16 形状（字符之间夹 NUL，**或其 repr 转义**）折回可读串并标注来源形状。"""
    if "\x00" not in text and "\\x00" not in text:
        return text
    folded = _ESCAPED_NUL_RE.sub("", _NUL_RUN_RE.sub("", text))
    return f"〈UTF-16 形状：NUL 折掉后是「{folded[:limit]}」〉"


def gnu_bash_from(version_by_path: Dict[str, str]) -> Optional[str]:
    """按**给进来的顺序**取第一个真 GNU bash（`{候选路径: 它的 --version 读数}`）。

    纯函数：`bash_lane_gaps` 说的是"PATH 第一个是谁"（诊断），这一格说的是"该用哪一把"（出路）。
    Windows runner 上这两句的答案不同——PATH 第一个是 `System32` 的 WSL 启动器，
    而真 GNU bash 排在后面。判据不许因为工具拿错而红（红在自己写的道理上的同族），
    也不许因为"退回第一个"而把桩当真 bash 用：**都没有 ⇒ 返回 None，由调用方红出来**。
    """
    for path, version in version_by_path.items():
        if "GNU bash" in version:
            return path
    return None


def bash_lane_gaps(candidates: List[str], version_text: str) -> List[str]:
    r"""这一族"真跑 bash"的判据，在这台机器上拿到的到底是哪个 bash。

    产地是 v1.0.4 那发 Windows 读数的四条红（`test_a_non_ascii_character_after_a_variable_…` /
    `test_the_artifact_reconciliation_is_judged_by_running_it` /
    `test_every_bash_step_in_the_workflow_parses_as_bash` /
    `test_every_ci_script_in_scripts_dir_parses_as_bash`）——四条各自红在一个莫名其妙的字符串上，
    而它们其实是**同一件事**：那台机器 PATH 上的 `bash` 不是 GNU bash。
    `windows-latest` 的 PATH 里 `C:\Windows\System32` 排在 `Program Files\Git\bin` 之前，
    而 System32 那个 `bash.exe` 是 **WSL 的启动器**：镜像上没装任何发行版时，它只打印一句
    "Windows Subsystem for Linux has no installed distributions"（还是 UTF-16LE）。
    于是"跑一段 bash"这件事在那台机器上**根本没有发生过**，而读数只会显示"断言没对上"。

    ⚠️ 这一格判的是**工具产地**，不判平台：mac / Linux 上 `bash --version` 念得出 `GNU bash` 就无 gap。
    所以它是"判据不许红在拿错了工具上"的那一半——先问清用的是哪把工具，红才有意义。
    出路只有两种（都在作者那侧）：让那些步骤显式用 Git 的 bash，或让 runner 上装一个真 bash；
    **把这几条改成 skip 不算出路**（skipped ≠ passed）。
    """
    if not candidates:
        return ["PATH 上扫不到任何 `bash` ⇒ 这一族'真跑 bash'的判据在这台机器上没有靶子"
                "（不是通过：`bash -n` 那几步今天一个字都没执行过）"]
    if "GNU bash" in version_text:
        return []
    return [
        f"这台机器 PATH 上第一个 `bash` 不是 GNU bash：候选 {len(candidates)} 个，"
        f"解析到 `{candidates[0]}`，而 `bash --version` 念回来的是 "
        f"{collapse_nuls(version_text)}。"
        "Windows 上这个形状 = `C:\\Windows\\System32\\bash.exe`（WSL 启动器，镜像没装发行版时只念一句"
        " 'Windows Subsystem for Linux has no installed distributions'，UTF-16LE）"
        " ⇒ 本仓所有真跑 bash 的判据在这台机器上等于没跑，修法是把步骤指到 Git 的 bash，"
        "不是把这几种判据关掉"
    ]


#: 一次红跑**总量**那一行的形状。**两个形状都得认**（真读数，不是想象）：
#: · `-q`（门禁用的就是它）：`1 failed, 1 skipped in 0.10s` —— 行首**没有** `=` 装饰；
#: · 非 `-q`：`============ 1 failed, 1 passed in 1.23s ============`。
#: 我第一版只写了带 `=+` 的那种，于是自家探针（跑的是门禁那串真参数）当场念出
#: "没数到总量那一行"——这正是本口反复记的那笔账：**手写夹具按想象中的输出形状写**。
#: 它必须在读数里、而且排在最前：`v1.0.4` 那一发被 `_NAMED_TAIL_CHARS` 截断时，
#: 丢掉的恰恰是"一共红了几条"这一维，而那正是决定下一轮要不要改尺子的数。
_SUITE_COUNTS_RE = re.compile(r"^(?:=+\s+)?\d+ (?:failed|error)\b")
#: pytest FAILURES 段的标题行：`_______ test_name _______`（`-q` 下也印）。
#: 这是**兜底的第二层**：`f` 那一维哪天不生效（旧版 pytest、别处的 addopts、有人手改参数）时，
#: 还有一维能把"红在哪"点出来，而不是落回"最后十二行 = 全是 warning"。
_FAILURE_SECTION_RE = re.compile(r"^_{4,}\s+(?P<name>[^\s_].*?)\s+_{4,}$")


def _failure_name(line: str) -> str:
    """从一条 `FAILED/ERROR/not ok` 里取出**那条测试的名字**（点名用的就是这个名字）。"""
    stripped = re.sub(r"^(FAILED|ERROR)\s+", "", line)
    if "::" in stripped:
        # `tests/x.py::test_y - AssertionError: …` → `test_y`
        return stripped.split("::", 1)[1].split(" - ", 1)[0]
    if stripped.startswith("not ok"):
        # node --test 的 `not ok 12 - 名字` → `名字`
        return stripped.split("-", 1)[1].strip() if "-" in stripped else stripped[:40]
    return stripped[:40]


def _failure_body(line: str) -> str:
    """剥掉**标识符**那一段，只留断言正文（第九次真跑之后必须有这一步）。

    上一轮把"名字列全"加进来之后，第十次真跑的读数暴露了一个我自己造出来的回归：
    `hits[0]` 那一截原文是以 `FAILED tests/x.py::test_a_non_ascii_character_after_a_variable_…`
    开头的，而这条测试名本身就有 108 个字符 ⇒ `_NAMED_LINE_CHARS = 110` 的窗口
    **被标识符吃干**，断言正文一个字都没进来。
    ⇒ 名字已经单独成列了，原文那一截就该只放**性质**：`×N` 说数量、名单说位置、
       这一截说性质——三维各占一格，谁也不许替谁。补一维把另一维挤掉，等于没补。

    ⚠️ v1.0.4 那发 Windows 读数又添了**挤掉它的第三个东西**：UTF-16 的 NUL。
    那条断言正文的头 110 字里一半是 `\x00`，于是 `stderr=` 与机器附注全被截在外面。
    ⇒ 这里先 `collapse_nuls` 再交给宽度，宽度另按组数放宽（`_NAMED_SINGLE_GROUP_CHARS`）。
    """
    stripped = re.sub(r"^(FAILED|ERROR)\s+\S+::\S+\s+-\s+", "", line)
    stripped = re.sub(r"^not ok \d+ - ", "", stripped)
    # 折叠的**上限跟着调用方的宽度**，不能用 collapse_nuls 的默认 160：
    # 真读数里那句 `stdout=` 只占正文的一段，后面还跟着 `stderr=` 与机器附注——
    # 160 那一刀会把正要救回来的那一维又砍掉（本机实测过一次）。
    return collapse_nuls(stripped if stripped else line, limit=_NAMED_SINGLE_GROUP_CHARS)


def suite_tail(stdout: str, stderr: str, rc: int) -> str:
    """一次套件运行的读数：绿 = 最后三行；**红 = 点名到哪些测试，按文件归并**。

    产地是第六次真跑（Windows runner）念回来的那两句：

        ❌ 后端测试全套（退出码 1）：ERROR …conflicts… / ERROR …conflicts… / 156 failed, 2281 passed…
        ❌ 前端纯函数测试（退出码 1）：# skipped 0 / # todo 0 / # duration_ms 3772.8668

    旧写法是 `splitlines()[-3:]`，两个病各中一次：
    · 后端那 156 条红只剩**两条**（还是同一条原因的两遍）——那台机器上到底有多少种病、
      散在哪些文件里，一个字都没有；下一次照样是"改一条、再跑一轮"。
    · node 那一侧更彻底：最后三行是三个**计数器**（skipped / todo / duration_ms），
      连"哪一条挂了"都不说。这正是本口反复在修的那件事：**红没有点名**。
    ⇒ 红的时候先把可点名的行捞出来、**按文件归并**，再补上最后那行 summary（`156 failed, 2281 passed` 这种总量）。
    捞不到任何可点名的行时退回"最后十二行"，绝不退回空串——空串读起来像"没问题"。

    ⚠️ 第七次改成"每一组把**测试名全列**出来"，因为第八次真跑吃了账：那一轮
    `tests/test_windows_delivery.py×16` 只带了**第一条**原文，于是那 15 条是谁、
    是不是同一个根因，我**完全靠猜**（本机派了个子代理去读那两个文件推断名单）。
    `×N` 说数量、原文说性质、**名字说位置**——缺了名字那一维，下一轮就还是"改一条、再跑一轮"，
    而这一格存在的理由恰恰是终结那个循环。名字是 ASCII 且短，比原文便宜得多，先给它们。
    """
    text = "\n".join(x for x in (stdout, stderr) if x)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    if rc == 0:
        return " / ".join(lines[-3:])

    # 总量那一维**排在最前**：它是"下一轮要不要动尺子"的唯一依据，而它以前混在
    # `收尾` 的三行里，一旦被 `_NAMED_TAIL_CHARS` 截掉就等于没说。
    counts = next((ln for ln in reversed(lines) if _SUITE_COUNTS_RE.match(ln)), "")
    head = (f"总量：{counts} ;; " if counts
            else "总量：没数到 `N failed …` 那一行（读数不完整，不是没有红）;; ")

    groups: Dict[str, List[str]] = {}
    order: List[str] = []
    for line in lines:
        if not _NAMED_FAILURE_RE.match(line):
            continue
        # 归并键 = 测试文件（`FAILED tests/x.py::test_y` 取 `tests/x.py`）；认不出文件名的
        # （node 那种 `not ok 3 - 名字`）就按整条前 60 字归并，至少不同条不会挤成一格。
        if "::" in line:
            key = re.sub(r"^(FAILED|ERROR)\s+", "", line).split("::", 1)[0]
        else:
            key = line[:60]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(line)

    if not groups:
        # 退回"最后十二行"是 v1.0.4 那一发的病危现场：那十二行里全是 warning 与 SKIPPED，
        # 一个字都没点红在哪。所以在退回之前，先认 FAILURES 段的标题行（`___ 测试名 ___`）——
        # 它是 `f` 那一维缺席时仍然存在的产地，形状由真 pytest 钉（见 test_windows_delivery 那格）。
        section_names: List[str] = []
        for ln in lines:
            hit = _FAILURE_SECTION_RE.match(ln)
            if hit and hit.group("name") not in section_names:
                section_names.append(hit.group("name"))
        if section_names:
            listed = ", ".join(section_names[:_NAMED_PER_GROUP])
            if len(section_names) > _NAMED_PER_GROUP:
                listed += f"…+{len(section_names) - _NAMED_PER_GROUP}"
            # ⚠️ 这句话**必须**出现在读数里：它是"点名从哪儿来"的产地标注。
            # 少了它，兜底的最后十二行也可能碰巧含同名（traceback 里就印着函数定义那一行），
            # 于是测试绿了，绿的却是"撞上的"，不是"认出来的"——本机实测踩过一次。
            closing = " / ".join(collapse_nuls(ln, limit=_TAIL_LINE_CHARS) for ln in lines[-3:])
            return (head + f"点名 {len(section_names)} 条（取自 FAILURES 段标题 ⇒ `-rsf` 的 f 没生效）："
                    f"{listed} ;; 收尾 {closing}")[:_NAMED_TAIL_CHARS]
        closing = " / ".join(collapse_nuls(ln, limit=_TAIL_LINE_CHARS) for ln in lines[-12:])
        return (head + closing)[:_NAMED_TAIL_CHARS]

    parts: List[str] = []
    # 宽度按组数走：只有一组时（v1.0.4 那发的形状）窄窗口会把 `stderr=` 与机器附注挤掉，
    # 而那两样才是能定形的东西；多组时保持窄，否则总长先炸。
    body_chars = _NAMED_LINE_CHARS if len(order) > 1 else _NAMED_SINGLE_GROUP_CHARS
    for key in order[:25]:
        hits = groups[key]
        names = [_failure_name(h) for h in hits]
        listed = ", ".join(names[:_NAMED_PER_GROUP])
        if len(names) > _NAMED_PER_GROUP:
            listed += f"…+{len(names) - _NAMED_PER_GROUP}"
        parts.append(f"{key}×{len(hits)}｜{listed}｜{_failure_body(hits[0])[:body_chars]}")
    tail = f"（另有 {len(order) - 25} 组未列）" if len(order) > 25 else ""
    # ⚠️ 「判不了」也要点名（第九次真跑）。上一轮把六条"前提在这台机器上不存在"的红改成了
    # `skip`，读数于是变成 `10 skipped` ——**一个计数器**。它与 `# skipped 0` 那个病一模一样：
    # 那 10 条是哪几条、各自说了什么理由，日志里一个字都没有。而按本口的规矩，
    # skip 的理由**就是**这一族唯一的读数（病灶在那台机器上看不见，能看见的只有这句话）。
    skips = [ln for ln in lines if ln.startswith("SKIPPED")]
    skip_note = ""
    if skips:
        shown = "; ".join(collapse_nuls(s, limit=_SKIPPED_LINE_CHARS)
                          for s in skips[:_NAMED_PER_GROUP])
        more = f"…+{len(skips) - _NAMED_PER_GROUP}" if len(skips) > _NAMED_PER_GROUP else ""
        skip_note = f" ;; 判不了 {len(skips)} 条（skipped ≠ passed）：{shown}{more}"
    closing = " / ".join(collapse_nuls(ln, limit=_TAIL_LINE_CHARS) for ln in lines[-3:])
    return (head + f"点名 {len(order)} 组：{ ' ;; '.join(parts) }{tail}"
            f"{skip_note} ;; 收尾 {closing}")[:_NAMED_TAIL_CHARS]


#: 脚本会读、而 Actions **不会自动放进 `run:` 步骤环境**的那几个变量名。
#: 2026-11-25 之前这一列是 `GH_TOKEN` / `GITHUB_TOKEN`（发布面 token），产地是第一次 tag
#: 触发（v1.0.1）的 runner 读数：预检念出「GH_TOKEN / GITHUB_TOKEN 都是空的」，而那一步的
#: yml 里连一个 `env:` 都没有 ⇒ 这一格无论谁去配 secret 都不可能过。
#: 换介质之后同一条病落在下载源那四个名字上（`secrets` 与 `vars` 都一样：不写进 `env:`
#: 就是空串），所以列的是它们。**名字换了，判的还是同一件事**：红话念的那条出路
#: 必须真的接在线上。
#: 凭据变量名 → **通道**。空表是今天的答案，而且它是判出来的，不是没写：
#: 旧那一列是 `{"GH_TOKEN": ..., "GITHUB_TOKEN": ...}`，归堆的理由是脚本把它们写成
#: `${GH_TOKEN:-${GITHUB_TOKEN:-}}` —— 一级 fallback，给了任意一个就算递到。
#: 换介质之后这四个名字（桶名 + 三个 AWS_*）**不是彼此的 fallback**：少任何一样，
#: `ci-preflight.sh` 与 `ci-r2-publish.mjs --push` 都跑不动。归成一个通道会把
#: "只配了密钥没配桶名"读成"这条通道配过了"—— 那正是本仓最恨的"看着在管，实际没管"。
#: 所以一个名字就是一条通道，缺一样念一条。
_CREDENTIAL_ENV_ALIASES: Dict[str, str] = {}
#: 射程**只有"往外传要用到的那几样"这一族**，签名那组（`CSC_LINK` / `CSC_KEY_PASSWORD` /
#: `APPLE_*`）刻意不收：它们的"未配"是作者定形过的合法状态（出未签名内测包），脚本对它只判
#: "成对不成对"（`ci-preflight.sh` 的 `require_together`）。把"未配就是错"这套口径套到它们身上，
#: 这条判据就会红在自己写的道理上——而本仓那条律说的是：不许让判据红在一条好配置上。
#: 为什么这一族不同：它"未配"时脚本会**直接 exit 1**，那一步就永远过不了。
#: ⚠️ 旧的 `GH_TOKEN|GITHUB_TOKEN|*_PAT` 已经整条撤掉：今天没有任何一个交付脚本还读它们
#: （`release.yml` 里也不许再出现，另有一条封条钉着）。留着就是射程里躺着一族没人读的名字，
#: 而下一个人会以为那条通路还被看着。
_CREDENTIAL_ENV_RE = re.compile(
    r"^(?:R2_BUCKET|AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|AWS_ENDPOINT_URL)$"
)


def _credential_env_read_by(script: Path) -> Set[str]:
    """一个脚本**真的展开读了**哪些凭据环境变量（注释与它自己的赋值不算）。

    两种写法都要认：shell 的 `${NAME}` / `$NAME`，以及 Node 的 `process.env.NAME`。
    只认前者的话，`.mjs` 那一族（`ci-r2-publish.mjs` 读的就是 R2 的四个名字）
    会读成"这脚本一个凭据都不碰"⇒ 判据还在，射程已经空了。
    """
    names: Set[str] = set()
    try:
        lines = script.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return names
    assigned: Set[str] = set()
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            continue
        own = re.match(r"^(?:(?:export|const|let|var)\s+)?([A-Z][A-Z0-9_]*)\s*=", stripped)
        if own:
            assigned.add(own.group(1))
        for match in re.finditer(r"\$\{?([A-Z][A-Z0-9_]*)|process\.env\.([A-Z][A-Z0-9_]*)", line):
            name = match.group(1) or match.group(2)
            if _CREDENTIAL_ENV_RE.match(name):
                names.add(name)
    return {n for n in names if n not in assigned}


def _iter_workflow_steps(yml: Path) -> List[Dict[str, Any]]:
    """按缩进把 workflow 切成 [{job, name, env_names, run}]（与其余几格同一个"按步骤切"的口径）。

    这里不引 yaml 库（本门禁全程不新增依赖），也不追求解析所有合法 yml：
    它只要能分出**步骤级与 job 级的 env**、以及 `run:` 的正文就够了。
    切不出来就交回空表——那种情况下由下面那个 `scanned` 自证把这一格念成红，而不是念成"没问题"。
    """
    try:
        lines = yml.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    steps: List[Dict[str, Any]] = []
    job = ""
    job_env: Set[str] = set()
    current: Optional[Dict[str, Any]] = None
    mode = ""
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent == 2 and stripped.endswith(":") and not stripped.startswith("- "):
            job, job_env, current, mode = stripped[:-1], set(), None, ""
            continue
        if indent == 4 and stripped == "env:":
            mode = "job_env"
            continue
        if mode == "job_env":
            if indent >= 6 and ":" in stripped and not stripped.startswith("- "):
                job_env.add(stripped.split(":", 1)[0].strip())
                continue
            mode = ""
        if indent == 6 and stripped.startswith("- "):
            head = stripped[2:]
            key = head.split(":", 1)[0].strip() if ":" in head else ""
            value = head.split(":", 1)[1].strip() if ":" in head else head
            # ⚠️ 单行写法 `- run: bash scripts/x.sh` 的正文在**这一行**，不在后续行。
            # 第一版把它整条当成 `name` 收，于是 `run` 恒为空 ⇒ 这种写法下这一格其实什么都没看
            # （是既有夹具 `_git_repo_with_source_roots` 里那条 workflow 替我照出来的：
            # 它用的正是 `- run:` 单行式，而那句话念的是"没有一步在跑 scripts/*.sh"）。
            current = {"job": job, "name": value, "env_names": set(job_env),
                       "run": value if key == "run" else ""}
            steps.append(current)
            mode = "run" if key == "run" else "step"
            continue
        if current is None:
            continue
        if stripped == "env:":
            mode = "step_env"
            continue
        if mode == "step_env":
            if indent >= 10 and ":" in stripped:
                current["env_names"].add(stripped.split(":", 1)[0].strip())
                continue
            mode = "step"
        if stripped.startswith("run:"):
            current["run"] = stripped.split(":", 1)[1].strip()
            mode = "run"
            continue
        if mode == "run" and indent >= 10:
            current["run"] += " " + stripped
            continue
        if stripped.startswith(("with:", "uses:", "if:", "id:", "shell:", "name:")):
            mode = "step"
    return steps


def workflow_secret_delivery_gaps(repo_root: Path) -> List[str]:
    """脚本读一个凭据变量，而**调用它的那一步没把那个变量递进去** ⇒ 红。

    这一格的存在理由就是 v1.0.1 那一发读回来的东西：`ci-preflight.sh` 读
    `${GH_TOKEN:-${GITHUB_TOKEN:-}}`，而 `release.yml` 两个 job 的预检步骤
    只有 `shell: bash` + `run:`，**一个 `env:` 都没有**。
    于是那条判据念的是"请你去配 RELEASE_PAT"，而无论谁去配，它下一次还是同一句红——
    **红在自己没接好的一根线上**，比漏判贵得多：人照它做了动作却修不好，第二天就会有人整格关掉。

    形状口径（2026-11-25 换介质之后）：
    · 射程是"往外传要用的那几样"（`R2_BUCKET` + 三个 `AWS_*`），一个名字一条通道；
    · 脚本两类都看：`*.sh` 与 `*.mjs`（交付那一格是 Node 写的，只扫 shell 就等于没扫它）；
    · 注释里提到名字不算，脚本自己赋值的变量不算。
    扫描面自证在调用方那一格（与 `workflow_dead_cache_gaps` 同一族）。
    """
    wf_dir = repo_root / ".github" / "workflows"
    scripts_dir = repo_root / "scripts"
    if not wf_dir.is_dir():
        return []
    ymls = sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml")))
    if not ymls:
        # ⚠️ 这一句是既有测试 `test_main_refuses_a_tracked_credential_file` 抓出来的误报：
        # 那种夹具把 `ROOT` 指到一个**没有 CI 面**的临时仓上，"扫不到东西"在那里是正常形状。
        # 口径要分开：**仓里没有这条通路**（不判，与 `workflow_dead_cache_gaps` 同一律）
        # 与**通路在而判据没在看**（必须红）不是同一件事；后者才是"安静绿"那种病。
        return []
    gaps: List[str] = []
    scanned = 0
    for yml in ymls:
        for step in _iter_workflow_steps(yml):
            run = step.get("run", "")
            if not run:
                continue
            for match in re.finditer(r"scripts/([\w.-]+\.(?:sh|mjs))", run):
                script = scripts_dir / match.group(1)
                # 扫描面数的是**步骤里的引用**，不是"引用且文件恰好在盘上"。
                # 这个口径是被既有夹具抓出来的（`_git_repo_with_source_roots` 里那条 workflow
                # 引用 `scripts/build-electron.sh`，而那棵假树没有这个文件）：按"文件在不在"计数，
                # 那种树会念成"这一格没在看东西"——可它明明在看，只是射程里没东西可读。
                # ⚠️ 这与"把判据放宽让夹具过"不是一回事：那条律（红在夹具上就补夹具）管的是
                # **通路不存在**；这里通路的形状是对的，错的是我把分母定义成了另一件事。
                # 路径写错、脚本真缺失那一族由 runner 自己报（`bash: …: No such file`），不在这一格。
                scanned += 1
                if not script.is_file():
                    continue
                delivered = {_CREDENTIAL_ENV_ALIASES.get(n, n)
                             for n in step.get("env_names") or set()}
                # 按**通道**归堆，不按变量名：脚本把 `GH_TOKEN` 写成
                # `${GH_TOKEN:-${GITHUB_TOKEN:-}}` 是一级 fallback，同一条通道。
                # 不归堆的后果是这一步一次念两条一模一样的红，而这俩说的是同一件事。
                missing: Dict[str, List[str]] = {}
                for name in sorted(_credential_env_read_by(script)):
                    canonical = _CREDENTIAL_ENV_ALIASES.get(name, name)
                    if canonical not in delivered:
                        missing.setdefault(canonical, []).append(name)
                for canonical in sorted(missing):
                    names = " / ".join(missing[canonical])
                    gaps.append(
                        f"{yml.name} [{step['job']}] `{step['name'][:48]}` 跑了 "
                        f"scripts/{match.group(1)}，而那个脚本读凭据变量 `{names}`"
                        f"（通道 `{canonical}`），**这一步与它所属 job 的 env 里都没有它**"
                        " ⇒ 脚本里那一格恒空。"
                        "红话念的「去配 secret」只有在变量被递进来之后才是出路："
                        "先在步骤上写 `env:` 把那个名字交给脚本，再谈配没配")
    if scanned == 0:
        return [f"扫描面不对：{wf_dir} 下没有一步在跑 scripts/*.sh 或 *.mjs ⇒ 这一格没在看东西"]
    return gaps


#: 构建配置里**不许钉**的第三份真相：pnpm 的安装布局内部路径。
#: 会出现这种行的地方，通常是"源码 import 了一个没声明的包，于是在配置里替它指一条路"。
_INSTALL_LAYOUT_RE = re.compile(r"node_modules[/\\]+\.pnpm[/\\]")
_CONFIG_SUFFIXES = (".ts", ".tsx", ".js", ".mjs", ".cjs", ".json", ".yaml", ".yml", ".npmrc")
_SKIP_DIRS = {"node_modules", "dist", "out", "build", "release", ".git"}


def _iter_frontend_config_lines(pkg_root: Path) -> List[Tuple[Path, int, str]]:
    """一个前端包里"会被构建读到"的配置行；**注释不进射程**（行注释与块注释都遮掉）。

    这条遮注释不是客气：本文件与 `vite.config.ts` 里解释这次撤稿的注释**就写着那个路径**，
    判据红在自己写的道理上，第二天就有人把它关掉（本仓那条律）。
    """
    found: List[Tuple[Path, int, str]] = []
    for path in sorted(pkg_root.rglob("*")):
        if not path.is_file() or path.suffix not in _CONFIG_SUFFIXES:
            continue
        if _SKIP_DIRS & set(path.relative_to(pkg_root).parts[:-1]):
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        in_block = False
        for no, raw in enumerate(lines, 1):
            stripped = raw.strip()
            if in_block:
                in_block = "*/" not in stripped
                continue
            if stripped.startswith("/*"):
                in_block = "*/" not in stripped[2:]
                continue
            if stripped.startswith(("//", "#", "*")):
                continue
            # 行尾注释也遮掉（`code // 那里写着 node_modules/.pnpm/…` 不该算命中）
            for marker in (" // ", " /* ", " # "):
                if marker in stripped:
                    stripped = stripped.split(marker, 1)[0]
            found.append((path, no, stripped))
    return found


def install_layout_hardcode_gaps(repo_root: Path) -> List[str]:
    """配置里钉了 `node_modules/.pnpm/<包>@<版本>/…` 这种**安装布局的内部路径** ⇒ 红。

    产地是第十一次真机读数（Windows runner，2026-11-18）：
    `[vite:load-fallback] Could not load …\\node_modules\\.pnpm\\prosemirror-state@1.4.4\\node_modules\\prosemirror-state:
    ENOENT`，读起来像"依赖装坏了"，而实际是 `vite.config.ts:13-20` 与 `tsconfig.json:27-32`
    那四条手写路径没了产地。三件事被同一行同时钉死：
    ① **pnpm 的布局**（isolated 才有 `.pnpm/<包>@<版本>/node_modules/<包>` 这棵树），
    ② **具体版本号**（1.4.4 / 1.41.3 写死在字符串里），
    ③ **这个包不必被声明**这件事（源码 import 它而 `package.json` 里没有它 = 隐式依赖）。
    上一轮为了治 NSIS 的 265 字符路径把布局改成 `node-linker=hoisted`（`frontend-electron/.npmrc:6`），
    ⇒ 那次改动的**另一半没做**：改布局的人没动这两处指路径的配置，而本机那份 node_modules
    还是旧布局装的，所以本机一直到这一次都没红（见 `node_linker_layout_scan`）。

    出路只有"把包声明成直接依赖"或"走 tiptap 自己的 re-export（`@tiptap/pm/state`）"这一条。
    ⚠️ **不许**用另外两条"看起来能修好"的路：把 `.npmrc` 改回 isolated（那是拿 NSIS 那条红换这条红，
    而 265 字符那条是实测撞过的），或者再钉一条新的手写路径（第三个家）。
    """
    gaps: List[str] = []
    seen_files: Set[str] = set()
    surface = 0
    for pkg in ("frontend-electron", "frontend-web"):
        pkg_root = repo_root / pkg
        if not pkg_root.is_dir():
            continue
        surface += 1
        for path, no, line in _iter_frontend_config_lines(pkg_root):
            seen_files.add(path.relative_to(repo_root).as_posix())
            if _INSTALL_LAYOUT_RE.search(line):
                gaps.append(
                    f"{path.relative_to(repo_root).as_posix()}:{no} 把 pnpm 的**安装布局内部路径**钉进了配置："
                    f"`{line[:90]}` —— `.pnpm/<包>@<版本>/…` 只在 isolated 布局里存在，"
                    "而布局的产地是 `frontend-electron/.npmrc` 的 `node-linker`（现在写的是 hoisted），"
                    "版本号也不该出现在字符串里。⇒ 要么把这个包声明成直接依赖（源码 import 的东西要有产地），"
                    "要么走 tiptap 的 re-export；不许改回 isolated，也不许再钉一条新路径")
    if not surface:
        # **通路不存在**与**通路在而判据没在看**是两件事（与 `workflow_secret_delivery_gaps`
        # 同一口径）：`main()` 的那几条夹具测试把 `ROOT` 指到一棵只有 backend 与 scripts 的
        # 临时树上，那里根本没有前端两个包——那种情况下喊"扫描面不对"是红在夹具上。
        return []
    if not seen_files:
        return [f"扫描面不对：{surface} 个前端包目录里没扫到任何一个配置源文件 ⇒ 这一格没在看东西"]
    return gaps


def node_linker_layout_scan(repo_root: Path) -> Tuple[List[str], int, str]:
    """`.npmrc` **声明**的安装布局 ↔ `node_modules/.modules.yaml` 记录的**实际**布局。

    为什么这一格值得单独存在：第十一次读数那条红我在 mac 上**跑不出来**，第一反应是
    "那是 Windows 特有的 link 语义"。真去干净装一份才发现本机根本不是那个形状——
    `node_modules/.modules.yaml` 念的是 `nodeLinker: isolated`，也就是**本机那份
    node_modules 是 hoisted 改动之前装的，从来没按新声明重算过**。
    ⇒ 门禁里"前端产物构建 ✅"那一句检验的是上一代布局，而交付面用的是新一代；
    这与"在盘上 ≠ 在库里"是同一枚硬币：**本机绿 ≠ 声明生效**。
    没有这一格，下一次任何"改了安装配置而本机照旧绿"的账还是要到 runner 上才爆。

    读数口径：只有一边读得到就不判（没装依赖 ≠ 布局不符），但那句话必须**念出来**；
    `checked` 交出核过几个包，供调用方自证分母。
    """
    gaps: List[str] = []
    unchecked: List[str] = []
    checked = 0
    for pkg in ("frontend-electron", "frontend-web"):
        pkg_root = repo_root / pkg
        npmrc = pkg_root / ".npmrc"
        if not npmrc.is_file():
            continue          # 这个包没声明布局 = 吃 pnpm 默认，不在这一格射程
        declared = ""
        for line in npmrc.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            match = re.match(r"^node-linker\s*=\s*(\S+)", stripped)
            if match:
                declared = match.group(1)
        if not declared:
            continue
        modules = pkg_root / "node_modules" / ".modules.yaml"
        if not modules.is_file():
            unchecked.append(f"{pkg}（声明 {declared}，但这棵树上没装依赖）")
            continue
        actual = ""
        for line in modules.read_text(encoding="utf-8", errors="replace").splitlines():
            match = re.match(r"^nodeLinker:\s*(\S+)", line.strip())
            if match:
                actual = match.group(1)
        checked += 1
        if actual and actual != declared:
            gaps.append(
                f"{pkg}：`{npmrc.relative_to(repo_root).as_posix()}` 声明 `node-linker={declared}`，"
                f"而 `node_modules/.modules.yaml` 记录的实际布局是 `{actual}`"
                " ⇒ 这棵树是在声明变更**之前**装的，从没重算过。"
                "后果不是报错，是**门禁里那两格前端检查绿在上一代布局上**，"
                "而真正交付的那台机器用的是新一代（这次就是这么错过 prosemirror 那四条手写路径的）。"
                f"出路：`cd {pkg} && rm -rf node_modules && pnpm install --frozen-lockfile`")
    note = ""
    if unchecked:
        note = (f"⚠️ 这一格对 {len(unchecked)} 个包**没有证据**（声明了布局而 node_modules 不在）："
                + "、".join(unchecked)
                + " ⇒ 别把那句 ✅ 读成「这台机器的布局和声明一致」，它只覆盖核过的那几个包")
    return gaps, checked, note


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
#: ⚠️ `frontend-web/src` 已于 2026-12-14 摘掉：官网搬出本仓后，那一根不再是"本仓的源码根"，
#: 留着它只会每天报 71 条"被 .gitignore 吃掉"——而真正被吃掉的正是**我们刚忽略的整棵官网**。
SOURCE_ROOTS = (
    "backend/app",
    "backend/scripts",
    "scripts",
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
    tracked = _capture(
        ["git", "ls-files", "--", *source_roots],
        cwd=repo_root,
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
        probe = _capture(
            ["git", "check-ignore", "--no-index", "--stdin"],
            cwd=repo_root,
            input="\n".join(p.relative_to(repo_root).as_posix() for p in files),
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


def _machine_shape_note(cmd: List[str], proc) -> str:
    """"这一格在这台机器上没问到东西"时，把**机器的形状**一起念出来。

    第九次真跑（Windows runner）那 6 条 git 判据红了，而我拿到的只有名字与一句 diff——
    到底是"喂进去的路径 git 不认"还是"git 崩了"，日志里一个字都没有，于是这一轮又要猜。
    ⇒ 凡是"问不到"的红都必须自带 `linesep`、`os.name` 与那台 git 的版本号。
    """
    ver = subprocess.run(["git", "--version"], capture_output=True).stdout.decode(errors="replace")
    return (f"（这台机器的形状：os.name={os.name}、linesep={os.linesep!r}、"
            f"{ver.strip().splitlines()[0] if ver.strip() else 'git 版本没念出来'}；"
            f"命令 `{' '.join(cmd[:4])}`）")


def tracked_but_ignored_paths(repo_root: Path,
                              *, blind: Optional[List[str]] = None) -> List[Tuple[str, str]]:
    """已被 git **跟踪**、却同时被某条忽略规则**正面命中**的文件 ⇒ `(路径, 命中它的规则)`。

    ⚠️ `blind`：调用方给一个列表，这一格**问不到东西**时把原因写进去（而不是悄悄返回空表）。
    第九次真跑之前这里有三个 `return []`：`git ls-files` 崩了 ⇒ 空；`check-ignore` rc 不是 0/1 ⇒ 空；
    解析不出命中 ⇒ 空。三种"空"里前两种是"什么都没问到"，却被读成"没有文件打脸"——
    本仓那条律（**扫描面为空不算通过**）在错误处理那一头同样成立：判据分不清
    "没问题"与"没问到"，它绿的时候就没有人知道是哪种。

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
    tracked = _capture(
        ["git", "ls-files"], cwd=str(repo_root)
    )
    cmd_ls = ["git", "ls-files"]
    if tracked.returncode != 0:
        if blind is not None:
            blind.append(
                f"`git ls-files` 没跑起来（rc={tracked.returncode}）⇒ 「规则与库互相打脸」这一格"
                f"**什么都没问到**，不等于没问题：{tracked.stderr.strip()[:200]}"
                f"{_machine_shape_note(cmd_ls, tracked)}"
            )
        return []
    names = tracked.stdout
    if not names.strip():
        # 空仓是 git **答上了**的一种正常读数（`test_the_mirror_preflight…` 就靠它验"空树不算通过"
        # 那一头由调用方看条数），所以这里不写进 blind——写进去就是把"没有跟踪的文件"报成病。
        return []

    ignored = _capture(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=str(repo_root), input=names,
    )
    cmd_ci = ["git", "check-ignore", "--no-index", "--stdin"]
    if ignored.returncode not in (0, 1):  # 1 = 没有任何命中，那是正常的绿
        if blind is not None:
            fed = [ln for ln in names.splitlines() if ln.strip()]
            blind.append(
                f"`git check-ignore --no-index --stdin` 没答话（rc={ignored.returncode}）⇒ "
                f"这一格什么都没问到，不等于没问题：{ignored.stderr.strip()[:200]}；"
                f"喂进去 {len(fed)} 条路径，第一条是 {fed[0]!r}（bytes 里带不带 `\\r` 由 `_capture` 决定）"
                f"{_machine_shape_note(cmd_ci, ignored)}"
            )
        return []
    hit_paths = {line.strip() for line in ignored.stdout.splitlines() if line.strip()}
    if not hit_paths:
        # rc==1：git 明确说了"这些路径一条规则都没命中"。那是**答话**，不是问不到。
        return []

    # 规则串只为"说出是哪一条"服务；读不出（比如这次调用崩了）不影响判定本身。
    rules: Dict[str, str] = {}
    verbose = _capture(
        ["git", "check-ignore", "--no-index", "--stdin", "--verbose"],
        cwd=str(repo_root), input=names,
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
    blind: List[str] = []
    hits = tracked_but_ignored_paths(repo_root, blind=blind)
    return blind + [
        f"{path} 已被跟踪，而 {rule} 说它该被忽略"
        for path, rule in hits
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
    proc = _capture(
        ["git", "status", "--porcelain"], cwd=repo_root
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

    ⚠️ 但"源文件数够多"**不等于**"这一格看到了东西"：自证管的是分母（扫对地方没有），
    而一条链接都没扫到时返回值是 `[]`，读起来与"每条链接都有产地"**一模一样**。
    那半边的谎由 `web_artifact_link_scan` 的**命中数**接（v6.3 尾巴上审计扫出来的：
    真仓实测 63 个源文件、**0 条链接**、`gaps = []` ⇒ 这一格每天绿，而它什么也没判——
    下载链接与团队头像都撤稿之后的必然状态，不是 bug，但**必须说出来**）。
    """
    gaps, _, _ = web_artifact_link_scan(src_dir, public_dir)
    return gaps


def web_artifact_link_scan(src_dir: Path, public_dir: Path
                           ) -> Tuple[List[str], int, int]:
    """同一棵树**只扫一遍**，同时交出 (gaps, 扫到的源文件数, 扫到的链接数)。

    为什么不是一个新函数重新扫一遍：两个扫描器迟早漂开（本仓"判据只有一个产地"那条原话），
    而漂开之后"命中数"会与"违规数"来自两棵不同的树——那正是我要抓的那种假。
    """
    pages = sorted(src_dir.rglob("*.tsx")) + sorted(src_dir.rglob("*.ts"))
    if len(pages) < 20:
        return [f"扫描面不对：{src_dir} 下只找到 {len(pages)} 个源文件"], len(pages), 0

    gaps: List[str] = []
    hits = 0
    for page in pages:
        text = page.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), 1):
            if is_comment_line(line):
                continue
            for match in _ARTIFACT_LINK_RE.finditer(line):
                link = match.group(1)
                if link.startswith("/src/"):
                    continue
                # 射程内的才算靶子（`/src/` 那类构建期就被处理掉的不算，理由见上面）：
                # 命中数与违规数必须来自**同一份射程定义**，否则"扫到 N 条"这句话是另一件事的数
                hits += 1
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
    return gaps, len(pages), hits


def web_artifact_link_note(pages: int, links: int) -> str:
    """零靶子要**自己说出来**——这不是违规，所以不许进 gaps；也不许留成一句安静的 ✅。

    形状与本口另一条同族读数一样（交付平台那一格：⚠️ 但不红）。为什么不判红：
    官网上今天**一条下载链接都没有**（v4.1 撤掉 `/downloads/*.dmg`、v4.2 撤掉团队头像），
    那是作者定形后的正确状态；把它判成红就是"红在自己写的道理上"，
    第二天就会有人把整条判据关掉——而这条判据要防的那件事（放了链接却没产地）一件没少。
    反过来，安静地念 ✅ 也不诚实：读的人会以为"每条链接都核对过了"。
    ⇒ 唯一的诚实形状是把**分母**念出来：这一格今天没看到东西，等它看到东西再说"核对过"。
    """
    if links:
        return ""
    return (
        f"⚠️ 这一格今天**没有靶子**：{pages} 个源文件里扫到 0 条安装包/静态资产链接 ⇒ "
        "「链接都真有产地」这句 ✅ 此刻不承载任何证据（官网撤掉下载区之后就该是这样）。"
        "页面哪天再放 `/downloads/*.dmg` 或 `/images/*.png` 这类站点路径，它自动开始管——"
        "所以别把这句 ⚠️ 读成「这一格可以不看」。")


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


#: electron-builder 落到 `FpmTarget` 的那些 linux target 名。
#: 产地是**读实现**，不是文档印象：`app-builder-lib@25.1.8` 的 `out/linuxPackager.js:41-48`，
#: 那七个 case（deb / rpm / sh / freebsd / pacman / apk / p5p）共用同一句
#: `return require("./targets/FpmTarget").default`。
#: 这张表两个方向都不许漂：少一个（比如 `rpm`）⇒ 那条 target 的元数据前置没人核，症状正是
#: v1.0.9 那一发（红在 runner 的第 8 分钟）；多一个（比如把 `AppImage` 也算进来——它走
#: `AppImageTarget`，压根不碰 FpmTarget）⇒ **偏红**，把一条本来能发的配置判死。
_FPM_TARGET_NAMES = frozenset({"apk", "deb", "freebsd", "p5p", "pacman", "rpm", "sh"})


def fpm_target_metadata_gaps(package_json: Path = FRONTEND / "package.json") -> List[str]:
    """声明了 fpm 系的 linux target，就得先满足 `FpmTarget` 要的那两条元数据前置。

    这条判据的产地是 v1.0.9 那一发：electron-builder 在 `target=deb` 上抛
    「Please specify project homepage」exit 1 —— 而那时**已经过了第 8 分钟**，AppImage 早就
    被并发传上 Release（于是对外是一发半张的 Linux：有 `.AppImage`，没有 `.deb` 也没有
    `latest-linux.yml`；CI 那一侧红得完全正确，脏的是那一页对外的话）。
    这条前置在打包机上**永远验不了**——本机是 mac，产不出可用的 linux 包（见
    `targets_this_host_cannot_build` 那句 ⚠️），唯一能撞见它的地方就是发布那一刻。
    ⇒ 挪到门禁里，红在打 tag 之前。

    照着 `FpmTarget.js` 的实际解析顺序核，两处 `errors.push` 各一条：

    ① 第一处的值是 `appInfo.computePackageUrl()` → `this.info.metadata.homepage`
       （`appInfo.js:137`）。`info.metadata` 是 `normalizePackageData` 过的**根 package.json**，
       不是 `build` 块 —— 所以把 `homepage` 写进 `build.homepage` 它**读不到**：不会红在配置上，
       只会**继续抛同一句话**。这一处单独钉一次，因为它是这次的自然误修法。
       ⚠️ 也不许改用 `repository` 兜：`computePackageUrl` 在 homepage 缺席时会退到
       `repositoryInfo` 拼出 `https://github.com/<owner>/<repo>`，而本仓那个仓是**私有源仓镜像**
       —— 它会被原样写进对外 `.deb` 的 `Homepage` 字段。
    ② 第二处（`authorEmailIsMissed`）：`options.maintainer` 先赢，而
       `options = {...build.linux, ...build.<target>}`（`FpmTarget.js:26`）⇒
       `build.deb.maintainer` 只喂 `deb` 一个 target。哪天加 `rpm` 而既没有
       `build.linux.maintainer` 也没有 `build.rpm.maintainer`，它才去读 `metadata.author.email`
       —— 本仓的 `author` 是 `"AINovel Team"`，被归一成 `{name}` 而**没有 email**。
       ⇒ 按 target 逐个核，不是"配置里有个 maintainer 就行"。
    """
    data = json.loads(package_json.read_text(encoding="utf-8"))
    build = data.get("build") if isinstance(data.get("build"), dict) else {}
    fpm_targets = [t for t in (declared_build_targets(package_json).get("linux") or [])
                   if str(t).lower() in _FPM_TARGET_NAMES]
    if not fpm_targets:
        return []

    gaps: List[str] = []

    homepage = data.get("homepage")
    if not isinstance(homepage, str) or not homepage.strip():
        misplaced = "（而 `build.homepage` 里倒是有 —— `computePackageUrl` 不读那一格）" \
            if isinstance(build.get("homepage"), str) and build.get("homepage").strip() else ""
        gaps.append(
            f"配置声明了 fpm 系的 linux target {fpm_targets}，而顶层没有可用的 `homepage`{misplaced} ⇒ "
            "electron-builder 会走到 `target=deb` 才抛「Please specify project homepage」并 exit 1，"
            "而那时 AppImage 往往已经传上 Release（半张的那一发，且没人对外说明它）。\n"
            "   修法是在 `frontend-electron/package.json` 的**顶层**加 `homepage`，"
            "不是加进 `build`；也不要改成靠 `repository` 兜底 —— 那会把私有源仓镜像的仓名"
            "写进对外 .deb 的 Homepage 字段。"
        )

    linux_maintainer = (build.get("linux") if isinstance(build.get("linux"), dict) else {}) \
        .get("maintainer")
    for target in fpm_targets:
        section = build.get(str(target).lower())
        section = section if isinstance(section, dict) else {}
        if section.get("maintainer") or linux_maintainer:
            continue
        author = data.get("author")
        if isinstance(author, dict) and author.get("email"):
            continue
        gaps.append(
            f"target `{target}` 走到 FpmTarget 时拿不到 maintainer："
            f"`build.linux.maintainer` 与 `build.{target}.maintainer` 都没有，"
            f"顶层 `author` 也念不出 email（读到的是 {author!r}）⇒ "
            "electron-builder 报 `authorEmailIsMissed`，同样红在第 8 分钟而不是红在门禁。"
            f"给它一个显式 maintainer（`build.linux.maintainer` 会喂全 fpm 系，"
            f"`build.{target}.maintainer` 只喂这一个），别让 `author` 那条兜。"
        )
    return gaps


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


def release_tag_trigger_gaps(repo_root: Path) -> List[str]:
    """`v*` tag 在 `.github/workflows` 里**只能有一条**通路接着（v6.3）。

    为什么这是一条门禁判据而不是一句偏好：两个文件都监听 `v*` 的形状是——打一次 tag
    起两份 Windows 构建。Actions 分钟翻倍还是小事，关键是两份 `publish` 抢同一个 tag：
    Release 上的资产谁说了算要看哪台 runner 先跑完，而后写的那一份**不会红**。
    这是"两个家"里最贵的一种（它连"错了会红"都没有）。

    反过来，一条都没有也不行：那时"打个 tag 就自动出 Release"这句话在本仓没有任何东西
    兑现——通路存在与通路跑过是两件事，而这条判据管的是更前面的一步：通路有没有落进
    一个会被扳机打到的文件里。

    只认块式 `on:`（本仓的 yml 都是这种写法）。读不出 `on:` 段的文件会被念出来，
    不静默跳过——"看不见"在这里不是"没问题"。
    """
    wf_dir = repo_root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return ["没有 `.github/workflows` 目录 ⇒ 没有任何东西会被 tag 触发，"
                "GitHub 上不会有自动的 Release"]
    gaps: List[str] = []
    triggered: List[str] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        lines = yml.read_text(encoding="utf-8").splitlines()
        on_at = next((i for i, ln in enumerate(lines) if ln.rstrip() in ("on:", "\"on\":")), None)
        if on_at is None:
            gaps.append(f"{yml.name}: 读不出顶层 `on:` 段 ⇒ 判不了它会不会被 tag 触发（别改成流式写法）")
            continue
        block: List[str] = []
        for ln in lines[on_at + 1:]:
            if ln.strip() and not ln[0].isspace():      # 下一个顶层键：on 段到此为止
                break
            block.append(ln)
        if any("v*" in ln for ln in block):
            triggered.append(yml.name)
            # 会被 tag 触发的通路 = 会往**对外的 Release** 上写资产与更新元数据的通路。
            # `cancel-in-progress: true` 的取消点落在哪一步是随机的：落在 publish 中间
            # 就留下一发"包在、latest*.yml 不全"的半成品，而它在页面上看起来是成功的。
            body = "\n".join(ln for ln in lines if not ln.strip().startswith("#"))
            if re.search(r"cancel-in-progress:\s*true", body):
                gaps.append(
                    f"{yml.name}: 这条通路会发布 Release，却设了 `cancel-in-progress: true` ⇒ "
                    "取消点可能落在 publish 中间，留下一发半成品（对外看起来是成功的那一发）"
                )
    if len(triggered) > 1:
        gaps.append(
            f"这几条 workflow 都监听 `v*` tag：{triggered} ⇒ 打一次 tag 起两份构建、"
            "两份 publish 抢同一个 Release（后写的覆盖前写的，而它不红）。只留一条。"
        )
    if not triggered and not gaps:
        gaps.append("没有任何 workflow 监听 `v*` tag ⇒ 「打 tag 就自动出 Release」没有产地")
    return gaps


#: `actions/setup-python` 真认识的缓存后端（其余的值它读不懂，只念一句 warning）。
#: 这份清单的产地是**实测读数**，不是文档印象：作者从 Actions 日志里念出来的那一句
#: `Caching for 'uv' is not supported` 是这里的一条证据；另一条是 v5 与 v7 的 `action.yml` 里
#: `inputs.cache.description` 那句 `Supported values: pip, pipenv, poetry`（2026-11-16 各拉过一次，
#: 两个 major 一模一样 ⇒ 这张表不按 major 分）。
#: ⚠️ 上一版这里写的是 `("pip","pipenv","npm","yarn","pnpm")`——那是**文档印象**（node 系那几个
#: 早就不在 setup-python 这一侧，缓存 node 依赖是 `actions/setup-node` 的活），错的方向是**双向**的：
#: `cache: poetry` 会被冤枉成死配置（判据红在自己的道理上，下场是这句道理被人删掉），
#: 而 `cache: pnpm` 会被放绿——恰恰是这条判据生下来要抓的那个形状。
#: 如果哪天 setup-python 真实现了 uv/poetry 之外的东西，这条会偏红：那时候按实测改这张表，
#: 不要删判据（偏红看得见，偏盲看不见）。
_SETUP_PYTHON_CACHE_BACKENDS = ("pip", "pipenv", "poetry")


def workflow_dead_cache_gaps(repo_root: Path) -> List[str]:
    """`.github/workflows/*.yml` 里有没有**写了但不生效**的缓存配置（v6.3）。

    为什么这属于"交付通路形状"而不属于性能微调：这类配置的失败方式是**不失败**。
    这一步照样绿、包照样装、退出码 0，而日志里那一行是 warning（没人会去 grep 它）。
    于是盘上留下的是两句同时成立的话："我们缓存了 uv"（那两行 yml 说的）与
    "从来没有缓存过任何东西"（那次运行的实际耗时说的）。
    ⇒ 与"缓存键由谁决定"这件事同一个产地只有一个：uv 用 `astral-sh/setup-uv` 的
      `enable-cache`，node 用 `actions/setup-node` 的 `cache`。别的组合都是死配置。

    切法与 `windows_workflow_gaps` 同一条律：**按步骤切**（每个 `- uses:` 一段），
    只在段内判，注释行不进判据（判据不许红在它自己写的道理上）。
    """
    wf_dir = repo_root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    gaps: List[str] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        lines = [ln for ln in yml.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith("#")]
        blocks: List[List[str]] = []
        current: Optional[List[str]] = None
        for ln in lines:
            stripped = ln.strip()
            if stripped.startswith("- uses:"):
                current = [stripped]
                blocks.append(current)
            elif current is not None:
                current.append(stripped)
        for block in blocks:
            head = block[0]
            if "actions/setup-python" not in head:
                continue
            for ln in block[1:]:
                if not ln.startswith("cache:"):
                    continue
                value = ln.split(":", 1)[1].strip().strip("\"'")
                if value and value not in _SETUP_PYTHON_CACHE_BACKENDS:
                    gaps.append(
                        f"{yml.name}: `actions/setup-python` 上写了 `cache: {value}`——那个 action "
                        f"只认 {list(_SETUP_PYTHON_CACHE_BACKENDS)}，其余的值它**不实现**，只在日志里念一句"
                        "「Caching for '<x>' is not supported」。这一步照样绿、包照样装，"
                        "而那两行配置是一个字节都没缓存过的死配置："
                        "这种包管理器的缓存要由它自己的 action 管"
                        "（uv ⇒ astral-sh/setup-uv 的 enable-cache；npm/yarn/pnpm ⇒ actions/setup-node 的 cache）"
                    )
    return gaps


#: workflow 里**指向仓内文件**的那些配置参数。判的是"地址要有落点"，
#: 与 `上线地址对账` 那一族同源，只不过对象从网页换成了 CI 配置。
_CONFIG_PATH_KEYS = (
    "package_json_file", "cache-dependency-path", "cache_dependency_path",
    "python-version-file", "cache-dependency-glob",
)


def workflow_config_path_gaps(repo_root: Path) -> List[str]:
    """CI 配置里指向仓内文件的那个地址，**必须真的在那儿**（v6.3）。

    产地是第一次真跑（Windows runner，2026-11-16）红回来的那句：

        No pnpm version is specified. Please specify it by one of the following ways:
        - in the GitHub Action config with the key "version"
        - in the package.json with the key "packageManager"

    根因不是 pnpm，是**地址**：`pnpm/action-setup` 默认读 `<仓根>/package.json` 的
    `packageManager`，而仓根那份 package.json 只是统一入口（不装依赖、也不 pin pnpm；
    真正的产地是 `frontend-electron/package.json`）⇒ 那个产地它读不到，于是那一步在装依赖之前就红。
    而这一段 yml 在 mac 上**永远执行不到**——写它的人看不见，跑它的人不在。

    与 `cache: uv` 同一族：**配置写着一件它其实不会做的事**。区别是这一次它红了
    （红的比不红的好），所以顺带把另外几种"地址没有落点"也一起判掉：
      · 指向不存在文件的地址 ⇒ 红；
      · `pnpm/action-setup` 既没给 `version` 也没给一个**读得到 pnpm 的** `package_json_file` ⇒ 红，
        并把它自己那句英文原文念出来（下一次在别的仓里见到它，能一眼对上）。
    """
    wf_dir = repo_root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    gaps: List[str] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        lines = [ln for ln in yml.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith("#")]
        # 按步骤切：一个步骤从 `- uses:` / `- name:` 起，到下一条同级起头为止
        starts = [i for i, ln in enumerate(lines)
                  if ln.strip().startswith(("- uses:", "- name:"))]
        starts.append(len(lines))
        for a, b in zip(starts, starts[1:]):
            step = lines[a:b]
            head = step[0].strip()
            body = [ln.strip() for ln in step[1:]]
            for key in _CONFIG_PATH_KEYS:
                for j in range(1, len(step)):
                    stripped = step[j].strip()
                    if not stripped.startswith(key + ":"):
                        continue
                    indent = len(step[j]) - len(step[j].lstrip())
                    inline = stripped.split(":", 1)[1].strip()
                    values: List[str] = []
                    if inline and inline not in ("|", ">"):
                        values = [inline.strip("'\"")]
                    else:
                        for nxt in step[j + 1:]:
                            if not nxt.strip():
                                continue
                            if (len(nxt) - len(nxt.lstrip())) <= indent:
                                break
                            values.append(nxt.strip().strip("'\""))
                    for v in values:
                        if not v or "*" in v or v.startswith("http"):
                            continue          # glob 与 URL 不是"某个存在的文件"那种地址
                        if not (repo_root / v).exists():
                            gaps.append(
                                f"{yml.name}: `{key}: {v}` 指向的文件在仓里不存在 ⇒ "
                                "这一步在 runner 上读到的就是「没有这个东西」，而在本机永远不会被执行到"
                            )
            if "pnpm/action-setup" in head:
                has_version = ""
                for x in body:
                    if x.startswith("version:"):
                        has_version = x.split(":", 1)[1].strip().strip("'\"")
                pkg = ""
                for x in body:
                    if x.startswith("package_json_file:"):
                        pkg = x.split(":", 1)[1].strip().strip("'\"")
                declared_pm = ""
                target = repo_root / (pkg or "package.json")
                if target.is_file():
                    try:
                        declared_pm = str(json.loads(target.read_text(encoding="utf-8"))
                                          .get("packageManager") or "")
                    except (OSError, ValueError):
                        declared_pm = ""
                if not has_version:
                    if not pkg:
                        gaps.append(
                            f"{yml.name}: `pnpm/action-setup` 没给 `version`，也没给 `package_json_file` ⇒ "
                            "它只会在**仓根**找 packageManager，而仓根那份 package.json 只是入口、"
                            "不 pin 版本（backend 与两个前端各自独立、没有 pnpm workspace）。"
                            "runner 上念回来的是「No pnpm version is specified」"
                        )
                    elif not target.is_file():
                        continue        # 上面那条"地址没有落点"已经报过，不重复念
                    elif not declared_pm.startswith("pnpm"):
                        gaps.append(
                            f"{yml.name}: `package_json_file: {pkg}` 里没有 pnpm 的 "
                            "`packageManager` 字段 ⇒ 那句「No pnpm version is specified」会原样回来"
                        )
                elif declared_pm.startswith("pnpm") and has_version not in ("latest", "*"):
                    # 两处都写了 pnpm 的版本 = 两个家：升级时改了 packageManager 而忘了这里，
                    # CI 会继续用旧的那个号，而旧号在 packageManager 已经改过的当天就没人核对过。
                    pm_ver = declared_pm.split("@", 1)[1].split("+", 1)[0].strip()
                    if not pm_ver.startswith(has_version):
                        gaps.append(
                            f"{yml.name}: pnpm 的版本有两个家——`version: {has_version}`（这里）与 "
                            f"`packageManager: {declared_pm}`（{pkg or '仓根 package.json'}）。"
                            "留一个：产地是 package.json 的那个字段，这里只该给地址"
                        )
    return gaps


#: runner 亲口念过的「这一代 action 还绑在 Node 20 上」的台账（v6.3）。
#: 键 = `owner/repo`，值 = **实测到的第一个 `runs.using: node24` 的 major**。
#: 两个产地（都在 2026-11-16）：
#:   ① Windows runner 的 warning 原文点名三个：`actions/checkout@v4`、`actions/setup-python@v5`、
#:     `pnpm/action-setup@v4`（同一句里还说它们「being forced to run on Node.js 24」⇒ 今天不红）；
#:   ② 那份名单只列到**那次真跑到的步骤**为止（它跑死在 pnpm 那一步，后面的步骤没被加载），
#:     所以 setup-node / upload-artifact / download-artifact 的 v4 **没被念出来**，
#:     由第二个产地补上：逐个 major tag 拉一次 `action.yml` 读 `runs.using`——
#:     checkout v4=node20/v5·v6·v7=node24；setup-python v5=node20/v6·v7=node24；
#:     setup-node v4=node20/v5·v6·v7=node24；upload-artifact v4·v5=node20/v6·v7=node24；
#:     download-artifact v4·v5·v6=node20/v7·v8=node24；pnpm/action-setup v4=node20/v5·v6=node24；
#:     astral-sh/setup-uv v5·v6=node20/v7=node24。
#: 为什么记**下限**而不是"必须是这个号"：action 会继续发新 major，判 `>=` 才不会在人家发 v8 的
#: 那天红在一条好配置上（判据红在自己的道理上，那句道理第二天就被删）。
#: 为什么只登记实测过的号：凭印象加条目 = 下一版判据自己瞎掉。
#: ⚠️ 射程只在 `@v<N>` 这种浮动 major 上；钉 SHA 或分支名不在这里判（见函数里那条"读不出 major"）。
_ACTION_MIN_NODE24_MAJOR: Dict[str, int] = {
    "actions/checkout": 5,
    "actions/setup-python": 6,
    "actions/setup-node": 5,
    "actions/upload-artifact": 6,
    "actions/download-artifact": 7,
    "pnpm/action-setup": 5,
    "astral-sh/setup-uv": 7,
}

#: `uses: owner/name@ref`（浮动 major 是本仓的写法；`- ` 前缀可有可无，注释行在上游已滤掉）。
_USES_RE = re.compile(r"uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@([^\s#]+)")


def workflow_action_runtime_gaps(repo_root: Path) -> List[str]:
    """workflow 引用的 action 不许停在**实测绑在 Node 20 上**的那一代（v6.3）。

    今天它是 warning，不是红：GitHub 把那些步骤强推到 Node 24 上跑，于是那一步绿、包照出。
    本仓对"今天不红的读数"只有一种处置——**在它变红之前把它变成一条判据**。三层读数：
      · 官方 changelog（2025-09-19，2026-02-25 更新过迁移日期）写的移除点是 2026 年秋，今天已过；
      · 它给的退路（`ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION=true`）自己注明只撑到 runner
        删掉 Node 20 那天；
      · 上一代（node16 / node12）今天的形状是**硬失败**，不是 warning。
    ⇒ 不修的代价不是"日志多一行字"，是某一发**跑到一半的发布**红在 setup 那一步：
      那种红与代码无关，看起来却像交付通路坏了，而这条通路本机验证不到（见上面两格同样的话）。
    """
    wf_dir = repo_root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    gaps: List[str] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        lines = [ln for ln in yml.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith("#")]
        for name, ref in _USES_RE.findall("\n".join(lines)):
            floor = _ACTION_MIN_NODE24_MAJOR.get(name)
            if floor is None:
                continue          # 台账里没有 = 本仓没实测过它的 runs.using，不猜
            hit = re.match(r"^v(\d+)", ref)
            if hit is None:
                gaps.append(
                    f"{yml.name}: `{name}@{ref}` 的 ref 读不出 major ⇒ 这条判据对它没辙"
                    "（本仓这几处写的是浮动 major，例如 `@v7`；钉到 commit 或分支上时这里"
                    "核不了它的 runs.using，得另读一次）"
                )
                continue
            if int(hit.group(1)) < floor:
                gaps.append(
                    f"{yml.name}: `{name}@{ref}` 还在绑 Node 20 的那一代——runner 上念回来的是"
                    f"「Node.js 20 is deprecated … {name}@{ref} … being forced to run on Node.js 24」："
                    f"今天是 warning（GitHub 替你强推上 Node 24），移除之后就是硬失败。"
                    f"实测第一个跑在 Node 24 的 major 是 `@v{floor}`"
                    "（逐个 major tag 读过 `action.yml` 的 `runs.using`），升上去就行"
                )
    return gaps


#: 会被"**换一台机器**"改变的文本捕获写法：`text=True` 而不给 `encoding=`。
#: 射程是整仓 tracked `.py`——因为**跑在别的机器上的不止门禁本体**：门禁在 runner 上还要跑
#: 那几套测试（`gate_test_suites`）、发布包里还带着 `backend/app/**` 给 Windows 用户跑。
_TEXT_CAPTURE_FUNCS = ("run", "check_output", "check_call", "Popen")


def subprocess_locale_decoding_gaps(repo_root: Path) -> List[str]:
    """python 里凡是把子进程输出当**文字**读的调用，都必须显式写 `encoding=` 与 `errors=`（v6.3）。

    产地是 Windows runner 那次真跑（`Run bash scripts/build-electron.sh`，2026-11-16）：
    门禁死在自己的 `_run` 上，念回来的是 `UnicodeDecodeError: 'charmap' codec can't decode
    byte 0x81` + `AttributeError: 'NoneType' object has no attribute 'strip'`，
    而它本来要报的那条病灶一个字都没出来（见 `_capture` 的注释）。
    **本机照不出来**：`text=True` 不写 encoding 时用的是这台机器的默认编码，
    mac 上那个默认恒是 UTF-8 ⇒ 同一段代码在 mac 上跑一万次都不会红。
    ⇒ 这一族的判据只能是**形状判**（写没写那两个关键字），与今天这台机器的编码无关。

    为什么两个关键字都要：只给 `encoding="utf-8"` 仍会在"对方写的不是 UTF-8 字节"时崩
    （`errors` 默认 `strict`）；那一步崩掉之后，读数仍然会丢。
    `errors` 给 `strict` 也算红——它与不写是同一件事。
    bytes 模式（不 `text`）不在射程里：它不解码，也就不受这台机器的默认编码影响。

    扫描面是 `_scanned_python` 那一份：`.py` **加上 `.sh` 里内嵌的那几段 python**
    （第七次真跑之后补的——`scripts/mirror_to_github.sh` 里就有一处 `text=True` 没写 encoding，
    它跑的正是"把镜像推给 CI"这一步，只扫 `.py` 时这一格对它整个是瞎的）。
    """
    units, unreadable, blocked = _scanned_python(repo_root)
    if blocked:
        return blocked

    gaps: List[str] = []
    for rel, tree, base in units:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            fname = getattr(func, "attr", None)
            owner = getattr(getattr(func, "value", None), "id", "")
            if fname not in _TEXT_CAPTURE_FUNCS or owner != "subprocess":
                continue
            kws = {k.arg: k for k in node.keywords if k.arg}
            textual = any(
                _kw_is_true(kws[key]) for key in ("text", "universal_newlines") if key in kws
            )
            if not textual:
                continue
            missing = [key for key in ("encoding", "errors")
                       if key not in kws or kws[key].value is None]
            if missing:
                gaps.append(
                    f"{rel}:{node.lineno + base - 1}: `subprocess.{fname}(...)` 把输出当文字读却没写 "
                    f"{missing} ⇒ 它用的是**这台机器的默认编码**：mac 上恒是 UTF-8（所以本机照不出），"
                    "Windows runner 上是 cp1252（那次真跑就是死在这里，红话变成一句 Python 栈）。"
                    "本文件里现成的正路是 `_capture()`"
                )
    if unreadable:
        gaps.append(
            f"这几个 python 读不出 AST ⇒ 这一格对它们没辙（不等于「它们没问题」）：{unreadable[:6]}"
        )
    return gaps


def _kw_is_true(keyword: ast.keyword) -> bool:
    """`text=True` 才算；`text=flag` 这种读不出的一律**当真的**判（偏严不静默）。"""
    value = keyword.value
    if isinstance(value, ast.Constant):
        return bool(value.value)
    return True


#: shell 里内嵌 python 的写法。实测全仓只有一种：`"$PY" -c "…"`
#: （`git ls-files -- "*.sh"` 那 15 个脚本里只有 `scripts/mirror_to_github.sh` 用 python，零 heredoc）。
#: ⚠️ 取的是**成对双引号**之间那一段：块里再出现一个双引号就会截断，而截断出来的东西
#: 大概率解不成 AST ⇒ 走下面 `unreadable` 那一格**念出来**，不许静默当成干净。
_PY_INLINE_RE = re.compile(r'''\$\{?PY\}?["']?\s+-c\s+"(.*?)"''', re.DOTALL)


def _py_units(rel: str, text: str) -> List[Tuple[str, int]]:
    """把一个文件折成若干「(python 源码, 这段在原文件里的起始行号)」。

    `.py` 就是整份；`.sh` 取的是里面内嵌的那几段 python。
    **为什么判据要看见 shell 里的那几段**：它们与 `.py` 里的同形代码受**同一台机器**的
    默认编码摆布，而 `scripts/mirror_to_github.sh` 里真躺着一处
    `json.load(open(sys.argv[1]))` 与一处 `subprocess.run(..., text=True)`——
    只扫 `.py` 就是给这一族留一个刚好没人看的洞（本仓"没人走的通路等于没有那条通路"的反面：
    **没人扫的射程等于没有那条判据**）。
    """
    if not rel.endswith(".sh"):
        return [(text, 1)]
    return [(m.group(1), text[:m.start(1)].count("\n") + 1)
            for m in _PY_INLINE_RE.finditer(text)]


def _scanned_python(repo_root: Path) -> Tuple[List[Tuple[str, Any, int]], List[str], List[str]]:
    """这一族的扫描面：`(可解析的 python 单元 (相对路径, AST, 起始行), 解不出 AST 的文件, 起手就红的话)`。

    第三种返回值是"扫描面本身坏了"那种红（`git ls-files` 没跑起来、仓里一个文件都没有）：
    本仓那条律——**扫描面为空不算通过**——每次都必须在读数里说得出口。
    """
    listed = _capture(["git", "ls-files", "-z", "--", "*.py", "*.sh"], cwd=repo_root)
    if listed.returncode != 0:
        return [], [], [f"`git ls-files` 没跑起来 ⇒ 这一格的扫描面是空的："
                        f"{listed.stderr.strip()[:200]}"]
    names = [n for n in listed.stdout.split("\0") if n.strip()]
    if not names:
        return [], [], ["扫描面里一个 `.py` 与 `.sh` 都没有 ⇒ 这条判据什么都没看到，不算通过"]

    units: List[Tuple[str, Any, int]] = []
    unreadable: List[str] = []
    for rel in names:
        path = repo_root / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable.append(rel)
            continue
        for code, base in _py_units(rel, text):
            if not code.strip():
                continue
            try:
                units.append((rel, ast.parse(code), base))
            except (SyntaxError, ValueError):
                # `.sh` 里那一段被引号截断时也走到这里：念出来，不许静默当成干净。
                # ⚠️ 只有 `.sh` 才带"第 N 行起的那一段"那个尾巴——一个 `.py` 解不出来就是
                # **整个文件**解不出来（实测撞过一次：正在编辑 `release_gate.py` 时跑测试，
                # 读到半份文件 ⇒ 报成"第 1 行起的那一段"，念起来像是判据在指一段 shell）。
                unreadable.append(f"{rel}(第 {base} 行起的那一段)" if rel.endswith(".sh") else rel)
    return units, unreadable, []


#: 把**文字**读进来或写出去的那几个出口 → `encoding` 在第几个位置参数上。
#: 不在射程里的：bytes 那一族（`mode` 带 `b`、`read_bytes`/`write_bytes`）—— 它们不解码，
#: 也就不受这台机器的默认编码摆布；判进去只会换来一句"那我把整条判据关掉"。
_TEXT_IO_ENCODING_POS = {"open": 3, "read_text": 0, "write_text": 1}


def text_io_without_encoding_gaps(repo_root: Path) -> List[str]:
    """`.py`（含 `.sh` 里内嵌的那几段）把文字读进来或写出去时，必须写明 `encoding=`（v6.3）。

    产地是第七次真跑（Windows runner）点名念回来的三条同根红：

        tests/test_conflict_delete.py×3｜UnicodeDecodeError: 'charmap' codec can't decode byt…

    **本机照不出来**，理由与 `_capture` 那一格一模一样：`open()` 不带 encoding 时用的是
    `locale.getpreferredencoding()`，mac 上它恒是 UTF-8，同一段代码在本机跑一万次都不会红；
    Windows runner 的英文区域是 cp1252 ⇒ 读到本仓那些 UTF-8 中文文件就当场炸。
    ⇒ 判据只能是**形状判**（那个关键字写没写），与今天这台机器的编码无关。

    为什么这一族不能像上一次那样"由门禁替子进程把编码设成 UTF-8"糊过去：
    那次改的是 **stdio**（`_CHILD_ENV` 只钉 `PYTHONIOENCODING`），为的就是让这一族的读数
    在这台机器上**继续红得出来**。真把 PEP 540 的 UTF-8 模式打开，这三条就静默了，
    而病还在源码里——那是"抹读数"，不是修病灶（同一条律见 `_CHILD_ENV` 的注释）。

    `encoding=None` 显式写出来也算红：它与不写是同一件事（拿这台机器的默认去解）。
    带 `**kwargs` 的调用读不出 encoding ⇒ **当没写判**（偏严不静默，与 `_kw_is_true` 同一条取向）。
    """
    units, unreadable, blocked = _scanned_python(repo_root)
    if blocked:
        return blocked

    gaps: List[str] = []
    for rel, tree, base in units:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) \
                else getattr(node.func, "id", "")
            # 第三种形状（第九次真跑）：把**文字**交给子进程的 stdin，却让这台机器决定行尾。
            # `text=True` / `encoding=` 时 Python 把 stdin 包成 `TextIOWrapper(newline=None)`，
            # 而 `newline=None` 在**写**那一头的语义是"`\n` 换成 os.linesep"⇒ Windows 上
            # 喂给 `git check-ignore --stdin` 的每行末尾多一个 `\r`，git 把它当带 CR 的文件名 ⇒
            # 一条规则都不命中，而判据读成"没有文件打脸"。本机恒不成立（mac 的 linesep 就是 `\n`）。
            if name in ("run", "Popen", "check_output", "check_call") and any(
                    k.arg == "input" for k in node.keywords):
                kws = {k.arg: k.value for k in node.keywords if k.arg}
                textish = any(k.arg in ("text", "universal_newlines", "encoding") for k in node.keywords)
                given = kws.get("input")
                as_bytes = isinstance(given, ast.Call) and (
                    getattr(given.func, "attr", "") == "encode"
                    or getattr(given.func, "id", "") in ("bytes", "bytearray")) \
                    or (isinstance(given, ast.Constant) and isinstance(given.value, bytes)) \
                    or (isinstance(given, ast.IfExp) and any(
                        isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "encode"
                        for c in (given.body, given.orelse)))
                if textish and not as_bytes:
                    gaps.append(
                        f"{rel}:{node.lineno + base - 1}: `{name}(…, input=…)` 在**文字模式**下把文字"
                        "交进子进程的 stdin，却没自己编码 ⇒ 行尾由这台机器决定（`newline=None` 写的时候"
                        "把 `\\n` 换成 `os.linesep`）：mac 上照不出来，Windows 上 git/bash 收到的是带 "
                        "`\\r` 的一行 ⇒ 规则不命中、脚本认不出，而读数看起来是『没有问题』。"
                        "出路二选一：`input=text.encode(\"utf-8\")`（门禁 `_capture` 就是这个写法），"
                        "或者干脆别开文字模式、自己按 UTF-8 解输出"
                    )
                    continue
            if name not in _TEXT_IO_ENCODING_POS:
                continue
            if (name == "open" and isinstance(node.func, ast.Attribute)
                    and getattr(node.func.value, "id", "") != "io"):
                continue                       # `zipfile.open(...)` 之类不是 builtin 的 open
            kws = {k.arg: k for k in node.keywords if k.arg}
            declared = kws.get("encoding")
            if declared is not None and not (
                    isinstance(declared.value, ast.Constant) and declared.value.value is None):
                continue
            if len(node.args) > _TEXT_IO_ENCODING_POS[name]:
                continue                       # encoding 走的是位置参数，不是没写
            mode = "r"
            if name == "open":
                mode_kw = kws.get("mode")
                mode_node = mode_kw.value if mode_kw is not None \
                    else (node.args[1] if len(node.args) > 1 else None)
                if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
                    mode = mode_node.value
                if "b" in mode:
                    continue                   # bytes 模式不解码 ⇒ 不受默认编码摆布
            how = f"`open(…, mode={mode!r})`" if name == "open" else f"`{name}()`"
            gaps.append(
                f"{rel}:{node.lineno + base - 1}: {how} 把**文字**按这台机器的默认编码读/写，"
                "没写 `encoding=` "
                "⇒ 用的是 `locale.getpreferredencoding()`：mac 上恒是 UTF-8（所以本机永远照不出），"
                "Windows runner 的英文区域是 cp1252 ⇒ 读本仓那些 UTF-8 中文文件当场 "
                "`UnicodeDecodeError: 'charmap' codec can't decode byte`（第七次真跑那三条红的原文）。"
                '出路只有补上那一个关键字：`encoding="utf-8"`'
            )
    if unreadable:
        gaps.append(
            f"这些 python 读不出 AST ⇒ 这一格对它们没辙（不等于「它们没问题」）：{unreadable[:6]}"
        )
    return gaps


#: 台账键的唯一形状：`"<工具>:<仓内相对路径（`/` 分隔>）|<规则码>"`。
#: 产地是第四次真跑（Windows runner，2026-11-16）念回来的那 64 行"台账 0 → 现在 N"：
#: 键里的路径出来是 `frontend-electron\src\api\client.ts`（Windows 的 `str(Path)`），
#: 而台账在 mac 上写成 `frontend-electron/src/api/client.ts` ⇒ 一条都对不上，
#: 棘轮把每一条都读成"新增"，红话说的是"lint 台账被突破"，真实的病是**分隔符**。
_LEDGER_KEY_RE = re.compile(r"^(ruff|eslint):([^|]+)\|(\S.+)$")


#: 前端那几处"读源码的封条"把绝对路径折成 `src` 之下的相对名时用的形状：
#: `.slice(<某个带 ROOT 的锚>.length)` 之后**必须立刻折分隔符**（`.split('\\').join('/')` 或 `.replace`）。
#: 第七次真跑（Windows runner）在这把尺子下红了四条：
#: `not ok 1 - /api/project/normalize-punctuation 在 src 下只住在 api/project.api.ts`、
#: `not ok 11 - 封条：身份号→念法只有一个产地`、`not ok 1 - \`chapter_\` 那个补零形状只在…`、
#: `not ok 47 - 封条：路径只有一个构造点、回执键逐字对后端`。
#: 病根同一个：`fileURLToPath` 交出来的是**这台机器**的分隔符，而封条拿它跟
#: `'lib/chapterRef.ts'` 这类 posix 字面量比对、并用它排除"产地自己"⇒
#: Windows 上排除失效、比对恒假，"只有一个产地"被读成"长出了第二个"。
#: ⚠️ 只认**名字里带 `ROOT` 的那个锚**，不认一切 `.slice(X.length)`：
#: 后者在 TS 里是"剥前缀"的常规写法，实测本仓另有两处正是这个用途且与路径无关
#: （`CharacterRelationshipGraph.tsx:116` 剥 `GHOST_PREFIX`、`select.tsx:366` 切数组）。
#: 把它们一起抓进来就是按误报判，而误报的下一步一定是放宽判据（本仓那条老律）。
#: ⚠️ 这一条用正则而不用 AST：门禁没有 JS 解析器，而这里要钉的是一个**文本形状**
#: （与 `shell_variable_swallow_gaps` 同一条取向：抓形状，不为此装一套解析器）。
_TS_SLICE_RE = re.compile(
    r"\.slice\(\s*\w*ROOT\w*\.length\s*\)(?!\s*\.(?:split|replace)\s*\()"
)


#: ④ 的字面量形状：**只由路径字符组成**，且那个 `/` 前面还有一个路径字符（=段边界）。
#: 前者把 `"1/1 = 100.0%"`、`"已理解 0/3 章"` 这类文案排除在外，后者把 `"/ws-agent"` 这类
#: **路由**排除在外（路由住在源码里，与机器无关，判它就是把尺子红在自己写的道理上）。
_PATHISH_CHARS_RE = re.compile(r"[A-Za-z0-9_.\-@+/]+")
_PATHISH_BOUNDARY_RE = re.compile(r"[A-Za-z0-9_.\-@+]/")


def _pathish_literal(node: ast.AST) -> Optional[str]:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return None
    value = node.value
    if _PATHISH_CHARS_RE.fullmatch(value) is None or _PATHISH_BOUNDARY_RE.search(value) is None:
        return None
    return value


#: ④ 的另一半必须**证得出跟路径有关**：不是"任何 `str(...)`"。
#: 第一版就按"任何 `str(x)`"判，实测在全仓抓到 3 条，全部与分隔符无关
#: （`"pro/monthly" in str(exc.value.detail)` 这类**读异常消息**的断言）——那是按误报在跑，
#: 而误报的下一步一定是放宽判据（本仓那条老律）。现在只认三种来源：路径族调用、
#: 名字说到"交一批文件/路径"的函数（`_own_py_files()` 那种），以及由这两者喂出来的名字。
#: 够不着的地方就是漏；漏的方向是"少喊一次"，不是"多喊一次"。
_PATH_SOURCE_RE = re.compile(
    r"rglob\(|\.glob\(|glob\.|iterdir\(|os\.walk\(|listdir\(|Path\(|relative_to\(|"
    r"os\.path\.|\.parent\b|\.resolve\(|\.cwd\(|__file__|\b\w*ROOT\w*\b"
)


def _expr_text(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except (AttributeError, ValueError, TypeError):
        return ""


def _file_producer_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    name = (node.func.attr if isinstance(node.func, ast.Attribute)
            else getattr(node.func, "id", "")) or ""
    name = name.lower()
    return name in ("files", "paths", "dirs") or name.endswith(("_files", "_paths", "_dirs"))


def _produces_paths(node: ast.AST, path_names: Set[str]) -> bool:
    if isinstance(node, ast.Name) and node.id in path_names:
        return True
    if _file_producer_call(node):
        return True
    return bool(_PATH_SOURCE_RE.search(_expr_text(node)))


def _str_of_a_path(node: ast.AST, path_names: Set[str]) -> bool:
    return (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "str"
            and len(node.args) == 1 and _produces_paths(node.args[0], path_names))


def _scope_nodes(scope: ast.AST):
    """这个作用域**自己的**节点：不钻进嵌套的 `def` / `class`（那些各自有自己的作用域）。

    为什么要分作用域：`rel = str(p)` 与 `if "/tests/" in rel` 只在同一个作用域里才谈得上"那一半是机器"。
    不分层还会让同一条比对被 Module 与 FunctionDef 各报一次。
    """
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _assigned_names(node: ast.AST) -> Set[str]:
    targets = ([node.target] if isinstance(node, ast.AnnAssign) else list(node.targets)) \
        if isinstance(node, (ast.Assign, ast.AnnAssign)) else []
    return {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}


def _separator_literal_gaps_in_tree(rel: str, tree: ast.AST, base: int) -> List[str]:
    """④ 的一条比对：带段边界的 `/` 字面量 × 这台机器交出来的那串路径。

    ⚠️ 一条**实测过的漏**：把字面量存进一个常量表再 `any(seg in rel for seg in _TABLE)`，
    这一格就看不见它（比对的两半都成了名字）。变异实测是这样量出来的：
    把 `test_module_imports._is_exempt_from_repo_scan` 改回 `rel = str(p)` 那一版，
    门禁读数 0 条、**而本仓那条封条红了**——所以这个形状由产地自己的封条守着（它是唯一
    真的会把 Windows 形状搬进来跑的一处），这一格守的是"字面量写在比对里"那种。
    要补这一格得让 AST 认常量表，那是下一个决定，不是这条红逼出来的。
    """
    found: List[str] = []
    scopes: List[ast.AST] = [tree]
    scopes += [n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    for scope in scopes:
        nodes = list(_scope_nodes(scope))
        path_names: Set[str] = set()
        tainted: Set[str] = set()
        for node in nodes:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                names = _assigned_names(node)
                value = getattr(node, "value", None)
                if value is None:
                    continue
                if _produces_paths(value, path_names) or _str_of_a_path(value, path_names):
                    path_names |= names
                if _str_of_a_path(value, path_names):
                    tainted |= names
            elif isinstance(node, (ast.For, ast.AsyncFor)) and _produces_paths(
                    node.iter, path_names):
                path_names |= {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}

        for node in nodes:
            how = left = right = None
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(
                    node.ops[0], (ast.In, ast.NotIn)):
                left, right, how = node.left, node.comparators[0], "in"
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in ("startswith", "endswith") and len(node.args) == 1:
                left, right, how = node.func.value, node.args[0], node.func.attr
            if how is None:
                continue
            for lit_side, val_side in ((left, right), (right, left)):
                lit = _pathish_literal(lit_side)
                if lit is None:
                    continue
                if not (_str_of_a_path(val_side, path_names)
                        or (isinstance(val_side, ast.Name) and val_side.id in tainted)):
                    continue
                found.append(
                    f"{rel}:{node.lineno + base - 1}: `{lit!r} {how} …` 的那一半是"
                    f"**这台机器交出来的那串路径**（`str(路径)` 或它在本作用域喂出来的名字）"
                    f"——`str()` 的分隔符跟着机器走（mac `/`、Windows `\\`），于是这句比对在"
                    "Windows 上恒假 ⇒ 拿它做**豁免**就豁免当场失效、拿它做过滤就整格空转，"
                    "而 mac 这一侧永远绿。第八次真跑（Windows runner）那两条 "
                    "`tests/test_module_imports.py` 红就是这么来的（`['backend\\\\tests\\\\t…`）。"
                    "出路二选一：要么比之前先把形状折了（`p.as_posix()`），"
                    "要么干脆按段判「`tests` in p.parts」——`PurePath.parts` 与机器无关"
                )
    return found


def path_key_separator_gaps(repo_root: Path) -> List[str]:
    """不许把**这台机器的路径形状**当成"一个字符串"交出去（v6.3，四条形状判）。

    产地有两次真跑、三个面，同一个病：

    ① 第六次真跑（Windows runner）：后端套件 `156 failed, 2281 passed, 20 errors`，
       样本那两行念的是 `ValueError: 不是受保护的作者资产落点，不该走这条防线: 'conflicts'`。
       病在 `PurePosixPath(str(relative)).parts`：那个 `str(relative)` 在 Windows 上是
       `.novelai\\world_bible\\conflicts.json`，而 `PurePosixPath` **不认反斜杠是分隔符** ⇒ 整串一段 ⇒
       前缀比对恒假 ⇒ "覆盖前留底"那条防线在 Windows 上每一次都认不出落点，而 mac 全绿。
    ② 第七次真跑（同一台 runner，红会自己点名之后）念回来的五组各自一句：
           AssertionError: {'langgraph_agent\\transcript.py': 1 …}   # tests/test_asset_changes.py
           AssertionError: 格式名出现了第二个产地                    # tests/test_asset_label.py
           AssertionError: 改法的形状长出第二个…                     # tests/test_asset_proposal.py
           AssertionError: 埋点入口长出了第…                         # tests/test_author_decisions.py
           AssertionError: 拿身份证号（身份号…                       # tests/test_chapter_numbering.py×2
       五条红说的是同一件事：**封条的键是这台机器产的**。它们都写成
       `found[str(py.relative_to(APP))] = n`，键在 mac 上是 `langgraph_agent/transcript.py`、
       在 Windows 上是 `langgraph_agent\\transcript.py` ⇒ 与那些 posix 字面量永远对不上 ⇒
       判据把"只有一处产地"读成"长出了第二处"。**病不在测试严，在键与机器有关。**
    ③ 同一次前端那一栏（`npm run test:lib`）念回的四条 `not ok` —— 那三条封条住在 TS 里，
       形状是 `.slice(SRC_ROOT.length)`：`fileURLToPath` 给的是这台机器的分隔符，
       而封条拿这个相对名与 `'api/project.api.ts'` 这类 posix 字面量逐字比、
       还要用它排除"产地自己"⇒ Windows 上排除失效、比对恒假。尺子见 `_TS_SLICE_RE`。
    ④ 第八次真跑（同一台 runner）`tests/test_module_imports.py×2`：
           AssertionError: 这些代码把别人机器的路径当成写入/连接落点：['backend\\tests\\t…
       那一格豁免写的是 `rel = str(p)` + `if "/tests/" in rel`。它与 ② 是同一个病，
       **形状却不同**：这里没有 `relative_to`，`str()` 的结果先落进了一个名字 ——
       所以 ② 抓不到它，而它红的是「**豁免条件**带了这台机器的分隔符」：
       Windows 上 `str(p)` 全是 `\\` ⇒ 那两个 `/` 一个都对不上 ⇒ 豁免当场失效 ⇒
       测试里那些"输入样本"被当病灶抓走。豁免也是判据的一部分，它瞎了就是整格瞎了。
       尺子见 `_separator_literal_gaps_in_tree`（刻意窄：只认字面量像路径片段、
       另一半是 `str(…)` 或它在本作用域喂出来的名字；不判 `==`、不判 f-string 里
       `{x.relative_to(y)}` 那种**给人看的那一句**——显示层按本机形状展示是合法的）。

    四条形状的出路是同一条：路径串一律 `as_posix()`／`split('\\').join('/')`
    （需要宽容的边界再显式折分隔符，见 `assets._relative_parts`）。
    为什么不给"给人看的那一句"留例外：`str(X.relative_to(Y))`
    在本仓的 54 处**全部**流进了键、集合、`sorted()`、工具入参或落盘的读数里
    （逐处看过，出处就写在上面那两条红里）；真要按本机形状展示给作者，那是显示层的事，
    显示层自己换分隔符，比在这里开一张"哪些机器形状是合法的"名单便宜——
    那张名单只会变成下一个"例外吞掉判据"的地方（台账键那一条同律）。
    """
    units, unreadable, blocked = _scanned_python(repo_root)
    # `blocked`（扫描面本身坏了）**不当场返回**：③ 量的是另一批文件，它那一半的
    # "扫描面空了"也必须一起念出来，否则一次只能看见一半的瞎。
    gaps: List[str] = list(blocked)
    for rel, tree, base in units:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            line = node.lineno + base - 1
            # ① `PurePosixPath(str(...))`：把 OS 形状当 posix 读
            if getattr(node.func, "id", None) == "PurePosixPath":
                for arg in list(node.args) + [k.value for k in node.keywords]:
                    if isinstance(arg, ast.Call) and getattr(arg.func, "id", None) == "str":
                        gaps.append(
                            f"{rel}:{line}: `PurePosixPath(str(...))` 把**这台机器的路径形状**"
                            "当 posix 读 ⇒ Windows 上那个 `str(...)` 是反斜杠那一串，而 PurePosixPath "
                            "不认 `\\` 是分隔符：整串变成一段，任何按段的比对当场恒假（mac 恒是 `/`，"
                            "所以本机永远绿）。出路：生产端用 `as_posix()`，"
                            "或者像 `world_bible/assets._relative_parts` 那样显式把两种分隔符都折开"
                        )
            # ② `str(<X>.relative_to(<Y>))`：这台机器的形状被当成了一个身份
            if getattr(node.func, "id", None) == "str" and len(node.args) == 1:
                inner = node.args[0]
                if isinstance(inner, ast.Call) and getattr(inner.func, "attr", None) == "relative_to":
                    gaps.append(
                        f"{rel}:{line}: `str(….relative_to(…))` 把**这台机器的分隔符**当成了那个字符串"
                        "——它在 mac 上是 `/`、在 Windows 上是 `\\` ⇒ 做键就两个键、做比较就恒假、"
                        "喂给 git 这类按 `/` 说话的工具就读不到。第六次真跑那 156 条与第七次真跑"
                        "那五组点名（`{'langgraph_agent\\transcript.py': 1}`）都出在这一行上。"
                        "出路：`.relative_to(…).as_posix()`（要给人看本机形状的，在显示层自己换）"
                    )
        # ④ 带段边界的 `/` 字面量 × 这台机器交出来的字符串（形状与刻意窄在哪里见
        # `_separator_literal_gaps_in_tree` 上方那三条注释）。
        # ⚠️ 它按**作用域**走，一次一个文件——挂进上面那条逐节点的循环里就是 O(节点数²)，
        # 实测全仓扫到十几分钟不返工（本仓那条律：慢到没人跑的判据等于没有那条判据）。
        gaps.extend(_separator_literal_gaps_in_tree(rel, tree, base))
    # ③ 前端"读源码的封条"里那条 slice：`fileURLToPath` 出来的形状是这台机器的，
    #    折分隔符必须紧跟在 slice 后面（形状与理由见 `_TS_SLICE_RE`）。
    #    这一条不走 `_scanned_python`：那一份只收 python，而这里量的本来就是 TS。
    listed_ts = _capture(["git", "ls-files", "-z", "--", "*.ts", "*.tsx"], cwd=repo_root)
    if listed_ts.returncode != 0:
        gaps.append(f"`git ls-files` 没跑起来 ⇒ 第③条的扫描面是空的："
                    f"{listed_ts.stderr.strip()[:200]}")
    else:
        ts_names = [n for n in listed_ts.stdout.split("\0") if n.strip()]
        if not ts_names:
            gaps.append("扫描面里一个 `.ts` / `.tsx` 都没有 ⇒ 第③条什么都没看到，不算通过")
        for rel in ts_names:
            try:
                text = (repo_root / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                gaps.append(f"{rel}: 读不出来 ⇒ 第③条对它没辙（不等于「它没问题」）")
                continue
            for num, line in enumerate(text.splitlines(), 1):
                if _TS_SLICE_RE.search(line):
                    gaps.append(
                        f"{rel}:{num}: `.slice(<根>.length)` 把**这台机器的路径分隔符**直接交了出去"
                        "——`fileURLToPath` 在 Windows 上给的是 `\\`，而前端这些「读源码的封条」拿这个"
                        "相对名与 `'lib/chapterRef.ts'` 这类 posix 字面量比对、并用它排除产地自己 ⇒ "
                        "第七次真跑那四条 `not ok`（`只有一个产地` / `只住在 api/project.api.ts`）"
                        "全部是这么来的。出路：紧跟一次折符 "
                        "`.split('\\\\').join('/')`（本仓三处现成的 `relOf()` 就是这个写法）"
                    )
    if unreadable:
        gaps.append(
            f"这些 python 读不出 AST ⇒ 这一格对它们没辙（不等于「它们没问题」）：{unreadable[:6]}"
        )
    return gaps


def ledger_key_shape_gaps(repo_root: Path,
                          baseline_path: Optional[Path] = None) -> List[str]:
    """`lint_baseline.json` 里每一条键都必须是**与机器无关**的那个形状（v6.3）。

    为什么这属于交付通路而不是台账卫生：台账是**跨机器比对的唯一身份**。
    一条带 `\\`、盘符、绝对路径或 `..` 的键，在写出它的那台机器上"看起来没问题"
    （`--update` 当场就把它固化进台账），到另一台机器上就变成 64 条假的新增。
    ⚠️ 而它最贵的地方不是那次假红，是假红**引来的修法**：有人对着"台账被突破"执行 `--update`，
    Windows 形状的键就进了台账，从此 mac 这一侧每一条真债都读成"新增"而没人再看——
    棘轮就这么被一次看起来很合理的操作掏空（本仓那条"台账不许手工加条目"防的就是同一件事）。
    所以这一格判的是**键本身**，与它出自哪台机器无关；`repo_relative()` 负责生产，
    这一格负责在有人把生产改回去的时候**当场拦住**。
    """
    path = baseline_path or BASELINE_PATH
    if not path.is_file():
        return [f"没有台账文件：{path} ⇒ 键的形状无从可判（台账本身是棘轮的唯一身份）"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"台账读不出来：{path}（{exc}）⇒ 不许当一个空台账继续"]
    counts = data.get("lint") or {}
    if not counts:
        return [f"台账里一条键都没有：{path} ⇒ 扫描面为空不算通过"]

    gaps: List[str] = []
    bad: List[str] = []
    for key in sorted(counts):
        match = _LEDGER_KEY_RE.match(key)
        if match is None:
            bad.append(key)
            continue
        location = match.group(2)
        if ("\\" in location or location.startswith("/") or "://" in location
                or re.match(r"^[A-Za-z]:", location)
                or any(part == ".." for part in location.split("/"))):
            bad.append(key)
    if bad:
        gaps.append(
            f"{path.name}: 这些台账键不是「与机器无关」的形状（{len(bad)} 条，前 5 条："
            f"{bad[:5]}）⇒ 它们只会在**写出它们的那台机器**上对得上号。"
            "正路是 `repo_relative()` 那一种：相对仓根 + `/` 分隔（`OUTSIDE_REPO/<文件名>` 是唯一的例外）。"
            "产地：Windows runner 上 64 条键全对不上，红话念成「lint 台账被突破」"
        )
    return gaps


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="发布门禁（打包必经）")
    parser.add_argument("--lint-only", action="store_true", help="只比 lint 台账，不跑测试套件")
    parser.add_argument("--update", action="store_true", help="把当前 lint 计数写回台账（只许变少）")
    args = parser.parse_args(argv)

    # 第一件事是**让自己说得出话**：默认编码在 Windows runner 上是 cp1252（见 `_force_utf8_stdio`），
    # 而这里每一句都要印中文与 ❌✅——先修 stdio，后面任何一条红都才有读数可念。
    _force_utf8_stdio()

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

    # 官网两格（下载链接有没有产地 / 站内地址有没有路由）：2026-12-14 起官网源码搬出了本仓
    # （`/frontend-web/` 已忽略）。这两格判的是**官网那棵树**，所以按树在不在分两种说法——
    # 不在就明说"判不了"，不许安静地绿：那会与"扫过了、没问题"长成同一句话。
    # 要把它们跑起来：`NOVELAI_WEB_ROOT=<官网 checkout> python scripts/release_gate.py`。
    if not web_tree_is_authoritative(ROOT):
        print(
            "⚠️ 官网源码不在本仓（2026-12-14 起 `/frontend-web/` 已忽略）⇒ "
            "下载链接与站内路由这两格**判不了**，不是通过。\n"
            f"   它们要对着官网那棵树跑：`NOVELAI_WEB_ROOT=<官网 checkout> python scripts/release_gate.py`"
            f"（现在找的是 {web_root_for(ROOT)}）。"
        )
    else:
        web = web_root_for(ROOT)
        gaps, page_count, link_count = web_artifact_link_scan(
            web / "src", web / "public")
        if gaps:
            print("❌ 官网写给作者的下载链接或静态资产没有产地（点下去是 404、看起来是破图）：")
            for gap in gaps:
                print("   " + gap)
            print("   要么把文件真放到 frontend-web/public/ 对应路径下，要么别放这个引用。")
            return 1
        print("✅ 官网链接与静态资产对账（安装包链接与页面引用的图片都真有产地）")
        # 零靶子要自己说出来：这一格绿过与判过是两件事（不红，理由见函数文档）
        note = web_artifact_link_note(page_count, link_count)
        if note:
            print(note)

        broken_links = web_route_link_gaps(
            web / "src", web / "src" / "router" / "index.tsx"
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
    channel_gaps = (shell_variable_swallow_gaps(ROOT) + windows_workflow_gaps(ROOT)
                    + release_tag_trigger_gaps(ROOT) + workflow_dead_cache_gaps(ROOT)
                    + workflow_config_path_gaps(ROOT) + workflow_action_runtime_gaps(ROOT)
                    + workflow_secret_delivery_gaps(ROOT)
                    + fpm_target_metadata_gaps()
                    + install_layout_hardcode_gaps(ROOT)
                    + subprocess_locale_decoding_gaps(ROOT)
                    + text_io_without_encoding_gaps(ROOT)
                    + path_key_separator_gaps(ROOT)
                    + ledger_key_shape_gaps(ROOT, BASELINE_PATH))
    if channel_gaps:
        print("❌ 交付通路形状不自洽（打包脚本与 CI 的读数对不上）：")
        for line in channel_gaps:
            print("   " + line)
        print("   这一格红的时候，后面那些绿只说明**这台机器**上没事；"
              "Windows 那一口要的恰恰是另一台机器上的读数。")
        return 1
    print("✅ 交付通路形状自洽（*.sh 的变量插值读得出值；Windows 那一步落在真 Windows 机器上"
          "且走同一条打包命令；`v*` tag 只有一条通路接着；没有写了不生效的缓存配置；"
          "CI 配置里的地址都有落点；引用的 action 不在实测绑 Node 20 的那一代；"
          "fpm 系 target 的元数据前置在这台机器上就核掉了，不留到 runner 的第 8 分钟；"
          "构建配置里没有钉死 pnpm 安装布局的路径；"
          "子进程的文字捕获都写明了编码，不靠这台机器的默认；文字读写也都写明了编码；"
          "判据用的路径串与分隔符无关；台账键与机器无关）")

    # 上面那一格管的是"仓里写的东西自不自洽"，这一格管的是"**这台机器上装的**那棵树
    # 是不是按声明装的"——两者会分家，而分家时的症状是**绿**：
    # 第十一次读数那条 prosemirror 的红我在 mac 上跑不出来，查下去是本机 node_modules
    # 还停在 hoisted 之前的 isolated 布局（`.modules.yaml` 念 `nodeLinker: isolated`），
    # 于是"前端产物构建 ✅"检验的是上一代布局，交付面用的是新一代。
    layout_gaps, layout_checked, layout_note = node_linker_layout_scan(ROOT)
    if layout_gaps:
        print("❌ 这台机器上的 pnpm 安装布局与 `.npmrc` 声明的不是同一种"
              "（前端那两格检查因此不承载证据）：")
        for line in layout_gaps:
            print("   " + line)
        return 1
    print(f"✅ 前端安装面与声明对账（核过 {layout_checked} 个包的实际布局）")
    if layout_note:
        print(layout_note)

    failed = False
    for name, code, tail in gate_test_suites():
        mark = "✅" if code == 0 else "❌"
        print(f"{mark} {name}（退出码 {code}）{'' if code == 0 else '：' + tail}")
        failed = failed or code != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
