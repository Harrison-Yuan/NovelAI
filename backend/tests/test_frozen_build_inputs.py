"""冻结产物（PyInstaller）的输入封条 —— L0-1 第一次真跑打包炸出来的四条。

这一层的测试为什么长这样：1330 条测试全绿的那晚，`dist/` 里的产物**一条都跑不了**。
冻结态与源码态的差别不是"性能差一点"，而是三件事实的产地换了地方：

1. `.py` 不再在盘上，而在 PYZ 归档里 —— 于是任何 `Path(__file__)` 的目录遍历都会炸；
2. `importlib.import_module(动态名)` 不再被静态分析看见 —— 于是模块**压根没进包**
   （实测 `app.tools` 下 30 个模块只进了 11 个）；
3. 非 `.py` 的一方数据（prompts / data / writing_references / BPE 词表）默认**不随包** ——
   实测产物里一个 system prompt 都没有，而 Prompt Registry 只打一句 warning 就继续跑。

所以这里钉的是"两个产地必须给同一份清单"与"清单必须和盘上的树一致"，
而不是"某个函数返回值对不对"——后者在源码态一直是绿的，绿得毫无意义。
"""

import ast
import sys
import types
from pathlib import Path, PurePosixPath

import pytest

from app.tools import loader

BACKEND_DIR = Path(loader.__file__).resolve().parents[2]
APP_DIR = BACKEND_DIR / "app"
SPEC_FILE = BACKEND_DIR / "build_backend.spec"


# ═══════════════════════════════════════════════════════════
# A · 两种运行态的模块枚举必须同口径
# ═══════════════════════════════════════════════════════════

#: 一棵假树：普通模块、子包、下划线、点开头、deprecated 各来一份
_MIXED_TREE = {
    "base": "",
    "registry": "",
    "atomic": {"file_tools": "", "_helper.py": "", "__init__.py": ""},
    "web": {"web_tools": "", "__init__.py": ""},
    "deprecated": {"legacy": ""},
    ".hidden": {"x": ""},
}


def _materialize(node: dict, root: Path) -> None:
    """把 `_MIXED_TREE` 落成目录树（trie 的那份对立面）。"""
    for key, value in node.items():
        if isinstance(value, dict):
            _materialize(value, root / key.rstrip("."))
        else:
            rel = key if key.endswith(".py") else f"{key}.py"
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("", encoding="utf-8")


def test_the_two_module_enumerations_agree(tmp_path: Path) -> None:
    """同一棵树的两种读法（目录 / 归档前缀树）必须给出逐字相同的清单。

    这是这层唯一的真风险：分支写歪一格，冻结产物就少工具，而 CI 只跑源码态那一支。
    """
    _materialize(_MIXED_TREE, tmp_path)

    from_dir = loader._names_from_dir(tmp_path)
    from_trie = loader._names_from_trie(_MIXED_TREE)

    assert from_dir == from_trie == ["atomic.file_tools", "base", "registry", "web.web_tools"]


def test_the_trie_reader_prunes_the_same_things_as_the_dir_reader() -> None:
    """`_`/`.` 开头、`deprecated` 整棵 —— 三支剪枝规则都得在 trie 上生效。"""
    names = loader._names_from_trie(_MIXED_TREE)

    assert "deprecated.legacy" not in names
    assert ".hidden.x" not in names
    assert not any(name.endswith("__init__") or name.endswith("_helper") for name in names)


def test_the_real_package_enumeration_drops_infrastructure_modules() -> None:
    """源码态枚举真的跑一遍：基础设施模块不进注册流程，工具模块一个都不能少。"""
    names = loader.tool_module_names()

    assert names, "app/tools 下应当枚举到模块"
    for infra in ("base", "registry", "loader"):
        assert infra not in names
    assert "atomic.file_tools" in names


def test_the_enumeration_covers_every_module_that_defines_a_tool() -> None:
    """盘上任何定义了模块级 `xxx_tool` 的文件都必须被枚举到。

    封的是"剪枝规则吃掉一个真工具"——那是最坏的一种漏：不报错，只是那个能力没了。
    """
    expected = set()
    for path in sorted((APP_DIR / "tools").rglob("*.py")):
        if path.name.startswith("_") or {"__pycache__", "deprecated"} & set(path.parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and _has_tool_suffix(node) and _defines_tool(node):
                rel = path.relative_to(APP_DIR / "tools").with_suffix("")
                expected.add(".".join(rel.parts))

    got = set(loader.tool_module_names())
    assert expected - got == set(), f"这些定义了工具的模块没被枚举：{sorted(expected - got)}"


def _has_tool_suffix(node: ast.Assign) -> bool:
    return any(
        isinstance(target, ast.Name) and target.id.endswith("_tool") and not target.id.startswith("_")
        for target in node.targets
    )


def _defines_tool(node: ast.Assign) -> bool:
    """只看赋值右侧的**形状**（`Tool(...)` 或 `= something_tool` 的别名不算）。

    这里不必判得准 —— 判据留在被测代码里（`isinstance(attr, Tool)`），
    本封条只要"文件名进了清单"，宁可多要求几个模块被枚举到，不可漏。
    """
    call = node.value
    return isinstance(call, ast.Call)


# ═══════════════════════════════════════════════════════════
# B · 冻结态那一支必须响亮：拿不到清单就停，不许退化成"0 个工具"
# ═══════════════════════════════════════════════════════════


def _fake_importers(tree: dict | None) -> types.SimpleNamespace:
    if tree is None:
        return types.SimpleNamespace()  # 没有 get_pyz_toc_tree，模拟 PyInstaller 换了内部结构
    return types.SimpleNamespace(get_pyz_toc_tree=lambda: tree)


def _tree_of(module_names: list[str]) -> dict:
    """按 PyInstaller 的建法造一棵前缀树：包是 dict，模块叶子是 `''`。

    入参只写模块的点分全名（`app.tools.atomic.file_tools`），中间的包由它推出来。
    """
    root: dict = {}
    for name in module_names:
        parts = name.split(".")
        node = root
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = ""
    return root


def test_frozen_enumeration_reads_the_archive_not_the_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    """冻结态盘上没有 `app/tools/` 目录，清单只能来自归档 TOC。"""
    monkeypatch.setattr(loader, "__file__", "/frozen/_internal/app/tools/loader.py")
    monkeypatch.setitem(
        sys.modules,
        "pyimod02_importers",
        _fake_importers(_tree_of(["app.tools.atomic.file_tools", "app.tools.web.web_tools"])),
    )

    assert loader.tool_module_names() == ["atomic.file_tools", "web.web_tools"]


@pytest.mark.parametrize(
    "tree, reason",
    [
        (None, "PyInstaller 内部结构变了：拿不到模块表"),
        (_tree_of(["app"]), "工具包整个没进归档"),
        (_tree_of(["app.tools"]), "归档里的 app.tools 不是包"),
    ],
)
def test_frozen_enumeration_refuses_to_return_an_empty_inventory(
    monkeypatch: pytest.MonkeyPatch, tree: dict | None, reason: str
) -> None:
    """三种"读不到"都必须抛，而不是回一个空清单。

    空清单会让 `auto_load_tools` 注册 0 个工具、启动照样"完成"：
    一个没有工具的写作 Agent 依旧能正常聊天，只是每个落盘动作都失败。
    这正是 2026-10-13 实测到的那条（当时是 FileNotFoundError 被上层 try/except 咽掉）。
    """
    monkeypatch.setattr(loader, "__file__", "/frozen/_internal/app/tools/loader.py")
    monkeypatch.setitem(sys.modules, "pyimod02_importers", _fake_importers(tree))

    with pytest.raises(RuntimeError, match=r"app\.tools|模块表"):
        loader.tool_module_names()
    assert reason  # 参数化的只是场景，断言在上面


def test_auto_load_tools_raises_when_nothing_lands(monkeypatch: pytest.MonkeyPatch) -> None:
    """枚举到空清单、或枚举到模块却一个工具都没装上，都算失败。"""
    monkeypatch.setattr(loader, "tool_module_names", lambda: [])
    with pytest.raises(RuntimeError, match="没发现任何工具模块"):
        loader.auto_load_tools()

    monkeypatch.setattr(loader, "tool_module_names", lambda: ["definitely_not_a_real_module"])
    with pytest.raises(RuntimeError, match="都没注册上"):
        loader.auto_load_tools()


def test_startup_does_not_swallow_a_tool_load_failure() -> None:
    """封条：`startup_event` 里不许再用 try/except 兜住 `auto_load_tools`。

    2026-10-13 的实测形状：扫描抛 FileNotFoundError → 被 try 咽成一句 error 日志
    → 照样打"应用启动完成"、`/health` 返回 ok。判据全绿，产品是空的。
    """
    main_source = (APP_DIR / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(main_source)

    guarded: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call) and _callee_name(inner.func) == "auto_load_tools":
                    guarded.append(ast.unparse(node))
    assert guarded == [], f"auto_load_tools 又被 try/except 兜住了：{guarded}"


def _callee_name(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


# ═══════════════════════════════════════════════════════════
# C · 打包输入：一方数据与入口形状
# ═══════════════════════════════════════════════════════════


def _spec_first_party_data() -> list[tuple[str, str]]:
    """从 spec 里读出 FIRST_PARTY_DATA（不 exec 它——那会触发 PyInstaller 的注入全局）。"""
    for node in ast.walk(ast.parse(SPEC_FILE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "FIRST_PARTY_DATA":
                    return [tuple(item) for item in ast.literal_eval(node.value)]
    raise AssertionError("build_backend.spec 里没有 FIRST_PARTY_DATA：一方数据又回到不随包了")


def test_the_bundle_ships_every_first_party_data_file() -> None:
    """`app/` 下每个非代码、非点文件都必须被 spec 声明随包。

    封的是那条静默降级：`.py` 进归档、数据文件不进，于是产物"能起来但没内容"。
    漏一个就红，而不是等发布当天发现 system prompt 是空的。
    """
    shipped = _spec_first_party_data()
    sources = [src for src, _ in shipped]

    missing = []
    for path in sorted(APP_DIR.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix == ".py" or path.name.startswith(".") or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(BACKEND_DIR).as_posix()
        if not any(rel == src or rel.startswith(f"{src}/") for src in sources):
            missing.append(rel)

    assert missing == [], f"这些一方数据没随包（冻结态读不到）：{missing}"


def test_declared_data_paths_land_where_the_runtime_reads_them() -> None:
    """每条声明的**落地位置**必须等于它在 `backend/` 下的相对路径。

    运行期是按 `Path(__file__)` 上溯到 `_MEIPASS` 再拼同一段相对路径来读的，
    所以"包内位置 = 源相对位置"是唯一的正确形状。
    PyInstaller 在这里埋了一个坑：`datas` 的第二元被当**目录**用，
    源是文件时把全名写进第二元，产物会变成 `…/relation_types.json/relation_types.json`
    ——随包了，但读它的那行代码找不到它（本仓实测踩过）。
    """
    for src, dst in _spec_first_party_data():
        source = BACKEND_DIR / src
        assert source.exists(), f"spec 声明了不存在的随包路径：{src}"
        expected = src if source.is_dir() else PurePosixPath(src).parent.as_posix()
        assert dst == expected, f"{src} 落进了 {dst}/：运行期按 {expected} 读它，会找不到"


def test_no_shipped_directory_contains_a_dot_prefixed_file() -> None:
    """随包目录里不许出现点文件。

    具体防的是 `backend/app/.secrets.toml`（内含 API key，文件自己第一行就写着
    "不应该提交到版本控制系统"）。v6.2 起它已摘出跟踪，但**盘上还在**（本地开发用），
    所以这一格防的东西没有过期：随包目录里躺一个点文件，git 已经管不着它了。
    这条封条保证它**今后也不会**被"顺手加个目录"带进发布包。
    """
    offenders: list[str] = []
    for src, _ in _spec_first_party_data():
        root = BACKEND_DIR / src
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.name.startswith("."):
                offenders.append(path.relative_to(BACKEND_DIR).as_posix())

    assert offenders == [], f"这些点文件会被打进发布包：{offenders}"


def test_the_spec_collects_the_package_the_loader_imports_by_name() -> None:
    """spec 必须显式收集 loader 用来动态 import 的那个包。

    `importlib.import_module(f"{_PACKAGE}.{动态名}")` 是静态分析看不见的：不显式收集，
    归档里就只剩"别处恰好直接 import 过"的那些模块（实测 30 个里进了 11 个）。
    这条封条跟着 `loader._PACKAGE` 走，所以改了枚举根也不会漏。
    """
    package_dir = loader._PACKAGE.replace(".", "/")
    tree = ast.parse(SPEC_FILE.read_text(encoding="utf-8"))

    collected = {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_collect_app_package"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }
    assert package_dir in collected, (
        f"build_backend.spec 没收集 {package_dir}：冻结产物里 loader 枚举得到的模块会在 import 那一步失败"
    )


def test_the_server_entry_passes_the_app_object_not_an_import_string() -> None:
    """封条：`__main__` 里 `uvicorn.run(...)` 的第一个实参不许是字符串。

    字符串形式在冻结态必然失败——入口脚本被编成 `__main__`，归档里没有 `app.main`
    这个模块名，而 uvicorn 只打一句 "Could not import module" 就把真的 ImportError 咽了。
    源码态复现不了（那里 `app/main.py` 就在盘上），所以这条只能封在源码形状上。
    """
    tree = ast.parse((APP_DIR / "main.py").read_text(encoding="utf-8"))

    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _callee_name(node.func) == "run"
        and _callee_owner(node.func) == "uvicorn"
    ]
    assert calls, "main.py 里找不到 uvicorn.run(...)"
    for call in calls:
        assert call.args, "uvicorn.run 必须显式传 app"
        assert not isinstance(call.args[0], ast.Constant), (
            "uvicorn.run 的第一个参数不能是 import 字符串：冻结产物里没有 app.main 这个模块"
        )


def _callee_owner(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return func.value.id
    return ""
