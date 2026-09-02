"""新建作品该建哪些目录：每个目录都必须有主人。

`ProjectManager.STANDARD_DIRS` 曾有 15 项，其中 10 项全仓找不到一个写入方
（`indexes/l1_atomic_units`、`indexes/l2_arcs`、`cache`、`chat_history`、`backups`、
`characters`、`worldbuilding`、`outline`、`assets`、`exports`）：每建一部作品就凭空
mkdir 十个空壳。空壳的代价不是磁盘，是**它让 `.novelai/` 看上去像一套数据源**——
实测就有人进去翻章节注册表，翻到一份 8-31 就停更的死文件，误判成"界面与磁盘不一致"。

同级的 `world_bible/`、`config/`、`agent/`、`chapter_versions/` 反倒一直好好的：
它们不在这张表上，靠各自 getter 现取现建。所以规则定成两条：

1. 建作品只 eager 建两个根：`chapters/` 与 `.novelai/`
2. 谁要一个目录，谁就提供并调用自己的 `StorageConfig.get_xxx_dir`

顺手把同一族的另一个病钉住：判定函数不许有写副作用（用户在目录框里点一下，
就在别人文件夹里留下 `.novelai/config/` 两个壳）。
"""

import ast
from inspect import getfile
from pathlib import Path

from app.services.project.project_manager import ProjectManager
from app.services.summary.storage_config import StorageConfig

# .../backend/app/services/summary/storage_config.py → .../backend/app
APP_ROOT = Path(getfile(StorageConfig)).resolve().parents[2]

# 唯一允许在建作品时就创建的目录
EAGER_ROOTS = {"chapters", ".novelai"}

# 已经确认无主、被从 STANDARD_DIRS 里删掉的名字（防止有人手滑加回去）
RETIRED_SHELLS = (
    "characters", "worldbuilding", "outline", "assets", "exports",
    "backups", "cache", "chat_history",
)


def _getter_relative_dirs(tmp_path: Path) -> dict:
    """每个 `get_*_dir` 实际算出的目录（相对作品根）。真调用出来的，不猜字符串。"""
    produced = {}
    for name in sorted(dir(StorageConfig)):
        if not (name.startswith("get_") and name.endswith("_dir")):
            continue
        fn = getattr(StorageConfig, name)
        if not callable(fn):
            continue
        try:
            path = fn(tmp_path, create=False)
        except TypeError:
            path = fn(tmp_path)
        if isinstance(path, Path) and path.is_relative_to(tmp_path):
            produced[name] = path.relative_to(tmp_path).as_posix()
    return produced


def _called_getters() -> set:
    """storage_config.py 之外真实调用过的 getter 名。

    只认 `xxx.get_yyy_dir(...)` 这种调用点（AST），不算注释与字符串：
    "声明过"从来不是"有人用"，这个仓库在这里摔过两次（paths.py 的 10 个常量、
    STANDARD_DIRS 的 10 个壳）。
    """
    files = [f for f in APP_ROOT.rglob("*.py") if f.name != "storage_config.py"]
    assert len(files) > 100, f"扫描范围不对：{APP_ROOT} 下只找到 {len(files)} 个源文件"

    used = set()
    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                if name.startswith("get_") and name.endswith("_dir"):
                    used.add(name)
    return used


def test_standard_dirs_have_owners(tmp_path):
    """表里除两个根之外，每一项都必须由一个"确实有人调用"的 getter 算出来。"""
    produced = _getter_relative_dirs(tmp_path)
    used = _called_getters()

    owned = set(EAGER_ROOTS)
    for getter, rel in produced.items():
        if getter in used:
            parts = rel.split("/")
            for i in range(1, len(parts) + 1):  # owner 建到叶子，祖先目录同样算有主
                owned.add("/".join(parts[:i]))

    orphans = sorted(set(ProjectManager.STANDARD_DIRS) - owned)
    assert not orphans, (
        f"这些目录没有写入方，只会在每次新建作品时凭空 mkdir 空壳：{orphans}。"
        f"要它，先在 StorageConfig 里加一个被人调用的 get_xxx_dir"
    )


def test_standard_dirs_stay_minimal():
    """两个根之外一律懒建。

    上一条挡不住"有个 getter 但 getter 自己没人调"的情况，这条把表钉死在两个根上。
    """
    extra = sorted(set(ProjectManager.STANDARD_DIRS) - EAGER_ROOTS)
    assert not extra, f"这些目录该由各自的 owner 懒建，不该出现在建作品的路径上：{extra}"


def test_created_project_is_still_a_real_book(tmp_path, monkeypatch):
    """缩表之后，新建作品仍然是能打开、能认、能读配置的一部书。"""
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path / "projects"))
    path = tmp_path / "projects" / "测试作品"

    assert ProjectManager.create_project(str(path), "testwork01", "测试作品", "") is True

    assert (path / "chapters").is_dir(), "chapters/ 是'这是一本书'的凭据，必须建"
    assert ProjectManager.is_novelai_project(path)
    assert ProjectManager.get_project_config(path)["work_name"] == "测试作品"

    for gone in RETIRED_SHELLS:
        assert not (path / ".novelai" / gone).exists(), f".novelai/{gone} 又被人建出来了"
    for l1_leaf in ("l1_atomic_units", "l2_arcs"):
        assert not (path / ".novelai" / "indexes" / l1_leaf).exists()


def test_is_novelai_project_creates_nothing(tmp_path):
    """判定函数不许有写副作用：目录框里点一下就留两个空壳。"""
    picked = tmp_path / "用户的一些照片"
    picked.mkdir()

    assert ProjectManager.is_novelai_project(picked) is False
    assert list(picked.iterdir()) == []
