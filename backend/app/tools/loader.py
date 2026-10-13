"""
工具自动加载器

功能：
1. 枚举 app/tools/ 下的所有模块
2. 查找模块级 Tool 对象（`xxx_tool = Tool(...)`，统一注册方式）
3. 自动注册到 ToolRegistry
4. 注册完顺手装配内建策略（pre-execute 审批/审计），宿主同为该注册表实例

注册方式唯一：模块级 `xxx_tool` 对象（2026 收敛，无第二套注册路径）。
"""

import importlib
import sys
from pathlib import Path
from app.tools.base import Tool
from app.tools.registry import get_tool_registry
from app.tools.skills import skill_for_module_prefix, get_skill_manager
from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 枚举的根（点分名）
_PACKAGE = "app.tools"

#: 叶子模块名不参与发现：基础设施与历史入口，它们不定义 `xxx_tool`
_NON_TOOL_MODULES = frozenset({
    "base", "registry", "decorators", "permissions", "tracing",
    "loader", "examples", "tools_center",
})

#: 整个跳过的目录名
_SKIPPED_DIRS = frozenset({"deprecated"})


def _qualify(prefix: str, name: str) -> str:
    return f"{prefix}.{name}" if prefix else name


def _names_from_dir(base: Path, prefix: str = "") -> list[str]:
    """源码态的产地：磁盘上的目录树。"""
    names: list[str] = []
    for item in sorted(base.iterdir()):
        if item.name.startswith("_") or item.name.startswith("."):
            continue
        if item.is_dir():
            if item.name in _SKIPPED_DIRS:
                continue
            names += _names_from_dir(item, _qualify(prefix, item.name))
        elif item.suffix == ".py":
            names.append(_qualify(prefix, item.stem))
    return names


def _names_from_trie(node: dict, prefix: str = "") -> list[str]:
    """把模块前缀树拍成点分名列表：`dict` 是包（递归），`''` 是模块（叶子）。

    与 `_names_from_dir` 同口径：下划线/点开头的跳过、`deprecated` 整棵剪掉、排序稳定。
    包本身不产出条目（它没有 `xxx_tool`），和目录分支只收 `.py` 是一致的。
    """
    names: list[str] = []
    for key, value in sorted(node.items()):
        if key.startswith("_") or key.startswith("."):
            continue
        if isinstance(value, dict):
            if key in _SKIPPED_DIRS:
                continue
            names += _names_from_trie(value, _qualify(prefix, key))
        else:
            names.append(_qualify(prefix, key))
    return names


def _frozen_names() -> list[str]:
    """PyInstaller 冻结态的产地：归档自带的模块前缀树。

    为什么必须有这一支：冻结产物里 `Path(__file__).parent` 这个目录**不存在**
    ——模块在 PYZ 归档中，盘上没有 `app/tools/`。2026-10-13 实测原实现直接
    `FileNotFoundError: .../_internal/app/tools`，而这个异常被上层 try/except 咽掉，
    于是发布包"启动成功"却一个工具都没注册。

    `pyimod02_importers.get_pyz_toc_tree()` 是 PyInstaller 运行时给的那棵树，
    其注释写明用途就是"traverse available frozen package/module hierarchy to
    simulate filesystem"。**读不到就抛**：宁可启动失败，也不让一个没有工具的
    写作 Agent 照常应答、只是每个落盘动作都 silently 失败。
    """
    importers = sys.modules.get("pyimod02_importers")
    build_tree = getattr(importers, "get_pyz_toc_tree", None)
    if build_tree is None:
        raise RuntimeError(
            f"冻结态拿不到模块表（sys.modules['pyimod02_importers'] 缺失），"
            f"无法枚举 {_PACKAGE} 下的工具模块"
        )
    node: object = build_tree()
    for part in _PACKAGE.split("."):
        if not isinstance(node, dict) or part not in node:
            raise RuntimeError(f"归档里没有 {_PACKAGE} 这个包：PyInstaller 未收集工具模块")
        node = node[part]
    if not isinstance(node, dict):
        raise RuntimeError(f"归档里 {_PACKAGE} 不是包，拿不到子模块清单")
    return _names_from_trie(node)


def tool_module_names() -> list[str]:
    """工具模块清单（相对 `_PACKAGE` 的点分尾段，如 `atomic.file_tools`）。

    清单只来自**当前运行态的那棵树本身**——源码态读目录，冻结态读归档 TOC。
    两个产地指向同一件事（"这里有哪些可导入的工具模块"），所以不存在第二份需要
    人去对齐的清单；代价是两支必须同口径，`_names_from_dir` / `_names_from_trie`
    的剪枝规则因此写在一起并有对拍测试。
    """
    tools_dir = Path(__file__).parent
    relative = _names_from_dir(tools_dir) if tools_dir.is_dir() else _frozen_names()
    return [name for name in relative if name.rsplit(".", 1)[-1] not in _NON_TOOL_MODULES]


def auto_load_tools() -> int:
    """自动加载并注册所有工具。

    Returns:
        加载的工具数量

    Raises:
        RuntimeError: 一个模块都没发现，或发现了模块却一个工具都没注册上。
            这两种都意味着发现机制本身坏了（冻结态缺分支、归档没收集），
            而不该退化成"启动成功但没有工具"。
    """
    registry = get_tool_registry()
    loaded_count = 0

    logger.info("🔧 开始自动加载工具...")

    module_names = tool_module_names()
    if not module_names:
        raise RuntimeError(f"{_PACKAGE} 下没发现任何工具模块：模块枚举机制失效")

    for modname in module_names:
        try:
            module = importlib.import_module(f"{_PACKAGE}.{modname}")
        except Exception as e:
            logger.warning(f"⚠️ 加载模块失败: {modname}, error: {e}")
            continue

        module_loaded = 0

        # 查找模块级别的 Tool 对象
        for attr_name in dir(module):
            if attr_name.endswith('_tool') and not attr_name.startswith('_'):
                attr = getattr(module, attr_name)
                if isinstance(attr, Tool):
                    # E3 Skill（Provider）：按目录标注能力包归属
                    attr.skill = skill_for_module_prefix(modname)
                    registry.register(attr)
                    get_skill_manager().register_tool(attr)
                    module_loaded += 1
                    logger.debug(f"  ✅ 加载工具: {attr.name} (from Tool object, skill={attr.skill})")

        if module_loaded > 0:
            logger.info(f"  📦 模块 {modname}: 加载 {module_loaded} 个工具")
            loaded_count += module_loaded

    # 工具装完顺手装配策略：策略的宿主和工具一样是注册表实例，
    # 分两处注册只会多一个"忘了调"的失败模式。
    registry.install_builtin_policies()

    if loaded_count == 0:
        raise RuntimeError(
            f"枚举到 {len(module_names)} 个模块，却一个 `xxx_tool` 对象都没注册上："
            f"要么模块全导入失败（见上面的 warning），要么注册约定被破坏"
        )

    logger.info(f"🔧 自动加载工具完成，共 {loaded_count} 个工具")

    # 打印工具分类统计
    categories = registry.list_categories()
    if categories:
        logger.info(f"📊 工具分类: {', '.join(categories)}")

    return loaded_count
