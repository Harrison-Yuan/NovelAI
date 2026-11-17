"""全局路径常量的契约：声明了就得有人用，用了就得复用常量。

`app/core/paths.py` 曾挂着 10 个常量，其中 9 个只有 `ensure_all_dirs()` 读过：
每次启动凭空 mkdir 一堆空目录，没有任何代码往里写一个字节。BM25 更糟 ——
常量指着一个目录，服务自己重拼成进程相对路径 `./data/bm25`。日志也一样，
`Path("logs")` 从哪儿启动就落在哪儿。

共同点是"路径要么声明了没人用，要么被拼了两遍、要么跟着 CWD 漂"。
所以这里锁四件事：
1. 每个模块级常量都要有 paths.py 之外的消费者
2. 全仓不允许出现第二处 `USER_DATA_DIR + "index"` 的拼法（全局索引目录只有一个来源）
3. 全局路径常量不允许是进程相对路径
4. 日志必须落在 USER_DATA_DIR 下
"""

import ast
import re
from pathlib import Path

import app.core.paths as paths

PATHS_FILE = Path(paths.__file__).resolve()
# backend/app/core/paths.py → backend/
BACKEND_ROOT = PATHS_FILE.parents[2]
SCAN_ROOTS = ("app", "tests")


def _module_level_constants():
    """模块级大写常量名。用 AST 而不是 dir()，避免把 import 进来的名字算进来。"""
    tree = ast.parse(PATHS_FILE.read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    names.append(target.id)
    return names


def _source_files():
    """paths.py 之外的所有后端源码：paths.py 自己不算消费者。

    带上"确实扫到东西"的断言：扫描根算错会让这两个测试变成永真，
    而永真的守卫测试比没有测试更糟。
    """
    files = [
        file
        for sub in SCAN_ROOTS
        for file in (BACKEND_ROOT / sub).rglob("*.py")
        if file.resolve() != PATHS_FILE
    ]
    assert len(files) > 100, f"扫描范围不对：{BACKEND_ROOT} 下只找到 {len(files)} 个源文件"
    return files


def test_every_path_constant_has_a_consumer():
    """零消费者的常量不是"预留"，是每次启动多建一个空目录的负担"""
    constants = _module_level_constants()
    assert constants, "解析不到模块级常量，测试本身需要重写"

    consumed = set()
    for file in _source_files():
        text = file.read_text(encoding="utf-8")
        consumed.update(name for name in constants if name in text)

    orphans = sorted(set(constants) - consumed)
    assert not orphans, (
        f"app/core/paths.py 里这些常量全仓无人使用，只被 ensure_all_dirs() 凭空 mkdir：{orphans}"
    )


def test_nobody_respells_the_global_index_dir():
    """路径只允许拼一次。第二处拼法就是"常量说 A、代码写 B"的开始。"""
    # 本文件必然写着它禁止的写法，扫描时要跳过自己
    here = Path(__file__).resolve()
    respell = re.compile(r"USER_DATA_DIR[^\n]*[\"']index[\"']")
    offenders = []
    for file in _source_files():
        if file.resolve() == here:
            continue
        text = file.read_text(encoding="utf-8")
        if any(respell.search(line) for line in text.splitlines()):
            offenders.append(file.relative_to(BACKEND_ROOT).as_posix())

    assert not offenders, (
        f"这些文件在 USER_DATA_DIR 下另拼了一个全局索引目录，绕开了 paths.py：{sorted(offenders)}"
    )


def test_log_dir_lives_under_user_data_dir():
    """日志必须落在用户数据目录下，不能跟着进程 CWD 走。

    Path("logs") 意味着"从哪儿启动就写到哪儿"：桌面端由 Electron 决定 CWD，
    跑一次测试也会往 backend/logs 追加一份，两百多个日志文件就是这么攒出来的。
    """
    from app.core.settings import USER_DATA_DIR

    assert Path(paths.LOG_DIR).is_absolute()
    assert Path(paths.LOG_DIR).parent == Path(USER_DATA_DIR)


def test_no_global_artifact_uses_a_cwd_relative_path():
    """全局产物禁止写进程相对路径：BM25（./data/bm25）和日志（./logs）都栽过。

    只看模块级 *_DIR / *_ROOT / *_PATH 常量的赋值：落在项目目录下的相对名字
    （比如迁移时删的 cache/）是合法的，不该被这条规则误伤。
    """
    offenders = []
    for file in _source_files():
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if not (isinstance(target, ast.Name) and target.id.isupper()):
                    continue
                if not target.id.endswith(("_DIR", "_ROOT", "_PATH")):
                    continue
                if _is_relative_root(node.value):
                    offenders.append(f"{file.relative_to(BACKEND_ROOT)}:{node.lineno} {target.id}")

    assert not offenders, f"这些全局路径常量是进程相对的：{sorted(offenders)}"


def _is_relative_root(value: ast.expr) -> bool:
    """常量赋值是不是"从 CWD 起算"的写法"""
    if isinstance(value, ast.Constant):
        return isinstance(value.value, str) and not value.value.startswith(("/", "~"))
    if isinstance(value, ast.Call):
        first = value.args[0] if value.args else None
        # Path("logs") / os.path.join("data", "bm25")：首参是字面量就是相对的
        if isinstance(first, ast.Constant):
            return isinstance(first.value, str) and not first.value.startswith(("/", "~"))
    return False
