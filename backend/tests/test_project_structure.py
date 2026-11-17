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
import json
import re
import subprocess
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


# ==================== 作品目录里的"话"不许与盘上的事实分家 ====================
#
# 上面那两条把"没人的目录"从建作品的路径上摘掉了，这一组摘的是同一族的另外三样东西：
# **写了没人读的配置**、**排除不存在对象的规则**、**没有做法的承诺**。它们的害处都不在磁盘，
# 而在"下一个人（或下一个模型）会把它当事实读"：
#
# · `project.json` 曾有 `settings`（四个开关）与 `structure`（五个目录名）两段，实测
#   **九条键全仓零读者**。其中 `auto_backup: True` + `backup_interval_minutes: 30` 是对作者
#   明写一个不存在的功能；`auto_save` / `index_auto_build` 只是碰巧说的是真话
#   （那两件事真的存在，但住在前端 store 与 `schedule_auto_update` 里，与这两个键无关）。
#   目录名的权威是常量 `chapter_identity.CHAPTERS_DIR_NAME`，不是 `structure.chapters_dir`。
# · 项目 `.gitignore` 曾排除 `.novelai/cache/`、`.novelai/backups/`、`exports/` —— 那三个目录
#   根本不会被生成，三条规则一条都没挡过任何东西（与本仓清掉的 `uv.lock`、
#   `alembic/versions/*.py` 两条假规则同形），还埋着雷：真实现 backups/ 那天会当场把备份挡住。
# · README 那句"定期备份项目"没有任何做法。实测它想说的其实是管用的（拷走目录 / 一次 Git
#   提交都能保住稿子与版本历史），所以不撤这句话，**把它写实**。
# · 同一族的第四处是一份**文件**：`.novelai/config/settings.json`（editor / ai_assistant /
#   index / export 四组设置），写它的只有建作品那一步，全仓零读者 ⇒ 一并撤掉。

RETIRED_CONFIG_SECTIONS = ("settings", "structure")
RETIRED_PROMISE_KEYS = ("auto_backup", "backup_interval_minutes")
RETIRED_IGNORE_RULES = (".novelai/cache/", ".novelai/backups/", "exports/")
# 建作品时曾经写出来、全仓却没有一个读者的一份文件
RETIRED_ARTIFACT_FILES = (".novelai/config/settings.json",)
REPO_ROOT = APP_ROOT.parents[1]


def _new_work(tmp_path) -> Path:
    path = tmp_path / "我的书"
    assert ProjectManager.create_project(str(path), "ab12cd34", "我的书", "") is True
    return path


def test_the_retired_lists_are_not_emptied():
    """五张"已经撤掉的东西"清单不许被清空，也不许被**换成占位符**。

    这类自毁在别处以另一种形式出现过：把基线台账清零、把扫描根减少一项，测试立刻全绿，
    而它守的东西已经没人守了。⚠️ 只验"非空"挡不住更省事的那种拆法——塞一个
    `("__placeholder__",)` 进去照样非空，而后面每条按名字验的断言同时变成真空。
    ⇒ 所以钉**内容**（集合相等），改动必须连断言一起改，那正是想让人看见的那一下。
    """
    assert set(RETIRED_CONFIG_SECTIONS) == {"settings", "structure"}
    assert set(RETIRED_PROMISE_KEYS) == {"auto_backup", "backup_interval_minutes"}
    assert set(RETIRED_IGNORE_RULES) == {".novelai/cache/", ".novelai/backups/", "exports/"}
    assert set(RETIRED_ARTIFACT_FILES) == {".novelai/config/settings.json"}
    assert set(RETIRED_PATH_GETTERS) == {
        "get_cache_dir", "get_backups_dir", "get_exports_dir", "get_outline_dir",
        "get_assets_dir", "get_agent_plans_dir", "get_l2_errors_dir",
    }, "撤掉过的无主定位器清单：清空或换成占位符，这条封条就掏空了"


def _git(work: Path, *args: str) -> str:
    # 显式编码：`text=True` 不给 encoding 时用的是这台机器的默认编码——mac 上恒 UTF-8（本机照不出），
    # Windows runner 上是 cp1252。判据 `subprocess_locale_decoding_gaps`，
    # 理由见 scripts/release_gate.py 的 `_capture`（产地：那次真跑门禁死在这个形状上）。
    return subprocess.run(
        ["git", *args], cwd=work, capture_output=True, text=True, check=True,
        encoding="utf-8", errors="replace",
    ).stdout


def _promise_key_hits(roots) -> list:
    """在这些目录里找"把假承诺键当成键写/读"的地方。

    抽成函数是为了让它**自己被验一次**（见下面那条 planted 用例）：
    没被验过的守卫等于没有守卫——本仓在 `git check-ignore` 少 `--no-index`、
    workspace 封条只认一种 YAML 形状这两处都摔过。
    只认引号里的键形状（`"auto_backup"`）：解释这段历史的注释与封条自己都要提到这个名字，
    把它们也算成违规只会逼注释改口——那不是本条要防的东西。
    """
    used_as_key = re.compile(r"""['"](""" + "|".join(RETIRED_PROMISE_KEYS) + r""")['"]""")
    hits = []
    for root in roots:
        for file in root.rglob("*"):
            if file.suffix not in (".py", ".ts", ".tsx"):
                continue
            text = file.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                for match in used_as_key.finditer(line):
                    hits.append(f"{file}:{lineno}: {match.group(0)}")
    return hits


def test_created_project_has_no_unread_config_sections(tmp_path):
    """新建的 project.json 里不许再有 settings / structure 这两段，也不许多写一份没人读的文件。"""
    work = _new_work(tmp_path)
    config = json.loads((work / ".novelai" / "config" / "project.json").read_text(encoding="utf-8"))

    for gone in RETIRED_CONFIG_SECTIONS:
        assert gone not in config, f"project.json 里又出现了没人读的配置段：{gone}"
    for gone in RETIRED_ARTIFACT_FILES:
        assert not (work / gone).exists(), (
            f"{gone} 是一份写了没人读的文件：作者会当它是配置入口，改它不会有任何效果"
        )
    # 反向对照：真在用的那几样不许被"顺手删干净"
    assert config["work_id"] == "ab12cd34"
    assert config["work_name"] == "我的书"
    assert "metadata" in config, "metadata 有写入方（章数/字数账目），不属于这一族"


# 假承诺键可能藏身的两处真代码：后端与桌面前端
PROMISE_SCAN_ROOTS = (APP_ROOT, REPO_ROOT / "frontend-electron" / "src")


def test_the_fake_backup_promise_is_gone_repo_wide():
    """两个假承诺键名不许再被当成**键**写或读——连读取方都不许有。

    允许有人读它 = 允许这个不存在的功能被"接线"成一个开关，而那正是这句话的来源。
    真要做自动备份时，先写功能、再让它自己长出键名与读者。
    """
    assert not _promise_key_hits(PROMISE_SCAN_ROOTS), (
        "这两条键是对作者承诺一个不存在的功能，已整条撤掉"
    )


def test_the_promise_scan_itself_catches_a_planted_key(tmp_path):
    """封条自己先验一次：塞一个含假键的文件进去必须报出来，写成注释的不报。"""
    hit = tmp_path / "backend" / "app" / "planted.py"
    hit.parent.mkdir(parents=True)
    hit.write_text('SETTINGS = {"auto_backup": True}\n', encoding="utf-8")
    assert len(_promise_key_hits([tmp_path])) == 1, "扫描器抓不住键形状，这条封条就是空的"

    hit.unlink()
    prose = tmp_path / "backend" / "app" / "notes.py"
    prose.write_text("# 这里曾有 `auto_backup: True` 这条假承诺（已删）\n", encoding="utf-8")
    assert not _promise_key_hits([tmp_path]), "注释里提到这个名字不该算违规"


def test_the_promise_scan_roots_are_the_real_code():
    """扫描范围错了会让上面两条永远全绿——所以范围本身也要钉住（含"不许缩小"）。"""
    assert set(PROMISE_SCAN_ROOTS) == {APP_ROOT, REPO_ROOT / "frontend-electron" / "src"}, (
        "假承诺键既可能住在后端、也可能被前端读，扫描面少一头就是给自己留口子"
    )
    assert len(list(APP_ROOT.rglob("*.py"))) > 100, "backend/app 下连 100 个源文件都没有？八成指错了"
    assert len(list((REPO_ROOT / "frontend-electron" / "src").rglob("*.ts"))) > 30


def test_gitignore_template_carries_no_dead_rules(tmp_path):
    """.gitignore 模板里不许有排除不存在目录的规则，垃圾文件那几条必须留着。"""
    work = _new_work(tmp_path)
    content = (work / ".gitignore").read_text(encoding="utf-8")
    lines = [ln.strip() for ln in content.splitlines()]

    for dead in RETIRED_IGNORE_RULES:
        assert dead not in lines, f"{dead} 排除的是一个根本不会被生成的目录，属于死规则"
    for keep in ("*.tmp", "*.bak", ".DS_Store", "Thumbs.db"):
        assert keep in lines, f"垃圾文件规则被删过头了：{keep}"


def _one_chapter_book(tmp_path) -> Path:
    """一部真的写过一章、并且留下过一版历史快照的作品（作者要保的就是这些）"""
    from app.services.chapter.chapter_store import ChapterStore

    work = _new_work(tmp_path)
    store = ChapterStore(work)
    entry = store.create("开局", "他推开门，走进雨里。")
    store.save_content(entry.chapter_no, "他推开门，走进雨里。风很大。", force_version=True)
    return work


def _git_state(work: Path) -> tuple:
    """(被 .gitignore 挡在版本库外的文件, 会被带进版本库的文件)——同一次 git 调用算出来的两半

    `core.quotepath=false`：默认 git 会把非 ASCII 路径转义成 `"chapters/chapter_00001_\\345..."`，
    那样断言就在跟转义后的字符串较劲，失败信息也没人能读。
    """
    status = _git(
        work, "-c", "core.quotepath=false", "status",
        "--porcelain", "--ignored", "--untracked-files=all",
    )
    excluded, included = [], []
    for line in status.splitlines():
        if not line.strip():
            continue
        mark, body = line[:3], line[3:]  # porcelain v1：两列状态码 + 一个空格 + 路径
        if mark == "!! ":
            excluded.append(body)
        elif mark == "?? ":
            included.append(body)
    return excluded, included


def test_git_backup_carries_the_manuscript(tmp_path):
    """README 教作者"用 Git 提交一次也算备份"——这条就是拿真 git 验那句话管不管用。

    不自己实现一份 .gitignore 匹配器：那是第二套真相，它会与真 git 漂开（本仓清过无数次的
    "两处事实不对账"就是这个）。判据两条：**没有任何真实文件被排除**，且稿子与版本历史
    快照都在"会被带进版本库"的那一份里。将来谁把排除规则加回来，这里当场红。
    """
    work = _one_chapter_book(tmp_path)
    _git(work, "init", "-q")

    excluded, included = _git_state(work)
    assert not excluded, f"这些真东西被 .gitignore 挡在版本库外：{excluded}"

    listed = " ".join(included)
    assert "chapters/chapter_00001_" in listed, "稿子必须能被备份（README 明写了它）"
    assert ".novelai/chapter_versions/chapter_00001/" in listed, "版本历史快照必须能被备份"
    assert ".novelai/chapters.json" in listed, "顺序表没了，还原出来是一堆散文件"


def test_the_backup_probe_itself_notices_an_exclusion(tmp_path):
    """上一条断言的是"一个都没被排除"，所以它必须能抓到"有东西被排除"。

    阳性对照：往 .gitignore 里加一条真会挡住稿子的规则，同一段读法必须报出被挡的文件。
    没有这条，上一条的全绿可能只是因为读不懂 `git status` 的输出形状（`!! ` 前缀），
    而"永远读不出排除"的守卫比没有守卫更糟——它看起来像在把关。
    """
    work = _one_chapter_book(tmp_path)
    _git(work, "init", "-q")
    excluded, _ = _git_state(work)
    assert not excluded, "前提：这个目录默认不挡任何东西"

    with open(work / ".gitignore", "a", encoding="utf-8") as f:
        f.write("chapters/\n")

    excluded, included = _git_state(work)
    assert any(p.startswith("chapters/") for p in excluded), (
        "加了排除规则却抓不到——上一条的『没有文件被排除』全绿只是因为读不懂 git"
    )
    assert not any(p.startswith("chapters/") for p in included), "同一份文件不许既被排除又被带上"


def _markdown_section(text: str, needle: str) -> str:
    """取标题里含 needle 的那一节（正文，到下一个标题为止）。"""
    body: list = []
    inside = False
    for line in text.splitlines():
        if line.startswith("#"):
            if inside:
                break
            inside = needle in line
            continue
        if inside:
            body.append(line)
    return "\n".join(body)


def test_readme_backs_up_its_promise_with_paths(tmp_path):
    """README 里讲备份的那一节必须同时给出**保什么**与**怎么做**。

    钉形状而不是钉措辞：将来重写这段文案不该红，但"定期备份项目"这种
    既没说保的是什么、也没说怎么做的空话必须红——作者照着它做不出任何动作。
    """
    work = _new_work(tmp_path)
    readme = (work / "README.md").read_text(encoding="utf-8")

    section = _markdown_section(readme, "备份")
    assert section.strip(), (
        "README 不能再不提备份——本地作品形态下，这是作者唯一靠自己就能做的事"
    )
    assert "chapters/" in section and "chapter_versions" in section, (
        "备份那段必须点名保的是哪些路径（稿子 chapters/ 与版本历史 .novelai/chapter_versions/），"
        "只说'记得备份'等于没说什么"
    )
    assert ("拷" in section) or ("Git" in section), (
        "备份那段必须给出做得出的动作（整个文件夹拷走 / 一次 Git 提交）"
    )


# ==================== 反向对账：路径定位器自己也得有主人（v4.0） ====================
#
# 上面 `test_standard_dirs_have_owners` 钉的是朝内的一面：**表里每一个目录**都要有一个
# "确实被人调用"的 getter 算出来。它管住了"凭空 mkdir 空壳"，却**没管朝外的一面**：
# getter 自己没人调用时，表里根本没有它（`cache/backups/exports/outline/assets` 早在
# `RETIRED_SHELLS` 里），于是 7 个死定位器全绿躺着——v4.0 用 AST 可达性实测出来的就是这 7 个。
#
# 为什么值得单独一条：这类东西的害不在磁盘，在**它会教错下一个人**。同一文件里
# `get_tool_outputs_dir` 的注释早就写着"一个只在文档里存在的落盘位置，比没有这个位置更糟"，
# 而 `.novelai/outline/` 已经为此真炸过一次：`detect_gaps` 拿它的 `exists()` 判"有没有大纲"，
# 大纲的真实位置是 `world_bible/outline.json` ⇒ 只要有正文就恒定误报。
# `get_exports_dir` 是同形的下一个坑：导出物若真落进 `.novelai/exports/`，它会被作者的
# Git 提交与"拷走整个文件夹"一起带上，而作者要的是自己选落点（见 launch-checklist L1-11）。

RETIRED_PATH_GETTERS = (
    "get_cache_dir",
    "get_backups_dir",
    "get_exports_dir",
    "get_outline_dir",
    "get_assets_dir",
    "get_agent_plans_dir",
    "get_l2_errors_dir",
)

BACKEND_ROOT = APP_ROOT.parent
#: 找"调用方"要扫的根。钉**集合相等**而不是"遍历它验存在"（少一项照样绿，v3.8 第二条守卫同形）
OWNER_SCAN_ROOTS = (
    APP_ROOT,
    BACKEND_ROOT / "tests",
    BACKEND_ROOT / "scripts",
    REPO_ROOT / "scripts",
)


def _python_files(roots) -> list:
    """扫描面上的源文件（`storage_config.py` 自己不算调用方）。"""
    files = []
    for root in roots:
        files.extend(p for p in root.rglob("*.py") if p.name != "storage_config.py")
    return files


def _called_names(files) -> set:
    """这些文件里出现过的**被调用方法名**。

    只认 AST 的调用点，不做文本匹配：封条自己住在 `test_project_structure.py` 里，
    而它要禁的名字就写在 `RETIRED_PATH_GETTERS` 里——按文本算，封条会**替被禁的东西找主人**。
    这条形状由 `test_a_name_only_mentioned_in_text_is_not_an_owner` 验，不由这里保证。
    """
    used = set()
    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                used.add(node.func.attr)
    return used


def _unowned_getters(source: str, external: set) -> set:
    """这份 StorageConfig 源码里**没人可达**的 `get_*` 名。纯函数，不碰盘。

    "有主"的定义是可达性：外部有人调它，**或**被某个已经有主的方法在本文件内调它（传递）。
    只算直接调用会把 `get_l1_index_file → get_l1_index_dir` 这种合法形状误判成死码；
    把内部引用整个不算又会让"只有一个内部人用、而那个人自己没人用"溜过去 ⇒ 要的是 fixpoint。
    """
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "StorageConfig")
    methods = [m for m in cls.body if isinstance(m, ast.FunctionDef)]
    names = {m.name for m in methods if m.name.startswith("get_")}

    calls = {m.name: set() for m in methods}
    for m in methods:
        for node in ast.walk(m):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in calls and node.func.attr != m.name:
                    calls[m.name].add(node.func.attr)

    owned = names & external
    while True:
        grown = set(owned)
        for name in owned:
            grown |= calls[name]
        if grown == owned:
            return names - owned
        owned = grown


#: 合成源码，一次验五种形状：
#: · `get_anchor_dir` —— 外部有人调 ⇒ 有主；
#: · `get_leaf_path` —— 只被**有主的** `get_anchor_dir` 在文件内调 ⇒ 传递有主（判据不许误杀，
#:   也不许只认 `_dir` 结尾的名字：`get_project_config_path` 那一族就是 `_path` 结尾）；
#: · `get_dead_dir` —— 谁都不调 ⇒ 必须报出来；
#: · `get_also_dead_dir` —— **被死码调着的死码** ⇒ 照样报出来（内部引用本身不产生主人）；
#: · `get_dead_path` —— 死码且不叫 `_dir` ⇒ 也要报出来（射程由 `get_` 前缀定，不由后缀定）。
_SYNTH_SOURCE = (
    "class StorageConfig:\n"
    "    @staticmethod\n"
    "    def get_anchor_dir(p):\n        return StorageConfig.get_leaf_path(p) / 'a'\n"
    "    @staticmethod\n"
    "    def get_leaf_path(p):\n        return p / 'leaf.json'\n"
    "    @staticmethod\n"
    "    def get_dead_dir(p):\n        return p / 'dead'\n"
    "    @staticmethod\n"
    "    def get_also_dead_dir(p):\n        return StorageConfig.get_dead_dir(p) / 'x'\n"
    "    @staticmethod\n"
    "    def get_dead_path(p):\n        return p / 'dead.json'\n"
)
_SYNTH_UNOWNED = {"get_dead_dir", "get_also_dead_dir", "get_dead_path"}


def test_the_ownership_rule_itself_is_verified():
    """守卫自己的守卫：判据形状由合成源码验，不靠真盘上的运气。"""
    assert _unowned_getters(_SYNTH_SOURCE, {"get_anchor_dir"}) == _SYNTH_UNOWNED, (
        "可达性判据算错了：传递引用没算上、死码链漏掉了，或只认 `_dir` 结尾的名字"
    )


def test_a_name_only_mentioned_in_text_is_not_an_owner(tmp_path):
    """**注释与字符串里提到名字，不算调用方**。

    这条不是吹毛求疵：本封条自己要禁的七个名字就写在 `RETIRED_PATH_GETTERS` 里，
    而 `storage_config.py` 的模块注释也把它们列了一遍——按文本匹配算，
    封条就是在**替被禁的东西找主人**，判据当场失效且全绿。
    """
    mentions = tmp_path / "mentions.py"
    mentions.write_text(
        "# 以前这里调过 StorageConfig.get_dead_dir(p)\n"
        "BANNED = ('get_dead_dir', 'get_dead_path')\n",
        encoding="utf-8",
    )
    caller = tmp_path / "caller.py"
    caller.write_text("def use(p):\n    return StorageConfig.get_anchor_dir(p)\n", encoding="utf-8")

    files = _python_files([tmp_path])
    assert _called_names(files) == {"get_anchor_dir"}, "文本里的名字被算成了调用方"
    assert _unowned_getters(_SYNTH_SOURCE, _called_names(files)) == _SYNTH_UNOWNED


def test_every_path_getter_has_an_owner():
    """`StorageConfig` 里每个 `get_*` 都必须有人用——包括只被注释和文档提到的那一种。"""
    files = _python_files(OWNER_SCAN_ROOTS)
    per_root = {
        root.relative_to(REPO_ROOT).as_posix(): len(_python_files([root])) for root in OWNER_SCAN_ROOTS
    }
    # 扫错地方时"无主"会一大片冒出来，看着像代码坏了、其实是测量坏了 ⇒ 先自证扫描面非空
    assert all(n > 0 for n in per_root.values()), f"有扫描根是空的：{per_root}"
    assert len(files) > 300, f"扫描面不对：{per_root}"

    source = Path(getfile(StorageConfig)).read_text(encoding="utf-8")
    unowned = _unowned_getters(source, _called_names(files))

    assert not unowned, (
        f"这些路径定位器没有任何调用方：{sorted(unowned)}。"
        "要么给它找到真正的主人（写方与读方都在），要么整条删掉——"
        "留着就是在教下一个人往这个位置写东西"
    )


def test_the_retired_path_getters_stay_retired():
    """撤掉的七个不许改回来（名字不许是 StorageConfig 的属性）。"""
    assert RETIRED_PATH_GETTERS, "撤掉过的定位器清单不许清空"
    back = [name for name in RETIRED_PATH_GETTERS if hasattr(StorageConfig, name)]
    assert not back, f"这些无主定位器又回来了：{back}。要它，先写一个真会调用它的链路"


def test_the_owner_scan_roots_are_the_whole_place_a_caller_can_live():
    """扫描面钉成集合相等：漏掉一个根 = 那条根里的调用方全被算成无主（假红），
    而把根减一项 = 死码换个地方躺照样绿（假无牙）。两种都不可接受。"""
    assert set(OWNER_SCAN_ROOTS) == {
        APP_ROOT,
        BACKEND_ROOT / "tests",
        BACKEND_ROOT / "scripts",
        REPO_ROOT / "scripts",
    }, "调用方可能住在别处时，先扩这张表，别把判据放宽"
    for root in OWNER_SCAN_ROOTS:
        assert root.is_dir(), f"扫描根不存在，这条封条读的是空气：{root}"


# ═══════════════ 地基缺口判据不许有第二个家（2026-10-22 删 detect_gaps） ═══════════════
#
# `tracking_state.detect_gaps` 是本仓"判据比手上的数据跑得远"的标本：三条判据全绿躺着，
# 而在作者真实作品上每一条都报错（当日读数 `/tmp/probe_detect_gaps.py`，只读成立）：
# ①数"设定文件"用 `world_bible.rglob("*.json")`，把 `.history/` 里的基线一起算进去
#   （那部书 20 个里 15 个是基线）；刀 1 之后每次覆盖都多落一份，这个分母只会更虚高。
# ②"有正文但缺大纲"与 v5.7 抢同一件事而量的是另一个东西（文件里有 `volumes` 键 ≠ 作者用得上）。
# ③"伏笔状态异常"在零章新书上也报：它 grep markdown 表格行，header 与空行都算异常。
# 三条都有病、唯一读者又是压缩路径里那一格，于是整条删掉。
#
# 删除本身不产生封条，**防复活**才需要。这里钉三条机械的：名字不许回来、
# 大纲文件名与圣经目录段各只有一个产地、那两个产地都必须问 getter。

def _string_constants_equal(source: str, needle: str) -> int:
    """这份源码里**值恰为** `needle` 的字符串常量个数（docstring 不算）。

    为什么排除 docstring：这些文件里"world_bible / outline.json"字样在散文里出现几十次
    （`/tmp/probe_seal_scan.py` 第一版就是这么扫的，一整屏散文冒充成命中）。
    判据只数**代码里真的拿去用的那个值**，否则封条会把每一次解释都当成一次违规。
    """
    tree = ast.parse(source)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docs.add(id(first.value))
    return sum(
        1 for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value == needle
        and id(node) not in docs
    )


def test_the_foundation_gap_judgement_has_no_second_home():
    """`detect_gaps` 不许以任何形式回来；「地基缺什么」的家在创作流程层，不在这里。"""
    defs, calls = set(), set()
    for py in sorted(APP_ROOT.rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        rel = py.relative_to(APP_ROOT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "detect_gaps":
                defs.add(rel)
            if isinstance(node, ast.Call):
                who = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(
                    node.func, "id", None)
                if who == "detect_gaps":
                    calls.add(rel)
    assert not defs and not calls, (
        f"缺口判据又长回来了：定义={sorted(defs)} 调用={sorted(calls)}。"
        "要判「作者还缺什么、该问谁」，那是 `readiness` 判据的活"
        "（launch-checklist 的创作流程层那一格），不许在 watcher / 压缩路径里再搭一条私有的"
    )


def _hand_spelled_segments_in_outline_paths(source: str) -> list:
    """算出 `outline.json` 那个表达式里，混进去的**手拼路径段**。

    为什么需要这一层（不是锦上添花）：只钉"文件名的常量在哪些文件"+ "该文件提过 getter"
    有一条实测出来的洞 —— 变异 v06 把 `builtin.py` 改成
    `project_path / ".novelai" / "creation" / "outline.json"` 时，文件集合没变、
    `get_world_bible_dir` 这个词也还在源码里，两条判据全绿，而它已经指向**另一个目录**：
    正是 v5.7 那一族（判据看着 A，读盘读的是 B，静默读到一份不存在的大纲）。
    所以这里不看词，看**那条除法表达式本身**：左枝里不许出现任何路径段常量。
    合法的两种左枝是 `self.wb_dir`（存储层）与 `StorageConfig.get_world_bible_dir(...)`
    （别的读者）—— 两者的左枝里都没有字符串常量。
    """
    bad = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)):
            continue
        right = node.right
        if not (isinstance(right, ast.Constant) and right.value == "outline.json"):
            continue
        for inner in ast.walk(node.left):
            if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                bad.append(inner.value)
    return bad


def test_the_outline_lives_in_exactly_one_place():
    """「大纲在哪儿」只有一个产地；读者算路径时不许自己拼目录段。

    这条是 `detect_gaps` ②的另一半：以前 `builtin.py` 自己拼 `.novelai/world_bible/outline.json`，
    getter 挪一次，模型那一侧就静默读到一份不存在的大纲（`data-sources.md` 早登记过这一族）。

    2026-11-03 名单换过一次（大纲读侧那一刀）：`builtin.py` **从名单上撤下**——它不再自己开这份
    文件，改成问 `outline_view`；新读者是 `outline_view.py`。撤一个、加一个，集合大小没变，
    这正是这条判据要的形态：大纲文件的读者只许有一个，多出来的每一个都会对同一份文件给出
    第二种说法（当天实测：同一份 outline.json 在端点/注入段/面板处得到三种答案）。
    """
    readers = {"services/world_bible/storage.py",    # 存储层（wb_dir 来自 getter，写盘那一处）
               "services/world_bible/outline_view.py"}  # 读侧投影（直接问 getter）
    for needle, allowed in (
        ("world_bible", {"services/summary/storage_config.py"}),   # 目录段：只有产地手拼
        ("outline.json", readers),                                 # 文件名：只有这两处读者
    ):
        homes = {
            py.relative_to(APP_ROOT).as_posix()
            for py in sorted(APP_ROOT.rglob("*.py"))
            if _string_constants_equal(py.read_text(encoding="utf-8"), needle)
        }
        assert homes == allowed, f"{needle!r} 的产地从 {sorted(allowed)} 变成 {sorted(homes)}"

    for rel in readers:
        source = (APP_ROOT / rel).read_text(encoding="utf-8")
        assert "get_world_bible_dir" in source or rel.endswith("storage.py"), (
            f"{rel} 算大纲路径时既没问 getter 也不是存储层本身"
        )
        hand_spelled = _hand_spelled_segments_in_outline_paths(source)
        assert not hand_spelled, (
            f"{rel} 用 {sorted(set(hand_spelled))} 手拼出大纲路径 —— 路径判据看着 A、读盘读的是 B"
        )

